"""
Remote Nav (LGA_NKS_RemoteNav): el arranque del server que deja a PipeSync
pedirle a NKS que vaya a un shot.

Lo que tiene que seguir siendo cierto:
  - con LGA_HIEROTOOLS_REMOTENAV=0 en el entorno la sesion no arranca el
    server, no programa reintentos y no toca el log (lo comparte con la sesion
    que si atiende los pedidos);
  - sin la variable, o con cualquier otro valor, el arranque sigue igual:
    espera a que haya ventana y arranca una sola vez.

El modulo importa hiero y el adapter de Qt: se carga con stubs, sin abrir el
host.
"""

import importlib.util
import os
import shutil
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = ROOT / "LGA_NKS_RemoteNav.py"


class Session:
    """El modulo recien cargado, con el Hiero y el Qt falsos de una sesion."""

    def __init__(self, log_path):
        self.window = object()   # lo que devuelve hiero.ui.mainWindow()
        self.single_shots = []   # (ms, callback) de QTimer.singleShot
        self.console = []        # lo que el modulo manda a la consola del host
        session = self

        class QObject:
            def __init__(self, parent=None):
                self._parent = parent

        class Timer(QObject):
            @staticmethod
            def singleShot(ms, callback):
                session.single_shots.append((ms, callback))

        class Application:
            @classmethod
            def instance(cls):
                return session.app

        self.app = Application()
        self.core = types.ModuleType("hiero.core")
        self.ui = types.ModuleType("hiero.ui")
        self.ui.mainWindow = lambda: self.window
        hiero = types.ModuleType("hiero")
        hiero.core, hiero.ui = self.core, self.ui

        adapter = types.ModuleType("LGA_NKS_Shared.LGA_QtAdapter_HieroTools")
        # Sin QCoreApplication al importar: el modulo no se autoarranca.
        adapter.QtCore = types.SimpleNamespace(
            QObject=QObject, QTimer=Timer, QCoreApplication=types.SimpleNamespace(instance=lambda: None)
        )
        adapter.QtNetwork = types.SimpleNamespace()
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
        spec = importlib.util.spec_from_file_location("remote_nav_under_test", str(MODULE_PATH))
        self.module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.module)
        self.module.LOG_PATH = log_path  # el test no escribe en el .log real de la tool
        self.module.console_print = self.console.append
        self.starts = []
        self.module.start_server = lambda: self.starts.append(1)

    def close(self):
        for name, previous in self._saved.items():
            if previous is None:
                sys.modules.pop(name, None)
            else:
                sys.modules[name] = previous


class RemoteNavStartTest(unittest.TestCase):
    def setUp(self):
        self.root = tempfile.mkdtemp(prefix="lga_remotenav_test_")
        self.log_path = os.path.join(self.root, "logs", "DebugPy_RemoteNav.log")
        self.s = Session(self.log_path)
        self.switch = self.s.module.ENV_SWITCH

    def tearDown(self):
        self.s.close()
        shutil.rmtree(self.root, ignore_errors=True)

    def _env(self, value):
        env = {k: v for k, v in os.environ.items() if k != self.switch}
        if value is not None:
            env[self.switch] = value
        return mock.patch.dict(os.environ, env, clear=True)

    def test_el_nombre_de_la_variable_no_cambia(self):
        # Lo pone quien lanza la sesion oculta: si cambia aca, deja de apagarse.
        self.assertEqual(self.switch, "LGA_HIEROTOOLS_REMOTENAV")

    def test_con_la_variable_en_cero_no_arranca_ni_toca_el_log(self):
        with self._env("0"):
            self.s.module._start_deferred()
        self.assertEqual(self.s.starts, [])
        self.assertEqual(self.s.single_shots, [], "no tiene que quedar reintentando")
        self.assertFalse(os.path.exists(self.log_path), "el log es de la sesion que si atiende")
        self.assertEqual(len(self.s.console), 1)
        self.assertIn(self.switch, self.s.console[0])

    def test_con_espacios_alrededor_tambien_apaga(self):
        with self._env(" 0 "):
            self.s.module._start_deferred()
        self.assertEqual(self.s.starts, [])

    def test_sin_la_variable_arranca_una_vez(self):
        with self._env(None):
            self.s.module._start_deferred()
        self.assertEqual(self.s.starts, [1])
        self.assertEqual(self.s.console, [])
        self.assertTrue(os.path.exists(self.log_path), "el arranque normal reinicia su log")

    def test_otro_valor_no_apaga(self):
        for value in ("1", "", "no", "false"):
            with self.subTest(value=value):
                self.s.starts[:] = []
                with self._env(value):
                    self.s.module._start_deferred()
                self.assertEqual(self.s.starts, [1])

    def test_sin_ventana_reintenta_y_no_arranca(self):
        self.s.window = None
        with self._env(None):
            self.s.module._start_deferred()
        self.assertEqual(self.s.starts, [])
        self.assertEqual(len(self.s.single_shots), 1)
        self.assertEqual(self.s.single_shots[0][0], self.s.module.START_RETRY_MS)


if __name__ == "__main__":
    unittest.main()
