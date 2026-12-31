"""
TL Refresh con otros timelines abiertos: cerrar un tab de Media Spreadsheet se lleva
el visor y el timeline de SU secuencia, asi que solo se cierra el propio.
"""

import types
import unittest

import test_stop_playback as base
from test_refresh_close_pair import TIMELINE, load_wrap


class SheetsCase(base.Case):
    def setUp(self):
        super().setUp()
        self.opened, self.adjusted = [], []
        base.sys.modules["hiero.ui"].openInSpreadsheet = self.open_sheet
        self.sheets.apply = lambda panels=None: self.adjusted.extend(p.title for p in panels) or len(panels)

    def open_sheet(self, sequence):
        self.opened.append(sequence.name())
        self.world.add_sheet(sequence.name())
        return types.SimpleNamespace(window=lambda: None)

    def timelines(self, *titles):
        for number, title in enumerate(titles):
            widget = base.Widget(self.world, TIMELINE, "uk.co.thefoundry.timeline.%d" % number, self.world.main)
            widget.title = title

    def tabs(self, *titles):
        for title in titles:
            self.world.add_sheet(title)

    def left(self):
        return [panel.title for panel in self.sheets._panels()]


class CloseTest(SheetsCase):
    def close(self):
        return self.sheets.close_for_refresh(playback_stopped=True, only=self.active)  # la 101

    def test_the_other_timeline_keeps_its_tab(self):
        self.timelines("105", "101", "103")
        self.tabs("105", "101", "103")
        self.assertEqual((self.close(), self.left()), (1, ["105", "103"]))

    def test_with_one_timeline_all_are_closed_whatever_the_title(self):
        self.timelines("101")
        self.tabs("101", "101", "", "Spreadsheet")
        self.assertEqual((self.close(), self.left()), (4, []))

    def test_old_tabs_of_the_same_timeline_do_not_pile_up(self):
        self.timelines("105", "101")
        self.tabs("101", "105", "101")
        self.assertEqual((self.close(), self.left()), (2, ["105"]))

    def test_two_timelines_with_the_same_name_close_nothing(self):
        self.timelines("101", "101")
        self.tabs("101", "101")
        self.assertEqual((self.close(), self.left()), (0, ["101", "101"]))

    def test_without_a_known_title_nothing_is_closed(self):
        self.timelines("105", "101")
        self.tabs("Media Spreadsheet", "")
        self.assertEqual((self.close(), len(self.left())), (0, 2))
        self.world.main.kids = [kid for kid in self.world.main.kids if kid.title != "101"]
        self.timelines("103")
        self.tabs("101")
        self.assertEqual(self.close(), 0)  # el timeline de la 101 no aparece

    def test_the_switch_still_closes_all(self):
        self.timelines("105", "101")
        self.tabs("105", "101")
        self.assertEqual(self.sheets.close_for_refresh(playback_stopped=True), 2)


class RefreshTest(SheetsCase):
    def refresh(self):
        self.sheets.refresh(only_own=True)
        return self.opened, self.adjusted

    def test_only_its_columns_are_adjusted(self):
        self.timelines("105", "101")
        self.tabs("105", "101")
        self.assertEqual(self.refresh(), ([], ["101"]))

    def test_the_tab_of_another_does_not_count_as_its_own(self):
        self.timelines("105", "101")
        self.tabs("105")
        self.assertEqual(self.refresh(), (["101"], ["101"]))
        self.assertEqual(self.left(), ["105", "101"])

    def test_without_tabs_it_opens_one(self):
        self.timelines("101")
        self.assertEqual(self.refresh(), (["101"], ["101"]))

    def test_with_unknown_titles_no_tab_is_added(self):
        self.timelines("105", "101")
        self.tabs("Media Spreadsheet")
        self.assertEqual(self.refresh(), ([], ["Media Spreadsheet"]))

    def test_the_switch_adjusts_all(self):
        self.tabs("105", "101")
        self.sheets.refresh(self.active)
        self.assertEqual((self.opened, self.adjusted), ([], ["105", "101"]))


