"""
____________________________________________________________________

  LGA_NKS_StatusBarUnblock v1.00 | Lega

  Saca del hilo de la interfaz la consulta al frame server que la barra de
  estado de Hiero/NKS hace una vez por segundo.

  La barra (hiero/ui/FnStatusBar.py, del host) corre updateStatusBar() cada
  1000 ms en el hilo principal, y adentro llama a
  frameServerInstance.isRunning(0.25): abre una conexion nueva al frame
  server, le pide el estado y ESPERA la respuesta hasta 250 ms. Cuando el
  frame server contesta lento la interfaz se frena hasta un cuarto de cada
  segundo, y si dejo de contestar se frena asi siempre, hasta reiniciarlo.

  Que hace este modulo: le cambia a la barra SU referencia al frame server
  (hiero.ui.mainStatusBar.frameServerInstance) por un intermediario que
  contesta isRunning() al instante con lo ultimo que se supo y renueva ese
  dato en un hilo propio, de a una consulta por vez. Todo lo demas que la
  barra le pide (renderQueue, stop, start) pasa derecho al frame server real.
  No toca el modulo del host, ni el timer de la barra, ni el frame server
  que usan los renders y los exports.

  - Sin barra de estado, o con una que no tiene la forma esperada, no hace
    nada. restore() deja la barra como estaba, y kShutdown lo llama: el hilo
    propio no queda consultando mientras el host se cierra.
  - El boton de reiniciar el frame server aparece igual que antes cuando no
    contesta. "No se llega" sin haberlo comprobado pide las dos cosas: 5 s
    y 5 ticks de la barra sin respuesta. Con una sola, una pausa larga del
    hilo de la interfaz (abrir un proyecto) mostraria el boton por error.
  - LGA_HIEROTOOLS_STATUSBAR_UNBLOCK=0 en el entorno lo apaga (sirve para
    comparar con y sin).
  - El log (logs/DebugPy_StatusBarUnblock.log, se pisa en cada sesion) anota
    cuando el frame server deja de contestar o vuelve, y un resumen por
    minuto de las respuestas lentas: es la forma de saber, desde adentro,
    cuanto tardaba.

  Medido y por que: docs/Docu_Fuga_Handles.md, "Tercera causa".

  v1.00: Primera version.
____________________________________________________________________
"""

import os
import threading
import time
import traceback

import hiero.core

from LGA_NKS_Shared.LGA_QtAdapter_HieroTools import QtCore, QtWidgets

ENV_SWITCH = "LGA_HIEROTOOLS_STATUSBAR_UNBLOCK"

REFRESH_TIMEOUT_S = 1.0   # lo que espera el hilo propio; es el default del host para isServerRunning()
SLOW_REPLY_S = 0.1        # una respuesta mas lenta que esto entra en el resumen del log
SUMMARY_EVERY_S = 60.0
STALE_S = 3.0             # un dato mas viejo que esto no se informa: la barra estuvo parada (reinicio del frame server)
UNANSWERED_S = 5.0        # un pedido que nadie contesto en este tiempo...
UNANSWERED_TICKS = 5      # ...y en esta cantidad de ticks de la barra cuenta como "no se llega"

START_RETRIES = 60
START_RETRY_MS = 500

DEBUG = False

_TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))
LOG_PATH = os.path.join(_TOOLS_DIR, "logs", "DebugPy_StatusBarUnblock.log")


def debug_print(*message):
    """Log de SESION: la instalacion, los cambios de estado del frame server y el resumen de respuestas lentas."""
    linea = "[{0}] {1}".format(time.strftime("%H:%M:%S"), " ".join(str(m) for m in message))
    if DEBUG:
        print(linea)
    try:
        os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
        with open(LOG_PATH, "a", encoding="utf-8", newline="\n") as handle:
            handle.write(linea + "\n")
    except Exception:
        pass


