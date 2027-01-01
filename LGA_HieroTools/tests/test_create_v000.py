"""
Create v000 sin Nuke: el modulo real sobre hiero y Qt falsos.

Lo que tiene que seguir siendo cierto:
  - todas las tasks de un proyecto van en un solo undo, y dos proyectos no se mezclan;
  - el disco se toca en otro hilo, y hiero y los carteles sólo en el principal;
  - los clips entran cuando estan todos los EXR, y sobre lo elegido en el click;
  - los EXR son los mismos que escribe oiiotool, salvo la hora del encabezado.

CREATE_V000_SCRIPT corre las pruebas de resultado sobre otra version del script.
"""

import contextlib
import gc
import logging
import logging.handlers
import os
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
SCRIPT = Path(os.environ.get("CREATE_V000_SCRIPT")
              or ROOT / "LGA_NKS_Edit_Panel_py" / "LGA_NKS_CreateV000.py")
OIIOTOOL = ROOT / "LGA_NKS_Shared" / "OIIO_Win" / "oiiotool.exe"
MAIN = threading.get_ident()
TRACKS = {"comp": "_comp_", "roto": "_roto_", "cleanup": "_cleanup_"}
REAL_RUN = subprocess.run


class AnyType(type):
    def __getattr__(cls, name):  # las constantes de Qt
        if name.startswith("__"):
            raise AttributeError(name)
        return Any()


class Any(metaclass=AnyType):
    """Acepta cualquier atributo y cualquier llamada."""

    def __init__(self, *_a, **_k):
        pass

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return Any()

    def __call__(self, *_a, **_k):
        return Any()

    def __gt__(self, _other):
        return False


class Dialog(Any):
    closed = 0

    def accept(self):
        self.closed += 1

    def reject(self):
        self.closed += 1

    def closeEvent(self, _event):
        self.closed += 1

    def window(self):
        return self


QUEUED, DIRECT = 2, 1


class QueuedSignal:
    """Como Qt: con QueuedConnection entrega en el hilo principal, cuando la prueba
    procesa eventos; con cualquier otra conexion, ya y en el hilo que emite."""

    queue = []

    def __init__(self, *_types):
        pass

    def __get__(self, owner, _type):
        slots = owner.__dict__.setdefault("_slots", [])

        def emit(*args):
            for slot, kind in list(slots):
                if kind == QUEUED:
                    self.queue.append((0, slot, args))
                else:
                    slot(*args)

        return types.SimpleNamespace(
            connect=lambda slot, kind=DIRECT: slots.append((slot, kind)), emit=emit)


# --- hiero

def only_main():
    assert threading.get_ident() == MAIN, "hiero o Qt fuera del hilo principal"


class Undoable:
    """Proyecto de Hiero: cada consulta devuelve un objeto de Python nuevo."""

    def __init__(self, data):
        self.data = data

    def __eq__(self, other):
        return isinstance(other, Undoable) and self.data is other.data

    __hash__ = None

    def name(self):
        return "proyecto"  # los dos se llaman igual

    path = guid = name

    @contextlib.contextmanager
    def beginUndo(self, text):
        only_main()
        self.data["undo"].append([text])
        yield

    def clipsBin(self):
        return self.data["bin"]

    def sequences(self):
        return self.data["sequences"]


class Bin:
    def __init__(self, name):
        self._name, self._items, self.parent = name, [], None

    def name(self):
        return self._name

    def items(self):
        return list(self._items)

    def addItem(self, item):
        only_main()
        item.parent = self
        self._items.append(item)

    def removeItem(self, item):
        self._items.remove(item)


class Clip:
    def __init__(self, path):
        only_main()
        self.path = path
        folder = Path(path).parent
        self.frames = len(list(folder.glob("*.exr")))  # los que hay al crear el clip

    def setName(self, name):
        self.clip_name = name

    def mediaSource(self):
        return self

    def fileinfos(self):
        return [self]

    def filename(self):
        return self.path

    def startFrame(self):
        return 1001

    def endFrame(self):
        return 1000 + self.frames


class BinItem:
    def __init__(self, clip):
        self.clip, self.color = clip, None

    def name(self):
        return self.clip.clip_name

    def activeItem(self):
        return self.clip

    def parentBin(self):
        return self.parent

    def setColor(self, color):
        self.color = color


class Item:
    def __init__(self, track, clip, name, first, last):
        self.track, self.clip, self._name, self.times = track, clip, name, (first, last)
        self.on = True

    def name(self):
        return self._name

    def guid(self):
        return "guid %d" % id(self)

    def parentTrack(self):
        return self.track

    def timelineIn(self):
        return self.times[0]

    def timelineOut(self):
        return self.times[1]

    def setName(self, name):
        self._name = name

    def setTimes(self, first, last, *_source):
        self.times = (first, last)

    def setVersionLinkedToBin(self, _on):
        pass

    def setEnabled(self, on):
        self.on = on


class Track:
    def __init__(self, name):
        self._name, self._items = name, []

    def name(self):
        return self._name

    def items(self):
        only_main()
        return list(self._items)

    def trackIndex(self):
        return 0

    def addTrackItem(self, clip, at):
        only_main()
        self._items.append(Item(self, clip, "", at, at))
        return self._items[-1]

    def removeItem(self, item):
        self._items.remove(item)


class Sequence:
    def __init__(self, data, guid):
        self.data, self._guid, self.tracks = data, guid, [Track("aPlate")]
        data["sequences"].append(self)

    def guid(self):
        return self._guid

    def project(self):
        return Undoable(self.data)

    def videoTracks(self):
        only_main()
        return list(self.tracks)


