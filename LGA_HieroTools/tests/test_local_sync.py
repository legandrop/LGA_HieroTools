"""La base local de ShotSync, al día antes de leerla (LGA_NKS_LocalSync).

El caso que originó esto: una PC con PipeSync al día y ShotSync instalada pero
sin usar. El pack elegía ShotSync porque su base existía, y el Pull no mostraba
los publish del equipo.
"""

import ast
import sys
import threading
import time
import types
import unittest
from datetime import datetime
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import studio_pc
from client_pc import ClientPC
from studio_pc import DAY, MINUTE, PIPESYNC, SHOTSYNC, StudioPC, ctx, local_sync, write_base

from LGA_NKS_Shared import LGA_NKS_ProjectBackend as project_backend
from LGA_NKS_Shared.LGA_NKS_PipeSyncPaths import get_pipesync_db_path

ERRORS = (
    "not_signed_in", "device_pending", "network", "timeout", "app_outdated", "sync_busy",
    "session_init_failed", "sync_failed", "permission_denied",
)


class AutomaticChoiceTests(unittest.TestCase):
    """Nadie eligió la app a mano."""

    def test_shotsync_vieja_y_sin_sesion_se_lee_pipesync_y_se_avisa(self):
        with StudioPC(pipesync=5 * MINUTE, shotsync=10 * DAY) as pc:
            pc.cli.answer = "not_signed_in"
            pc.refresh()
            self.assertEqual(ctx.get_backend_mode(), PIPESYNC)
            self.assertEqual(get_pipesync_db_path(), str(pc.pipesync_db))
            notice = local_sync.panel_notice()
            self.assertIn("Using PipeSync data from", notice.text)
            self.assertIn("not signed in", notice.text)
            self.assertEqual(notice.actions, ("open_shotsync",))

    def test_shotsync_vieja_se_pone_al_dia_y_se_sigue_con_ella(self):
        with StudioPC(pipesync=5 * MINUTE, shotsync=10 * DAY) as pc:
            data = pc.refresh()
            self.assertEqual(len(pc.cli.calls), 1)
            call = pc.cli.calls[0]
            self.assertEqual((call["action"], call["context"], call["env"]),
                             ("sync.run", "studio", "studio"))
            # No se corta antes de lo que ShotSync puede tardar en cerrar las bases.
            self.assertGreaterEqual(call["timeout"], call["asked_ms"] / 1000.0 + 60)
            self.assertEqual(data.error, "")
            self.assertEqual(ctx.get_backend_mode(), SHOTSYNC)
            self.assertIsNone(local_sync.panel_notice())

    def test_con_la_base_al_dia_no_se_pide_nada(self):
        with StudioPC(pipesync=5 * MINUTE, shotsync=2 * MINUTE) as pc:
            pc.refresh()
            self.assertEqual(pc.cli.calls, [])
            # Un Pull compara estados: a los 2 minutos ya la quiere más nueva.
            pc.refresh(local_sync.PULL_MAX_AGE_SEC)
            self.assertEqual(len(pc.cli.calls), 1)

    def test_si_falla_pero_pipesync_no_esta_mas_nueva_sigue_shotsync(self):
        with StudioPC(pipesync=3 * DAY, shotsync=2 * DAY) as pc:
            pc.cli.answer = "network"
            pc.refresh()
            self.assertEqual(ctx.get_backend_mode(), SHOTSYNC)
            notice = local_sync.panel_notice()
            self.assertIn("ShotSync data is from", notice.text)
            self.assertIn("could not be reached", notice.text)
            self.assertEqual(notice.actions, ())

    def test_con_menos_de_dos_vueltas_de_sync_de_diferencia_gana_shotsync(self):
        with StudioPC(pipesync=1 * MINUTE, shotsync=25 * MINUTE) as pc:
            pc.cli.answer = "network"
            pc.refresh()
            self.assertEqual(ctx.get_backend_mode(), SHOTSYNC)

    def test_cuando_vuelve_a_sincronizar_se_vuelve_a_shotsync(self):
        with StudioPC(pipesync=5 * MINUTE, shotsync=10 * DAY) as pc:
            pc.cli.answer = "not_signed_in"
            pc.refresh()
            self.assertEqual(ctx.get_backend_mode(), PIPESYNC)
            self.assertTrue(local_sync.uses_shotsync())  # se sigue intentando
            pc.cli.answer = ""
            pc.refresh(by_user=True)
            self.assertEqual(ctx.get_backend_mode(), SHOTSYNC)
            self.assertIsNone(local_sync.panel_notice())

    def test_una_cuenta_sin_proyectos_no_deja_a_nadie_sin_datos(self):
        with StudioPC(pipesync=3 * DAY, shotsync=None) as pc:
            write_base(pc.shotsync_db, 10 * DAY, projects=())
            pc.cli.projects = ()
            pc.refresh()
            self.assertEqual(ctx.get_backend_mode(), PIPESYNC)
            self.assertIn("no projects", local_sync.panel_notice().text)

    def test_solo_con_pipesync_no_cambia_nada(self):
        with StudioPC(pipesync=10 * DAY, installed=False) as pc:
            pc.refresh()
            self.assertEqual(pc.cli.calls, [])
            self.assertEqual(ctx.get_backend_mode(), PIPESYNC)
            self.assertIsNone(local_sync.panel_notice())

    def test_pc_nueva_solo_con_shotsync(self):
        with StudioPC() as pc:
            self.assertEqual(ctx.get_backend_mode(), SHOTSYNC)
            pc.cli.answer = "not_signed_in"
            pc.refresh()
            notice = local_sync.panel_notice()
            self.assertIn("no data on this computer yet", notice.text)
            self.assertEqual(notice.actions, ("open_shotsync",))
            pc.cli.answer = ""
            pc.refresh(by_user=True)
            self.assertTrue(pc.shotsync_db.is_file())
            self.assertEqual(ctx.get_backend_mode(), SHOTSYNC)
            self.assertIsNone(local_sync.panel_notice())

    def test_shotsync_desinstalada_que_dejo_su_base(self):
        with StudioPC(pipesync=5 * MINUTE, shotsync=10 * DAY, installed=False) as pc:
            pc.refresh()
            self.assertEqual(ctx.get_backend_mode(), PIPESYNC)
            self.assertIn("not installed", local_sync.panel_notice().text)


