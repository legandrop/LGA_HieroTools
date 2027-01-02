"""Aplicar Shot Marks: mismo resultado que antes, con menos trabajo (hiero falso)."""

import contextlib
import gc
import importlib.util
import logging
from pathlib import Path
import sys
import types
import unittest
from unittest import mock
import weakref

ROOT = Path(__file__).resolve().parents[1]
MARKS = ROOT / "LGA_NKS_Review_Panel_py" / "LGA_NKS_ShotMarks.py"
QUIET = ROOT / "LGA_NKS_Shared" / "LGA_NKS_ProjectPanelQuiet.py"


class Data(object):
    """DataCollection: no deja borrar keys."""

    def __init__(self, values=()):
        self.values = dict(values)

    def hasKey(self, key):
        return key in self.values

    def value(self, key):
        return self.values[key]

    def keys(self):
        return list(self.values)

    def setValue(self, key, value):
        self.values[key] = value


class Tag(object):
    born = {}  # como Hiero: un nombre repetido nace con la metadata del anterior

    def __init__(self, name, icon="icons:Tag.png"):
        self._name, self._icon, self._note = name, icon, ""
        self._data = Data(Tag.born.get(name, {"tag.label": name}))
        self._range, self._visible = (0, 0), True

    name = lambda self: self._name
    icon = lambda self: self._icon
    note = lambda self: self._note
    metadata = lambda self: self._data
    visible = lambda self: self._visible
    inTime = lambda self: self._range[0]
    outTime = lambda self: self._range[1]

    def setNote(self, note):
        self._note = note
        self._data.setValue("tag.note", note)


class Model(object):
    """Un modelo del panel Project: cuenta los avisos que le llegan al panel."""

    def __init__(self, name, source=None):
        self.name, self.source, self.blocked, self.heard = name, source, False, 0
        self.fails_with = None

    def metaObject(self):
        return types.SimpleNamespace(className=lambda: self.name)

    def blockSignals(self, value):
        if self.fails_with is value:
            raise RuntimeError("Internal C++ object already deleted.")
        before, self.blocked = self.blocked, value
        return before

    def sourceModel(self):
        return self.source


class Wrapper(object):
    """Un wrapper de PySide: no sirve mas si se suelto el objeto del que salio."""

    def __init__(self, target, owner=None):
        self._target, self._owner = target, weakref.ref(owner) if owner else None

    def _alive(self):
        if self._owner and self._owner() is None:
            raise RuntimeError("Internal C++ object already deleted.")
        return self._target

    def metaObject(self):
        return self._alive().metaObject()

    def blockSignals(self, value):
        return self._alive().blockSignals(value)

    def __eq__(self, other):
        return self is other

    __hash__ = object.__hash__


class ProxyWrapper(Wrapper):
    def sourceModel(self):
        return wrap(self._alive().source, self)


class View(Wrapper):
    def model(self):
        return wrap(self._alive(), self)


class Window(Wrapper):
    def __init__(self, target, name=""):
        Wrapper.__init__(self, target)
        self.objectName = lambda: name

    def findChildren(self, _kind):
        assert not gc.isenabled(), "findChildren() con el recolector prendido"
        return [View(model, self) for model in self._target]


WRAPPERS = weakref.WeakValueDictionary()


def wrap(model, owner):
    """Como Shiboken: mientras viva, el mismo wrapper para el mismo objeto."""
    found = WRAPPERS.get(id(model))
    if found is None:
        found = (ProxyWrapper if isinstance(model, Proxy) else Wrapper)(model, owner)
        WRAPPERS[id(model)] = found
    return found


class Proxy(Model):
    pass


class Project(object):
    def __init__(self, models=()):
        self.steps, self.group, self.models = [], None, models

    @contextlib.contextmanager
    def beginUndo(self, name):
        self.group = [name, 0]
        try:
            yield
        finally:
            if self.group[1]:  # un grupo vacio no deja paso
                self.steps.append(tuple(self.group))
            self.group = None

    def changed(self):
        self.group[1] += 1
        for model in self.models:
            model.heard += not model.blocked


