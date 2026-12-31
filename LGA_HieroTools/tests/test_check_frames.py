"""Check Frames: el mismo veredicto por cuadro que con un proceso por EXR, con menos procesos."""

import importlib.util
import logging
import os
from pathlib import Path
import struct
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = Path(os.environ.get("CHECK_FRAMES_SCRIPT")
              or ROOT / "LGA_NKS_Edit_Panel_py" / "LGA_NKS_mediaMissingFrames.py")
REAL_RUN = subprocess.run
NONE = "Ninguno"


class _Signal:
    def __init__(self, *_types):
        self.name = None

    def __set_name__(self, _owner, name):
        self.name = "_signal_" + name

    def __get__(self, instance, _owner):
        if instance is None:
            return self
        return instance.__dict__.setdefault(self.name, _Bound())


class _Bound:
    def __init__(self):
        self.slots, self.sent = [], []

    def connect(self, slot):
        self.slots.append(slot)

    def emit(self, *args):
        self.sent.append(args)
        for slot in self.slots:
            slot(*args)


class _QThread:
    finished = _Signal()

    def __init__(self, parent=None):
        self.qt_parent = parent
        self.started = False

    def start(self):
        self.started = True

    def deleteLater(self):
        pass


class TrackItem:
    """Clip falso. Anota desde que hilo le preguntan algo."""

    def __init__(self, path, first, last, name="clip"):
        self.path, self.first, self.last, self._name = path, first, last, name
        self.threads = set()

    def _seen(self, value):
        self.threads.add(threading.get_ident())
        return value

    def source(self):
        return self._seen(self)

    mediaSource = source

    def fileinfos(self):
        return self._seen([self])

    def filename(self):
        return self._seen(self.path)

    def startTime(self):
        return self._seen(self.first)

    def duration(self):
        return self._seen(self.last - self.first + 1)

    def name(self):
        return self._seen(self._name)


def load_module():
    core = types.ModuleType("hiero.core")
    core.TrackItem = TrackItem
    core._lga_missing_frames_action = mock.MagicMock()
    ui = mock.MagicMock()
    ui.activeSequence.return_value = None
    hiero = types.ModuleType("hiero")
    hiero.core, hiero.ui = core, ui
    qtcore = mock.MagicMock()
    qtcore.QThread, qtcore.Signal = _QThread, _Signal
    widgets = mock.MagicMock()
    widgets.QWidget = type("QWidget", (), {
        "__init__": lambda self, parent=None: None,
        "__getattr__": lambda self, name: self.__dict__.setdefault(name, mock.MagicMock()),
    })
    adapter = types.ModuleType("adapter")
    adapter.QtWidgets, adapter.QtCore = widgets, qtcore
    adapter.QtGui = adapter.Qt = mock.MagicMock()
    style = types.ModuleType("style")
    style.Style = mock.MagicMock()
    fakes = {
        "hiero": hiero, "hiero.core": core, "hiero.ui": ui,
        "LGA_NKS_Shared": types.ModuleType("LGA_NKS_Shared"),
        "LGA_NKS_Shared.LGA_QtAdapter_HieroTools": adapter,
        "LGA_NKS_Shared.LGA_UI_Style_HieroTools": style,
    }
    with mock.patch.dict(sys.modules, fakes):
        spec = importlib.util.spec_from_file_location("check_frames_under_test", str(SCRIPT))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    return module


def exr_bytes():
    """EXR minimo valido: 1x4, un canal half, sin compresion."""
    def attr(name, kind, data):
        return name + b"\0" + kind + b"\0" + struct.pack("<i", len(data)) + data

    box = struct.pack("<4i", 0, 0, 0, 3)
    header = struct.pack("<ii", 20000630, 2) + b"".join((
        attr(b"channels", b"chlist", b"Y\0" + struct.pack("<iiii", 1, 0, 1, 1) + b"\0"),
        attr(b"compression", b"compression", b"\0"),
        attr(b"dataWindow", b"box2i", box),
        attr(b"displayWindow", b"box2i", box),
        attr(b"lineOrder", b"lineOrder", b"\0"),
        attr(b"pixelAspectRatio", b"float", struct.pack("<f", 1)),
        attr(b"screenWindowCenter", b"v2f", struct.pack("<ff", 0, 0)),
        attr(b"screenWindowWidth", b"float", struct.pack("<f", 1)),
    )) + b"\0"
    first = len(header) + 4 * 8
    table = struct.pack("<4Q", *(first + 10 * y for y in range(4)))
    return header + table + b"".join(struct.pack("<iiH", y, 2, 0) for y in range(4))