class ChosenByHandTests(unittest.TestCase):
    """La persona eligió con el botón: se respeta y, si conviene la otra, se avisa."""

    def test_eligio_shotsync(self):
        with StudioPC(pipesync=5 * MINUTE, shotsync=10 * DAY, chosen="ShotSync") as pc:
            pc.cli.answer = "not_signed_in"
            pc.refresh()
            self.assertEqual(ctx.get_backend_mode(), SHOTSYNC)
            notice = local_sync.panel_notice()
            self.assertIn("ShotSync data is from", notice.text)
            self.assertIn("PipeSync has newer data", notice.text)
            self.assertEqual(notice.actions, ("open_shotsync", "use_pipesync"))

    def test_eligio_pipesync(self):
        with StudioPC(pipesync=10 * DAY, shotsync=5 * MINUTE, chosen="PipeSync") as pc:
            pc.refresh()
            self.assertEqual(pc.cli.calls, [])
            self.assertEqual(ctx.get_backend_mode(), PIPESYNC)
            notice = local_sync.panel_notice()
            self.assertIn("ShotSync has newer data", notice.text)
            self.assertEqual(notice.actions, ("use_shotsync",))

    def use_other_app(self, pc):
        """`Use PipeSync` o `Use ShotSync` en el aviso del Projects Panel."""
        method = panel_method("LGA_NKS_Projects_Panel.py", "on_use_other_app_clicked", {})
        panel = mock.MagicMock()
        panel.set_backend_mode = lambda backend: ctx.write_backend_mode(backend, ini_path=pc.ini)
        method(panel)

    def test_los_botones_del_aviso_no_dejan_nada_elegido_a_mano(self):
        # Quien lee PipeSync porque ShotSync no se pudo actualizar tiene que volver
        # solo a ShotSync: elegida a mano, se quedaba en PipeSync para siempre.
        with StudioPC(pipesync=5 * MINUTE, shotsync=10 * DAY, chosen="ShotSync") as pc:
            pc.cli.answer = "not_signed_in"
            pc.refresh()
            self.use_other_app(pc)
            self.assertEqual(ctx.get_chosen_backend(), "")
            self.assertEqual(ctx.get_context_mode(), "studio")
            self.assertEqual(ctx.get_backend_mode(), PIPESYNC)
            self.assertIn("Using PipeSync data", local_sync.panel_notice().text)
            pc.cli.answer = ""
            pc.refresh(by_user=True)
            self.assertEqual(ctx.get_backend_mode(), SHOTSYNC)
        with StudioPC(pipesync=10 * DAY, shotsync=5 * MINUTE, chosen="PipeSync") as pc:
            pc.refresh()
            self.use_other_app(pc)
            self.assertEqual(ctx.get_chosen_backend(), "")
            self.assertEqual(ctx.get_backend_mode(), SHOTSYNC)

    def test_eligio_pipesync_y_esta_al_dia(self):
        with StudioPC(pipesync=5 * MINUTE, shotsync=1 * MINUTE, chosen="PipeSync") as pc:
            pc.refresh()
            self.assertIsNone(local_sync.panel_notice())

    def test_eligio_pipesync_y_despues_se_la_sacaron(self):
        with StudioPC(shotsync=1 * MINUTE, chosen="PipeSync") as pc:
            self.assertEqual(ctx.get_backend_mode(), SHOTSYNC)
            pc.refresh()
            self.assertIsNone(local_sync.panel_notice())


