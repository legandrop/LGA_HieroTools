"""Replace Clip y Self ReplaceClip: el clip nuevo queda en el bin del original. Sin Nuke."""

import contextlib
import importlib.util
import itertools
import logging.handlers  # antes de los modulos falsos, para poder reemplazar QueueListener
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path.insert(0, str(ROOT))

REPLACE = ROOT / "LGA_NKS_Edit_Panel_py" / "LGA_NKS_ReplaceClip.py"
SELF = ROOT / "LGA_NKS_Shared" / "LGA_NKS_SelfReplaceClip.py"
OLD, NEW = "C:/m/SHOT_comp_v001.exr", "C:/m/SHOT_comp_v002.exr"


class Node:
    """Lo comun de Bin y BinItem. Cada objeto de Python es distinto, como en Hiero: se compara por guid()."""

    numbers = itertools.count()

    def __init__(self, name):
        self._name, self._guid, self.parent = name, next(self.numbers), None

    def name(self):
        return self._name

    def guid(self):
        return self._guid


class Bin(Node):
    def __init__(self, name, *children):
        super().__init__(name)
        self.children, self.broken, self.undo = [], False, None
        for child in children:
            self.children.append(child)
            child.parent = self

    def root(self):
        return self if self.parent is None else self.parent.root()

    def items(self):
        return tuple(self.children)

    def parentBin(self):
        # el del bin raiz es el proyecto, que no tiene parentBin(). Medido en NKS 17
        return self.undo if self.parent is None else self.parent

    def changed(self):
        undo = self.root().undo
        if undo is not None and not undo.open:
            raise AssertionError("cambio fuera del undo")

    def addItem(self, item):
        self.changed()
        if self.broken:
            raise RuntimeError("no se puede agregar")
        assert item.parent is None, "el item sigue en otro bin"
        self.children.append(item)
        item.parent = self

    def removeItem(self, item):
        self.changed()
        self.children.remove(item)
        item.parent = None


class BinItem(Node):
    """Hace tambien de Clip y de MediaSource."""

    def __init__(self, path, versions=1):
        stem = path.rsplit("/", 1)[-1].split(".")[0]
        super().__init__(stem.rsplit("_v", 1)[0])  # el BinItem no lleva la version; el clip si
        self.path, self.versions, self._color = path, versions, None
        self.clip = types.SimpleNamespace(
            name=lambda: stem, binItem=lambda: self, mediaSource=lambda: self, sourceIn=lambda: 0,
            sourceOut=lambda: 9, framerate=lambda: types.SimpleNamespace(toFloat=lambda: 25.0), format=lambda: None)

    def parentBin(self):
        if self.parent is None:
            raise RuntimeError("Object does not have a parent bin")
        return self.parent

    def color(self):
        return self._color

    def setColor(self, color):
        self._color = color

    def fileinfos(self):
        return [types.SimpleNamespace(filename=lambda: self.path)]

    def isMediaPresent(self):
        return True

    def startTime(self):
        return 1001

    def duration(self):
        return 10

    width = height = duration


class TrackItem:
    def __init__(self, project, item):
        self.project, self.item, self.reuse, self.fail, self.flat = project, item, None, False, False

    def source(self):
        return self.item.clip

    def parentTrack(self):
        return self

    def name(self):
        return "SHOT"

    def _zero(self):
        return 0

    sourceIn = sourceOut = timelineIn = timelineOut = sourceDuration = duration = playbackSpeed = _zero

    def replaceClips(self, path):
        """Como NKS 17: BinItem nuevo en Conform/<nombre del clip>, reusando esas carpetas si ya estan
        (NKS crea otra con el mismo nombre: el clip termina en el mismo bin)."""
        if self.fail:
            raise RuntimeError("replace")
        if self.reuse is not None:
            self.item = self.reuse
            return
        item = BinItem(path)
        folder = self.project.root
        for name in ("Conform", item.clip.name())[:1 if self.flat else 2]:
            found = [b for b in folder.items() if isinstance(b, Bin) and b.name() == name]
            if not found:
                found = [Bin(name)]
                folder.addItem(found[0])
            folder = found[0]
        folder.addItem(item)
        self.item = item


class Project:
    def __init__(self, *children):
        self.root, self.open, self.steps = Bin("Sequences", *children), False, 0
        self.root.undo = self

    def name(self):
        return "P"

    def clipsBin(self):
        return self.root

    @contextlib.contextmanager
    def beginUndo(self, _name):
        self.open, self.steps = True, self.steps + 1
        yield
        self.open = False


