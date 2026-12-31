"""
Al abrir Hiero nadie espera a ShotSync en el hilo de la interfaz.

El CLI es falso y contesta cuando la prueba lo deja. Los métodos del panel de
Assignees y ScanWorker se cargan del código real, sin Nuke ni Qt.
"""

import ast
import threading
import types
import unittest
from pathlib import Path
from unittest import mock

import studio_pc  # noqa: F401  (deja el pack en sys.path)
import LGA_NKS_Shared.LGA_NKS_ShotSyncCli as cli

ROOT = Path(__file__).resolve().parents[1]
PANEL = ROOT / "LGA_NKS_Assignee_Panel.py"
PROJECTS = ROOT / "LGA_NKS_Projects_Panel.py"
WORKERS = ROOT / "LGA_NKS_Projects_Panel_py" / "LGA_NKS_Workers.py"
ANSWER = cli.ShotSyncSessionInfo(ok=True, db_path=r"C:\A\pipesync.db", cache_dir=r"C:\A")


class SlowCli(unittest.TestCase):
    """Un CLI que no contesta hasta que se llama a answer()."""

    def setUp(self):
        cli.invalidate_session_cache()
        self.addCleanup(cli.invalidate_session_cache)
        self.go, self.threads, self.error = threading.Event(), [], None

        def info(**_kwargs):
            self.threads.append(threading.current_thread())
            if not self.go.wait(5):
                raise AssertionError("la consulta quedó esperando")
            if self.error:
                raise self.error
            return ANSWER

        patch = mock.patch.object(cli, "get_session_info", side_effect=info)
        patch.start()
        self.addCleanup(patch.stop)
        self.addCleanup(self.answer)

    def answer(self):
        self.go.set()
        thread = cli._snapshot_refresh_threads.get("studio")
        if thread is not None:
            thread.join(5)


class PrefetchTest(SlowCli):
    def test_no_espera_y_consulta_una_sola_vez_en_otro_hilo(self):
        self.assertFalse(cli.prefetch_session_snapshot())
        self.assertFalse(cli.prefetch_session_snapshot())
        self.assertFalse(cli.session_snapshot_ready())
        self.answer()
        self.assertTrue(cli.session_snapshot_ready())
        self.assertTrue(cli.prefetch_session_snapshot())
        self.assertEqual(cli.get_session_paths()["db_path"], ANSWER.db_path)
        self.assertEqual(len(self.threads), 1)
        self.assertIsNot(self.threads[0], threading.main_thread())

    def test_quien_la_necesita_antes_espera_la_misma_consulta(self):
        cli.prefetch_session_snapshot()
        threading.Timer(0.05, self.go.set).start()
        self.assertEqual(cli.get_session_paths()["db_path"], ANSWER.db_path)
        self.assertEqual(len(self.threads), 1)

    def test_si_falla_da_el_mismo_error_sin_volver_a_preguntar(self):
        self.error = cli.ShotSyncCliError("down", error_code="timeout")
        cli.prefetch_session_snapshot()
        self.answer()
        self.assertTrue(cli.session_snapshot_ready())
        with self.assertRaises(cli.ShotSyncCliError) as caught:
            cli.get_session_paths()
        self.assertIs(caught.exception, self.error)
        self.assertEqual(len(self.threads), 1)

    def test_sin_hilo_se_consulta_como_siempre(self):
        with mock.patch.object(cli.threading.Thread, "start", side_effect=RuntimeError):
            self.assertTrue(cli.prefetch_session_snapshot())
        self.go.set()
        self.assertEqual(cli.get_session_paths()["db_path"], ANSWER.db_path)
        self.assertEqual(self.threads, [threading.main_thread()])


class Timer:
    def __init__(self, _parent):
        self.running, self.timeout = False, types.SimpleNamespace(connect=self._connect)

    def _connect(self, slot):
        self.slot = slot

    def setInterval(self, _ms):
        pass

    def start(self):
        self.running = True

    def stop(self):
        self.running = False


def panel_class(names):
    """AssigneePanel sólo con los métodos que se prueban."""
    tree = ast.parse(PANEL.read_text(encoding="utf-8"))
    panel = next(n for n in tree.body if getattr(n, "name", "") == "AssigneePanel")
    panel.bases = []
    panel.body = [n for n in panel.body if getattr(n, "name", "") in names]
    space = {
        "QtCore": types.SimpleNamespace(QTimer=Timer), "SESSION_POLL_MS": 100,
        "debug_print": lambda *_a, **_k: None, "MODE_CLIENT": "client",
        "prefetch_session_snapshot": cli.prefetch_session_snapshot,
        "session_snapshot_ready": cli.session_snapshot_ready}
    exec(compile(ast.Module(body=[panel], type_ignores=[]), str(PANEL), "exec"), space)
    return space["AssigneePanel"], space