class Sequence(object):
    def __init__(self, models=()):
        self._project, self._tags, self._start = Project(models), [], 86400
        self.calls, self.fail_at = [], None

    project = lambda self: self._project
    tags = lambda self: tuple(self._tags)
    timecodeStart = lambda self: self._start

    def _call(self, kind, name):
        self.calls.append((kind, name))
        if self.fail_at == len(self.calls):
            raise RuntimeError("se corto")
        self._project.changed()

    def addTagToRange(self, tag, first, last):
        self._call("add", tag.name())
        tag._range = (first, last)
        Tag.born[tag.name()] = dict(tag.metadata().values)
        self._tags.append(tag)

    def removeTag(self, tag):
        self._call("remove", tag.name())
        self._tags.remove(tag)

    def setTimecodeStart(self, start):
        self._call("start", start)
        self._start = start

    def dump(self):
        return self._start, [(t.name(), t.note(), t.icon(), t.inTime(), t.outTime(), t.visible(),
                              dict(t.metadata().values)) for t in self._tags]


def without_gc(call, *args):
    was_enabled = gc.isenabled()
    gc.disable()
    try:
        return call(*args)
    finally:
        if was_enabled:
            gc.enable()


def modules(bin_view=None, version=17, windows=()):
    """hiero, nuke y lo compartido, falsos; ProjectPanelQuiet es el real."""
    def listed():
        assert not gc.isenabled(), "windows() con el recolector prendido"
        return list(windows)

    core = types.SimpleNamespace(Tag=Tag)
    # El 16 no tiene getProjectBinView(); el 17 no tiene que mirar las demas ventanas.
    ui = (types.SimpleNamespace(getProjectBinView=lambda: bin_view) if version == 17 else
          types.SimpleNamespace(windowManager=lambda: types.SimpleNamespace(windows=listed)))
    qt = types.ModuleType("LGA_NKS_Shared.LGA_QtAdapter_HieroTools")
    qt.QtCore = types.SimpleNamespace(QAbstractProxyModel=ProxyWrapper, QObject=object, QRunnable=object,
                                      Signal=lambda *a: None, Slot=lambda *a: lambda f: f)
    qt.without_gc = without_gc
    base = lambda name: type(name, (object,), {})
    qt.QtWidgets = types.SimpleNamespace(**{name: base(name) for name in (
        "QLabel", "QDialog", "QWidget", "QAbstractButton", "QPushButton", "QAbstractItemView",
        "QFrame", "QTableWidget", "QComboBox")})
    qt.QtGui, qt.Qt = mock.MagicMock(), mock.MagicMock()
    shared = types.ModuleType("LGA_NKS_Shared")
    shared.__path__ = []
    shared.LGA_QtAdapter_HieroTools = qt
    found = {"hiero": types.SimpleNamespace(core=core, ui=ui), "hiero.core": core, "hiero.ui": ui,
             "nuke": types.SimpleNamespace(NUKE_VERSION_MAJOR=version),
             "LGA_NKS_Shared": shared, "LGA_NKS_Shared.LGA_QtAdapter_HieroTools": qt}
    for name in ("LGA_UI_Style_HieroTools", "LGA_NKS_ArrowComboBox",
                 "LGA_UI_CustomTooltip_HieroTools", "LGA_NKS_MessageBox"):
        found["LGA_NKS_Shared." + name] = mock.MagicMock()
    return found


def load(path, name):
    spec = importlib.util.spec_from_file_location(name, str(path))
    module = importlib.util.module_from_spec(spec)
    sys.modules[name] = module
    spec.loader.exec_module(module)
    return module


