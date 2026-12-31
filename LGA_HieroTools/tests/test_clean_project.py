"""Clean Project: decide borrar lo mismo que antes, con menos trabajo."""
import random
import subprocess
import sys
import tempfile
import types
import unittest
from collections import Counter
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
BASE_COMMIT = "488f460d"  # v4.039, el codigo anterior a este cambio
TEMP = tempfile.TemporaryDirectory(prefix="lga_test_")


def load(path, source, fakes):
    """Ejecuta un script del pack con modulos falsos y el log en un temporal."""
    module = types.ModuleType(path.stem)
    module.__file__ = str(Path(TEMP.name) / "panel" / path.name)
    with mock.patch.dict(sys.modules, fakes):
        exec(compile(source, path.name, "exec"), module.__dict__)
    if hasattr(module, "_stop_previous_listener"):
        module._stop_previous_listener(module.debug_logger)
    module.DEBUG = False
    return module


def new_source(path):
    return path.read_text(encoding="utf-8")


def old_source(path):
    """El script de v4.039, o None si el clon no tiene ese commit."""
    git_path = "%s:LGA_HieroTools/%s" % (BASE_COMMIT, path.relative_to(ROOT).as_posix())
    try:
        result = subprocess.run(
            ["git", "show", git_path], cwd=str(ROOT), capture_output=True, check=True
        )
    except (OSError, subprocess.CalledProcessError):
        return None
    return result.stdout.decode("utf-8")

SCRIPT = ROOT / "LGA_NKS_Projects_Panel_py" / "LGA_NKS_CleanProject.py"
CALLS = Counter()
LOG = []  # borrados y undo, en orden


class Media:
    def __init__(self, online=True, path="/a/b/c/d.exr"):
        self.online = online
        self.path = path

    def isMediaPresent(self):
        CALLS["isMediaPresent"] += 1
        return self.online

    def fileinfos(self):
        return [types.SimpleNamespace(filename=lambda: self.path)]


class Clip:
    def __init__(self, name, online=True, path="/a/b/c/d.exr"):
        self._name = name
        self._media = Media(online, path)

    def name(self):
        return self._name

    def mediaSource(self):
        return self._media


class Version:
    def __init__(self, item, name=None):
        self._item = item
        self._name = name or item.name()

    def name(self):
        return self._name

    def item(self):
        return self._item


class BinItem:
    def __init__(self, name, versions, active=0):
        self._name = name
        self._versions = list(versions)
        self._active = self._versions[active] if self._versions else None
        self.parent = None

    def name(self):
        return self._name

    def items(self):
        return list(self._versions)

    def activeVersion(self):
        return self._active

    def removeVersion(self, version):
        LOG.append("version")
        self._versions.remove(version)

    def parentBin(self):
        return self.parent


class Bin:
    def __init__(self, name, items=()):
        self._name = name
        self._items = list(items)
        for item in self._items:
            item.parent = self

    def name(self):
        return self._name

    def items(self):
        CALLS["bin.items"] += 1
        return list(self._items)

    def removeItem(self, item):
        LOG.append("clip")
        self._items.remove(item)


class TrackItem:
    def __init__(self, source):
        self._source = source

    def source(self):
        CALLS["source"] += 1
        if isinstance(self._source, Exception):
            raise self._source
        return self._source


class Track:
    def __init__(self, sources):
        self._items = [TrackItem(s) for s in sources]

    def items(self):
        return self._items


class Sequence:
    def __init__(self, name, video=(), audio=()):
        self._name = name
        self._video = [Track(t) for t in video]
        self._audio = [Track(t) for t in audio]
        self.owner = None

    def name(self):
        return self._name

    def videoTracks(self):
        return self._video

    def audioTracks(self):
        return self._audio

    def project(self):
        return self.owner


class Project:
    def __init__(self, name, root, sequences):
        self._name = name
        self.root = root
        self.sequences = sequences
        self.seq_items = [BinItem(s.name(), [Version(s)]) for s in sequences]
        root._items.extend(self.seq_items)
        for item in self.seq_items:
            item.parent = root
        for seq in sequences:
            seq.owner = self

    def name(self):
        return self._name

    def beginUndo(self, name):
        LOG.append("begin " + self._name)

    def endUndo(self):
        LOG.append("end " + self._name)

    def snapshot(self):
        def walk(node):
            if isinstance(node, Bin):
                return (node.name(), [walk(i) for i in node._items])
            return (node.name(), [(v.name(), v.item().name()) for v in node.items()])

        return walk(self.root)


