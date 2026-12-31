"""
TL Refresh deja el visor nuevo como estaba el anterior.
"""

import types
import unittest

import test_stop_playback as base

REFRESH = base.WRAP.with_name("LGA_NKS_Timeline_Refresh.py")
NONE, HALF = "eMaskOverlayNone", "eMaskOverlayHalf"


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


if __name__ == "__main__":
    unittest.main()
