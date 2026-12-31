"""
La memoria de vista no guarda ni restaura un playhead invalido.

Un viewer vacio da -2**63 en time(). Ese valor llegaba al JSON de vistas, volvia
con setTime() y se guardaba de nuevo: el archivo no se curaba nunca.
"""

import json
import tempfile
import types
import unittest
from pathlib import Path

import test_stop_playback as base

MEMORY = base.PACK / "LGA_NKS_Projects_Panel_py" / "LGA_NKS_TimelineMemory.py"
INVALID = -9223372036854775808
KEY = "t:/proja::proja_sup::101"


class MemoryTest(base.Case):
    def setUp(self):
        super().setUp()
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.path = Path(folder.name) / "views.json"
        self.memory = self.load("memoria_bajo_test", MEMORY)
        self.memory._LOGS_DIR = folder.name
        self.memory._VIEWS_PATH = str(self.path)
        self.memory._LOG_PATH = str(Path(folder.name) / "memoria.log")
        self.memory._sequence_key = lambda _seq: KEY
        self.controls = {"zoom": types.SimpleNamespace(value=0),
                         "scroll_h": types.SimpleNamespace(value=0)}
        self.memory._find_view_controls = lambda _editor: self.controls
        self.memory._read_value = lambda control, _name: control.value
        self.memory._apply_zoom = lambda control, value: setattr(control, "value", value)
        self.memory._write_value = lambda control, value, _name: setattr(control, "value", value)
        base.sys.modules["hiero.ui"].getTimelineEditor = lambda _seq: object()
        self.current = self.viewer("sequenceviewer.1", current=True)
        self.set_calls = []
        self.current.setTime = self.set_calls.append

    def write(self, playhead, **others):
        views = {KEY: {"playhead": playhead, "zoom": 629, "scroll_h": 40}, **others}
        self.path.write_text(json.dumps(views), encoding="utf-8")

    def saved(self, key=KEY):
        return json.loads(self.path.read_text(encoding="utf-8"))[key]

    def capture(self, frame):
        self.current.frame = frame
        self.assertTrue(self.memory.capture_active())
        return self.saved()["playhead"]

    def test_valid_frame(self):
        valid = self.memory.valid_frame
        self.assertEqual([valid(v) for v in (0, 1, 86400, 2 ** 31 - 1)], [0, 1, 86400, 2 ** 31 - 1])
        for bad in (INVALID, -1, 2 ** 31, 2 ** 63 - 1, None, "12", 1.5, float("nan"), True, []):
            self.assertIsNone(valid(bad), bad)

    def test_a_good_frame_is_saved_and_restored(self):
        self.assertEqual(self.capture(1234), 1234)
        self.assertTrue(self.memory.restore_view(self.active))
        self.assertEqual(self.set_calls, [1234])

    def test_frame_zero_is_a_good_frame(self):
        self.write(500)
        self.assertEqual(self.capture(0), 0)
        self.assertTrue(self.memory.has_playhead(self.active))
        self.memory.restore_view(self.active)
        self.assertEqual(self.set_calls, [0])

    def test_an_invalid_frame_does_not_replace_a_good_one(self):
        self.write(500)
        self.controls["zoom"].value = 77
        self.assertEqual(self.capture(INVALID), 500)
        self.assertEqual(self.saved()["zoom"], 77)

    def test_without_viewer_none_is_asked_for(self):
        self.current.widget.name = "uk.co.thefoundry.viewer.contactsheet.1"
        self.current.widget.visible = False
        for options in ({}, {"has_viewer": False}):
            self.write(500)
            self.assertTrue(self.memory.capture_active(**options))
            self.assertEqual((self.world.current_calls, self.saved()["playhead"]), (0, 500))

    def test_an_invalid_frame_is_never_written(self):
        self.assertIsNone(self.capture(INVALID))

    def test_an_invalid_saved_frame_is_not_applied_but_the_view_is(self):
        self.write(INVALID)
        self.assertTrue(self.memory.has_view(self.active))
        self.assertFalse(self.memory.has_playhead(self.active))
        self.assertTrue(self.memory.restore_view(self.active))
        self.assertEqual(self.set_calls, [])
        self.assertEqual((self.controls["zoom"].value, self.controls["scroll_h"].value), (629, 40))

    def test_the_next_save_heals_the_whole_file(self):
        other = {"playhead": INVALID, "zoom": 12, "scroll_h": 3}
        self.write(INVALID, otra=other)
        self.assertEqual(self.capture(INVALID), None)
        self.assertEqual(self.saved("otra"), {**other, "playhead": None})
        self.assertEqual(self.capture(321), 321)


if __name__ == "__main__":
    unittest.main()
