"""
El log del Pull escribe cada linea en el momento: el archivo es el mismo de antes y
no se pierde nada si Nuke se cierra de golpe. Sin Nuke.
"""

import ast
import logging
import os
import re
import subprocess
import sys
import tempfile
import threading
import time
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FLOW_PULL = ROOT / "LGA_NKS_Flow_Rev_Panel_py" / "LGA_NKS_Flow_Pull.py"
NAMES = {"setup_debug_logging", "_stop_previous_listener", "_write_log_line", "debug_print"}


def load(folder):
    """El log de un Pull, como cuando el Flow Panel vuelve a cargar el modulo."""
    body = [n for n in ast.parse(FLOW_PULL.read_text(encoding="utf-8-sig")).body
            if getattr(n, "name", "") in NAMES]
    ns = {"os": os, "time": time, "logging": logging, "DEBUG": True, "DEBUG_PRINT_CONSOLE": False,
          "script_start_time": None, "__file__": os.path.join(folder, "panel", "pull.py")}
    exec(compile(ast.Module(body=body, type_ignores=[]), str(FLOW_PULL), "exec"), ns)
    ns["debug_logger"] = ns["setup_debug_logging"]()
    return ns


def log_path(folder):
    return os.path.join(folder, "logs", "debugPy_FlowPull.log")


class PullLogTest(unittest.TestCase):
    def setUp(self):
        tmp = tempfile.TemporaryDirectory()
        self.addCleanup(tmp.cleanup)
        self.folder = tmp.name
        os.makedirs(os.path.join(self.folder, "panel"))
        self.addCleanup(self.close)

    def close(self):
        handle = getattr(logging.getLogger("debug_logger"), "_lga_pull_file", None)
        if handle:
            handle.close()

    def read(self):
        with open(log_path(self.folder), "rb") as handle:
            return handle.read()

    def test_mismo_formato_y_disponible_en_el_momento(self):
        ns = load(self.folder)
        ns["script_start_time"] = time.time() - 2
        ns["debug_print"]("clip", 3, "100% ñ {x}")
        ns["debug_print"]("dos\nlineas \ud800")
        header, rest = self.read().split(b"\n", 1)
        self.assertRegex(header.decode(), r"^Fecha: \d{4}-\d\d-\d\d \d\d:\d\d:\d\d$")
        text = rest.decode("utf-8")
        eol = re.escape(os.linesep)
        self.assertRegex(text, r"^\[2\.\d{3}s\] clip 3 100% ñ \{x\}" + eol + r"\[2\.\d{3}s\] dos"
                         + eol + r"lineas \\ud800" + eol + "$")

    def test_no_se_pierde_nada_si_el_proceso_muere(self):
        code = ("import os, sys; sys.path.insert(0, %r); import test_pull_log as t\n"
                "ns = t.load(%r)\n"
                "for i in range(5000): ns['debug_print']('linea', i)\n"
                "os._exit(3)\n" % (str(Path(__file__).parent), self.folder))
        done = subprocess.run([sys.executable, "-B", "-c", code])
        self.assertEqual(done.returncode, 3)
        lines = self.read().decode().splitlines()[1:]
        self.assertEqual([l.split("] ")[1] for l in lines], ["linea %d" % i for i in range(5000)])

    def test_otro_pull_empieza_de_cero_y_el_anterior_escribe_ahi(self):
        old = load(self.folder)
        old["debug_print"]("primero")
        new = load(self.folder)
        new["debug_print"]("segundo")
        old["debug_print"]("la ventana vieja se cierra")
        text = self.read().decode()
        self.assertNotIn("primero", text)
        self.assertLess(text.index("segundo"), text.index("la ventana vieja se cierra"))

    def test_los_hilos_no_mezclan_lineas_ni_dejan_hilos(self):
        before = threading.active_count()
        ns = load(self.folder)
        self.assertEqual(threading.active_count(), before)
        threads = [threading.Thread(target=lambda n=n: [ns["debug_print"]("hilo%d" % n * 9)
                                                        for _ in range(300)]) for n in range(4)]
        for thread in threads:
            thread.start()
        for thread in threads:
            thread.join()
        lines = self.read().decode().splitlines()[1:]
        self.assertEqual(len(lines), 1200)
        for line in lines:
            self.assertRegex(line, r"^\[\d+\.\d{3}s\] (hilo\d)\1{8}$")

    def test_sin_poder_escribir_el_pull_sigue(self):
        ns = load(self.folder)
        logging.getLogger("debug_logger")._lga_pull_file.close()
        ns["debug_print"]("no revienta")


if __name__ == "__main__":
    unittest.main()
