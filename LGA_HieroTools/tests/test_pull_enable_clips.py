"""
enable_or_disable_clips() del Pull deja los mismos clips prendidos que antes,
con una consulta por clip y sin escribir los que ya estan bien. Sin Nuke.
"""

import ast
import os
import random
import re
import types
import unittest
from pathlib import Path

ROOT = Path(__file__).resolve().parents[1]
FLOW_PULL = ROOT / "LGA_NKS_Flow_Rev_Panel_py" / "LGA_NKS_Flow_Pull.py"
REVIEW, OTHER = "#aa00aa", "#112233"
TASK_TRACKS = ["_comp_", "_roto_"]


class Track:
    def __init__(self, name):
        self._name, self.clips, self.listed = name, [], 0

    def name(self):
        return self._name

    def items(self):
        self.listed += 1
        return tuple(self.clips)


class VideoTrack(Track):
    pass


class AudioTrack(Track):
    pass


class TrackItem:
    def __init__(self, track, path, color, enabled):
        self.track, self.path, self.color = track, path, color
        self.enabled, self.writes = enabled, 0
        track.clips.append(self)

    def name(self):
        return "clip"

    def parentTrack(self):
        return self.track

    def isEnabled(self):
        return self.enabled

    def setEnabled(self, value):
        self.enabled, self.writes = value, self.writes + 1

    def source(self):
        info = types.SimpleNamespace(filename=lambda: self.path)
        media = types.SimpleNamespace(fileinfos=lambda: (info,) if self.path else ())
        return types.SimpleNamespace(mediaSource=lambda: media)


class Transition:
    """No es un TrackItem y no tiene source(): corta el recorrido, como siempre."""

    def name(self):
        return "transicion"


class EffectTrackItem:
    pass


def expected(items, review):
    """La regla escrita aparte: que deberia quedar prendido."""
    result = {}
    for item in items:
        if isinstance(item, EffectTrackItem):
            continue
        if isinstance(item, Transition):
            break
        if isinstance(item.track, VideoTrack) and item.track.name() not in TASK_TRACKS:
            continue
        version = re.search(r"_(?:comp|roto|cmp|compo)_v(\d{2,3})", item.path or "", re.I)
        off = bool(version) and version.group(1) in ("00", "000") and item.color not in review
        result[item] = not off
    return result


def build(rng):
    tracks = [VideoTrack(n) for n in ("aPlate", "_comp_", "_roto_", "_compRev_")]
    tracks.append(AudioTrack("Audio 1"))
    items = []
    for track in tracks:
        for _ in range(rng.randrange(6)):
            name = rng.choice(["S_comp_v000_%04d.exr", "S_comp_v00.mov", "S_compo_v012_%04d.exr",
                               "S_roto_v001_%04d.exr", "S_ref.mov", ""])
            items.append(TrackItem(track, name, rng.choice([REVIEW, OTHER, None]),
                                   rng.random() < 0.5))
    items += [EffectTrackItem()]
    if rng.random() < 0.1:
        items.append(Transition())
    rng.shuffle(items)
    return tracks, items


def load():
    tree = ast.parse(FLOW_PULL.read_text(encoding="utf-8-sig"))
    cls = next(n for n in tree.body if getattr(n, "name", "") == "HieroOperations")
    method = next(n for n in cls.body if getattr(n, "name", "") == "enable_or_disable_clips")
    hiero = types.SimpleNamespace(
        ui=types.SimpleNamespace(),
        core=types.SimpleNamespace(EffectTrackItem=EffectTrackItem, TrackItem=TrackItem,
                                   VideoTrack=VideoTrack))
    ns = {"hiero": hiero, "os": os, "re": re, "debug_print": lambda *a: None,
          "TASK_EXR_TRACKS": TASK_TRACKS, "TASK_NAME_ALIASES": {"compo": "comp"},
          "get_personal_review_colors": lambda: [REVIEW.upper()]}
    exec(compile(ast.Module(body=[method], type_ignores=[]), str(FLOW_PULL), "exec"), ns)
    owner = types.SimpleNamespace(get_current_clip_color=lambda item: item.color)

    def run(tracks, items):
        sequence = types.SimpleNamespace(
            videoTracks=lambda: [t for t in tracks if isinstance(t, VideoTrack)])
        hiero.ui.activeSequence = lambda: sequence
        ns["enable_or_disable_clips"](owner, items)

    return run


class EnableClipsTest(unittest.TestCase):
    def test_mismo_estado_y_solo_escribe_lo_que_cambia(self):
        run = load()
        for seed in range(300):
            tracks, items = build(random.Random(seed))
            clips = [i for i in items if isinstance(i, TrackItem)]
            before = {c: c.enabled for c in clips}
            wanted = {**before, **expected(items, [REVIEW])}
            run(tracks, items)
            self.assertEqual([c.enabled for c in clips], [wanted[c] for c in clips], seed)
            self.assertEqual([c.writes for c in clips],
                             [int(before[c] != wanted[c]) for c in clips], seed)
            self.assertLessEqual(max(t.listed for t in tracks), 1, seed)


if __name__ == "__main__":
    unittest.main()
