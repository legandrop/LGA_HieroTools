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


class EventsTest(unittest.TestCase):
    def test_reading_a_shot_does_not_process_events(self):
        source = (flows.REV_DIR / "LGA_NKS_Flow_Shot_info.py").read_text(encoding="utf-8")
        self.assertNotIn("processEvents()\n", source)


if __name__ == "__main__":
    unittest.main()
