"""
El cambio de timeline hereda el playhead del visor anterior.

Cerrar el Media Spreadsheet se lleva el visor activo, y hiero.ui.currentViewer()
crea entonces uno vacio cuyo cuadro no es valido: hay que leer el playhead antes.
"""

import unittest

import test_stop_playback as base

INVALID = -9223372036854775808


class PlayheadTest(base.Case):
    def run_switch(self, has_view, has_playhead=None, frame=1234):
        world = self.world
        self.viewer("sequenceviewer.1", current=True).frame = frame
        world.add_sheet()
        switch = self.load("switch_bajo_test", base.SWITCH)
        self.blank = []
        self.restored = []

        def closed(widget):  # la planilla se lleva el visor activo
            world.current.widget.alive = False
            world.main.kids.remove(world.current.widget)
            world.current = None

        def current_viewer():
            if world.current is None:
                world.current = self.viewer("viewer.9")
                world.current.frame = INVALID
                self.blank.append(world.current)
            return world.current

        def open_in_timeline(sequence):
            self.active = sequence
            self.viewer("sequenceviewer.2", current=True).frame = 0

        class Corte(BaseException):
            pass

        def stop_here(_name):
            raise Corte

        world.closed = closed
        ui = base.sys.modules["hiero.ui"]
        ui.currentViewer = current_viewer
        ui.openInTimeline = open_in_timeline
        ui.getTimelineEditor = lambda _s: None
        switch.timeline_memory.has_view = lambda _s: has_view
        switch.timeline_memory.has_playhead = lambda _s: (
            has_view if has_playhead is None else has_playhead)
        switch._restore_playhead = self.restored.append
        switch.import_script = stop_here
        with self.assertRaises(Corte):
            switch._switch_to_sequence_impl("105", self.project)

    def test_the_late_retry_can_be_cancelled(self):
        switch = self.load("switch_bajo_test", base.SWITCH)
        queue, applied = [], []
        switch.QtCore = base.types.SimpleNamespace(QTimer=base.types.SimpleNamespace(
            singleShot=lambda _ms, call: queue.append(call)))
        switch._restore_memory_view = lambda seq, retry: applied.append((seq, retry))
        switch._schedule_view_retry("101")
        switch._schedule_view_retry("105")
        switch._schedule_view_retry("106")
        queue[2]()
        self.assertEqual(applied, [("106", True)])
        switch._schedule_view_retry("107")
        switch.cancel_view_retry()
        for call in queue:
            call()
        self.assertEqual(applied, [("106", True)])

    def test_inherits_the_real_frame(self):
        self.run_switch(has_view=False)
        self.assertEqual(self.restored, [1234])

    def test_a_saved_view_without_playhead_inherits_the_frame(self):
        self.run_switch(has_view=True, has_playhead=False)
        self.assertEqual(self.restored, [1234])

    def test_an_invalid_frame_is_not_inherited(self):
        self.run_switch(has_view=False, frame=INVALID)
        self.assertEqual(self.restored, [None])

    def test_no_blank_viewer_is_created(self):
        self.run_switch(has_view=True)
        self.assertEqual((self.blank, self.restored), ([], []))


if __name__ == "__main__":
    unittest.main()
