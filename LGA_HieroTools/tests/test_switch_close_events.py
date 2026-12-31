"""
El cambio de timeline solo procesa eventos por un cierre si cerro algo.
"""

import types
import unittest

import test_stop_playback as base


class CloseEventsTest(base.Case):
    def setUp(self):
        super().setUp()
        base.sys.modules["LGA_NKS_Shared.LGA_QtAdapter_HieroTools"].QtWidgets.QApplication = (
            types.SimpleNamespace(instance=lambda: True))
        self.viewer("sequenceviewer.1").widget.deleteLater = lambda: None
        self.switch = self.load("switch_bajo_test", base.SWITCH)
        # Con el recorrido completo de main o con la busqueda por nombre.
        widgets = [viewer.widget for viewer in self.world.viewers]
        self.switch.iter_live_widgets = lambda: iter(widgets)
        self.switch.find_host_windows = lambda *_kinds: widgets
        self.pumps = []
        self.switch._process_events = lambda label=None, **_k: self.pumps.append(label)

    def close(self, name):
        self.switch._close_old_viewer_and_timeline_safe("uk.co.thefoundry." + name, None)

    def test_nothing_closed_no_events(self):
        self.close("sequenceviewer.8")
        self.switch._close_all_other_viewers_and_timelines_safe(
            "uk.co.thefoundry.sequenceviewer.1", None)
        self.assertEqual(self.pumps, [])

    def test_a_close_still_processes_events(self):
        self.close("sequenceviewer.1")
        self.switch._close_all_other_viewers_and_timelines_safe(
            "uk.co.thefoundry.sequenceviewer.8", None)
        self.assertEqual(len(self.pumps), 2)


if __name__ == "__main__":
    unittest.main()
