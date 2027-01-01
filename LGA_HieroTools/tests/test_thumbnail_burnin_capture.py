import ast
import importlib.util
import types
import unittest
from pathlib import Path
from unittest import mock


ROOT = Path(__file__).resolve().parents[1]
SHARED = ROOT / "LGA_NKS_Shared"
HELPER_PATH = SHARED / "LGA_NKS_ThumbnailCapture.py"
NO_USER_INPUT = "ExcludeUserInputEvents"


def load(name, path):
    spec = importlib.util.spec_from_file_location(name, path)
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def load_helper(qt_core=None):
    """El modulo real, con el StopPlayback real, contra un Hiero y un Qt falsos."""

    def fake(name, **attrs):
        module = types.ModuleType(name)
        module.__dict__.update(attrs)
        return module

    unused = lambda *_args, **_kwargs: None
    hiero = fake("hiero", ui=fake("hiero.ui"))
    modules = {
        "hiero": hiero,
        "hiero.ui": hiero.ui,
        "LGA_NKS_Shared": fake("LGA_NKS_Shared", __path__=[]),
        "LGA_NKS_Shared.LGA_QtAdapter_HieroTools": fake(
            "adapter", QtCore=qt_core or types.SimpleNamespace(), is_widget_alive=unused),
        "LGA_NKS_Shared.LGA_NKS_HostWindows": fake(
            "windows", VIEWER="viewer", find_host_windows=unused,
            is_contact_sheet=unused, open_viewers=unused),
        "LGA_NKS_Shared.LGA_NKS_TimelineChange": fake("change", timeline_change=unused),
    }
    with mock.patch.dict("sys.modules", modules):
        stop = load("stop_playback_test", SHARED / "LGA_NKS_StopPlayback.py")
        modules["LGA_NKS_Shared.LGA_NKS_StopPlayback"] = stop
        with mock.patch.dict("sys.modules", modules):
            return load("thumbnail_capture_test", HELPER_PATH)


class FakeTrack:
    def __init__(
        self,
        name,
        enabled=True,
        fail_on_disable=False,
        ignore_disable=False,
        ignore_enable=False,
    ):
        self._name = name
        self._enabled = enabled
        self.fail_on_disable = fail_on_disable
        self.ignore_disable = ignore_disable
        self.ignore_enable = ignore_enable
        self.states = []

    def name(self):
        return self._name

    def isEnabled(self):
        return self._enabled

    def setEnabled(self, enabled):
        if not enabled and self.ignore_disable:
            self.states.append(enabled)
            return
        if enabled and self.ignore_enable:
            self.states.append(enabled)
            return
        if not enabled and self.fail_on_disable:
            self.states.append(enabled)
            raise RuntimeError("disable failed")
        self._enabled = enabled
        self.states.append(enabled)


class FakeSequence:
    def __init__(self, tracks):
        self._tracks = tracks

    def videoTracks(self):
        return self._tracks


