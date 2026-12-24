"""Pruebas de LGA_NKS_SendToShotPlayer sin Hiero: matrices, color, tracks y registro."""

import importlib.util
import json
import os
import sys
import tempfile
import types
import unittest

ROOT = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
PATH = os.path.join(ROOT, "LGA_NKS_Edit_Panel_py", "LGA_NKS_SendToShotPlayer.py")


class EffectTrackItem(object):
    def __init__(self, node, first, last, enabled=True):
        self._node, self._first, self._last, self._enabled = node, first, last, enabled

    node = lambda self: self._node
    timelineIn = lambda self: self._first
    timelineOut = lambda self: self._last
    isEnabled = lambda self: self._enabled


class VideoTrack(object):
    def __init__(self, name, items=(), effects=(), enabled=True, blend=False):
        self._name, self._items, self._effects = name, list(items), effects
        self._enabled, self._blend = enabled, blend
        for item in self._items:
            item.track = self

    name = lambda self: self._name
    items = lambda self: self._items
    subTrackItems = lambda self: [list(level) for level in self._effects]
    isEnabled = lambda self: self._enabled
    isBlendEnabled = lambda self: self._blend
    transitions = lambda self: ()


hiero = types.ModuleType("hiero")
hiero.core = types.ModuleType("hiero.core")
hiero.core.EffectTrackItem = EffectTrackItem
hiero.core.VideoTrack = VideoTrack
sys.modules["hiero"] = hiero
sys.modules["hiero.core"] = hiero.core

spec = importlib.util.spec_from_file_location("LGA_NKS_SendToShotPlayer", PATH)
tool = importlib.util.module_from_spec(spec)
spec.loader.exec_module(tool)


class Knob(object):
    def __init__(self, value, curve=None):
        self._value, self._curve = value, curve

    value = lambda self: self._value
    isAnimated = lambda self: self._curve is not None
    arraySize = lambda self: len(self._value) if isinstance(self._value, (list, tuple)) else 1

    def valueAt(self, frame, index=0):
        if self._curve:
            return self._curve(frame)[index]
        return self._value[index] if isinstance(self._value, (list, tuple)) else self._value


class Node(object):
    def __init__(self, node_class, **knobs):
        self._class = node_class
        self._knobs = {k: v if isinstance(v, Knob) else Knob(v) for k, v in knobs.items()}

    Class = lambda self: self._class
    __getitem__ = lambda self, name: self._knobs[name]


class Format(object):
    def __init__(self, width, height, aspect=1.0):
        self._values = (width, height, aspect)

    width = lambda self: self._values[0]
    height = lambda self: self._values[1]
    pixelAspect = lambda self: self._values[2]


class Info(object):
    def __init__(self, path, start):
        self._path, self._start = path, start

    filename = lambda self: self._path
    startFrame = lambda self: self._start


class Clip(object):
    def __init__(self, path, start=1001, fmt=(1920, 1080)):
        self._infos = [Info(path, start)] if path else []
        self._start, self._format = start, Format(*fmt)

    mediaSource = lambda self: self
    fileinfos = lambda self: self._infos
    sourceIn = lambda self: self._start
    format = lambda self: self._format
    effects = lambda self: ()


class Reformat(object):
    def __init__(self, kind="to format", resize="width"):
        self._kind, self._resize = kind, resize

    type = lambda self: self._kind
    resizeType = lambda self: self._resize
    resizeCenter = lambda self: True
    resizeFlip = resizeFlop = resizeTurn = lambda self: False


class TrackItem(object):
    def __init__(self, name, clip, first, last, source_in=0.0, speed=1.0, enabled=True, reformat=None):
        self._name, self._clip, self._range = name, clip, (first, last)
        self._source_in, self._speed, self._enabled = source_in, speed, enabled
        self._reformat = reformat or Reformat()

    name = guid = lambda self: self._name
    source = lambda self: self._clip
    timelineIn = lambda self: self._range[0]
    timelineOut = lambda self: self._range[1]
    sourceIn = lambda self: self._source_in
    playbackSpeed = lambda self: self._speed
    isEnabled = lambda self: self._enabled
    reformatState = lambda self: self._reformat
    sourceMediaColourTransform = lambda self: "ACES - ACES2065-1"
    parent = lambda self: self.track