def old_apply(marks, sequence, plan, align_start=None, source_label="", removed=()):
    """apply_plan de la v1.16, para comparar."""
    module = marks._sheet_module()
    replaced = 0
    with sequence.project().beginUndo(marks.UNDO_NAME):
        for tag in marks.own_tags(sequence):
            sequence.removeTag(tag)
            replaced += 1
        if align_start is not None and align_start != sequence.timecodeStart():
            sequence.setTimecodeStart(int(align_start))
        for mark in plan.marks:
            marks._add_tag(sequence, mark.shot, mark.note, marks.mark_icon(mark, module),
                           module.mark_metadata(mark, source_label), mark.frame_in, mark.frame_out)
        for old in removed:
            metadata = dict(old["metadata"])
            metadata[module.META_KEY] = "1"
            metadata[module.meta_key("change")] = module.CHANGE_REMOVED
            if old.get("reason"):
                metadata[module.meta_key("change_reason")] = old["reason"]
            marks._add_tag(sequence, old["shot"], old["note"], marks.CHANGE_ICONS["removed"],
                           metadata, old["frame_in"], old["frame_out"])
    return replaced


def rows(count=12, touched=(), without=(), move=0):
    return [("SH_%02d" % i, "brief %d%s" % (i, " bis" if i in touched else ""),
             "" if i in touched else "WAN", i * 10 + (move if i > 8 else 0))
            for i in range(count) if i not in without]