class WhoCanChooseTests(unittest.TestCase):
    """El botón PipeSync | ShotSync sale sólo si hay con qué elegir."""

    def test_hace_falta_tener_las_dos(self):
        with StudioPC(pipesync=1 * MINUTE, shotsync=1 * MINUTE):
            self.assertTrue(ctx.can_choose_backend())
        with StudioPC(shotsync=1 * MINUTE):
            self.assertFalse(ctx.can_choose_backend())
        with StudioPC(pipesync=1 * MINUTE):
            self.assertFalse(ctx.can_choose_backend())

    def test_quien_eligio_shotsync_sin_base_puede_volver(self):
        with StudioPC(pipesync=1 * MINUTE, chosen="ShotSync"):
            self.assertTrue(ctx.can_choose_backend())


class AskingShotSyncTests(unittest.TestCase):
    """Cuántas veces se le pide, y qué se hace con cada respuesta."""

    def test_tras_un_fallo_solo_insiste_si_lo_pide_la_persona(self):
        with StudioPC(pipesync=5 * MINUTE, shotsync=10 * DAY) as pc:
            pc.cli.answer = "network"
            pc.refresh()
            pc.refresh()
            self.assertEqual(len(pc.cli.calls), 1)
            self.assertEqual(ctx.get_backend_mode(), PIPESYNC)
            pc.refresh(by_user=True)
            self.assertEqual(len(pc.cli.calls), 2)

    def test_una_shotsync_anterior_no_molesta(self):
        with StudioPC(pipesync=5 * MINUTE, shotsync=10 * MINUTE) as pc:
            pc.cli.answer = "unknown_command"
            for _ in range(3):
                pc.refresh(by_user=True)
            self.assertEqual(ctx.get_backend_mode(), SHOTSYNC)
            self.assertIsNone(local_sync.panel_notice())

    def test_una_shotsync_anterior_cerrada_hace_rato_si_se_avisa(self):
        with StudioPC(pipesync=10 * DAY, shotsync=2 * DAY) as pc:
            pc.cli.answer = "unknown_command"
            pc.refresh()
            self.assertEqual(ctx.get_backend_mode(), SHOTSYNC)
            notice = local_sync.panel_notice()
            self.assertIn("Open ShotSync", notice.text)
            self.assertEqual(notice.actions, ("open_shotsync",))
        with StudioPC(pipesync=5 * MINUTE, shotsync=2 * DAY) as pc:
            pc.cli.answer = "unknown_command"
            pc.refresh()
            self.assertEqual(ctx.get_backend_mode(), PIPESYNC)

    def test_una_shotsync_anterior_abierta_se_actualiza_sola(self):
        # Con el sync en vivo no anota nada mientras no cambie nada: su última
        # hora puede ser de ayer y estar al día. PipeSync anota cada 15 minutos.
        with StudioPC(pipesync=5 * MINUTE, shotsync=1 * DAY) as pc:
            pc.cli.answer = "unknown_command"
            pc.app_open = True
            pc.refresh()
            self.assertEqual(ctx.get_backend_mode(), SHOTSYNC)
            self.assertIsNone(local_sync.panel_notice())
            self.assertEqual(
                local_sync.data_note(project_backend.resolve_project_backend("")), ""
            )

    def test_una_shotsync_anterior_que_pierde_la_sesion_se_nota_aunque_este_abierta(self):
        # La 1.10 contesta `unknown_command` con la sesión iniciada y `not_signed_in` sin ella.
        with StudioPC(pipesync=5 * MINUTE, shotsync=2 * DAY) as pc:
            pc.app_open = True
            for answer, backend in (
                ("unknown_command", SHOTSYNC),
                ("not_signed_in", PIPESYNC),
                ("unknown_command", SHOTSYNC),
            ):
                pc.cli.answer = answer
                pc.refresh(by_user=True)
                self.assertEqual(ctx.get_backend_mode(), backend, answer)
                notice = local_sync.panel_notice()
                if backend == SHOTSYNC:
                    self.assertIsNone(notice)
                else:
                    self.assertIn("not signed in", notice.text)
                    self.assertEqual(notice.actions, ("open_shotsync",))

    def test_si_no_contesto_la_vez_siguiente_se_espera_menos(self):
        # Sin red cada Pull esperaría el plazo entero para terminar igual.
        with StudioPC(pipesync=5 * MINUTE, shotsync=10 * DAY) as pc:
            self.assertEqual(local_sync._wait_sec("studio"), local_sync.WAIT_SEC)
            for answer in ("network", "timeout"):
                pc.cli.answer = answer
                pc.refresh(by_user=True)
                self.assertLess(local_sync._wait_sec("studio"), local_sync.WAIT_SEC / 2)
                self.assertEqual(local_sync._wait_sec("client"), local_sync.WAIT_SEC)
            # Ingresar se arregla en la app, y ShotSync lo contesta enseguida.
            pc.cli.answer = "not_signed_in"
            pc.refresh(by_user=True)
            self.assertEqual(local_sync._wait_sec("studio"), local_sync.WAIT_SEC)

    def test_ningun_aviso_muestra_el_codigo(self):
        for code in ERRORS:
            with self.subTest(code=code), StudioPC(pipesync=5 * MINUTE, shotsync=10 * DAY) as pc:
                pc.cli.answer = code
                data = pc.refresh()
                self.assertEqual(data.error, code)
                self.assertIn(code, data.detail)  # queda para el log
                self.assertEqual(ctx.get_backend_mode(), PIPESYNC)
                text = local_sync.panel_notice().text
                self.assertNotIn(code, text)
                self.assertNotIn("_", text)

    def test_dos_pedidos_juntos_hacen_un_solo_sync(self):
        for answer in ("", "network"):
            with self.subTest(answer=answer), StudioPC(pipesync=1 * DAY, shotsync=10 * DAY) as pc:
                pc.cli.answer = answer
                pc.cli.delay = 0.4
                found = []

                def ask(max_age):
                    found.append(local_sync._collect("studio", True, max_age, True))

                first = threading.Thread(target=ask, args=(local_sync.PANEL_MAX_AGE_SEC,))
                second = threading.Thread(target=ask, args=(local_sync.PULL_MAX_AGE_SEC,))
                first.start()
                time.sleep(0.1)
                second.start()
                first.join(10)
                second.join(10)
                self.assertEqual(len(pc.cli.calls), 1)
                self.assertEqual([data.error for data in found], [answer, answer])

    def test_consultar_el_backend_no_abre_ninguna_base(self):
        with StudioPC(pipesync=5 * MINUTE, shotsync=10 * DAY) as pc:
            pc.cli.answer = "network"
            pc.refresh()
            with mock.patch("sqlite3.connect", side_effect=AssertionError("abrió una base")):
                for _ in range(50):
                    self.assertEqual(ctx.get_backend_mode(), PIPESYNC)


