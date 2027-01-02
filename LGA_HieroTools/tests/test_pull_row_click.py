"""Con clicks seguidos en la tabla del Pull siempre queda la ultima fila."""

import ast
import types
import unittest
from pathlib import Path
from unittest import mock

PULL = Path(__file__).resolve().parents[1] / "LGA_NKS_Flow_Rev_Panel_py" / "LGA_NKS_Flow_Pull.py"
TREE = ast.parse(PULL.read_text(encoding="utf-8"))
METHODS = {"navigate_to_table_row", "_navigate_to_clicked_row", "_open_pending_shot_info"}
STATE = {"_clicked_row", "_pending_shot_info", "_navigating"}


def table(scope):
    node = next(n for n in TREE.body if isinstance(n, ast.ClassDef) and n.name == "GUI_Table")
    body = [n for n in node.body
            if (isinstance(n, ast.FunctionDef) and n.name in METHODS)
            or (isinstance(n, ast.Assign) and n.targets[0].id in STATE)]
    cls = ast.ClassDef("GUI_Table", [], [], body, [])
    exec(compile(ast.fix_missing_locations(ast.Module([cls], [])), str(PULL), "exec"), scope)
    return scope["GUI_Table"]()


class RowClickTest(unittest.TestCase):
    def setUp(self):
        self.queue, self.went, self.opened = [], [], []
        self.waiting, self.fails, self.changing, self.during = [], set(), [], []
        change = types.ModuleType("LGA_NKS_Shared.LGA_NKS_TimelineChange")
        change.in_progress = lambda: bool(self.changing and self.changing.pop())
        patch = mock.patch.dict("sys.modules", {
            "LGA_NKS_Shared": types.ModuleType("LGA_NKS_Shared"), change.__name__: change})
        patch.start()
        self.addCleanup(patch.stop)

        def go(nav, keep_focus):
            self.assertEqual(keep_focus, nav["task_name"] != "t5")
            self.during.pop()() if self.during else None  # navegar procesa eventos
            self.went.append(nav["task_name"])
            return nav["task_name"] not in self.fails

        self.table = table({
            "QtCore": types.SimpleNamespace(QTimer=types.SimpleNamespace(
                singleShot=lambda _ms, call: self.queue.append(call))),
            "_is_widget_alive": lambda _w: True,
            "_mouse_clicks_waiting": lambda: bool(self.waiting and self.waiting.pop()),
            "navigate_to_pull_result": go,
            "debug_print": lambda *_a: None,
        })
        self.table.row_navigation_data = [{"task_name": "t%d" % n} for n in range(6)]
        self.table._row_opens_shot_info = lambda nav: nav["task_name"] != "t5"
        self.table._open_shot_info = self.opened.append

    def run_queue(self):
        for _turn in range(100):
            if not self.queue:
                return
            self.queue.pop(0)()
        self.fail("la cola no se vacia: un click quedo esperando para siempre")

    def test_one_click(self):
        self.table.navigate_to_table_row(2, 0)
        self.run_queue()
        self.assertEqual((self.went, self.opened), (["t2"], ["t2"]))
        self.table.navigate_to_table_row(2, 0)
        self.run_queue()
        self.assertEqual((self.went, self.opened), (["t2"] * 2, ["t2"] * 2))

    def test_five_clicks_in_a_row_go_only_to_the_last(self):
        for row in range(5):
            self.table.navigate_to_table_row(row, 0)
        self.run_queue()
        self.assertEqual((self.went, self.opened), (["t4"], ["t4"]))

    def test_clicks_that_windows_still_holds_go_first(self):
        self.table.navigate_to_table_row(0, 0)
        self.waiting = [True]
        self.queue.pop(0)()
        self.assertEqual(self.went, [])
        self.table.navigate_to_table_row(3, 0)
        self.run_queue()
        self.assertEqual((self.went, self.opened), (["t3"], ["t3"]))

    def test_a_click_before_shot_info_opens_skips_the_old_shot(self):
        self.table.navigate_to_table_row(0, 0)
        self.queue.pop(0)()
        self.table.navigate_to_table_row(1, 0)
        self.run_queue()
        self.assertEqual((self.went, self.opened), (["t0", "t1"], ["t1"]))

    def test_if_the_last_row_fails_shot_info_follows_the_playhead(self):
        self.fails = {"t1"}
        self.table.navigate_to_table_row(0, 0)
        self.queue.pop(0)()
        self.table.navigate_to_table_row(1, 0)
        self.run_queue()
        self.assertEqual(self.opened, ["t0"])

    def test_a_row_that_does_not_open_shot_info_cancels_the_previous_one(self):
        self.table.navigate_to_table_row(0, 0)
        self.queue.pop(0)()
        self.table.navigate_to_table_row(5, 0)
        self.run_queue()
        self.assertEqual((self.went, self.opened), (["t0", "t5"], []))

    def test_a_click_during_a_timeline_change_waits_for_it(self):
        self.changing = [True, True]
        self.table.navigate_to_table_row(1, 0)
        self.queue.pop(0)()
        self.table.navigate_to_table_row(3, 0)
        self.run_queue()
        self.assertEqual((self.went, self.opened), (["t3"], ["t3"]))

    def test_a_click_while_the_previous_one_navigates_goes_after_it(self):
        # El cambio de timeline ya termino, pero la navegacion que lo pidio sigue.
        def click_and_process_events():
            self.table.navigate_to_table_row(3, 0)
            self.queue.pop(0)()
            self.assertEqual(self.went, [])

        self.during = [click_and_process_events]
        self.table.navigate_to_table_row(1, 0)
        self.run_queue()
        self.assertEqual((self.went, self.opened), (["t1", "t3"], ["t3"]))

    def test_an_error_navigating_does_not_block_the_next_click(self):
        def fail():
            raise RuntimeError("Hiero")

        self.during = [fail]
        self.table.navigate_to_table_row(1, 0)
        with self.assertRaises(RuntimeError):
            self.run_queue()
        self.table.navigate_to_table_row(2, 0)
        self.run_queue()
        self.assertEqual(self.went, ["t2"])

    def test_closing_the_window_drops_the_click(self):
        self.table.navigate_to_table_row(0, 0)
        self.table._closing = True
        self.run_queue()
        self.assertEqual((self.went, self.opened), ([], []))


if __name__ == "__main__":
    unittest.main()