def project_data():
    return {"undo": [], "bin": Bin("root"), "sequences": []}


def load_module(test):
    """El script real, con hiero, Qt y los vecinos falsos."""
    test.open_projects, test.warnings, test.listeners = [], [], {}
    test.modal = None
    core = types.ModuleType("hiero.core")
    core.__dict__.update(
        Bin=Bin, BinItem=BinItem, Clip=Clip, VideoTrack=Track, EffectTrackItem=type("E", (), {}),
        projects=lambda: [Undoable(data) for data in test.open_projects],
        events=types.SimpleNamespace(
            registerInterest=lambda kind, call: test.listeners.setdefault(kind, []).append(call),
            unregisterInterest=lambda kind, call: test.listeners[kind].remove(call)))
    ui = types.ModuleType("hiero.ui")
    ui.mainWindow = lambda: types.SimpleNamespace(isVisible=lambda: True)
    hiero = types.ModuleType("hiero")
    hiero.core, hiero.ui = core, ui

    widgets = types.SimpleNamespace(
        QDialog=Dialog, QWidget=Any, QTabBar=Any, QVBoxLayout=Any, QHBoxLayout=Any,
        QStackedWidget=Any, QPushButton=Any, QSizePolicy=Any, QLabel=Any,
        QApplication=types.SimpleNamespace(
            activeModalWidget=lambda: test.modal, activePopupWidget=lambda: None,
            mouseButtons=lambda: 0))
    qt_core = types.SimpleNamespace(
        Signal=QueuedSignal, Slot=lambda *_t: lambda call: call,
        Qt=type("Qt", (Any,), {"QueuedConnection": QUEUED, "DirectConnection": DIRECT}),
        QTimer=types.SimpleNamespace(
            singleShot=lambda ms, call: QueuedSignal.queue.append((ms, call, ()))))
    adapter = types.ModuleType("LGA_NKS_Shared.LGA_QtAdapter_HieroTools")
    adapter.__dict__.update(
        QtWidgets=widgets, QtCore=qt_core,
        QtGui=types.SimpleNamespace(QColor=lambda *rgb: rgb),
        iter_live_widgets=lambda **_k: [], safe_widget_call=lambda *_a: None)

    def fake(name, **values):
        module = types.ModuleType(name)
        module.__dict__.update(values)
        return module

    def warn(_parent, _title, text):
        only_main()
        test.warnings.append(text)

    def insert(seq, stack):
        seq.tracks[:] = [seq.tracks[i] if isinstance(i, int) else i for i in stack]

    package = types.ModuleType("LGA_NKS_Shared")
    package.__path__ = [str(ROOT / "LGA_NKS_Shared")]
    modules = {
        "hiero": hiero, "hiero.core": core, "hiero.ui": ui,
        "LGA_NKS_Shared": package, adapter.__name__: adapter}
    for module in (
            fake("LGA_NKS_Shared.LGA_NKS_MessageBox", show_warning=warn),
            fake("LGA_NKS_Shared.LGA_NKS_TrackStack", insert_video_tracks=insert,
                 warn_lost_links=lambda *_a: None),
            fake("LGA_NKS_Shared.LGA_NKS_SequenceTab", ensure_sequence_open=None),
            fake("LGA_NKS_Flow_NamingUtils", clean_base_name=None, extract_project_name=None,
                 extract_project_name_from_path=None, extract_shot_code=None),
            fake("LGA_NKS_TaskSelectionDialog", track_for_task=TRACKS.get),
            fake("LGA_NKS_Vendors_Config", studio_vendor_for_render=None),
            fake("LGA_NKS_Flow_Task_Config", get_task_color=lambda _t, c: c),
            fake("LGA_NKS_ContextProfile", is_client_context=lambda: False),
            fake("LGA_NKS_TaskScope", active_track_tasks=lambda: tuple(TRACKS),
                 task_subfolders=lambda _t: ("0_assets", "4_publish"),
                 resolve_task_folder=lambda _r, _t, default: default,
                 resolve_stage_folder=lambda *_a: "4_publish",
                 all_track_task_names=lambda: tuple(TRACKS), task_folder_name=str.capitalize)):
        modules[module.__name__] = module
    with mock.patch.dict(sys.modules, modules), \
            mock.patch.object(sys, "path", [str(ROOT), str(ROOT / "LGA_NKS_Shared")] + sys.path), \
            mock.patch("logging.FileHandler", lambda *_a, **_k: logging.NullHandler()), \
            mock.patch("atexit.register"):
        module = types.ModuleType("LGA_NKS_CreateV000")
        module.__file__ = str(ROOT / "LGA_NKS_Edit_Panel_py" / "LGA_NKS_CreateV000.py")
        # El FileHandler es falso, pero setup_debug_logging() abre el log para vaciarlo.
        source = SCRIPT.read_text(encoding="utf-8").replace(
            "with open(log_file_path,", "with open(os.devnull,", 1)
        exec(compile(source, str(SCRIPT), "exec"), module.__dict__)
    test.addCleanup(module.cleanup_logging)
    # Los imports de TaskScope son perezosos: siguen viendo los falsos.
    patch = mock.patch.dict(sys.modules, modules)
    patch.start()
    test.addCleanup(patch.stop)
    return module


