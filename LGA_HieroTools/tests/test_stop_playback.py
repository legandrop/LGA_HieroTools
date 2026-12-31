"""
Frenar la reproduccion antes de cerrar paneles (LGA_NKS_StopPlayback).

Cerrar el Media Spreadsheet con un visor reproduciendo congela Nuke Studio 20 s.
Lo que tiene que seguir siendo cierto, en el cambio de timeline y en TL Refresh:
  - ningun visor reproduce cuando se cierra el primer panel, aunque el que
    reproduce no sea el activo;
  - la vista guardada lleva el cuadro donde freno;
  - un visor activo quieto no recibe stop();
  - nadie reanuda la reproduccion;
  - si stop() tarda en hacer efecto se espera, con tope;
  - los visores de fondo frenan recien al procesar eventos: tambien se los espera.

Corre el codigo real de los cuatro modulos contra un Hiero y un Qt falsos.
"""

import importlib.util
import re
import sys
import types
import unittest
from pathlib import Path

PACK = Path(__file__).resolve().parents[1]
SHARED = PACK / "LGA_NKS_Shared"
SWITCH = PACK / "LGA_NKS_Projects_Panel_py" / "LGA_Projects_Panel_SwitchSequence.py"
WRAP = PACK / "LGA_NKS_ViewerTL_Panel_py" / "LGA_NKS_Timeline_Refresh_Wrap.py"


class Meta:
    def __init__(self, name, methods=()):
        self.name, self.methods = name, methods

    def className(self):
        return self.name

    def indexOfMethod(self, signature):
        return self.methods.index(signature) if signature in self.methods else -1


class Widget:
    def __init__(self, world, cls, name="", parent=None, methods=()):
        self.world, self.meta, self.name = world, Meta(cls, methods), name
        self.parent, self.kids, self.alive, self.visible = parent, [], True, True
        self.title = ""
        if parent:
            parent.kids.append(self)

    def metaObject(self):
        return self.meta

    def objectName(self):
        return self.name

    def windowTitle(self):
        return self.title

    def isVisible(self):
        return self.visible

    def parentWidget(self):
        return self.parent

    def findChildren(self, cls, pattern=None):
        found = []
        for kid in self.kids:
            if isinstance(kid, cls) and (pattern is None or pattern.match(kid.name).hasMatch()):
                found.append(kid)
            found.extend(kid.findChildren(cls, pattern))
        return found

    def close(self):
        self.world.closed(self)
        self.alive = False
        self.parent.kids.remove(self)
        return True


class Tree(Widget):
    pass


class Viewer:
    """El objeto de hiero.ui; el widget es otro, como en Nuke Studio."""

    def __init__(self, world, name, playing=False, lag=0, methods=("stopPlaying()",)):
        self.world, self.speed, self.lag, self.pending = world, int(playing), lag, None
        self.frame = 100
        self.widget = Widget(world, "Foundry::Storm::UI::Viewer", name, world.main, methods)
        self.widget.viewer = self
        self.stops = 0
        world.viewers.append(self)

    def window(self):
        return self.widget

    def playbackSpeed(self):
        return self.speed

    def play(self):
        raise AssertionError("nadie tiene que reanudar")

    def stop(self):
        self.stops += 1
        self.world.log.append(("stop", self.widget.name))
        self.pending = self.lag
        self.tick()

    def tick(self):
        if self.speed:
            self.frame += 1  # sigue avanzando hasta que frena de verdad
        if self.pending is not None:
            if self.pending <= 0:
                self.speed, self.pending = 0, None
            else:
                self.pending -= 1

    def time(self):
        return self.frame


class Regex:
    def __init__(self, text):
        self.compiled = re.compile(text)

    def match(self, text):
        result = self.compiled.search(text)
        return types.SimpleNamespace(hasMatch=lambda: result is not None)


class World:
    def __init__(self):
        self.log, self.viewers, self.closed_while_playing = [], [], []
        self.saved_playhead = None
        self.current_calls = 0
        self.main = Widget(self, "MainWindow", "main")
        self.current = None

    def add_sheet(self, title=""):
        panel = Widget(self, "Foundry::Storm::UI::SpreadsheetView", "sheet", self.main)
        panel.title = title
        Tree(self, "SpreadsheetTreeView", "", panel)

    def closed(self, widget):
        self.log.append(("close", widget.name))
        if any(v.speed for v in self.viewers):
            self.closed_while_playing.append(widget.name)

    def current_viewer(self):
        self.current_calls += 1
        return self.current

    def process(self, *_args):
        for viewer in self.viewers:
            viewer.tick()

    def capture(self, _has_viewer=True):
        self.log.append(("capture", self.current.time()))
        self.saved_playhead = self.current.time()

    def invoke(self, widget, name, _connection):
        assert name == "stopPlaying"
        widget.viewer.stop()


