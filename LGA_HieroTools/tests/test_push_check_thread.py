"""Push: el chequeo previo va en otro hilo, y no se escribe nada hasta que contesta.

Nada sale a la red: el chequeo, los dialogos y el servidor son falsos.
"""

import ast
import gc
import os
import subprocess
import sys
import threading
import types
import unittest
import weakref
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))
import test_shotsync_flows as flows

SCRIPT = Path(os.environ.get("FLOW_PUSH_SCRIPT") or flows.REV_DIR / "LGA_NKS_Flow_Push.py")
PANEL = flows.REV_DIR.parent / "LGA_NKS_Flow_Panel.py"
NUKE = Path("C:/Program Files/Nuke15.1v6")
_MODULES = mock.patch.dict(sys.modules)


def setUpModule():
    _MODULES.start()
    flows.setUpModule()


def tearDownModule():
    flows.tearDownModule()
    _MODULES.stop()


class Clip:
    def __init__(self, shot, version=3):
        name = "%s_comp_v%03d" % (shot, version)
        self.path = "N:/VFX-%s/010/%s/Comp/4_publish/%s/%s_%%04d.exr" % (
            shot.split("_")[0], shot, name, name)

    def guid(self):
        return "guid " + self.path

    def source(self):
        return self

    mediaSource = source

    def isMediaPresent(self):
        return True

    def fileinfos(self):
        return [self]

    def filename(self):
        return self.path

    def parentTrack(self):
        return types.SimpleNamespace(name=lambda: "_comp_")


class QueuedSignal:
    """Entrega en el hilo principal, cuando la prueba procesa eventos."""

    later = None

    def __get__(self, instance, _owner):
        return instance.__dict__.setdefault("_queued", _Connection())


class _Connection:
    def connect(self, slot, _kind):
        self.slot = slot

    def emit(self, *args):
        QueuedSignal.later(0, lambda: self.slot(*args))