class Base(unittest.TestCase):
    def setUp(self):
        self.v000 = load_module(self)
        self.new_root()
        QueuedSignal.queue = []
        self.runs, self.disk_threads, self.questions = [], set(), []
        self.fail_for, self.answer = (), True
        self.hold = None
        self.addCleanup(gc.enable)
        patch = mock.patch.object(self.v000.subprocess, "run", self.oiiotool)
        patch.start()
        self.addCleanup(patch.stop)
        if not OIIOTOOL.exists():
            self.v000._oiio_tool_path = lambda: OIIOTOOL

    def new_root(self):
        """Una carpeta propia, que se borra al terminar la prueba."""
        made = tempfile.mkdtemp(prefix="lga_test_v000_")
        self.addCleanup(shutil.rmtree, made)
        self.root = Path(made) / "VFX-TST" / "SEQ"

    def oiiotool(self, cmd, **_kwargs):
        self.disk_threads.add(threading.get_ident())
        self.runs.append(cmd)
        if self.hold:
            self.hold.wait(10)
        if any(name in cmd[-1] for name in self.fail_for):
            return types.SimpleNamespace(returncode=1, stderr=b"disk full")
        Path(cmd[-1]).write_bytes(b"EXR " + cmd[-1].encode())
        return types.SimpleNamespace(returncode=0, stderr=b"")

    def panel(self, seq, shot, tasks, frames=5, at=0, size=(64, 64)):
        panel = self.v000.CreateV000Dialog.__new__(self.v000.CreateV000Dialog)
        panel.context = {"shot_code": shot, "sequence": seq}
        panel.create_folders_chk = types.SimpleNamespace(isChecked=lambda: True)
        panel.tasks = list(tasks)
        panel.asked = []
        panel._set_warning = lambda text: None
        panel.has_selected_tasks = lambda: bool(panel.tasks)
        root = self.root / shot

        def outputs():
            if not panel.tasks:
                return None, "Select at least one task."
            return [{
                "shot_code": shot, "task": task, "shot_root": root.as_posix(),
                "timeline_in": at, "timeline_out": at + frames - 1, "frame_count": frames,
                "source_first_frame": 1001, "source_last_frame": 1000 + frames,
                "resolution": size,
                "output_dir": "%s/%s/4_publish/%s_%s_v000" % (
                    root.as_posix(), task.capitalize(), shot, task),
                "output_name_pattern": "%s_%s_v000_####.exr" % (shot, task),
            } for task in panel.tasks], None

        def confirm(task, message, confirm_label):
            only_main()
            self.questions.append(("existe", shot, task, len(self.warnings)))
            return self.answer

        def overlap(task, overlaps):
            self.questions.append(("solapa", shot, task, [item.name() for item in overlaps]))
            return self.choice

        panel._build_outputs = outputs
        panel._task_confirm_dialog, panel._task_overlap_dialog = confirm, overlap
        return panel

    def dialog(self, *panels):
        # El __init__ de verdad: ahi se conecta la señal del hilo.
        dialog = self.v000.CreateV000TabsDialog([])
        # Con una conexion directa nada de lo que sigue terminaria: mejor fallar ya.
        self.assertEqual({kind for _slot, kind in dialog.__dict__.get("_slots", ())} - {QUEUED},
                         set())
        dialog.panels = list(panels)
        button = dialog.create_all_btn = types.SimpleNamespace(on=True, text="")
        button.setEnabled = lambda on: setattr(button, "on", on)
        button.setText = lambda text: setattr(button, "text", text)
        dialog.cancel_btn = types.SimpleNamespace(setEnabled=lambda on: None)
        return dialog

    def pump(self, dialog, limit=5):
        """Procesa eventos hasta que el click termina."""
        end = time.monotonic() + limit
        while dialog.__dict__.get("_run") and time.monotonic() < end:
            self.step()
        self.assertFalse(dialog.__dict__.get("_run"), "el click no termino")

    def step(self):
        if QueuedSignal.queue:
            _ms, call, args = QueuedSignal.queue.pop(0)
            call(*args)
        else:
            time.sleep(0.002)

    def create(self, *panels):
        dialog = self.dialog(*panels)
        dialog._create_all_tabs()
        self.pump(dialog)
        return dialog

    def project(self):
        data = project_data()
        self.open_projects.append(data)
        return data

    def files(self):
        return sorted(p.relative_to(self.root).as_posix()
                      for p in self.root.rglob("*") if p.is_file())


def placed(seq):
    return {t.name(): [(i.name(), i.times, i.on, i.clip.frames) for i in t.items()]
            for t in seq.tracks if t.items()}


def bins(item):
    if isinstance(item, Bin):
        return {item.name(): [bins(child) for child in item.items()]}
    return item.name(), item.color


