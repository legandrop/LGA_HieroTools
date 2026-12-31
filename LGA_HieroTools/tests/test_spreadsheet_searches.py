"""
Media Spreadsheet: cuantas veces se recorren las ventanas para encontrarlo.
"""

import types
import unittest

import test_stop_playback as base


class SearchTest(base.Case):
    def setUp(self):
        super().setUp()
        self.searches = 0
        real = self.sheets._panels

        def counted():
            self.searches += 1
            return real()

        self.sheets._panels = counted

    def add_plain_sheet(self):
        """Un tab cuya tabla no se ajusta: aca solo interesa cuantas veces se busca."""
        self.world.add_sheet()
        self.world.main.kids[-1].kids[0].meta = base.Meta("OtraTabla")

    def test_refresh_searches_once(self):
        self.add_plain_sheet()
        self.sheets.refresh(self.active)
        self.assertEqual(self.searches, 1)

    def test_a_sheet_opened_by_refresh_is_found(self):
        opened = []

        def open_sheet(sequence):
            opened.append(sequence)
            self.add_plain_sheet()
            return types.SimpleNamespace(window=lambda: None)

        base.sys.modules["hiero.ui"].openInSpreadsheet = open_sheet
        found = []
        real = self.sheets._spreadsheets
        self.sheets._spreadsheets = lambda panels=None: found.append(
            self.sheets._panels() if panels is None else panels) or real(panels)
        self.sheets.refresh(self.active)
        self.assertEqual((opened, len(found[0])), ([self.active], 1))

    def test_switch_counts_tabs_only_when_already_active(self):
        self.viewer("sequenceviewer.1", current=True)
        self.world.add_sheet()
        switch = self.load("switch_bajo_test", base.SWITCH)

        class Corte(BaseException):
            pass

        def stop_here(*_names):
            raise Corte

        switch._close_old_viewer_and_timeline_safe = stop_here
        with self.assertRaises(Corte):
            switch._switch_to_sequence_impl("105", self.project)
        self.assertEqual(self.searches, 1)  # la del cierre

    def test_accumulated_tabs_still_rebuild_the_active_timeline(self):
        self.viewer("sequenceviewer.1", current=True)
        self.world.add_sheet()
        self.world.add_sheet()
        switch = self.load("switch_bajo_test", base.SWITCH)
        switch.spreadsheet_columns.refresh = lambda *_a: 0  # la salida sin cambios

        class Corte(BaseException):
            pass

        def stop_here(*_names):
            raise Corte

        switch._close_old_viewer_and_timeline_safe = stop_here
        with self.assertRaises(Corte):
            switch._switch_to_sequence_impl("101", self.project)
        self.assert_closed_quiet(times=2)


if __name__ == "__main__":
    unittest.main()