class ApplyPlanTests(unittest.TestCase):
    def setUp(self):
        self.source = [Model("Foundry::Storm::UI::ProjectModel"),
                       Model("Foundry::Storm::UI::ProjectItemListModel")]
        self.other = Model("OtroModelo")
        chain = [Proxy("QSortFilterProxyModel", Proxy("QIdentityProxyModel", self.source[1])),
                 Proxy("Hiero::BinViewProxyModel", self.source[0]), self.source[0], self.other]
        self.panel = types.SimpleNamespace(window=lambda: Window(chain))
        patch = mock.patch.dict(sys.modules, modules(self.panel))
        patch.start()
        self.addCleanup(patch.stop)
        self.quiet = load(QUIET, "LGA_NKS_Shared.LGA_NKS_ProjectPanelQuiet")
        self.marks = load(MARKS, "shot_marks_under_test")
        log = logging.getLogger("shot_marks_test")
        log.propagate = False
        log.handlers = [logging.NullHandler()]
        self.marks._log = log
        self.sheet = self.marks._sheet_module()
        Tag.born = {}

    def plan(self, data):
        plan = self.sheet.Plan()
        plan.marks = [self.sheet.Mark(i + 2, shot, first, first + 9, "01:00:00:00", "01:00:01:00",
                                      note, {"vendor": vendor} if vendor else {})
                      for i, (shot, note, vendor, first) in enumerate(data)]
        return plan

    def run_plan(self, sequence, data, old=False, align=None, issues=()):
        plan = self.plan(data)
        previous = self.marks.previous_marks(sequence)
        plan.issues = [self.sheet.Issue(99, shot, "", why, False) for shot, why in issues]
        removed = (self.sheet.compare_marks(plan.marks, previous, plan.issues)
                   if previous else [])
        sequence.calls = []
        if old:
            return old_apply(self.marks, sequence, plan, align, "hoja", removed)
        return self.marks.apply_plan(sequence, plan, align, "hoja", removed)

    def both(self, runs, before=None):
        """Corre la misma cadena con la v1.16 y con la actual; devuelve la secuencia actual."""
        results = []
        for old in (True, False):
            Tag.born = {}
            sequence, dumps = Sequence(self.source), []
            for index, run in enumerate(runs):
                if before:
                    before(sequence, index)
                dumps.append((self.run_plan(sequence, old=old, **run), sequence.dump(),
                              len(sequence.project().steps)))
            results.append(dumps)
        self.maxDiff = 2000
        self.assertEqual(results[0], results[1])
        return sequence

    def test_misma_cadena_mismo_resultado(self):
        self.both([dict(data=rows()), dict(data=rows()), dict(data=rows()),
                   dict(data=rows(touched=(4, 5))), dict(data=rows(touched=(4, 5))),
                   dict(data=rows(touched=range(12))), dict(data=rows(without=(3, 11))),
                   dict(data=rows(without=(3, 11))), dict(data=rows()),
                   dict(data=rows(move=5)), dict(data=rows(count=3)), dict(data=rows(count=1)),
                   dict(data=rows(count=1)), dict(data=rows(), align=90000),
                   dict(data=rows(), align=90000)])

    def test_cambia_solo_el_nombre(self):
        end = ("FIN", "brief", "WAN", 50)
        runs = [[end]] + [[(name, "brief", "WAN", 10), end] for name in ("N1", "N2")]
        sequence = self.both([dict(data=data) for data in runs])
        self.assertEqual([tag.name() for tag in sequence.tags()], ["N2", "FIN", "N1"])

    def test_rojas_con_motivo(self):
        gone = dict(data=rows(without=(4,)), issues=[("SH_04", "Outside the timeline")])
        sequence = self.both([dict(data=rows()), gone])
        self.assertEqual(sequence.tags()[-1].metadata().value("tag.lga_shotmarks_change_reason"),
                         "Outside the timeline")
        self.both([dict(data=rows()), gone, gone])

    def test_metadata_propia_que_falta_o_sobra(self):
        def touch(sequence, index):
            if index == 3:
                del sequence._tags[2].metadata().values["tag.lga_shotmarks_compared"]
            elif index == 4:
                sequence._tags[2].metadata().setValue("tag.lga_shotmarks_vieja", "algo")
        self.both([dict(data=rows())] * 6, touch)

    def test_metadata_ajena_queda_en_una_marca_conservada(self):
        sequence = self.both([dict(data=rows())] * 3)
        sequence.tags()[2].metadata().setValue("tag.otra", "mia")
        self.run_plan(sequence, rows())
        self.assertEqual(sequence.tags()[2].metadata().value("tag.otra"), "mia")

    def test_shots_repetidos(self):
        data = rows()
        data[7] = ("SH_02",) + data[7][1:]
        self.both([dict(data=data)] * 4)

    def test_tags_a_mano_en_su_lugar(self):
        def by_hand(sequence, index):
            if index in (1, 3):
                sequence._tags.insert(0 if index == 1 else 6, Tag("mano %d" % index))
        self.both([dict(data=rows())] * 6, by_hand)

    def test_marca_tocada_a_mano(self):
        def touch(sequence, index):
            tag = sequence._tags[index] if sequence._tags else None
            if index == 3:
                tag.setNote("otra")
            elif index == 4:
                tag._visible = False
            elif index == 5:
                tag._range = (1, 2)
            elif index == 6:
                tag._icon = "icons:TagBlue.png"
            elif index == 7:
                # row no se compara contra la planilla: solo la ve _same_mark.
                tag.metadata().setValue("tag.lga_shotmarks_row", "999")
            elif index == 8:
                tag._range = (tag.inTime() - 1, tag.outTime())
            elif index == 9:
                tag._range = (tag.inTime(), tag.outTime() + 1)
        self.both([dict(data=rows())] * 11, touch)

    def test_con_otro_tc_de_inicio_se_ponen_todas_de_nuevo(self):
        sequence = self.both([dict(data=rows())] * 3)
        self.run_plan(sequence, rows(), align=90000)
        self.assertEqual([kind for kind, _name in sequence.calls],
                         ["remove"] * 12 + ["start"] + ["add"] * 12)

    def test_sin_cambios_toca_solo_la_ultima_y_deja_un_undo(self):
        sequence = self.both([dict(data=rows())] * 3)
        self.assertEqual(sequence.calls, [("remove", "SH_11"), ("add", "SH_11")])
        self.assertEqual(sequence.project().steps[-1], (self.marks.UNDO_NAME, 2))

    def test_no_toca_las_anteriores_al_primer_cambio(self):
        sequence = self.both([dict(data=rows())] * 3)
        before = sequence.tags()
        self.run_plan(sequence, rows(touched=(9,)))
        self.assertEqual([a is b for a, b in zip(before, sequence.tags())],
                         [True] * 9 + [False] * 3)

    def test_no_escribe_sobre_un_tag_que_ya_estaba(self):
        sequence = self.both([dict(data=rows())] * 2)
        tags = sequence.tags()
        before = [(t.note(), dict(t.metadata().values)) for t in tags]
        self.run_plan(sequence, rows(touched=range(12)))
        self.assertEqual(before, [(t.note(), t.metadata().values) for t in tags])

    def test_el_panel_se_entera_una_sola_vez(self):
        sequence = Sequence(self.source + [self.other])
        for _run in range(3):
            for model in self.source + [self.other]:
                model.heard = 0
            self.run_plan(sequence, rows())
            self.assertEqual([m.heard for m in self.source], [1, 1])
            self.assertEqual(self.other.heard, len(sequence.calls))
            self.assertFalse(any(m.blocked for m in self.source))

    def test_un_error_no_deja_el_panel_callado(self):
        sequence = Sequence(self.source)
        sequence.fail_at = 5
        with self.assertRaises(RuntimeError):
            self.run_plan(sequence, rows())
        self.assertFalse(any(m.blocked for m in self.source))

    def test_si_un_modelo_no_se_puede_callar_se_aplica_igual(self):
        self.source[0].fails_with = True
        sequence = Sequence(self.source)
        with self.assertLogs(self.marks._log, "WARNING"):
            self.run_plan(sequence, rows())
        self.assertEqual(len(sequence.tags()), 12)
        self.assertFalse(any(m.blocked for m in self.source))
        self.assertEqual([m.heard for m in self.source], [12, 1])

    def test_si_un_modelo_no_despierta_el_otro_si_y_se_ve_el_error_original(self):
        for failing, other in ((0, 1), (1, 0)):
            with self.subTest(failing=failing):
                self.source[failing].fails_with = False
                with self.assertLogs(self.marks._log, "ERROR"):
                    with self.assertRaises(ValueError):
                        with self.quiet.project_panel_quiet(self.marks._log):
                            raise ValueError("el de la herramienta")
                self.assertFalse(self.source[other].blocked)
                self.source[failing].fails_with, self.source[failing].blocked = None, False

    def test_no_despierta_a_quien_ya_estaba_callado(self):
        self.source[0].blocked = True
        with self.quiet.project_panel_quiet(self.marks._log) as count:
            self.assertTrue(self.source[1].blocked)
            self.assertEqual(count, 1)
        self.assertEqual([m.blocked for m in self.source], [True, False])

    def nuke_16(self, *windows):
        return mock.patch.dict(sys.modules, modules(version=16, windows=windows))

    def test_nks16_calla_el_panel_por_su_nombre(self):
        tags = [Model(name) for name in self.quiet.SOURCE_MODELS]
        stranger = Model(self.quiet.SOURCE_MODELS[0])
        windows = [Window([stranger], "uk.co.thefoundry.projectsettings"), Window([stranger], ""),
                   Window(tags, "uk.co.thefoundry.project.1"),
                   Window([Proxy("P", self.source[0]), Proxy("P", self.source[1])],
                          "uk.co.thefoundry.project.2")]
        with self.nuke_16(*windows):
            with self.quiet.project_panel_quiet(self.marks._log) as count:
                self.assertEqual(count, 4)
                self.assertTrue(all(m.blocked for m in self.source + tags))
                self.assertFalse(stranger.blocked)
            self.assertFalse(any(m.blocked for m in self.source + tags))
            sequence = Sequence(self.source)
            self.run_plan(sequence, rows())
            self.assertEqual([m.heard for m in self.source], [1, 1])
            sequence.fail_at = 5
            with self.assertRaises(RuntimeError):
                self.run_plan(sequence, rows(touched=range(12)))
            self.assertFalse(any(m.blocked for m in self.source))

    def test_otra_version_o_sin_panel_no_calla_nada(self):
        named = Window(self.source, "uk.co.thefoundry.project.2")
        for found in (modules(self.panel, version=18, windows=[named]), modules(None),
                      modules(version=16), modules(version=15, windows=[named])):
            with mock.patch.dict(sys.modules, found):
                with self.quiet.project_panel_quiet(self.marks._log) as count:
                    self.assertEqual(count, 0)
                    self.assertFalse(any(m.blocked for m in self.source))


if __name__ == "__main__":
    unittest.main()