class ResultTest(Base):
    """Igual en la version de antes y en la de ahora."""

    def test_un_undo_por_proyecto_sin_mezclarlos(self):
        one, two = self.project(), self.project()
        a, b = Sequence(one, "s1"), Sequence(two, "s2")
        dialog = self.create(self.panel(a, "A_010", TRACKS), self.panel(b, "B_010", ["comp"]),
                             self.panel(a, "A_020", ["comp"], at=50))
        self.assertEqual(one["undo"], [["Create v000"]])
        self.assertEqual(two["undo"], [["Create v000"]])
        self.assertEqual((self.warnings, dialog.closed), ([], 1))
        self.assertEqual(placed(a), {
            "_cleanup_": [("A_010", (0, 4), False, 5)],
            "_roto_": [("A_010", (0, 4), False, 5)],
            "_comp_": [("A_010", (0, 4), False, 5), ("A_020", (50, 54), False, 5)]})
        self.assertEqual(placed(b), {"_comp_": [("B_010", (0, 4), False, 5)]})
        self.assertEqual(str(bins(one["bin"])).count("(138, 138, 138)"), 4)
        self.assertEqual(len(self.files()), 25)
        self.assertEqual(self.files()[0], "A_010/Cleanup/4_publish/A_010_cleanup_v000/"
                                          "A_010_cleanup_v000_1001.exr")

    def test_una_task_falla_y_las_otras_entran(self):
        seq = Sequence(self.project(), "s1")
        self.fail_for = ["_roto_"]
        dialog = self.create(self.panel(seq, "A_010", TRACKS))
        self.assertEqual(self.warnings, ["oiiotool failed: disk full"])
        self.assertEqual(sorted(placed(seq)), ["_cleanup_", "_comp_"])
        self.assertEqual(dialog.closed, 1)

    def test_el_error_de_una_sale_antes_que_la_pregunta_de_la_siguiente(self):
        seq = Sequence(self.project(), "s1")
        self.create(self.panel(seq, "A_010", ["cleanup"]))
        seq.tracks[:] = [Track("aPlate")]
        self.fail_for = ["_roto_"]
        self.create(self.panel(seq, "A_010", ["roto", "cleanup"]))
        self.assertEqual(self.questions, [("existe", "A_010", "cleanup", 1)])

    def test_la_v000_que_ya_existe(self):
        seq = Sequence(self.project(), "s1")
        self.create(self.panel(seq, "A_010", ["comp"], frames=8))
        self.answer = False
        seq.tracks[:] = [Track("aPlate")]
        dialog = self.create(self.panel(seq, "A_010", ["comp"]))
        self.assertEqual((len(self.files()), dialog.closed), (8, 0))
        self.assertEqual(self.warnings, ["No se creó ninguna v000."])
        self.answer = True
        self.create(self.panel(seq, "A_010", ["comp"]))
        self.assertEqual(len(self.files()), 5)
        self.assertEqual(placed(seq), {"_comp_": [("A_010", (0, 4), False, 5)]})

    def test_las_opciones_cuando_hay_clips(self):
        for self.choice, names, in_bin in (
                ("exrs_only", ["viejo"], 0), ("bin_only", ["viejo"], 1),
                ("replace_timeline", ["A_010"], 1), (None, ["viejo"], 0)):
            data = self.project()
            seq = Sequence(data, "s1")
            self.new_root()
            track = Track("_comp_")
            track._items.append(Item(track, types.SimpleNamespace(frames=1), "viejo", 2, 9))
            seq.tracks.append(track)
            self.create(self.panel(seq, "A_010", ["comp"]))
            self.assertEqual([i.name() for i in track.items()], names, self.choice)
            self.assertEqual(str(bins(data["bin"])).count("(138,"), in_bin, self.choice)
            self.assertEqual(len(self.files()), 5 if self.choice else 0)

    def test_sin_tasks(self):
        self.create(self.panel(Sequence(self.project(), "s1"), "A_010", []))
        self.assertTrue(self.warnings[0].startswith("No hay tasks seleccionadas"))