class Sequence(object):
    def __init__(self, *tracks):
        self._tracks = tracks

    videoTracks = lambda self: self._tracks
    format = lambda self: Format(1920, 1080)
    name = guid = lambda self: "SEQ"
    project = lambda self: self
    framerate = lambda self: self
    toFloat = lambda self: 24.0


EXR = "C:/media/PROJA_010/PROJA_010_%04d.exr"


def transform(**over):
    knobs = dict(translate=[0, 0], rotate=0, scale=1.0, skewX=0, skewY=0, center=[960, 540],
                 skew_order="XY", invert_matrix=False, disable=False)
    knobs.update(over)
    return Node("Transform", **knobs)


class MatrixTests(unittest.TestCase):
    def assertMatrix(self, got, expected, places=4):
        for a, b in zip(got, expected):
            self.assertAlmostEqual(a, b, places)

    def test_transform_matches_nuke(self):
        # Leido del knob `matrix` de un Transform en Nuke Studio 17.
        self.assertMatrix(
            tool.transform_matrix([30, -20], 20, [0.5, 0.8], 0.3, 0.1, [500, 400]),
            (0.46684, -0.04809, 315.81561, 0.22313, 0.83384, -65.09808))

    def test_inverse_undoes_the_transform(self):
        args = ([30, -20], 20, [0.5, 0.8], 0.3, 0.1, [500, 400], "YX")
        product = tool.multiply(tool.transform_matrix(*args), tool.transform_matrix(*args, inverse=True))
        self.assertMatrix(product, tool.IDENTITY)
        self.assertIsNone(tool.transform_matrix([0, 0], 0, [0, 1], 0, 0, [0, 0], inverse=True))

    def test_reformat_types(self):
        source, target = (1280, 1000, 1.0), (1920, 1080, 1.0)
        self.assertMatrix(tool.reformat_matrix(source, target, "width"), (1.5, 0, 0, 0, 1.5, -210))
        self.assertMatrix(tool.reformat_matrix(source, target, "fit"), (1.08, 0, 268.8, 0, 1.08, 0))
        self.assertMatrix(tool.reformat_matrix(source, target, "fill", center=False), (1.5, 0, 0, 0, 1.5, 0))
        self.assertMatrix(tool.reformat_matrix(source, target, "distort"), (1.5, 0, 0, 0, 1.08, 0))

    def test_anamorphic_fit_is_default_framing(self):
        source, target = (2048, 1716, 2.0), (4096, 1716, 1.0)
        matrix = tool.reformat_matrix(source, target, "width")
        self.assertMatrix(matrix, (2, 0, 0, 0, 1, 0))
        self.assertTrue(tool.is_default_framing(matrix, source, target))

    def test_mirror(self):
        self.assertMatrix(tool.mirror_matrix(100, 50, True, True), (-1, 0, 100, 0, -1, 50))