class RunningOperationTests(unittest.TestCase):
    def test_una_operacion_en_curso_termina_con_la_app_con_la_que_empezo(self):
        with StudioPC(pipesync=5 * MINUTE, shotsync=10 * DAY) as pc:
            pc.cli.answer = "not_signed_in"
            target = project_backend.resolve_project_backend("PROJA")
            self.assertEqual(target.backend, SHOTSYNC)
            with project_backend.project_scope(target):
                pc.refresh()  # la elección automática pasa a PipeSync
                self.assertEqual(ctx.get_configured_backend_mode(), PIPESYNC)
                self.assertEqual(ctx.get_backend_mode(), SHOTSYNC)
                self.assertEqual(get_pipesync_db_path(), str(pc.shotsync_db))
                self.assertEqual(ctx.get_pipesync_profile_folder(), "ShotSync")
                # Lo que se resuelve adentro hereda la misma app.
                self.assertEqual(
                    project_backend.resolve_project_backend("PROJA").backend, SHOTSYNC
                )
            self.assertEqual(ctx.get_backend_mode(), PIPESYNC)

    def test_tambien_si_se_toca_el_boton_en_el_medio(self):
        with StudioPC(pipesync=1 * MINUTE, shotsync=1 * MINUTE) as pc:
            with project_backend.project_scope(project_backend.resolve_project_backend("PROJA")):
                pc.choose("PipeSync")
                self.assertEqual(ctx.get_backend_mode(), SHOTSYNC)
            self.assertEqual(ctx.get_backend_mode(), PIPESYNC)


class PullNoteTests(unittest.TestCase):
    """La línea que lleva la ventana del Pull si comparó contra datos viejos."""

    def note(self):
        return local_sync.data_note(project_backend.resolve_project_backend(""))

    def test_al_dia_no_dice_nada(self):
        with StudioPC(pipesync=5 * MINUTE, shotsync=0) as pc:
            pc.refresh(local_sync.PULL_MAX_AGE_SEC)
            self.assertEqual(self.note(), "")

    def test_si_no_se_pudo_actualizar_dice_de_cuando_es_y_por_que(self):
        with StudioPC(pipesync=10 * DAY, shotsync=2 * DAY) as pc:
            pc.cli.answer = "network"
            pc.refresh(local_sync.PULL_MAX_AGE_SEC, by_user=True)
            self.assertIn("ShotSync data is from", self.note())
            self.assertIn("could not be reached", self.note())

    def test_si_se_uso_pipesync_lo_dice(self):
        with StudioPC(pipesync=5 * MINUTE, shotsync=10 * DAY) as pc:
            pc.cli.answer = "not_signed_in"
            pc.refresh(local_sync.PULL_MAX_AGE_SEC, by_user=True)
            self.assertIn("Using PipeSync data", self.note())

    def test_si_todavia_se_esta_actualizando_tambien(self):
        with StudioPC(pipesync=10 * DAY, shotsync=2 * DAY):
            local_sync._state.updating.append("studio")
            self.assertIn("still updating", self.note())


