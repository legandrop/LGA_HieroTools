"""BurnIn, campo Track: mismo texto que el codigo anterior y menos recorridos."""

import importlib.util
from pathlib import Path
import random
import sys
import types
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
PACKAGE = ROOT / "LGA_NKS_BurnIn_py"


class Item:
    def __init__(self, world, name, tin, tout):
        self.world, self.clip, self.tin, self.tout = world, name, tin, tout

    def source(self):
        self.world.calls += 1
        if self.clip is None:
            raise RuntimeError("sin media")
        return types.SimpleNamespace(name=self._name)

    def _name(self):
        self.world.calls += 1
        return self.clip

    def timelineIn(self):
        self.world.calls += 1
        return self.tin

    def timelineOut(self):
        self.world.calls += 1
        return self.tout


class Track:
    def __init__(self, world, name, items):
        self.world, self.label, self.content = world, name, items

    def name(self):
        self.world.calls += 1
        return self.label

    def items(self):
        return tuple(self.content)


class Sequence:
    def __init__(self, world, guid, tracks):
        self.world, self.id, self.tracks = world, guid, tracks

    def guid(self):
        return self.id

    def videoTracks(self):
        self.world.walks += 1
        return tuple(self.tracks)


class World:
    def __init__(self):
        self.now, self.walks, self.calls, self.active = 100.0, 0, 0, None


def original(world):
    """_clip_track de v1.18, sin cambios de logica."""
    cache = {}

    def clip_track(frame, clip_name):
        if not clip_name:
            return ""
        cached = cache.get(clip_name)
        if cached is None or (world.now - cached[1]) >= 3.0:
            spans = []
            seq = world.active
            tracks = list(seq.videoTracks()) if seq is not None else []
            for track in reversed(tracks):
                for item in track.items():
                    try:
                        if item.source().name() == clip_name:
                            spans.append((track.name(), item.timelineIn(), item.timelineOut()))
                    except Exception:
                        continue
            cached = (spans, world.now)
            cache[clip_name] = cached
        spans = cached[0]
        if not spans:
            return ""
        if frame is not None:
            for name, tin, tout in spans:
                if tin <= frame <= tout:
                    return name
        return spans[0][0]

    return clip_track


