"""Cuando lee LGA BurnIn las tablas del timeline: eventos agrupados, nada reproduciendo, nada si no cambio. Sin Nuke."""
import importlib.util
import os
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]


class Timer:
    """QTimer con reloj a mano: start() reinicia la cuenta."""

    now = 0
    live = []

    def __init__(self):
        self.at, self.call, self.timeout = None, None, self
        Timer.live.append(self)

    def connect(self, call):
        self.call = call

    def setSingleShot(self, _on):
        pass

    def start(self, ms):
        self.at = Timer.now + ms

    def isActive(self):
        return self.at is not None

    @classmethod
    def advance(cls, ms):
        end = cls.now + ms
        while True:
            due = [t for t in cls.live if t.at is not None and t.at <= end]
            if not due:
                break
            timer = min(due, key=lambda t: t.at)
            cls.now, timer.at = timer.at, None
            timer.call()
        cls.now = end


class Seq:
    def __init__(self, guid, effects=1, size=(3840, 2160)):
        self.g, self.size = guid, size
        self.effects = [types.SimpleNamespace(Class=lambda: "LGA_BurnIn", seen=None, saved="") for _ in range(effects)]

    guid = lambda self: self.g

    def videoTracks(self):
        items = [types.SimpleNamespace(node=lambda n=n: n) for n in self.effects]
        return [types.SimpleNamespace(subTrackItems=lambda: [items])]


class Viewer:
    speed = 0
    playbackSpeed = lambda self: self.speed
    time = lambda self: 10


