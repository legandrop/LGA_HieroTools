"""
StatusBar Unblock (LGA_NKS_StatusBarUnblock): la consulta al frame server que
la barra de estado del host hace una vez por segundo, fuera del hilo de la
interfaz.

Lo que tiene que seguir siendo cierto:
  - isRunning() del intermediario no espera nunca, tarde lo que tarde el
    frame server real, y hay una sola consulta real en curso por vez;
  - informa lo que el real contesto (una excepcion cuenta como "no se llega"),
    y sin un dato reciente informa "anda";
  - un pedido sin respuesta es "no se llega" solo si pasaron el tiempo Y los
    ticks: una pausa larga del hilo de la interfaz no muestra el boton de
    reiniciar el frame server;
  - el cierre del host (kShutdown) saca el intermediario, y se registra una
    sola vez por sesion;
  - todo lo demas que la barra le pide al frame server llega al real
    (renderQueue, stop, start): el intermediario no tapa nada con nombres
    propios;
  - install() no anida intermediarios y restore() deja la barra como estaba;
  - sin barra, o con una de otra forma, no se toca nada;
  - LGA_HIEROTOOLS_STATUSBAR_UNBLOCK=0 lo apaga.

El modulo importa hiero y el adapter de Qt: se carga con stubs, sin abrir el
host.
"""

import importlib.util
import os
import shutil
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "LGA_NKS_StatusBarUnblock.py"


class FakeFrameServer:
    """El frame server del host: isRunning() tarda y contesta lo que la prueba diga."""

    def __init__(self):
        self.answer = True
        self.delay = 0.0
        self.error = None
        self.gate = None            # si hay un Event, isRunning() espera a que lo suelten
        self.calls = []             # timeouts pedidos
        self.in_flight = 0
        self.max_in_flight = 0
        self.renderQueue = types.SimpleNamespace(requestsInProgress=[])
        self.stopped = 0
        self.started = 0
        self._lock = threading.Lock()

    def isRunning(self, timeout=1):
        with self._lock:
            self.calls.append(timeout)
            self.in_flight += 1
            self.max_in_flight = max(self.max_in_flight, self.in_flight)
        try:
            if self.gate is not None:
                self.gate.wait(5)
            if self.delay:
                time.sleep(self.delay)
            if self.error is not None:
                raise self.error
            return self.answer
        finally:
            with self._lock:
                self.in_flight -= 1

    def stop(self):
        self.stopped += 1

    def start(self):
        self.started += 1


class Session:
    """El modulo recien cargado, con el Hiero y el Qt falsos de una sesion."""

    def __init__(self, log_dir):
        self.window = object()   # lo que devuelve hiero.ui.mainWindow()
        self.single_shots = []   # (ms, callback) de QTimer.singleShot
        session = self

        class Timer:
            @staticmethod
            def singleShot(ms, callback):
                session.single_shots.append((ms, callback))

        class Application:
            @classmethod
            def instance(cls):
                return session.app

        self.app = Application()
        self.core = types.ModuleType("hiero.core")
        self.interests = []      # (evento, callback) de hiero.core.events.registerInterest
        self.core.events = types.SimpleNamespace(
            registerInterest=lambda event, callback: self.interests.append((event, callback))
        )
        self.ui = types.ModuleType("hiero.ui")
        self.ui.mainWindow = lambda: self.window
        hiero = types.ModuleType("hiero")
        hiero.core, hiero.ui = self.core, self.ui

        adapter = types.ModuleType("LGA_NKS_Shared.LGA_QtAdapter_HieroTools")
        # Sin QCoreApplication al importar: el modulo no se autoarranca.
        adapter.QtCore = types.SimpleNamespace(
            QTimer=Timer, QCoreApplication=types.SimpleNamespace(instance=lambda: None)
        )
        adapter.QtWidgets = types.SimpleNamespace(QApplication=Application)

        stubs = {
            "hiero": hiero,
            "hiero.core": self.core,
            "hiero.ui": self.ui,
            "LGA_NKS_Shared": types.ModuleType("LGA_NKS_Shared"),
            "LGA_NKS_Shared.LGA_QtAdapter_HieroTools": adapter,
        }
        self._saved = {name: sys.modules.get(name) for name in stubs}
        sys.modules.update(stubs)
        spec = importlib.util.spec_from_file_location("statusbar_unblock_under_test", str(MODULE_PATH))
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)
        self.module.LOG_PATH = os.path.join(log_dir, "DebugPy_StatusBarUnblock.log")

    def add_bar(self, server, hiero_player=False):
        self.ui.mainStatusBar = types.SimpleNamespace(frameServerInstance=server, isHieroPlayer=hiero_player)
        return self.ui.mainStatusBar

    def close(self):
        for name, previous in self._saved.items():
            if previous is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = previous