def panel_method(file_name, name, namespace):
    """Un método de un panel, sin cargar el panel entero (importa hiero y Qt)."""
    path = Path(__file__).resolve().parents[1] / file_name
    tree = ast.parse(path.read_text(encoding="utf-8-sig"))
    method = next(
        node for cls in tree.body if isinstance(cls, ast.ClassDef)
        for node in cls.body if isinstance(node, ast.FunctionDef) and node.name == name
    )
    exec(compile(ast.Module(body=[method], type_ignores=[]), str(path), "exec"), namespace)
    return namespace[name]


class Button:
    def __init__(self):
        self.label, self.enabled = "Flow Pull", True

    def text(self):
        return self.label

    def setText(self, text):
        self.label = text

    def setEnabled(self, enabled):
        self.enabled = enabled


class PullButtonTests(unittest.TestCase):
    """El botón Flow Pull espera a que la base esté al día, y corre siempre."""

    def press(self):
        """(botón, Pulls corridos, pedidos de sync) después de un click."""
        method = panel_method(
            "LGA_NKS_Flow_Panel.py", "pull_when_updated",
            {
                "local_sync": local_sync,
                "is_widget_alive": lambda _widget: True,
                "resolve_timeline_backend": lambda: project_backend.resolve_project_backend(""),
            },
        )
        button, pulls, requests = Button(), [], []
        with mock.patch.object(
            local_sync, "request_update", lambda age, **kwargs: requests.append((age, kwargs))
        ):
            method(object(), button, lambda: pulls.append(ctx.get_backend_mode()))
        return button, pulls, requests

    def test_con_la_base_al_dia_corre_ya(self):
        with StudioPC(pipesync=1 * MINUTE, shotsync=10):
            button, pulls, requests = self.press()
            self.assertEqual((pulls, requests), ([SHOTSYNC], []))
            self.assertTrue(button.enabled)

    def test_con_la_base_vieja_espera_y_despues_corre(self):
        with StudioPC(pipesync=1 * MINUTE, shotsync=3 * MINUTE):
            button, pulls, requests = self.press()
            age, options = requests[0]
            self.assertEqual(age, local_sync.PULL_MAX_AGE_SEC)
            self.assertTrue(options["by_user"])
            self.assertEqual((pulls, button.enabled), ([], False))
            options["on_start"]()
            self.assertEqual(button.label, "Updating...")
            options["on_done"]()
            self.assertEqual((button.label, button.enabled), ("Flow Pull", True))
            self.assertEqual(pulls, [SHOTSYNC])

    def test_leyendo_pipesync_no_se_demora_y_se_insiste_de_fondo(self):
        with StudioPC(pipesync=5 * MINUTE, shotsync=10 * DAY) as pc:
            pc.cli.answer = "not_signed_in"
            pc.refresh()
            _button, pulls, requests = self.press()
            self.assertEqual(pulls, [PIPESYNC])
            self.assertEqual(len(requests), 1)
            self.assertNotIn("on_done", requests[0][1])

    def test_solo_con_pipesync_es_como_siempre(self):
        with StudioPC(pipesync=10 * DAY, installed=False):
            _button, pulls, requests = self.press()
            self.assertEqual((pulls, requests), ([PIPESYNC], []))


class ProjectsPanelTests(unittest.TestCase):
    """Lo que hace el Projects Panel cada vez que se sabe algo de las bases."""

    def tell(self, updating):
        """Los métodos del panel que se llamaron."""
        method = panel_method(
            "LGA_NKS_Projects_Panel.py", "_on_local_data_updated",
            {
                "local_sync": local_sync,
                "is_widget_alive": lambda _widget: True,
                "get_context_mode": lambda: "studio",
                "load_project_colors": lambda: None,
                "debug_print": lambda *_args: None,
                "PROJECT_COLORS": {},
            },
        )
        panel = mock.MagicMock()
        with mock.patch.object(local_sync, "is_updating", lambda *_args: updating):
            method(panel, "studio")
        return [call[0] for call in panel.method_calls]

    def test_si_se_dejo_de_esperar_muestra_ya_que_base_se_lee(self):
        # El sync puede tardar bastante más en terminar o en darse por vencido.
        for updating in (True, False):
            with self.subTest(updating=updating):
                called = self.tell(updating)
                self.assertIn("_refresh_backend_toggle", called)
                self.assertIn("_refresh_data_notice", called)

    def test_recien_cambiado_el_contexto_la_lista_del_otro_no_cuenta(self):
        method = panel_method(
            "LGA_NKS_Projects_Panel.py", "_refresh_data_notice",
            {"local_sync": local_sync, "get_context_mode": lambda: "client"},
        )
        panel = mock.MagicMock(proyectos_encontrados=[{"vfx_folder": "VFX-PROJA"}])
        for listed, projects in (("studio", []), (None, []), ("client", ["VFX-PROJA"])):
            with self.subTest(listed=listed), \
                 mock.patch.object(local_sync, "panel_notice", return_value=None) as notice:
                panel._listed_context = listed
                method(panel)
                notice.assert_called_once_with(projects=projects)


