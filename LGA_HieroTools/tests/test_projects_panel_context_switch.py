"""Al cambiar entre studio y client, el Projects Panel muestra solo lo del lado activo."""

import gc
import importlib.util
from pathlib import Path
import sys
import tempfile
import types
import unittest
from unittest import mock
import weakref

PANEL_DIR = Path(__file__).resolve().parents[1] / "LGA_NKS_Projects_Panel_py"
ROOTS = {"studio": "T:\\", "client": "N:\\"}
STUDIO, CLIENT = ["PROJA_SUP", "PROJC_SUP"], ["PROJA", "PROJB_Spotting"]


def module(name, **attributes):
    result = types.ModuleType(name)
    result.__dict__.update(attributes)
    return result


class Signal:
    def __init__(self):
        self.slots = []

    def connect(self, slot):
        self.slots.append(slot)

    def emit(self, *args):
        for slot in list(self.slots):
            slot(*args)


class Worker:
    def __init__(self):
        self.signals = types.SimpleNamespace(
            scan_finished=Signal(), error=Signal(), debug_output=Signal()
        )
        if World.current.still_running is not None:
            World.current.still_running.append(self)
        # SimpleNamespace no admite weakref: se mira la de una de sus senales.
        World.current.emitters.append(weakref.ref(self.signals.scan_finished))


class World:
    """Las partes de Hiero y de Qt que tocan ScanManager y TimelineMemory."""

    current = None

    def __init__(self, folder):
        World.current = self
        self.mode = "client"
        self.frozen = False
        self.timers = []
        self.emitters = []
        self.still_running = None  # una lista: los workers siguen vivos en su hilo
        self.projects = []
        self.active = None
        window = types.SimpleNamespace(updatesEnabled=lambda: not self.frozen)
        ui = module(
            "hiero.ui", mainWindow=lambda: window, activeSequence=lambda: self.active,
            currentViewer=lambda: None, getTimelineEditor=lambda _seq: None,
        )
        core = module("hiero.core", projects=lambda: self.projects)
        qt = types.SimpleNamespace(
            QTimer=types.SimpleNamespace(singleShot=lambda _ms, slot: self.timers.append(slot)),
            # El hilo no retiene al worker: es lo que pasa con autoDelete.
            QThreadPool=types.SimpleNamespace(
                globalInstance=lambda: types.SimpleNamespace(start=lambda _worker: None)
            ),
        )
        self.warnings = mock.Mock()
        self.modules = {
            "hiero": module("hiero", ui=ui, core=core), "hiero.ui": ui, "hiero.core": core,
            "LGA_NKS_Shared": module("LGA_NKS_Shared", __path__=[]),
            "LGA_NKS_Shared.LGA_NKS_ContextProfile": module(
                "ctx", get_context_mode=lambda: self.mode
            ),
            "LGA_NKS_Shared.LGA_QtAdapter_HieroTools": module(
                "qt", QtCore=qt, QtWidgets=mock.MagicMock(), is_widget_alive=lambda _w: True,
                without_gc=lambda call, *args: call(*args),
            ),
            "LGA_NKS_Shared.LGA_NKS_HostWindows": module("windows", open_viewers=lambda: []),
            "LGA_NKS_Shared.LGA_NKS_ViewerColor": module("color", valid_frame=lambda value: value),
            "LGA_NKS_Shared.LGA_NKS_MessageBox": module("box", show_warning=self.warnings),
            "LGA_NKS_Projects_Panel_py": module("LGA_NKS_Projects_Panel_py", __path__=[]),
            "LGA_NKS_Projects_Panel_py.LGA_NKS_ProjectsPanel_Logging": module(
                "log", debug_print=lambda *_a, **_k: None
            ),
            "LGA_Projects_Panel_ScanProjects": module(
                "scan",
                get_projects_with_newer_versions=dict,
                get_base_scan_path=lambda: ROOTS[self.mode],
                is_path_under_root=lambda path, root: path.lower().startswith(root.lower()),
            ),
        }
        self.folder = folder

    def load(self, name):
        spec = importlib.util.spec_from_file_location("under_test_" + name, PANEL_DIR / (name + ".py"))
        loaded = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(loaded)
        return loaded

    def run_timers(self):
        pending, self.timers[:] = list(self.timers), []
        for slot in pending:
            slot()


class ContextSwitchTest(unittest.TestCase):
    def setUp(self):
        folder = tempfile.TemporaryDirectory()
        self.addCleanup(folder.cleanup)
        self.world = World(Path(folder.name))
        patch = mock.patch.dict(sys.modules, self.world.modules)
        patch.start()
        self.addCleanup(patch.stop)


