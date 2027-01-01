"""
El cuadro del visor de Locate Shots no espera a la tira de planos, y la ventana no
decodifica lo que quedo pendiente de una fila abandonada.

Corre el codigo de verdad de LocateWindow con Qt, hiero y ffmpeg falsos, en un solo hilo:
los trabajos quedan en un pool falso y cada prueba decide cual termina y cuando.
Las imagenes de verdad se comparan en Nuke Studio.
"""

import importlib.util
import os
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
MODULE_PATH = os.environ.get("LGA_LOCATE_MODULE") or str(
    ROOT / "LGA_NKS_Review_Panel_py" / "LGA_NKS_ShotMarks_Locate.py")
FPS = 24
SHOT = 48
SHOTS = 60


class Base:
    """QObject, QWidget, QFrame y QRunnable: los set y similares no hacen nada."""

    NoFrame = 0

    def __init__(self, *_args):
        pass

    def __getattr__(self, name):
        if name.startswith("set") or name in ("resize", "show", "close"):
            return lambda *a, **k: None
        raise AttributeError(name)

    def closeEvent(self, _event):
        pass


class Signal:
    def __init__(self, *_types):
        pass

    def __set_name__(self, _owner, name):
        self.name = "_signal_" + name

    def __get__(self, owner, _type=None):
        return owner.__dict__.setdefault(self.name, Bound())


class Bound:
    def __init__(self):
        self.slots = []

    def connect(self, slot):
        self.slots.append(slot)

    def emit(self, *args):
        for slot in self.slots:
            slot(*args)


class Timer:
    def __init__(self, _parent=None):
        self.timeout, self.active = Bound(), False

    def setSingleShot(self, _value):
        pass

    def setInterval(self, _value):
        pass

    def start(self):
        self.active = True

    def stop(self):
        self.active = False

    def isActive(self):
        return self.active

    def fire(self):
        """Vence, si estaba corriendo."""
        if self.active:
            self.active = False
            self.timeout.emit()


class Image:
    Format_RGB888 = 0

    def __init__(self, data=None, *_args):
        self.data = data

    def copy(self):
        return self

    def isNull(self):
        return self.data is None


class Tile:
    def __init__(self, frame):
        self.frame, self.clicked, self.caption = frame, Bound(), mock.Mock()
        self.viewer_here, self.picture = False, None

    def set_image(self, image, _width, _height):
        if image is not None:
            self.picture = image.data[:3]

    def set_state(self, border=None, viewer_here=None):
        self.viewer_here = viewer_here

    def setParent(self, _parent):
        pass

    def deleteLater(self):
        pass

    def sizeHint(self):
        return types.SimpleNamespace(height=lambda: 90)


class Pool:
    """QThreadPool: guarda los trabajos en orden, sin correrlos."""

    def __init__(self):
        self.jobs, self.threads, self.peak = [], 20, 0

    def maxThreadCount(self):
        return self.threads

    def start(self, job, _priority=0):
        self.jobs.append(job)
        self.peak = max(self.peak, len(self.jobs))

    def run(self, index=0):
        self.jobs.pop(index).run()


class Process:
    """`subprocess`: cada cuadro sale de un color que depende de su numero."""

    def __init__(self):
        self.calls, self.fail = [], set()

    def run(self, args, **_kwargs):
        frame = int(round(float(args[args.index("-ss") + 1]) * FPS))
        width, height = (int(v) for v in args[args.index("-vf") + 1].split("=")[1].split(":")[:2])
        self.calls.append((width, frame))
        if (width, frame) in self.fail:
            raise OSError("ffmpeg roto")
        return types.SimpleNamespace(stdout=color(frame) * (width * height))