class Clock:
    now = 0.0

    def perf_counter(self):
        Clock.now += 0.01
        return Clock.now


class Case(unittest.TestCase):
    def setUp(self):
        self.world = world = World()
        # Con su propia copia: aunque setUp() corra dos veces, vuelven los modulos reales.
        self.addCleanup(self.restore_modules, dict(sys.modules))

        def module(name, **values):
            mod = types.ModuleType(name)
            mod.__dict__.update(values)
            sys.modules[name] = mod
            return mod

        core = module("hiero.core", projects=lambda: [self.project])
        ui = module("hiero.ui", currentViewer=world.current_viewer,
                    mainWindow=lambda: world.main, activeSequence=lambda: self.active)
        module("hiero", core=core, ui=ui)
        qtcore = types.SimpleNamespace(
            QRegularExpression=Regex,
            QCoreApplication=types.SimpleNamespace(
                processEvents=world.process, sendPostedEvents=lambda *_a: None),
            QEventLoop=types.SimpleNamespace(ExcludeUserInputEvents=1),
            QEvent=types.SimpleNamespace(DeferredDelete=52),
            QMetaObject=types.SimpleNamespace(invokeMethod=world.invoke),
            Qt=types.SimpleNamespace(DirectConnection=1),
            QThread=types.SimpleNamespace(msleep=lambda _ms: None),
        )
        shared = module("LGA_NKS_Shared")
        shared.__path__ = []
        module("LGA_NKS_Shared.LGA_QtAdapter_HieroTools", QtCore=qtcore, QtGui=None, Qt=None,
               QtWidgets=types.SimpleNamespace(QWidget=Widget, QTreeView=Tree),
               is_widget_alive=lambda w: w is not None and w.alive,
               without_gc=lambda call, *args: call(*args),
               iter_live_widgets=lambda only_top_level=False: iter([world.main]))
        self.windows = self.load("LGA_NKS_Shared.LGA_NKS_HostWindows",
                                 SHARED / "LGA_NKS_HostWindows.py")
        self.change = self.load("LGA_NKS_Shared.LGA_NKS_TimelineChange",
                                SHARED / "LGA_NKS_TimelineChange.py")
        self.stop = self.load("LGA_NKS_Shared.LGA_NKS_StopPlayback",
                              SHARED / "LGA_NKS_StopPlayback.py")
        self.stop.time = Clock()
        self.load("LGA_NKS_Shared.LGA_NKS_ViewerColor", SHARED / "LGA_NKS_ViewerColor.py")
        self.sheets = self.load("LGA_NKS_Shared.LGA_NKS_MediaSpreadsheetColumns",
                                SHARED / "LGA_NKS_MediaSpreadsheetColumns.py")
        self.sheets._start_log = self.sheets._log = lambda _text: None
        shared.LGA_NKS_MediaSpreadsheetColumns = self.sheets

        panel = module("LGA_NKS_Projects_Panel_py")
        panel.__path__ = []
        module("LGA_NKS_Projects_Panel_py.LGA_NKS_ProjectsPanel_Logging", DEBUG=False,
               DEBUG_CONSOLE=False, DEBUG_LOG=False, debug_print=lambda *_a, **_k: None,
               reset_debug_log=lambda: None)
        panel.LGA_NKS_TimelineMemory = module(
            "LGA_NKS_Projects_Panel_py.LGA_NKS_TimelineMemory",
            capture_active=world.capture, has_view=lambda _s: True,
            has_playhead=lambda _s: True)

        self.active = self.sequence("101")
        self.project = types.SimpleNamespace(
            name=lambda: "PROJA", sequences=lambda: [self.active, self.sequence("105")])

    @staticmethod
    def restore_modules(previous):
        sys.modules.clear()
        sys.modules.update(previous)

    def sequence(self, name):
        return types.SimpleNamespace(name=lambda: name, project=lambda: self.project)

    def load(self, name, path):
        spec = importlib.util.spec_from_file_location(name, path)
        mod = importlib.util.module_from_spec(spec)
        sys.modules[name] = mod
        spec.loader.exec_module(mod)
        return mod

    def viewer(self, name, current=False, **options):
        viewer = Viewer(self.world, "uk.co.thefoundry." + name, **options)
        viewer.player = lambda: types.SimpleNamespace(sequence=lambda: self.active)
        if current:
            self.world.current = viewer
        return viewer

    def assert_closed_quiet(self, times=1):
        closes = [entry for entry in self.world.log if entry[0] == "close"]
        self.assertEqual(len(closes), times)
        self.assertEqual(self.world.closed_while_playing, [])