class ColorTests(unittest.TestCase):
    names = tool.ColorSpaceNames()

    def test_grade_is_a_cdl(self):
        cdl = tool.grade_to_cdl([0.02] * 3, [0.9] * 3, [0.0] * 3, [1.2] * 3, [1.0] * 3, [0.01] * 3, [1.3] * 3)
        x = 0.4
        nuke = ((x - 0.02) * 1.2 / 0.88 + 0.01) ** (1 / 1.3)
        self.assertAlmostEqual((x * cdl["slope"][0] + cdl["offset"][0]) ** cdl["power"][0], nuke)
        self.assertIsNone(tool.grade_to_cdl([1] * 3, [1] * 3, [0] * 3, [1] * 3, [1] * 3, [0] * 3, [1] * 3))

    def test_role_becomes_a_color_space(self):
        choices = ["scene_linear\tscene_linear (ACES - ACEScg)", "ACES - ACEScc"]
        self.assertEqual(tool.knob_label_space("scene_linear", choices), "ACES - ACEScg")
        self.assertEqual(tool.knob_label_space("ACES - ACEScc", choices), "ACES - ACEScc")

    def test_neutral_and_empty_effects_are_skipped(self):
        for node in (Node("OCIOFileTransform", file=""),
                     Node("OCIOCDLTransform", slope=1.0, offset=0.0, power=1.0, saturation=1.0),
                     Node("OCIOCDLTransform", slope=2.0, mix=0.0)):
            self.assertEqual(tool.color_transform(node, self.names, "W"), (None, None))

    def test_file_and_inverse(self):
        node = Node("OCIOFileTransform", file="C:/l/a.cube", working_space="ACES - ACEScct",
                    interpolation="tetrahedral", invert=True)
        got, reason = tool.color_transform(node, self.names, "W")
        self.assertIsNone(reason)
        self.assertEqual(got, {"type": "file", "file": "C:/l/a.cube", "working_space": "ACES - ACEScct",
                               "interpolation": "tetrahedral", "inverse": True})

    def test_unsupported_effects_say_why(self):
        for node in (Node("Text2"), Node("Saturation", saturation=0.3), Node("Grade", mix=0.5),
                     Node("Grade", maskChannelInput="rgba.alpha")):
            transform_, reason = tool.color_transform(node, self.names, "W")
            self.assertIsNone(transform_)
            self.assertTrue(reason)


