"""
find_host_windows(): los mismos visores y timelines que recorrer todas las ventanas.
"""

import gc
import unittest
from unittest import mock

import test_stop_playback as base

VIEWER = "Foundry::Storm::UI::Viewer"
TIMELINE = "Foundry::Storm::UI::TimelineEditor"


class HostWindowsTest(base.Case):
    def setUp(self):
        super().setUp()
        dock = base.Widget(self.world, "Dock", "", self.world.main)
        self.add = lambda cls, name, parent=dock: base.Widget(
            self.world, cls, "uk.co.thefoundry." + name, parent)
        self.add(VIEWER, "sequenceviewer.1")
        self.add(VIEWER, "viewer.2", self.world.main)
        self.add(VIEWER, "viewer.contactsheet.1")
        self.add(TIMELINE, "timeline.3")
        self.add("QWidget", "timeline.4")  # mismo nombre, otra clase
        self.add("SpreadsheetView", "spreadsheet.5")
        self.floating = self.add(VIEWER, "sequenceviewer.6", None)
        adapter = base.sys.modules["LGA_NKS_Shared.LGA_QtAdapter_HieroTools"]
        self.windows.iter_live_widgets = lambda only_top_level=False: iter(
            [self.world.main, self.floating])
        self.assertIsNotNone(adapter)

    def everything(self):
        pending, found = [self.world.main, self.floating], []
        while pending:
            widget = pending.pop(0)
            found.append(widget)
            pending.extend(widget.kids)
        return found

    def names(self, *kinds):
        return sorted(w.name.split("thefoundry.")[1] for w in self.windows.find_host_windows(*kinds))

    def test_same_set_as_the_full_walk(self):
        full = [w for w in self.everything()
                if VIEWER in w.meta.name or "TimelineEditor" in w.meta.name]
        found = self.windows.find_host_windows()
        self.assertEqual(set(map(id, full)), set(map(id, found)))
        self.assertEqual(len(found), 5)

    def test_only_viewers(self):
        self.assertEqual(self.names("viewer"), [
            "sequenceviewer.1", "sequenceviewer.6", "viewer.2", "viewer.contactsheet.1"])

    def test_collector_is_paused_for_the_whole_search(self):
        self.addCleanup(gc.enable)
        real, seen = base.Widget.findChildren, []

        def find_children(widget, *args):
            seen.append(gc.isenabled())
            if fail:
                raise RuntimeError("Qt")
            return real(widget, *args)

        with mock.patch.object(base.Widget, "findChildren", find_children):
            for enabled in (True, False):
                for fail in (False, True):
                    gc.enable() if enabled else gc.disable()
                    try:
                        self.windows.find_host_windows()
                    except RuntimeError:
                        self.assertTrue(fail)
                    self.assertEqual(gc.isenabled(), enabled)
        self.assertTrue(seen)
        self.assertNotIn(True, seen)

    def test_dead_widgets_are_skipped(self):
        self.floating.alive = False
        self.assertNotIn("sequenceviewer.6", self.names())


if __name__ == "__main__":
    unittest.main()
