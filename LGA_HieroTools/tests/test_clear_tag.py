"""Clear Tag de Edit y de Rev Status: borra los tags de siempre y carga su script una vez."""

import ast
import contextlib
import importlib.machinery
import importlib.util
import os
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

from LGA_NKS_Shared.LGA_NKS_ActiveProject import clips_by_guid, is_open  # noqa: E402


class Effect:
    pass


class Clip:
    def __init__(self, name, tags, broken=False):
        self.name, self.kept, self.broken = name, list(tags), broken

    def guid(self):
        return "guid " + self.name

    def tags(self):
        return tuple(self.kept)

    def removeTag(self, tag):
        if self.broken:
            raise RuntimeError("no se puede")
        World.log.append((self.name, tag))
        self.kept.remove(tag)


class World:
    log = []

    def __init__(self):
        World.log = self.log = []

    @contextlib.contextmanager
    def beginUndo(self, name):  # Edit lo usa con `with`
        self.log.append("undo " + name)
        yield
        self.log.append("fin")


class FlowProject:
    """Rev Status llama a beginUndo() y endUndo()."""

    def __init__(self, log, sequence):
        self.log, self.sequences = log, lambda: [sequence]

    def beginUndo(self, name):
        self.log.append("undo " + name)

    def endUndo(self):
        self.log.append("fin")


def run(panel, selection, pack=ROOT, deleted=(), closed=False):
    """Corre Clear Tag con esa selección. Devuelve (lo que pasó, cargas, avisos)."""
    world = World()
    timeline = list(selection)
    track = types.SimpleNamespace(items=lambda: [c for c in timeline if not isinstance(c, Effect)])
    sequence = types.SimpleNamespace(guid=lambda: "101", videoTracks=lambda: [track], audioTracks=lambda: [])
    project = world if panel == "LGA_NKS_Edit_Panel.py" else FlowProject(world.log, sequence)
    tree = ast.parse((ROOT / panel).read_text(encoding="utf-8"))
    # Rev Status guarda los clips en el click y borra al terminar el Push.
    names = ("run_clear_tag_script", "selected_clips", "clear_tags")
    methods = [n for n in ast.walk(tree) if getattr(n, "name", "") in names]
    core = types.ModuleType("hiero.core")
    core.EffectTrackItem = Effect
    ui = types.ModuleType("hiero.ui")
    ui.activeSequence = lambda: sequence
    core.projects = lambda: [project]
    ui.getTimelineEditor = lambda _s: types.SimpleNamespace(selection=lambda: selection)
    hiero = types.ModuleType("hiero")
    hiero.core, hiero.ui = core, ui
    warnings, loads = [], []
    space = {
        "__file__": str(Path(pack) / panel), "os": os, "importlib": importlib, "hiero": hiero,
        "active_project": lambda: project, "is_open": is_open, "clips_by_guid": clips_by_guid, "get_active_project": lambda: project,
        "debug_print": warnings.append, "debug_print_b": warnings.append}
    exec(compile(ast.Module(body=methods, type_ignores=[]), panel, "exec"), space)
    real = importlib.machinery.SourceFileLoader.exec_module

    def counted(loader, module):
        loads.append(module.__name__)
        real(loader, module)

    modules = {"hiero": hiero, "hiero.core": core, "hiero.ui": ui}
    with mock.patch.dict(sys.modules, modules), \
         mock.patch.object(importlib.machinery.SourceFileLoader, "exec_module", counted):
        if "clear_tags" in space:
            selected = space["selected_clips"]()
            timeline[:] = [c for c in timeline if c not in deleted]  # mientras espera
            core.projects = lambda: [] if closed else [project]
            space["clear_tags"](None, project, *selected)
        else:
            space["run_clear_tag_script"](None)
    return world.log, loads.count("LGA_H_DeleteClipTags"), warnings


class ClearTagTest(unittest.TestCase):
    PANELS = ("LGA_NKS_Edit_Panel.py", "LGA_NKS_Flow_Panel.py")

    def test_mismos_tags_mismo_orden_y_una_carga(self):
        for panel in self.PANELS:
            with self.subTest(panel=panel):
                clips = [Clip("a", ["x", "y"]), Effect(), Clip("b", []), Clip("c", ["z"])]
                log, loads, warnings = run(panel, clips)
                self.assertEqual(
                    log, ["undo Run External Script", ("a", "x"), ("a", "y"), ("c", "z"), "fin"])
                self.assertEqual((loads, warnings), (1, []))

    def test_si_un_clip_falla_sigue_con_los_demas(self):
        for panel in self.PANELS:
            with self.subTest(panel=panel):
                log, _loads, warnings = run(panel, [Clip("a", ["x"], broken=True), Clip("b", ["y"])])
                self.assertEqual(log[1:], [("b", "y"), "fin"])
                self.assertEqual(len(warnings), 1)

    def test_un_clip_borrado_durante_la_espera_no_se_toca(self):
        gone, stays = Clip("a", ["x"]), Clip("b", ["y"])
        log, _loads, warnings = run("LGA_NKS_Flow_Panel.py", [gone, stays], deleted=[gone])
        self.assertEqual(log, ["undo Run External Script", ("b", "y"), "fin"])
        self.assertEqual((gone.kept, warnings), (["x"], []))

    def test_con_el_proyecto_cerrado_no_hace_nada(self):
        self.assertEqual(run("LGA_NKS_Flow_Panel.py", [Clip("a", ["x"])], closed=True), ([], 0, []))

    def test_sin_clips_no_carga_nada(self):
        for panel in self.PANELS:
            with self.subTest(panel=panel):
                self.assertEqual(run(panel, [Effect()])[1:], (0, []))

    def test_sin_el_script_avisa_y_cierra_el_undo(self):
        for panel in self.PANELS:
            with self.subTest(panel=panel):
                log, _loads, warnings = run(panel, [Clip("a", ["x"]), Clip("b", ["y"])], pack="Z:/no")
                self.assertEqual(log, ["undo Run External Script", "fin"])
                self.assertEqual(len(warnings), 1)


if __name__ == "__main__":
    unittest.main()