class ListTests(ContextSwitchTest):
    def setUp(self):
        super().setUp()
        loaded = self.world.load("LGA_NKS_ScanManager")
        loaded.initialize_scan_dependencies(Worker, lambda *_a: None, lambda: None)
        self.manager = loaded.ScanManager
        self.shown = []
        self.panel = types.SimpleNamespace(
            refresh_button=mock.Mock(), proyectos_encontrados=[], proyectos_abiertos={},
            _listed_context=None,
        )
        self.panel.update_projects_display = lambda: self.shown.append(
            list(self.panel.proyectos_encontrados)
        )
        self.switch("studio")
        self.finish(STUDIO)
        self.assertEqual(self.shown, [STUDIO])

    def switch(self, mode):
        self.world.mode = mode
        self.manager.start_scan(self.panel)

    def finish(self, projects, scan=-1):
        """Llega a la interfaz el resultado de un escaneo cuyo worker ya termino."""
        gc.collect()
        signal = self.world.emitters[scan]()
        self.assertIsNotNone(signal, "Python destruyo las senales: el resultado se pierde")
        signal.emit(projects, {})

    def test_el_resultado_llega_aunque_el_worker_ya_no_exista(self):
        self.switch("client")
        self.finish(CLIENT)
        self.assertEqual(self.shown[-1], CLIENT)

    def test_un_aviso_a_mitad_del_escaneo_no_dibuja_la_lista_del_otro_lado(self):
        self.switch("client")
        self.manager.redisplay(self.panel)
        self.assertEqual(self.shown, [STUDIO])
        self.finish(CLIENT)
        self.manager.redisplay(self.panel)
        self.assertEqual(self.shown, [STUDIO, CLIENT, CLIENT])

    def test_un_aviso_demorado_por_la_ventana_congelada_no_pisa_la_lista_nueva(self):
        self.world.frozen = True
        self.manager.redisplay(self.panel)  # todavia en studio
        self.switch("client")
        self.finish(CLIENT)
        self.world.frozen = False
        self.world.run_timers()
        self.assertEqual(self.panel.proyectos_encontrados, CLIENT)
        self.assertNotIn(STUDIO, self.shown[1:])

    def test_cambio_rapido_con_escaneos_en_curso(self):
        self.world.still_running = []
        for mode in ("client", "studio", "client"):
            self.switch(mode)
        # Los tres terminan despues del ultimo cambio, y en cualquier orden.
        self.finish(CLIENT, scan=-1)
        self.finish(STUDIO, scan=-2)
        self.finish(CLIENT + ["VIEJO"], scan=-3)
        self.assertEqual(self.shown[1:], [CLIENT])

    def test_si_el_escaneo_falla_no_queda_la_lista_del_otro_lado(self):
        self.switch("client")
        self.panel._scan_signals.error.emit("disco")
        self.assertEqual(self.panel.proyectos_encontrados, [])
        self.assertEqual(self.shown[-1], [])
        self.world.warnings.assert_called_once()

    def test_si_falla_un_refresh_del_mismo_lado_la_lista_queda(self):
        self.manager.start_scan(self.panel)
        self.panel._scan_signals.error.emit("disco")
        self.assertEqual(self.panel.proyectos_encontrados, STUDIO)


class TimelineTests(ContextSwitchTest):
    def setUp(self):
        super().setUp()
        self.memory = self.world.load("LGA_NKS_TimelineMemory")
        for name in ("_LOGS_DIR", "_MEMORY_PATH", "_LOG_PATH", "_LAST_SEQUENCES_PATH", "_VIEWS_PATH"):
            path = self.world.folder if name == "_LOGS_DIR" else self.world.folder / name
            setattr(self.memory, name, str(path))

    def open(self, path, name):
        sequence = types.SimpleNamespace(name=lambda: name)
        project = types.SimpleNamespace(
            path=lambda: path, sequences=lambda: [sequence], name=lambda: Path(path).stem
        )
        sequence.project = lambda: project
        self.world.projects.append(project)
        self.world.active = sequence
        return project

    def switch(self, mode):
        self.memory.remember_context(self.world.mode)
        self.world.mode = mode
        return self.memory.recall_context(mode)

    def test_el_timeline_de_studio_no_queda_anotado_como_el_de_client(self):
        self.world.mode = "studio"
        studio = self.open("T:\\VFX-PROJA\\PROJA_SUP\\PROJA_SUP_v129.hrox", "104")
        self.assertIsNone(self.switch("client"))  # nada de client abierto
        self.assertEqual(self.switch("studio"), (studio, "104"))
        self.assertIsNone(self.switch("client"))
        client = self.open("N:\\VFX-PROJB\\PROJB_SUP\\PROJB_Spotting_v40.hrox", "Cut")
        self.assertEqual(self.switch("studio"), (studio, "104"))
        self.assertEqual(self.switch("client"), (client, "Cut"))


class PanelSourceTests(unittest.TestCase):
    def test_el_aviso_de_shotsync_redibuja_sin_pasar_una_lista(self):
        source = (PANEL_DIR.parent / "LGA_NKS_Projects_Panel.py").read_text(encoding="utf-8")
        body = source.split("def _on_local_data_updated", 1)[1].split("\n    def ", 1)[0]
        self.assertIn("ScanManager.redisplay(self)", body)
        self.assertNotIn("on_scan_finished", body)


if __name__ == "__main__":
    unittest.main()
