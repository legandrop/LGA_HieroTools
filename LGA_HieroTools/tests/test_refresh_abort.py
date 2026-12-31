"""
TL Refresh cierra el visor y el timeline viejos solo si abrio los nuevos.

Corre el Wrap y el Timeline_Refresh reales contra un Hiero falso.
"""

import types
import unittest

import test_stop_playback as base
from test_refresh_close_pair import TIMELINE, load_wrap

REFRESH = base.WRAP.with_name("LGA_NKS_Timeline_Refresh.py")
PREFIX = "uk.co.thefoundry."


class AbortTest(base.Case):
    def setUp(self):
        super().setUp()
        self.ui = base.sys.modules["hiero.ui"]
        self.deleted, self.warnings, self.scripts, self.sheets_back = [], [], [], []
        base.sys.modules["LGA_NKS_Shared.LGA_QtAdapter_HieroTools"].QtWidgets.QApplication = (
            types.SimpleNamespace(instance=lambda: True))
        box = types.ModuleType("LGA_NKS_Shared.LGA_NKS_MessageBox")
        box.show_warning = lambda _parent, _title, text: self.warnings.append(text)
        base.sys.modules["LGA_NKS_Shared.LGA_NKS_MessageBox"] = box
        self.sheets.refresh = lambda sequence=None, only_own=False: self.sheets_back.append(sequence) or 0
        self.active.guid = lambda: "guid-101"

        self.wrap = load_wrap()
        source = REFRESH.read_text(encoding="utf-8").replace(
            'debug_logger = setup_debug_logging(script_name="TimelineRefresh")', "debug_logger = None")
        refresh = types.ModuleType("refresh_bajo_test")
        refresh.__file__ = str(REFRESH)
        exec(compile(source, str(REFRESH), "exec"), refresh.__dict__)
        refresh.debug_print = lambda *_a, **_k: None
        refresh.get_viewer_state = lambda _v: {"time": 1}
        refresh.restore_viewer_state = lambda *_a: None

        def script(name):
            self.scripts.append(name)
            return refresh if name == "LGA_NKS_Timeline_Refresh" else None

        self.wrap.import_script = script
        self.wrap.get_timeline_state = lambda *_a: {"zoom_factor": 1}
        self.wrap.restore_timeline_state = lambda *_a: True

        self.old_viewer = self.viewer("sequenceviewer.1", current=True)
        self.old_timeline = self.timeline("timeline.1")
        self.ui.getTimelineEditor = lambda _s: self.old_timeline
        self.world.add_sheet()

    def viewer(self, *args, **options):
        viewer = super().viewer(*args, **options)
        self.watch(viewer.widget)
        return viewer

    def timeline(self, name):
        widget = base.Widget(self.world, TIMELINE, PREFIX + name, self.world.main)
        self.watch(widget)
        return types.SimpleNamespace(window=lambda: widget)

    def watch(self, widget):
        widget.windowTitle = lambda: "101"
        widget.deleteLater = lambda: self.deleted.append(widget.name[len(PREFIX):])

    def refresh(self, viewer=None, timeline=None, opens=True):
        def open_in_timeline(_sequence):
            if not opens:
                return None
            if viewer:
                self.viewer(viewer, current=True)
            return self.timeline(timeline) if timeline else self.old_timeline

        self.ui.openInTimeline = open_in_timeline
        self.wrap.main()
        return sorted(self.deleted)

    def test_a_normal_refresh_closes_the_old_pair(self):
        self.assertEqual(self.refresh("sequenceviewer.2", "timeline.2"), ["sequenceviewer.1", "timeline.1"])
        self.assertEqual((self.warnings, self.sheets_back), ([], [None]))

    def test_the_viewer_of_a_clip_touches_nothing(self):
        for shown in (None, types.SimpleNamespace(guid=lambda: "guid-clip")):
            self.old_viewer.player = lambda: types.SimpleNamespace(sequence=lambda: shown)
            self.assertEqual(self.refresh("sequenceviewer.2", "timeline.2"), [])
        self.assertEqual((self.scripts, self.world.log, len(self.warnings)), ([], [], 2))

    def test_another_wrapper_of_the_same_sequence_is_the_same(self):
        self.old_viewer.player = lambda: types.SimpleNamespace(
            sequence=lambda: types.SimpleNamespace(guid=lambda: "guid-101", name=lambda: "101"))
        self.assertEqual(self.refresh("sequenceviewer.2", "timeline.2"), ["sequenceviewer.1", "timeline.1"])

    def test_if_it_does_not_open_nothing_is_closed_and_the_sheet_comes_back(self):
        self.assertEqual(self.refresh(opens=False), [])
        self.assertEqual(self.sheets_back, [self.active])
        self.assertEqual(len(self.warnings), 1)
        self.assertNotIn("still open", self.warnings[0])  # no se comprobo
        self.assertNotIn("LGA_NKS_Reduce_SeqWin", self.scripts)

    def test_if_opening_fails_nothing_is_closed_and_the_sheet_comes_back(self):
        def fail(_sequence):
            raise RuntimeError("Hiero")

        self.ui.openInTimeline = fail
        self.wrap.main()
        self.assertEqual((self.deleted, self.sheets_back, len(self.warnings)), ([], [self.active], 1))

    def another_pair(self):
        """Otro timeline abierto con su visor, que no tiene nada que ver."""
        self.viewer("sequenceviewer.7")
        self.timeline("timeline.7")

    def test_another_open_pair_is_never_closed(self):
        self.another_pair()
        self.assertEqual(self.refresh("sequenceviewer.2", "timeline.2"), ["sequenceviewer.1", "timeline.1"])

    def test_with_a_reused_timeline_neither_is_closed(self):
        self.another_pair()
        self.assertEqual(self.refresh("sequenceviewer.2"), [])

    def test_with_a_reused_viewer_neither_is_closed(self):
        self.another_pair()
        self.assertEqual(self.refresh(None, "timeline.2"), [])

    def test_without_the_old_name_nothing_is_closed(self):
        self.another_pair()
        self.old_viewer.window = lambda: None
        self.assertEqual(self.refresh("sequenceviewer.2", "timeline.2"), [])

    def test_nothing_new_nothing_closed(self):
        self.assertEqual(self.refresh(), [])


if __name__ == "__main__":
    unittest.main()
