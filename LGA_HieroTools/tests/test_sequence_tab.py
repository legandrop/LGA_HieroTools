"""ensure_sequence_open() no recorre todos los widgets en cada click, y no se confia de una pestaña muerta."""

import importlib.util
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

SCRIPT = Path(__file__).resolve().parents[1] / "LGA_NKS_Shared" / "LGA_NKS_SequenceTab.py"


class Widget:
    def __init__(self, title="", kind="Foundry::Hiero::TimelineEditor"):
        self.title, self.kind, self.alive = title, kind, True

    def metaObject(self):
        return types.SimpleNamespace(className=lambda: self.kind)

    def windowTitle(self):
        return self.title

    def parent(self):
        return None


class SequenceTabTest(unittest.TestCase):
    def setUp(self):
        self.widgets, self.walks, self.opened = [], [], []
        self.project = object()
        self.seq = self.sequence("101")
        self.active = self.seq

        def walk():
            self.walks.append(1)
            return iter([w for w in self.widgets if w.alive])

        qt = types.ModuleType("LGA_NKS_Shared.LGA_QtAdapter_HieroTools")
        qt.QtWidgets = types.SimpleNamespace(QStackedWidget=type("Stack", (), {}))
        qt.is_widget_alive = lambda w: w is not None and w.alive
        qt.iter_live_widgets = walk
        hiero = types.ModuleType("hiero")
        hiero.core = types.ModuleType("hiero.core")
        hiero.ui = types.ModuleType("hiero.ui")
        hiero.core.projects = lambda: [self.project]
        hiero.ui.activeSequence = lambda: self.active
        hiero.ui.openInTimeline = self.opened.append
        fakes = {"hiero": hiero, "hiero.core": hiero.core, "hiero.ui": hiero.ui, qt.__name__: qt}
        with mock.patch.dict(sys.modules, fakes):
            spec = importlib.util.spec_from_file_location("sequence_tab_test", str(SCRIPT))
            self.mod = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(self.mod)

    def sequence(self, name):
        return types.SimpleNamespace(
            name=lambda: name, project=lambda: self.project, binItem=lambda: name)

    def test_five_clicks_walk_the_widgets_once(self):
        self.widgets = [Widget("101", "QWidget"), Widget("101")]
        for _ in range(5):
            self.assertTrue(self.mod.ensure_sequence_open(self.seq))
        self.assertEqual((len(self.walks), self.opened), (1, []))

    def test_a_closed_tab_is_reopened(self):
        self.widgets = [Widget("101")]
        self.assertTrue(self.mod.ensure_sequence_open(self.seq))
        self.widgets[0].alive = False
        self.assertTrue(self.mod.ensure_sequence_open(self.seq))
        self.assertEqual(self.opened, ["101"])

    def test_a_tab_that_shows_another_sequence_does_not_count(self):
        self.widgets = [Widget("101")]
        self.assertTrue(self.mod.ensure_sequence_open(self.seq))
        self.widgets[0].title = "102"
        self.assertTrue(self.mod.ensure_sequence_open(self.seq))
        self.assertEqual(self.opened, ["101"])

    def test_a_closed_project_is_still_rejected(self):
        self.widgets = [Widget("101")]
        self.assertTrue(self.mod.ensure_sequence_open(self.seq))
        self.seq.project = lambda: object()
        self.assertFalse(self.mod.ensure_sequence_open(self.seq))


if __name__ == "__main__":
    unittest.main()