def find_items(project, kind):
    CALLS["findItems"] += 1
    bins, bin_items = [project.root], []

    def walk(folder):
        for item in list(folder._items):
            if isinstance(item, Bin):
                bins.append(item)
                walk(item)
            else:
                bin_items.append(item)

    walk(project.root)
    if kind == "Bins":
        return bins
    if kind == "BinItems":
        return bin_items
    return list(project.sequences)


def run(source, project, others=(), active="first", find=find_items):
    """Corre main() y devuelve (mensaje, conteo de llamadas)."""
    core = types.ModuleType("hiero.core")
    core.findItems = find
    core.projects = lambda: [*others, project]
    core.find_items = types.ModuleType("hiero.core.find_items")
    ui = types.ModuleType("hiero.ui")
    sequence = project.sequences[0] if active == "first" and project.sequences else None
    ui.activeSequence = lambda: sequence
    hiero = types.ModuleType("hiero")
    hiero.core, hiero.ui = core, ui
    messages = []
    nuke = types.ModuleType("nuke")
    nuke.message = messages.append
    fakes = {
        "hiero": hiero,
        "hiero.core": core,
        "hiero.core.find_items": core.find_items,
        "hiero.ui": ui,
        "nuke": nuke,
    }
    module = load(SCRIPT, source, fakes)
    CALLS.clear()
    LOG.clear()
    module.main()
    return messages, Counter(CALLS)


def random_project(seed, plain=False):
    """Proyecto con nombres repetidos, versiones offline, bins vacios y anidados."""
    rnd = random.Random(seed)
    clips, bins = [], [Bin("Clips")]
    for index in range(rnd.randint(1, 6)):
        folder = Bin(rnd.choice(["comp", "plates", "comp", "vacio"]))
        parent = rnd.choice(bins)
        parent._items.append(folder)
        folder.parent = parent
        bins.append(folder)
    for index in range(rnd.randint(1, 25)):
        base = "SH_%03d_comp" % rnd.randint(1, 12)
        ext = rnd.choice([".exr", ".mov", ".nk"])
        versions = []
        for number in range(rnd.randint(1, 4)):
            name = "%s_v%02d" % (base, number)
            clip = Clip(name, rnd.random() < 0.6, "/x/%d/%s%s" % (index, name, ext))
            versions.append(Version(clip, None if rnd.random() < 0.8 else "otra_%d" % number))
            clips.append(clip)
        name = rnd.choice([base, versions[0].name(), base + ".nk"])
        item = BinItem(name, versions, rnd.randrange(len(versions)))
        folder = rnd.choice(bins)
        folder._items.append(item)
        item.parent = folder
    sequences = []
    for index in range(rnd.randint(0, 3)):
        tracks = []
        for _ in range(rnd.randint(0, 3)):
            sources = [rnd.choice(clips) for _ in range(rnd.randint(0, 6))]
            if rnd.random() < 0.3:
                sources.append(None)
            if sequences and rnd.random() < 0.3:
                sources.append(sequences[-1])  # secuencia anidada
            if rnd.random() < 0.05:
                sources.append(RuntimeError("clip ilegible"))
            tracks.append(sources)
        sequences.append(Sequence("edit_%d" % index, tracks))
    return Project("P", bins[0], sequences)