class BurnInCaptureTests(unittest.TestCase):
    def setUp(self):
        self.helper = load_helper()

    def test_disables_exact_burnin_track_during_capture_and_restores_it(self):
        burnin = FakeTrack("BurnIn")
        lookalikes = [
            FakeTrack("burn-in"),
            FakeTrack("BURN_IN"),
            FakeTrack("burn in"),
        ]
        other = FakeTrack("Comp")
        events = []

        def capture():
            self.assertFalse(burnin.isEnabled())
            self.assertTrue(all(track.isEnabled() for track in lookalikes))
            self.assertTrue(other.isEnabled())
            self.assertEqual(1, len(events))
            return "image"

        result = self.helper.capture_viewer_image_without_burnin(
            FakeSequence([other, burnin, *lookalikes]),
            capture,
            process_events=lambda: events.append("refresh"),
        )

        self.assertEqual("image", result)
        self.assertTrue(burnin.isEnabled())
        self.assertTrue(all(track.isEnabled() for track in lookalikes))
        self.assertEqual([], other.states)
        self.assertEqual(2, len(events))

    def test_preserves_a_burnin_that_was_already_disabled(self):
        burnin = FakeTrack("BurnIn", enabled=False)

        result = self.helper.capture_viewer_image_without_burnin(
            FakeSequence([burnin]), lambda: "image"
        )

        self.assertEqual("image", result)
        self.assertFalse(burnin.isEnabled())
        self.assertEqual([], burnin.states)

    def test_restores_track_when_viewer_capture_fails(self):
        burnin = FakeTrack("BurnIn")

        def fail_capture():
            self.assertFalse(burnin.isEnabled())
            raise RuntimeError("viewer failed")

        with self.assertRaisesRegex(RuntimeError, "viewer failed"):
            self.helper.capture_viewer_image_without_burnin(
                FakeSequence([burnin]), fail_capture
            )

        self.assertTrue(burnin.isEnabled())
        self.assertEqual([False, True], burnin.states)

    def test_aborts_capture_and_restores_if_a_burnin_cannot_be_disabled(self):
        first = FakeTrack("BurnIn")
        failing = FakeTrack("BurnIn", fail_on_disable=True)
        capture_calls = []

        with self.assertRaises(self.helper.BurnInTrackError):
            self.helper.capture_viewer_image_without_burnin(
                FakeSequence([first, failing]),
                lambda: capture_calls.append("captured"),
            )

        self.assertEqual([], capture_calls)
        self.assertTrue(first.isEnabled())
        self.assertTrue(failing.isEnabled())

    def test_aborts_if_hiero_silently_keeps_the_burnin_enabled(self):
        burnin = FakeTrack("BurnIn", ignore_disable=True)
        capture_calls = []

        with self.assertRaises(self.helper.BurnInTrackError):
            self.helper.capture_viewer_image_without_burnin(
                FakeSequence([burnin]),
                lambda: capture_calls.append("captured"),
            )

        self.assertEqual([], capture_calls)
        self.assertTrue(burnin.isEnabled())

    def test_no_sequence_still_allows_capture(self):
        self.assertEqual(
            "image",
            self.helper.capture_viewer_image_without_burnin(None, lambda: "image"),
        )

    def test_restore_failure_is_reported_even_when_capture_also_fails(self):
        burnin = FakeTrack("BurnIn", ignore_enable=True)

        with self.assertRaisesRegex(
            self.helper.BurnInTrackError, "No se pudo restaurar"
        ) as raised:
            self.helper.capture_viewer_image_without_burnin(
                FakeSequence([burnin]),
                lambda: (_ for _ in ()).throw(RuntimeError("viewer failed")),
            )

        self.assertIsInstance(raised.exception.__cause__, RuntimeError)
        self.assertFalse(burnin.isEnabled())


class Signal:
    def __init__(self):
        self.slots = []

    def connect(self, slot):
        self.slots.append(slot)

    def disconnect(self, slot):
        self.slots.remove(slot)

    def emit(self, *args):
        for slot in list(self.slots):
            slot(*args)


