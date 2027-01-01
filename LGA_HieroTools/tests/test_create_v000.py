"""
Create v000 sin Nuke: el modulo real sobre hiero y Qt falsos.

Lo que tiene que seguir siendo cierto:
  - todas las tasks de un proyecto van en un solo undo, y dos proyectos no se mezclan;
  - que se crea, que se pregunta y que se avisa en cada caso.

CREATE_V000_SCRIPT corre las pruebas de resultado sobre otra version del script.
"""

import contextlib
import gc
import logging
import logging.handlers
import os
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


class Any:
    def __init__(self, *_a, **_k):
        pass

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        return lambda *a, **k: None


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


class QueuedSignal:
    """Entrega en el hilo principal, cuando la prueba procesa eventos."""

    queue = []

    def __init__(self, *_types):
        pass

    def __get__(self, owner, _type):
        owner_slots = owner.__dict__.setdefault("_slots", [])
        return types.SimpleNamespace(
            connect=lambda slot, _kind=None: owner_slots.append(slot),
            emit=lambda *args: [self.queue.append((0, slot, args)) for slot in list(owner_slots)])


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
        QDialog=Dialog, QWidget=Any, QTabBar=Any,
        QApplication=types.SimpleNamespace(
            activeModalWidget=lambda: test.modal, activePopupWidget=lambda: None,
            mouseButtons=lambda: 0))
    qt_core = types.SimpleNamespace(
        Signal=QueuedSignal, Slot=lambda *_t: lambda call: call,
        Qt=types.SimpleNamespace(QueuedConnection=2),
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
        self.root = Path(tempfile.mkdtemp(prefix="lga_test_v000_")) / "VFX-TST" / "SEQ"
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
        dialog = self.v000.CreateV000TabsDialog.__new__(self.v000.CreateV000TabsDialog)
        dialog.panels, dialog._run = list(panels), None
        button = dialog.create_all_btn = types.SimpleNamespace(on=True, text="")
        button.setEnabled = lambda on: setattr(button, "on", on)
        button.setText = lambda text: setattr(button, "text", text)
        dialog.cancel_btn = types.SimpleNamespace(setEnabled=lambda on: None)
        if hasattr(type(dialog), "_on_files_created"):
            dialog.files_created.connect(dialog._on_files_created, 2)
        return dialog

    def pump(self, dialog, limit=10):
        """Procesa eventos hasta que el click termina."""
        end = time.monotonic() + limit
        while getattr(dialog, "_run", None) and time.monotonic() < end:
            self.step()
        self.assertFalse(getattr(dialog, "_run", None), "el click no termino")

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
            self.root = Path(tempfile.mkdtemp(prefix="lga_test_v000_")) / "VFX-TST" / "SEQ"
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


if __name__ == "__main__":
    unittest.main()