def wait_until(condition, seconds=3.0):
    limit = time.monotonic() + seconds
    while time.monotonic() < limit:
        if condition():
            return True
        time.sleep(0.005)
    return condition()


class StatusBarUnblockTest(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.mkdtemp(prefix="lga_statusbar_")
        self.s = Session(self.tmp)
        self.server = FakeFrameServer()
        self.proxies = []

    def tearDown(self):
        for proxy in self.proxies:
            proxy._lga_shutdown()
        self.s.close()
        shutil.rmtree(self.tmp, ignore_errors=True)

    def _proxy(self, **kwargs):
        proxy = self.s.module.FrameServerStatusProxy(self.server, **kwargs)
        self.proxies.append(proxy)
        return proxy

    def _env(self, value):
        env = {k: v for k, v in os.environ.items() if k != self.s.module.ENV_SWITCH}
        if value is not None:
            env[self.s.module.ENV_SWITCH] = value
        return mock.patch.dict(os.environ, env, clear=True)

    # -- El intermediario ---------------------------------------------------

    def test_no_espera_aunque_el_frame_server_tarde(self):
        self.server.delay = 0.4
        proxy = self._proxy()
        for _ in range(3):
            started = time.monotonic()
            self.assertTrue(proxy.isRunning(0.25))
            self.assertLess(time.monotonic() - started, 0.05)
            time.sleep(0.02)

    def test_informa_lo_que_contesto_el_real(self):
        proxy = self._proxy()
        self.server.answer = False
        proxy.isRunning(0.25)
        self.assertTrue(wait_until(lambda: proxy.isRunning(0.25) is False))
        self.server.answer = True
        self.assertTrue(wait_until(lambda: proxy.isRunning(0.25) is True))

    def test_una_excepcion_es_no_se_llega(self):
        proxy = self._proxy()
        self.server.error = RuntimeError("sin contexto")
        proxy.isRunning(0.25)
        self.assertTrue(wait_until(lambda: proxy.isRunning(0.25) is False))
        # El hilo propio sigue vivo despues del error.
        self.server.error = None
        self.assertTrue(wait_until(lambda: proxy.isRunning(0.25) is True))

    def test_una_sola_consulta_real_por_vez(self):
        self.server.gate = threading.Event()
        proxy = self._proxy()
        proxy.isRunning(0.25)
        self.assertTrue(wait_until(lambda: self.server.in_flight == 1))
        for _ in range(10):
            proxy.isRunning(0.25)
        time.sleep(0.05)
        self.assertEqual(len(self.server.calls), 1)
        self.server.gate.set()
        self.assertTrue(wait_until(lambda: self.server.in_flight == 0 and len(self.server.calls) >= 2))
        self.assertEqual(self.server.max_in_flight, 1)
        # Diez pedidos mientras estaba ocupado dejan UNA consulta pendiente, no diez.
        time.sleep(0.05)
        self.assertEqual(len(self.server.calls), 2)

    def test_la_consulta_real_usa_la_espera_propia(self):
        proxy = self._proxy(refresh_timeout=0.7)
        proxy.isRunning(0.25)
        self.assertTrue(wait_until(lambda: len(self.server.calls) == 1))
        self.assertEqual(self.server.calls, [0.7])

    def test_sin_dato_reciente_informa_que_anda(self):
        proxy = self._proxy()
        self.server.answer = False
        proxy.isRunning(0.25)
        self.assertTrue(wait_until(lambda: proxy._lga_queries >= 1))
        # La barra estuvo parada (reinicio del frame server): el dato quedo viejo.
        self.server.gate = threading.Event()
        proxy._lga_answered_at = time.monotonic() - (self.s.module.STALE_S + 1.0)
        self.assertTrue(proxy.isRunning(0.25))
        self.server.gate.set()

    def test_un_pedido_sin_respuesta_es_no_se_llega(self):
        self.server.gate = threading.Event()
        proxy = self._proxy()
        self.assertTrue(proxy.isRunning(0.25))
        proxy._lga_asked_at = time.monotonic() - (self.s.module.UNANSWERED_S + 1.0)
        # Paso el tiempo: falta que pasen los ticks.
        for _ in range(self.s.module.UNANSWERED_TICKS - 2):
            self.assertTrue(proxy.isRunning(0.25))
        self.assertFalse(proxy.isRunning(0.25))
        self.server.gate.set()
        # En cuanto el hilo propio contesta, vuelve a valer lo que diga el real.
        self.assertTrue(wait_until(lambda: proxy.isRunning(0.25) is True))

    def test_una_pausa_larga_de_la_interfaz_no_es_no_se_llega(self):
        # El hilo de la interfaz estuvo ocupado mucho mas que UNANSWERED_S (abrir
        # un proyecto) y el hilo propio no llego a contestar: en el primer tick
        # de vuelta no se muestra el boton de reiniciar el frame server.
        self.server.gate = threading.Event()
        proxy = self._proxy()
        self.assertTrue(proxy.isRunning(0.25))
        proxy._lga_asked_at = time.monotonic() - (self.s.module.UNANSWERED_S * 4)
        self.assertTrue(proxy.isRunning(0.25))
        self.server.gate.set()

    def test_los_ticks_solos_no_son_no_se_llega(self):
        # Muchas llamadas seguidas en menos de UNANSWERED_S (la barra recargada,
        # una prueba) tampoco alcanzan.
        self.server.gate = threading.Event()
        proxy = self._proxy()
        for _ in range(self.s.module.UNANSWERED_TICKS * 3):
            self.assertTrue(proxy.isRunning(0.25))
        self.server.gate.set()

    def test_lo_demas_llega_al_frame_server_real(self):
        proxy = self._proxy()
        self.assertIs(proxy.renderQueue, self.server.renderQueue)
        proxy.stop()
        proxy.start()
        self.assertEqual((self.server.stopped, self.server.started), (1, 1))
        proxy.renderTimeout = 5
        self.assertEqual(self.server.renderTimeout, 5)
        with self.assertRaises(AttributeError):
            proxy.no_existe

    def test_no_tapa_nombres_del_frame_server(self):
        # Todo lo propio lleva el prefijo _lga_: un stop() o un start() propios
        # taparian los del frame server, que la barra llama al reiniciarlo.
        own = [n for n in vars(self.s.module.FrameServerStatusProxy) if not n.startswith("__")]
        self.assertEqual(sorted(n for n in own if not n.startswith("_lga_")), ["isRunning"])

    # -- Instalar y quitar ----------------------------------------------------

    def test_install_cambia_solo_la_referencia_de_la_barra(self):
        bar = self.s.add_bar(self.server)
        proxy = self.s.module.install()
        self.proxies.append(proxy)
        self.assertIs(bar.frameServerInstance, proxy)
        self.assertIs(proxy._lga_real, self.server)
        self.assertIs(self.s.core._lga_statusbar_unblock, proxy)

    def test_restore_deja_la_barra_como_estaba(self):
        bar = self.s.add_bar(self.server)
        proxy = self.s.module.install()
        proxy.isRunning(0.25)
        self.assertTrue(wait_until(lambda: proxy._lga_thread is not None and proxy._lga_thread.is_alive()))
        self.assertTrue(self.s.module.restore())
        self.assertIs(bar.frameServerInstance, self.server)
        self.assertTrue(wait_until(lambda: not proxy._lga_thread.is_alive()))
        self.assertFalse(self.s.module.restore())

    def test_reinstalar_no_anida_intermediarios(self):
        bar = self.s.add_bar(self.server)
        first = self.s.module.install()
        first.isRunning(0.25)
        second = self.s.module.install()
        self.proxies.append(second)
        self.assertIsNot(second, first)
        self.assertIs(second._lga_real, self.server)
        self.assertIs(bar.frameServerInstance, second)
        self.assertTrue(wait_until(lambda: first._lga_thread is None or not first._lga_thread.is_alive()))

    def test_sin_barra_o_con_otra_forma_no_toca_nada(self):
        self.assertIsNone(self.s.module.install())
        bar = self.s.add_bar(None)
        self.assertIsNone(self.s.module.install())
        self.assertIsNone(bar.frameServerInstance)
        raro = types.SimpleNamespace(renderQueue=None)   # sin isRunning
        bar = self.s.add_bar(raro)
        self.assertIsNone(self.s.module.install())
        self.assertIs(bar.frameServerInstance, raro)
        bar = self.s.add_bar(self.server, hiero_player=True)
        self.assertIsNone(self.s.module.install())
        self.assertIs(bar.frameServerInstance, self.server)

    # -- Arranque ---------------------------------------------------------------

    def test_arranque_instala_cuando_hay_ventana_y_barra(self):
        bar = self.s.add_bar(self.server)
        with self._env(None):
            self.s.module._start_deferred()
        self.proxies.append(bar.frameServerInstance)
        self.assertTrue(getattr(bar.frameServerInstance, "_lga_statusbar_proxy", False))
        self.assertEqual(self.s.single_shots, [])

    def test_arranque_registra_el_cierre_una_sola_vez(self):
        bar = self.s.add_bar(self.server)
        with self._env(None):
            self.s.module._start_deferred()
            self.s.module._start_deferred()   # el modulo se recargo en la misma sesion
        self.proxies.append(bar.frameServerInstance)
        self.assertEqual([event for event, _ in self.s.interests], ["kShutdown"])

    def test_el_cierre_saca_el_intermediario(self):
        bar = self.s.add_bar(self.server)
        with self._env(None):
            self.s.module._start_deferred()
        proxy = bar.frameServerInstance
        proxy.isRunning(0.25)
        self.assertTrue(wait_until(lambda: proxy._lga_thread is not None and proxy._lga_thread.is_alive()))
        self.s.interests[0][1](object())   # Hiero le pasa el evento al callback
        self.assertIs(bar.frameServerInstance, self.server)
        self.assertTrue(wait_until(lambda: not proxy._lga_thread.is_alive()))

    def test_sin_donde_instalar_no_registra_el_cierre(self):
        self.s.add_bar(types.SimpleNamespace(renderQueue=None))   # una barra de otra forma
        with self._env(None):
            self.s.module._start_deferred()
        self.assertEqual(self.s.interests, [])

    def test_arranque_espera_a_la_barra(self):
        with self._env(None):
            self.s.module._start_deferred()
            self.assertEqual(len(self.s.single_shots), 1)
            self.assertEqual(self.s.single_shots[0][0], self.s.module.START_RETRY_MS)
            bar = self.s.add_bar(self.server)
            self.s.single_shots[0][1]()
        self.proxies.append(bar.frameServerInstance)
        self.assertTrue(getattr(bar.frameServerInstance, "_lga_statusbar_proxy", False))

    def test_arranque_deja_de_reintentar(self):
        with self._env(None):
            self.s.module._start_deferred(self.s.module.START_RETRIES)
        self.assertEqual(self.s.single_shots, [])

    def test_la_variable_de_entorno_lo_apaga(self):
        bar = self.s.add_bar(self.server)
        with self._env("0"):
            self.s.module._start_deferred()
        self.assertIs(bar.frameServerInstance, self.server)
        self.assertEqual(self.s.single_shots, [])

    def test_otro_valor_no_lo_apaga(self):
        for value in ("1", "", "no"):
            with self.subTest(value=value):
                bar = self.s.add_bar(FakeFrameServer())
                with self._env(value):
                    self.s.module._start_deferred()
                self.proxies.append(bar.frameServerInstance)
                self.assertTrue(getattr(bar.frameServerInstance, "_lga_statusbar_proxy", False))


if __name__ == "__main__":
    unittest.main()
