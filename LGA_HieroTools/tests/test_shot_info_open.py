"""Abrir el Shot Info: el modulo se carga una vez y queda como recien cargado."""

import os
import tempfile
import unittest
from pathlib import Path
from unittest import mock

import test_shotsync_flows as flows  # instala los Qt y hiero de mentira

import LGA_NKS_Shared.LGA_NKS_ShotInfoOnReview as entry

SOURCE = """
import builtins
builtins._cargas.append(1)
window = None
sesiones = 0
fails = False

def start_session():
    global sesiones, window
    sesiones += 1
    window = None

def main(task_name=None, align_left=False, activate=True):
    global window
    if not fails:
        window = (task_name, align_left, activate)
"""


class ShotInfoOpenTest(unittest.TestCase):
    def setUp(self):
        import builtins

        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "shot_info.py"
        self.path.write_text(SOURCE, encoding="utf-8")
        builtins._cargas = self.loads = []
        self.addCleanup(lambda: delattr(builtins, "_cargas"))
        for name, value in (
            ("_SHOT_INFO_PATH", str(self.path)), ("LOG_PATH", str(Path(folder.name) / "x.log")),
            ("_module", None), ("_module_key", None), ("_current_window", None),
        ):
            patch = mock.patch.object(entry, name, value)
            patch.start()
            self.addCleanup(patch.stop)

    def open(self, task):
        entry._current_window = None  # la ventana anterior se cerro
        return entry.open_shot_info("Pull", task_name=task)

    def test_loads_once_and_starts_clean_each_time(self):
        self.assertEqual(self.open("comp"), ("comp", True, False))
        self.assertEqual(self.open("roto"), ("roto", True, False))
        self.assertEqual((len(self.loads), entry._module.sesiones), (1, 1))

    def test_an_edited_file_is_loaded_again(self):
        self.open("comp")
        self.path.write_text(SOURCE + "# mas\n", encoding="utf-8")
        self.open("comp")
        self.assertEqual(len(self.loads), 2)

    def test_an_opening_that_fails_does_not_return_the_old_window(self):
        self.open("comp")
        entry._module.fails = True
        self.assertIsNone(self.open("roto"))


class StartSessionTest(unittest.TestCase):
    def test_colors_and_log_are_fresh(self):
        info = flows._load_module("info_session", flows.REV_DIR / "LGA_NKS_Flow_Shot_info.py")
        self.addCleanup(lambda: info._stop_previous_listener(info.debug_logger))
        log = Path(info._stop_previous_listener.__code__.co_filename).parents[1] / "logs"
        info.window, info.script_start_time = object(), 5.0
        info.debug_print("linea de la apertura anterior")
        with mock.patch.object(info, "load_flow_users", lambda **_k: [
            {"name": "Ana", "color": "#112233", "wasabi_user": ""}]):
            info.start_session()
        self.assertEqual(info._USER_COLORS, {"ana": "#112233"})
        self.assertIsNone(info.window)
        self.assertIsNone(info.script_start_time)
        text = (log / "DebugPy_FlowShotInfo.log").read_text(encoding="utf-8")
        self.assertNotIn("anterior", text)


if __name__ == "__main__":
    unittest.main()
