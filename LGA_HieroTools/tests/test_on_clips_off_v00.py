"""ON Clips / OFF v00: mismo estado final, escribiendo solo lo que cambia."""
import random
import subprocess
import sys
import tempfile
import types
import unittest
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

SCRIPT = ROOT / "LGA_NKS_ViewerTL_Panel_py" / "LGA_NKS_ON_Clips_OFF_v00-Clips.py"


class TrackItem:
    def __init__(self, track, path, enabled):
        self.track, self.path, self.enabled = track, path, enabled
        self.writes = 0

    def name(self):
        return self.path or "vacio"

    def parentTrack(self):
        return self.track

    def source(self):
        return self

    mediaSource = source

    def fileinfos(self):
        return [types.SimpleNamespace(filename=lambda: self.path)] if self.path else []

    def isEnabled(self):
        return self.enabled

    def setEnabled(self, enabled):
        self.enabled = enabled
        self.writes += 1


class EffectTrackItem(TrackItem):
    pass


class Track:
    def __init__(self, name):
        self._name = name
        self.clips = []

    def name(self):
        return self._name

    def items(self):
        return self.clips


class Project:
    def __init__(self):
        self.log = []

    def beginUndo(self, name):
        self.log.append("begin")

    def endUndo(self):
        self.log.append("end")


class Sequence:
    def __init__(self, tracks):
        self.tracks = tracks
        self._project = Project()

    def videoTracks(self):
        return self.tracks

    def project(self):
        return self._project

    def clips(self):
        return [c for t in self.tracks for c in t.clips]

    def states(self):
        return [c.enabled for c in self.clips()]

    def writes(self):
        return sum(c.writes for c in self.clips())


def run(source, sequence, selection=None):
    core = types.ModuleType("hiero.core")
    core.EffectTrackItem = EffectTrackItem
    ui = types.ModuleType("hiero.ui")
    ui.activeSequence = lambda: sequence
    ui.getTimelineEditor = lambda seq: types.SimpleNamespace(selection=lambda: selection)
    hiero = types.ModuleType("hiero")
    hiero.core, hiero.ui = core, ui
    names = types.ModuleType("LGA_NKS_Shared.LGA_NKS_GetClip")
    names.TASK_EXR_TRACKS = ["_comp_", "_roto_", "_cleanup_"]
    names.TASK_REV_TRACKS = ["_compRev_", "_rotoRev_", "_cleanupRev_"]
    fakes = {
        "hiero": hiero, "hiero.core": core, "hiero.ui": ui,
        "LGA_NKS_Shared": types.ModuleType("LGA_NKS_Shared"),
        "LGA_NKS_Shared.LGA_NKS_GetClip": names,
    }
    load(SCRIPT, source, fakes).main(force_all_clips=selection is None)


def random_sequence(seed):
    rnd = random.Random(seed)
    tracks = []
    for name in ("EditRef", "_COMP_", "_roto_", "_compRev_", "aPlate"):
        track = Track(name)
        for _ in range(rnd.randint(0, 8)):
            kind = EffectTrackItem if rnd.random() < 0.1 else TrackItem
            path = rnd.choice(["/a/x_v00.exr", "/a/x_v000.exr", "/a/x_V012.exr", "/a/x.exr", ""])
            track.clips.append(kind(track, path, rnd.random() < 0.5))
        tracks.append(track)
    return Sequence(tracks)


class OnClipsOffV00Test(unittest.TestCase):
    def test_same_result_as_previous_code(self):
        old = old_source(SCRIPT)
        if old is None:
            self.skipTest("sin el commit base")
        writes = [0, 0]
        for seed in range(200):
            before, after = random_sequence(seed), random_sequence(seed)
            start = after.states()
            pick = [i for i in range(len(start)) if (i + seed) % 3] if seed % 2 else None
            for index, (source, seq) in enumerate(((old, before), (new_source(SCRIPT), after))):
                clips = seq.clips()
                run(source, seq, None if pick is None else [clips[i] for i in pick])
                writes[index] += seq.writes()
            self.assertEqual(before.states(), after.states(), seed)
            changed = sum(a != b for a, b in zip(start, after.states()))
            self.assertEqual(after.writes(), changed, seed)
            self.assertEqual(after.project().log, ["begin", "end"] if changed else [], seed)
        print("\nON/OFF escrituras antes y ahora:", writes)

    def test_rules_and_second_run_writes_nothing(self):
        sequence = random_sequence(3)
        run(new_source(SCRIPT), sequence)
        for clip in sequence.clips():
            if isinstance(clip, EffectTrackItem):
                continue
            name = clip.track.name().lower()
            off = name == "_comprev_" or (name in ("_comp_", "_roto_") and "_v00" in clip.path)
            self.assertEqual(clip.enabled, not off, (name, clip.path))
        writes, log = sequence.writes(), list(sequence.project().log)
        run(new_source(SCRIPT), sequence)
        self.assertEqual((sequence.writes(), sequence.project().log), (writes, log))

    def test_undo_is_closed_when_a_clip_fails(self):
        track = Track("EditRef")
        track.clips = [TrackItem(track, "", False), TrackItem(track, "", False)]
        track.clips[1].setEnabled = mock.Mock(side_effect=RuntimeError("bloqueado"))
        sequence = Sequence([track])
        run(new_source(SCRIPT), sequence)
        self.assertEqual(sequence.states(), [True, False])
        self.assertEqual(sequence.project().log, ["begin", "end"])


if __name__ == "__main__":
    unittest.main()
