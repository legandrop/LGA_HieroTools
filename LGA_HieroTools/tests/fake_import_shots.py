"""
Bulk Import sin Nuke: las clases reales de LGA_import_shots sobre un Qt y un
timeline falsos, con checkbox, combos, pestañas y señales que funcionan.

Lo usa test_import_shots_bulk.py. run_scenarios(ruta) corre los escenarios sobre
el LGA_import_shots.py que se le pase y devuelve lo que se ve y lo que se
importa, para comparar versiones.
"""

import ast
import copy
import functools
import importlib.util
import os
import re
import sys
import threading
import time
import traceback
import types
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PANEL = ROOT / "LGA_NKS_Edit_Panel_py"
IMPORT_PATH = PANEL / "LGA_import_shots.py"
sys.path.insert(0, str(ROOT))


# ── Qt ──────────────────────────────────────────────────────────────────────

class Signal:
    def __init__(self, *_types):
        self.slots = []

    def __set_name__(self, owner, name):
        self.name = "_signal_" + name

    def __get__(self, obj, owner=None):
        # Como en Qt: declarada en la clase, propia de cada objeto.
        return self if obj is None else obj.__dict__.setdefault(self.name, Signal())

    def connect(self, slot):
        self.slots.append(slot)

    def emit(self, *args):
        for slot in list(self.slots):
            code = getattr(slot, "__func__", slot).__code__
            limit = code.co_argcount - (1 if hasattr(slot, "__self__") else 0)
            slot(*(args if code.co_flags & 4 else args[:limit]))


class Any:
    """Acepta cualquier llamada publica. Un atributo privado que falta, falta."""

    def __init__(self, *_args, **_kwargs):
        pass

    def __getattr__(self, name):
        if name.startswith("_") or name.startswith("fake_"):
            raise AttributeError(name)
        return lambda *a, **k: Any()


class Widget(Any):
    def __init__(self, *args, **_kwargs):
        self.fake_props, self.fake_text, self.fake_on = {}, "", True
        self.fake_tip, self.fake_style, self.fake_blocked = "", "", False
        if args and isinstance(args[0], str):
            self.fake_text = args[0]

    def setProperty(self, name, value):
        self.fake_props[name] = value

    def property(self, name):
        return self.fake_props.get(name)

    def setText(self, text):
        self.fake_text = text

    def text(self):
        return self.fake_text

    def setEnabled(self, on):
        self.fake_on = bool(on)

    def isEnabled(self):
        return self.fake_on

    def setStyleSheet(self, style):
        self.fake_style = style

    def blockSignals(self, on):
        self.fake_blocked = on


class EnumMeta(type):
    """Las clases que nadie describio: QHeaderView.Fixed y los demas valen 0."""

    def __getattr__(cls, name):
        if name.startswith("_"):
            raise AttributeError(name)
        return 0


class Dialog(Widget):
    def layout(self):
        return getattr(self, "fake_layout", None)

    def accept(self):
        self.fake_accepted = True


class Button(Widget):
    clicked = Signal()


class CheckBox(Widget):
    stateChanged = Signal()
    clicked = Signal()

    def __init__(self):
        super().__init__()
        self.fake_checked = False

    def isChecked(self):
        return self.fake_checked

    def setChecked(self, on):
        assert isinstance(on, bool)
        if on != self.fake_checked:
            self.fake_checked = on
            self.stateChanged.emit(2 if on else 0)


class Size(tuple):
    def __new__(cls, width, height):
        return tuple.__new__(cls, (width, height))

    def width(self):
        return self[0]

    def height(self):
        return self[1]