class Studio:
    """
    Viewer, track y bucle de eventos falsos, con lo medido en Nuke Studio 17:
    reproduciendo, cada vuelta de eventos corre el playhead; prender o apagar un
    track rearma el viewer en la vuelta siguiente, lo pausa y despues sigue solo;
    el cuadro rearmado aparece `render` segundos despues.
    """

    def __init__(self, frame=100, speed=0, render=0.1, burnin=True, enabled=True):
        self.clock, self.frame, self.speed, self.render = 0.0, frame, speed, render
        self.burnin = FakeTrack("BurnIn", enabled=enabled)
        self.sequence = FakeSequence([self.burnin] if burnin else [])
        self.seen_state = enabled
        self.shown = (frame, burnin and enabled)  # lo que se ve: cuadro y BurnIn
        self.ready_at = self.next_speed = None
        self.calls, self.input_allowed = [], 0
        self.fail_image = self.silent = False
        self.stale = []  # avisos viejos que llegan al rearmar
        self.frameDisplayed = Signal()
        core = types.SimpleNamespace(
            QEventLoop=types.SimpleNamespace(ExcludeUserInputEvents=NO_USER_INPUT),
            QCoreApplication=types.SimpleNamespace(
                processEvents=self.events, sendPostedEvents=self.rebuild),
            QThread=types.SimpleNamespace(msleep=lambda ms: self.sleep(ms / 1000)),
        )
        self.helper = load_helper(core)
        self.helper.time = types.SimpleNamespace(
            perf_counter=lambda: self.clock, sleep=self.sleep)

    def sleep(self, seconds):
        self.clock += seconds

    def rebuild(self, *_args):
        if self.burnin.isEnabled() == self.seen_state:
            return
        self.seen_state = self.burnin.isEnabled()
        self.ready_at = self.clock + self.render
        for frame in self.stale:
            self.frameDisplayed.emit(frame)

    def events(self, flags=None, *_args):
        self.input_allowed += flags != NO_USER_INPUT
        self.rebuild()
        if self.next_speed is not None:
            self.speed, self.next_speed = self.next_speed, None
        if self.speed:
            self.frame += self.speed
            self.shown = (self.frame - 30, self.shown[1])  # muestra con atraso
        if self.ready_at is not None and self.clock >= self.ready_at:
            self.ready_at = None
            self.shown = (self.frame, self.seen_state)
            if not self.silent:
                self.frameDisplayed.emit(self.frame)

    # Viewer de hiero
    def time(self):
        return self.frame

    def setTime(self, frame):
        self.calls.append(("setTime", frame))
        self.frame, self.ready_at = frame, self.clock + self.render

    def playbackSpeed(self):
        return self.speed

    def stop(self):
        self.calls.append("stop")
        self.frame += 1  # un cuadro mas antes de frenar
        self.speed, self.ready_at = 0, self.clock + self.render

    def setPlaybackSpeed(self, speed):
        self.calls.append(("speed", speed))
        self.next_speed = speed  # recien se ve al procesar eventos

    def image(self):
        if self.fail_image:
            raise RuntimeError("Internal C++ object already deleted")
        return self.shown

    def capture(self, zoom=lambda: True):
        return self.helper.capture_viewer_snapshot(self, self.sequence, zoom)


class SnapshotTests(unittest.TestCase):
    def test_playing_captures_the_playhead_and_keeps_playing(self):
        for speed in (1, -1):
            with self.subTest(speed=speed):
                studio = Studio(frame=100, speed=speed)
                self.assertEqual((100, False), studio.capture())
                self.assertEqual("stop", studio.calls[0])
                self.assertEqual(("speed", speed), studio.calls[-1])
                self.assertTrue(studio.burnin.isEnabled())

    def test_a_still_viewer_is_neither_stopped_nor_started(self):
        studio = Studio()
        self.assertEqual((100, False), studio.capture())
        self.assertEqual([], studio.calls)
        self.assertEqual([False, True], studio.burnin.states)

    def test_user_input_waits_until_the_capture_ends(self):
        for speed in (0, 1):
            studio = Studio(speed=speed)
            studio.capture()
            self.assertEqual(0, studio.input_allowed)

    def test_closed_viewer_restores_track_playback_and_signal(self):
        studio = Studio(speed=1)
        studio.fail_image = True
        with self.assertRaisesRegex(RuntimeError, "already deleted"):
            studio.capture()
        self.assertTrue(studio.burnin.isEnabled())
        self.assertEqual(("speed", 1), studio.calls[-1])
        self.assertEqual([], studio.frameDisplayed.slots)

    def test_keeps_playing_when_it_cannot_go_back_to_the_playhead(self):
        studio = Studio(speed=-1)
        studio.setTime = mock.Mock(side_effect=RuntimeError("no time"))
        with self.assertRaisesRegex(RuntimeError, "no time"):
            studio.capture()
        self.assertEqual(("speed", -1), studio.calls[-1])
        self.assertEqual([], studio.burnin.states)

    def test_a_queued_second_click_also_captures_the_playhead(self):
        studio = Studio(speed=1)
        studio.capture()
        frame = studio.time()
        self.assertEqual((frame, False), studio.capture())
        self.assertEqual(2, studio.calls.count("stop"))

    def test_a_viewer_that_never_resumes_does_not_hang(self):
        studio = Studio(speed=1)
        studio.setPlaybackSpeed = lambda _speed: None
        self.assertEqual((100, False), studio.capture())
        self.assertLess(studio.clock, 2)

    def test_failed_resume_does_not_lose_the_image(self):
        studio = Studio(speed=1)
        studio.setPlaybackSpeed = mock.Mock(side_effect=RuntimeError("closed"))
        self.assertEqual((100, False), studio.capture())

    def test_failed_zoom_still_captures(self):
        self.assertEqual((100, False), Studio().capture(zoom=lambda: False))

    def test_burnin_off_or_missing(self):
        for options in ({"enabled": False}, {"burnin": False}):
            with self.subTest(**options):
                studio = Studio(**options)
                self.assertEqual((100, False), studio.capture())
                self.assertEqual([], studio.burnin.states)