class TimelineTests(unittest.TestCase):
    def test_whole_sequence_and_selection(self):
        first = TrackItem("one", Clip(EXR), 10, 19, 5.0)
        second = TrackItem("two", Clip(EXR), 30, 39, speed=-1.0)
        off = TrackItem("off", Clip(EXR), 50, 59, enabled=False)
        top = TrackItem("top", Clip("C:/media/ref.mov", 1), 12, 15, 3.0)
        sequence = Sequence(VideoTrack("V1", [first, second, off]), VideoTrack("V2", [top], blend=True))

        whole = tool.build_request(sequence)
        self.assertEqual([t["name"] for t in whole["tracks"]], ["V2", "V1"])
        self.assertTrue(whole["premultiply"])
        clips = whole["tracks"][1]["clips"]
        self.assertEqual([c["name"] for c in clips], ["one", "two"])
        self.assertEqual((clips[0]["timeline_in"], clips[0]["timeline_out"]), (11, 20))
        self.assertEqual(clips[0]["source"], "C:/media/PROJA_010/PROJA_010_1001.exr")
        self.assertEqual(clips[0]["source_in"], 1006.0)
        self.assertEqual(clips[1]["speed"], -1.0)
        self.assertNotIn("placement", clips[0])
        # Un video cuenta desde 0.
        self.assertEqual(whole["tracks"][0]["clips"][0]["source_in"], 3.0)
        self.assertEqual(whole["warnings"], [])

        # Una seleccion arranca en el cuadro 1 y conserva el hueco.
        chosen = tool.build_request(sequence, [first, second])
        self.assertEqual([(c["timeline_in"], c["timeline_out"]) for c in chosen["tracks"][0]["clips"]],
                         [(1, 10), (21, 30)])
        self.assertIsNone(tool.build_request(sequence, [off]))

    def test_animated_transform_has_one_matrix_per_frame(self):
        node = transform(translate=Knob([0, 0], lambda frame: (frame * 19.2, 0)))
        item = TrackItem("move", Clip(EXR), 10, 14)
        request = tool.build_request(Sequence(VideoTrack("V1", [item], [[EffectTrackItem(node, 10, 14)]])))
        matrices = request["tracks"][0]["clips"][0]["placement"]["matrices"]
        self.assertEqual(len(matrices), 5)
        self.assertAlmostEqual(matrices[0][2], 0.10)
        self.assertAlmostEqual(matrices[4][2], 0.14)

    def test_partial_effects(self):
        item = TrackItem("clip", Clip(EXR), 0, 9)
        half = EffectTrackItem(transform(scale=0.5), 0, 4)
        cdl = EffectTrackItem(Node("OCIOCDLTransform", slope=2.0, offset=0.0, power=1.0, saturation=1.0), 0, 4)
        request = tool.build_request(Sequence(VideoTrack("V1", [item], [[half], [cdl]])))
        clip = request["tracks"][0]["clips"][0]
        self.assertAlmostEqual(clip["placement"]["matrices"][4][0], 0.5)
        self.assertAlmostEqual(clip["placement"]["matrices"][5][0], 1.0)
        self.assertNotIn("look", clip)
        self.assertIn("does not cover the whole clip", request["warnings"][0])

    def test_effect_on_an_upper_gap_reaches_the_clip_below(self):
        below = TrackItem("below", Clip(EXR), 0, 9)
        hidden = TrackItem("hidden", Clip(EXR), 20, 29)
        cover = TrackItem("cover", Clip(EXR), 20, 29)
        effects = [[EffectTrackItem(transform(scale=0.5), 0, 9), EffectTrackItem(transform(scale=0.5), 20, 29)]]
        request = tool.build_request(
            Sequence(VideoTrack("V1", [below, hidden]), VideoTrack("V2", [cover], effects)))
        clips = {c["name"]: c for t in request["tracks"] for c in t["clips"]}
        self.assertIn("placement", clips["below"])
        self.assertIn("placement", clips["cover"])
        self.assertNotIn("placement", clips["hidden"])

    def test_disabled_resize_is_centered(self):
        item = TrackItem("small", Clip(EXR, fmt=(1280, 1000)), 0, 9, reformat=Reformat("disabled"))
        request = tool.build_request(Sequence(VideoTrack("V1", [item])))
        matrix = request["tracks"][0]["clips"][0]["placement"]["matrices"][0]
        self.assertAlmostEqual(matrix[2] * 1920, 320)
        self.assertAlmostEqual(matrix[5] * 1080, 40)

    def test_clip_without_media_is_reported(self):
        item, slug = TrackItem("ok", Clip(EXR), 0, 9), TrackItem("slug", Clip(""), 10, 19)
        request = tool.build_request(Sequence(VideoTrack("V1", [item, slug])))
        self.assertEqual(len(request["tracks"][0]["clips"]), 1)
        self.assertIn("slug", request["warnings"][0])

    def test_one_selected_clip_means_the_whole_sequence(self):
        one, two = TrackItem("one", Clip(EXR), 0, 9), TrackItem("two", Clip(EXR), 10, 19)
        VideoTrack("V1", [one, two])
        self.assertIsNone(tool.choose_clips([one], False))
        self.assertEqual(tool.choose_clips([one], True), [one])
        self.assertEqual(tool.choose_clips([one, two], False), [one, two])

    def test_media_path_padding(self):
        self.assertEqual(tool.media_path(Clip("C:/m/a.####.exr", 7)), "C:/m/a.0007.exr")
        self.assertEqual(tool.media_path(Clip("C:/m/a_%d.exr", 7)), "C:/m/a_7.exr")
        self.assertEqual(tool.media_path(Clip("C:/m/a.mov", 0)), "C:/m/a.mov")


class RegistryTests(unittest.TestCase):
    def find(self, **data):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "app.json")
            with open(path, "w", encoding="utf-8") as handle:
                json.dump(data, handle)
            return tool.find_shot_player(path, {}, lambda _path: True)

    def test_needs_the_capability(self):
        self.assertEqual(self.find(executable="x.exe", capabilities=["open-timeline-v1"]), ("x.exe", None))
        executable, error = self.find(executable="x.exe", version="1.04", capabilities=["open-stills-v1"])
        self.assertIsNone(executable)
        self.assertIn("Update Shot Player", error)

    def test_not_installed_and_override(self):
        self.assertIn("not installed", tool.find_shot_player("Z:/no/hay.json", {})[1])
        self.assertEqual(
            tool.find_shot_player("Z:/no/hay.json", {tool.OVERRIDE_ENV: "C:/dev/p.exe"}, lambda _p: True),
            ("C:/dev/p.exe", None))


if __name__ == "__main__":
    unittest.main()
