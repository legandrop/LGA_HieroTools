"""
TL Refresh congela el repintado y lo devuelve siempre.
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


class FreezeTest(base.Case):
    def setUp(self):
        super().setUp()
        self.wrap = load_wrap()
        self.steps = []
        self.viewer("sequenceviewer.1", current=True)
        self.world.main.setUpdatesEnabled = self.steps.append
        self.world.main.update = lambda: self.steps.append("update")

    def test_repaints_only_at_the_end(self):
        self.wrap._refresh = lambda _viewers: self.steps.append("refresh")
        self.wrap.main()
        self.assertEqual(self.steps, [False, "refresh", True, "update"])

    def test_repaint_comes_back_after_an_error(self):
        def fail(_viewers):
            raise ValueError

        self.wrap._refresh = fail
        with self.assertRaises(ValueError):
            self.wrap.main()
        self.assertEqual(self.steps, [False, True, "update"])


if __name__ == "__main__":
    unittest.main()
