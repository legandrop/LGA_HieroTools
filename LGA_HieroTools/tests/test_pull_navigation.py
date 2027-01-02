"""Lo que un click en una fila del Pull le pide a Nuke: una sola seleccion, y el mismo clip de siempre."""

import ast
import contextlib
import ctypes
import ctypes.wintypes
import os
import types
import unittest
from pathlib import Path
from unittest import mock

PULL = Path(__file__).resolve().parents[1] / "LGA_NKS_Flow_Rev_Panel_py" / "LGA_NKS_Flow_Pull.py"
TREE = ast.parse(PULL.read_text(encoding="utf-8"))


def function(name, scope):
    node = next(n for n in TREE.body if isinstance(n, ast.FunctionDef) and n.name == name)
    exec(compile(ast.Module([node], []), str(PULL), "exec"), scope)
    return scope[name]


class NavigationTest(unittest.TestCase):
    def navigate(self, edit_ref, slot=True, covered=False, **options):
        """Lo que se le pide a Nuke en un click, en orden."""
        calls = []

        def clip(name, start, end):
            return types.SimpleNamespace(
                name=lambda: name, timelineIn=lambda: start, timelineOut=lambda: end,
                parentTrack=lambda: None)

        target, reference = clip("comp", 10, 20), clip("ref", 8, 25)
        seq = types.SimpleNamespace(
            videoTracks=lambda: [types.SimpleNamespace(name=lambda: "EditRef")] if edit_ref else [],
            setInTime=lambda v: calls.append(("in", v)),
            setOutTime=lambda v: calls.append(("out", v)))
        def invoke(view, name, _how):
            calls.append((view, name))
            return slot

        window = types.SimpleNamespace(
            findChild=lambda _kind, name: name,
            activateWindow=lambda: calls.append("activa"), setFocus=lambda: calls.append("foco"))
        editor = types.SimpleNamespace(
            window=lambda: window, setSelection=lambda s: calls.append(("elige", s[0].name())))
        ui = types.SimpleNamespace(
            activeSequence=lambda: seq, getTimelineEditor=lambda _s: editor,
            currentViewer=lambda: types.SimpleNamespace(setTime=lambda v: calls.append(("va", v))),
            findMenuAction=lambda name: types.SimpleNamespace(trigger=lambda: calls.append(name)))
        change = types.ModuleType("LGA_NKS_Shared.LGA_NKS_TimelineChange")
        change.in_progress, change.same_sequence = (lambda: False), (lambda a, b: a is b)
        scope = {
            "hiero": types.SimpleNamespace(ui=ui), "debug_print": lambda *_a: None,
            "_ensure_pull_result_sequence_active": lambda _n: True,
            "_find_clip_for_navigation": lambda _n: (target, seq),
            "find_editref_clip_at_position": lambda _p: reference,
            "_covered_by_other_app": lambda _w: covered,
            "show_warning": lambda *a: calls.append(a),
            "without_gc": lambda call, *args: call(*args), "QWidget": object, "Qt": types.SimpleNamespace(DirectConnection=1),
            "QtCore": types.SimpleNamespace(
                QMetaObject=types.SimpleNamespace(invokeMethod=invoke),
                QTimer=types.SimpleNamespace(singleShot=lambda _ms, call: call())),
        }
        function("_zoom_timeline_to_fit", scope)
        go = function("navigate_to_pull_result", scope)
        with mock.patch.dict("sys.modules", {change.__name__: change}):
            self.assertTrue(go({"sequence": seq}, **options))
        return calls

    def test_selects_once_and_ends_on_the_same_clip(self):
        for edit_ref, name, start, end in ((True, "ref", 8, 25), (False, "comp", 10, 20)):
            self.assertEqual(self.navigate(edit_ref), [
                "activa", "foco", ("elige", name), ("in", start), ("out", end), ("va", start),
                ("timelineView", "zoomToFit")])

    def test_shot_info_keeps_the_focus_on_the_pull(self):
        calls = self.navigate(True, keep_focus=True)
        self.assertNotIn("activa", calls)
        self.assertEqual((calls[0], calls[-1]), ("foco", ("timelineView", "zoomToFit")))

    def test_if_another_app_covers_nks_it_comes_to_the_front(self):
        self.assertEqual(self.navigate(True, keep_focus=True, covered=True)[:2], ["activa", "foco"])

    def test_without_the_slot_it_uses_the_menu_as_before(self):
        calls = self.navigate(True, slot=False, keep_focus=True)
        self.assertEqual(calls[-2:], ["activa", "Zoom to Fit"])

    def test_the_context_is_read_once_and_the_first_match_wins(self):
        entered = []

        @contextlib.contextmanager
        def fixed():
            entered.append("entra")
            yield
            entered.append("sale")

        effect = type("Effect", (), {})
        items = [effect(), "otro", "bueno", "bueno tambien"]
        seq = types.SimpleNamespace(videoTracks=lambda: [
            types.SimpleNamespace(name=lambda: "_roto_", items=lambda: ["bueno de roto"]),
            types.SimpleNamespace(name=lambda: "_comp_", items=lambda: items)])
        find = function("_find_clip_for_navigation", {
            "hiero": types.SimpleNamespace(core=types.SimpleNamespace(EffectTrackItem=effect)),
            "fixed_context": fixed, "debug_print": lambda *_a: None, "TASK_EXR_TRACKS": [],
            "track_for_task_from_registered_tracks": lambda _t: None,
            "_clip_matches_navigation_data": lambda item, _n: item.startswith("bueno"),
        })
        nav = {"sequence": seq, "track_name": "_comp_", "clip": "el de la fila"}
        self.assertEqual(find(nav), ("bueno", seq))
        self.assertEqual(entered, ["entra", "sale"])
        del items[2:]
        self.assertEqual(find(nav), ("el de la fila", seq))