class PushCheckTest(unittest.TestCase):
    def setUp(self):
        self.push = push = flows._load_module("push_check_thread", SCRIPT)
        self.main = threading.get_ident()
        self.events, QueuedSignal.later = [], self.later
        self.addCleanup(gc.enable)
        # Una prueba que termina con el hilo en espera no le deja su pausa a la que sigue.
        self.addCleanup(push.pause_gc.__globals__["_holds"].clear)
        self.answer = threading.Event()  # el CLI contesta cuando la prueba lo dice
        self.checks, self.asked_in, self.writes, self.waits = [], [], [], []
        self.warnings, self.errors, self.notes, self.pushed = [], [], [], []
        self.now, self.mode, self.email = 1000.0, "studio", "ana@test"
        self.check_result = None
        self.visible, self.frozen, self.modal = True, False, None
        self.ended, self.listeners = [], {}
        self.playhead, self.selected = Clip("PROJA_010_020"), []
        self.versions = (3, 3, [3])
        self.during_note, self.dropped = lambda: None, []
        push.PushPreflight.checked = QueuedSignal()
        hiero = types.SimpleNamespace(
            core=types.SimpleNamespace(
                EffectTrackItem=type("Effect", (), {}),
                events=types.SimpleNamespace(
                    registerInterest=lambda kind, call: self.listeners.setdefault(kind, []).append(call),
                    unregisterInterest=lambda kind, call: self.listeners[kind].remove(call))),
            ui=types.SimpleNamespace(
                activeSequence=lambda: self,
                mainWindow=lambda: types.SimpleNamespace(isVisible=lambda: self.visible)))
        dialog = types.ModuleType("LGA_NKS_Shared.LGA_NKS_TaskSelectionDialog")
        dialog.resolve_task_with_mismatch_check = lambda *_a, **_k: "comp"
        dialog.track_for_task = lambda _task: "_comp_"
        sys.modules[dialog.__name__] = dialog
        qt_core = types.SimpleNamespace(
            QTimer=types.SimpleNamespace(singleShot=self.later))
        qt_widgets = types.SimpleNamespace(QApplication=types.SimpleNamespace(
            activeModalWidget=lambda: self.modal, activePopupWidget=lambda: None, mouseButtons=lambda: 0))
        clock = types.SimpleNamespace(monotonic=lambda: self.now)
        for name, value in {
                "hiero": hiero, "QtCore": qt_core, "QtWidgets": qt_widgets, "time": clock,
                "window_frozen": lambda: self.frozen, "in_progress": lambda: False}.items():
            patch = mock.patch.object(push, name, value)
            patch.start()
            self.addCleanup(patch.stop)

        test = self

        class Note:
            def __init__(self, base_name, *_a, **_k):
                test.notes.append(base_name)
                test.note_version = _k.get("version_number")

            def get_text(self):
                test.during_note()
                return "texto de la nota"

            get_review_images = lambda self: []
            get_dropped_images = lambda self: list(test.dropped)
            should_delete_images = lambda self: False
            get_submission = lambda self: None

        class Pool:
            globalInstance = staticmethod(lambda: types.SimpleNamespace(start=lambda w: w.run()))

        patches = {
            "debug_print": lambda *_a, **_k: None, "debug_resumen_print": lambda *_a: None,
            "_handles_log_text": lambda: "",
            "InputDialog": Note, "QThreadPool": Pool,
            "Qt": types.SimpleNamespace(QueuedConnection=2),
            "validate_push_preflight": self.check, "get_context_mode": lambda: self.mode,
            "is_shotsync_backend": lambda: True,
            "call_flow_connector": self.write, "DBManager": mock.MagicMock(),
            "enqueue_dual_write": lambda *_a, **_k: None,
            "get_selected_clips": lambda: list(self.selected),
            "is_clip_at_playhead": lambda clip: clip is self.playhead,
            "find_clip_at_playhead_in_track": lambda _seq, track_name: self.playhead,
            "get_clip_versions_from_timeline": lambda: self.versions,
            "show_warning": lambda _p, title, text: self.warnings.append((title, text)),
            "show_error": lambda _p, title, text: self.errors.append(text),
            "show_push_error_message": self.errors.append,
            "ask_question": lambda *_a, **_k: True,
        }
        for name, value in patches.items():
            patch = mock.patch.object(push, name, value)
            patch.start()
            self.addCleanup(patch.stop)
        for name in ("apply_xyplorer_tag", "update_local_database"):
            patch = mock.patch.object(push.Worker, name)
            patch.start()
            self.addCleanup(patch.stop)
        self.addCleanup(self.answer.set)

    # --- dobles
    def check(self):
        self.asked_in.append(threading.get_ident())
        self.checks.append(self.push.write_blocker())
        if threading.get_ident() != self.main:
            self.answer.wait(5)
        if isinstance(self.check_result, Exception):
            raise self.check_result
        state = {"backend": "shotsync", "session_email": self.email, "session_error": ""}
        return self.check_result or (True, "", state)

    def write(self, operation, **data):
        self.writes.append((operation, data["base_name"], data.get("message")))
        return {"success": True, "applied": {}}

    def click(self, button="Corrections", **modes):
        return self.push.push_from_selected_clips(
            button, lambda _clip, name, _exr: self.pushed.append(name), on_wait=self.waits.append,
            on_end=lambda: self.ended.append(len(self.writes)), **modes)

    def later(self, ms, call):
        self.events.append((self.now + ms / 1000.0, call))

    def finish(self):
        """El CLI contesta y Nuke Studio procesa lo que quedo pendiente."""
        self.answer.set()
        for thread in threading.enumerate():
            if thread.name == "LGA_PushPreflight":
                thread.join(5)
        self.process()

    def process(self, seconds=1.0):
        """Corre los timers de los proximos segundos, en orden."""
        end = self.now + seconds
        while self.events:
            event = min(self.events, key=lambda e: e[0])
            if event[0] > end:
                break
            self.events.remove(event)
            self.now = max(self.now, event[0])
            event[1]()
        self.now = max(self.now, end)

    def happens(self, kind):
        for call in list(self.listeners.get(kind, ())):
            call(None)

    def assertAllReleased(self):
        self.assertIsNone(self.push._preflight)
        self.assertFalse(self.waits and self.waits[-1])
        self.assertEqual([kind for kind, calls in self.listeners.items() if calls], [])
        self.assertTrue(gc.isenabled())

    def assertNothingWritten(self):
        self.assertEqual((self.writes, self.pushed), ([], []))
        self.assertAllReleased()

    # --- la espera
    def test_el_click_vuelve_sin_esperar_y_no_escribe_hasta_que_contesta(self):
        self.assertTrue(self.click())
        self.process()
        self.assertEqual((self.waits, self.notes, self.writes), ([True], [], []))
        self.assertIsNotNone(self.push._preflight)  # lo sostiene mientras espera
        self.assertFalse(gc.isenabled())
        self.finish()
        self.assertNotIn(self.main, self.asked_in)
        self.assertEqual(len(self.checks), 1)
        self.assertEqual(self.waits, [True, False])
        self.assertEqual(self.writes, [("execute_full_push", "PROJA_010_020_comp", "texto de la nota")])
        self.assertEqual(self.pushed, ["PROJA_010_020_comp"])
        self.assertEqual(self.ended, [1])
        self.assertAllReleased()

    def test_se_pushea_el_clip_del_click(self):
        for button, message in (("Corrections", "texto de la nota"), ("Approved", None)):
            with self.subTest(button):
                self.answer.clear()
                self.writes.clear()
                self.playhead, self.versions = Clip("PROJA_010_020"), (3, 3, [3])
                with mock.patch.object(self.push, "PushVersionDialog") as older:
                    self.click(button)
                    self.playhead, self.versions = Clip("PROJB_030_040"), (1, 9, [9, 1])
                    self.selected = [self.playhead]
                    self.finish()
                older.assert_not_called()
                self.assertEqual([w[1:] for w in self.writes], [("PROJA_010_020_comp", message)])
                self.selected = []

    def test_varios_clips(self):
        self.selected = [self.playhead, Clip("PROJA_010_030"), Clip("PROJA_010_040")]
        self.click("Approved")
        self.selected = []
        self.finish()
        self.assertEqual([w[1][:13] for w in self.writes], ["PROJA_010_020", "PROJA_010_030", "PROJA_010_040"])
        self.assertEqual(len(self.checks), 1)

    def test_dos_push_seguidos(self):
        for number in (1, 2):
            self.click()
            self.finish()
            self.assertEqual(len(self.writes), number)

    # --- Nuke Studio ocupado
    def test_todo_lo_que_cuenta_como_ocupado(self):
        app = self.push.QtWidgets.QApplication
        self.assertFalse(self.push._nuke_is_busy())
        for owner, name, value in (
                (self.push, "in_progress", True), (self.push, "window_frozen", True),
                (app, "activeModalWidget", object()), (app, "activePopupWidget", object()),
                (app, "mouseButtons", 1)):
            with self.subTest(name), mock.patch.object(owner, name, lambda: value):
                self.assertTrue(self.push._nuke_is_busy())

    def test_el_recolector_queda_como_estaba(self):
        gc.disable()
        self.click()
        self.finish()
        self.assertFalse(gc.isenabled())

    # --- lo que lo frena
    def test_cambia_el_contexto_durante_la_espera(self):
        self.click()
        self.mode = "client"
        self.finish()
        self.assertNothingWritten()
        self.assertIn("context changed", self.warnings[0][1])
        self.assertEqual(self.notes, [])

    def test_el_chequeo_dice_que_no(self):
        self.check_result = (False, "sin sesion", {"backend": "shotsync"})
        self.click()
        self.finish()
        self.assertNothingWritten()
        self.assertEqual(self.warnings, [("ShotSync Not Configured", "sin sesion")])
        self.assertEqual((self.notes, self.waits), ([], [True, False]))

    def test_el_chequeo_se_rompe(self):
        self.check_result = OSError("disco")
        self.click()
        self.finish()
        self.assertNothingWritten()
        self.assertEqual(self.warnings, [("ShotSync Not Configured", "disco")])

    def test_no_arranca_el_hilo(self):
        with mock.patch.object(threading.Thread, "start", side_effect=RuntimeError("sin hilos")):
            with self.assertRaises(RuntimeError):
                self.click()
        self.assertNothingWritten()
        self.assertEqual(self.waits, [True, False])

    def test_un_error_al_seguir_se_avisa_y_suelta_el_boton(self):
        with mock.patch.object(self.push, "_push_checked_clips", side_effect=ValueError("roto")):
            self.click()
            self.finish()
        self.assertNothingWritten()
        self.assertIn("roto", self.errors[0])

    def test_nuke_studio_se_cierra_en_el_medio(self):
        self.click()
        self.visible = False
        self.finish()
        self.assertNothingWritten()
        self.assertEqual((self.warnings, self.errors, self.notes, self.ended), ([], [], [], []))

    def test_se_cierra_nuke_studio_y_la_ventana_sigue_a_la_vista(self):
        self.click()
        self.happens("kShutdown")
        self.finish()
        self.assertNothingWritten()
        self.assertEqual((self.warnings, self.errors, self.notes, self.ended), ([], [], [], []))

    def test_no_abre_nada_con_nuke_studio_ocupado(self):
        for name, value in (("frozen", True), ("modal", object())):
            with self.subTest(name):
                self.writes.clear()
                self.click()
                free = getattr(self, name)
                setattr(self, name, value)
                self.finish()
                self.process(20)
                self.assertEqual((self.writes, self.waits[-1]), ([], True))
                setattr(self, name, free)
                self.process()
                self.assertEqual(len(self.writes), 1)

    def test_no_sigue_mientras_se_cierra_un_proyecto(self):
        self.click()
        self.happens("kBeforeProjectClose")
        self.finish()
        self.assertEqual(self.notes, [])
        self.happens("kAfterProjectClose")
        self.process()
        self.assertEqual(len(self.writes), 1)

    def test_ocupado_mas_de_30_segundos_cancela_y_avisa(self):
        self.click()
        self.modal = object()
        self.finish()
        self.process(31)
        self.assertEqual((self.waits, self.warnings, self.ended), ([True, False], [], []))
        self.assertIsNone(self.push._preflight)
        self.modal = None
        self.process()
        self.assertNothingWritten()
        self.assertEqual((len(self.warnings), self.ended, self.notes), (1, [0], []))
        self.assertIn("busy for too long", self.warnings[0][1])

    def test_los_clips_no_quedan_en_el_objeto_del_hilo(self):
        self.click()
        waiting = self.push._preflight
        self.finish()
        self.assertEqual((waiting.resume, waiting.on_wait, waiting.on_end), (None, None, None))

    def test_on_end_tambien_si_el_chequeo_dice_que_no(self):
        self.check_result = (False, "sin sesion", {"backend": "shotsync"})
        self.click()
        self.finish()
        self.assertEqual(self.ended, [0])

    def test_espera_a_que_termine_un_cambio_de_timeline(self):
        self.click()
        self.frozen = True
        self.finish()
        self.assertEqual((self.notes, self.writes, self.waits), ([], [], [True]))
        self.frozen = False
        self.process()
        self.assertEqual(len(self.writes), 1)

    # --- el chequeo que nunca contesta
    def hang(self):
        """Un chequeo que no vuelve hasta que la prueba lo suelta."""
        gate = threading.Event()
        self.addCleanup(gate.set)
        patch = mock.patch.object(self.push, "_run_preflights", lambda _t: gate.wait(20) and ({}, None))
        patch.start()
        self.addCleanup(patch.stop)
        return gate

    def answer_late(self, gate, thread):
        gate.set()
        thread.join(5)
        self.process()

    def test_si_no_contesta_en_30_segundos_suelta_y_avisa(self):
        gate = self.hang()
        self.click()
        thread = self.push._preflight.thread
        self.process(29)
        self.assertEqual((self.waits, self.warnings), ([True], []))
        self.process(2)
        self.assertEqual((self.waits, len(self.warnings), self.ended), ([True, False], 1, [0]))
        self.assertIn("did not answer in 30 seconds", self.warnings[0][1])
        # El hilo vive: el recolector sigue en pausa y la basura se junta desde la interfaz.
        self.assertFalse(gc.isenabled())
        with mock.patch.object(gc, "collect") as collect:
            self.process(20)
        self.assertEqual((collect.call_count, {c.args for c in collect.call_args_list}), (4, {(1,)}))
        self.answer_late(gate, thread)
        self.process(10)
        self.assertNothingWritten()
        self.assertEqual((len(self.warnings), self.ended, self.notes, self.events), (1, [0], [], []))

    def test_el_tope_es_de_la_respuesta_y_el_de_ocupado_aparte(self):
        self.click()
        self.process(25)
        self.modal = object()
        self.finish()
        self.process(20)  # 45 s desde el click: contesto a tiempo y espera a Nuke Studio
        self.assertEqual((self.waits, self.warnings), ([True], []))
        self.modal = None
        self.process()
        self.assertEqual(len(self.writes), 1)

    def test_si_ya_contesto_el_tope_no_cancela(self):
        self.click()
        waiting = self.push._preflight
        self.answer.set()
        waiting.thread.join(5)
        waiting._limit()  # el aviso del hilo todavia esta en la cola
        self.process()
        self.assertEqual((len(self.writes), self.warnings), (1, []))

    def test_sin_respuesta_y_con_un_cartel_abierto_avisa_al_cerrarlo(self):
        self.hang()
        self.click()
        self.modal = object()
        self.process(60)
        self.assertEqual((self.waits, self.warnings, self.ended), ([True, False], [], []))
        self.modal = None
        self.process()
        self.assertEqual((len(self.warnings), self.ended), (1, [0]))

    def test_sin_respuesta_y_nuke_studio_cerrandose_no_avisa(self):
        self.hang()
        self.click()
        self.happens("kShutdown")
        self.process(60)
        self.assertEqual((self.warnings, self.ended, self.writes), ([], [], []))

    def test_otro_push_con_el_anterior_trabado(self):
        real = self.push._run_preflights
        for last in ("trabado", "nuevo"):
            with self.subTest(ultimo=last):
                gate = self.hang()
                self.click()
                old = self.push._preflight
                self.process(31)
                with mock.patch.object(self.push, "_run_preflights", real):
                    self.answer.clear()
                    self.writes.clear()
                    self.click()
                    if last == "nuevo":  # el trabado muere con el otro hilo todavia vivo
                        self.answer_late(gate, old.thread)
                        self.assertFalse(gc.isenabled())
                        self.finish()
                    else:
                        new = self.push._preflight.thread
                        self.answer.set()
                        new.join(5)
                        self.process()
                        self.assertFalse(gc.isenabled())
                        self.answer_late(gate, old.thread)
                    self.assertEqual(len(self.writes), 1)
                self.assertAllReleased()

    def test_el_trabado_devuelve_el_recolector_aunque_nadie_guarde_el_modulo(self):
        gate = self.hang()
        self.click()
        thread = self.push._preflight.thread
        self.process(31)
        self.push._preflight = None  # como cuando otro Push recarga el script
        gate.set()
        thread.join(5)
        self.events = [e for e in self.events if e[0] > self.now]  # y se pierde el aviso del hilo
        self.process(10)
        self.assertTrue(gc.isenabled())

    # --- la nota abierta un rato
    def leave_note_open(self, seconds=60, **changes):
        def during():
            self.now += seconds
            for name, value in changes.items():
                setattr(self, name, value)
        self.during_note = during
        self.click()
        self.finish()

    def test_nota_rapida_no_vuelve_a_preguntar(self):
        self.leave_note_open(seconds=2)
        self.assertEqual((len(self.checks), len(self.writes)), (1, 1))

    def test_nota_larga_vuelve_a_preguntar_y_escribe(self):
        self.leave_note_open()
        self.assertEqual((len(self.checks), len(self.writes)), (2, 1))

    def test_cambia_la_sesion_con_la_nota_abierta(self):
        self.leave_note_open(email="otra@test")
        self.assertNothingWritten()
        self.assertEqual(len(self.errors), 1)
        self.assertIn("session changed", self.errors[0])
        self.assertIn("texto de la nota", self.errors[0])

    def test_cambia_el_contexto_con_la_nota_abierta(self):
        self.leave_note_open(seconds=1, mode="client")
        self.assertNothingWritten()
        self.assertIn("context changed", self.errors[0])

    def test_se_cierra_la_sesion_con_la_nota_abierta(self):
        self.leave_note_open(check_result=(False, "sin sesion", {"backend": "shotsync"}))
        self.assertNothingWritten()
        self.assertIn("sin sesion", self.errors[0])

    def test_si_no_se_puede_volver_a_preguntar_decide_la_escritura(self):
        self.leave_note_open(check_result=(False, "x", {"session_error": "timeout"}))
        self.assertEqual(len(self.writes), 1)

    def test_veinte_clips_sin_respuesta_preguntan_una_vez(self):
        self.check_result = (False, "x", {"session_error": "timeout"})
        check = self.push.PushCheck("studio", {"shotsync": {"checked_at": 0.0}}, names=map(str, range(20)))
        self.assertEqual({check.blocker() for _ in range(20)}, {""})
        self.assertEqual(len(self.checks), 1)
        self.now += 6
        check.blocker()
        self.assertEqual(len(self.checks), 2)

    def test_varios_clips_frenados_dan_un_cartel(self):
        check = self.push.PushCheck("client", {}, names=["a_comp_v001", "b_comp_v001", "c_comp_v001"])
        for number in range(3):
            path = Clip("PROJA_010_0%d0" % number).path
            worker = self.push.Worker("Corrections", "PROJA_comp", "hola", file_path=path, push_check=check)
            worker.signals.error.connect(self.errors.append)
            worker.run()
        self.assertEqual((len(self.errors), self.writes), (1, []))
        self.assertIn("Not pushed", self.errors[0])
        self.assertNotIn("Already sent", self.errors[0])

    def test_frenado_a_mitad_dice_cuales_salieron_y_cuales_no(self):
        self.selected = [self.playhead, Clip("PROJA_010_030"), Clip("PROJA_010_040"), Clip("PROJA_010_050")]
        write = self.write

        def second_changes(operation, **data):
            if len(self.writes) == 1:
                self.mode = "client"
            return write(operation, **data)
        with mock.patch.object(self.push, "call_flow_connector", second_changes):
            self.click("Approved")
            self.finish()
        self.assertEqual((len(self.writes), len(self.errors), len(self.pushed)), (2, 1, 2))
        sent, rest = self.errors[0].split("Not pushed, they keep their color:")
        self.assertIn("Already sent:\n- PROJA_010_020_comp\n- PROJA_010_030_comp\n", sent)
        self.assertEqual(rest, "\n- PROJA_010_040_comp\n- PROJA_010_050_comp")

    def test_un_reintento_frenado_no_figura_como_enviado(self):
        check = self.push.PushCheck("studio", {"shotsync": {"checked_at": self.now}}, names=["a", "b"])
        self.assertEqual((check.blocker("a"), check.blocker("b")), ("", ""))
        self.mode = "client"
        check.blocker("a")
        self.assertEqual(check.clips_text(), "\n\nAlready sent:\n- b\n\nNot pushed, they keep their color:\n- a")

    def test_muchos_clips_no_hacen_un_cartel_interminable(self):
        check = self.push.PushCheck("client", {}, names=["clip %d" % n for n in range(40)])
        check.blocker("clip 0")
        self.assertIn("- clip 11\n- and 28 more", check.clips_text())
        self.assertNotIn("clip 12", check.clips_text())

    def test_despues_del_click_no_queda_ningun_clip_de_hiero(self):
        given = []
        self.push.push_from_selected_clips(
            "Approved", lambda *args: given.append(args), on_wait=self.waits.append, on_end=lambda: None)
        wanted, gone = self.playhead.guid(), weakref.ref(self.playhead)
        self.playhead = None
        self.assertIsNone(gone())
        self.finish()
        self.assertEqual([args[0] for args in given], [wanted])

    def test_si_el_freno_se_rompe_no_escribe_y_devuelve_la_nota(self):
        self.dropped = ["a.png", "b.png"]
        with mock.patch.object(self.push.PushCheck, "_look", side_effect=OSError("disco")):
            self.click()
            self.finish()
        self.assertNothingWritten()
        for text in ("disco", "texto de la nota", "2 image(s)"):
            self.assertIn(text, self.errors[0])

    def test_los_clips_de_un_push_comparten_el_chequeo(self):
        state = {"session_email": self.email, "checked_at": 0.0}
        check = self.push.PushCheck("studio", {"shotsync": state})
        self.assertEqual([check.blocker() for _ in range(5)], [""] * 5)
        self.assertEqual(len(self.checks), 1)
        self.email, self.now = "otra@test", self.now + 60
        self.assertTrue(all("session changed" in check.blocker() for _ in range(5)))
        self.assertEqual(len(self.checks), 2)

    def test_la_nota_dice_la_version(self):
        title = self.push.note_window_title
        self.assertEqual(title(False, None, "PROJA_010_020_comp_v003_%04d.exr"), "Input Dialog - v003")
        self.assertEqual(title(True, None, "PROJA_010_020_comp_V012.exr"), "Submission Note - v012")
        self.assertEqual(title(False, 2, "PROJA_010_020_comp_v003_%04d.exr"), "Input Dialog - v002")
        self.assertEqual(title(False, None, None), "Input Dialog")

    # --- los otros gestos
    def test_shift_click_y_submission_no_preguntan_en_el_hilo_principal(self):
        self.answer.set()
        loaded = {"success": True, "versions": [{"version_number": 2}]}
        with mock.patch.object(self.push, "show_flow_version_selection_dialog", lambda *_a: 2), \
             mock.patch.object(self.push, "call_flow_connector", lambda op, **data:
                               loaded if op == "list_versions_for_task" else self.write(op, **data)):
            self.click(flow_target_version_mode=True)
            self.finish()
        self.push.DBManager.return_value.read_submission.return_value = {
            "fields": {}, "task_status": "rev", "version_id": 5}
        self.click("Rev Dir", submission_mode=True)
        self.finish()
        self.assertEqual((len(self.writes), len(self.checks)), (2, 2))
        self.assertNotIn(self.main, self.asked_in)

    def test_shift_click_sin_poder_repetir_el_chequeo_no_escribe(self):
        def choose(*_a):
            self.now += 60
            self.check_result = (False, "sin respuesta", {"session_error": "timeout"})
            return 2
        loaded = {"success": True, "versions": [{"version_number": 2}]}
        with mock.patch.object(self.push, "show_flow_version_selection_dialog", choose), \
             mock.patch.object(self.push, "call_flow_connector", lambda op, **data:
                               loaded if op == "list_versions_for_task" else self.write(op, **data)):
            self.click(flow_target_version_mode=True)
            self.finish()
        self.assertNothingWritten()
        self.assertEqual(self.note_version, 2)
        self.assertIn("sin respuesta", self.errors[0])
        self.assertIn("texto de la nota", self.errors[0])

    def test_lo_que_trae_shift_click_espera_a_nuke_studio_libre(self):
        choose = mock.Mock(return_value=None)

        def busy(*_a, **_k):
            self.modal = object()
            return {"success": True, "versions": [1]}
        with mock.patch.object(self.push, "show_flow_version_selection_dialog", choose), \
             mock.patch.object(self.push, "call_flow_connector", busy):
            self.click(flow_target_version_mode=True)
            self.finish()
            choose.assert_not_called()
            self.modal = None
            self.process()
            choose.assert_called_once()
        self.assertAllReleased()

    def test_submission_frenada_no_olvida_la_fila(self):
        db = self.push.DBManager.return_value
        db.read_submission.return_value = {"fields": {}, "task_status": "rev", "version_id": 5}
        self.during_note = lambda: setattr(self, "mode", "client")
        with mock.patch.object(self.push.InputDialog, "get_submission", lambda _s: {"nota": "x"}):
            self.click("Rev Dir", submission_mode=True)
            self.finish()
        self.assertNothingWritten()
        self.assertEqual(len(self.errors), 1)
        db.forget_version_submission.assert_not_called()

    def test_client_chequea_cada_app_en_su_alcance(self):
        seen = []

        def check():
            target = sys.modules["LGA_NKS_Shared.LGA_NKS_ProjectBackend"].current_target()
            seen.append(target.backend)
            return True, "", {"backend": target.backend, "session_email": ""}

        Target = types.SimpleNamespace
        targets = [Target(backend=b, mode="client") for b in ("shotsync", "pipesync", "shotsync")]
        with mock.patch.object(self.push, "validate_push_preflight", check):
            states, error = self.push._run_preflights(targets)
        self.assertEqual((seen, sorted(states), error), (["shotsync", "pipesync"], ["pipesync", "shotsync"], None))


