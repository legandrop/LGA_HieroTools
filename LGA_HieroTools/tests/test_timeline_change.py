"""
Lo que corre por timer, por red o adentro de otro cambio respeta el cambio de
timeline en curso (LGA_NKS_TimelineChange).

  - solo el cambio de mas afuera descongela la ventana, tambien si algo falla;
  - cerrar un proyecto procesa eventos con la ventana congelada;
  - Download Clip deja los marcadores para despues, sin perder ninguno;
  - un pedido de RemoteNav espera a que termine el cambio y despues se atiende;
  - TL Refresh sin viewer avisa y no toca nada;
  - un segundo cambio espera a que termine el primero, y gana el ultimo pedido;
  - TL Refresh, cerrar un proyecto y un click del Pull se ignoran en el medio;
  - abrir un proyecto y terminar de abrirlo esperan, con tope;
  - abrir o actualizar un proyecto desde el panel se ignora en el medio;
  - el foco de RemoteNav espera, y no toca nada si el timeline ya es otro;
  - el click del Pull no toca un timeline que no es el de la fila.
"""

import ast
import json
import os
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

    def test_whoever_froze_the_outer_one_thaws(self):
        with self.change.timeline_change(freeze=False):
            with self.change.timeline_change():
                pass
            self.assertFalse(self.window.enabled)
        self.assertTrue(self.window.enabled)
        self.window.enabled = False  # congelada por otro: sin freeze no se toca
        with self.change.timeline_change(freeze=False):
            pass
        self.assertFalse(self.window.enabled)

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


class SecondRequestTest(ChangeCase):
    def setUp(self):
        super().setUp()
        self.timers = []
        sys.modules["LGA_NKS_Shared.LGA_QtAdapter_HieroTools"].QtCore.QTimer = (
            types.SimpleNamespace(singleShot=lambda _ms, slot: self.timers.append(slot)))
        self.switch = self.load("switch_bajo_test", base.SWITCH)
        self.runs, self.inside = [], []

        def impl(name, _project, _force):
            self.runs.append(name)
            while name == "afuera" and self.inside:
                self.assertFalse(self.inside.pop(0)())
                self.assertFalse(self.window.enabled)
            return True

        self.switch._switch_to_sequence_impl = impl

    def ask(self, name, project=None):
        return lambda: self.switch.switch_to_sequence_hybrid(name, project)

    def run_timers(self):
        pending, self.timers[:] = list(self.timers), []
        for slot in pending:
            slot()

    def test_the_last_request_runs_when_the_change_ends(self):
        self.inside = [self.ask("102"), self.ask("103", self.project)]
        self.assertTrue(self.ask("afuera")())
        self.assertEqual((self.runs, self.window.enabled), (["afuera"], True))
        self.run_timers()
        self.assertEqual(self.runs, ["afuera", "103"])
        self.assertEqual(self.timers, [])

    def test_it_runs_also_if_the_change_fails(self):
        with self.assertRaises(ValueError):
            with self.change.timeline_change():
                self.ask("102")()
                raise ValueError
        self.run_timers()
        self.assertEqual(self.runs, ["102"])

    def test_a_project_closed_while_waiting_is_not_touched(self):
        with self.change.timeline_change():
            self.ask("102", types.SimpleNamespace())()
        self.run_timers()
        self.assertEqual(self.runs, [])

    def test_a_change_alone_leaves_nothing_pending(self):
        self.ask("afuera")()
        self.assertEqual(self.timers, [])