class ClientTests(unittest.TestCase):
    """En client cada proyecto tiene su app: ShotSync se pone al día y nunca se cambia de base."""

    def setUp(self):
        self.studio = False  # si en esta PC ShotSync se usa también en studio
        patch = mock.patch.object(local_sync._ctx, "_has_local_shotsync_db", lambda: self.studio)
        patch.start()
        self.addCleanup(patch.stop)

    def collect(self, pc, answer=""):
        cli = studio_pc.FakeShotSync(pc.db_path(project_backend.SHOTSYNC))
        cli.answer = answer
        studio_pc.reset_local_sync()
        self.addCleanup(studio_pc.reset_local_sync)
        with mock.patch("subprocess.run", cli):
            data = local_sync._collect(
                "client", local_sync.uses_shotsync(), local_sync.PULL_MAX_AGE_SEC, True
            )
        local_sync._apply(data)
        return cli, data

    def test_se_pide_el_sync_del_lado_client(self):
        with ClientPC() as pc:
            pc.install(project_backend.SHOTSYNC, projects=["PROJA"])
            write_base(pc.db_path(project_backend.SHOTSYNC), 3 * DAY)
            cli, data = self.collect(pc)
            self.assertEqual([(c["context"], c["env"]) for c in cli.calls], [("client", "client")])
            self.assertEqual(data.error, "")
            self.assertIsNone(local_sync.panel_notice())

    def test_si_falla_no_se_pasa_a_pipesync(self):
        with ClientPC() as pc:
            pc.install(project_backend.PIPESYNC, projects=["PROJB"])
            pc.install(project_backend.SHOTSYNC, projects=["PROJA"])
            write_base(pc.db_path(project_backend.PIPESYNC), 1 * MINUTE, ["PROJB"])
            write_base(pc.db_path(project_backend.SHOTSYNC), 3 * DAY, ["PROJA"])
            self.collect(pc, "not_signed_in")
            pc.refresh()
            target = project_backend.resolve_project_backend("PROJA")
            self.assertEqual((target.backend, target.certain), (SHOTSYNC, True))
            notice = local_sync.panel_notice(projects=["VFX-PROJA", "VFX-PROJB"])
            self.assertIn("ShotSync data is from", notice.text)
            self.assertEqual(notice.actions, ("open_shotsync",))
            self.assertIn("not signed in", local_sync.data_note(target))
            # El otro proyecto lee su base, que no tiene nada que ver con esto.
            other = project_backend.resolve_project_backend("PROJB")
            self.assertEqual(local_sync.data_note(other), "")

    def without_session(self, pc, projects=(), studio=False):
        """El aviso con PipeSync Client al dia y ShotSync sin ingresar en client."""
        pc.install(project_backend.PIPESYNC, projects=["PROJB"])
        pc.install(project_backend.SHOTSYNC)
        self.collect(pc, "not_signed_in")
        pc.refresh()
        self.studio = studio
        return local_sync.panel_notice(projects=projects)

    def test_si_nada_de_la_lista_depende_de_shotsync_no_se_avisa(self):
        with ClientPC() as pc:
            self.assertIsNone(self.without_session(pc, ["VFX-PROJB"], studio=True))
            self.assertIsNone(local_sync.panel_notice())  # todavia sin lista

    def test_un_proyecto_que_no_esta_en_ninguna_app_se_nombra(self):
        with ClientPC() as pc:
            notice = self.without_session(pc, ["VFX-PROJB", "VFX-PROJZ"], studio=True)
            self.assertEqual(
                notice.sentences,
                (
                    "PROJZ is not in PipeSync Client.",
                    "If it is in ShotSync, sign in there on the Client side.",
                ),
            )
            self.assertEqual(notice.actions, ("open_shotsync",))
            self.assertNotIn("PROJB", notice.text)

    def test_a_quien_no_usa_studio_no_se_le_nombra_el_lado(self):
        with ClientPC() as pc:
            notice = self.without_session(pc, ["PROJZ"])
            self.assertIn("If it is in ShotSync, sign in there.", notice.sentences)

    def test_solo_con_shotsync_se_avisa_aunque_la_lista_este_vacia(self):
        with ClientPC() as pc:
            pc.install(project_backend.SHOTSYNC)
            self.collect(pc, "not_signed_in")
            self.assertIn("no data", local_sync.panel_notice().text)

    def test_con_los_proyectos_de_shotsync_bajados_uno_ajeno_no_molesta(self):
        with ClientPC() as pc:
            pc.install(project_backend.PIPESYNC, projects=["PROJB"])
            pc.install(project_backend.SHOTSYNC, projects=["PROJA"])
            write_base(pc.db_path(project_backend.SHOTSYNC), 3 * DAY, ["PROJA"])
            self.collect(pc, "not_signed_in")
            pc.refresh()
            self.assertIsNone(local_sync.panel_notice(projects=["PROJB", "PROJZ"]))
            self.assertIsNotNone(local_sync.panel_notice(projects=["PROJA"]))

    def test_la_pc_sin_la_edicion_aparte_y_con_la_1_11_no_lanza_nada(self):
        """ShotSync 1.11 en studio y PipeSync Client; la edicion client, desinstalada."""
        self.studio = True
        for stale in (False, True):
            with self.subTest(registro_viejo=stale), ClientPC() as pc:
                pc.install(project_backend.PIPESYNC, projects=["PROJB"])
                pc.install_studio_shotsync("1.11")
                pc.write_config(project_backend.SHOTSYNC, {})
                if stale:
                    pc.register("ShotSyncClient", pc.root / "borrada" / "ShotSync.exe")
                pc.refresh()
                with mock.patch("subprocess.Popen") as popen:
                    cli, data = self.collect(pc)
                    self.assertFalse(local_sync.open_shotsync("client"))
                    popen.assert_not_called()
                self.assertEqual(cli.calls, [])
                self.assertIsNone(local_sync.panel_notice(projects=["VFX-PROJB"]))
                notice = local_sync.panel_notice(projects=["VFX-PROJB", "VFX-PROJZ"])
                self.assertEqual(
                    notice.sentences,
                    ("PROJZ is not in PipeSync Client.",
                     "Client projects in ShotSync need ShotSync 1.12."),
                )
                self.assertEqual(notice.actions, ())

    def test_varios_proyectos_sin_app(self):
        self.assertEqual(
            local_sync._missing_text(["PROJA", "PROJB", "PROJC", "PROJD"]),
            "PROJA, PROJB, PROJC and 1 more are not in PipeSync Client.",
        )

    def test_solo_con_pipesync_client_no_se_pide_nada(self):
        with ClientPC() as pc:
            pc.install(project_backend.PIPESYNC, projects=["PROJB"])
            cli, _data = self.collect(pc)
            self.assertEqual(cli.calls, [])
            self.assertIsNone(local_sync.panel_notice())