class Combo(Widget):
    currentIndexChanged = Signal()

    def __init__(self, _parent=None):
        super().__init__()
        self.fake_items, self.fake_index = [], -1
        self.fake_policy = self.fake_fixed = self.fake_size = self.fake_hint = None

    # Lo que hace Qt con el tamano (qcombobox.cpp, qstyleditemdelegate.cpp).
    AdjustToContents = "contents"

    def setSizeAdjustPolicy(self, policy):
        self.fake_policy = policy

    def setStyleSheet(self, style):
        super().setStyleSheet(style)
        self.fake_hint = None

    def sizeHint(self):
        # Guardado hasta que cambia la hoja: las opciones solas no lo renuevan.
        if self.fake_hint is None:
            self.fake_hint = Size(7 * max(len(t) for t, _d in self.fake_items), 19)
        return self.fake_hint

    def setFixedSize(self, size):
        self.fake_fixed = self.fake_size = size

    def fake_table_layout(self, cell):
        """La tabla se acomoda: le da al combo el tamano de la celda."""
        self.fake_size = self.fake_fixed or cell

    def fake_adjust_timer(self):
        """El timer de 20 ms, que solo con AdjustToContents llama a adjustSize()."""
        if self.fake_policy == self.AdjustToContents:
            self.fake_size = self.fake_fixed or self.sizeHint()

    def clear(self):
        self.fake_items, self.fake_index = [], -1

    def addItem(self, text, data):
        self.fake_items.append((text, data))
        self.fake_index = max(self.fake_index, 0)

    def currentData(self, _role):
        return self.fake_items[self.fake_index][1] if self.fake_index >= 0 else None

    def setCurrentIndex(self, index):
        if index != self.fake_index:
            self.fake_index = index
            if not self.fake_blocked:
                self.currentIndexChanged.emit(index)


class TabBar(Widget):
    currentChanged = Signal()

    def __init__(self):
        super().__init__()
        self.fake_tabs, self.fake_index = [], -1

    def addTab(self, text):
        self.fake_tabs.append(text)
        if self.fake_index < 0:
            self.setCurrentIndex(0)

    def count(self):
        return len(self.fake_tabs)

    def currentIndex(self):
        return self.fake_index

    def setCurrentIndex(self, index):
        if index != self.fake_index:
            self.fake_index = index
            if not self.fake_blocked:
                self.currentChanged.emit(index)


