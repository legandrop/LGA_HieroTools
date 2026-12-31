"""
Lo que corre por timer, por red o adentro de otro cambio respeta el cambio de
timeline en curso (LGA_NKS_TimelineChange).

  - solo el cambio de mas afuera descongela la ventana, tambien si algo falla;
  - cerrar un proyecto procesa eventos con la ventana congelada;
  - Download Clip deja los marcadores para despues, sin perder ninguno;
  - un pedido de RemoteNav espera a que termine el cambio y despues se atiende;
  - TL Refresh sin viewer avisa y no toca nada.
"""

import ast
import json
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

import test_stop_playback as base
from test_no_blank_viewer import Window
from test_refresh_freeze import load_wrap

PANEL = base.PACK / "LGA_NKS_Projects_Panel.py"
WATCHER = base.PACK / "LGA_NKS_Flow_S3_Panel_py" / "LGA_NKS_DownloadClip_Watcher.py"
REMOTE = base.PACK / "LGA_NKS_RemoteNav.py"


class ChangeCase(base.Case):
    def setUp(self):
        super().setUp()
        self.window = Window(self.world.main)
        self.ui = base.sys.modules["hiero.ui"]
        self.ui.mainWindow = lambda: self.window


class FreezeTest(ChangeCase):
    def test_only_the_outer_change_thaws(self):
        with self.change.timeline_change():
            with self.change.timeline_change():
                self.assertFalse(self.window.enabled)
            self.assertFalse(self.window.enabled)
            self.assertTrue(self.change.in_progress())
        self.assertTrue(self.window.enabled)
        self.assertFalse(self.change.in_progress())

    def test_an_inner_error_does_not_thaw_and_the_outer_one_does(self):
        with self.assertRaises(ValueError):
            with self.change.timeline_change():
                try:
                    with self.change.timeline_change():
                        raise RuntimeError
                except RuntimeError:
                    self.assertFalse(self.window.enabled)
                raise ValueError
        self.assertTrue(self.window.enabled)
        self.assertFalse(self.change.in_progress())

    def test_a_lost_freeze_is_healed(self):
        self.window.enabled = False
        with self.change.timeline_change():
            pass
        self.assertTrue(self.window.enabled)

    def test_without_window_the_work_is_done(self):
        self.ui.mainWindow = mock.Mock(side_effect=RuntimeError)
        done = []
        with self.change.timeline_change():
            done.append(1)
        self.assertEqual((done, self.change.window_frozen()), ([1], False))

    def test_a_switch_inside_a_switch(self):
        switch, seen = self.load("switch_bajo_test", base.SWITCH), []

        def impl(name, _project, _force):
            if name == "afuera":
                switch.switch_to_sequence_hybrid("adentro")
                seen.append(self.window.enabled)
            return True

        switch._switch_to_sequence_impl = impl
        self.assertTrue(switch.switch_to_sequence_hybrid("afuera"))
        self.assertEqual((seen, self.window.enabled), ([False], True))


class PanelTest(ChangeCase):
    def method(self, name, **values):
        tree = ast.parse(PANEL.read_text(encoding="utf-8"))
        node = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == name)
        scope = dict(hiero=sys.modules["hiero"], debug_print=lambda *_a: None,
                     in_progress=self.change.in_progress,
                     timeline_change=self.change.timeline_change, **values)
        exec(compile(ast.Module([node], []), str(PANEL), "exec"), scope)
        return scope[name]

    def test_closing_a_project_processes_events_frozen(self):
        adapter = sys.modules["LGA_NKS_Shared.LGA_QtAdapter_HieroTools"]
        seen = []
        adapter.QtCore.QCoreApplication.processEvents = lambda: seen.append(self.window.enabled)
        widget = self.viewer("sequenceviewer.1").widget
        widget.deleteLater = lambda: seen.append("deleteLater")
        clean = self.method("_cleanup_project_ui_before_close", QtCore=adapter.QtCore,
                            iter_live_widgets=lambda: [widget], is_widget_alive=lambda _w: True)
        clean(None, types.SimpleNamespace(sequences=lambda: []), clean_all_if_last=True)
        self.assertEqual((seen, self.window.enabled), (["deleteLater", False], True))

    def test_the_end_of_an_opening_respects_a_change(self):
        end = self.method("end_project_open")
        with self.change.timeline_change():
            end(None)
            self.assertFalse(self.window.enabled)
        self.window.enabled = False
        end(None)
        self.assertTrue(self.window.enabled)


class WatcherTest(ChangeCase):
    def test_markers_wait_for_the_change(self):
        qtcore = sys.modules["LGA_NKS_Shared.LGA_QtAdapter_HieroTools"].QtCore
        qtcore.QObject = object
        source = WATCHER.read_text(encoding="utf-8").replace(
            'debug_logger = setup_debug_logging(script_name="DownloadClipWatcher")', "debug_logger = None")
        cut = source.index("# Instancia global del watcher")
        with tempfile.TemporaryDirectory() as folder:
            watcher = types.ModuleType("watcher_bajo_test")
            watcher.__file__ = str(Path(folder) / "panel" / "watcher.py")
            path = list(sys.path)
            try:
                exec(compile(source[:cut], str(WATCHER), "exec"), watcher.__dict__)
            finally:
                sys.path[:] = path
            watcher.debug_print = lambda *_a, **_k: None
            markers = Path(folder) / "markers"
            markers.mkdir()
            for name in ("a", "b"):
                (markers / (name + ".json")).write_text(json.dumps(
                    {"success": True, "items": [{"path": name}]}), encoding="utf-8")
            watcher.get_marker_dir = lambda: str(markers)
            done = []
            watcher._find_and_reconnect = lambda path, _kind: done.append(path) or 1
            tick = lambda: watcher.DownloadClipWatcher._on_tick(None)
            with self.change.timeline_change():
                tick()
                self.assertEqual((done, len(list(markers.iterdir()))), ([], 2))
            tick()
            self.assertEqual((sorted(done), list(markers.iterdir())), (["a", "b"], []))