def verdict_one_by_one(path):
    """La regla de siempre, escrita aparte: un exrheader por archivo."""
    exe = ROOT / "LGA_NKS_Shared" / "OpenEXR_Win" / "exrheader.exe"
    result = REAL_RUN([str(exe), path], capture_output=True, text=True, timeout=5)
    return result.returncode == 0 and "ERROR" not in result.stdout and "invalid" not in result.stdout.lower()


def fake_exrheader(command, **_kwargs):
    """exrheader imitado por nombre de archivo: corta en el primero que no abre."""
    out, err = "", ""
    for path in command[1:]:
        name = os.path.basename(path)
        if "slow" in name:
            raise subprocess.TimeoutExpired(command, 5)
        if "broken" in name:
            return subprocess.CompletedProcess(command, 1, out, "Unable to open")
        out += "\nfile %s:\n\nchannels\n" % path
        if "warned" in name:
            err += "chunk table size too big"
        if "flagged" in name:
            out += "comments: ERROR\n"
    return subprocess.CompletedProcess(command, 0, out, err)


class CheckFramesTest(unittest.TestCase):
    def setUp(self):
        self.module = load_module()
        logging.disable(logging.CRITICAL)
        self.addCleanup(logging.disable, logging.NOTSET)
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(temp.cleanup)
        self.folder = Path(temp.name)

    def worker(self, items):
        clips = [self.module.read_clip(item) for item in items]
        return self.module.WorkerThread(clips)

    def rows(self, items, run=fake_exrheader):
        worker = self.worker(items)
        self.calls = []
        with self.exrheader(run):
            worker.run()
        self.progress = [args[0] for args in worker.update_progress.sent]
        return [args[0] for args in worker.update_table.sent]

    def exrheader(self, run):
        def call(_worker, paths):
            command = ["exrheader"] + paths
            self.calls.append(command)
            return run(command)

        return mock.patch.object(self.module.WorkerThread, "run_exrheader", call)

    def shot(self, names):
        """Un cuadro por clip, para poder nombrar cada archivo."""
        for name in names:
            (self.folder / name).write_bytes(b"x")

    def test_padded_numbers_and_single_files(self):
        self.shot(["a.%04d.exr" % frame for frame in (1, 2, 4, 1000)] + ["still.exr", "broken.exr"])
        for pattern in ("a.%04d.exr", "a.####.exr"):
            row = self.rows([TrackItem(str(self.folder / pattern), 1, 4)])[0]
            self.assertEqual(row[5:], ["3", NONE])
        single = [TrackItem(str(self.folder / name), 1, 1) for name in ("still.exr", "broken.exr", "gone.exr")]
        self.assertEqual([row[5:] for row in self.rows(single)], [[NONE, NONE], [NONE, "1"], ["1", NONE]])

    def unreadable(self, name, first=-2 ** 63, last=-2 ** 63 - 1):
        """Lo que da Hiero con un EXR que no puede leer: duracion 0 y el minimo de int64."""
        return TrackItem(str(self.folder / name), first, last)

    def test_unreadable_media_is_checked_on_disk(self):
        self.shot(["broken.exr", "still.exr"])
        rows = self.rows([self.unreadable(name) for name in ("broken.exr", "still.exr", "gone.exr")])
        self.assertEqual([row[2:] for row in rows], [
            ["?", "?", "?", NONE, "broken.exr"],
            ["?", "?", "?", NONE, NONE],
            ["?", "?", "?", "gone.exr", NONE]])
        opened = {os.path.basename(path) for call in self.calls for path in call[1:]}
        self.assertEqual(opened, {"broken.exr", "still.exr"})

    def test_every_kind_of_bad_range_is_checked(self):
        self.shot(["broken.exr"])
        nan = self.unreadable("broken.exr")
        nan.startTime = lambda: float("nan")
        items = [nan, self.unreadable("broken.exr", 1, 0), self.unreadable("broken.exr", -2 ** 63, -2 ** 63),
                 self.unreadable("broken.exr", 0, 2 ** 63 - 1)]
        self.assertEqual([row[6] for row in self.rows(items)], ["broken.exr"] * 4)

    def test_unreadable_sequence_is_checked_on_disk(self):
        self.shot(["broken.0009.exr", "broken.0010.exr", "broken.v2.0011.exr", "other.0012.exr", "broken.0013.exr.tmp"])
        rows = self.rows([self.unreadable("broken.####.exr"), self.unreadable("broken.%04d.exr"),
                          self.unreadable("gone.%04d.exr")])
        self.assertEqual([row[5:] for row in rows], [
            [NONE, "9, 10"], [NONE, "9, 10"], ["gone.%04d.exr", NONE]])

    def test_a_check_that_fails_is_not_healthy(self):
        self.shot(["50%_a.exr"])
        self.assertEqual(self.rows([TrackItem(str(self.folder / "50%_a.exr"), 1, 1)])[0][6],
                         self.module.NOT_CHECKED)

    def test_healthy_sequence_uses_batches(self):
        for frame in range(1001, 1101):
            (self.folder / ("a.%d.exr" % frame)).write_bytes(b"x")
        rows = self.rows([TrackItem(str(self.folder / "a.%04d.exr"), 1001, 1100)])
        self.assertEqual(rows, [[str(self.folder / "a.%04d.exr"), "clip", "1001", "1100", "100", NONE, NONE]])
        self.assertEqual(len(self.calls), 3)  # antes, 100
        self.assertEqual(sorted(len(call) - 1 for call in self.calls), [20, 40, 40])

    def test_missing_and_bad_frames_keep_their_verdict_and_order(self):
        bad = {1003: "broken", 1010: "flagged", 1050: "slow", 1090: "broken"}
        missing = {1005, 1060}
        for frame in range(1001, 1101):
            if frame not in missing:
                (self.folder / ("a.%d.exr" % frame)).write_bytes(b"x")

        def run(command, **kwargs):
            renamed = []
            for path in command[1:]:
                frame = int(path.split(".")[-2])
                renamed.append(path.replace("a.", bad.get(frame, "a") + "."))
            return fake_exrheader(command[:1] + renamed, **kwargs)

        row = self.rows([TrackItem(str(self.folder / "a.%04d.exr"), 1001, 1100)], run)[0]
        self.assertEqual(row[5], "1005, 1060")
        self.assertEqual(row[6], "1003, 1010, 1050, 1090")
        # Lo dudoso lo decide siempre una lectura de a uno.
        alone = {int(call[1].split(".")[-2]) for call in self.calls if len(call) == 2}
        self.assertTrue(set(bad) <= alone)

    def test_a_batch_that_skips_a_file_is_not_trusted(self):
        for frame in range(1001, 1004):
            (self.folder / ("a.%d.exr" % frame)).write_bytes(b"x")

        def run(command, **kwargs):
            if len(command) > 2:
                return fake_exrheader(command[:-1], **kwargs)  # rc 0, uno sin leer
            return fake_exrheader([command[0], command[1].replace("a.1003", "broken")], **kwargs)

        self.assertEqual(self.rows([TrackItem(str(self.folder / "a.%04d.exr"), 1001, 1003)], run)[0][6], "1003")

    def test_a_batch_with_warnings_is_read_again(self):
        self.shot(["warned.1.exr", "warned.2.exr"])
        row = self.rows([TrackItem(str(self.folder / "warned.%d.exr"), 1, 2)])[0]
        self.assertEqual(row[6], NONE)  # avisar por stderr nunca fue «corrupto»
        self.assertEqual([len(call) for call in self.calls], [3, 2, 2])

    def test_other_items_only_move_the_bar(self):
        self.shot(["a.1.exr"])
        good = TrackItem(str(self.folder / "a.%d.exr"), 1, 1)
        offline = TrackItem(None, 1, 1)
        with mock.patch("builtins.print"):
            rows = self.rows([object(), TrackItem("b.mov", 1, 9), offline, good])
        self.assertEqual(len(rows), 1)
        self.assertEqual(self.progress, [1, 2, 3, 4])

    def test_same_media_twice_is_read_once(self):
        self.shot(["a.1.exr", "a.2.exr"])
        clip = TrackItem(str(self.folder / "a.%d.exr"), 1, 2)
        self.assertEqual(len(self.rows([clip, clip])), 2)
        self.assertEqual(len(self.calls), 1)

    def test_worker_never_touches_hiero(self):
        self.shot(["a.1.exr"])
        clip = TrackItem(str(self.folder / "a.%d.exr"), 1, 1)
        worker = self.worker([clip])
        self.calls = []
        with self.exrheader(fake_exrheader):
            thread = threading.Thread(target=worker.run)
            thread.start()
            thread.join(20)
        self.assertEqual(len(worker.update_table.sent), 1)
        self.assertEqual(clip.threads, {threading.get_ident()})

    def test_cancel_shows_no_half_checked_clip(self):
        for frame in range(1, 400):
            (self.folder / ("a.%d.exr" % frame)).write_bytes(b"x")
        worker = self.worker([TrackItem(str(self.folder / "a.%d.exr"), 1, 399)] * 2)

        def run(command, **kwargs):
            worker.cancel()
            return fake_exrheader(command, **kwargs)

        self.calls = []
        with self.exrheader(run):
            worker.run()
        self.assertEqual(worker.update_table.sent, [])
        self.assertLessEqual(len(self.calls), 4)

    def test_window_does_not_own_the_thread(self):
        module = self.module
        module.hiero.ui.activeSequence.return_value = object()
        module.hiero.ui.getTimelineEditor.return_value.selection.return_value = []
        window = module.ClipMediaInfo()
        window.load_data()
        self.assertIs(window.worker.qt_parent, module.QtWidgets.QApplication.instance())
        self.assertTrue(window.worker.started)
        self.assertEqual(window.worker.finished.slots, [
            window.on_finished, window.worker.forget_quit, window.worker.deleteLater])
        quitting = module.QtWidgets.QApplication.instance().aboutToQuit
        quitting.connect.assert_called_with(window.worker.on_quit)
        window.worker.forget_quit()
        quitting.disconnect.assert_called_with(window.worker.on_quit)
        window.progress.canceled.connect.assert_called_with(window.worker.cancel)

    def test_quit_kills_the_processes_and_waits(self):
        module, real = self.module, subprocess.Popen
        for frame in range(1, 200):
            (self.folder / ("a.%d.exr" % frame)).write_bytes(b"x")
        worker = self.worker([TrackItem(str(self.folder / "a.%d.exr"), 1, 199)])
        started = []

        def slow(command, **kwargs):
            started.append(real([sys.executable, "-c", "import time; time.sleep(20)"], **kwargs))
            return started[-1]

        thread = threading.Thread(target=worker.run, daemon=True)
        waits = []
        worker.wait = lambda ms: waits.append(ms) or thread.join(ms / 1000.0)
        with mock.patch.object(module.subprocess, "Popen", slow):
            thread.start()
            limit = time.monotonic() + 10
            while len(worker.processes) < module.MAX_PROCESSES and time.monotonic() < limit:
                time.sleep(0.01)
            worker.on_quit()
            alive = thread.is_alive()
            for process in started:
                process.kill()
            thread.join(20)
        self.assertEqual(waits, [module.QUIT_WAIT_MS])
        self.assertFalse(alive)
        self.assertEqual(len(started), module.MAX_PROCESSES)
        self.assertEqual((worker.processes, worker.update_table.sent), (set(), []))

    def test_time_limit_grows_with_the_batch(self):
        limits = []
        process = mock.MagicMock(args=[], returncode=0)
        process.__enter__.return_value = process
        process.communicate.side_effect = lambda timeout: limits.append(timeout) or ("", "")
        worker = self.worker([])
        with mock.patch.object(self.module.subprocess, "Popen", return_value=process):
            worker.run_exrheader(["a"])
            worker.run_exrheader(["a"] * 40)
        self.assertEqual(limits, [5, 24.5])  # de a uno, el de siempre

    @unittest.skipUnless(sys.platform == "win32", "exrheader.exe")
    def test_real_exrheader_gives_the_same_verdicts(self):
        good = exr_bytes()
        table = len(good) - 40 - 32
        variants = {
            3: b"", 7: b"hola", 9: good[:60], 12: good[:table - 1], 15: good[:table + 8],
            18: good[:-40], 21: good[:-3], 24: b"\0" * len(good), 30: good.replace(b"\x76\x2f\x31\x01", b"XXXX"),
        }
        for frame in range(1, 61):
            if frame != 5:
                (self.folder / ("a.%d.exr" % frame)).write_bytes(variants.get(frame, good))
        expected = [frame for frame in range(1, 61) if frame != 5
                    and not verdict_one_by_one(str(self.folder / ("a.%d.exr" % frame)))]
        worker = self.worker([TrackItem(str(self.folder / "a.%d.exr"), 1, 60)])
        worker.run()
        row = worker.update_table.sent[0][0]
        self.assertEqual(row[5], "5")
        self.assertEqual(row[6], ", ".join(map(str, expected)))
        (self.folder / "still.exr").write_bytes(b"hola")
        worker = self.worker([self.unreadable("still.exr")])
        worker.run()
        self.assertEqual(worker.update_table.sent[0][0][5:], [NONE, "still.exr"])
        self.assertTrue({3, 7, 9} <= set(expected))
        self.assertNotIn(1, expected)


if __name__ == "__main__":
    unittest.main()