class Fake:
    """Un proceso: el modulo cargado, su timeline y todo lo que paso."""

    def __init__(self, path=IMPORT_PATH):
        self.events = []      # en orden: tablas creadas, fuentes, paginas mostradas
        self.messages = []    # carteles
        self.imported = []    # lo que llego al timeline y al bin
        self.timers = []
        self.seq = Sequence()
        self.ns = self._load(path)

    def pump(self):
        while self.timers:
            self.timers.pop(0)()

    def _load(self, path):
        fake = self

        class Table(Widget):
            cellClicked = Signal()

            def __init__(self, *_args):
                super().__init__()
                fake.events.append(("table", None))
                self.fake_cells, self.fake_columns, self.fake_widths = {}, 0, {}

            def clear(self):
                fake.events.append(("clear", self))
                self.fake_cells.clear()

            def setColumnCount(self, count):
                self.fake_columns = count

            def columnCount(self):
                return self.fake_columns

            def setCellWidget(self, row, col, widget):
                self.fake_cells[row, col] = widget

            def resizeColumnToContents(self, col):
                self.fake_widths[col] = max([
                    w.sizeHint().width() for (_r, c), w in self.fake_cells.items()
                    if c == col and isinstance(w, Combo)], default=0)

        class Plain(Widget):
            def setLayout(self, layout):
                del layout.fake_parent.fake_layout
                self.fake_layout, layout.fake_parent = layout, self

        class Stack(Widget):
            def __init__(self):
                super().__init__()
                self.fake_pages, self.fake_index = [], -1

            def addWidget(self, page):
                self.fake_pages.append(page)
                self.fake_index = max(self.fake_index, 0)

            def currentIndex(self):
                return self.fake_index

            def setCurrentIndex(self, index):
                self.fake_index = index
                page = self.fake_pages[index]
                fake.events.append(("page", (index, hasattr(page, "fake_layout"))))

        class Layout(Any):
            def __init__(self, parent=None):
                self.fake_children = []
                # Como Qt: con uno ya puesto, el segundo no entra.
                if parent is not None and not hasattr(parent, "fake_layout"):
                    parent.fake_layout, self.fake_parent = self, parent

            def addWidget(self, widget, *stretch):
                self.fake_children.append((widget, list(stretch)))

        class Names:
            """Color.X, Style.X...: el nombre como valor."""

            def __init__(self, prefix):
                self.fake_prefix = prefix

            def __getattr__(self, name):
                if name.startswith("__"):
                    raise AttributeError(name)
                return "%s.%s" % (self.fake_prefix, name)

        class QtModule:
            def __init__(self, **known):
                self.__dict__.update(known)

            def __getattr__(self, name):
                if name.startswith("__"):
                    raise AttributeError(name)
                return EnumMeta(name, (Widget,), {})

        def apply_ui_font(widget):
            fake.events.append(("font", widget))

        def tooltip(widget, text):
            widget.fake_tip = text

        def message(kind, answer=None):
            def show(_parent, title, text, **_kwargs):
                fake.messages.append((kind, title, text))
                return answer
            return show

        tracks = _load_module("LGA_import_shots_tracks")
        hiero = types.SimpleNamespace(core=types.SimpleNamespace(
            EffectTrackItem=type("EffectTrackItem", (), {}), VideoTrack=Track))
        saved = {k: sys.modules.get(k) for k in ("hiero", "hiero.core")}
        sys.modules["hiero"], sys.modules["hiero.core"] = hiero, hiero.core
        try:
            preview = _load_module("LGA_import_shots_preview")
            bulk = _load_bulk()
        finally:
            for key, value in saved.items():
                sys.modules.pop(key) if value is None else sys.modules.__setitem__(key, value)

        from LGA_NKS_Shared.LGA_NKS_TaskScope import CG_TASK_NAME

        qtwidgets = QtModule(
            QWidget=Plain, QComboBox=Combo, QDialog=Dialog, QTableWidget=Table, QStackedWidget=Stack, QCheckBox=CheckBox,
            QPushButton=Button, QVBoxLayout=Layout, QHBoxLayout=Layout, QTableWidgetItem=Any,
            QApplication=types.SimpleNamespace(keyboardModifiers=lambda: 0))
        qtcore = QtModule(
            Signal=Signal, QSize=Size, Qt=EnumMeta("Qt", (), {"ShiftModifier": 1, "UserRole": 256}),
            QTimer=types.SimpleNamespace(singleShot=lambda _ms, fn: fake.timers.append(fn)))
        qtgui = QtModule(QColor=Any, QBrush=Any)
        ns = {
            "functools": functools, "os": os, "re": re, "sys": sys, "threading": threading,
            "time": time, "traceback": traceback, "Path": Path, "hiero": hiero,
            "QtWidgets": qtwidgets, "QtCore": qtcore, "QtGui": qtgui,
            "Style": Names("Style"), "Color": Names("Color"), "Metric": Names("Metric"),
            "CG_TASK_NAME": CG_TASK_NAME, "ANCHO_TAB_EXRA": 0,
            "get_task_color": lambda task: "#%06x" % sum(map(ord, task)),
            "exr_track_for_task": lambda task: "_%s_" % task,
            "tracks_mod": tracks, "bulk_mod": bulk, "preview_mod": preview,
            "mix_colors": preview.mix_colors, "classify_track_type": preview.classify_track_type,
            "timeline_mod": _timeline_module(self), "bin_mod": _bin_module(self),
            "insert_video_tracks": lambda seq, stack, log=None: seq.tracks.__setitem__(
                slice(None), [seq.tracks[t] if isinstance(t, int) else t for t in stack]),
            "lost_links_text": str, "tooltip_label": str, "is_widget_alive": lambda w: True,
            "apply_ui_font": apply_ui_font, "set_custom_tooltip": tooltip,
            "show_info": message("info"), "show_warning": message("warning"),
            "show_error": message("error"), "ask_question": message("question", True),
        }
        tree = ast.parse(Path(path).read_text(encoding="utf-8-sig"))
        wanted = {"ImportShotDialog", "_BulkShotPanel", "BulkImportDialog", "_TrackComboBox"}
        body = [n for n in tree.body if isinstance(n, ast.FunctionDef)
                or (isinstance(n, ast.ClassDef) and n.name in wanted)
                or (isinstance(n, ast.Assign) and isinstance(n.targets[0], ast.Name)
                    and re.match(r"_(CLR|TASK|PREVIEW|NEW_TRACK|NO_TRACK|BIN_ONLY|TRACK_KEY|"
                                 r"SEQUENCE|BTN|QUEUE|COMBO|CG)|SHOTNAME|BURNIN", n.targets[0].id))]
        ns.update({"debug_print": None, "_ArrowComboBox": Combo, "_TABLE_STYLE": "table", "_DIALOG_STYLE": "dialog"})
        module = ast.fix_missing_locations(ast.Module(body=body, type_ignores=[]))
        exec(compile(module, str(path), "exec"), ns)
        ns.update({
            "debug_print": lambda *a, **k: None,
            "_TrackComboDelegate": Any, "GradientTextLabel": Widget, "_ImportShotTabBar": TabBar,
            "_HeaderSeparator": Widget, "_PreviewHeaderView": Any,
            "_launch_create_v000": lambda targets: fake.imported.append(
                ("create_v000", [t["shot_code"] for t in targets])),
        })
        return ns

    # -- lo que hace una persona ---------------------------------------------

    def open_bulk(self, shots):
        entries = [dict(copy.deepcopy(s), max_frames=100) for s in shots]
        placements = self.ns["bulk_mod"].simulate_bulk_layout(
            self.ns["_collect_timeline_shots"](self.seq), entries)["placements"]
        return self.ns["BulkImportDialog"](self.seq, placements)

    def open_single(self, shot):
        """La pagina Import de un solo shot, sin el resto de su ventana."""
        cls = self.ns["ImportShotDialog"]
        dlg = cls.__new__(cls)
        Dialog.__init__(dlg)
        shot = copy.deepcopy(shot)
        for name in ("shot_name", "shot_root", "input_items", "publish_items"):
            setattr(dlg, name, shot[name])
        dlg.seq, dlg._fps = self.seq, 24.0
        dlg.insert_frame, dlg.frames_to_push = 100, 100
        dlg.prev_shot_name, dlg.next_shot_name = "PROJA_010_005", "PROJA_010_900"
        dlg._create_v000_tasks, dlg._needs_refresh = set(), set()
        dlg._make_footer_pair = lambda: (Button(), Widget())
        dlg._build_import_main()
        return dlg

    def look_single(self, dlg):
        return {"visible": self._rows(dlg),
                "split": dlg._split_checked_rows(), "skipped": dlg.skipped_lines(),
                "off": [[t, [it["name"] for it in items]] for t, items in dlg.items_off_timeline()],
                "buttons": [dlg._import_now_btn.isEnabled(), dlg._import_v000_btn.isEnabled()]}

    @staticmethod
    def _rows(panel):
        """Lo que muestran el checkbox, el combo y la columna Track de cada fila."""
        return [
            [[r, c.isChecked()] for r, c in panel._checkboxes.items()],
            [[r, c.fake_index, [list(i) for i in c.fake_items], c.fake_tip, c.fake_style,
              c.property("unassigned")] for r, c in panel._track_combos.items()],
            [[r, w.text(), w.fake_tip, w.fake_style]
             for r, w in panel._publish_track_labels.items()]]

    @staticmethod
    def is_blank(widget):
        layout = getattr(widget, "fake_layout", None)
        return not (widget.fake_text or (layout and layout.fake_children))

    def _describe(self, widget):
        layout = getattr(widget, "fake_layout", None)
        return [widget.fake_text, widget.fake_tip, widget.fake_style] + (
            [[self._describe(w), stretch] for w, stretch in layout.fake_children]
            if layout else [])

    def look(self, dlg):
        """Lo que decide el import y lo que se ve en la pestaña abierta."""
        name = lambda it: it.get("name")
        panels = [{
            "shot": p.shot_name,
            "selected": [[t, name(it), hc, pc] for t, it, hc, pc in p.selected_items()],
            "bin_only": [[name(it), color] for it, color in p.bin_only_items()],
            "off": [[title, [[name(it), it["_color"]] for it in items]]
                    for title, items in p.items_off_timeline()],
            "skipped": p.skipped_lines(),
            "master": p.master_duration(),
            "active": p.has_timeline_items(),
        } for p in dlg.panels]
        index = dlg._tab_widget.currentIndex()
        if index < len(dlg.panels):
            visible = self._rows(dlg.panels[index])
        else:
            # La v1.57 ponia un widget vacio y transparente en las celdas sin nada.
            visible = [[list(cell), self._describe(w)]
                       for cell, w in dlg.preview_table.fake_cells.items()
                       if not self.is_blank(w)]
        return {"panels": panels, "visible": visible, "tab": index,
                "buttons": [[b.text(), b.isEnabled()]
                            for b in (dlg.import_button, dlg.import_v000_button)]}