class WaitForFrameTests(unittest.TestCase):
    """Se lee cuando el viewer avisa que mostro el cuadro, con tope de 0,5 s."""

    def waited(self, studio):
        """Segundos hasta leer la imagen, y la imagen."""
        read, seen = studio.image, []
        studio.image = lambda: seen.append(studio.clock) or read()
        started = studio.clock
        image = studio.capture()
        return seen[0] - started, image

    def test_reads_as_soon_as_the_frame_is_shown(self):
        for speed in (0, 1):
            with self.subTest(speed=speed):
                seconds, image = self.waited(Studio(speed=speed, render=0.1))
                self.assertEqual((100, False), image)
                self.assertAlmostEqual(0.1, seconds, delta=0.02)

    def test_ignores_what_was_shown_before_the_track_went_off(self):
        studio = Studio(render=0.2)
        studio.stale = [100]
        seconds, image = self.waited(studio)
        self.assertEqual((100, False), image)
        self.assertGreaterEqual(seconds, 0.2)

    def test_ignores_another_frame(self):
        studio = Studio(render=0.2)
        studio.shown = (90, True)
        events = studio.events

        def late_frame(*args):
            if studio.clock < 0.1:
                studio.frameDisplayed.emit(90)
            events(*args)

        studio.helper.QtCore.QCoreApplication.processEvents = late_frame
        self.assertEqual((100, False), self.waited(studio)[1])

    def test_silent_viewer_waits_the_old_half_second(self):
        studio = Studio(render=0.3)
        studio.silent = True
        seconds, image = self.waited(studio)
        self.assertEqual((100, False), image)
        self.assertAlmostEqual(0.5, seconds, delta=0.01)

    def test_host_without_the_signal(self):
        studio = Studio(render=0.3)
        studio.silent = True
        del studio.frameDisplayed
        self.assertAlmostEqual(0.5, self.waited(studio)[0], delta=0.01)

    def test_signal_is_connected_once_and_released(self):
        studio = Studio()
        during = []
        studio.capture(zoom=lambda: during.append(len(studio.frameDisplayed.slots)) or True)
        self.assertEqual([1], during)
        self.assertEqual([], studio.frameDisplayed.slots)


class CaptureIntegrationTests(unittest.TestCase):
    CASES = (
        (
            ROOT / "LGA_NKS_Flow_S3_Panel_py" / "LGA_NKS_Flow_Thumbs.py",
            "main",
        ),
        (
            ROOT / "LGA_NKS_Flow_S3_Panel_py" / "LGA_NKS_Flow_UpdateThumb.py",
            "capture_viewer_snapshot_to_temp",
        ),
        (
            ROOT / "LGA_NKS_Flow_S3_Panel_py" / "LGA_NKS_Flow_CreateShot.py",
            "create_shot_thumbnail",
        ),
    )

    def test_every_thumbnail_entry_point_uses_the_shared_guard(self):
        for source_path, function_name in self.CASES:
            with self.subTest(source=source_path.name, function=function_name):
                tree = ast.parse(source_path.read_text(encoding="utf-8-sig"))
                function = next(
                    node
                    for node in tree.body
                    if isinstance(node, ast.FunctionDef) and node.name == function_name
                )
                calls = {
                    node.func.id
                    for node in ast.walk(function)
                    if isinstance(node, ast.Call) and isinstance(node.func, ast.Name)
                }
                self.assertIn("capture_viewer_snapshot", calls)
                # La espera y la lectura viven solo en el modulo compartido.
                methods = {
                    (getattr(node.func.value, "id", None), node.func.attr)
                    for node in ast.walk(function)
                    if isinstance(node, ast.Call)
                    and isinstance(node.func, ast.Attribute)
                }
                self.assertNotIn(("time", "sleep"), methods)
                self.assertNotIn(("viewer", "image"), methods)
                self.assertNotIn(("QApplication", "processEvents"), methods)


if __name__ == "__main__":
    unittest.main()