class PanelTest(unittest.TestCase):
    """Los botones de Rev Status, con los metodos reales del panel."""

    def setUp(self):
        wanted = {"set_push_waiting", "push_waiting", "handle_color_button_click",
                  "handle_color_button_shift_click", "handle_submission_note_click",
                  "push_and_clear_tags"}
        tree = ast.parse(PANEL.read_text(encoding="utf-8-sig"))
        body = [n for c in tree.body if isinstance(c, ast.ClassDef) for n in c.body
                if getattr(n, "name", "") in wanted]
        self.assertEqual(len(body), len(wanted))
        ns = {"active_project": lambda: "proyecto", "debug_print": lambda *_a: None,
              "is_widget_alive": lambda w: w is not None and not getattr(w, "dead", False),
              "SLATE_CONTEXT_MODE": "studio"}
        shell = ast.ClassDef(name="Panel", bases=[], keywords=[], body=body, decorator_list=[])
        exec(compile(ast.fix_missing_locations(ast.Module([shell], [])), str(PANEL), "exec"), ns)
        self.panel = panel = ns["Panel"]()
        self.done, panel._push_waiting = [], False
        panel.CLEAR_TAG_BUTTONS, panel.context_mode = ("Rev Dir", "Corrections"), "studio"
        panel.confirm_status_application = lambda _name: True
        self.started, self.end = True, None

        def push(*_a, on_end=None, **_k):
            self.done.append("push")
            self.end = on_end
            return self.started

        panel.change_clip_color_and_push_status = push
        self.selected = ["clip A"]
        panel.selected_clips = lambda: ("sec", list(self.selected))
        panel.clear_tags = lambda project, _sequence, clips: self.done.append((project, clips))
        panel.status_buttons = {n: flows._FakeWidget(n) for n in ("Rev Dir", "Approved")}

    def look(self):
        return [(b.text(), b.isEnabled()) for b in self.panel.status_buttons.values()]

    def test_boton_en_espera_y_de_vuelta(self):
        self.panel.set_push_waiting("Rev Dir", True)
        self.assertEqual(self.look(), [("Checking...", False), ("Approved", False)])
        self.assertTrue(self.panel.push_waiting())
        self.panel.set_push_waiting("Rev Dir", False)
        self.assertEqual(self.look(), [("Rev Dir", True), ("Approved", True)])
        self.assertFalse(self.panel.push_waiting())

    def test_un_boton_destruido_no_molesta(self):
        self.panel.status_buttons["Rev Dir"].dead = True
        self.panel.set_push_waiting("Rev Dir", False)
        self.panel.dead = True
        self.panel.set_push_waiting("Rev Dir", True)
        self.assertEqual(self.look()[1], ("Approved", True))

    def test_con_un_push_esperando_ningun_gesto_hace_nada(self):
        panel = self.panel
        gestures = [make(None, "Rev Dir") for make in (
            panel.handle_color_button_click, panel.handle_color_button_shift_click,
            panel.handle_submission_note_click)]
        panel._push_waiting = True
        for gesture in gestures:
            gesture()
        self.assertEqual(self.done, [])
        panel._push_waiting = False
        for gesture in gestures:
            gesture()
        self.assertEqual(self.done, ["push"] * 3)

    def test_clear_tag_al_terminar_y_con_los_clips_del_click(self):
        for make in (self.panel.handle_color_button_click, self.panel.handle_color_button_shift_click):
            self.done.clear()
            make(None, "Rev Dir")()
            self.selected = ["clip B"]
            self.assertEqual(self.done, ["push"])  # si Nuke Studio se cierra ahora, no borro nada
            self.end()
            self.assertEqual(self.done, ["push", ("proyecto", ["clip A"])])
            self.selected = ["clip A"]

    def test_clear_tag_enseguida_si_el_push_no_llego_a_esperar(self):
        self.started = False
        self.panel.handle_color_button_click(None, "Corrections")()
        self.assertEqual(self.done, ["push", ("proyecto", ["clip A"])])

    def test_los_otros_estados_no_limpian_tags(self):
        self.started = False
        self.panel.handle_color_button_click(None, "Approved")()
        self.panel.handle_submission_note_click(None, "Rev Dir")()
        self.assertEqual((self.done, self.end), (["push", "push"], None))


