"""
TL Refresh deja el visor nuevo como estaba el anterior.
"""

import types
import unittest

import test_stop_playback as base

REFRESH = base.WRAP.with_name("LGA_NKS_Timeline_Refresh.py")
NONE, HALF = "eMaskOverlayNone", "eMaskOverlayHalf"


FIXED, FILL = "eZoomFixed", "eZoomFill"


class Track:
    def __init__(self, name):
        self.name = name


class Mask:
    """ui.TracksMask."""

    def __init__(self):
        self.data = (True, [])

    def visibleByDefault(self):
        return self.data[0]

    def tracks(self):
        return tuple(self.data[1])

    def setVisibleByDefault(self, value):
        self.data = (value, self.data[1])

    def setTracks(self, tracks):
        self.data = (self.data[0], list(tracks))


class SettingsViewer:
    """La parte del visor que cubren los ajustes, con el registro de lo escrito."""

    SIMPLE = {"compareMode": "under", "layoutMode": "free", "currentLayerName": "rgba",
              "channels": "rgb", "playbackMode": "repeat", "frameIncrement": 12,
              "proxyResolution": "auto", "warningOverlay": "none"}
    SETTERS = {"setCompareMode": "compareMode", "setLayoutMode": "layoutMode",
               "setLayer": "currentLayerName", "setChannels": "channels",
               "setPlaybackMode": "playbackMode", "setFrameIncrement": "frameIncrement",
               "setProxyResolution": "proxyResolution", "setWarningOverlay": "warningOverlay"}

    def __init__(self, **values):
        self.values = dict(self.SIMPLE, **values)
        self.masks, self.sequence_b = [Mask(), Mask()], None
        self.view = (FILL, None)
        self.writes, self.broken = [], ()

    def __getattr__(self, name):
        if name in self.broken:
            raise RuntimeError(name)
        if name in self.SIMPLE:
            return lambda: self.values[name]
        if name in self.SETTERS:
            def write(value):
                self.writes.append(name)
                self.values[self.SETTERS[name]] = value
            return write
        raise AttributeError(name)

    def player(self, index):
        return self if index == 0 else types.SimpleNamespace(sequence=lambda: self.sequence_b)

    def send_to_b(self, sequence):
        self.writes.append("sendToViewerB")
        self.sequence_b, self.masks[1] = sequence, Mask()  # secuencia nueva, pistas de cero

    def tracksMask(self, index):
        return self.masks[index]

    def setTracksMask(self, index, mask):
        self.writes.append("setTracksMask")
        self.masks[index] = mask

    def zoomMode(self):
        return self.view[0]

    def zoom(self):
        return self.view[1][2]

    def zoomCenter(self):
        return types.SimpleNamespace(x=lambda: self.view[1][0], y=lambda: self.view[1][1])

    def translation(self):
        return types.SimpleNamespace(x=lambda: self.view[1][3], y=lambda: self.view[1][4])

    def setZoomMode(self, mode):
        self.writes.append("setZoomMode")
        self.view = (mode, None)

    def zoomAbsolute(self, x, y, zoom):
        self.writes.append("zoomAbsolute")
        self.view = (FIXED, (x, y, zoom, 0, 0))

    def pan(self, dx, dy):
        x, y, zoom, tx, ty = self.view[1]
        self.view = (FIXED, (x, y, zoom, tx + dx, ty + dy))

    def snapshot(self):
        return (self.values, [mask.data for mask in self.masks], self.sequence_b, self.view)


class StateViewer:
    """Un visor recien abierto: todo en su valor por defecto."""

    def __init__(self, **values):
        self.values = dict(time=0, gain=1.0, gamma=1.0, saturation=1.0,
                           mask_style=NONE, mask_name="", lut="sRGB")
        self.values.update(values)

    def _reader(key):
        return lambda self: self.values[key]

    def _writer(key):
        return lambda self, value: self.values.__setitem__(key, value)

    time, setTime = _reader("time"), _writer("time")
    gain, setGain = _reader("gain"), _writer("gain")
    gamma, setGamma = _reader("gamma"), _writer("gamma")
    saturation, setSaturation = _reader("saturation"), _writer("saturation")
    maskOverlayStyle, setMaskOverlayStyle = _reader("mask_style"), _writer("mask_style")
    maskOverlayName, setMaskOverlayFromRemote = _reader("mask_name"), _writer("mask_name")
    LUT, setLUT = _reader("lut"), _writer("lut")

    def player(self):
        return self