def _load_module(name):
    spec = importlib.util.spec_from_file_location("_fake_" + name, PANEL / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


def _load_bulk():
    """simulate_bulk_layout() sola: el resto del modulo es el selector, con Qt."""
    tree = ast.parse((PANEL / "LGA_import_shots_bulk.py").read_text(encoding="utf-8-sig"))
    body = [n for n in tree.body
            if isinstance(n, ast.FunctionDef) and n.name == "simulate_bulk_layout"]
    ns = {"debug_print": lambda *a, **k: None, "_log": lambda *a, **k: None}
    exec(compile(ast.Module(body=body, type_ignores=[]), "bulk", "exec"), ns)
    return types.SimpleNamespace(simulate_bulk_layout=ns["simulate_bulk_layout"])


# ── Timeline ────────────────────────────────────────────────────────────────

class Clip:
    def __init__(self, name, tl_in, tl_out, track=None):
        self.fake = [name, tl_in, tl_out]
        self.track, self.enabled = track, True

    def name(self):
        return self.fake[0]

    def timelineIn(self):
        return self.fake[1]

    def timelineOut(self):
        return self.fake[2]

    def source(self):
        return self

    def parentTrack(self):
        return self.track

    def setEnabled(self, on):
        self.enabled = on


class Track:
    def __init__(self, name, clips=()):
        self.fake_name, self.clips = name, list(clips)

    def name(self):
        return self.fake_name

    def items(self):
        return self.clips


class Sequence:
    """Dos shots ya importados, con lugar para otros en el medio."""

    def __init__(self):
        clip = lambda shot, start: Clip(shot, start, start + 99)
        self.tracks = [Track(name, [clip("PROJA_010_005", 0), clip("PROJA_010_900", 100)])
                       for name in ("EditRef", "aPlate", "_comp_")]
        self.tracks.append(Track("BurnIn"))

    def videoTracks(self):
        return self.tracks

    def framerate(self):
        return types.SimpleNamespace(toFloat=lambda: 24.0)

    def project(self):
        return types.SimpleNamespace(beginUndo=lambda _title: _Undo())

    def setInTime(self, _frame):
        pass

    setOutTime = setInTime

    def set_names(self, names):
        """Otra ventana importo, o un undo: quedan estos tracks."""
        old = {t.name(): t for t in self.tracks}
        self.tracks[:] = [old.pop(n, None) or Track(n) for n in names]


class _Undo:
    def __enter__(self):
        return self

    def __exit__(self, *_exc):
        return False


def _timeline_module(fake):
    def push(seq, frame, frames, keep_names=()):
        fake.imported.append(("push", frame, frames))
        moved = []
        for track in seq.tracks:
            for clip in track.clips:
                if clip.fake[2] >= frame and clip.fake[0] not in keep_names:
                    clip.fake[1] += frames
                    clip.fake[2] += frames
                    moved.append(clip.fake[1])
        return len(moved), min(moved, default=None)

    def place(seq, clip, track_key, clip_in, frames, shot, source_in=0):
        name, _sep, index = track_key.rpartition("||")
        track = seq.tracks[int(index)]
        assert track.name() == name, (track.name(), track_key)
        placed = Clip(shot, clip_in, clip_in + (frames or 1) - 1, track)
        track.clips.append(placed)
        fake.imported.append(("place", shot, clip["name"], track_key, clip_in, frames, source_in))
        return placed, None

    return types.SimpleNamespace(
        ensure_sequence_open=lambda seq: True, push_clips_right=push,
        place_clip_in_timeline=place, stretch_burnin=lambda seq: None,
        set_viewer_to_shot=lambda seq, a, b: None)


def _bin_module(fake):
    class BinClip(dict):
        def binItem(self):
            return Any()

    def to_bin(item, target):
        fake.imported.append(("bin", target, item["name"]))
        return BinClip(name=item["name"]), None

    return types.SimpleNamespace(
        find_or_create_shot_bin=lambda seq, shot: shot, import_item_to_bin=to_bin)


# ── Shots ───────────────────────────────────────────────────────────────────

def _item(name, kind, frames, track=None, version=1, latest=True, **extra):
    return dict({
        "name": name, "path": "C:/x/" + name, "first_file": "C:/x/" + name, "kind": kind,
        "track": track, "first_frame": 1001, "last_frame": 1000 + frames, "frame_count": frames,
        "width": 1920, "height": 1080, "fps": 24.0, "compression": "dwaa", "ext": "MOV",
        "version_num": version, "is_latest": latest}, **extra)


def make_shots():
    """Un shot por caso que se comporta distinto. Los nombres van en orden."""
    mark = _load_module("LGA_import_shots_tracks").mark_plates
    shots = []

    def shot(number, inputs, publish=()):
        name = "PROJA_010_%03d" % number
        inputs = [dict(it, name=name + it["name"]) for it in inputs]
        mark(inputs)
        shots.append({
            "shot_name": name, "shot_root": "C:/x/" + name, "input_items": inputs,
            "publish_items": [dict(it, name=name + it["name"], version_name=name + it["name"],
                                   task=task, has_versions=True)
                              for task, it in publish]})

    exr = functools.partial(_item, kind="exr_seq")
    mov = functools.partial(_item, kind="mov")
    comp = lambda v, frames, latest: ("comp", exr(
        "_comp_v%03d" % v, frames=frames, track="_comp_", version=v, latest=latest))
    # Simple, con una version vieja de todo.
    shot(10, [exr("_aPlate_v001", frames=80, version=1, latest=False),
              exr("_aPlate_v002", frames=90, version=2),
              mov("_EditRef_v001", frames=100, track="EditRef")],
         [comp(2, 91, True), comp(1, 90, False)])
    # Nada para el timeline: un SeqRef y un MOV desconocido.
    shot(20, [mov("_SeqRef_v001", frames=500), mov("_making", frames=50, track="?")])
    # Plates extra que comparten track y uno que pide tracks nuevos.
    shot(30, [exr("_aPlate_v001", frames=100), exr("_bPlate_v001", frames=100),
              exr("_cbPlate_v001", frames=30), exr("_chartPlate_v001", frames=30),
              exr("_witnessPlate_v001", frames=200)])
    # MOV de un plate en EXR, y tareas cuyo track no existe.
    shot(40, [exr("_aPlate_v001", frames=70), mov("_aPlate_v001", frames=70),
              mov("_EditRefClean_v001", frames=80, track="EditRefClean")],
         [comp(1, 70, True),
          ("roto", exr("_roto_v000", frames=70, track="_roto_", version=0)),
          ("cg", exr("_lighting_v004", frames=70, track="_cg_", version=4)),
          ("cg", exr("_animation_v013", frames=70, track="_cg_", version=13, latest=False))])
    # Dos comps tildados: va uno solo. Retime: mas largo que el plate.
    shot(50, [exr("_aPlate_v001", frames=74)], [comp(3, 92, True), comp(2, 92, True)])
    # Solo versiones que no son la ultima.
    shot(60, [exr("_aPlate_v001", frames=60, latest=False)], [comp(1, 60, False)])
    return shots


# ── Escenarios ──────────────────────────────────────────────────────────────

LAST = 6            # la pestaña PREVIEW
NEW_STACK = ["EditRef", "aPlate", "bPlate", "_roto_", "_comp_", "BurnIn"]
TWICE = ["EditRef", "aPlate", "aPlate", "_comp_", "BurnIn"]
LESS = ["EditRef", "aPlate", "BurnIn"]
START = ["EditRef", "aPlate", "_comp_", "BurnIn"]
BARE = ["otro", "BurnIn"]


def _edit(fake, dlg):
    """Cambios a mano en dos pestañas, con ida y vuelta."""
    dlg._tab_bar.setCurrentIndex(0)
    panel = dlg.panels[0]
    rows = list(panel._checkboxes)
    panel._checkboxes[rows[0]].setChecked(False)
    fake.pump()
    dlg._tab_bar.setCurrentIndex(2)
    panel = dlg.panels[2]
    combos = list(panel._track_combos.values())
    combos[2].setCurrentIndex(0)       # No track
    combos[3].setCurrentIndex(1)       # Bin only
    fake.pump()
    combos[1].setCurrentIndex(3)       # al track de otro plate: lo tiene que ceder
    fake.pump()
    dlg._tab_bar.setCurrentIndex(0)
    dlg.panels[0]._select_all()
    fake.pump()
    dlg.panels[0]._exclusive_check_row(dlg.panels[0]._checkboxes, rows[1])
    fake.pump()
    dlg._tab_bar.setCurrentIndex(5)
    dlg.panels[5]._select_section("plates")
    fake.pump()


SCENARIOS = {
    "ninguna": [],
    "una": [3],
    "todas": [0, 1, 2, 3, 4, 5, 0],
    "preview": [LAST],
    "editado": [_edit, 1, 2, 0],
    "otra ventana antes de abrir": [NEW_STACK, 2, 3],
    "otra ventana despues de abrir": [2, 3, NEW_STACK, 1, 2, 3],
    "otra ventana y directo a importar": [2, NEW_STACK],
    "undo": [NEW_STACK, 2, START, 3, 2],
    "track que desaparece": [LESS, 4, 0],
    "tracks repetidos": [TWICE, 0, 2],
    "sin ningun track conocido": [BARE, 1, 3],
    "editado y otra ventana": [_edit, NEW_STACK, 1, 0, 2],
    "editado y sin tracks": [_edit, BARE, 1, 2],
}


def run_scenario(path, steps):
    """[lo que se ve despues de cada paso..., carteles, lo importado]."""
    fake = Fake(path)
    dlg = fake.open_bulk(make_shots())
    result = [fake.look(dlg)]
    for step in steps:
        if callable(step):
            step(fake, dlg)
        elif isinstance(step, list):
            fake.seq.set_names(step)
            continue               # nadie avisa: se nota en el paso siguiente
        else:
            dlg._tab_bar.setCurrentIndex(step)
        fake.pump()
        result.append(fake.look(dlg))
    dlg._do_bulk_import(launch_create_v000=True)
    fake.pump()
    return result + [fake.messages, fake.imported, [t.name() for t in fake.seq.tracks]]


def run_scenarios(path=IMPORT_PATH):
    return {name: run_scenario(path, steps) for name, steps in SCENARIOS.items()}


def run_single(path, shot):
    """El import de un solo shot: como abre, dos cambios, otra ventana e importar."""
    fake = Fake(path)
    dlg = fake.open_single(shot)
    result = [fake.look_single(dlg)]
    dlg._select_all()
    fake.pump()
    result.append(fake.look_single(dlg))
    for combo in list(dlg._track_combos.values())[1:2]:
        combo.setCurrentIndex(3)
        fake.pump()
        result.append(fake.look_single(dlg))
    fake.seq.set_names(NEW_STACK)
    dlg._do_import()
    fake.pump()
    return result + [fake.messages, fake.imported, [t.name() for t in fake.seq.tracks]]


def run_singles(path=IMPORT_PATH):
    return {shot["shot_name"]: run_single(path, shot) for shot in make_shots()}