def tree(folder, path=""):
    """Todo lo que hay en el proyecto: carpetas terminadas en / y clips con su archivo y sus versiones."""
    found = []
    for item in folder.items():
        name = path + item.name()
        if isinstance(item, Bin):
            found += [name + "/"] + tree(item, name + "/")
        else:
            found.append("%s = %s x%d" % (name, item.path.rsplit("/", 1)[-1], item.versions))
    return sorted(found)


class ReplacedClipBinTest(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.temp = Path(temp.name)

    def run_tool(self, script, project, clips, path=NEW, others=()):
        core, ui = types.ModuleType("hiero.core"), types.ModuleType("hiero.ui")
        core.Bin, core.TrackItem = Bin, TrackItem
        core.EffectTrackItem = type("Effect", (), {})
        core.MediaSource = BinItem
        core.projects = lambda: list(others) + [project]
        sequence = types.SimpleNamespace(name=lambda: "SEQ", project=lambda: project)
        ui.activeSequence = lambda: sequence
        ui.getTimelineEditor = lambda _seq: types.SimpleNamespace(selection=lambda: list(clips))
        hiero = types.ModuleType("hiero")
        hiero.core, hiero.ui = core, ui
        self.said = mock.MagicMock()
        fakes = {"hiero": hiero, "hiero.core": core, "hiero.ui": ui,
                 "LGA_NKS_Shared.LGA_NKS_MessageBox": self.said,
                 "LGA_NKS_Shared.LGA_QtAdapter_HieroTools": mock.MagicMock()}
        with mock.patch.dict(sys.modules, fakes):
            spec = importlib.util.spec_from_file_location("replaced_clip_bin_test", str(script))
            module = importlib.util.module_from_spec(spec)
            if script == SELF:
                # al importarse abre su log: sin archivos ni hilos
                with mock.patch("logging.FileHandler"), mock.patch("logging.handlers.QueueListener"), \
                        mock.patch("os.makedirs"), mock.patch("builtins.open", mock.mock_open()):
                    spec.loader.exec_module(module)
                self.lines = []
                module.debug_print = lambda *a, **_k: self.lines.append(" ".join(map(str, a)))
            else:
                spec.loader.exec_module(module)
                module.LOG_PATH = str(self.temp / "tool.log")
                module.pedir_archivo = lambda *_a: path
            module.main()
        if script == REPLACE:
            self.lines = (self.temp / "tool.log").read_text(encoding="utf-8").splitlines()
        self.assertEqual(project.steps, 1)

    def test_the_clip_goes_to_the_bin_and_not_its_folder(self):
        for script, new in ((REPLACE, "SHOT_comp_v002.exr"), (SELF, "SHOT_comp_v001.exr")):
            old = BinItem(OLD, versions=2)
            old.setColor("rojo")
            project = Project(Bin("F 000", Bin("SHOT", old)))
            clip = TrackItem(project, old)
            self.run_tool(script, project, [clip])
            self.assertEqual(tree(project.root), sorted([
                "Conform/", "F 000/", "F 000/SHOT/", "F 000/SHOT/SHOT_comp = SHOT_comp_v001.exr x2",
                "F 000/SHOT/SHOT_comp = %s x1" % new]), script.name)
            self.assertIsNot(clip.item, old)
            self.assertEqual((clip.item.parent.name(), clip.item.color()), ("SHOT", "rojo"))
            self.said.show_error.assert_not_called()

    def test_original_at_the_root(self):
        for script in (REPLACE, SELF):
            old = BinItem(OLD)
            project = Project(old)
            clip = TrackItem(project, old)
            self.run_tool(script, project, [clip])
            self.assertIs(clip.item.parent, project.root, script.name)
            self.assertEqual([i.name() for i in project.root.items() if isinstance(i, Bin)], ["Conform"])

    def test_several_clips_with_the_same_name_and_different_bins(self):
        for script in (REPLACE, SELF):
            olds = [BinItem("C:/%s/SHOT_comp_v001.exr" % folder) for folder in "abc"]
            project = Project(Bin("A", olds[0]), Bin("B", Bin("X", olds[1])), Bin("C", Bin("X", olds[2])))
            clips = [TrackItem(project, old) for old in olds]
            self.run_tool(script, project, clips)
            self.assertEqual(["/".join((c.item.parent.parent.name(), c.item.parent.name())) for c in clips],
                             ["Sequences/A", "B/X", "C/X"], script.name)
            self.assertEqual([len(old.parent.items()) for old in olds], [2, 2, 2])
            self.assertIn("Conform/", tree(project.root))
            self.assertFalse([line for line in tree(project.root) if line.startswith("Conform/S")])

    def test_what_was_in_conform_stays(self):
        # La carpeta del mismo nombre ya estaba, con un clip o vacia: no se mueve ni se borra
        for script, name in itertools.product((REPLACE, SELF), ("SHOT_comp_v002", "SHOT_comp_v001")):
            for content in ([], [BinItem("C:/otro/%s.exr" % name, versions=3)]):
                old, other = BinItem(OLD), BinItem("C:/otro/OTRO_v001.exr")
                project = Project(Bin("Conform", Bin(name, *content), other), Bin("SHOT", old))
                before = tree(project.root)
                clip = TrackItem(project, old)
                self.run_tool(script, project, [clip])
                self.assertEqual(clip.item.parent.name(), "SHOT")
                self.assertEqual([x for x in tree(project.root) if x.startswith("Conform")],
                                 [x for x in before if x.startswith("Conform")])

    def test_a_clip_that_already_existed_is_not_moved(self):
        for script, where in itertools.product((REPLACE, SELF), ("Otro", "Conform")):
            old, existing = BinItem(OLD), BinItem(NEW if script == REPLACE else OLD, versions=4)
            project = Project(Bin(where, Bin("X", existing)), Bin("SHOT", old))
            before = tree(project.root)
            clip = TrackItem(project, old)
            clip.reuse = existing
            self.run_tool(script, project, [clip])
            self.assertIs(clip.item, existing)
            self.assertEqual(tree(project.root), before)
            self.assertTrue([line for line in self.lines if "ya existia en" in line])

    def test_original_inside_conform(self):
        # Como lo deja Fix Zombies. Con el mismo nombre ya queda ahi; con otro, vuelve a esa carpeta
        for script in (REPLACE, SELF):
            old = BinItem(OLD)
            project = Project(Bin("Conform", Bin("SHOT_comp_v001", old)))
            clip = TrackItem(project, old)
            self.run_tool(script, project, [clip])
            self.assertIs(clip.item.parent, old.parent, script.name)
            self.assertEqual(len(tree(project.root)), 4)
            self.assertEqual(any("ya esta en el bin del original" in line for line in self.lines), script == SELF)

    def test_a_zombie_stays_where_nuke_leaves_it_and_the_rest_goes_on(self):
        for script, folder in ((REPLACE, "SHOT_comp_v002"), (SELF, "SHOT_comp_v001")):
            old = BinItem(OLD)
            project = Project(Bin("SHOT", old))
            clips = [TrackItem(project, BinItem(OLD)), TrackItem(project, old)]
            self.run_tool(script, project, clips)
            self.assertEqual([c.item.parent.name() for c in clips], [folder, "SHOT"], script.name)
            # los dos se llaman igual: la carpeta nueva no se saca, todavia tiene el primero
            self.assertIs(clips[0].item.parent.root(), project.root)
            self.said.show_error.assert_not_called()

    def test_the_other_open_project_is_not_touched(self):
        for script in (REPLACE, SELF):
            old = BinItem(OLD)
            project = Project(Bin("SHOT", old))
            other = Project(Bin("Conform", Bin("SHOT_comp_v001"), Bin("SHOT_comp_v002")), Bin("SHOT"))
            before = tree(other.root)
            clip = TrackItem(project, old)
            self.run_tool(script, project, [clip], others=[other])
            self.assertEqual((clip.item.parent, tree(other.root), other.steps), (old.parent, before, 0))

    def test_if_the_bin_does_not_take_it_it_goes_back(self):
        for script, folder in ((REPLACE, "SHOT_comp_v002"), (SELF, "SHOT_comp_v001")):
            old, good = BinItem(OLD), BinItem(OLD)
            project = Project(Bin("MAL", old), Bin("BIEN", good))
            old.parent.broken = True
            clips = [TrackItem(project, old), TrackItem(project, good)]
            self.run_tool(script, project, clips)
            self.assertEqual([c.item.parent.name() for c in clips], [folder, "BIEN"], script.name)

    def test_straight_into_conform(self):
        # Por si otra version de Nuke no crea la carpeta del clip: Conform se queda
        for script in (REPLACE, SELF):
            old = BinItem(OLD)
            project = Project(Bin("SHOT", old))
            clip = TrackItem(project, old)
            clip.flat = True
            self.run_tool(script, project, [clip])
            self.assertIs(clip.item.parent, old.parent, script.name)
            self.assertIn("Conform/", tree(project.root))

    def test_a_failed_replace_moves_nothing(self):
        for script in (REPLACE, SELF):
            old = BinItem(OLD)
            project = Project(Bin("SHOT", old))
            before = tree(project.root)
            clip = TrackItem(project, old)
            clip.fail = True
            self.run_tool(script, project, [clip])
            self.assertEqual(tree(project.root), before)


if __name__ == "__main__":
    unittest.main()