class ColorTest(unittest.TestCase):
    """El color y los tags al terminar, con el metodo real del panel y un Push falso."""

    def setUp(self):
        self.log, self.open = [], True
        self.clips = [self.clip("a"), self.clip("b")]
        track = types.SimpleNamespace(items=lambda: list(self.clips))
        sequence = types.SimpleNamespace(guid=lambda: "sec", videoTracks=lambda: [track], audioTracks=lambda: [])
        other = types.SimpleNamespace(guid=lambda: "otra", videoTracks=lambda: [], audioTracks=lambda: [])
        project = types.SimpleNamespace(
            sequences=lambda: [other, sequence], beginUndo=lambda name: self.log.append(name),
            endUndo=lambda: self.log.append("fin"))
        core, ui, hiero = (types.ModuleType(n) for n in ("hiero.core", "hiero.ui", "hiero"))
        core.projects = lambda: [project] if self.open else []
        ui.activeSequence = lambda: sequence
        hiero.core, hiero.ui = core, ui
        patch = mock.patch.dict(sys.modules, {"hiero": hiero, "hiero.core": core, "hiero.ui": ui})
        patch.start()
        self.addCleanup(patch.stop)
        active = flows._load_module("active_project_color", PANEL.parent / "LGA_NKS_Shared" / "LGA_NKS_ActiveProject.py")
        tree = ast.parse(PANEL.read_text(encoding="utf-8-sig"))
        body = [n for n in ast.walk(tree) if getattr(n, "name", "") == "change_clip_color_and_push_status"]
        space = {"active_project": lambda: project, "clips_by_guid": active.clips_by_guid, "hiero": hiero,
                 "os": os, "__file__": str(PANEL), "builtins": types.SimpleNamespace(),
                 "debug_print": lambda *_a: None, "show_error": lambda *a: self.log.append(("error", a[-1]))}
        exec(compile(ast.Module(body, []), str(PANEL), "exec"), space)
        self.callback = None

        def push(_button, callback, **_k):
            self.callback = callback
            return True
        module = types.SimpleNamespace(push_from_selected_clips=push)
        panel = types.SimpleNamespace(
            CLEAR_TAG_BUTTONS=("Rev Dir",), set_push_waiting=None,
            delete_tags_from_clip=lambda clip: self.log.append(("tags", clip.name)))
        spec = types.SimpleNamespace(loader=types.SimpleNamespace(exec_module=lambda _m: None))
        with mock.patch("importlib.util.spec_from_file_location", lambda *_a: spec), \
             mock.patch("importlib.util.module_from_spec", lambda _s: module):
            space["change_clip_color_and_push_status"](panel, "rojo", "Rev Dir", submission_mode=True)

    def clip(self, name):
        def touch():
            self.assertTrue(self.open and clip in self.clips, "toco un clip que ya no esta")
            return clip
        clip = types.SimpleNamespace(name=name, guid=lambda: touch().name)
        item = types.SimpleNamespace(activeVersion=lambda: 1, setColor=lambda c: self.log.append((c, name)))
        clip.source = lambda: touch() and types.SimpleNamespace(binItem=lambda: item)
        return clip

    def test_pinta_y_limpia_el_clip_del_click(self):
        self.callback("b", "base", "archivo")
        self.assertEqual(self.log, ["Change Clip Color", ("rojo", "b"), ("tags", "b"), "fin"])

    def test_proyecto_cerrado_o_clip_borrado_no_toca_nada(self):
        self.clips.pop()
        self.callback("b", "base", "archivo")
        self.open = False
        self.callback("a", "base", "archivo")
        self.assertEqual(self.log, [])