def color(frame):
    return bytes((frame % 251, frame // 251, 77))


def load_module():
    core = mock.MagicMock(name="QtCore")
    core.QObject = core.QRunnable = Base
    core.Signal, core.QTimer = Signal, Timer
    core.Slot = lambda *_types: (lambda func: func)
    gui, widgets = mock.MagicMock(name="QtGui"), mock.MagicMock(name="QtWidgets")
    gui.QImage = Image
    widgets.QWidget = widgets.QFrame = Base
    adapter = types.ModuleType("LGA_NKS_Shared.LGA_QtAdapter_HieroTools")
    adapter.QtCore, adapter.QtGui, adapter.QtWidgets = core, gui, widgets
    adapter.Qt = mock.MagicMock(name="Qt")
    style = types.ModuleType("LGA_NKS_Shared.LGA_UI_Style_HieroTools")
    for name in ("Color", "Metric", "Style"):
        setattr(style, name, mock.MagicMock(name=name))
    style.apply_ui_font, style.emphasis = lambda _w: None, str
    shared = types.ModuleType("LGA_NKS_Shared")
    shared.LGA_QtAdapter_HieroTools, shared.LGA_UI_Style_HieroTools = adapter, style
    hiero = types.ModuleType("hiero")
    hiero.core, hiero.ui = types.ModuleType("hiero.core"), types.ModuleType("hiero.ui")
    fakes = {"hiero": hiero, "hiero.core": hiero.core, "hiero.ui": hiero.ui,
             shared.__name__: shared, adapter.__name__: adapter, style.__name__: style}
    with mock.patch.dict(sys.modules, fakes):
        spec = importlib.util.spec_from_file_location("locate_under_test", MODULE_PATH)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    module.load_decisions = lambda _project: {}
    module._StripTile = Tile
    module._log = mock.Mock()
    return module


class LocateQueueTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.module = load_module()

    def setUp(self):
        module = self.module
        self.pool, self.process, self.time = Pool(), Process(), 0
        module.QtCore.QThreadPool.globalInstance = lambda: self.pool
        module.subprocess = self.process
        viewer = mock.Mock()
        viewer.time = lambda: self.time
        viewer.setTime = lambda value: setattr(self, "time", value)
        module.hiero.ui.currentViewer = lambda: viewer
        sequence = mock.Mock()
        sequence.videoTracks.return_value = []
        timeline = types.SimpleNamespace(media_start=0, start=0, media_tc=0)
        window = self.window = module.LocateWindow(sequence, timeline, None, {}, True, None)
        window.video, window.fps, window.tc0 = "corte.mov", FPS, 0
        window.result = {"fps": FPS, "width": 960, "height": 540, "frames": SHOT * SHOTS}
        window.cuts = list(range(SHOT, SHOT * SHOTS, SHOT))
        window.rows = window._shown = [
            {"row": k + 2, "shot": "TST_010_%04d" % k, "level": "review", "frame": self.at(k),
             "candidates": []} for k in range(SHOTS)]
        window.strip_row = mock.Mock()
        window.strip_row.width.return_value = 900
        window.strip_area.horizontalScrollBar().sizeHint().height.return_value = 10
        self.painted = []
        window._render = lambda: self.painted.append(
            window._frame_image and window._frame_image.data[:3])

    @staticmethod
    def at(row):
        return row * SHOT + 10

    def select(self, row):
        self.window.list.selectionModel().selectedRows.return_value = [mock.Mock(row=lambda: row)]
        self.window._row_selected()

    def finish(self):
        """Vence el temporizador del visor y termina todo lo que se pida."""
        self.window._frame_timer.fire()
        while self.pool.jobs:
            self.pool.run()

    def run_viewer(self):
        """Termina el cuadro del visor, antes que lo que haya de la tira."""
        jobs = [j for j in self.pool.jobs if j.signals is self.window._frame_signals]
        self.pool.run(self.pool.jobs.index(jobs[0]))

    def asked(self, width=None):
        width = width or self.module.STRIP_DECODE_W
        return [frame for w, frame in self.process.calls if w == width]

    def assertComplete(self, row):
        tiles = self.window._strip_tiles
        self.assertEqual(len(tiles), 25)
        self.assertEqual([t.picture for t in tiles], [color(t.frame) for t in tiles])
        self.assertEqual(self.window.current["row"], row + 2)

    def test_viewer_frame_does_not_wait_for_the_strip(self):
        waiting = self.module.STRIP_WAIT_WORKERS
        self.select(20)
        self.assertEqual(len(self.pool.jobs), waiting)
        self.pool.run()
        self.assertEqual(len(self.pool.jobs), waiting, "no siguio de a pocos")
        self.window._frame_timer.fire()
        self.assertEqual(len(self.pool.jobs), waiting + 1)
        self.run_viewer()
        self.assertEqual(self.painted[-1], color(self.at(20)))
        self.assertEqual(len(self.pool.jobs), self.pool.threads - 1)
        self.finish()
        self.assertComplete(20)
        # Los cuadros de la tira, en su orden y una vez cada uno.
        self.assertEqual(self.asked(), [t.frame for t in self.window._strip_tiles])
        self.assertEqual(self.pool.peak, self.pool.threads - 1)

    def test_abandoned_rows_are_not_decoded(self):
        self.select(12)
        self.window._frame_timer.fire()
        self.run_viewer()
        started = len(self.pool.jobs)
        self.assertEqual(started, self.pool.threads - 1)
        for row in (47, 30):
            self.select(row)
        self.finish()
        self.assertComplete(30)
        wanted = {t.frame for t in self.window._strip_tiles}
        self.assertEqual([f for f in self.asked()[started:] if f not in wanted], [])
        self.assertEqual(self.asked(self.module.FRAME_W), [self.at(12), self.at(30)])

    def test_rows_in_a_hurry_ask_almost_nothing(self):
        for row in (10, 30, 45):
            self.select(row)
        self.assertEqual(len(self.pool.jobs), self.module.STRIP_WAIT_WORKERS)
        self.finish()
        self.assertComplete(45)
        self.assertEqual(len(self.asked()), 25 + self.module.STRIP_WAIT_WORKERS)

    def test_busy_strip_leaves_a_thread_for_the_viewer(self):
        for threads, expected in ((4, 3), (1, 1)):
            self.pool.threads = threads
            self.select(20 + threads)
            self.window._frame_timer.fire()
            self.run_viewer()
            self.assertEqual(len(self.pool.jobs), expected)
            self.finish()

    def test_coming_back_shows_everything(self):
        self.select(12)
        self.window._frame_timer.fire()
        self.run_viewer()
        self.select(45)
        self.select(12)
        self.finish()
        self.assertComplete(12)
        self.assertEqual(len(self.asked()), len(set(self.asked())))

    def test_row_without_frame_selected_twice_asks_each_frame_once(self):
        # _fill_list() llama a selectRow() y enseguida a _row_selected().
        self.window.rows[20]["frame"] = None
        self.select(20)
        self.select(20)
        self.finish()
        self.assertTrue(all(t.picture == color(t.frame) for t in self.window._strip_tiles))
        self.assertEqual(len(self.asked()), len(set(self.asked())))

    def test_coming_back_with_the_viewer_first_asks_each_frame_once(self):
        for release in ("visor", "tope"):
            with self.subTest(release=release):
                self.setUp()
                self.select(12)
                self.window._frame_timer.fire()
                self.run_viewer()
                self.select(45)
                self.select(12)
                if release == "visor":
                    self.window._frame_timer.fire()
                    self.run_viewer()
                else:
                    self.window._strip_hold.fire()
                self.finish()
                self.assertComplete(12)
                self.assertEqual(len(self.asked()), 25)

    def test_failed_viewer_frame_of_the_previous_row_keeps_the_strip_waiting(self):
        self.process.fail = {(self.module.FRAME_W, self.at(12))}
        self.select(12)
        self.window._frame_timer.fire()
        self.select(45)
        self.run_viewer()
        self.assertEqual(len(self.pool.jobs), self.module.STRIP_WAIT_WORKERS)
        self.finish()
        self.assertComplete(45)

    def test_viewer_frame_of_the_previous_row_is_dropped(self):
        self.select(12)
        self.window._frame_timer.fire()
        self.select(45)
        self.run_viewer()
        self.assertNotIn(color(self.at(12)), self.painted)
        self.assertEqual(len(self.pool.jobs), self.module.STRIP_WAIT_WORKERS)
        self.finish()
        self.assertEqual(self.painted[-1], color(self.at(45)))
        self.assertComplete(45)

    def test_failed_strip_frame_is_asked_again(self):
        bad = 20 * SHOT + (SHOT - 1) // 2
        self.process.fail = {(self.module.STRIP_DECODE_W, bad)}
        self.select(20)
        self.finish()
        self.assertEqual([t.frame for t in self.window._strip_tiles if not t.picture], [bad])
        self.process.fail = set()
        self.select(50)
        self.select(20)
        self.finish()
        self.assertComplete(20)

    def test_all_failing_does_not_block_the_next_row(self):
        self.process.fail = {(self.module.STRIP_DECODE_W, f) for f in range(SHOT * SHOTS)}
        self.select(12)
        self.finish()
        self.assertEqual(len(self.asked()), 25)
        self.process.fail = set()
        self.select(40)
        self.finish()
        self.assertComplete(40)

    def test_failed_viewer_frame_releases_the_strip(self):
        self.process.fail = {(self.module.FRAME_W, self.at(20))}
        self.select(20)
        self.window._frame_timer.fire()
        self.run_viewer()
        self.assertEqual(len(self.pool.jobs), self.pool.threads - 1)
        self.finish()
        self.assertComplete(20)

    def test_stuck_viewer_frame_only_delays_the_strip(self):
        self.select(20)
        self.window._frame_timer.fire()
        self.pool.jobs.pop()  # el ffmpeg del visor no vuelve
        self.window._strip_hold.fire()
        self.assertEqual(len(self.pool.jobs), self.pool.threads - 1)
        self.finish()
        self.assertComplete(20)

    def test_row_without_frame_fills_the_strip(self):
        self.window.rows[20]["frame"] = None
        self.select(20)
        self.finish()
        self.assertEqual(self.asked(self.module.FRAME_W), [])
        self.assertTrue(all(t.picture == color(t.frame) for t in self.window._strip_tiles))

    def test_closing_with_work_pending(self):
        for viewer_running in (False, True):
            with self.subTest(viewer_running=viewer_running):
                self.setUp()
                self.select(20)
                self.window._frame_timer.fire()
                if not viewer_running:
                    self.run_viewer()
                started = len(self.pool.jobs)
                self.window.closeEvent(None)
                # Destruida: tocar cualquier widget es un error.
                gone = mock.Mock(side_effect=RuntimeError("already deleted"))
                self.window.strip_row.width = gone
                self.window.frame_caption = mock.Mock(setText=gone)
                for tile in self.window._strip_tiles:
                    tile.set_image = tile.set_state = gone
                before = len(self.process.calls)
                self.finish()
                self.assertEqual(len(self.process.calls) - before, started)
                gone.assert_not_called()

    def test_closing_before_anything_arrives(self):
        self.select(20)
        self.window.closeEvent(None)
        self.window._strip_hold.fire()
        self.finish()
        self.assertEqual(len(self.process.calls), self.module.STRIP_WAIT_WORKERS)
        self.window._thumbs_ready({}, None)  # las fotos de la planilla, tarde
        self.assertIsNone(self.window.process)


if __name__ == "__main__":
    unittest.main()
