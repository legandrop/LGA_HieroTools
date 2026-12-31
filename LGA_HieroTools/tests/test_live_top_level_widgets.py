"""
without_gc() y lo que lo usa: el recolector de Python no corre mientras PySide
arma una lista de widgets, y queda como estaba. Las busquedas en ventanas de
Hiero pasan todas por ahi.

Sin Nuke: QApplication es falsa. La caida en si se reproduce en test_gc_children.py.
"""

import ast
import gc
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ADAPTER = ROOT / "LGA_NKS_Shared" / "LGA_QtAdapter_HieroTools.py"
# Estas buscan solo adentro de su propia ventana, recien armada por la tool.
OWN_WINDOW = {
    "LGA_NKS_Wasabi_PolicyUnassign_CompletedShots.py", "LGA_import_shots.py",
    "LGA_import_shots_bulk.py", "LGA_NKS_Flow_Shot_info.py", "LGA_NKS_Projects_Panel.py",
    "LGA_NKS_ProjectDrop_Dialog.py", "LGA_NKS_TrackNames_Section.py", "LGA_NKS_ShotMarks.py",
    "LGA_NKS_ShotMarks_Nav.py", "LGA_UI_Style_HieroTools.py"}
# find_host_windows() pausa el recolector durante todo _search() (test_host_windows.py).
OWN_PAUSE = {"LGA_NKS_HostWindows.py": "_search"}
SKIP = {"tests", "OIIO_Win", "OIIO_Mac", ".git", ".claude"}


class Node:
    """Un widget con hijos. Anota si el recolector corria al pedirlos."""

    def __init__(self, name, *kids, error=False):
        self.name, self.kids, self.error, self.during = name, kids, error, []

    def children(self):
        self.during.append(gc.isenabled())
        if self.error:
            raise RuntimeError("Qt")
        return list(self.kids)


class LiveTopLevelWidgetsTest(unittest.TestCase):
    def setUp(self):
        self.addCleanup(gc.enable)
        self.app, self.during, self.error = object(), [], None

        def top_level():
            self.during.append(gc.isenabled())
            if self.error:
                raise self.error
            return ["viva", "muerta", "otra"]

        application = types.SimpleNamespace(
            instance=lambda: self.app, topLevelWidgets=top_level)
        self.ns = {
            "gc": gc, "is_widget_alive": lambda w: w != "muerta",
            "iter_live_children": lambda w: [w, w + "/hijo"],
            "QtWidgets": types.SimpleNamespace(QApplication=application, QWidget=Node)}
        tree = ast.parse(ADAPTER.read_text(encoding="utf-8-sig"))
        wanted = {"without_gc", "live_top_level_widgets", "iter_live_widgets"}
        body = [n for n in tree.body if getattr(n, "name", "") in wanted]
        exec(compile(ast.Module(body=body, type_ignores=[]), str(ADAPTER), "exec"), self.ns)

    def test_pausa_y_vuelve(self):
        for enabled in (True, False):
            for error in (None, RuntimeError("Qt")):
                with self.subTest(enabled=enabled, error=error):
                    gc.enable() if enabled else gc.disable()
                    self.error, self.during[:] = error, []
                    found = self.ns["live_top_level_widgets"]()
                    self.assertEqual(found, [] if error else ["viva", "otra"])
                    self.assertEqual(self.during, [False])
                    self.assertEqual(gc.isenabled(), enabled)

    def test_sin_aplicacion(self):
        self.app = None
        self.assertEqual(self.ns["live_top_level_widgets"](), [])

    def test_el_generador_suspendido_no_lo_deja_apagado(self):
        widgets = self.ns["iter_live_widgets"]()
        self.assertEqual(next(widgets), "viva")
        self.assertEqual(self.during, [False])
        self.assertTrue(gc.isenabled())
        self.assertEqual(list(widgets), ["viva/hijo", "otra", "otra/hijo"])
        self.assertEqual(list(self.ns["iter_live_widgets"](True)), ["viva", "otra"])

    def test_iter_live_children(self):
        """Mismo recorrido en anchura, y la pausa no queda puesta entre widgets."""
        tree = ast.parse(ADAPTER.read_text(encoding="utf-8-sig"))
        body = [n for n in tree.body if getattr(n, "name", "") == "iter_live_children"]
        exec(compile(ast.Module(body=body, type_ignores=[]), str(ADAPTER), "exec"), self.ns)
        leaf, broken = Node("hoja"), Node("roto", Node("no se ve"), error=True)
        root = Node("raiz", Node("a", leaf), "un QObject", broken)
        for enabled in (True, False):
            gc.enable() if enabled else gc.disable()
            names = []
            for widget in self.ns["iter_live_children"](root):
                self.assertEqual(gc.isenabled(), enabled)
                names.append(widget.name)
            self.assertEqual(names, ["raiz", "a", "roto", "hoja"])
        self.assertEqual({flag for n in (root, leaf, broken) for flag in n.during}, {False})

    def test_nadie_busca_en_ventanas_de_hiero_sin_la_pausa(self):
        direct = []
        for path in ROOT.rglob("*.py"):
            parts = set(path.relative_to(ROOT).parts)
            if path.name in OWN_WINDOW or parts & (SKIP | {"exploracion", "boto3", "botocore"}):
                continue
            text = path.read_text(encoding="utf-8-sig", errors="replace")
            if "children()" in text or "findChild" in text:
                body = [n for n in ast.parse(text).body
                        if getattr(n, "name", "") != OWN_PAUSE.get(path.name)]
                direct += ["%s:%d" % (path.name, n.lineno) for top in body for n in ast.walk(top)
                           if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                           and n.func.attr in ("children", "findChildren", "findChild")]
        self.assertEqual(direct, [])

    def test_nadie_llama_a_top_level_widgets_directo(self):
        direct = []
        for path in ROOT.rglob("*.py"):
            if path == ADAPTER or SKIP & set(path.relative_to(ROOT).parts):
                continue
            text = path.read_text(encoding="utf-8-sig", errors="replace")
            if "topLevelWidgets" in text:
                direct += ["%s:%d" % (path.name, n.lineno) for n in ast.walk(ast.parse(text))
                           if isinstance(n, ast.Call) and isinstance(n.func, ast.Attribute)
                           and n.func.attr == "topLevelWidgets"]
        self.assertEqual(direct, [])


if __name__ == "__main__":
    unittest.main()