class PanelTest(ChangeCase):
    def method(self, name, source=PANEL, **values):
        tree = ast.parse(source.read_text(encoding="utf-8"))
        node = next(n for n in ast.walk(tree) if isinstance(n, ast.FunctionDef) and n.name == name)
        scope = dict(hiero=sys.modules["hiero"], debug_print=lambda *_a: None,
                     in_progress=self.change.in_progress,
                     timeline_change=self.change.timeline_change, **values)
        exec(compile(ast.Module([node], []), str(source), "exec"), scope)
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


    def test_closing_a_project_during_a_change_is_ignored(self):
        close = self.method("close_project")
        panel = types.SimpleNamespace(_closing_project_keys=mock.MagicMock())
        with self.change.timeline_change():
            close(panel, types.SimpleNamespace(guid=lambda: "g"))
        self.assertEqual(panel._closing_project_keys.mock_calls, [])

    def poll(self):
        timers, clock, done = [], types.SimpleNamespace(now=100.0), []
        self.ui.activeSequence = lambda: types.SimpleNamespace(
            name=lambda: "101", project=lambda: self.project)
        method = self.method(
            "_poll_post_open", MAX_WAIT_S=self.change.MAX_WAIT_S, POST_OPEN_POLL_MS=50,
            POST_OPEN_STABLE_MS=0, POST_OPEN_TIMEOUT_MS=5000,
            time=types.SimpleNamespace(time=lambda: clock.now),
            QtCore=types.SimpleNamespace(QTimer=types.SimpleNamespace(
                singleShot=lambda _ms, slot: timers.append(slot))))
        panel = types.SimpleNamespace(
            _post_open={"project": self.project, "start": 100.0, "last": "101", "since": 100.0},
            _finish_project_open=lambda _p, name, _ms: done.append(name),
            _call_post_open_done=lambda _d: done.append("aviso"), _poll_post_open="otra vez")
        return (lambda: method(panel)), timers, clock, done

    def test_the_end_of_an_opening_waits_for_a_change(self):
        poll, timers, _clock, done = self.poll()
        with self.change.timeline_change():
            poll()
            self.assertEqual((timers, done), (["otra vez"], []))
        poll()
        self.assertEqual((timers, done), (["otra vez"], ["101", "aviso"]))

    def test_an_opening_does_not_wait_for_itself(self):
        self.window.enabled = False  # begin_project_open()
        poll, timers, _clock, done = self.poll()
        poll()
        self.assertEqual((timers, done), ([], ["101", "aviso"]))

    def test_the_wait_of_an_opening_has_a_limit(self):
        poll, _timers, clock, done = self.poll()
        with self.change.timeline_change():
            poll()
            clock.now += self.change.MAX_WAIT_S
            poll()
        self.assertEqual(done, ["101", "aviso"])

    def test_a_click_in_the_pull_during_a_change_is_ignored(self):
        source = base.PACK / "LGA_NKS_Flow_Rev_Panel_py" / "LGA_NKS_Flow_Pull.py"
        ensure, warning = mock.Mock(return_value=False), mock.Mock()
        go = self.method("navigate_to_pull_result", source=source, show_warning=warning,
                         _ensure_pull_result_sequence_active=ensure)
        with self.change.timeline_change():
            self.assertFalse(go({}))
        self.assertEqual((ensure.mock_calls, warning.mock_calls), ([], []))
        go({})
        self.assertEqual(len(ensure.mock_calls), 1)


    def pull(self, active):
        """Click en una fila de la secuencia 101; `active` es la que queda activa."""
        source = base.PACK / "LGA_NKS_Flow_Rev_Panel_py" / "LGA_NKS_Flow_Pull.py"
        wanted = types.SimpleNamespace(name=lambda: "101", project=lambda: self.project)
        self.ui.activeSequence = lambda: active
        find, warning = mock.Mock(return_value=(None, None)), mock.Mock()
        go = self.method("navigate_to_pull_result", source=source, show_warning=warning,
                         _ensure_pull_result_sequence_active=lambda _d: True,
                         _find_clip_for_navigation=find)
        self.assertFalse(go({"sequence": wanted}))
        return len(find.mock_calls), len(warning.mock_calls)

    def test_a_click_in_the_pull_does_not_touch_another_timeline(self):
        same = types.SimpleNamespace(name=lambda: "101", project=lambda: self.project)
        other = types.SimpleNamespace(name=lambda: "102", project=lambda: self.project)
        namesake = types.SimpleNamespace(name=lambda: "101", project=lambda: "otro")
        self.assertEqual(self.pull(same), (1, 1))
        self.assertEqual([self.pull(s) for s in (other, namesake, None)], [(0, 0)] * 3)

    def test_the_switch_of_the_pull_leaves_the_user_events_out(self):
        qtcore = sys.modules["LGA_NKS_Shared.LGA_QtAdapter_HieroTools"].QtCore
        seen = []
        qtcore.QCoreApplication.processEvents = lambda *args: seen.append(args)
        self.ui.activeSequence = lambda: None
        source = base.PACK / "LGA_NKS_Flow_Rev_Panel_py" / "LGA_NKS_Flow_Pull.py"
        cancelled = mock.Mock()
        ensure = self.method("_ensure_pull_result_sequence_active", source=source, QtCore=qtcore,
                             switch_to_sequence=lambda *_a, **_k: True,
                             cancel_view_retry=cancelled)
        self.assertTrue(ensure({"sequence": types.SimpleNamespace(name=lambda: "101"),
                                "project": self.project}))
        self.assertEqual(seen, [(qtcore.QEventLoop.ExcludeUserInputEvents,)])
        # Si no, la vista guardada del timeline se lleva el playhead del shot.
        cancelled.assert_called_once_with()

    def test_opening_or_updating_a_project_during_a_change_is_ignored(self):
        source = base.PACK / "LGA_NKS_Projects_Panel_py" / "LGA_NKS_ProjectHandler.py"
        core = sys.modules["hiero.core"]
        core.openProject = mock.Mock()
        current = mock.Mock()
        info = {"proyecto_abierto": current, "ruta_version_nueva": __file__, "ruta_hrox": "x.hrox"}
        for name in ("on_project_click", "on_update_project_click"):
            click = self.method(name, source=source, os=os, staticmethod=lambda f: f,
                                show_warning=mock.Mock(), print=lambda *_a: None)
            panel = mock.Mock()
            with self.change.timeline_change():
                click(panel, info)
            self.assertEqual((panel.mock_calls, current.mock_calls, core.openProject.mock_calls),
                             ([], [], []), name)
            click(panel, info)
            core.openProject.assert_called_once()
            core.openProject.reset_mock()
        current.close.assert_not_called()  # lo cierra el panel, que pregunta


