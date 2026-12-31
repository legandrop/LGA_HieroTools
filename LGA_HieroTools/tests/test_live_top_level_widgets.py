"""
live_top_level_widgets(): el recolector de Python no corre mientras PySide arma
la lista de ventanas, y queda como estaba. Ninguna tool la pide por su cuenta.

Sin Nuke: QApplication es falsa. El crash en si no se puede reproducir aca.
"""

import ast
import gc
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
ADAPTER = ROOT / "LGA_NKS_Shared" / "LGA_QtAdapter_HieroTools.py"
SKIP = {"tests", "OIIO_Win", "OIIO_Mac", ".git", ".claude"}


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
            "QtWidgets": types.SimpleNamespace(QApplication=application)}
        tree = ast.parse(ADAPTER.read_text(encoding="utf-8-sig"))
        wanted = {"live_top_level_widgets", "iter_live_widgets"}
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
