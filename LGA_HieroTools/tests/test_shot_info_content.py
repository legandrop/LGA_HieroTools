"""El contenido del Shot Info: imagenes en otro hilo y versiones por partes, sin mezclar shots."""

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

    def test_each_image_goes_to_the_buttons_of_its_file(self):
        w = window()
        a, a2, b = Button(("a", 1, 1)), Button(("a", 1, 1)), Button(("b", 1, 1))
        w._waiting_thumbnails = {a.image_key: [a, a2], b.image_key: [b]}
        w._load_waiting_thumbnails()
        w._load_waiting_thumbnails()  # lo que ya se pidio no se pide otra vez
        self.assertEqual(len(self.started), 1)
        self.started[0].run()
        self.assertEqual([x.shown for x in (a, a2, b)], [["pix img a"]] * 2 + [["pix img b"]])
        self.assertTrue(self.started[0].finished)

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

    def test_the_memory_has_a_limit_and_follows_the_file(self):
        with mock.patch.object(info, "_THUMBNAIL_CACHE", info.OrderedDict()), \
             mock.patch.object(info, "_THUMBNAIL_CACHE_MAX", 2):
            for n in range(3):
                info._remember_thumbnail(("a", n, 1), n)
            self.assertEqual(list(info._THUMBNAIL_CACHE), [("a", 1, 1), ("a", 2, 1)])


class VersionsTest(unittest.TestCase):
    def show(self, versions, height=300, slices=0.0):
        """Abre un shot de esas versiones. Devuelve la ventana, la cola de Qt y lo agregado."""
        queue, added = [], []
        layout = types.SimpleNamespace(count=lambda: 0, addWidget=added.append)
        w = window(
            scroll_layout=layout, scroll_content=None, height=lambda: height, fits=[],
            windowFlags=lambda: 0, setWindowFlags=lambda _f: None,
            _set_window_title=lambda *_a: None, _open_fitted=lambda: added.append("SE VE"),
            _update_wrapping_widths=lambda: None,
            create_task_description_widget=lambda *_a: "task",
            create_version_widget=lambda v: v)
        w._schedule_fit = lambda: w.fits.append(w._pending_widgets)
        timer = types.SimpleNamespace(singleShot=lambda _ms, call: queue.append(call))
        for target, name, value in (
            (info, "build_assignment_history_band", lambda *_a, **_k: None),
            (info, "PENDING_WIDGETS_SLICE", slices), (info.Qt, "Window", 1),
            (info.QtCore, "QTimer", timer),
        ):
            patch = mock.patch.object(target, name, value, create=True)
            patch.start()
            self.addCleanup(patch.stop)
        info.GUIWindow.display_results(w, [{"versions": list(range(versions))}])
        return w, queue, added

    def test_a_short_shot_is_complete_when_it_shows(self):
        w, queue, added = self.show(6)
        self.assertEqual(added, ["task", 0, 1, 2, 3, 4, 5, "SE VE"])
        self.assertEqual((queue, w._pending_widgets), ([], None))

    def test_a_long_shot_ends_complete_and_in_order(self):
        w, queue, added = self.show(45)
        self.assertEqual(added, ["task", 0, 1, 2, 3, 4, 5, "SE VE"])
        while queue:
            queue.pop(0)()
        self.assertEqual(added[8:], list(range(6, 45)))
        self.assertEqual((w._pending_widgets, w.fits), (None, [None]))

    def test_a_taller_window_shows_more_at_once(self):
        _w, _queue, added = self.show(45, height=1400)
        self.assertEqual(added.index("SE VE"), 12)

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


class EventsTest(unittest.TestCase):
    def test_reading_a_shot_does_not_process_events(self):
        source = (flows.REV_DIR / "LGA_NKS_Flow_Shot_info.py").read_text(encoding="utf-8")
        self.assertNotIn("processEvents()\n", source)


if __name__ == "__main__":
    unittest.main()
