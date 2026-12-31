"""Prev / Next Rev: mismo destino que antes, pidiendo el color de menos clips."""
import ast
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

SCRIPT = ROOT / "LGA_NKS_ViewerTL_Panel_py" / "LGA_NKS_PrevNext_Rev.py"
PANEL = ROOT / "LGA_NKS_ViewerTL_Panel.py"
CALLS = Counter()
LEGA = (105, 19, 94)


class TrackItem:
    def __init__(self, name, start, end, color):
        self._name, self.start, self.end, self._color = name, start, end, color

    def name(self):
        return self._name

    def timelineIn(self):
        return self.start

    def timelineOut(self):
        return self.end

    def source(self):
        CALLS["source"] += 1
        return self if self._color != "sin source" else None

    def binItem(self):
        return self if self._color != "sin bin" else None

    def color(self):
        CALLS["color"] += 1
        return self._color


class EffectTrackItem(TrackItem):
    pass


def find(source, tracks, playhead, direction):
    core = types.ModuleType("hiero.core")
    core.EffectTrackItem = EffectTrackItem
    ui = types.ModuleType("hiero.ui")
    sequence = types.SimpleNamespace(
        videoTracks=lambda: [types.SimpleNamespace(items=lambda t=t: t) for t in tracks]
    )
    ui.activeSequence = lambda: sequence
    ui.currentViewer = lambda: types.SimpleNamespace(time=lambda: playhead)
    hiero = types.ModuleType("hiero")
    hiero.core, hiero.ui = core, ui
    shared = types.ModuleType("LGA_NKS_Shared")
    qt = types.ModuleType("LGA_NKS_Shared.LGA_QtAdapter_HieroTools")
    qt.QtGui = types.SimpleNamespace(QColor=lambda *rgb: rgb)
    qt.QtCore = None
    status = types.ModuleType("LGA_NKS_Shared.LGA_NKS_Flow_Status_Config")
    status.get_status_color = lambda key: "#000000"
    shared.LGA_NKS_GetClip = types.SimpleNamespace(find_clip_at_playhead_in_track=None)
    fakes = {
        "hiero": hiero, "hiero.core": core, "hiero.ui": ui,
        "LGA_NKS_Shared": shared,
        qt.__name__: qt,
        status.__name__: status,
    }
    module = load(SCRIPT, source, fakes)
    CALLS.clear()
    clip = module.find_clip_with_color(direction, "lega")
    return clip, Counter(CALLS)


def random_tracks(rnd):
    tracks = []
    for number in range(rnd.randint(0, 5)):
        position, track = rnd.randint(0, 3), []
        for index in range(rnd.randint(0, 12)):
            length = rnd.randint(1, 4)
            kind = EffectTrackItem if rnd.random() < 0.05 else TrackItem
            color = rnd.choice([LEGA, (1, 2, 3), (4, 5, 6), "sin source", "sin bin"])
            track.append(kind("%d_%d" % (number, index), position, position + length, color))
            position += length + rnd.randint(0, 2)
        tracks.append(track)
    return tracks


def panel_methods():
    """Los dos metodos del panel, sin importar el panel entero (necesita Nuke)."""
    tree = ast.parse(PANEL.read_text(encoding="utf-8"))
    panel = next(n for n in tree.body if isinstance(n, ast.ClassDef) and n.name == "ViewerPanel")
    wanted = {"_schedule_shot_info_after_rev", "_open_shot_info_after_rev"}
    panel.body = [
        n for n in panel.body
        if (isinstance(n, ast.FunctionDef) and n.name in wanted)
        or (isinstance(n, ast.Assign) and n.targets[0].id == "_shot_info_pending")
    ]
    panel.bases = []
    queue, opened = [], []
    scope = {
        "QtCore": types.SimpleNamespace(
            QTimer=types.SimpleNamespace(singleShot=lambda ms, call: queue.append(call))
        ),
        "open_shot_info_on_review": opened.append,
    }
    exec(compile(ast.Module([panel], []), "panel", "exec"), scope)
    return scope["ViewerPanel"](), queue, opened


class PrevNextRevTest(unittest.TestCase):
    def test_same_target_as_previous_code(self):
        old = old_source(SCRIPT)
        if old is None:
            self.skipTest("sin el commit base")
        found, colors = 0, [0, 0]
        for seed in range(120):
            rnd = random.Random(seed)
            tracks, playhead = random_tracks(rnd), rnd.randint(0, 40)
            direction = rnd.choice(["next", "prev"])
            before, calls_before = find(old, tracks, playhead, direction)
            after, calls_after = find(new_source(SCRIPT), tracks, playhead, direction)
            self.assertIs(before, after, seed)
            self.assertLessEqual(calls_after["color"], calls_before["color"])
            colors[0] += calls_before["color"]
            colors[1] += calls_after["color"]
            found += after is not None
        self.assertGreater(found, 40)
        print("\nRev colores pedidos antes y ahora:", colors)

    def test_tie_goes_to_the_first_track_and_nearest_wins(self):
        first, second = TrackItem("a", 10, 20, LEGA), TrackItem("b", 10, 20, LEGA)
        far, current = TrackItem("c", 30, 40, LEGA), TrackItem("d", 0, 10, LEGA)
        clip, calls = find(new_source(SCRIPT), [[current, first, far], [second]], 5, "next")
        self.assertIs(clip, first)
        self.assertEqual(calls["color"], 1)

    def test_several_jumps_open_shot_info_once(self):
        panel, queue, opened = panel_methods()
        for _ in range(3):
            panel._schedule_shot_info_after_rev()
        for call in queue[:2]:
            call()
        self.assertEqual(opened, [])
        queue[2]()
        self.assertEqual(opened, ["ViewerTL"])
        panel._schedule_shot_info_after_rev()  # el salto siguiente vuelve a abrirlo
        queue[3]()
        self.assertEqual(opened, ["ViewerTL"] * 2)


if __name__ == "__main__":
    unittest.main()
