"""
El cambio de timeline cierra y enfoca lo mismo sin recorrer todas las ventanas.
"""

import unittest

import test_stop_playback as base

TIMELINE = "Foundry::Storm::UI::TimelineEditor"


class SwitchWindowsTest(base.Case):
    def setUp(self):
        super().setUp()
        self.walks = 0
        real = self.windows.iter_live_widgets

        def no_full_walk(only_top_level=False):
            self.walks += not only_top_level
            return real(only_top_level)

        base.sys.modules["LGA_NKS_Shared.LGA_QtAdapter_HieroTools"].iter_live_widgets = no_full_walk
        base.sys.modules["LGA_NKS_Shared.LGA_QtAdapter_HieroTools"].QtWidgets.QApplication = (
            base.types.SimpleNamespace(instance=lambda: True))
        self.deleted = []
        for name in ("sequenceviewer.1", "sequenceviewer.2", "viewer.contactsheet.1"):
            self.viewer(name)
        for name in ("timeline.1", "timeline.2"):
            base.Widget(self.world, TIMELINE, "uk.co.thefoundry." + name, self.world.main)
        for widget in self.world.main.kids:
            widget.deleteLater = lambda w=widget: self.deleted.append(w.name[17:])
            widget.windowTitle = lambda w=widget: {"1": "101", "2": "105"}.get(w.name[-1])
        self.switch = self.load("switch_bajo_test", base.SWITCH)

    def test_closes_only_the_original_pair(self):
        result = self.switch._close_old_viewer_and_timeline_safe(
            "uk.co.thefoundry.sequenceviewer.1", "uk.co.thefoundry.timeline.1")
        self.assertEqual(sorted(self.deleted), ["sequenceviewer.1", "timeline.1"])
        self.assertEqual((result[:2], self.walks), ((1, 1), 0))

    def test_the_contact_sheet_is_never_the_original(self):
        self.switch._close_old_viewer_and_timeline_safe(
            "uk.co.thefoundry.viewer.contactsheet.1", "uk.co.thefoundry.timeline.1")
        self.assertEqual(self.deleted, ["timeline.1"])

    def test_closes_the_rest_but_not_the_contact_sheet(self):
        self.switch._close_all_other_viewers_and_timelines_safe(
            "uk.co.thefoundry.sequenceviewer.2", "uk.co.thefoundry.timeline.2")
        self.assertEqual(sorted(self.deleted), ["sequenceviewer.1", "timeline.1"])
        self.assertEqual(self.walks, 0)

    def test_focuses_the_viewer_of_the_target(self):
        focused = []
        for widget in self.world.main.kids:
            widget.show = widget.raise_ = lambda: None
            widget.activateWindow = lambda w=widget: focused.append(w.name[17:])
        self.switch._focus_target_viewer("105")
        self.assertEqual((focused, self.walks), (["sequenceviewer.2"], 0))


if __name__ == "__main__":
    unittest.main()