class SameNameTest(SheetsCase):
    """Dos proyectos, cada uno con su "101". Aca los tabs se distinguen por numero."""

    def setUp(self):
        super().setUp()
        self.number, self.timeline_number = 0, 100
        self.adjusted_names = []
        self.sheets.apply = lambda panels=None: self.adjusted_names.extend(
            p.objectName() for p in panels) or len(panels)
        self.other = self.open("101")
        self.own = self.open("101")

    def open_sheet(self, sequence):
        self.opened.append(sequence.name())
        self.tab(sequence.name())
        return types.SimpleNamespace(window=lambda: None)

    def tab(self, title):
        self.number += 1
        name = "sheet.%d" % self.number
        base.Widget(self.world, "Foundry::Storm::UI::SpreadsheetView", name, self.world.main)
        panel = self.world.main.kids[-1]
        base.Tree(self.world, "SpreadsheetTreeView", "", panel)
        panel.title = title
        return name

    def open(self, title, sheet=True):
        """openInTimeline(): un timeline y un tab nuevos. Devuelve los dos nombres."""
        tab = self.tab(title) if sheet else None
        self.timeline_number += 1
        name = "uk.co.thefoundry.timeline.%d" % self.timeline_number
        base.Widget(self.world, TIMELINE, name, self.world.main).title = title
        return name, tab

    def names(self):
        return [panel.objectName() for panel in self.sheets._panels()]

    def tl_refresh(self, pair, title="101", sheet=True):
        self.adjusted_names[:] = []
        self.sheets.close_for_refresh(playback_stopped=True, only=self.active, timeline=pair[0])
        new = self.open(title, sheet)
        self.world.main.kids = [kid for kid in self.world.main.kids if kid.objectName() != pair[0]]
        self.sheets.refresh(only_own=True, timeline=new[0])
        return new

    def test_tabs_do_not_pile_up(self):
        first = pair = self.tl_refresh(self.own)
        self.assertEqual(self.names(), [self.other[1], self.own[1], first[1]])  # el de mas
        for _ in range(4):
            pair = self.tl_refresh(pair)
            self.assertEqual(self.names(), [self.other[1], self.own[1], pair[1]])
            self.assertEqual(self.adjusted_names, [pair[1]])
        self.assertIsNone(self.sheets._kept)

    def test_going_from_one_to_the_other(self):
        mine, his = self.tl_refresh(self.own), self.tl_refresh(self.other)
        for _ in range(3):
            mine, his = self.tl_refresh(mine), self.tl_refresh(his)
        self.assertEqual(self.names(), [self.other[1], self.own[1], mine[1], his[1]])

    def test_known_from_when_it_was_alone(self):
        self.world.main.kids = []
        pair = self.tl_refresh(self.open("101"))
        other = self.open("101")
        pair = self.tl_refresh(pair)
        self.assertEqual(self.names(), [other[1], pair[1]])

    def test_a_timeline_reopened_by_hand_is_unknown_again(self):
        pair = self.tl_refresh(self.own)
        by_hand = self.open("101", sheet=False)
        before = self.names()
        self.sheets.close_for_refresh(playback_stopped=True, only=self.active, timeline=by_hand[0])
        self.assertEqual(self.names(), before)
        self.assertIn(pair[1], before)

    def test_without_the_name_of_the_timeline_nothing_is_closed(self):
        self.tl_refresh(self.own)
        before = self.names()
        self.assertEqual(self.sheets.close_for_refresh(playback_stopped=True, only=self.active), 0)
        self.assertEqual(self.names(), before)

    def test_a_known_tab_that_now_shows_another_sequence_stays(self):
        pair = self.tl_refresh(self.own)
        self.sheets._panels()[-1].title = "105"
        self.assertEqual(self.sheets.close_for_refresh(
            playback_stopped=True, only=self.active, timeline=pair[0]), 0)

    def test_if_no_tab_is_born_it_opens_its_own_and_knows_it(self):
        pair = self.tl_refresh(self.own)
        pair = self.tl_refresh(pair, sheet=False)
        self.assertEqual(self.opened, ["101"])
        tab = self.names()[-1]
        self.assertEqual(self.adjusted_names, [tab])
        self.tl_refresh(pair)
        self.assertNotIn(tab, self.names())

    def test_if_nothing_was_closed_and_none_is_born_none_is_added(self):
        self.tl_refresh(self.own, sheet=False)
        self.assertEqual((self.opened, self.names()), ([], [self.other[1], self.own[1]]))

    def test_two_born_tabs_are_not_trusted(self):
        self.sheets.close_for_refresh(playback_stopped=True, only=self.active, timeline=self.own[0])
        extra, new = self.tab("101"), self.open("101")
        self.sheets.refresh(only_own=True, timeline=new[0])
        self.sheets.close_for_refresh(playback_stopped=True, only=self.active, timeline=new[0])
        self.assertTrue({extra, new[1]} <= set(self.names()))

    def test_the_switch_forgets(self):
        self.tl_refresh(self.own)
        self.sheets.close_for_refresh(playback_stopped=True)
        self.assertEqual((self.names(), self.sheets._sheet_of, self.sheets._kept), ([], {}, None))


class WrapTest(SheetsCase):
    def test_refresh_only_touches_its_own(self):
        wrap, calls = load_wrap(), []
        self.viewer("sequenceviewer.1", current=True).player = (
            lambda: types.SimpleNamespace(sequence=lambda: self.active))
        window = types.SimpleNamespace(objectName=lambda: "uk.co.thefoundry.timeline.1")
        editor = types.SimpleNamespace(window=lambda: window)
        base.sys.modules["hiero.ui"].getTimelineEditor = lambda _s: editor
        self.sheets.close_for_refresh = lambda **options: calls.append(options) or 1
        self.sheets.refresh = lambda sequence=None, **options: calls.append((sequence, options)) or 0
        opens = [editor, None]

        def reopen(before_open=None):
            before_open()
            return opens.pop(0), None

        wrap.import_script = lambda name: (
            types.SimpleNamespace(main=reopen) if name == "LGA_NKS_Timeline_Refresh" else None)
        wrap.get_timeline_state = lambda *_a: {"zoom_factor": 1}
        wrap.restore_timeline_state = lambda *_a: True
        wrap._warn = lambda _text: None
        wrap.main()
        wrap.main()
        name = "uk.co.thefoundry.timeline.1"
        close = {"playback_stopped": True, "only": self.active, "timeline": name}
        self.assertEqual(calls, [close, (None, {"only_own": True, "timeline": name}),
                                 close, (self.active, {"only_own": True})])


if __name__ == "__main__":
    unittest.main()
