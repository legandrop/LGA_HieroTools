"""
Durante un cambio de timeline nadie crea un visor vacio.

hiero.ui.currentViewer() crea uno si no hay ninguno. Dos caminos llegaban ahi:
  - el vigia de mascara del BurnIn, cuando el cambio procesa eventos con el
    visor ya cerrado;
  - el propio cambio, si arranca sin visor (proyecto recien cerrado).
"""

import types
import unittest
from unittest import mock

import test_stop_playback as base

BURNIN = base.PACK / "LGA_NKS_BurnIn.py"


class Window:
    """La ventana principal: anota si esta congelada, como QWidget."""

    def __init__(self, main):
        self.main, self.enabled = main, True

    def __getattr__(self, name):
        return getattr(self.main, name)

    def setUpdatesEnabled(self, value):
        self.enabled = value

    def updatesEnabled(self):
        return self.enabled

    def update(self):
        pass


class BlankViewerTest(base.Case):
    def setUp(self):
        super().setUp()
        self.window = Window(self.world.main)
        self.ui = base.sys.modules["hiero.ui"]
        self.ui.mainWindow = lambda: self.window
        self.ui.currentViewer = self.current_viewer
        self.ui.getTimelineEditor = lambda _s: None
        self.ui.openInTimeline = self.open_in_timeline
        self.blank, self.opened = [], []

    def current_viewer(self):
        if self.world.current is None:
            self.blank.append(self.viewer("viewer.9", current=True))
        return self.world.current

    def open_in_timeline(self, sequence):
        self.opened.append(sequence.name())
        self.active = sequence
        self.viewer("sequenceviewer.2", current=True)

    # el cambio
    def switch(self, name="105", **options):
        module = self.load("switch_bajo_test", base.SWITCH)

        class Corte(BaseException):
            pass

        def stop_here(_name):  # lo primero despues de abrir
            raise Corte

        module.import_script = stop_here
        self.told, capture = [], module.timeline_memory.capture_active

        def told_capture(*args):
            self.told.extend(args)
            capture(*args)

        module.timeline_memory.capture_active = told_capture
        with self.assertRaises(Corte):
            module.switch_to_sequence_hybrid(name, self.project, **options)

    def test_switch_without_any_viewer(self):
        self.switch()
        self.assertEqual((self.blank, self.opened), ([], ["105"]))
        self.assertTrue(self.window.enabled)

    def test_switch_with_only_the_hidden_contact_sheet(self):
        self.viewer("viewer.contactsheet.1").widget.visible = False
        self.switch()
        self.assertEqual((self.blank, self.opened), ([], ["105"]))

    def test_a_visible_contact_sheet_is_an_open_viewer(self):
        sheet = self.viewer("viewer.contactsheet.1", current=True)
        self.assertEqual(self.windows.open_viewers(), [sheet.widget])

    def test_if_the_search_fails_the_viewer_is_read_as_always(self):
        self.viewer("sequenceviewer.1", current=True)
        self.windows.open_viewers = mock.Mock(side_effect=RuntimeError("Qt"))
        self.switch()
        self.assertGreater(self.world.saved_playhead or 0, 0)
        self.assertEqual(self.told, [True])

    def test_the_viewers_are_searched_once_and_passed_on(self):
        self.viewer("sequenceviewer.1", current=True)
        self.switch()
        self.assertEqual(self.told, [True])

    def test_without_viewer_the_active_timeline_is_reopened(self):
        self.project.sequences = lambda: [self.active]
        self.active.project = lambda: self.project
        self.switch("101", force_cleanup=True)
        self.assertEqual((self.blank, self.opened), ([], ["101"]))

    def test_with_viewer_the_active_timeline_is_reused(self):
        self.viewer("sequenceviewer.1", current=True)
        self.project.sequences = lambda: [self.active]
        self.switch("101", force_cleanup=True)
        self.assertEqual((self.blank, self.opened), ([], []))

    def test_the_viewer_is_still_read_when_there_is_one(self):
        viewer = self.viewer("sequenceviewer.1", current=True)
        viewer.gain = mock.Mock(return_value=1.5)
        viewer.gamma = viewer.saturation = lambda: 1.0
        self.switch()
        viewer.gain.assert_called_once_with()
        self.assertEqual(self.world.saved_playhead, 100)

    # el vigia
    def burnin(self):
        effect = types.ModuleType("LGA_NKS_BurnIn_Effect")
        effect.viewer_mask_aspect = lambda: 1.5
        effect.apply_mask = lambda _node, _aspect: False
        base.sys.modules["LGA_NKS_BurnIn_Effect"] = effect
        source = BURNIN.read_text(encoding="utf-8")
        start = source.rindex("\ntry:\n    _register()")
        module = types.ModuleType("burnin_bajo_test")
        module.__file__ = str(BURNIN)
        exec(compile(source[:start], str(BURNIN), "exec"), module.__dict__)
        module._perf_tick = lambda: None
        module._seq_project_open = lambda _seq: True
        module._burnins_of = lambda _seq: []
        module._viewer_matches_sequence = lambda viewer, _key: viewer is not None
        self.errors = []
        module._log = self.errors.append
        return module

    def test_tick_in_the_middle_of_the_switch(self):
        self.viewer("sequenceviewer.1", current=True)
        self.world.add_sheet()
        burnin, ticks = self.burnin(), []

        def closed(_widget):  # la planilla se lleva el visor y despues hay eventos
            self.world.main.kids.remove(self.world.current.widget)
            self.world.current = None
            burnin._mask_tick()
            ticks.append(burnin._state["mask_in_transition"])

        self.world.closed = closed
        self.switch()
        self.assertEqual((ticks, self.blank, self.errors), ([True], [], []))

    def test_tick_works_again_after_a_switch_that_failed(self):
        self.viewer("sequenceviewer.1", current=True)
        module = self.load("switch_bajo_test", base.SWITCH)
        module._switch_to_sequence_impl = mock.Mock(side_effect=RuntimeError("corte"))
        with self.assertRaises(RuntimeError):
            module.switch_to_sequence_hybrid("105", self.project)
        burnin = self.burnin()
        burnin._mask_tick()
        self.assertEqual(burnin._state["mask_key"][0], 1.5)
        self.assertEqual(self.errors, [])

    def test_a_quiet_tick_does_not_search_windows(self):
        self.viewer("sequenceviewer.1", current=True)
        burnin = self.burnin()
        burnin._mask_tick()
        with mock.patch.object(base.Widget, "findChildren") as search:
            for _tick in range(10):
                burnin._mask_tick()
        search.assert_not_called()

    def test_a_viewer_closed_by_hand_is_not_replaced(self):
        viewer = self.viewer("sequenceviewer.1", current=True)
        burnin, searches = self.burnin(), []
        burnin._mask_tick()
        viewer.widget.alive = False
        self.world.main.kids.remove(viewer.widget)
        self.world.current = None
        search = self.windows.open_viewers
        self.windows.open_viewers = lambda: searches.append(1) or search()
        with mock.patch("time.monotonic", side_effect=[n * 0.5 for n in range(20, 28)]):
            for _tick in range(8):  # 4 s: una busqueda cada 2
                burnin._mask_tick()
        self.assertEqual((self.blank, self.errors, len(searches)), ([], [], 2))
        self.assertTrue(burnin._state["mask_in_transition"])
        # otro viewer: la mascara vuelve sola
        self.viewer("sequenceviewer.2", current=True)
        with mock.patch("time.monotonic", return_value=100.0):
            burnin._mask_tick()
        self.assertEqual(burnin._state["mask_key"][0], 1.5)


if __name__ == "__main__":
    unittest.main()