class OpenShotSyncTests(unittest.TestCase):
    def test_la_abre_diciendole_el_lado_en_el_argumento_y_en_la_variable(self):
        # Hasta la 1.11 la ventana sólo mira la variable; desde la 1.12, el argumento.
        name = "LGA_NKS_Shared.LGA_QtAdapter_HieroTools"
        adapter = types.ModuleType(name)
        adapter.QtCore = adapter.QtWidgets = mock.MagicMock()
        for context in ("studio", "client"):
            with self.subTest(context=context), \
                 mock.patch.dict(sys.modules, {name: adapter}), \
                 mock.patch.object(local_sync._state, "opened_for", None), \
                 mock.patch.object(local_sync, "find_shotsync_for_data", lambda context: "ShotSync.exe"), \
                 mock.patch("subprocess.Popen") as popen:
                self.assertTrue(local_sync.open_shotsync(context))
                self.assertEqual(popen.call_args[0][0], ["ShotSync.exe", "--context", context])
                self.assertEqual(popen.call_args[1]["env"]["SHOTSYNC_CONTEXT"], context)


class QtTestCase(unittest.TestCase):
    """Necesita un PySide de verdad: se corre con el Python de Nuke."""

    @classmethod
    def setUpClass(cls):
        try:
            from LGA_NKS_Shared.LGA_QtAdapter_HieroTools import QtWidgets
        except ImportError:
            raise unittest.SkipTest("sin PySide en este Python")
        cls.app = QtWidgets.QApplication.instance() or QtWidgets.QApplication([])

    def wait(self, condition, seconds=10.0):
        limit = time.monotonic() + seconds
        while not condition() and time.monotonic() < limit:
            self.app.processEvents()
            time.sleep(0.005)
        self.assertTrue(condition())


class NoticeButtonsTests(QtTestCase):
    def test_cada_boton_llama_a_lo_suyo(self):
        from LGA_NKS_Projects_Panel_py.LGA_NKS_UIManager import UIManager
        from LGA_NKS_Shared.LGA_QtAdapter_HieroTools import QtWidgets

        pressed = []

        class Panel(QtWidgets.QWidget):
            def __getattr__(self, name):
                # Los otros botones del panel y sus métodos, que acá no importan.
                return mock.MagicMock()

            def on_open_shotsync_clicked(self):
                pressed.append("open")

            def on_use_other_app_clicked(self):
                pressed.append("other")

            def on_refresh_clicked(self):
                pressed.append("refresh")

        panel = Panel()
        panel.refresh_button = QtWidgets.QPushButton(panel)
        UIManager._build_data_notice(panel)
        UIManager.setup_connections(panel)
        for action in ("open_shotsync", "use_pipesync", "use_shotsync"):
            panel.data_notice_buttons[action].click()
        panel.refresh_button.click()
        self.assertEqual(pressed, ["open", "other", "other", "refresh"])