class ViewerStateTest(base.Case):
    def setUp(self):
        super().setUp()
        source = REFRESH.read_text(encoding="utf-8").replace(
            'debug_logger = setup_debug_logging(script_name="TimelineRefresh")',
            "debug_logger = None")
        self.refresh = types.ModuleType("refresh_bajo_test")
        self.refresh.__file__ = str(REFRESH)
        exec(compile(source, str(REFRESH), "exec"), self.refresh.__dict__)
        self.refresh.debug_print = lambda *_a, **_k: None
        base.sys.modules["hiero.ui"].Player = types.SimpleNamespace(
            MaskOverlayStyle=types.SimpleNamespace(eMaskOverlayNone=NONE))
        base.sys.modules["hiero.ui"].Viewer = types.SimpleNamespace(
            ZoomMode=types.SimpleNamespace(eZoomFixed=FIXED))
        base.sys.modules["hiero.ui"].TracksMask = Mask

    def carry(self, **values):
        old, new = StateViewer(**values), StateViewer()
        self.refresh.restore_viewer_state(new, self.refresh.get_viewer_state(old))
        return old.values, new.values

    def test_everything_is_carried_over(self):
        old, new = self.carry(time=1234, gain=1.5, gamma=0.8, saturation=0.0,
                              mask_style=HALF, mask_name="2.35:1", lut="ACES/Rec.709")
        self.assertEqual(new, old)

    def test_an_invalid_frame_is_not_carried(self):
        _old, new = self.carry(time=-9223372036854775808, gain=1.5)
        self.assertEqual((new["time"], new["gain"]), (0, 1.5))

    def test_a_viewer_without_mask_does_not_get_one(self):
        _old, new = self.carry(time=5)
        self.assertEqual((new["mask_style"], new["mask_name"]), (NONE, ""))

    def changed_viewer(self):
        old = SettingsViewer(
            compareMode="difference", layoutMode="wipe", currentLayerName="depth",
            channels="r", playbackMode="bounce", frameIncrement=5,
            proxyResolution="full", warningOverlay="exposure")
        old.sequence_b = types.SimpleNamespace(name=lambda: "101", project=lambda: "PROJA")
        old.masks[0].data = (False, [Track("EditRef"), Track("Comp")])
        old.masks[1].data = (False, [Track("Plate")])
        old.view = (FIXED, (0.3, 0.4, 1.0, 25, -8))
        return old

    def move_settings(self, old, new):
        base.sys.modules["hiero.ui"].sendToViewerB = new.send_to_b  # el activo es el nuevo
        self.refresh.apply_viewer_settings(new, self.refresh.get_viewer_settings(old))

    def test_every_setting_is_carried_over(self):
        old, new = self.changed_viewer(), SettingsViewer()
        self.move_settings(old, new)
        self.assertEqual(new.snapshot(), old.snapshot())
        self.assertEqual(new.writes[-1], "zoomAbsolute")

    def test_the_whole_state_includes_the_settings(self):
        seen = []
        self.refresh.get_viewer_settings = lambda viewer: "ajustes"
        self.refresh.apply_viewer_settings = lambda viewer, value: seen.append(value)
        self.carry(time=5)
        self.assertEqual(seen, ["ajustes"])

    def test_nothing_is_written_when_nothing_changed(self):
        new = SettingsViewer()
        self.move_settings(SettingsViewer(), new)
        self.assertEqual(new.writes, [])

    def test_a_zoom_mode_is_carried_without_numbers(self):
        old, new = SettingsViewer(), SettingsViewer()
        old.view = ("eZoomFit", None)
        self.move_settings(old, new)
        self.assertEqual((new.view, new.writes), (("eZoomFit", None), ["setZoomMode"]))

    def test_the_tracks_do_not_depend_on_the_old_viewer(self):
        old, new = self.changed_viewer(), SettingsViewer()
        base.sys.modules["hiero.ui"].sendToViewerB = new.send_to_b
        settings = self.refresh.get_viewer_settings(old)
        wanted = old.masks[0].data
        old.masks[0].data = (True, [])  # el visor viejo ya se cerro
        self.refresh.apply_viewer_settings(new, settings)
        self.assertEqual(new.masks[0].data, wanted)

    def test_without_the_sequence_in_b_there_is_no_comparison(self):
        def fails(_sequence):
            raise RuntimeError

        for send in (fails, lambda _sequence: None):
            old, new = self.changed_viewer(), SettingsViewer()
            base.sys.modules["hiero.ui"].sendToViewerB = send
            self.refresh.apply_viewer_settings(new, self.refresh.get_viewer_settings(old))
            self.assertEqual((new.values["compareMode"], new.values["layoutMode"], new.masks[1].data),
                             ("under", "free", (True, [])))
            self.assertEqual((new.values["channels"], new.masks[0].data, new.view),
                             ("r", old.masks[0].data, old.view))

    def test_a_viewer_that_never_had_b_keeps_its_layout(self):
        old, new = SettingsViewer(layoutMode="wipe"), SettingsViewer()
        self.move_settings(old, new)
        self.assertEqual((new.values["layoutMode"], new.sequence_b), ("wipe", None))

    def test_another_wrapper_of_the_sequence_in_b_is_enough(self):
        old, new = self.changed_viewer(), SettingsViewer()
        base.sys.modules["hiero.ui"].sendToViewerB = lambda _sequence: new.send_to_b(
            types.SimpleNamespace(name=lambda: "101", project=lambda: "PROJA"))
        self.refresh.apply_viewer_settings(new, self.refresh.get_viewer_settings(old))
        self.assertEqual(new.values["compareMode"], "difference")

    def test_the_frame_is_put_back_if_a_setting_moved_it(self):
        for wanted, final in ((1234, 1234), (-9223372036854775808, 77)):
            old, new = StateViewer(time=wanted), StateViewer()
            self.refresh.apply_viewer_settings = lambda viewer, _value: viewer.setTime(77)
            self.refresh.restore_viewer_state(new, self.refresh.get_viewer_state(old))
            self.assertEqual(new.values["time"], final)

    def test_one_failure_does_not_stop_the_rest(self):
        for broken in ("channels", "setChannels"):
            old, new = self.changed_viewer(), SettingsViewer()
            (old if broken == "channels" else new).broken = (broken,)
            self.move_settings(old, new)
            self.assertEqual(new.values["channels"], "rgb", broken)
            self.assertEqual((new.values["playbackMode"], new.view), ("bounce", old.view), broken)


if __name__ == "__main__":
    unittest.main()