def _reset_log():
    try:
        os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
        with open(LOG_PATH, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("Fecha: {0}\n".format(time.strftime("%Y-%m-%d %H:%M:%S")))
    except Exception:
        pass


class FrameServerStatusProxy(object):
    """Lo que la barra de estado ve en lugar del frame server.

    isRunning() contesta al instante con lo ultimo que se supo; la consulta
    real corre en un hilo propio, de a una. Cualquier otro atributo es el del
    frame server real: por eso lo propio lleva el prefijo _lga_ y no hay
    metodos con nombres comunes (un stop() propio taparia el del frame server,
    que la barra llama al reiniciarlo)."""

    _lga_statusbar_proxy = True

    def __init__(self, real, refresh_timeout=REFRESH_TIMEOUT_S, log=debug_print):
        object.__setattr__(self, "_lga_real", real)
        object.__setattr__(self, "_lga_timeout", refresh_timeout)
        object.__setattr__(self, "_lga_log", log)
        object.__setattr__(self, "_lga_lock", threading.Lock())
        object.__setattr__(self, "_lga_wake", threading.Event())
        object.__setattr__(self, "_lga_quit", False)
        object.__setattr__(self, "_lga_running", True)
        object.__setattr__(self, "_lga_answered_at", None)
        object.__setattr__(self, "_lga_asked_at", None)
        object.__setattr__(self, "_lga_asked_ticks", 0)
        object.__setattr__(self, "_lga_thread", None)
        object.__setattr__(self, "_lga_queries", 0)
        object.__setattr__(self, "_lga_slow", [])
        object.__setattr__(self, "_lga_summary_at", time.monotonic())

    # -- Lo unico que se intercepta ---------------------------------------

    def isRunning(self, timeout=1):
        """Lo ultimo que se supo, sin esperar. Deja pedida una consulta nueva.

        Sin un dato reciente (recien instalado, o la barra estuvo parada
        mientras se reiniciaba el frame server) informa "anda": un "no se
        llega" sin haberlo comprobado mostraria el boton de reiniciarlo.

        Si el hilo propio no contesta un pedido en UNANSWERED_S y en
        UNANSWERED_TICKS llamadas, es "no se llega". Las dos condiciones: tras
        una pausa larga del hilo de la interfaz pasa el tiempo pero no los
        ticks, y el hilo propio pudo no haber tenido turno para contestar."""
        now = time.monotonic()
        with self._lga_lock:
            if self._lga_asked_at is None:
                object.__setattr__(self, "_lga_asked_at", now)
                object.__setattr__(self, "_lga_asked_ticks", 0)
            object.__setattr__(self, "_lga_asked_ticks", self._lga_asked_ticks + 1)
            if (now - self._lga_asked_at) >= UNANSWERED_S and self._lga_asked_ticks >= UNANSWERED_TICKS:
                value = False
            elif self._lga_answered_at is not None and (now - self._lga_answered_at) <= STALE_S:
                value = self._lga_running
            else:
                value = True
            thread = self._lga_thread
            if not self._lga_quit and (thread is None or not thread.is_alive()):
                thread = threading.Thread(target=self._lga_loop, name="LGA_StatusBarUnblock")
                thread.daemon = True
                object.__setattr__(self, "_lga_thread", thread)
                thread.start()
        self._lga_wake.set()
        return value

    # -- Todo lo demas es del frame server real ---------------------------

    def __getattr__(self, name):
        return getattr(object.__getattribute__(self, "_lga_real"), name)

    def __setattr__(self, name, value):
        if name.startswith("_lga_"):
            object.__setattr__(self, name, value)
        else:
            setattr(self._lga_real, name, value)

    # -- El hilo propio ----------------------------------------------------

    def _lga_loop(self):
        while True:
            self._lga_wake.wait()
            if self._lga_quit:
                return
            self._lga_wake.clear()
            started = time.monotonic()
            try:
                value = bool(self._lga_real.isRunning(self._lga_timeout))
            except Exception:
                # La barra trata una excepcion de la consulta como "no se llega".
                value = False
            took = time.monotonic() - started
            with self._lga_lock:
                previous = self._lga_running
                object.__setattr__(self, "_lga_running", value)
                object.__setattr__(self, "_lga_answered_at", time.monotonic())
                object.__setattr__(self, "_lga_asked_at", None)
                object.__setattr__(self, "_lga_asked_ticks", 0)
                object.__setattr__(self, "_lga_queries", self._lga_queries + 1)
            try:
                self._lga_note(previous, value, took)
            except Exception:
                pass

    def _lga_note(self, previous, value, took):
        if value != previous:
            if value:
                self._lga_log("frame server: volvio a contestar ({0:.0f} ms)".format(took * 1000.0))
            else:
                self._lga_log("frame server: no contesta (la consulta tardo {0:.0f} ms)".format(took * 1000.0))
        if value and took >= SLOW_REPLY_S:
            self._lga_slow.append(took)
        now = time.monotonic()
        if now - self._lga_summary_at >= SUMMARY_EVERY_S:
            slow = sorted(self._lga_slow)
            if slow:
                self._lga_log(
                    "respuestas lentas en el ultimo minuto: {0}, mediana {1:.0f} ms, maxima {2:.0f} ms "
                    "(con la barra original, cada una frenaba la interfaz hasta 250 ms)".format(
                        len(slow), slow[len(slow) // 2] * 1000.0, slow[-1] * 1000.0
                    )
                )
            object.__setattr__(self, "_lga_slow", [])
            object.__setattr__(self, "_lga_summary_at", now)

    def _lga_shutdown(self):
        """Termina el hilo propio. El intermediario no se vuelve a usar."""
        object.__setattr__(self, "_lga_quit", True)
        self._lga_wake.set()


def is_enabled():
    return os.environ.get(ENV_SWITCH, "").strip() != "0"


def _status_bar():
    try:
        import hiero.ui

        return getattr(hiero.ui, "mainStatusBar", None)
    except Exception:
        return None


def install():
    """Pone el intermediario en la barra de estado. Devuelve el intermediario, o None si no habia donde."""
    bar = _status_bar()
    if bar is None or getattr(bar, "isHieroPlayer", False):
        return None
    current = getattr(bar, "frameServerInstance", None)
    if current is None:
        return None
    if getattr(current, "_lga_statusbar_proxy", False):
        # El modulo se recargo: se envuelve el frame server real, no el intermediario anterior.
        real = current._lga_real
        current._lga_shutdown()
    else:
        real = current
    if not callable(getattr(real, "isRunning", None)):
        return None
    proxy = FrameServerStatusProxy(real)
    bar.frameServerInstance = proxy
    # Guardado en hiero.core para sobrevivir a un reimport y poder quitarlo.
    hiero.core._lga_statusbar_unblock = proxy
    return proxy


def restore():
    """Deja la barra con su frame server original. Devuelve True si habia un intermediario puesto."""
    bar = _status_bar()
    current = getattr(bar, "frameServerInstance", None) if bar is not None else None
    if current is None or not getattr(current, "_lga_statusbar_proxy", False):
        return False
    bar.frameServerInstance = current._lga_real
    current._lga_shutdown()
    hiero.core._lga_statusbar_unblock = None
    return True


def _on_shutdown(event=None):
    """kShutdown: saca el intermediario para que el hilo propio termine antes de que el host cierre el frame server."""
    try:
        restore()
    except Exception:
        pass


def _register_shutdown():
    """Una sola vez por sesion, aunque el modulo se recargue: el registro vive en hiero.core."""
    if getattr(hiero.core, "_lga_statusbar_unblock_shutdown", None) is not None:
        return
    hiero.core.events.registerInterest("kShutdown", _on_shutdown)
    hiero.core._lga_statusbar_unblock_shutdown = _on_shutdown


def _has_gui():
    """Solo la sesion de Hiero/NKS con ventana: nunca procesos -t ni workers."""
    app = QtWidgets.QApplication.instance()
    if app is None or not isinstance(app, QtWidgets.QApplication):
        return False
    try:
        import hiero.ui

        return hiero.ui.mainWindow() is not None
    except Exception:
        return False


def _start_deferred(attempt=0):
    # Al importar desde el startup la ventana y la barra de estado todavia
    # pueden no existir. Sin ellas despues de los reintentos no es una sesion
    # con interfaz y no hay nada que cambiar.
    if not is_enabled():
        _reset_log()
        debug_print("apagado por {0}=0: la barra de estado queda como viene".format(ENV_SWITCH))
        return
    if not _has_gui() or _status_bar() is None:
        if attempt < START_RETRIES:
            QtCore.QTimer.singleShot(START_RETRY_MS, lambda: _start_deferred(attempt + 1))
        return
    _reset_log()
    try:
        proxy = install()
        if proxy is None:
            debug_print("la barra de estado no consulta al frame server o no tiene la forma esperada: no se cambia nada")
        else:
            _register_shutdown()
            debug_print(
                "instalado (pid {0}): la barra consulta al frame server ({1}) sin frenar la interfaz".format(
                    os.getpid(), type(proxy._lga_real).__name__
                )
            )
    except Exception:
        debug_print("Error instalando:\n" + traceback.format_exc())


if QtCore.QCoreApplication.instance() is not None:
    QtCore.QTimer.singleShot(0, _start_deferred)
