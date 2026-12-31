"""
children(), findChildren() y findChild() leen memoria liberada si el recolector
de Python corre en el medio y destruye un widget que faltaba recorrer.

La caída se provoca de verdad, en un proceso aparte y sin pantalla, con el Qt de
Nuke 15 (el único que carga en el Python 3.10 del pack). Sin ese Nuke se saltea.
"""

import os
import subprocess
import sys
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
NUKE = Path("C:/Program Files/Nuke15.1v6")
CALLS = ("children", "findChildren", "findChild")

CHILD = r'''
import ctypes, gc, os, sys
nuke, pack, call, paused = sys.argv[1], sys.argv[2], sys.argv[3], sys.argv[4] == "paused"
delay = int(sys.argv[5])
ctypes.windll.kernel32.SetErrorMode(0x8003)  # sin cartel de Windows al caerse
os.add_dll_directory(nuke)
sys.path[:0] = [pack, nuke + "/pythonextensions/site-packages"]
os.environ.update(QT_PLUGIN_PATH=nuke + "/qtplugins", QT_QPA_PLATFORM="offscreen")
import shiboken2
from PySide2 import QtCore, QtWidgets
from LGA_NKS_Shared.LGA_QtAdapter_HieroTools import without_gc
app = QtWidgets.QApplication([])
gc.disable(); gc.collect(); gc.freeze()
# Sus hijos los crea Qt: todavía no tienen objeto Python.
parent = QtWidgets.QFileDialog(options=QtWidgets.QFileDialog.DontUseNativeDialog)
set_parent = getattr(ctypes.WinDLL(nuke + "/Qt5Widgets.dll"), "?setParent@QWidget@@QEAAXPEAV1@@Z")
set_parent.argtypes, set_parent.restype = [ctypes.c_void_p] * 2, None
for _ in range(6):
    # Le cambia el padre C++, como el windowManager de Hiero: el dueño sigue siendo
    # Python, y sin referencias lo destruye el recolector.
    orphan = QtWidgets.QWidget()
    set_parent(shiboken2.getCppPointer(orphan)[0], shiboken2.getCppPointer(parent)[0])
    orphan.setObjectName("orphan")  # findChild() lo lee, y ya no está
    orphan.me = orphan
    del orphan
function, args = {
    "children": (parent.children, ()),
    "findChildren": (
        parent.findChildren, (QtWidgets.QWidget, QtCore.QRegularExpression("^none"))),
    "findChild": (parent.findChild, (QtWidgets.QSplitter, "none")),
}[call]
gc.set_threshold(gc.get_count()[0] + delay, 1000, 1000)
gc.enable()
found = without_gc(function, *args) if paused else function(*args)
assert gc.isenabled()
gc.disable()
if call == "children":
    assert all(shiboken2.isValid(child) for child in found)
sys.stdout.write("ok"); sys.stdout.flush()
os._exit(0)
'''


@unittest.skipUnless(
    sys.platform == "win32" and sys.version_info[:2] == (3, 10) and NUKE.is_dir(),
    "hace falta el Qt de Nuke 15.1v6 y Python 3.10")
class GcChildrenTest(unittest.TestCase):
    def outcomes(self, mode):
        """Por llamada, cómo terminó con el recolector corriendo en distintos momentos."""
        runs = {
            (call, delay): subprocess.Popen(
                [sys.executable, "-B", "-c", CHILD, str(NUKE), str(ROOT), call, mode, str(delay)],
                stdout=subprocess.PIPE, stderr=subprocess.PIPE, cwd=str(ROOT), env=dict(os.environ))
            for call in CALLS for delay in (0, 1, 2)}
        results = {call: [] for call in CALLS}
        for (call, _delay), process in runs.items():
            out, err = process.communicate(timeout=60)
            crashed = process.returncode & 0xFFFFFFFF == 0xC0000005
            self.assertTrue(crashed or out == b"ok", err.decode("utf-8", "replace")[-800:])
            results[call].append("caída" if crashed else "ok")
        return results

    def test_sin_pausa_se_cae(self):
        for call, results in self.outcomes("direct").items():
            self.assertIn("caída", results, call)

    def test_con_la_pausa_no(self):
        for call, results in self.outcomes("paused").items():
            self.assertEqual(results, ["ok"] * 3, call)


if __name__ == "__main__":
    unittest.main()