@unittest.skipIf(os.environ.get("CREATE_V000_SCRIPT"), "sólo la version de ahora")
class ThreadTest(Base):
    def start(self, *panels):
        """Click con oiiotool frenado en la primera task."""
        self.hold = threading.Event()
        self.addCleanup(self.hold.set)
        dialog = self.dialog(*panels)
        dialog._create_all_tabs()
        while not self.runs:
            time.sleep(0.002)
        return dialog

    def finish(self, dialog):
        self.hold.set()
        self.pump(dialog)

    def test_el_aviso_del_hilo_llega_al_principal(self):
        """Con una conexion directa, hiero y los carteles correrian en el hilo."""
        dialog = self.dialog()
        where = []
        for index, (slot, kind) in enumerate(dialog._slots):
            dialog._slots[index] = (lambda _r: where.append(threading.get_ident()), kind)
        thread = threading.Thread(target=dialog.files_created.emit, args=(None,))
        thread.start()
        thread.join(5)
        self.assertEqual(where, [])
        self.step()
        self.assertEqual(where, [MAIN])

    def test_el_disco_en_otro_hilo_y_el_recolector_en_pausa(self):
        seq = Sequence(self.project(), "s1")
        dialog = self.start(self.panel(seq, "A_010", ["comp", "roto"]))
        self.assertFalse(gc.isenabled())
        self.assertEqual((dialog.create_all_btn.on, dialog.create_all_btn.text),
                         (False, "Creating..."))
        self.assertEqual(placed(seq), {})
        self.finish(dialog)
        self.assertNotIn(MAIN, self.disk_threads)
        self.assertTrue(gc.isenabled())
        self.assertEqual((dialog.create_all_btn.on, dialog.create_all_btn.text),
                         (True, "Create v000 (1 shots)"))
        self.assertEqual([calls for calls in self.listeners.values() if calls], [])

    def test_nada_entra_hasta_que_estan_todos_los_exr(self):
        data = self.project()
        seq = Sequence(data, "s1")
        dialog = self.dialog(self.panel(seq, "A_010", TRACKS))
        dialog._create_all_tabs()
        end = time.monotonic() + 5
        while dialog._run and time.monotonic() < end:
            if len(self.runs) < 3:
                self.assertEqual((data["undo"], len(seq.tracks)), ([], 1))
            self.step()
        self.assertEqual(len(data["undo"]), 1)

    def test_segundo_click_y_cerrar_mientras_corre(self):
        seq = Sequence(self.project(), "s1")
        panel = self.panel(seq, "A_010", ["comp"])
        dialog = self.start(panel)
        dialog._create_all_tabs()
        dialog.reject()
        ignored = []
        dialog.closeEvent(types.SimpleNamespace(spontaneous=lambda: True,
                                                ignore=lambda: ignored.append(1)))
        self.assertEqual((dialog.closed, ignored), (0, [1]))
        # Nuke Studio al salir: no se le frena el cierre.
        dialog.closeEvent(types.SimpleNamespace(spontaneous=lambda: False,
                                                ignore=lambda: ignored.append(2)))
        self.assertEqual(ignored, [1])
        self.finish(dialog)
        self.assertEqual((len(self.runs), dialog.closed), (1, 1))
        dialog.reject()
        self.assertEqual(dialog.closed, 2)

    def test_vale_lo_elegido_en_el_click(self):
        seq = Sequence(self.project(), "s1")
        panel = self.panel(seq, "A_010", ["comp", "roto"])
        dialog = self.start(panel)
        panel.tasks[:] = ["cleanup"]
        panel.create_folders_chk.isChecked = lambda: False
        self.finish(dialog)
        self.assertEqual(sorted(placed(seq)), ["_comp_", "_roto_"])
        self.assertTrue((self.root / "A_010/Roto/0_assets").is_dir())

    def test_proyecto_o_timeline_cerrado_mientras_corre(self):
        for close in ("proyecto", "timeline"):
            self.warnings.clear()
            self.runs.clear()
            self.new_root()
            other, data = self.project(), self.project()
            seq = Sequence(data, "s1")
            dialog = self.start(self.panel(seq, "A_010", ["comp", "roto"]))
            if close == "proyecto":
                self.open_projects.remove(data)
            else:
                data["sequences"].clear()
            self.finish(dialog)
            self.assertEqual((other["undo"], data["undo"], placed(seq)), ([], [], {}), close)
            self.assertEqual(len(self.runs), 1, "no sigue con las tasks que faltan")
            self.assertEqual(self.warnings[0].count("was closed"), 2)

    def test_clip_nuevo_en_el_lugar(self):
        self.choice = "replace_timeline"
        for old in (False, True):
            self.warnings.clear()
            self.runs.clear()
            self.new_root()
            seq = Sequence(self.project(), "s1")
            track = Track("_comp_")
            seq.tracks.append(track)
            add = lambda name: track._items.append(Item(track, None, name, 1, 3))
            if old:
                add("viejo")
            dialog = self.start(self.panel(seq, "A_010", ["comp"]))
            add("nuevo")
            self.finish(dialog)
            self.assertIn("nuevo", [item.name() for item in track.items()])
            self.assertEqual("viejo" in [i.name() for i in track.items()], old)
            self.assertIn("nuevo", self.warnings[0])

    def test_espera_a_que_nuke_este_libre(self):
        data = self.project()
        seq = Sequence(data, "s1")
        dialog = self.start(self.panel(seq, "A_010", ["comp"]))
        self.modal = object()
        self.hold.set()
        for _ in range(100):
            self.step()
        self.assertEqual((data["undo"], self.warnings), ([], []))
        # El cartel de guardar se cierra y el proyecto todavia no: sigue esperando.
        self.listeners["kBeforeProjectClose"][0](None)
        self.modal = None
        for _ in range(100):
            self.step()
        self.assertEqual(data["undo"], [])
        # No se cerro: la persona cancelo.
        with mock.patch.object(self.v000, "_CLOSE_WAIT_S", 0):
            self.pump(dialog)
        self.assertEqual(len(data["undo"]), 1)

    def test_al_salir_de_nuke_se_corta_y_no_queda_nada_a_medias(self):
        data = self.project()
        dialog = self.start(self.panel(Sequence(data, "s1"), "A_010", ["comp", "roto"]))
        threading.Timer(0.1, self.hold.set).start()
        thread = dialog._run["thread"]
        self.listeners["kShutdown"][0](None)
        self.assertFalse(thread.is_alive())
        self.assertEqual(self.files(), [])
        for _ in range(50):
            self.step()
        self.assertEqual((len(self.runs), data["undo"], self.warnings), (1, [], []))
        self.assertTrue(gc.isenabled())

    def test_sin_permiso_avisa_y_sigue(self):
        seq = Sequence(self.project(), "s1")
        real = Path.mkdir

        def mkdir(path, *args, **kwargs):
            if path.name.endswith("_comp_v000"):
                raise PermissionError("sin permiso")
            return real(path, *args, **kwargs)

        with mock.patch.object(Path, "mkdir", mkdir):
            self.create(self.panel(seq, "A_010", ["comp", "roto"]))
        self.assertEqual(self.warnings, ["Failed to create the v000 files: sin permiso"])
        self.assertEqual(sorted(placed(seq)), ["_roto_"])
        self.assertTrue(gc.isenabled())

    def test_el_recolector_espera_tambien_al_hilo_de_otra_tool(self):
        pause = self.v000.pause_gc
        seq = Sequence(self.project(), "s1")
        for first in ("push", "v000"):
            self.new_root()
            self.runs.clear()
            seq.tracks[:] = [Track("aPlate")]
            if first == "push":
                end_push = pause()
            dialog = self.start(self.panel(seq, "A_010", ["comp"]))
            if first == "push":
                end_push()
                self.assertFalse(gc.isenabled())
                self.finish(dialog)
            else:
                end_push = pause()
                self.finish(dialog)
                self.assertFalse(gc.isenabled())
                end_push()
            self.assertTrue(gc.isenabled())

    def test_dos_shots_del_mismo_click_que_se_pisan(self):
        self.choice = "replace_timeline"
        seq = Sequence(self.project(), "s1")
        track = Track("_comp_")
        seq.tracks.append(track)
        track._items.append(Item(track, None, "viejo", 0, 9))
        self.create(self.panel(seq, "A_010", ["comp"]), self.panel(seq, "A_020", ["comp"], at=3))
        self.assertEqual([item.name() for item in track.items()], ["A_010"])
        self.assertIn("There are other clips on _comp_ in that range", self.warnings[0])

    def test_un_error_deja_la_ventana_usable(self):
        seq = Sequence(self.project(), "s1")
        panel = self.panel(seq, "A_010", ["comp"])
        panel._preflight = mock.Mock(side_effect=RuntimeError("x"))
        dialog = self.dialog(panel)
        with self.assertRaises(RuntimeError):
            dialog._create_all_tabs()
        self.assertEqual((dialog._run, dialog.create_all_btn.on), (None, True))

    def test_un_listado_y_ninguna_consulta_por_cuadro(self):
        seq = Sequence(self.project(), "s1")
        scans, asked = [], []
        scandir, exists = os.scandir, Path.exists
        with mock.patch.object(os, "scandir", lambda p: scans.append(p) or scandir(p)), \
                mock.patch.object(Path, "exists", lambda p: asked.append(p) or exists(p)):
            self.create(self.panel(seq, "A_010", ["comp"], frames=200))
        self.assertEqual(len(self.files()), 200)
        self.assertLessEqual(len([p for p in scans if str(p).endswith("_v000")]), 3)
        self.assertLess(len([p for p in asked if p.suffix == ".exr"]), 3)


