"""
El proyecto sale de la secuencia activa y no de projects()[0] ni [-1]. Sin Nuke.
"""

import ast
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from LGA_NKS_Shared.LGA_NKS_ActiveProject import active_project, clips_by_guid, is_open  # noqa: E402

FILES = (
    "LGA_NKS_Flow_Panel.py",
    "LGA_NKS_Edit_Panel.py",
    "LGA_NKS_Edit_Panel_py/LGA_NKS_Reconnect.py",
    "LGA_NKS_Edit_Panel_py/LGA_NKS_SetShotName.py",
    "LGA_NKS_Review_Panel_py/LGA_NKS_RevealInExplorer.py",
    "LGA_NKS_Shared/LGA_NKS_SelfReplaceClip.py",
)


def owner(project):
    return types.SimpleNamespace(project=lambda: project)


class ActiveProjectTest(unittest.TestCase):
    def run_with(self, projects, sequence, call=active_project):
        core = types.ModuleType("hiero.core")
        core.projects = lambda: tuple(projects)
        ui = types.ModuleType("hiero.ui")
        ui.activeSequence = lambda: sequence
        hiero = types.ModuleType("hiero")
        hiero.core, hiero.ui = core, ui
        with mock.patch.dict(sys.modules, {"hiero": hiero, "hiero.core": core, "hiero.ui": ui}):
            return call()

    def test_el_de_la_secuencia_este_donde_este(self):
        for projects in (["A", "B", "C"], ["B", "A", "C"], ["A", "C", "B"], ["B"]):
            self.assertEqual(self.run_with(projects, owner("B")), "B")

    def test_sin_secuencia_o_con_una_de_un_proyecto_cerrado(self):
        for sequence in (None, owner(None), owner("cerrado")):
            self.assertEqual(self.run_with(["A", "B"], sequence), "A")
            self.assertIsNone(self.run_with([], sequence))

    def test_is_open(self):
        for project, expected in (("A", True), ("cerrado", False), (None, False)):
            self.assertIs(self.run_with(["A", "B"], None, lambda: is_open(project)), expected)

    def test_los_clips_del_click_que_siguen_en_su_timeline(self):
        def clip(name):
            return types.SimpleNamespace(guid=lambda: name)

        def track(*names):
            return types.SimpleNamespace(items=lambda: [clip(n) for n in names])

        def sequence(name, video, audio):
            return types.SimpleNamespace(guid=lambda: name, videoTracks=lambda: video, audioTracks=lambda: audio)

        project = types.SimpleNamespace(sequences=lambda: [
            sequence("otra", [track("d")], []), sequence("101", [track("a", "b"), track("c")], [track("s")])])

        def names(projects, sequence_guid, guids):
            return self.run_with(projects, None, lambda: [
                c.guid() for c in clips_by_guid(project, sequence_guid, guids)])

        self.assertEqual(names([project], "101", ["s", "c", "borrado", "a"]), ["s", "c", "a"])
        self.assertEqual(names([project], "101", ["d"]), [])
        self.assertEqual(names([project], "sin timeline", ["a"]), [])
        self.assertEqual(names(["otro"], "101", ["a"]), [])

    def test_nadie_elige_por_posicion(self):
        """Ni projects()[0] ni projects = projects(); projects[-1]."""
        for name in FILES:
            tree = ast.parse((ROOT / name).read_text(encoding="utf-8-sig"))
            calls = [n.lineno for n in ast.walk(tree)
                     if isinstance(n, ast.Attribute) and n.attr == "projects"]
            self.assertEqual(calls, [], name)


if __name__ == "__main__":
    unittest.main()