class BurnInTrackTest(unittest.TestCase):
    def setUp(self):
        self.world = World()
        hiero, ui = types.ModuleType("hiero"), types.ModuleType("hiero.ui")
        ui.activeSequence = lambda: self.world.active
        hiero.ui = ui
        path = list(sys.path)
        self.addCleanup(lambda: sys.path.__setitem__(slice(None), path))
        sys.path.insert(0, str(PACKAGE))
        patcher = mock.patch.dict(sys.modules, {"hiero": hiero, "hiero.ui": ui})
        patcher.start()
        self.addCleanup(patcher.stop)
        spec = importlib.util.spec_from_file_location(
            "burnin_logic_test", str(PACKAGE / "LGA_NKS_BurnIn_Logic.py"))
        self.logic = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(self.logic)
        self.logic._log = lambda message: None
        self.logic.time = types.SimpleNamespace(time=lambda: self.world.now)

    def new(self, frame, name):
        return self.logic._clip_track(None, frame, name)

    def timeline(self, clips=20, length=10, guid="A", tracks=("aPlate", "comp", "roto")):
        made = [Track(self.world, t, [Item(self.world, "%s_%d" % (t, i), i * length, i * length + length - 1)
                          for i in range(clips)]) for t in tracks]
        self.world.active = Sequence(self.world, guid, made)
        return made

    def test_same_text_as_before(self):
        """Clips repetidos en varios tracks, huecos, items sin media, frame 0 y None."""
        rnd = random.Random(7)
        for _ in range(30):
            tracks = []
            for t in range(4):
                items, at = [], 0
                while at < 200:
                    at += rnd.choice((0, 0, 5))
                    size = rnd.randint(3, 25)
                    items.append(Item(self.world, rnd.choice(["a", "b", "c", "d", None]), at, at + size - 1))
                    at += size
                tracks.append(Track(self.world, "T%d" % t, items))
            self.world.active = Sequence(self.world, "g", tracks)
            self.logic.forget_tracks()
            old = original(self.world)
            for _ in range(150):
                frame = rnd.choice([None, 0, rnd.randint(0, 230)])
                name = rnd.choice(["a", "b", "c", "d", "otro", "", None])
                self.world.now += rnd.choice((0.0, 0.04, 1.0))
                self.assertEqual(self.new(frame, name), old(frame, name), (frame, name))

    def count(self, func, requests):
        self.world.walks = self.world.calls = 0
        for step, frame, name in requests:
            self.world.now += step
            func(frame, name)
        return self.world.walks, self.world.calls

    def test_burst_over_the_whole_timeline(self):
        """Prender un track: NKS evalua cuadros de todos los clips seguidos."""
        self.timeline(clips=100)
        requests = [(0.0005, i * 10, "comp_%d" % i) for i in range(100)]
        self.assertEqual(self.count(original(self.world), requests), (100, 100 * 603))
        self.assertEqual(self.count(self.new, requests), (1, 603))

    def test_play_never_costs_more(self):
        """100 clips a 25 fps, de 1 a 8 s: nunca mas recorridos ni mas llamadas."""
        for length, walks in ((25, 34), (50, 67), (100, 134), (200, 267)):
            with self.subTest(length):
                self.timeline(clips=100, length=length)
                requests = [(0.04, f, "comp_%d" % (f // length)) for f in range(100 * length)]
                old = self.count(original(self.world), requests)
                self.logic.forget_tracks()
                new = self.count(self.new, requests)
                self.assertLessEqual(new[0], walks)
                self.assertLess(new[0], old[0])
                self.assertLess(new[1], old[1])

    def test_missing_names_do_not_rescan(self):
        self.timeline()
        requests = [(0.04, 5, "falta_%d" % (i % 3)) for i in range(60)]
        old, new = self.count(original(self.world), requests), self.count(self.new, requests)
        self.assertEqual((old[0], new[0]), (3, 3))

    def test_edit_is_seen_at_once(self):
        """Un clip que no se habia dibujado, movido dentro de los 3 s."""
        tracks = self.timeline()
        self.assertEqual(self.new(5, "comp_0"), "comp")
        item = tracks[1].content.pop(3)
        tracks[2].content.append(item)
        self.logic.forget_tracks(object())
        self.world.now += 0.1
        self.assertEqual(self.new(35, "comp_3"), "roto")

    def test_never_older_than_before_without_the_event(self):
        tracks = self.timeline()
        self.new(5, "comp_0")
        self.world.now += 2.0
        self.new(15, "comp_1")
        tracks[1].label = "otro"
        self.world.now += 1.0
        self.assertEqual(self.new(15, "comp_1"), "otro")

    def test_new_name_and_other_sequence(self):
        tracks = self.timeline()
        self.new(5, "comp_0")
        tracks[1].content[0].clip = "comp_0_v002"
        self.assertEqual(self.new(5, "comp_0_v002"), "comp")
        self.timeline(guid="B", tracks=("x", "comp"))
        self.world.active.tracks[1].label = "comp B"
        self.assertEqual(self.new(15, "comp_1"), "comp B")

    def test_no_active_sequence(self):
        self.timeline()
        self.assertEqual(self.new(5, "comp_0"), "comp")
        self.world.active = None
        self.assertEqual(self.new(5, "comp_0"), "comp")
        self.world.now += 3.0
        self.assertEqual(self.new(5, "comp_0"), "")

    def test_keeps_no_hiero_objects(self):
        tracks = self.timeline()
        tracks[2].content[0].clip = "comp_0"
        self.new(5, "comp_0")
        for spans in self.logic._track_map[2].values():
            for span in spans:
                self.assertTrue(all(type(v) in (str, int, type(None)) for v in span))

    def test_startup_registers_the_event(self):
        source = (ROOT / "LGA_NKS_BurnIn.py").read_text(encoding="utf-8")
        self.assertIn("registerInterest(events.EventType.kSequenceEdited, bi_logic.forget_tracks)", source)


if __name__ == "__main__":
    unittest.main()
