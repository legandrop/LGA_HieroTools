"""
TL Refresh espera a que la vista se asiente, nunca mas que la espera fija de antes.
"""

import types
import unittest

import test_stop_playback as base


def load_wrap():
    source = base.WRAP.read_text(encoding="utf-8").replace(
        'debug_logger = setup_debug_logging(script_name="TimelineRefreshWrap")',
        "debug_logger = None")
    wrap = types.ModuleType("wrap_bajo_test")
    wrap.__file__ = str(base.WRAP)
    exec(compile(source, str(base.WRAP), "exec"), wrap.__dict__)
    wrap.debug_print = lambda *_a, **_k: None
    return wrap


class SettleTest(base.Case):
    def setUp(self):
        super().setUp()
        self.wrap = load_wrap()
        self.now = 0.0
        self.pumps = 0

        def pump():
            self.pumps += 1

        def sleep(ms):
            self.now += ms / 1000

        self.wrap.time = types.SimpleNamespace(perf_counter=lambda: self.now)
        self.wrap.QtCore = types.SimpleNamespace(
            QCoreApplication=types.SimpleNamespace(processEvents=pump),
            QThread=types.SimpleNamespace(msleep=sleep))

    def wait(self, values, timeout=0.2):
        values = list(values)
        return self.wrap.wait_until_settled(
            lambda: values.pop(0) if len(values) > 1 else values[0], timeout, "x")

    def test_returns_as_soon_as_two_reads_match(self):
        self.assertTrue(self.wait([1, 2, 3, 3]))
        self.assertEqual(self.pumps, 4)
        self.assertLess(self.now, 0.01)

    def test_missing_view_is_not_settled(self):
        self.assertFalse(self.wait([None], timeout=0.01))

    def test_never_waits_longer_than_the_old_sleep(self):
        count = iter(range(10 ** 6))
        self.assertFalse(self.wrap.wait_until_settled(lambda: next(count), 0.2, "x"))
        self.assertLess(self.now, 0.202)

    def test_the_new_viewer_is_part_of_the_view(self):
        self.wrap.get_timeline_state = lambda _t: {"zoom": 1}
        self.viewer("sequenceviewer.1", current=True)
        first = self.wrap.get_refreshed_view(None)
        self.viewer("sequenceviewer.2", current=True)
        self.assertNotEqual(first, self.wrap.get_refreshed_view(None))


if __name__ == "__main__":
    unittest.main()
