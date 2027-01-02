"""El contenido del Shot Info: imagenes en otro hilo y versiones por partes, sin mezclar shots."""

import gc
import os
import tempfile
import types
import unittest
from unittest import mock

import test_client_panels as panels
import test_shotsync_flows as flows

info = panels.load_with_loose_qt("info_content", flows.REV_DIR / "LGA_NKS_Flow_Shot_info.py")


def tearDownModule():
    info._stop_previous_listener(info.debug_logger)


class Button:
    def __init__(self, key):
        self.image_key, self.alive, self.shown = key, True, []

    def show_pixmap(self, pixmap):
        self.shown.append(pixmap)


def window(**more):
    """Un GUIWindow sin Qt: los metodos de verdad sobre un objeto pelado."""
    w = types.SimpleNamespace(
        _closing=False, _active_refresh_workers={}, _waiting_thumbnails={}, _thumbnail_turn=0,
        _pending_widgets=None, **more)
    for name in ("_load_waiting_thumbnails", "_cancel_thumbnails", "_on_thumbnail_loaded",
                 "_result_widgets", "_add_pending_widgets"):
        if hasattr(info.GUIWindow, name):
            setattr(w, name, types.MethodType(getattr(info.GUIWindow, name), w))
    return w


class ThumbnailsTest(unittest.TestCase):
    def setUp(self):
        self.started = []
        pool = types.SimpleNamespace(start=self.started.append)
        pixmap = types.SimpleNamespace(fromImage=lambda image: "pix " + image)
        for name, value in (
            ("QThreadPool", types.SimpleNamespace(globalInstance=lambda: pool)),
            ("QPixmap", pixmap), ("_read_thumbnail", lambda path: "img " + path),
            ("_is_widget_alive", lambda w: getattr(w, "alive", True)), ("_LIVE_LOADERS", []),
        ):
            patch = mock.patch.object(info, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        # En Qt la senal "done" vuelve en cola al hilo principal; aca es directa.
        connect = mock.patch.object(info.Qt, "QueuedConnection", 2, create=True)
        connect.start()
        self.addCleanup(connect.stop)
        self.addCleanup(lambda: [loader.signals.release() for loader in self.started])

    def test_each_image_goes_to_the_buttons_of_its_file(self):
        w = window()
        a, a2, b = Button(("a", 1, 1)), Button(("a", 1, 1)), Button(("b", 1, 1))
        w._waiting_thumbnails = {a.image_key: [a, a2], b.image_key: [b]}
        w._load_waiting_thumbnails()
        w._load_waiting_thumbnails()  # lo que ya se pidio no se pide otra vez
        self.assertEqual(len(self.started), 1)
        self.started[0].run()
        self.assertEqual([x.shown for x in (a, a2, b)], [["pix img a"]] * 2 + [["pix img b"]])
        self.assertTrue(self.started[0].signals.finished)

    def test_a_late_image_of_the_previous_shot_is_dropped(self):
        w = window()
        old, new = Button(("viejo", 1, 1)), Button(("nuevo", 1, 1))
        w._waiting_thumbnails = {old.image_key: [old]}
        w._load_waiting_thumbnails()
        w._cancel_thumbnails()
        w._waiting_thumbnails = {new.image_key: [new]}
        w._load_waiting_thumbnails()
        w._on_thumbnail_loaded(old.image_key, "img viejo")  # ya estaba en la cola de Qt
        self.assertEqual((old.shown, new.shown), ([], []))
        for loader in self.started:
            loader.run()
        self.assertEqual((old.shown, new.shown), ([], ["pix img nuevo"]))

    def test_one_reader_at_a_time_and_nothing_is_left_out(self):
        w = window()
        a, a2, b = Button(("a", 1, 1)), Button(("a", 1, 1)), Button(("b", 1, 1))
        w._waiting_thumbnails = {a.image_key: [a]}
        w._load_waiting_thumbnails()
        w._on_thumbnail_loaded(a.image_key, "img a")
        # Llegan mas versiones, una con la imagen que ese lector ya entrego.
        w._waiting_thumbnails = {a2.image_key: [a2], b.image_key: [b]}
        w._load_waiting_thumbnails()
        self.assertEqual(len(self.started), 1)
        self.started[0].signals.done.emit()
        self.assertEqual(len(self.started), 2)
        self.started[1].run()
        self.assertEqual((a2.shown, b.shown, len(self.started)), (["pix img a"], ["pix img b"], 2))

    def test_an_image_that_cannot_be_read_is_not_asked_forever(self):
        w = window()
        bad = Button(("rota", 1, 1))
        w._waiting_thumbnails = {bad.image_key: [bad]}
        with mock.patch.object(info, "_read_thumbnail", side_effect=OSError), \
             mock.patch.object(info.QtGui, "QImage", lambda: "nula", create=True):
            w._load_waiting_thumbnails()
            self.started[0].run()
        self.assertEqual((bad.shown, len(self.started)), (["pix nula"], 1))

    def test_python_collects_again_from_the_main_thread(self):
        w = window()
        w._waiting_thumbnails = {("a", 1, 1): [Button(("a", 1, 1))]}
        w._load_waiting_thumbnails()
        done = self.started[0].signals.done
        # Sin la cola, release() correria en el hilo que lee. Y va primero.
        self.assertEqual(done.how, [(info.Qt.QueuedConnection,)] * 2)
        self.assertEqual(done._callbacks[0], self.started[0].signals.release)

    def test_closing_stops_everything(self):
        w = window()
        a = Button(("a", 1, 1))
        w._waiting_thumbnails = {a.image_key: [a]}
        w._load_waiting_thumbnails()
        w._closing = True
        self.started[0].run()
        self.assertEqual(a.shown, [])

    def test_cancelling_images_leaves_the_refresh_of_a_note_alone(self):
        w = window()
        refresh = types.SimpleNamespace(cancel=lambda: self.fail("se cancelo el Shift+Click"))
        w._active_refresh_workers = {7: refresh}
        w._waiting_thumbnails = {("a", 1, 1): [Button(("a", 1, 1))]}
        w._load_waiting_thumbnails()
        w._cancel_thumbnails()
        self.assertEqual(w._active_refresh_workers, {7: refresh})
        self.assertTrue(self.started[0]._cancelled)

    def test_python_does_not_collect_while_the_thread_works(self):
        for cancel in (False, True):
            w = window()
            w._waiting_thumbnails = {("a", 1, 1): [Button(("a", 1, 1))]}
            self.assertTrue(gc.isenabled())
            w._load_waiting_thumbnails()
            self.assertFalse(gc.isenabled())
            if cancel:
                w._cancel_thumbnails()
                self.assertFalse(gc.isenabled())  # el hilo todavia puede estar leyendo
            self.started[-1].run()
            self.assertTrue(gc.isenabled())

    def test_a_finished_reading_does_not_block_a_new_one(self):
        w = window()
        for _again in range(2):  # Shift+Click deja el mismo archivo, y no quedo en la memoria
            w._waiting_thumbnails = {("a", 1, 1): [Button(("a", 1, 1))]}
            w._load_waiting_thumbnails()
            self.started[-1].run()
        self.assertEqual(len(self.started), 2)

    def test_if_the_thread_does_not_start_python_collects_again(self):
        def fail(_loader):
            raise RuntimeError("sin hilos")

        pool = types.SimpleNamespace(globalInstance=lambda: types.SimpleNamespace(start=fail))
        w = window()
        w._waiting_thumbnails = {("a", 1, 1): [Button(("a", 1, 1))]}
        with mock.patch.object(info, "QThreadPool", pool), self.assertRaises(RuntimeError):
            w._load_waiting_thumbnails()
        self.assertTrue(gc.isenabled())

    def test_the_memory_has_a_limit_and_follows_the_file(self):
        with mock.patch.object(info, "_THUMBNAIL_CACHE", info.OrderedDict()), \
             mock.patch.object(info, "_THUMBNAIL_CACHE_MAX", 2):
            for n in range(3):
                info._remember_thumbnail(("a", n, 1), n)
            self.assertEqual(list(info._THUMBNAIL_CACHE), [("a", 1, 1), ("a", 2, 1)])


class ThumbnailFileTest(unittest.TestCase):
    def test_the_key_changes_when_the_file_changes(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "a.jpg")

            def key(text, when):
                with open(path, "w") as handle:
                    handle.write(text)
                os.utime(path, (when, when))
                return info._thumbnail_key(path)

            keys = [key("uno", 1000), key("uno", 2000), key("cuatro", 2000)]
            self.assertEqual(len(set(keys)), 3)
            self.assertEqual(info._thumbnail_key(path), keys[-1])
        self.assertEqual(info._thumbnail_key(path), (path, 0, 0))

    def test_it_is_read_at_the_width_of_the_button(self):
        image = mock.Mock()
        image.isNull.return_value = False
        gui = types.SimpleNamespace(QImage=mock.Mock(return_value=image))
        with mock.patch.object(info, "QtGui", gui), \
             mock.patch.object(info.Qt, "SmoothTransformation", 3, create=True):
            info._read_thumbnail("a.jpg")
        image.convertToFormat.return_value.scaledToWidth.assert_called_once_with(150, 3)

    def test_an_unreadable_image_is_not_remembered(self):
        for null, remembered in ((True, []), (False, ["k"])):
            pix = mock.Mock()
            pix.isNull.return_value = null
            with mock.patch.object(info, "_THUMBNAIL_CACHE", info.OrderedDict()), \
                 mock.patch.object(info, "QPixmap", mock.Mock()), \
                 mock.patch.object(info, "QColor", mock.Mock()), \
                 mock.patch.object(info, "QIcon", mock.Mock()):
                info.ThumbnailButton.show_pixmap(mock.Mock(image_key="k"), pix)
                self.assertEqual(list(info._THUMBNAIL_CACHE), remembered)


class VersionsTest(unittest.TestCase):
    def show(self, versions, height=300, slices=0.0, section=130):
        """Abre un shot de esas versiones. Devuelve la ventana, la cola de Qt y lo agregado."""
        queue, added = [], []
        layout = types.SimpleNamespace(count=lambda: 0, addWidget=added.append)
        w = window(
            scroll_layout=layout, scroll_content=None, height=lambda: height, fits=[],
            windowFlags=lambda: 0, setWindowFlags=lambda _f: None,
            _auto_height_cap=lambda: 700, _section_height=lambda _s: section,
            _set_window_title=lambda *_a: None, _open_fitted=lambda: added.append("SE VE"),
            _update_wrapping_widths=lambda: None, _show_sections=lambda _sections: None,
            create_task_description_widget=lambda *_a: "task",
            create_version_widget=lambda v: v)
        w._schedule_fit = lambda: w.fits.append(w._pending_widgets)
        timer = types.SimpleNamespace(singleShot=lambda _ms, call: queue.append(call))
        for target, name, value in (
            (info, "build_assignment_history_band", lambda *_a, **_k: None),
            (info, "PENDING_WIDGETS_SLICE", slices),
            (info.Qt, "Window", 1),
            (info.QtCore, "QTimer", timer),
        ):
            patch = mock.patch.object(target, name, value, create=True)
            patch.start()
            self.addCleanup(patch.stop)
        info.GUIWindow.display_results(w, [{"versions": list(range(versions))}])
        return w, queue, added

    def test_a_short_shot_is_complete_when_it_shows(self):
        w, queue, added = self.show(4)
        self.assertEqual(added, ["task", 0, 1, 2, 3, "SE VE"])
        self.assertEqual((queue, w._pending_widgets), ([], None))

    def test_a_long_shot_ends_complete_and_in_order(self):
        w, queue, added = self.show(45)
        asked = []
        w._load_waiting_thumbnails = lambda: asked.append(len(added))
        self.assertEqual(added, ["task", 0, 1, 2, 3, 4, "SE VE"])
        while queue:
            queue.pop(0)()
        self.assertEqual(added[7:], list(range(5, 45)))
        self.assertEqual(asked[-1], 45 + 2)  # las imagenes de la ultima tanda tambien se piden
        self.assertEqual((w._pending_widgets, w.fits), (None, [None]))

    def test_tall_versions_fill_the_window_sooner_but_never_leave_a_gap(self):
        w, queue, added = self.show(45, section=300)
        self.assertEqual(added, ["task", 0, 1, "SE VE"])  # 900 px en una ventana de 700
        while queue:
            queue.pop(0)()
        self.assertEqual(added[4:], list(range(2, 45)))

    def test_a_version_that_fails_does_not_leave_the_window_waiting(self):
        w, queue, added = self.show(45)

        def fail(_version):
            raise ValueError("dato raro")

        w.create_version_widget = fail
        with mock.patch.object(info, "debug_print") as log:
            while queue:
                queue.pop(0)()
        self.assertIn("dato raro", log.call_args[0][0])
        self.assertEqual((w._pending_widgets, w.fits), (None, [None]))

    def test_a_taller_window_shows_more_at_once(self):
        _w, _queue, added = self.show(45, height=1400)
        self.assertEqual(added.index("SE VE"), 11)

    def test_showing_a_shot_cancels_the_images_of_the_previous_one(self):
        w, _queue, _added = self.show(2)
        loader = types.SimpleNamespace(keys=["viejo"], cancelled=[])
        loader.cancel = lambda: loader.cancelled.append(1)
        w._active_refresh_workers = {("thumbnails", 1): loader}
        w._waiting_thumbnails = {"viejo": [Button("viejo")]}
        info.GUIWindow.display_results(w, [{"versions": [0]}])
        self.assertEqual((loader.cancelled, w._waiting_thumbnails), ([1], {}))

    def test_another_shot_or_closing_drops_the_rest(self):
        for change in ({"_pending_widgets": None}, {"_closing": True}):
            w, queue, added = self.show(45)
            vars(w).update(change)
            before = len(added)
            while queue:
                queue.pop(0)()
            self.assertEqual(len(added), before)


class OverflowTest(unittest.TestCase):
    def test_long_content_is_not_measured(self):
        def overflows(sections, pending=None):
            w = types.SimpleNamespace(
                scroll_layout=types.SimpleNamespace(count=lambda: sections), _pending_widgets=pending)
            return info.GUIWindow._surely_overflows(w, 700)

        self.assertEqual([overflows(n) for n in (1, 7, 8, 46)], [False, False, True, True])
        self.assertTrue(overflows(3, pending=iter(())))


class WidthTest(unittest.TestCase):
    def test_before_showing_the_texts_use_the_width_of_the_window(self):
        def width(visible):
            margins = types.SimpleNamespace(left=lambda: 12, right=lambda: 12)
            viewport = types.SimpleNamespace(width=lambda: 892 if visible else 98)
            w = types.SimpleNamespace(
                isVisible=lambda: visible, width=lambda: 900,
                scroll_area=types.SimpleNamespace(viewport=lambda: viewport),
                scroll_layout=types.SimpleNamespace(contentsMargins=lambda: margins))
            return info.GUIWindow._wrapping_base_width(w)

        self.assertEqual((width(False), width(True)), (872, 864))


class ShowSectionsTest(unittest.TestCase):
    def test_a_section_has_its_width_before_it_shows(self):
        log = []
        margins = types.SimpleNamespace(left=lambda: 12, right=lambda: 12)
        w = types.SimpleNamespace(
            scroll_content=types.SimpleNamespace(width=lambda: 899),
            scroll_layout=types.SimpleNamespace(
                contentsMargins=lambda: margins, setEnabled=lambda on: log.append(on)))
        section = types.SimpleNamespace(
            height=lambda: 30, resize=lambda *size: log.append(size), show=lambda: log.append("show"))
        info.GUIWindow._show_sections(w, [section])
        self.assertEqual(log, [False, (875, 30), "show", True])


class LogTest(unittest.TestCase):
    def test_the_previous_writer_stops_before_the_log_is_emptied(self):
        with tempfile.TemporaryDirectory() as folder:
            path = os.path.join(folder, "logs", "DebugPy_Prueba.log")

            stops = []

            def last_lines(*_a):
                stops.append(1)
                with open(path, "a", encoding="utf-8") as handle:
                    handle.write("apertura anterior")

            with mock.patch.object(info, "__file__", os.path.join(folder, "panel", "x.py")), \
                 mock.patch.object(info, "debug_log_listener", None), \
                 mock.patch.object(info, "_stop_previous_listener", last_lines):
                logger = info.setup_debug_logging("Prueba")
                listener = info.debug_log_listener
            try:
                self.assertEqual(len(stops), 1)
                with open(path, encoding="utf-8") as handle:
                    self.assertNotIn("apertura anterior", handle.read())
            finally:
                info._stop_previous_listener(logger, listener)


class ResizeContentTest(unittest.TestCase):
    def test_the_content_gets_the_height_it_asks_for(self):
        def resized(asks, current=(0, 0)):
            content = mock.Mock()
            content.heightForWidth.return_value = asks
            content.size.return_value = current
            viewport = types.SimpleNamespace(width=lambda: 900, height=lambda: 700)
            w = types.SimpleNamespace(
                scroll_content=content, scroll_area=types.SimpleNamespace(viewport=lambda: viewport))
            with mock.patch.object(info, "QSize", lambda *size: size):
                info.GUIWindow._resize_content(w)
            return [call.args for call in content.resize.call_args_list]

        self.assertEqual(resized(5000), [(899, 5000)])
        self.assertEqual(resized(100), [(899, 700)])  # nunca menos que la ventana
        self.assertEqual(resized(5000, (899, 5000)), [])


class EventsTest(unittest.TestCase):
    def test_reading_a_shot_does_not_process_events(self):
        source = (flows.REV_DIR / "LGA_NKS_Flow_Shot_info.py").read_text(encoding="utf-8")
        self.assertNotIn("processEvents()\n", source)


if __name__ == "__main__":
    unittest.main()
