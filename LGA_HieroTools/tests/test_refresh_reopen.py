"""
TL Refresh reabre el timeline aunque cerrar el Media Spreadsheet se lleve el visor.
"""

import types
import unittest

import test_stop_playback as base

REFRESH = base.WRAP.with_name("LGA_NKS_Timeline_Refresh.py")


class ReopenTest(base.Case):
    def setUp(self):
        super().setUp()
        source = REFRESH.read_text(encoding="utf-8").replace(
            'debug_logger = setup_debug_logging(script_name="TimelineRefresh")',
            "debug_logger = None")
        self.refresh = types.ModuleType("refresh_bajo_test")
        self.refresh.__file__ = str(REFRESH)
        exec(compile(source, str(REFRESH), "exec"), self.refresh.__dict__)
        self.refresh.debug_print = lambda *_a, **_k: None
        ui = base.sys.modules["hiero.ui"]
        ui.getTimelineEditor = lambda _s: None
        ui.openInTimeline = self.open
        self.opened = []
        self.steps = []
        self.refresh.get_viewer_state = lambda v: self.steps.append("leer") or {"time": v.frame}
        self.refresh.restore_viewer_state = lambda v, state: self.steps.append(state["time"])
        viewer = self.viewer("sequenceviewer.1", current=True)
        viewer.frame = 77
        viewer.player = lambda: types.SimpleNamespace(sequence=lambda: self.active)

    def open(self, sequence):
        self.steps.append("abrir")
        self.opened.append(sequence)
        self.viewer("sequenceviewer.2", current=True)
        return "timeline nuevo"

    def close_sheets(self):
        self.steps.append("cerrar")
        blank = self.viewer("viewer.9", current=True)
        blank.player = lambda: types.SimpleNamespace(sequence=lambda: None)

    def test_reopens_the_same_sequence_at_the_same_frame(self):
        result = self.refresh.main(before_open=self.close_sheets)
        self.assertEqual(self.opened, [self.active])
        self.assertEqual(self.steps, ["leer", "cerrar", "abrir", 77])
        self.assertEqual(result[0], "timeline nuevo")

    def test_without_sequence_nothing_is_closed(self):
        self.world.current.player = lambda: types.SimpleNamespace(sequence=lambda: None)
        self.refresh.main(before_open=self.close_sheets)
        self.assertEqual(self.steps, ["leer"])


if __name__ == "__main__":
    unittest.main()