class CoveredTest(unittest.TestCase):
    NKS, PANEL = 100, 101  # el window() de un timeline es un panel adentro de NKS

    def covered(self, *above, platform="win32"):
        """above: las ventanas que NKS tiene encima, de la mas cercana a la mas alta."""
        windows = {n: dict(dict(pid=1, visible=True, iconic=False, top=False, cloaked=0,
                                rect=(50, 50, 150, 150)), **w) for n, w in enumerate(above, 1)}
        windows[self.NKS] = {"rect": (0, 0, 100, 100)}

        def rect(hwnd, out):
            out._obj.left, out._obj.top, out._obj.right, out._obj.bottom = windows[hwnd]["rect"]

        def process(hwnd, out):
            out._obj.value = windows[hwnd]["pid"]

        def cloaked(hwnd, _what, out, _size):
            out._obj.value = windows[hwnd]["cloaked"]

        def previous(hwnd, _how):
            after = 1 if hwnd == self.NKS else hwnd + 1
            return after if hwnd in windows and after in windows else None

        # lambdas: la funcion les pone argtypes y restype
        user32 = types.SimpleNamespace(
            GetAncestor=lambda hwnd, _how: self.NKS if hwnd == self.PANEL else hwnd,
            GetWindow=previous, GetWindowRect=rect, GetWindowThreadProcessId=process,
            IsWindowVisible=lambda hwnd: windows[hwnd]["visible"],
            IsIconic=lambda hwnd: windows[hwnd]["iconic"],
            GetWindowLongW=lambda hwnd, _what: 0x8 if windows[hwnd]["top"] else 0)
        libraries = {"user32": user32, "dwmapi": types.SimpleNamespace(DwmGetWindowAttribute=cloaked)}
        real = types.SimpleNamespace(**{
            name: getattr(ctypes, name)
            for name in ("wintypes", "POINTER", "c_int", "c_uint", "c_void_p", "byref")})
        real.WinDLL = libraries.__getitem__
        look = function("_covered_by_other_app", {
            "sys": types.SimpleNamespace(platform=platform), "os": os, "ctypes": real,
            "debug_print": lambda text: self.fail(text)})
        return look(types.SimpleNamespace(winId=lambda: self.PANEL))

    def test_only_a_common_window_of_another_app_covers_nks(self):
        self.assertFalse(self.covered())
        self.assertTrue(self.covered({}))
        for other in ({"pid": os.getpid()}, {"visible": False}, {"iconic": True}, {"top": True},
                      {"cloaked": 2}, {"rect": (100, 0, 200, 100)}):
            self.assertFalse(self.covered(other), other)
            self.assertTrue(self.covered(other, {}), other)  # sigue mirando mas arriba

    def test_outside_windows_nks_is_activated_as_before(self):
        self.assertTrue(self.covered(platform="darwin"))


if __name__ == "__main__":
    unittest.main()