class WithoutBlockingTests(QtTestCase):
    """request_update(): el sync va en otro hilo y todo lo demás en el de la interfaz."""

    def test_no_frena_la_interfaz_y_avisa_en_su_hilo(self):
        with StudioPC(pipesync=5 * MINUTE, shotsync=10 * DAY) as pc:
            pc.cli.delay = 0.5
            seen = []
            local_sync.on_update(
                "test", lambda context: seen.append((context, local_sync.is_updating()))
            )
            events = []
            began = time.monotonic()
            local_sync.request_update(
                local_sync.PANEL_MAX_AGE_SEC,
                on_start=lambda: events.append(("start", threading.current_thread())),
                on_done=lambda: events.append(("done", threading.current_thread())),
            )
            self.assertLess(time.monotonic() - began, 0.2)
            self.wait(lambda: len(events) == 2)
            main = threading.main_thread()
            self.assertEqual(events, [("start", main), ("done", main)])
            self.assertEqual(seen, [("studio", True), ("studio", False)])
            self.assertEqual(ctx.get_backend_mode(), SHOTSYNC)

    def pull_without_answer(self, pc):
        """Un Pull con ShotSync tardando de más: con qué app corrió y qué dijo."""
        pc.cli.delay = 1.0
        done = []

        def pull():
            target = project_backend.resolve_project_backend("")
            done.append((time.monotonic(), target.backend, local_sync.data_note(target)))

        began = time.monotonic()
        with mock.patch.object(local_sync, "WAIT_SEC", 0.2):
            local_sync.request_update(local_sync.PULL_MAX_AGE_SEC, on_done=pull, by_user=True)
        self.wait(lambda: done)
        self.assertLess(done[0][0] - began, 0.8)
        self.assertTrue(local_sync.is_updating())
        return done

    def test_un_pull_no_espera_para_siempre(self):
        with StudioPC(pipesync=10 * DAY, shotsync=2 * DAY) as pc:
            done = self.pull_without_answer(pc)
            self.assertEqual(done[0][1], SHOTSYNC)
            self.assertIn("ShotSync data is from", done[0][2])
            self.assertIn("still updating", done[0][2])
            self.wait(lambda: not local_sync.is_updating())
            self.assertEqual(len(done), 1)  # terminó el sync y no se volvió a llamar
            self.assertIsNone(local_sync.panel_notice())

    def test_al_dejar_de_esperar_se_lee_la_base_mas_al_dia(self):
        with StudioPC(pipesync=5 * MINUTE, shotsync=10 * DAY) as pc:
            done = self.pull_without_answer(pc)
            self.assertEqual(done[0][1], PIPESYNC)
            self.assertIn("Using PipeSync data from", done[0][2])
            self.assertIn("taking too long", done[0][2])
            # El sync siguió por su cuenta: cuando termina se vuelve a ShotSync.
            self.wait(lambda: not local_sync.is_updating())
            self.assertEqual(ctx.get_backend_mode(), SHOTSYNC)
            self.assertIsNone(local_sync.panel_notice())

    def test_al_cambiar_de_app_se_avisa_a_los_paneles(self):
        from LGA_NKS_Shared import LGA_NKS_ContextSwitch as switch

        with StudioPC(pipesync=5 * MINUTE, shotsync=10 * DAY) as pc:
            pc.cli.answer = "not_signed_in"
            told = []
            switch.subscribe_backend_change(told.append, key="test_local_sync")
            self.addCleanup(switch.unsubscribe_backend_change, key="test_local_sync")
            done = []
            local_sync.request_update(
                local_sync.PANEL_MAX_AGE_SEC, on_done=lambda: done.append(True)
            )
            self.wait(lambda: done)
            self.assertEqual(told, [PIPESYNC])

    def test_un_callback_que_falla_no_traba_al_siguiente(self):
        with StudioPC(pipesync=5 * MINUTE, shotsync=1 * MINUTE):
            done = []

            def broken():
                raise RuntimeError("panel cerrado")

            with mock.patch("traceback.print_exc"):
                local_sync.request_update(local_sync.PANEL_MAX_AGE_SEC, on_done=broken)
                local_sync.request_update(
                    local_sync.PANEL_MAX_AGE_SEC, on_done=lambda: done.append(True)
                )
                self.wait(lambda: done)


class WhenTests(unittest.TestCase):
    def test_hoy_solo_la_hora_y_antes_con_el_dia(self):
        now = datetime(2026, 12, 22, 13, 0).timestamp()
        self.assertEqual(
            local_sync.when_text(datetime(2026, 12, 22, 9, 5).timestamp(), now), "09:05"
        )
        self.assertEqual(
            local_sync.when_text(datetime(2026, 12, 9, 18, 10).timestamp(), now), "Dec 9, 18:10"
        )

    def test_las_dos_formas_de_fecha(self):
        utc = local_sync._epoch("2026-12-21T03:22:25Z")
        self.assertEqual(utc, local_sync._epoch("2026-12-21T03:22:25+00:00"))
        self.assertEqual(
            local_sync._epoch("2026-12-21T03:22:25"),
            datetime(2026, 12, 21, 3, 22, 25).timestamp(),
        )
        self.assertIsNone(local_sync._epoch(None))
        self.assertIsNone(local_sync._epoch("ayer"))


if __name__ == "__main__":
    unittest.main()