class StopTest(Case):
    def test_quiet_current_viewer_gets_nothing(self):
        viewer = self.viewer("sequenceviewer.1", current=True)
        self.assertFalse(self.stop.stop_all_viewers())
        self.assertEqual((viewer.stops, viewer.frame), (0, 100))

    def test_playing_backwards_is_playing(self):
        viewer = self.viewer("sequenceviewer.1", current=True)
        viewer.speed = -1
        self.assertTrue(self.stop.stop_all_viewers())
        self.assertEqual(viewer.speed, 0)

    def test_every_viewer_stops_not_only_the_current(self):
        self.viewer("sequenceviewer.1", current=True, playing=True)
        self.viewer("sequenceviewer.2", playing=True)
        self.viewer("viewer.3", playing=True)
        self.stop.stop_all_viewers()
        self.assertEqual([v.speed for v in self.world.viewers], [0, 0, 0])
        self.assertEqual([v.stops for v in self.world.viewers], [1, 1, 1])

    def test_waits_for_a_late_stop(self):
        viewer = self.viewer("sequenceviewer.1", current=True, playing=True, lag=5)
        self.stop.stop_all_viewers()
        self.assertEqual(viewer.speed, 0)

    def pumps(self):
        """Cada processEvents(): sus argumentos y si hay un cambio marcado."""
        seen, core = [], sys.modules["LGA_NKS_Shared.LGA_QtAdapter_HieroTools"].QtCore.QCoreApplication

        def process(*args):
            seen.append((args[0] if args else None, self.change.in_progress()))
            self.world.process()

        core.processEvents = process
        return seen

    def test_waits_for_a_late_viewer_in_the_background(self):
        self.viewer("sequenceviewer.1", current=True)
        others = [self.viewer("viewer.%d" % n, playing=True, lag=2) for n in (2, 3)]
        seen = self.pumps()
        self.stop.stop_all_viewers()
        self.assertEqual([v.speed for v in others], [0, 0])
        self.assertEqual(set(seen), {(1, True)})  # sin los del usuario y con el cambio marcado
        self.assertFalse(self.change.in_progress())

    def test_a_quiet_viewer_alone_does_not_wait(self):
        self.viewer("sequenceviewer.1", current=True)
        self.viewer("viewer.contactsheet.1").widget.visible = False
        seen = self.pumps()
        self.stop.stop_all_viewers()
        self.assertEqual(seen, [])

    def test_the_background_wait_has_a_limit(self):
        self.viewer("sequenceviewer.1", current=True)
        self.viewer("viewer.2", playing=True, lag=10 ** 6)
        lines, started = [], Clock.now
        self.stop.stop_all_viewers(lines.append)
        self.assertLess(Clock.now - started, 0.2)
        self.assertIn("1 visor(es) de fondo", " ".join(lines))

    def test_the_wait_has_a_limit(self):
        self.viewer("sequenceviewer.1", current=True, playing=True, lag=10 ** 6)
        lines = []
        started = Clock.now
        self.stop.stop_all_viewers(lines.append)
        self.assertLess(Clock.now - started, 1)
        self.assertIn("sigue reproduciendo", " ".join(lines))

    def test_unreadable_speed_still_stops(self):
        viewer = self.viewer("sequenceviewer.1", current=True, playing=True)
        viewer.playbackSpeed = lambda: 1 / 0
        self.stop.stop_all_viewers()
        self.assertEqual(viewer.stops, 1)

    def test_without_viewers_does_not_ask_for_the_current_one(self):
        self.stop.stop_all_viewers()
        self.assertEqual(self.world.current_calls, 0)

    def test_a_hidden_contact_sheet_is_not_an_open_viewer(self):
        self.viewer("viewer.contactsheet.1").widget.visible = False
        self.stop.stop_all_viewers()
        self.assertEqual(self.world.current_calls, 0)

    def test_a_visible_contact_sheet_is_stopped_without_asking_for_the_viewer(self):
        sheet = self.viewer("viewer.contactsheet.1", playing=True)
        self.stop.stop_all_viewers()
        self.assertEqual((sheet.speed, self.world.current_calls), (0, 0))

    def test_hidden_contact_sheet_is_left_alone(self):
        self.viewer("sequenceviewer.1", current=True)
        sheet = self.viewer("viewer.contactsheet.1")
        sheet.widget.visible = False
        self.stop.stop_all_viewers()
        self.assertEqual(sheet.stops, 0)

    def test_viewer_without_the_slot_does_not_break_the_rest(self):
        self.viewer("sequenceviewer.1", current=True)
        self.viewer("viewer.2", methods=())
        last = self.viewer("viewer.3", playing=True)
        self.stop.stop_all_viewers()
        self.assertEqual(last.speed, 0)