class AssigneePanelTest(SlowCli):
    def open_panel(self, on_disk, real):
        cls, space = panel_class({"_first_users", "_check_session", "is_client_context",
                                  "build_buttons", "_show_users"})
        space["load_flow_users_without_waiting"] = lambda: list(on_disk)

        def load():
            self.assertTrue(cli.session_snapshot_ready(), "leyó la base real antes de tiempo")
            return list(real)

        panel = cls()
        panel.context_mode, panel.fixed_buttons, panel.shown = "studio", ["Get", "Clear"], []
        panel.load_users_from_config = load
        panel.create_user_buttons = lambda: list(panel.users)
        panel.create_buttons = lambda: panel.shown.append(list(panel.buttons))
        panel.adjust_columns_on_resize = lambda: None
        panel.users = panel._first_users()
        panel.buttons = panel.build_buttons()
        panel.create_buttons()
        return panel

    def test_misma_base_no_se_rearma(self):
        panel = self.open_panel(["Ana", "Beto"], ["Ana", "Beto"])
        panel._check_session()
        self.assertTrue(panel._session_timer.running)
        self.answer()
        panel._check_session()
        self.assertFalse(panel._session_timer.running)
        self.assertEqual(panel.shown, [["Get", "Clear", "Ana", "Beto"]])

    def test_otra_base_reemplaza_la_lista_entera(self):
        panel = self.open_panel(["Ana"], ["Ana", "Beto"])
        self.answer()
        panel._check_session()
        self.assertEqual(panel.shown, [["Get", "Clear", "Ana"], ["Get", "Clear", "Ana", "Beto"]])

    def test_sin_base_no_muestra_una_parte(self):
        for real in (["Ana"], []):  # con [] quedan los dos botones fijos, como siempre
            with self.subTest(real=real):
                panel = self.open_panel([], real)
                self.answer()
                panel._check_session()
                self.assertEqual(panel.shown, [[], ["Get", "Clear"] + real])
                cli.invalidate_session_cache()
                self.go.clear()

    def test_si_paso_a_client_no_toca_nada(self):
        panel = self.open_panel(["Ana"], ["Beto"])
        self.answer()
        panel.context_mode = "client"
        panel._check_session()
        self.assertEqual(len(panel.shown), 1)
        self.assertFalse(panel._session_timer.running)

    def test_con_la_respuesta_ya_lista_abre_como_siempre(self):
        self.go.set()
        cli.get_session_paths()
        panel = self.open_panel(["Ana"], ["Beto"])
        self.assertIsNone(getattr(panel, "_session_timer", None))
        self.assertEqual(panel.shown, [["Get", "Clear", "Beto"]])


class ProjectsPanelTest(SlowCli):
    def test_al_crearse_no_lee_los_colores(self):
        tree = ast.parse(PROJECTS.read_text(encoding="utf-8"))
        panel = next(n for n in tree.body if getattr(n, "name", "") == "ProjectsPanel")

        def calls(method):
            body = next(n for n in panel.body if getattr(n, "name", "") == method)
            return {n.func.id for n in ast.walk(body)
                    if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)}

        self.assertNotIn("load_project_colors", calls("__init__"))
        self.assertIn("load_project_colors", calls("update_projects_display"))

    def scan(self, client=False):
        tree = ast.parse(WORKERS.read_text(encoding="utf-8"))
        body = [n for n in tree.body if getattr(n, "name", "") in ("_wait_for_session", "ScanWorker")]
        events = []
        space = {
            "QtCore": types.SimpleNamespace(QRunnable=object), "is_client_context": lambda: client,
            "get_session_snapshot": cli.get_session_snapshot, "debug_print": lambda *_a: None,
            "scan_projects_on_disk": lambda _p: ["p"], "get_open_projects_info": lambda _p: {}}
        signal = lambda name: types.SimpleNamespace(
            emit=lambda *_a: events.append((name, cli.session_snapshot_ready() and bool(self.threads))))
        space["WorkerSignals"] = lambda: types.SimpleNamespace(
            scan_finished=signal("listo"), error=signal("error"), debug_output=signal("log"))
        exec(compile(ast.Module(body=body, type_ignores=[]), str(WORKERS), "exec"), space)
        space["ScanWorker"]("T:/").run()
        return events

    def test_el_escaneo_entrega_la_lista_con_la_respuesta_ya_lista(self):
        for self.error in (None, cli.ShotSyncCliError("down")):
            with self.subTest(error=self.error):
                cli.invalidate_session_cache()
                self.go.clear()
                cli.prefetch_session_snapshot()
                threading.Timer(0.05, self.go.set).start()
                self.assertEqual(self.scan(), [("listo", True), ("log", True)])

    def test_en_client_no_se_pregunta(self):
        self.assertEqual([name for name, _ready in self.scan(client=True)], ["listo", "log"])
        self.assertEqual(self.threads, [])


if __name__ == "__main__":
    unittest.main()
