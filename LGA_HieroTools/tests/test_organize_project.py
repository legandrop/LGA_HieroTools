"""Organize Project: misma estructura que antes, leyendo cada bin una vez."""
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

SCRIPT = ROOT / "LGA_NKS_Projects_Panel_py" / "LGA_NKS_OrganizeProject.py"
CALLS = Counter()


class Clip:
    def __init__(self, path):
        self.path = path
        self.item = None

    def mediaSource(self):
        return self

    def fileinfos(self):
        return [types.SimpleNamespace(filename=lambda: self.path)] if self.path else []

    def binItem(self):
        return self.item


class BinItem:
    def __init__(self, name, active):
        self._name = name
        self.active = active
        self.parent = None
        if isinstance(active, Clip):
            active.item = self

    def name(self):
        return self._name

    def activeItem(self):
        return self.active

    def parentBin(self):
        return self.parent


class Bin:
    def __init__(self, name):
        self._name = name
        self._items = []
        self.parent = None

    def name(self):
        CALLS["bin.name"] += 1
        return self._name

    def items(self):
        CALLS["bin.items"] += 1
        return tuple(self._items)

    def addItem(self, item):
        self._items.append(item)
        item.parent = self

    def removeItem(self, item):
        self._items.remove(item)
        item.parent = None

    def parentBin(self):
        return self.parent


class Project:
    def __init__(self, root):
        self.root = root
        self.undos = []

    def clipsBin(self):
        return self.root

    def beginUndo(self, name):
        self.undos.append(name)
        return mock.MagicMock(__exit__=mock.Mock(return_value=False))

    def snapshot(self):
        def walk(node):
            if isinstance(node, Bin):
                return (node._name, [walk(i) for i in node._items])
            return node._name

        return walk(self.root), self.undos


def run(source, projects, sequence=None):
    core = types.ModuleType("hiero.core")
    core.Bin, core.BinItem, core.Clip = Bin, BinItem, Clip
    core.projects = lambda: projects
    ui = types.ModuleType("hiero.ui")
    ui.activeSequence = lambda: sequence
    hiero = types.ModuleType("hiero")
    hiero.core, hiero.ui = core, ui
    module = load(SCRIPT, source, {"hiero": hiero, "hiero.core": core, "hiero.ui": ui})
    CALLS.clear()
    module.main()
    return Counter(CALLS)


def random_project(seed):
    """Bins repetidos, Published, vacios, clips ya ubicados y rutas cortas."""
    rnd = random.Random(seed)
    root = Bin("Clips")
    bins = [root]
    for _ in range(rnd.randint(1, 12)):
        folder = Bin(rnd.choice(["F s1", "F s2", "sh1", "sh2", "Published", "varios"]))
        rnd.choice(bins).addItem(folder)
        bins.append(folder)
    for index in range(rnd.randint(1, 30)):
        path = rnd.choice(
            ["T:/VFX-P/s%d/sh%d/c.exr" % (rnd.randint(1, 3), rnd.randint(1, 4)), "T:/c.exr", ""]
        )
        active = Clip(path) if rnd.random() < 0.9 else object()
        rnd.choice(bins).addItem(BinItem("clip%d" % index, active))
    return Project(root)


def big_project():
    root, inbox = Bin("Clips"), Bin("inbox")
    root.addItem(inbox)
    for index in range(200):
        inbox.addItem(BinItem("c%d" % index, Clip("T:/VFX-P/s1/sh%03d/c.exr" % (index // 2))))
    return Project(root)


class OrganizeProjectTest(unittest.TestCase):
    def test_same_result_as_previous_code(self):
        old = old_source(SCRIPT)
        if old is None:
            self.skipTest("sin el commit base")
        moved = 0
        for seed in range(120):
            before, after = random_project(seed), random_project(seed)
            start = before.snapshot()[0]
            run(old, [before])
            run(new_source(SCRIPT), [after])
            self.assertEqual(before.snapshot(), after.snapshot(), seed)
            moved += start != after.snapshot()[0]
        self.assertGreater(moved, 60)

    def test_duplicated_destination_uses_the_first_bin(self):
        root = Bin("Clips")
        first, second, inbox = Bin("F s1"), Bin("F s1"), Bin("inbox")
        for folder in (first, second, inbox):
            root.addItem(folder)
        second.addItem(BinItem("keep", object()))
        inbox.addItem(BinItem("c", Clip("T:/VFX-P/s1/sh1/c.exr")))
        project = Project(root)
        run(new_source(SCRIPT), [project])
        self.assertEqual(
            project.snapshot()[0],
            ("Clips", [("F s1", [("sh1", ["c"])]), ("F s1", ["keep"])]),
        )

    def test_uses_the_active_sequence_project(self):
        first, active = big_project(), big_project()
        start = first.snapshot()[0]
        sequence = types.SimpleNamespace(project=lambda: active)
        run(new_source(SCRIPT), [first, active], sequence)
        self.assertEqual(first.snapshot(), (start, []))
        self.assertEqual(active.undos, ["Reorganize Clips Based on Path"])

    def test_unknown_project_warns_and_changes_nothing(self):
        projects = [big_project(), big_project()]
        start = projects[0].snapshot()[0]
        with self.assertRaisesRegex(RuntimeError, "which project"):
            run(new_source(SCRIPT), projects)
        for project in projects:
            self.assertEqual(project.snapshot(), (start, []))

    def test_work_does_not_multiply(self):
        calls = run(new_source(SCRIPT), [big_project()])
        self.assertLess(calls["bin.items"], 350)
        self.assertLess(calls["bin.name"], 350)
        old = old_source(SCRIPT)
        if old:
            print("\nOrganize antes:", dict(run(old, [big_project()])), "\nOrganize ahora:", dict(calls))


if __name__ == "__main__":
    unittest.main()
