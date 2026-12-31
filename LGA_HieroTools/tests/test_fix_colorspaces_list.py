"""
Fix Colorspaces deja los mismos transforms pidiendo la lista de OCIO solo a los
clips que la necesitan, y verifica los mismos seteos. Sin Nuke.
"""

import random
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
sys.path[:0] = [str(ROOT), str(ROOT / "LGA_NKS_Edit_Panel_py")]

import LGA_NKS_FixColorspaces as fixcs  # noqa: E402

TRACKS = {"aPlate": "ACEScg", "_comp_": "ACES2065-1", "EditRef": None}
VIDEO = "Output - Rec.709"
WRONG = ["raw", "ACEScg", "ACES2065-1", VIDEO]  # tambien lo que va en otro track


class Clip:
    def __init__(self, path, transform, fails):
        self.path, self.transform, self.fails = path, transform, fails
        self.lists, self.sets, self.bin = 0, [], None

    def guid(self):
        return id(self)

    name = guid

    def project(self):
        return types.SimpleNamespace(guid=lambda: "P")

    def binItem(self):
        return self.bin

    def mediaSource(self):
        info = types.SimpleNamespace(filename=lambda: self.path)
        return types.SimpleNamespace(fileinfos=lambda: (info,))

    def getAvailableOcioColourTransforms(self):
        self.lists += 1
        if self.fails:
            raise RuntimeError("Could not get colour transform.")
        return ["ACEScg", "ACES2065-1", VIDEO]

    def sourceMediaColourTransform(self):
        return self.transform

    def setSourceMediaColourTransform(self, name):
        self.sets.append(name)  # diferido, como en NKS


class Bin:
    def __init__(self, clips):
        self.clips = clips
        for clip in clips:
            clip.bin = self

    def guid(self):
        return id(self)

    def parentBin(self):
        return self

    def project(self):
        return self

    def items(self):
        return [types.SimpleNamespace(item=lambda c=c: c) for c in self.clips]


class Track(list):
    def __init__(self, name):
        super().__init__()
        self._name = name

    def name(self):
        return self._name


def build(rng, fails=0.2, right=0.6, paths=("a.exr", "a.exr", "a.mov")):
    """(secuencia, [(clip, transform que le toca, falla la lista del visible)])."""
    tracks, clips = [], []
    for name, token in TRACKS.items():
        track = Track(name)
        for _ in range(rng.randrange(1, 8)):
            versions = []
            for _ in range(rng.randrange(1, 4)):
                path = rng.choice(paths)
                wanted = VIDEO if path == "a.mov" else token
                transform = wanted if rng.random() < right else rng.choice(WRONG)
                versions.append((Clip(path, transform, rng.random() < fails), wanted))
            Bin([clip for clip, _ in versions])
            shown = versions[0]
            track.append(types.SimpleNamespace(source=lambda c=shown[0]: c))
            if shown[1] is None:  # en EditRef lo que no es video no se toca, ni sus versiones
                versions = [(clip, None) for clip, _ in versions]
            clips += [(clip, wanted, shown[0].fails) for clip, wanted in versions]
        tracks.append(track)
    seq = types.SimpleNamespace(
        videoTracks=lambda: tracks,
        project=lambda: types.SimpleNamespace(clips=lambda: [c for c, _, _ in clips]))
    return seq, clips


class ColorspaceListTest(unittest.TestCase):
    def run_managed(self, seq):
        core = types.ModuleType("hiero.core")
        core.EffectTrackItem = type("EffectTrackItem", (), {})
        hiero = types.ModuleType("hiero")
        hiero.core = core
        checked = []
        with mock.patch.dict(sys.modules, {"hiero": hiero, "hiero.core": core}), \
                mock.patch.object(fixcs, "_get_task_exr_tracks", lambda: ["_comp_"]), \
                mock.patch.object(fixcs, "resolve_ocio_name",
                                  lambda token, names: token if token in names else None), \
                mock.patch.object(fixcs, "resolve_video_ocio_name", lambda names: VIDEO), \
                mock.patch.object(fixcs, "programar_verificacion", checked.extend), \
                mock.patch.object(fixcs, "debug_print", lambda *a: None):
            fixcs.corregir_clips_con_color_management(
                "P", {"plates": "ACEScg", "exr_publish": "ACES2065-1"}, seq)
        return [entry[0] for entry in checked]

    def test_mismos_transforms_y_misma_verificacion(self):
        for seed in range(300):
            seq, clips = build(random.Random(seed))
            if all(clip.fails for clip, _, _ in clips):
                continue
            checked = self.run_managed(seq)
            to_check = []
            for clip, wanted, shown_fails in clips:
                fix = [wanted] if wanted and clip.transform != wanted else []
                self.assertEqual(clip.sets, fix, seed)
                if fix and shown_fails:
                    to_check.append(clip)
            self.assertCountEqual(checked, to_check, seed)

    def test_con_todo_bien_una_lista_por_regla(self):
        seq, clips = build(random.Random(1), fails=0, right=1, paths=("a.exr",))
        self.run_managed(seq)
        self.assertGreater(len({clip.bin for clip, wanted, _ in clips if wanted}), 4)
        self.assertEqual(sum(clip.lists for clip, _, _ in clips), 2)  # plates y publish


if __name__ == "__main__":
    unittest.main()