class Tables(unittest.TestCase):
    def setUp(self):
        Timer.now, Timer.live = 0, []
        self.reads, self.updates, self.content, self.known = [], [], {}, {}
        self.color = self.busy = False
        self.frozen = False
        self.seq = Seq("a")
        self.viewer = Viewer()

        def tablas(seq, releer=True, pedida=""):
            self.asked.append(pedida)
            old = self.known.get(seq.g)
            if releer or seq.g not in self.known:
                self.reads.append(seq.g)
                self.known[seq.g] = "%s%s" % (seq.g, self.content.get(seq.g, 0))
            return seq.g, () if old == self.known[seq.g] else ("cs",)

        def update_now(node, fmt=None, force=True, what="", table=None, parts=()):
            self.undo_was_off.append(self.undo["off"])
            changed = force or bool(parts) or node.seen != (fmt, table)
            node.seen = (fmt, table)
            if changed:
                self.updates.append((node, fmt))
            return changed

        self.asked, self.masks = [], []
        self.undo, self.undo_was_off = {"off": False}, []
        undo = types.SimpleNamespace(disabled=lambda: self.undo["off"], disable=lambda: self.undo.update(off=True),
                                     enable=lambda: self.undo.update(off=False))

        ui = types.SimpleNamespace(activeSequence=lambda: self.seq,
                                   mainWindow=lambda: types.SimpleNamespace(updatesEnabled=lambda: not self.frozen))
        fakes = {
            "hiero": types.SimpleNamespace(ui=ui), "hiero.ui": ui,
            "LGA_NKS_Shared": types.ModuleType("LGA_NKS_Shared"),
            "LGA_NKS_Shared.LGA_QtAdapter_HieroTools": types.SimpleNamespace(QtCore=types.SimpleNamespace(QTimer=Timer)),
            "LGA_NKS_BurnIn_Effect": types.SimpleNamespace(update_now=update_now, _seq_format=lambda s: s.size, is_busy=lambda: self.busy,
                                                           schedule_update=self.updates.append),
            "LGA_NKS_BurnIn_Fast": types.SimpleNamespace(tablas=tablas, clave=lambda s: s.g, PARTES=("cs", "tk", "pl"),
                                                         tabla_de=lambda n: n.saved, cambio_sin_aviso=lambda f: self.color,
                                                         suelta_cerrados=lambda: self.reads.append("suelta")),
            "LGA_NKS_BurnIn_Layout": types.SimpleNamespace(FIELDS=()),
            "LGA_NKS_BurnIn_Logic": types.SimpleNamespace(_log=self.fail),
        }
        patch = mock.patch.dict(sys.modules, fakes)
        patch.start()
        self.addCleanup(patch.stop)
        spec = importlib.util.spec_from_file_location("burnin_register_test", ROOT / "LGA_NKS_BurnIn.py")
        self.m = importlib.util.module_from_spec(spec)
        with mock.patch("builtins.print"), mock.patch("traceback.print_exc"):
            spec.loader.exec_module(self.m)  # sin nuke el registro no llega a correr
        # El nuke falso entra recien ahora, para que el registro no corra al importar.
        late = mock.patch.dict(sys.modules, {"nuke": types.SimpleNamespace(Undo=undo, thisNode=lambda: None, thisKnob=lambda: types.SimpleNamespace(
            name=lambda: self.knob))})
        late.start()
        self.addCleanup(late.stop)
        self.m._seq_project_open = lambda seq: True
        self.m._state.clear()

    def edit(self, times=1, every=0):
        for _ in range(times):
            self.m._on_edit_event()
            Timer.advance(every)

    def settle(self):
        self.m._on_view_event()
        Timer.advance(1000)
        self.reads.clear()
        self.updates.clear()

    def test_a_burst_of_edits_is_one_read(self):
        self.settle()
        self.content["a"] = 1
        self.edit(200, every=20)
        self.assertEqual(self.reads, [])
        Timer.advance(1000)
        self.assertEqual(self.reads, ["a"])
        self.assertEqual(self.updates, [(self.seq.effects[0], (3840, 2160))])

    def test_an_edit_that_changes_nothing_does_not_redraw(self):
        self.settle()
        self.edit()
        Timer.advance(1000)
        self.assertEqual((self.reads, self.updates), (["a"], []))
        for _ in range(20):
            self.m._tables_tick(self.viewer, self.seq)
        self.assertEqual(self.reads, ["a"], "sin cambios el vigia no vuelve a leer")

    def test_while_playing_edits_wait_but_a_new_sequence_does_not(self):
        self.settle()
        self.viewer.speed = 1
        self.m._tables_tick(self.viewer, self.seq)
        self.content["a"] = 1
        self.edit()
        Timer.advance(5000)
        self.assertEqual(self.reads, [])
        self.seq = Seq("b")
        self.m._on_view_event()
        Timer.advance(0)
        self.assertEqual(self.reads, ["b"])
        self.seq, self.viewer.speed = Seq("a"), 0
        self.m._tables_tick(self.viewer, self.seq)
        self.assertEqual(self.reads, ["b", "a"])

    def test_two_effects_and_a_format_change(self):
        self.seq = Seq("a", effects=2)
        self.m._on_view_event()
        Timer.advance(0)
        self.assertEqual(len(self.updates), 2)
        seen = []
        sys.modules["LGA_NKS_BurnIn_Effect"].update_now = lambda n, fmt, **_k: seen.append(fmt)
        self.seq.size = (1920, 1080)
        self.edit()
        Timer.advance(1000)
        self.assertEqual(seen, [(1920, 1080)] * 2)

    def test_without_effects_nothing_is_read(self):
        self.seq = Seq("a", effects=0)
        self.edit(3)
        Timer.advance(1000)
        for _ in range(10):
            self.m._tables_tick(self.viewer, self.seq)
        self.assertEqual(self.reads, [])
        self.seq.effects = Seq("x").effects
        self.edit()
        Timer.advance(1000)
        self.assertEqual(self.reads, ["a"])

    def test_during_a_timeline_change_it_waits_for_the_watcher(self):
        self.frozen = True
        self.edit()
        Timer.advance(1000)
        self.assertEqual(self.reads, [])
        self.frozen = False
        self.m._tables_tick(self.viewer, self.seq)
        self.assertEqual(self.reads, ["a"])

    def test_colorspace_is_looked_at_every_three_seconds_when_stopped(self):
        self.settle()
        self.color = True
        for _ in range(5):
            self.m._tables_tick(self.viewer, self.seq)
        self.assertEqual(self.reads, [])
        self.m._tables_tick(self.viewer, self.seq)
        self.assertEqual(self.reads, ["a"])
        self.viewer.speed = 1
        for _ in range(20):
            self.m._tables_tick(self.viewer, self.seq)
        self.assertEqual(self.reads, ["a"])

    def test_closing_a_project_drops_its_clips(self):
        self.settle()
        self.m._on_project_closed()
        self.assertEqual(self.reads, ["suelta"])
        Timer.advance(1000)
        self.assertEqual((self.reads, self.updates), (["suelta", "a"], []))


    def test_going_back_and_forth_reads_and_writes_nothing(self):
        a, b = self.seq, Seq("b")
        for seq in (a, b):
            self.seq = seq
            self.settle()
        for seq in (a, b, a, b):
            self.seq = seq
            self.m._on_view_event()
            Timer.advance(1000)
        self.assertEqual((self.reads, self.updates), ([], []))

    def test_updates_leave_no_undo_steps(self):
        self.settle()
        self.assertEqual((set(self.undo_was_off), self.undo["off"]), ({True}, False))
        self.undo["off"] = True  # otro lo tenia apagado: queda apagado
        self.content["a"] = 1
        self.edit()
        Timer.advance(1000)
        self.assertTrue(self.undo["off"])
        self.undo["off"] = False
        sys.modules["LGA_NKS_BurnIn_Logic"]._log = lambda _m: None
        sys.modules["LGA_NKS_BurnIn_Effect"].update_now = mock.Mock(side_effect=ValueError)
        self.edit()
        Timer.advance(1000)
        self.assertFalse(self.undo["off"])

    def test_the_mask_leaves_no_undo_steps(self):
        effect, ui = sys.modules["LGA_NKS_BurnIn_Effect"], sys.modules["hiero.ui"]
        effect.viewer_mask_aspect = lambda: 1.5
        effect.apply_mask = lambda _n, aspect: self.masks.append((aspect, self.undo["off"])) or True
        effect.update_now = lambda *_a, **_k: False
        ui.currentViewer = lambda: self.viewer
        self.m._perf_tick, self.m._tables_tick, self.m._log = (lambda *_a: None,) * 3
        self.m._has_open_viewer = lambda: True
        self.m._viewer_matches_sequence = lambda _v, _k: True
        self.m._mask_tick()
        self.assertEqual((self.masks, self.undo["off"]), ([(1.5, True)], False))

    def test_register_connects_the_effect_with_the_tables(self):
        fakes = {n: mock.MagicMock() for n in ("nuke", "hiero", "hiero.ui", "hiero.core", "LGA_NKS_BurnIn_Logic",
                                               "LGA_NKS_Shared.LGA_QtAdapter_HieroTools")}
        with mock.patch.dict(sys.modules, fakes), mock.patch.object(sys, "path", list(sys.path)), \
                mock.patch.dict(os.environ, NUKE_PATH="C:/otro"):
            self.m._register()
            self.m._register()
            paths = os.environ["NUKE_PATH"].split(os.pathsep)
        self.assertEqual(paths, ["C:/otro", (ROOT / "LGA_NKS_BurnIn_py").as_posix()], "el Nuke del export la hereda")
        self.assertIs(sys.modules["LGA_NKS_BurnIn_Effect"].on_setup, self.m._on_edit_event)
        fakes["nuke"].addKnobChanged.assert_called_with(self.m._on_knob_changed, nodeClass="LGA_BurnIn")

    def test_undo_of_the_message_checks_everything_again(self):
        self.settle()
        self.knob = "bi_pm"
        self.busy = True  # la escritura propia
        self.m._on_knob_changed()
        Timer.advance(1000)
        self.assertEqual((self.reads, self.updates), ([], []))
        self.busy = False
        self.m._on_knob_changed()
        Timer.advance(1000)
        self.assertEqual((self.reads, len(self.updates)), (["a"], 1), "nada cambio en la tabla y se revisa igual")
        self.edit()
        Timer.advance(1000)
        self.assertEqual(len(self.updates), 1, "una sola vez")

    def test_the_saved_table_of_the_effects_is_asked_for(self):
        self.seq = Seq("a", effects=2)
        self.seq.effects[1].saved = "guardada"
        self.settle()
        self.assertEqual(self.asked, ["guardada"])

    def test_every_event_reaches_its_handler(self):
        seen = {}
        self.m._register_table_events(types.SimpleNamespace(registerInterest=lambda n, f: seen.setdefault(n, f.__name__)))
        edits = ("kSequenceEdited", "kSequenceFormatChanged", "kVersionChanged", "kClipKnobChanged", "kAfterProjectLoad",
                 "kAfterProjectSave")
        want = dict({e: "_on_edit_event" for e in edits}, kCurrentViewerChanged="_on_view_event",
                    kContextChanged="_on_view_event", kAfterProjectClose="_on_project_closed")
        self.assertEqual(seen, want)

if __name__ == "__main__":
    unittest.main()
