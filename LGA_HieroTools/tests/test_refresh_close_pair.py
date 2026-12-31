"""
TL Refresh cierra juntos el visor y el timeline viejos, con una sola busqueda.
"""

import types
import unittest

import test_stop_playback as base

TIMELINE = "Foundry::Storm::UI::TimelineEditor"

def load_wrap():
    source = base.WRAP.read_text(encoding="utf-8").replace(
        'debug_logger = setup_debug_logging(script_name="TimelineRefreshWrap")',
        "debug_logger = None")
    wrap = types.ModuleType("wrap_bajo_test")
    wrap.__file__ = str(base.WRAP)
    exec(compile(source, str(base.WRAP), "exec"), wrap.__dict__)
    wrap.debug_print = lambda *_a, **_k: None
    return wrap


class ClosePairTest(base.Case):
    def setUp(self):
        super().setUp()
        self.wrap = load_wrap()
        self.deleted, self.searches = [], 0
        for number in (1, 2):
            self.viewer("sequenceviewer.%d" % number, current=number == 2)
            base.Widget(self.world, TIMELINE, "uk.co.thefoundry.timeline.%d" % number, self.world.main)
        self.viewer("viewer.contactsheet.1")
        for widget in self.world.main.kids:
            widget.windowTitle = lambda: "101"
            widget.deleteLater = lambda w=widget: self.deleted.append(w.name[17:])
        base.sys.modules["LGA_NKS_Shared.LGA_QtAdapter_HieroTools"].QtWidgets.QApplication = (
            types.SimpleNamespace(instance=lambda: True))
        base.sys.modules["hiero.ui"].getTimelineEditor = lambda _s: None
        real = self.wrap.find_host_windows

        def counted(*kinds):
            self.searches += 1
            return real(*kinds)

        self.wrap.find_host_windows = counted

    def test_closes_exactly_the_old_pair(self):
        self.assertTrue(self.wrap.find_and_close_old_viewers_and_timelines_safe(
            "uk.co.thefoundry.sequenceviewer.1", "uk.co.thefoundry.timeline.1"))
        self.assertEqual(sorted(self.deleted), ["sequenceviewer.1", "timeline.1"])

    def test_refresh_searches_once(self):
        new = types.SimpleNamespace(window=lambda: types.SimpleNamespace(
            objectName=lambda: "uk.co.thefoundry.timeline.3"))

        def reopen(before_open=None):
            return new, self.viewer("sequenceviewer.3", current=True)

        self.wrap.import_script = lambda name: (
            types.SimpleNamespace(main=reopen) if name == "LGA_NKS_Timeline_Refresh" else None)
        self.wrap.spreadsheet_columns.refresh = lambda *_a: 0
        self.wrap.get_timeline_state = lambda *_a: {"zoom_factor": 1}
        self.wrap.restore_timeline_state = lambda *_a: True
        window = types.SimpleNamespace(objectName=lambda: "uk.co.thefoundry.timeline.1")
        base.sys.modules["hiero.ui"].getTimelineEditor = (
            lambda _s: types.SimpleNamespace(window=lambda: window))
        self.wrap.main()
        # una para saber si hay viewer y una para cerrar
        self.assertEqual(self.searches, 2)
        self.assertEqual(sorted(self.deleted), ["sequenceviewer.2", "timeline.1"])


if __name__ == "__main__":
    unittest.main()