class FocusTest(ChangeCase):
    """El foco al clip, que corre un rato despues de cambiar de timeline."""

    def setUp(self):
        super().setUp()
        self.timers, self.results, self.now, self.current = [], [], 0.0, True
        self.seq = types.SimpleNamespace(name=lambda: "101", project=lambda: self.project)
        self.now_active = self.seq
        self.ui.activeSequence = lambda: self.now_active
        clip = types.SimpleNamespace(name=lambda: "clip")
        self.focus = mock.Mock(return_value=(clip, 1, 2))
        source = base.SHARED / "LGA_NKS_ShotNavigation.py"
        node = next(n for n in ast.parse(source.read_text(encoding="utf-8")).body
                    if getattr(n, "name", "") == "_navigate")
        scope = dict(
            traceback=mock.Mock(), hiero=sys.modules["hiero"],
            time=types.SimpleNamespace(monotonic=lambda: self.now),
            MAX_WAIT_S=self.change.MAX_WAIT_S, in_progress=self.change.in_progress,
            same_sequence=self.change.same_sequence, debug_print=lambda *_a: None,
            QtCore=types.SimpleNamespace(QTimer=types.SimpleNamespace(
                singleShot=lambda _ms, slot: self.timers.append(slot))),
            open_projects_for=lambda _p: [self.project], _fold=str,
            find_shot=lambda *_a: (self.seq, clip, "Comp", 1, 1),
            _projects_panel_module=lambda _n: types.SimpleNamespace(
                switch_to_sequence_hybrid=lambda *_a, **_k: True),
            _find_shot_in_sequence=lambda *_a: (None, None, 0), _task_track_for=lambda _t: None,
            _focus_delay_ms=lambda: 250, _focus_clip=self.focus,
            STATUS_ERROR="error", STATUS_OK="ok", _result=lambda status, *_a, **_k: status)
        self.project.name = lambda: "PROJA"
        exec(compile(ast.Module([node], []), str(source), "exec"), scope)
        scope["_navigate"]("PROJA", "0100", None, None, False, self.results.append,
                           lambda: self.current)

    def step(self):
        self.timers.pop(0)()

    def test_without_a_change_it_goes_right_away(self):
        self.step()
        self.assertEqual((len(self.focus.mock_calls), self.results, self.timers), (1, ["ok"], []))

    def test_it_waits_for_a_change(self):
        with self.change.timeline_change():
            self.step()
            self.step()
            self.focus.assert_not_called()
        self.step()
        self.assertEqual((len(self.focus.mock_calls), self.results, self.timers), (1, ["ok"], []))

    def test_the_wait_has_a_limit(self):
        with self.change.timeline_change():
            self.step()
            self.now = self.change.MAX_WAIT_S
            self.step()
        self.focus.assert_not_called()
        self.assertEqual((self.results, self.timers), (["error"], []))

    def test_an_expired_request_does_not_wait(self):
        self.current = False
        with self.change.timeline_change():
            self.step()
        self.assertEqual((self.results, self.timers), (["error"], []))

    def ends_in(self, active):
        self.now_active = active
        self.step()
        self.focus.assert_not_called()
        self.assertEqual((self.results, self.timers), (["error"], []))

    def test_another_timeline_is_not_touched(self):
        self.ends_in(types.SimpleNamespace(name=lambda: "102", project=lambda: self.project))

    def test_without_an_active_timeline_nothing_is_touched(self):
        self.ends_in(None)