class CallersTest(Case):
    def test_close_for_refresh_alone_stops_first(self):
        self.viewer("sequenceviewer.1", current=True)
        self.viewer("sequenceviewer.2", playing=True)
        self.world.add_sheet()
        self.assertEqual(self.sheets.close_for_refresh(), 1)
        self.assert_closed_quiet()

    def run_switch(self):
        switch = self.load("switch_bajo_test", SWITCH)

        class Corte(BaseException):  # el switch atrapa las Exception de cada paso
            pass

        def after_sheets(*_names):
            raise Corte

        switch._close_old_viewer_and_timeline_safe = after_sheets
        with self.assertRaises(Corte):
            switch._switch_to_sequence_impl("105", self.project)

    def test_switch_with_another_viewer_playing(self):
        self.viewer("sequenceviewer.1", current=True)
        self.viewer("sequenceviewer.2", playing=True)
        self.world.add_sheet()
        self.run_switch()
        self.assert_closed_quiet()

    def test_switch_with_a_background_viewer_that_stops_late(self):
        self.viewer("sequenceviewer.1", current=True)
        self.viewer("viewer.2", playing=True, lag=2)
        self.world.add_sheet()
        self.run_switch()
        self.assert_closed_quiet()

    def test_switch_saves_the_frame_where_it_stopped(self):
        viewer = self.viewer("sequenceviewer.1", current=True, playing=True, lag=3)
        self.world.add_sheet()
        self.run_switch()
        self.assert_closed_quiet()
        self.assertGreater(viewer.frame, 100)
        self.assertEqual(self.world.saved_playhead, viewer.frame)

    def test_click_on_the_active_timeline_does_not_stop(self):
        viewer = self.viewer("sequenceviewer.1", current=True, playing=True)
        self.world.add_sheet()
        switch = self.load("switch_bajo_test", SWITCH)
        switch.spreadsheet_columns.refresh = lambda *_a: 0
        self.assertTrue(switch._switch_to_sequence_impl("101", self.project))
        self.assertEqual((viewer.stops, viewer.speed), (0, 1))

    def test_refresh_stops_before_everything(self):
        self.viewer("sequenceviewer.1", current=True, playing=True)
        self.viewer("sequenceviewer.2", playing=True)
        self.world.add_sheet()
        source = WRAP.read_text(encoding="utf-8").replace(
            'debug_logger = setup_debug_logging(script_name="TimelineRefreshWrap")',
            "debug_logger = None")
        wrap = types.ModuleType("wrap_bajo_test")
        wrap.__file__ = str(WRAP)
        exec(compile(source, str(WRAP), "exec"), wrap.__dict__)
        wrap.debug_print = lambda *_a, **_k: None
        steps = self.world.log

        def script(name):
            if name == "LGA_NKS_Timeline_PreCleanup":
                return types.SimpleNamespace(
                    main=lambda: steps.append(("precleanup", [v.speed for v in self.world.viewers])))
            return types.SimpleNamespace(
                main=lambda *_a, before_open=None: before_open and before_open())

        wrap.import_script = script
        wrap.get_timeline_state = lambda *_a: {"zoom_factor": 1}
        sys.modules["hiero.ui"].getTimelineEditor = lambda _s: None
        box = types.ModuleType("LGA_NKS_Shared.LGA_NKS_MessageBox")
        box.show_warning = lambda *_a: None  # la apertura falsa no devuelve un timeline
        sys.modules["LGA_NKS_Shared.LGA_NKS_MessageBox"] = box
        self.sheets.refresh = lambda *_a, **_k: 0
        wrap.main()
        self.assertIn(("precleanup", [0, 0]), steps)
        self.assert_closed_quiet()


if __name__ == "__main__":
    unittest.main()
