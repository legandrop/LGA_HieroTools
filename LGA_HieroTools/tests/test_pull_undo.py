"""
FPT_Hiero(): sin un timeline de un proyecto abierto no escribe, y no deja undos vacios
cuando no hay datos. Sin Nuke.
"""

import ast
import contextlib
import types
import unittest
from pathlib import Path

PULL = (
    Path(__file__).resolve().parents[1] / "LGA_NKS_Flow_Rev_Panel_py" / "LGA_NKS_Flow_Pull.py"
)


class Project:
    def __init__(self, calls):
        self.calls = calls

    def beginUndo(self, name):
        self.calls.append("begin " + name)

    def endUndo(self):
        self.calls.append("end")


class PullUndoTest(unittest.TestCase):
    def setUp(self):
        self.calls = []
        self.project = Project(self.calls)
        self.sequence = types.SimpleNamespace(project=lambda: self.project)
        self.open = [Project(self.calls), self.project]
        self.main = "app"
        self.error = None

    def pull(self, **kwargs):
        def run(force_all_clips, data):
            self.calls.append("run")
            if self.error:
                raise self.error
            return lambda: self.calls.append("show")

        tree = ast.parse(PULL.read_text(encoding="utf-8-sig"))
        tree.body = [
            n for n in tree.body if getattr(n, "name", "") in ("FPT_Hiero", "_timeline_project")
        ]
        data = types.SimpleNamespace(
            main=self.main, reasons=["reason"], close=lambda: self.calls.append("close")
        )
        ns = {
            "hiero": types.SimpleNamespace(
                ui=types.SimpleNamespace(activeSequence=lambda: self.sequence),
                core=types.SimpleNamespace(projects=lambda: self.open),
            ),
            "TimelineData": lambda targets: self.calls.append("read") or data,
            "resolve_timeline_targets": list,
            "project_scope": lambda target: contextlib.nullcontext(),
            "show_warning": lambda _p, _t, text: self.calls.append(text),
            "_run_pull": run,
        }
        exec(compile(tree, str(PULL), "exec"), ns)
        ns["FPT_Hiero"](stage=lambda text: self.calls.append("[%s]" % text), **kwargs)

    def test_un_undo_en_el_proyecto_del_timeline_y_cerrado_antes_de_mostrar(self):
        self.open[0].beginUndo = self.fail
        self.pull(undo=True)
        self.assertEqual(self.calls, [
            "read", "[Applying...]", "begin Run External Script", "run", "end", "[]", "show",
        ])

    def test_si_el_llamador_abrio_el_undo_no_se_anida(self):
        self.pull()
        self.assertEqual(self.calls, ["read", "[Applying...]", "run", "[]", "show"])

    def test_sin_timeline_de_un_proyecto_abierto_avisa_y_no_lee_ni_escribe(self):
        text = "There is no open timeline.\n\nNothing was changed."
        closed = types.SimpleNamespace(project=lambda: Project(self.calls))
        orphan = types.SimpleNamespace(project=lambda: None)
        for sequence in (None, closed, orphan):
            self.calls.clear()
            self.sequence = sequence
            self.pull(undo=True)
            self.assertEqual(self.calls, ["[]", text])

    def test_sin_datos_no_queda_un_undo_vacio(self):
        self.main = None
        self.pull(undo=True)
        self.assertEqual(self.calls, ["read", "close", "[]", "reason"])

    def test_con_un_error_el_undo_se_cierra(self):
        self.error = ValueError()
        with self.assertRaises(ValueError):
            self.pull(undo=True)
        self.assertEqual(self.calls[-3:], ["begin Run External Script", "run", "end"])


if __name__ == "__main__":
    unittest.main()