def same_date(data):
    return re.sub(rb"(capDate\0string\0....)\d{4}(:\d\d){2} \d\d(:\d\d){2}", rb"\1", data)


@unittest.skipIf(os.environ.get("CREATE_V000_SCRIPT"), "sólo la version de ahora")
@unittest.skipUnless(OIIOTOOL.exists(), "sin oiiotool")
class ExrTest(Base):
    def oiiotool(self, cmd, **kwargs):
        self.runs.append(cmd)
        return REAL_RUN(cmd, **kwargs)

    def check(self, shots, size, runs):
        seq = Sequence(self.project(), "s1")
        self.create(*[self.panel(seq, shot, TRACKS, frames=3, at=at * 10, size=size)
                      for at, shot in enumerate(shots)])
        self.assertEqual((self.warnings, len(self.runs)), ([], runs))
        tool = self.v000._oiio_tool_path()
        firsts = [p for p in self.root.rglob("*_1001.exr")]
        self.assertEqual(len(firsts), 3 * len(shots))
        for first in firsts:
            made = first.read_bytes()
            for frame in (1002, 1003):
                other = Path(str(first).replace("_1001.exr", "_%d.exr" % frame))
                self.assertEqual(other.read_bytes(), made)
            # La referencia: oiiotool otra vez en esa ruta. Sin el archivo: si ya existe,
            # oiiotool anota la ruta con otras barras.
            first.rename(first.with_suffix(".antes"))
            self.assertIsNone(self.v000._run_oiiotool(tool, first, *size))
            self.assertIn(b"capDate", made)
            self.assertEqual(same_date(made), same_date(first.read_bytes()), first)

    def test_los_mismos_bytes_que_oiiotool(self):
        self.check(["A_010", "PROJA_020_0105_LARGO"], (700, 600), 6)

    def test_una_ruta_con_espacios(self):
        self.root = self.root / "con espacios"
        self.check(["A_010"], (64, 64), 3)