CHILD = r'''
import ast, gc, os, sys, threading, time, types
nuke, script = sys.argv[1:3]
os.add_dll_directory(nuke)
sys.path.insert(0, nuke + "/pythonextensions/site-packages")
os.environ.update(QT_PLUGIN_PATH=nuke + "/qtplugins", QT_QPA_PLATFORM="offscreen")
from PySide2 import QtCore, QtWidgets
app = QtWidgets.QApplication([])
events = types.SimpleNamespace(registerInterest=lambda *a: None, unregisterInterest=lambda *a: None)
window = types.SimpleNamespace(isVisible=lambda: True)
hiero = types.SimpleNamespace(core=types.SimpleNamespace(events=events),
                              ui=types.SimpleNamespace(mainWindow=lambda: window))
sys.path.insert(0, sys.argv[3])
from LGA_NKS_Shared.LGA_NKS_GcPause import pause_gc
def load(path, names, **space):
    tree = ast.parse(open(path, encoding="utf-8-sig").read())
    body = [n for n in tree.body if getattr(n, "name", "") in names]
    exec(compile(ast.Module(body, []), path, "exec"), space)
    return space
main, where = threading.get_ident(), []
def run(_targets):
    where.append((threading.get_ident() == main, gc.isenabled()))
    return {}, None
def resume(*_result):
    where.append((threading.get_ident() == main, gc.isenabled()))
push = load(script, {"PushPreflight", "_check_in_thread", "_run_when_free", "_when_free", "CloseWatch",
                     "_nuke_is_busy", "_host_gone", "_warn_when_free"},
            pause_gc=pause_gc, hiero=hiero, QtCore=QtCore, QtWidgets=QtWidgets, MAX_WAIT_S=30, _RETRY_MS=50, gc=gc, time=time,
            threading=threading, in_progress=lambda: False, window_frozen=lambda: False,
            CHECK_LIMIT_SEC=30, _CHECK_THREAD="LGA_PushPreflight", FREE="free", TOO_LONG="too_long", CLOSING="closing",
            QObject=QtCore.QObject, Signal=QtCore.Signal, Slot=QtCore.Slot, Qt=QtCore.Qt,
            _run_preflights=run, debug_print=print, show_error=lambda *a: print("ERROR", a), __name__="p")
push["PushPreflight"]([1], lambda _w: None, resume, app.quit).start()
threading.Event().wait(0.2)
gc.collect()  # el hilo ya termino y nadie mas sostiene el objeto
QtCore.QTimer.singleShot(5000, app.quit)
app.exec_()
print(where, push["_preflight"])
'''


@unittest.skipUnless(NUKE.is_dir(), "sin Nuke 15.1v6")
class RealQtTest(unittest.TestCase):
    def test_el_push_sigue_en_el_hilo_principal(self):
        done = subprocess.run([sys.executable, "-B", "-c", CHILD, str(NUKE), str(SCRIPT),
                               str(flows.REV_DIR.parent)],
                              capture_output=True, text=True, timeout=60)
        self.assertEqual(done.stdout.strip(), "[(False, False), (True, True)] None", done.stderr)


if __name__ == "__main__":
    unittest.main()
