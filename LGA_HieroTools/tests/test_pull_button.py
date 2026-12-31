"""
El boton Pull Status dice en que anda el Pull y vuelve siempre a su texto. Sin Nuke.
"""

import ast
import unittest
from pathlib import Path

PANEL = Path(__file__).resolve().parents[1] / "LGA_NKS_Flow_Panel.py"
NAMES = {"run_FPT_pull", "run_FPT_pull_with_deselect", "_run_pull"}


class Button:
    def __init__(self):
        self.label, self.painted, self.alive = "Pull Status", [], True

    def text(self):
        return self.label

    def setText(self, text):
        self.label = text

    def repaint(self):
        self.painted.append(self.label)


def panel(pull):
    """Los metodos reales del panel, con `pull` en lugar de FPT_Hiero()."""
    tree = ast.parse(PANEL.read_text(encoding="utf-8-sig"))
    cls = next(n for n in tree.body if getattr(n, "name", "") == "ColorChangeWidget")
    cls.body, cls.bases = [n for n in cls.body if getattr(n, "name", "") in NAMES], []
    ns = {"is_widget_alive": lambda b: b.alive,
          "debug_print": lambda *a, **k: None}
    exec(compile(ast.Module(body=[cls], type_ignores=[]), str(PANEL), "exec"), ns)
    widget = ns["ColorChangeWidget"]()
    widget._load_pull_module = lambda: type("Pull", (), {"FPT_Hiero": staticmethod(pull)})
    return widget


class PullButtonTest(unittest.TestCase):
    def test_avisa_cada_etapa_y_vuelve_a_su_texto(self):
        for method, force in (("run_FPT_pull_with_deselect", True), ("run_FPT_pull", False)):
            button, seen = Button(), []

            def pull(force_all_clips, stage, undo):
                seen.append((force_all_clips, button.label, undo))
                stage("Applying...")
                stage("")
                seen.append(button.label)

            getattr(panel(pull), method)(button)
            self.assertEqual(seen, [(force, "Reading...", True), "Pull Status"])
            self.assertEqual(button.painted[:3], ["Reading...", "Applying...", "Pull Status"])
            self.assertEqual(button.label, "Pull Status")

    def test_con_un_error_tambien_vuelve(self):
        button = Button()

        def pull(force_all_clips, stage, undo):
            stage("Applying...")
            raise ValueError

        panel(pull).run_FPT_pull(button)
        self.assertEqual(button.label, "Pull Status")

    def test_si_el_boton_ya_no_existe_no_se_toca(self):
        button = Button()

        def pull(force_all_clips, stage, undo):
            button.alive = False
            stage("Applying...")

        panel(pull).run_FPT_pull(button)
        self.assertEqual(button.painted, ["Reading..."])


if __name__ == "__main__":
    unittest.main()