@unittest.skipIf(os.environ.get("CREATE_V000_SCRIPT"), "sólo la version de ahora")
class DiskTest(Base):
    """Una creacion sola, sin la ventana."""

    def setUp(self):
        super().setUp()
        seq = Sequence(self.project(), "s1")
        self.params = self.panel(seq, "A_010", ["comp"])._build_outputs()[0][0]
        self.out = Path(self.params["output_dir"])
        self.v000._RENAME_LIMIT_S, self.v000._RENAME_RETRY_S = 0.05, 0.005

    def run_it(self, replace=True, stop=None):
        return self.v000._create_black_exr_sequence(self.params, replace=replace, stop=stop)

    def old(self):
        """Una v000 anterior, mas larga y con un archivo ajeno."""
        self.out.mkdir(parents=True)
        for name in ["A_010_comp_v000_%d.exr" % f for f in range(1001, 1009)] + ["nota.txt"]:
            (self.out / name).write_bytes(b"vieja")
        return self.tree()

    def tree(self):
        return {name: (self.root / name).read_bytes() for name in self.files()}

    def siblings(self):
        return sorted(path.name for path in self.out.parent.iterdir())

    def failing_open(self, at, error=OSError("disk full")):
        """El cuadro `at` se corta a la mitad de la escritura."""
        real = open

        def fake(path, mode="r", *args, **kwargs):
            target = real(path, mode, *args, **kwargs)
            if not str(path).endswith("_%d.exr" % at) or "x" not in mode:
                return target
            target.write(b"cor")

            class Cut:
                __enter__ = lambda cut: cut
                __exit__ = lambda cut, *_exc: target.close()

                def write(cut, _data):
                    raise error
            return Cut()

        return mock.patch.object(self.v000, "open", fake, create=True)

    def test_reemplaza_y_no_deja_la_vieja(self):
        self.old()
        self.assertEqual(self.run_it()[:2], (True, "created"))
        self.assertEqual((len(self.files()), self.siblings()), (5, [self.out.name]))

    def test_sin_permiso_de_reemplazar_no_toca_nada(self):
        before = self.old()
        self.assertEqual(self.run_it(replace=False)[:2], (False, "exists"))
        self.assertEqual((self.tree(), self.runs), (before, []))

    def test_la_vieja_sigue_entera_hasta_que_la_nueva_esta_completa(self):
        before = self.old()
        seen = []
        real = self.v000._v000_remove_existing

        def remove(path, *args):
            seen.append((path.name, len(list(path.iterdir())), len(list(self.out.iterdir()))))
            return real(path, *args)

        with mock.patch.object(self.v000, "_v000_remove_existing", remove):
            self.run_it()
        self.assertEqual(seen, [(".A_010_comp_replaced1", len(before), 5)])

    def test_con_un_archivo_abierto_avisa_y_no_toca_nada(self):
        before = self.old()
        with mock.patch.object(os, "rename", side_effect=PermissionError("en uso")) as rename:
            result = self.run_it()
        self.assertGreater(rename.call_count, 1)
        self.assertEqual(result[:2], (False, "error"))
        self.assertIn("in use, nothing was deleted", result[2])
        self.assertEqual((self.tree(), self.runs), (before, []))

    def test_insiste_hasta_que_sueltan_el_cuadro_o_se_cierra_nuke(self):
        self.old()
        self.v000._RENAME_LIMIT_S = 10
        real, calls = os.rename, []

        def busy(source, target):
            calls.append(1)
            if len(calls) < 6:
                raise PermissionError("en uso")
            real(source, target)

        with mock.patch.object(os, "rename", busy):
            self.assertEqual(self.run_it()[:2], (True, "created"))
        before, stop = self.tree(), threading.Event()
        stop.set()
        with mock.patch.object(os, "rename", side_effect=PermissionError("en uso")) as rename:
            self.assertIn("in use", self.run_it(stop=stop)[2])
        self.assertEqual((rename.call_count, self.tree()), (1, before))

    @unittest.skipUnless(sys.platform.startswith("win"), "Windows")
    def test_con_un_archivo_abierto_de_verdad(self):
        before = self.old()
        with open(str(self.out / "A_010_comp_v000_1004.exr"), "rb"):
            self.assertIn("in use", self.run_it()[2])
        self.assertEqual(self.tree(), before)

    def test_si_la_nueva_falla_vuelve_la_vieja(self):
        before = self.old()
        stop = threading.Event()
        stop.set()
        self.fail_for = ["_comp_"]
        self.assertIn("oiiotool failed", self.run_it()[2])
        self.assertEqual((self.tree(), self.siblings()), (before, [self.out.name]))
        self.fail_for = ()
        with self.failing_open(1003):
            self.assertIn("disk full", self.run_it()[2])
        self.assertEqual((self.tree(), self.siblings()), (before, [self.out.name]))
        self.assertIn("closing", self.run_it(stop=stop)[2])
        self.assertEqual((self.tree(), self.siblings()), (before, [self.out.name]))
        with mock.patch.object(Path, "mkdir", side_effect=PermissionError("sin permiso")):
            self.assertIn("sin permiso", self.run_it()[2])
        self.assertEqual((self.tree(), self.siblings()), (before, [self.out.name]))

    def test_disco_lleno_borra_solo_lo_suyo(self):
        self.out.mkdir(parents=True)
        (self.out / "otra_cosa.exr").write_bytes(b"ajeno")
        with self.failing_open(1003):
            self.assertIn("disk full", self.run_it()[2])
        self.assertEqual([path.name for path in self.out.iterdir()], ["otra_cosa.exr"])

    def test_un_cuadro_que_aparece_mientras_tanto_no_se_pisa_ni_se_borra(self):
        before = self.old()
        alien = self.out / "A_010_comp_v000_1003.exr"
        real = self.oiiotool

        def run(cmd, **kwargs):
            alien.write_bytes(b"ajeno")
            return real(cmd, **kwargs)

        with mock.patch.object(self.v000.subprocess, "run", run):
            result = self.run_it()
        self.assertFalse(result[0])
        self.assertEqual([path.name for path in self.out.iterdir()], [alien.name])
        self.assertEqual(alien.read_bytes(), b"ajeno")
        # La vieja no puede volver a su nombre: queda entera al lado y se dice donde.
        aside = self.out.with_name(".A_010_comp_replaced1")
        self.assertIn(str(aside), result[2])
        self.assertEqual(len(list(aside.iterdir())), len(before))

    def test_falta_un_cuadro_al_final(self):
        real, calls = self.v000._output_exr_status, []

        def status(params):
            calls.append(1)
            found, other = real(params)
            return (found[:-1] if len(calls) == 2 else found), other

        with mock.patch.object(self.v000, "_output_exr_status", status):
            result = self.run_it()
        self.assertFalse(result[0])
        self.assertIn("Expected 5 EXR files, missing 1", result[2])
        self.assertEqual(self.files(), [])

    def test_se_corta_entre_cuadros(self):
        stop = threading.Event()
        real, opened = open, []

        def fake(path, mode="r", *args, **kwargs):
            if "x" in mode:
                opened.append(str(path)[-8:-4])
                if opened[-1] == "1003":
                    stop.set()
            return real(path, mode, *args, **kwargs)

        with mock.patch.object(self.v000, "open", fake, create=True):
            result = self.run_it(stop=stop)
        self.assertEqual(opened, ["1002", "1003"])
        self.assertEqual(result, (False, "error", "Nuke Studio is closing."))
        self.assertEqual(self.files(), [])

    def test_el_disco_falla_justo_despues_de_apartar(self):
        """Una vez, al mirar si hay carpeta; o siempre, tambien al devolver la vieja."""
        before = self.old()
        real = Path.exists
        for times in (1, 99):
            failures = []

            def exists(path):
                if path == self.out and not real(path) and len(failures) < times:
                    failures.append(1)
                    raise PermissionError("WinError 5")
                return real(path)

            with mock.patch.object(Path, "exists", exists):
                result = self.run_it()
            self.assertTrue(failures)
            self.assertEqual(result[:2], (False, "error"))
            self.assertIn("WinError 5", result[2])
            self.assertEqual((self.tree(), self.siblings()), (before, [self.out.name]))

    def test_una_apartada_de_antes_queda_intacta(self):
        self.old()
        aside = self.out.with_name(".A_010_comp_replaced1")
        aside.mkdir()
        (aside / "de_antes.exr").write_bytes(b"otra")
        self.assertEqual(self.run_it()[:2], (True, "created"))
        self.assertEqual(self.siblings(), [aside.name, self.out.name])
        self.assertEqual([path.name for path in aside.iterdir()], ["de_antes.exr"])

    def test_un_primer_cuadro_que_aparece_no_se_pisa_ni_se_borra(self):
        first = self.out / "A_010_comp_v000_1001.exr"
        first.parent.mkdir(parents=True)
        first.write_bytes(b"ajeno")
        # El listado del principio no lo vio todavia.
        with mock.patch.object(self.v000, "_output_exr_status", lambda _params: ([], [])):
            result = self.run_it()
        self.assertEqual(result[:2], (False, "error"))
        self.assertIn("already contains EXR files", result[2])
        self.assertEqual((self.runs, first.read_bytes()), ([], b"ajeno"))

    def test_si_la_vieja_no_se_borra_la_nueva_entra_y_avisa(self):
        self.old()
        with mock.patch.object(self.v000.shutil, "rmtree"):
            self.create(self.panel(Sequence(self.project(), "s2"), "A_010", ["comp"]))
        self.assertIn(".A_010_comp_replaced1", self.warnings[0])
        self.assertEqual((len(self.warnings), len(list(self.out.iterdir()))), (1, 5))
        self.assertEqual(len(self.open_projects[-1]["undo"]), 1)

    def test_las_guardas_corren_antes_de_apartar_y_antes_de_borrar(self):
        before = self.old()
        guard, asked = self.v000._v000_replace_guard_error, []

        def spy(path, *args):
            asked.append(Path(path).name)
            return guard(path, *args)

        with mock.patch.object(self.v000, "_v000_replace_guard_error", spy):
            self.run_it()
        self.assertEqual(asked, [self.out.name, ".A_010_comp_replaced1"])
        name = self.out.name
        self.assertIsNone(guard(self.out.with_name(".x"), self.params["shot_root"], name, ".x"))
        self.assertIn("unexpected folder name",
                      guard(self.out.with_name(".y"), self.params["shot_root"], name, ".x"))
        self.params["shot_root"] = str(self.root / "otro")
        tree = self.tree()
        self.assertIn("Replace blocked", self.run_it()[2])
        self.assertEqual(self.tree(), tree)
        self.assertNotEqual(tree, before)

    def test_si_las_guardas_frenan_el_borrado_la_vieja_queda_entera(self):
        before = self.old()
        answers = iter([None, "raro"])
        with mock.patch.object(self.v000, "_v000_replace_guard_error",
                               lambda *_args: next(answers)):
            result = self.run_it()
        self.assertEqual(result[:2], (True, "leftover"))
        self.assertIn("Replace blocked, nothing was deleted (raro)", result[2])
        aside = self.out.with_name(".A_010_comp_replaced1")
        self.assertEqual(len(list(aside.iterdir())), len(before))

    def test_ningun_escaneo_toma_la_apartada_por_una_version(self):
        from LGA_NKS_Shared import LGA_NKS_CG_Versions, LGA_NKS_TripleCheck_Core, LGA_NKS_VersionScan
        self.old()
        for version_name in ("A_010_comp_v000", "PROJA_020_010_VEN_cg_v000"):
            aside = ".%s_replaced1" % version_name[:-5]
            self.assertIsNone(re.search(r"[_.\- ]?v\d", aside, re.IGNORECASE))
            self.assertIsNone(LGA_NKS_CG_Versions.clave_de_version(aside))
            self.assertIsNone(LGA_NKS_TripleCheck_Core._RE_FOLDER_VERSION.search(aside))
            self.assertIsNone(LGA_NKS_VersionScan._TAIL_RE.match(aside[len(".A_010_"):]))
        made = self.v000._v000_set_aside(self.out, self.params["shot_root"], self.out.name)
        self.assertEqual(made, (self.out.with_name(".A_010_comp_replaced1"), None))


if __name__ == "__main__":
    unittest.main()
