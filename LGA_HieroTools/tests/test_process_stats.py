"""
Cuenta de hilos de LGA_NKS_ProcessStats (la que va al log de Pull, Push y
Convert to DWAA como `hilos_python`).

Lo que tiene que seguir siendo cierto:
  - un hilo que creo Python se cuenta mientras vive;
  - un hilo que Python NO creo (un QThread, un hilo de render de NKS) no se
    cuenta, aunque haya corrido codigo Python. threading.active_count() si lo
    cuenta, y lo sigue contando cuando el hilo ya termino: asi el numero subia
    solo con cada Pull y parecia una fuga de hilos que no habia;
  - process_stats() nunca levanta una excepcion.
"""

import _thread
import importlib.util
import re
import threading
import unittest
from pathlib import Path


SOURCE = (
    Path(__file__).resolve().parents[1] / "LGA_NKS_Shared" / "LGA_NKS_ProcessStats.py"
)


def _load_module():
    spec = importlib.util.spec_from_file_location("lga_process_stats_under_test", SOURCE)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


class PythonThreadCountTest(unittest.TestCase):
    def setUp(self):
        self.stats = _load_module()

    def test_hilo_de_python_se_cuenta_mientras_vive(self):
        before = self.stats.python_thread_count()
        release = threading.Event()
        worker = threading.Thread(target=release.wait, args=(10,), daemon=True)
        worker.start()
        try:
            self.assertEqual(self.stats.python_thread_count(), before + 1)
        finally:
            release.set()
            worker.join(10)
        self.assertEqual(self.stats.python_thread_count(), before)

    def test_hilo_ajeno_no_se_cuenta(self):
        before = self.stats.python_thread_count()
        active_before = threading.active_count()
        registered = threading.Event()
        release = threading.Event()

        def foreign():
            # Lo mismo que hace logging desde un hilo ajeno: preguntar por el
            # hilo actual. Python anota un _DummyThread para este hilo.
            threading.current_thread()
            registered.set()
            release.wait(10)

        _thread.start_new_thread(foreign, ())
        self.assertTrue(registered.wait(10))
        try:
            # La cuenta de Python si lo suma: es la que engañaba.
            self.assertEqual(threading.active_count(), active_before + 1)
            self.assertEqual(self.stats.python_thread_count(), before)
        finally:
            release.set()

    def test_process_stats_tiene_el_formato_del_log(self):
        text = self.stats.process_stats()
        self.assertRegex(text, r"^handles=(\d+|\?) hilos_python=\d+$")
        counted = int(re.search(r"hilos_python=(\d+)", text).group(1))
        self.assertEqual(counted, self.stats.python_thread_count())

    def test_sin_dummy_thread_cuenta_todo(self):
        # Si una version de Python no trae threading._DummyThread, la cuenta
        # cae a todos los hilos en vez de fallar.
        original = threading._DummyThread
        try:
            del threading._DummyThread
            self.assertEqual(self.stats.python_thread_count(), len(threading.enumerate()))
        finally:
            threading._DummyThread = original


if __name__ == "__main__":
    unittest.main()