class CleanProjectTest(unittest.TestCase):
    def names(self, project):
        return [i.name() for i in find_items(project, "BinItems") if i not in project.seq_items]

    def clean(self, project, **kwargs):
        return run(new_source(SCRIPT), project, **kwargs)

    def test_removes_only_what_previous_code_removed(self):
        old = old_source(SCRIPT)
        if old is None:
            self.skipTest("sin el commit base")

        def content(project):
            items = find_items(project, "BinItems")
            return Counter(
                v.item().mediaSource().path for i in items if i not in project.seq_items for v in i.items()
            )

        equal = 0
        for seed in range(150):
            before, after = random_project(seed), random_project(seed)
            used = {
                t.name()
                for s in after.sequences for track in s.videoTracks()
                for t in (i._source for i in track.items()) if isinstance(t, Clip)
            }
            original = content(after)
            run(old, before)
            self.clean(after)
            kept_before, kept_after = content(before), content(after)
            self.assertFalse(kept_before - kept_after, seed)  # nunca borra de mas
            unreadable = any(
                isinstance(i._source, Exception)
                for s in after.sequences for track in s.videoTracks() for i in track.items()
            )
            for path in () if unreadable else kept_after - kept_before:  # lo que se salva es de un clip en uso
                folder = path.split("/")[2]
                names = {p.split("/")[-1].rsplit(".", 1)[0] for p in original if p.split("/")[2] == folder}
                self.assertTrue(names & used, (seed, path))
            for path in original - kept_after:
                if after.sequences:
                    self.assertNotIn(path.split("/")[-1].rsplit(".", 1)[0], used, seed)
            equal += kept_before == kept_after
        self.assertGreater(equal, 30)

    def test_offline_version_used_in_timeline_is_kept(self):
        clips = [Clip("A_v01", False), Clip("A_v02", False), Clip("A_v03", True)]
        item = BinItem("A", [Version(c) for c in clips], active=2)
        project = Project("P", Bin("Clips", [item]), [Sequence("s", [[clips[0]]])])
        self.clean(project)
        self.assertEqual([v.name() for v in item.items()], ["A_v01", "A_v03"])

    def test_audio_only_clip_is_kept(self):
        music = Clip("music")
        root = Bin("Clips", [BinItem("music", [Version(music)])])
        project = Project("P", root, [Sequence("s", audio=[[music]])])
        self.clean(project)
        self.assertEqual(self.names(project), ["music"])

    def test_renamed_bin_item_in_use_is_kept(self):
        clip = Clip("A_aPlate_v001")
        root = Bin("Clips", [BinItem("A_aPlate", [Version(clip, "v001")])])
        project = Project("P", root, [Sequence("s", [[clip]])])
        self.clean(project)
        self.assertEqual(self.names(project), ["A_aPlate"])

    def test_unused_clip_goes_and_used_clip_stays(self):
        used, unused = Clip("A_v01"), Clip("B_v01")
        root = Bin("Clips", [
            BinItem("A", [Version(used)]),
            Bin("sub", [BinItem("B", [Version(unused)])]),
            Bin("empty"),
        ])
        project = Project("P", root, [Sequence("s1"), Sequence("s2", [[used]])])
        self.clean(project)
        self.assertEqual(self.names(project), ["A"])
        self.assertIn("empty", [b.name() for b in find_items(project, "Bins")])

    def test_non_active_version_in_timeline_keeps_the_clip(self):
        old, new = Clip("A_v01"), Clip("A_v02")
        root = Bin("Clips", [BinItem("A", [Version(old), Version(new)], active=1)])
        project = Project("P", root, [Sequence("s", [[old]])])
        self.clean(project)
        self.assertEqual(self.names(project), ["A"])

    def test_same_name_different_file_keeps_both(self):
        one, two = Clip("A_v01", path="/1/A.exr"), Clip("A_v01", path="/2/A.exr")
        root = Bin("Clips", [BinItem("A_v01", [Version(one)]), BinItem("A_v01", [Version(two)])])
        project = Project("P", root, [Sequence("s", [[one]])])
        self.clean(project)
        self.assertEqual(self.names(project), ["A_v01", "A_v01"])

    def test_nested_sequence_is_never_removed(self):
        inner = Sequence("inner")
        project = Project("P", Bin("Clips"), [Sequence("outer", [[inner]]), inner])
        before = project.snapshot()
        self.clean(project)
        self.assertEqual(project.snapshot(), before)

    def test_unreadable_timeline_clip_keeps_everything(self):
        root = Bin("Clips", [BinItem("B", [Version(Clip("B_v01"))])])
        project = Project("P", root, [Sequence("s", [[RuntimeError("x")]])])
        self.clean(project)
        self.assertEqual(self.names(project), ["B"])

    def test_failure_listing_sequences_removes_nothing(self):
        def broken(project, kind):
            if kind == "Sequences":
                raise RuntimeError("no se pudo")
            return find_items(project, kind)

        root = Bin("Clips", [BinItem("B", [Version(Clip("B_v01"))])])
        project = Project("P", root, [Sequence("s")])
        with self.assertRaises(RuntimeError):
            self.clean(project, find=broken)
        self.assertEqual(self.names(project), ["B"])

    def test_active_version_offline_is_kept(self):
        clips = [Clip("A_v01", False), Clip("A_v02", True), Clip("A_v03", False)]
        item = BinItem("A", [Version(c) for c in clips], active=2)
        project = Project("P", Bin("Clips", [item]), [Sequence("s", [[clips[1]]])])
        self.clean(project)
        self.assertEqual([v.name() for v in item.items()], ["A_v02", "A_v03"])

    def test_version_back_online_at_second_check_is_kept(self):
        clips = [Clip("A_v01"), Clip("A_v02")]
        clips[0].mediaSource().isMediaPresent = mock.Mock(side_effect=[False, True])
        item = BinItem("A", [Version(c) for c in clips], active=1)
        project = Project("P", Bin("Clips", [item]), [Sequence("s", [[clips[1]]])])
        self.clean(project)
        self.assertEqual(len(item.items()), 2)

    def offline_and_unused(self, name="P"):
        clips = [Clip("A_v01", False), Clip("A_v02", False), Clip("A_v03")]
        root = Bin("Clips", [
            BinItem("A", [Version(c) for c in clips], active=2),
            BinItem("B", [Version(Clip("B_v01"))]),
            BinItem("C", [Version(Clip("C_v01"))]),
        ])
        return Project(name, root, [Sequence("s", [[clips[2]]])])

    def test_everything_is_one_undo_in_the_cleaned_project(self):
        self.clean(self.offline_and_unused("active"), others=[self.offline_and_unused("first")])
        self.assertEqual(
            LOG, ["begin active", "clip", "clip", "version", "version", "end active"]
        )

    def test_only_versions_is_also_one_undo(self):
        project = self.offline_and_unused()
        del project.root._items[1:3]
        self.clean(project)
        self.assertEqual(LOG, ["begin P", "version", "version", "end P"])

    def test_nothing_to_remove_adds_no_undo(self):
        project = self.offline_and_unused()
        self.clean(project)
        self.clean(project)
        self.assertEqual(LOG, [])

    def test_undo_is_closed_when_it_fails_halfway(self):
        def broken(project, kind):
            if kind == "BinItems" and "clip" in LOG:
                raise RuntimeError("no se pudo")
            return find_items(project, kind)

        with self.assertRaises(RuntimeError):
            self.clean(self.offline_and_unused(), find=broken)
        self.assertEqual(LOG, ["begin P", "clip", "clip", "end P"])

    def test_cleans_the_active_sequence_project(self):
        def build(name):
            root = Bin("Clips", [BinItem("B", [Version(Clip("B_v01"))])])
            return Project(name, root, [Sequence("s")])

        first, active = build("first"), build("active")
        self.clean(active, others=[first])
        self.assertEqual(self.names(first), ["B"])
        self.assertEqual(self.names(active), [])

    def test_unknown_project_warns_and_removes_nothing(self):
        root = Bin("Clips", [BinItem("B", [Version(Clip("B_v01"))])])
        project = Project("P", root, [Sequence("s")])
        other = Project("Q", Bin("Clips"), [])
        with self.assertRaisesRegex(RuntimeError, "which project"):
            self.clean(project, others=[other], active=None)
        self.assertEqual(self.names(project), ["B"])
        self.clean(project, active=None)  # uno solo abierto: no hay duda
        self.assertEqual(self.names(project), [])

    def test_work_does_not_multiply(self):
        def build():
            clips = [Clip("C%03d_v01" % i) for i in range(100)]
            items = [BinItem("C%03d" % i, [Version(c)]) for i, c in enumerate(clips)]
            folders = [Bin("f%d" % i, items[i::10]) for i in range(10)]
            sequences = [Sequence("s%d" % s, [clips[:50]] * 2) for s in range(3)]
            return Project("P", Bin("Clips", folders), sequences)

        _, calls = self.clean(build())
        self.assertLessEqual(calls["source"], 300)  # una vez por clip del timeline
        self.assertEqual(calls["bin.items"], 0)
        self.assertEqual(calls["isMediaPresent"], 0)
        self.assertLessEqual(calls["findItems"], 3)
        old = old_source(SCRIPT)
        if old:
            _, before = run(old, build())
            print("\nClean antes:", dict(before), "\nClean ahora:", dict(calls))


if __name__ == "__main__":
    unittest.main()