class RemoteNavTest(ChangeCase):
    def setUp(self):
        super().setUp()
        self.timers, self.sent, self.jumps = [], [], []
        test = self

        class Timer:
            def __init__(self, *_args):
                self.timeout = types.SimpleNamespace(connect=lambda _slot: None)

            def setSingleShot(self, _value):
                pass

            def start(self, _ms):
                pass

            stop = lambda self: None

            @staticmethod
            def singleShot(_ms, slot):
                test.timers.append(slot)

        class QObject:
            def __init__(self, _parent=None):
                pass

        qtcore = sys.modules["LGA_NKS_Shared.LGA_QtAdapter_HieroTools"].QtCore
        qtcore.QObject, qtcore.QTimer = QObject, Timer
        qtcore.QCoreApplication.instance = lambda: None
        sys.modules["LGA_NKS_Shared.LGA_QtAdapter_HieroTools"].QtNetwork = types.SimpleNamespace(
            QTcpServer=lambda _p: types.SimpleNamespace(
                newConnection=types.SimpleNamespace(connect=lambda _s: None)))
        navigation = types.ModuleType("LGA_NKS_Shared.LGA_NKS_ShotNavigation")
        navigation.goto_shot = self.goto_shot
        sys.modules["LGA_NKS_Shared.LGA_NKS_ShotNavigation"] = navigation
        sys.modules["LGA_NKS_Shared"].LGA_NKS_ShotNavigation = navigation
        remote = self.load("remote_bajo_test", REMOTE)
        remote.debug_print = lambda *_a: None
        self.server = remote.RemoteNavServer()

    def goto_shot(self, _project, shot, *_args, on_result=None, **_options):
        self.jumps.append((shot, self.window.enabled))
        on_result({"status": "ok"})

    def ask(self, shot="0100"):
        connection = types.SimpleNamespace(
            send=lambda payload, final: self.sent.append((shot, payload["status"])))
        self.server.dispatch(connection, json.dumps(
            {"cmd": "goto_shot", "project": "PROJA", "shot": shot}).encode())

    def run_timers(self):
        pending, self.timers[:] = list(self.timers), []
        for slot in pending:
            slot()

    def test_without_a_change_it_goes_right_away(self):
        self.ask()
        self.assertEqual((self.jumps, self.sent, self.timers), ([("0100", True)], [("0100", "ok")], []))

    def test_a_request_during_a_change_is_attended_after_it(self):
        with self.change.timeline_change():
            self.ask()
            self.run_timers()
            self.run_timers()
            self.assertEqual((self.jumps, self.sent), ([], []))
        self.run_timers()
        self.assertEqual((self.jumps, self.sent, self.timers), ([("0100", True)], [("0100", "ok")], []))
        self.ask("0200")
        self.assertEqual(self.sent[-1], ("0200", "ok"))

    def test_a_request_released_by_the_watchdog_does_not_jump(self):
        with self.change.timeline_change():
            self.ask()
            self.server._on_watchdog()
        self.run_timers()
        self.assertEqual((self.jumps, self.sent, self.timers), ([], [("0100", "error")], []))


class RefreshTest(ChangeCase):
    def setUp(self):
        super().setUp()
        self.wrap = load_wrap()
        self.warnings, self.runs = mock.Mock(), []
        box = types.ModuleType("LGA_NKS_Shared.LGA_NKS_MessageBox")
        box.show_warning = lambda *_args: self.warnings(self.window.enabled)
        sys.modules["LGA_NKS_Shared.LGA_NKS_MessageBox"] = box

    def test_without_viewer_it_warns_and_does_nothing(self):
        self.viewer("viewer.contactsheet.1").widget.visible = False
        self.wrap._refresh = self.runs.append
        self.wrap.main()
        self.warnings.assert_called_once_with(True)
        self.assertEqual((self.runs, self.world.current_calls), ([], 0))

    def test_with_viewer_it_refreshes_searching_once(self):
        viewer = self.viewer("sequenceviewer.1", current=True)
        self.wrap._refresh = self.runs.append
        self.wrap.main()
        self.assertEqual(self.runs, [[viewer.widget]])
        self.warnings.assert_not_called()

    def test_if_the_search_fails_it_refreshes_as_always(self):
        self.wrap.open_viewers = mock.Mock(side_effect=RuntimeError("Qt"))
        self.wrap._refresh = self.runs.append
        self.wrap.main()
        self.assertEqual(self.runs, [None])


if __name__ == "__main__":
    unittest.main()