class OpenProjectTest(ChangeCase):
    def setUp(self):
        super().setUp()
        self.timers, self.results, self.now, self.current = [], [], 0.0, True
        source = base.SHARED / "LGA_NKS_ShotNavigation.py"
        node = next(n for n in ast.parse(source.read_text(encoding="utf-8")).body
                    if getattr(n, "name", "") == "_open_then_navigate")
        self.core = types.SimpleNamespace(openProject=mock.Mock(return_value="proyecto"))
        scope = dict(
            os=os, traceback=mock.Mock(), hiero=types.SimpleNamespace(core=self.core),
            time=types.SimpleNamespace(monotonic=lambda: self.now),
            MAX_WAIT_S=self.change.MAX_WAIT_S, in_progress=self.change.in_progress,
            QtCore=types.SimpleNamespace(QTimer=types.SimpleNamespace(
                singleShot=lambda _ms, slot: self.timers.append(slot))),
            find_project_hrox=lambda _p: ("x.hrox", ""), debug_print=lambda *_a: None,
            _projects_panel_instance=mock.Mock(), STATUS_ERROR="error",
            _result=lambda status, detail: status)
        exec(compile(ast.Module([node], []), str(source), "exec"), scope)
        scope["_open_then_navigate"](
            "PROJA", "0100", None, None, self.results.append, None, lambda: self.current)

    def step(self):
        self.timers.pop(0)()

    def test_the_project_opens_after_the_change(self):
        with self.change.timeline_change():
            self.step()
            self.step()
            self.core.openProject.assert_not_called()
        self.step()
        self.core.openProject.assert_called_once_with("x.hrox")
        self.assertEqual((self.timers, self.results), ([], []))

    def test_the_wait_has_a_limit(self):
        with self.change.timeline_change():
            self.step()
            self.now = self.change.MAX_WAIT_S
            self.step()
        self.assertEqual((self.timers, self.results), ([], ["error"]))
        self.core.openProject.assert_not_called()

    def test_a_request_that_expired_waiting_opens_nothing(self):
        with self.change.timeline_change():
            self.step()
        self.current = False
        self.step()
        self.assertEqual((self.timers, self.results), ([], ["error"]))
        self.core.openProject.assert_not_called()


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

    def test_during_a_change_it_is_ignored_without_a_false_warning(self):
        self.wrap._refresh = self.runs.append
        with self.change.timeline_change():  # el viewer ya se cerro
            self.wrap.main()
        self.assertEqual((self.runs, self.warnings.mock_calls, self.world.current_calls), ([], [], 0))

    def test_with_viewer_it_refreshes_searching_once(self):
        viewer = self.viewer("sequenceviewer.1", current=True)
        self.wrap._refresh = self.runs.append
        self.wrap.main()
        self.assertEqual(self.runs, [[viewer.widget]])
        self.warnings.assert_not_called()

    def test_if_the_search_fails_it_refreshes_as_always(self):
        self.viewer("sequenceviewer.1", current=True)
        self.wrap.find_host_windows = mock.Mock(side_effect=RuntimeError("Qt"))
        self.wrap._refresh = self.runs.append
        self.wrap.main()
        self.assertEqual(self.runs, [None])


if __name__ == "__main__":
    unittest.main()
