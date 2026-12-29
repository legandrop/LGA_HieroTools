"""En client, con que app se trabaja cada proyecto (LGA_NKS_ProjectBackend).

Lo que tiene que ser cierto siempre: la base de donde sale un id, las claves y el
servidor donde se escribe son de la misma app; y si no se sabe de cual es un
proyecto, no se escribe.
"""

import json
import os
import sqlite3
import sys
import threading
import unittest
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

from client_pc import PIPESYNC, SHOTSYNC, ClientPC

import LGA_NKS_ContextProfile as ctx_plain
import LGA_NKS_Shared.LGA_NKS_BucketResolver as buckets
import LGA_NKS_Shared.LGA_NKS_ContextProfile as ctx
import LGA_NKS_Shared.LGA_NKS_PipeSyncEvents as events
import LGA_NKS_Shared.LGA_NKS_PipeSyncPaths as paths
import LGA_NKS_Shared.LGA_NKS_ProjectBackend as pb
import LGA_NKS_Shared.LGA_NKS_ShotSyncCli as cli
import LGA_NKS_Shared.LGA_NKS_Vendors_Config as vendors
import LGA_NKS_Shared.SecureConfig_Reader as secure


class ClientPcTest(unittest.TestCase):
    def setUp(self):
        self.pc = ClientPC()
        self.pc.__enter__()
        self.addCleanup(self.pc.__exit__, None, None, None)


class UnaSolaApp(ClientPcTest):
    def test_solo_shotsync_client_abre_en_shotsync_sin_tocar_nada(self):
        # La PC del editor: antes, en client, el pack forzaba PipeSync.
        self.pc.install(SHOTSYNC, projects=["PROJB"])
        self.assertEqual(ctx.get_backend_mode(), "shotsync")
        self.assertEqual(ctx_plain.get_backend_mode(), "shotsync")
        self.assertEqual(ctx.get_pipesync_profile_folder(), "ShotSyncClient")
        self.assertEqual(
            os.path.normcase(paths.get_pipesync_db_path()),
            os.path.normcase(str(self.pc.db_path(SHOTSYNC))),
        )
        self.assertEqual(pb.resolve_project_backend("PROJB")[1:4], ("client", "shotsync", True))

    def test_solo_pipesync_client_sigue_como_siempre(self):
        self.pc.install(PIPESYNC, projects=["PROJA"])
        self.assertEqual(ctx.get_backend_mode(), "pipesync")
        self.assertEqual(ctx.get_pipesync_profile_folder(), "PipeSyncClient")
        self.assertEqual(pb.resolve_project_backend("PROJA")[2:4], ("pipesync", True))

    def test_otro_proyecto_nunca_va_a_flow_aunque_falte_shotsync(self):
        self.pc.install(PIPESYNC, projects=["PROJA"], buckets={"PROJA": "proja-client"})
        target = pb.resolve_project_backend("PROJB")
        self.assertEqual((target.backend, target.certain), ("shotsync", False))
        self.assertIn("PROJB needs ShotSync", target.reason)
        with pb.project_scope(target):
            self.assertTrue(pb.write_blocker())
            self.assertEqual(ctx.get_pipesync_profile_folder(), "ShotSyncClient")

    def test_el_que_sigue_en_flow_no_va_a_shotsync_si_falta_pipesync_client(self):
        # Se desinstalo PipeSync Client: queda su perfil, con el bucket del proyecto.
        self.pc.install(SHOTSYNC, projects=["PROJB"])
        self.pc.write_config(PIPESYNC, {"Wasabi": {"ProjectBucketOverrides": {"PROJA": "x"}}})
        self.pc.refresh()
        target = pb.resolve_project_backend("PROJA")
        self.assertEqual((target.backend, target.certain), ("pipesync", False))
        self.assertIn("still in Flow and needs PipeSync Client", target.reason)
        self.assertEqual(pb.resolve_project_backend("PROJB")[2:4], ("shotsync", True))

    def test_uno_desconocido_en_una_pc_solo_con_shotsync_no_se_escribe(self):
        # Puede ser de Flow y aca no hay como saberlo.
        self.pc.install(SHOTSYNC, projects=["PROJB"])
        target = pb.resolve_project_backend("PROJA")
        self.assertEqual((target.backend, target.certain), ("shotsync", False))
        self.assertIn("still in Flow, it needs PipeSync Client", target.reason)

    def test_shotsync_recien_instalada_sin_base_ni_registro(self):
        self.pc.install(SHOTSYNC, register=False)
        self.assertEqual(ctx.get_backend_mode(), "shotsync")
        # Un Pull primero la pone al dia: la eleccion es de ShotSync, sin escribir.
        self.assertEqual(pb.resolve_project_backend("PROJB")[2:4], ("shotsync", False))

    def test_sin_ninguna_app_no_se_escribe(self):
        self.assertEqual(ctx.get_backend_mode(), "shotsync")
        target = pb.resolve_project_backend("PROJA")
        self.assertEqual((target.backend, target.certain), ("shotsync", False))
        self.assertIn("not set up on this computer", target.reason)

    def test_sin_alcance_nunca_se_escribe(self):
        for app in (PIPESYNC, SHOTSYNC):
            self.pc.install(app, projects=["PROJA" if app == PIPESYNC else "PROJB"])
            self.assertIn("Could not tell which project", pb.write_blocker())


class LasDosApps(ClientPcTest):
    def setUp(self):
        super().setUp()
        self.pc.install(PIPESYNC, projects=["PROJA"], buckets={"PROJA": "proja-client"})
        self.pc.install(SHOTSYNC, projects=["PROJB"], buckets={"PROJB": "projb-client"})

    def test_cada_proyecto_va_a_la_app_que_lo_tiene(self):
        self.assertEqual(pb.resolve_project_backend("PROJA").backend, "pipesync")
        self.assertEqual(pb.resolve_project_backend("PROJB").backend, "shotsync")
        self.assertEqual(pb.resolve_project_backend("vfx-projb").backend, "shotsync")
        clip = pb.resolve_clip_backend("N:/VFX-PROJB/010/PROJB_010_020/x.exr", "PROJB_010_020")
        self.assertEqual((clip.project, clip.backend, clip.certain), ("PROJB", "shotsync", True))

    def test_base_claves_y_canal_salen_de_la_misma_eleccion(self):
        for project, app, profile, channel in (
            ("PROJA", PIPESYNC, "PipeSyncClient", "PipeSync_Events_Client"),
            ("PROJB", SHOTSYNC, "ShotSyncClient", "ShotSync_Events_Client"),
        ):
            with pb.project_scope(project):
                self.assertEqual(ctx.get_backend_mode(), app)
                self.assertEqual(ctx_plain.is_shotsync_backend(), app == SHOTSYNC)
                self.assertEqual(
                    os.path.normcase(paths.get_pipesync_db_path("pipesync_stats.db")),
                    os.path.normcase(str(self.pc.db_path(app, "pipesync_stats.db"))),
                )
                self.assertEqual(secure.get_runtime_context_metadata()["profile_folder"], profile)
                self.assertEqual(events.server_name("client"), channel)
        self.assertEqual(ctx.get_backend_mode(), "pipesync")

    def test_si_no_esta_en_ninguna_no_se_sabe_y_no_se_escribe(self):
        target = pb.resolve_project_backend("PROJZ")
        self.assertFalse(target.certain)
        self.assertIn("PROJZ is not in ShotSync or in PipeSync Client on this computer", target.reason)
        self.assertIn("Nothing was changed", pb.not_written_message(target))
        self.assertFalse(pb.resolve_project_backend("").certain)

    def test_en_las_dos_nunca_se_manda_a_flow_por_las_dudas(self):
        con = sqlite3.connect(str(self.pc.db_path(SHOTSYNC)))
        con.execute("INSERT INTO projects (project_name) VALUES ('PROJA')")
        con.commit()
        con.close()
        both = {"PROJA": "otro", "PROJB": "b"}
        for in_pipesync, in_shotsync, expected in (
            ({"PROJA": "x"}, {}, ("shotsync", False)),
            ({"PROJA": "x"}, both, ("shotsync", False)),
            ({}, {}, ("shotsync", False)),
            ({}, both, ("shotsync", True)),  # el bucket solo lo tiene ShotSync
        ):
            self.pc.write_config(PIPESYNC, {"Wasabi": {"ProjectBucketOverrides": in_pipesync}})
            self.pc.write_config(SHOTSYNC, {"Wasabi": {"ProjectBucketOverrides": in_shotsync}})
            self.pc.refresh()
            target = pb.resolve_project_backend("PROJA")
            self.assertEqual(target[2:4], expected)
            if not target.certain:
                self.assertIn("in both", target.reason)

    def test_un_bucket_viejo_no_alcanza_para_ir_a_flow(self):
        # La base se lee y no lo tiene: no es uno de los que siguen en Flow.
        self.pc.write_config(PIPESYNC, {"Wasabi": {"ProjectBucketOverrides": {"PROJB": "x", "PROJC": "y"}}})
        self.pc.refresh()
        self.assertEqual(pb.resolve_project_backend("PROJB")[2:4], ("shotsync", True))
        self.assertEqual(pb.resolve_project_backend("PROJC")[2:4], ("shotsync", False))

    def test_la_excepcion_es_una_sola_funcion(self):
        apps = pb.client_apps()
        self.assertIs(pb.stays_in_flow("PROJA", apps), True)
        self.assertIs(pb.stays_in_flow("PROJB", apps), False)
        self.assertIs(pb.stays_in_flow("PROJZ", apps), False)
        with mock.patch.object(pb, "stays_in_flow", lambda *_a: False):
            self.assertEqual(pb.resolve_project_backend("PROJA")[2:4], ("shotsync", False))

    def test_uno_nuevo_de_shotsync_con_el_bucket_ya_cargado(self):
        self.pc.write_config(
            SHOTSYNC, {"Wasabi": {"ProjectBucketOverrides": {"PROJZ": "projz-client"}}}
        )
        self.pc.refresh()
        self.assertEqual(pb.resolve_project_backend("PROJZ")[2:4], ("shotsync", True))

    def test_sin_la_base_de_pipesync_client_alcanza_con_su_bucket(self):
        for broken in (b"esto no es una base" * 100, b""):  # ilegible, y sin su primer sync
            self.pc.db_path(PIPESYNC).write_bytes(broken)
            self.pc.refresh()
            self.assertEqual(pb.resolve_project_backend("PROJA")[2:4], ("pipesync", True))
            self.assertEqual(pb.resolve_project_backend("PROJB")[2:4], ("shotsync", True))
        self.pc.db_path(PIPESYNC).write_bytes(b"esto no es una base" * 100)
        self.pc.write_config(PIPESYNC, {})
        self.pc.refresh()
        target = pb.resolve_project_backend("PROJA")
        self.assertFalse(target.certain)
        self.assertIn("Could not read the local database of PipeSync Client", target.reason)

    def test_un_sync_nuevo_se_ve_sin_reiniciar(self):
        con = sqlite3.connect(str(self.pc.db_path(SHOTSYNC)))
        con.execute("INSERT INTO projects (project_name) VALUES ('PROJC')")
        con.commit()
        con.close()
        pb.client_apps(refresh=True)
        self.assertEqual(pb.resolve_project_backend("PROJC").backend, "shotsync")

    def test_base_ilegible_no_cambia_de_quien_es_un_proyecto(self):
        self.pc.db_path(SHOTSYNC).write_bytes(b"esto no es una base" * 100)
        self.pc.refresh()
        # PROJA esta en PipeSync y tiene su bucket ahi: no hay duda.
        self.assertEqual(pb.resolve_project_backend("PROJA")[2:4], ("pipesync", True))
        # De uno que nadie conoce no se puede afirmar nada.
        target = pb.resolve_project_backend("PROJZ")
        self.assertFalse(target.certain)
        self.assertIn("Could not read the local database of ShotSync", target.reason)
        # Alcanza con que PipeSync lo tenga, aunque ninguna le haya cargado un bucket.
        self.pc.write_config(PIPESYNC, {})
        self.pc.refresh()
        self.assertEqual(pb.resolve_project_backend("PROJA")[2:4], ("pipesync", True))

    def test_shotsync_sin_su_primer_sync_no_deja_en_duda_a_los_demas(self):
        path = self.pc.db_path(SHOTSYNC)
        path.unlink()
        sqlite3.connect(str(path)).close()
        path.write_bytes(b"")
        self.pc.refresh()
        self.assertEqual(pb.resolve_project_backend("PROJA")[2:4], ("pipesync", True))
        self.assertFalse(pb.resolve_project_backend("PROJZ").certain)
        # PROJB todavia no esta en ninguna base, pero ShotSync le tiene el bucket cargado.
        self.assertEqual(pb.resolve_project_backend("PROJB")[2:4], ("shotsync", True))

    def test_el_alcance_es_del_hilo_y_el_worker_entra_con_su_eleccion(self):
        seen = {}

        class Worker:
            project_backend = pb.resolve_project_backend("PROJB")

            @pb.in_project_scope
            def run(self):
                seen["worker"] = ctx.get_backend_mode()

        with pb.project_scope("PROJB"):
            threading_check = threading.Thread(
                target=lambda: seen.update(suelto=ctx.get_backend_mode())
            )
            threading_check.start()
            threading_check.join()
        worker = threading.Thread(target=Worker().run)
        worker.start()
        worker.join()
        self.assertEqual(seen, {"suelto": "pipesync", "worker": "shotsync"})
        self.assertEqual(ctx.get_backend_mode(), "pipesync")

    def test_el_alcance_se_cierra_aunque_falle(self):
        with self.assertRaises(RuntimeError):
            with pb.project_scope("PROJB"):
                raise RuntimeError("x")
        self.assertIsNone(pb.current_target())

    def test_vendors_de_las_dos_bases_a_la_vez(self):
        for app, project, vendor in ((PIPESYNC, "PROJA", "AAA"), (SHOTSYNC, "PROJB", "BBB")):
            con = sqlite3.connect(str(self.pc.db_path(app, "pipesync_stats.db")))
            con.executescript(
                "CREATE TABLE projects (id INTEGER PRIMARY KEY, project_name TEXT);"
                "CREATE TABLE project_settings_cache (project_id INTEGER, settings_json TEXT);"
            )
            con.execute("INSERT INTO projects VALUES (1, ?)", (project,))
            con.execute(
                "INSERT INTO project_settings_cache VALUES (1, ?)",
                (json.dumps({"vendors": [vendor]}),),
            )
            con.commit()
            con.close()
        vendors.refresh_vendors_cache()
        self.addCleanup(vendors.refresh_vendors_cache)
        self.assertEqual(vendors.get_vendor_codes("PROJA"), {"AAA"})
        self.assertEqual(vendors.get_vendor_codes("PROJB"), {"BBB"})
        with pb.project_scope("PROJB"):
            self.assertEqual(vendors.load_project_vendors(), {"PROJB": ["BBB"]})

    def test_bucket_del_estudio_nunca_se_adivina_en_shotsync_client(self):
        with pb.project_scope("PROJB"):
            self.assertEqual(buckets.resolve_bucket_for_project("PROJB")["bucket"], "projb-client")
            other = buckets.resolve_bucket_for_project("PROJC")
            self.assertFalse(other["ok"])
            self.assertEqual(other["bucket"], "")
        with pb.project_scope("PROJA"):
            self.assertEqual(buckets.resolve_bucket_for_project("PROJC")["bucket"], "vfx-projc")

    def test_lo_que_shotsync_no_permite_se_dice_antes(self):
        projb, proja = (pb.resolve_project_backend(name) for name in ("PROJB", "PROJA"))
        for action in ("create_shot", "edit_shot"):
            self.assertTrue(pb.not_allowed_reason(projb, action))
            self.assertEqual(pb.not_allowed_reason(proja, action), "")
        self.assertEqual(pb.not_allowed_reason(projb, "task_status"), "")
        self.assertEqual(pb.not_allowed_reason(None, "create_shot"), "")

    def test_varios_clips_tienen_que_ser_de_una_sola_app(self):
        proja = ("N:/VFX-PROJA/010/PROJA_010_020/x.exr", "PROJA_010_020")
        projb = ("N:/VFX-PROJB/010/PROJB_010_020/x.exr", "PROJB_010_020")
        projz = ("N:/VFX-PROJZ/010/PROJZ_010_020/x.exr", "PROJZ_010_020")
        self.assertEqual(pb.resolve_clips_backend([projb, projb])[2:4], ("shotsync", True))
        mixed = pb.resolve_clips_backend([proja, projb])
        self.assertFalse(mixed.certain)
        self.assertIn("different apps", mixed.reason)
        self.assertIn("PROJZ", pb.resolve_clips_backend([proja, projz]).reason)
        self.assertFalse(pb.resolve_clips_backend([]).certain)


class Disco(ClientPcTest):
    def test_en_client_nunca_se_cae_al_disco_del_estudio(self):
        self.pc.install(SHOTSYNC, projects=["PROJB"])
        self.assertEqual(paths.get_alt_work_root(), os.path.normpath("N:\\"))
        self.pc.write_config(SHOTSYNC, {"App": {"AltTPath": str(self.pc.root)}})
        self.assertEqual(paths.get_alt_work_root(), os.path.normpath(str(self.pc.root)))


class UnaSolaShotSync(ClientPcTest):
    """Client usa la misma ShotSync que studio. La edicion aparte, solo si no hay otra."""

    def folder_used(self):
        """La carpeta de la ShotSync que se usa en client. "" si no se usa ninguna."""
        app = pb.client_apps(refresh=True)[SHOTSYNC]
        exe = cli.find_shotsync_for_data(context="client")
        if not exe:
            return ""
        self.assertEqual(Path(app.db_path), Path(exe).parent / "cacheClient" / "pipesync.db")
        return Path(exe).parent.name

    def assert_blocked(self):
        """No hay con que lanzar a ShotSync del lado client, y se dice por que."""
        self.assertEqual(self.folder_used(), "")
        self.assertTrue(cli.client_needs_update())
        with mock.patch("subprocess.run") as run, self.assertRaises(cli.ShotSyncCliError) as caught:
            cli.sync_local_db(context="client")
        run.assert_not_called()
        self.assertEqual(caught.exception.error_code, cli.CLIENT_NEEDS_UPDATE)

    def test_solo_la_unica(self):
        self.pc.install(SHOTSYNC, projects=["PROJB"])
        self.assertEqual(self.folder_used(), "ShotSync")

    def test_las_dos_y_nadie_ingreso_en_client(self):
        # El registro client apunta a la edicion aparte, que no bajo nada.
        self.pc.install_studio_shotsync()
        for projects in (None, []):
            with self.subTest(projects=projects):
                self.pc.install_old_edition(projects=projects)
                self.assert_blocked()
                self.pc.install_studio_shotsync("1.12")
                self.assertEqual(self.folder_used(), "ShotSync")
                self.pc.install_studio_shotsync("1.11")

    def test_la_1_11_de_studio_no_se_usa_en_client(self):
        # Sin la edicion aparte: el registro client falta, o apunta a lo que se desinstalo.
        for version in ("1.11", "1.031", "", "x"):
            with self.subTest(version=version):
                self.pc.install_studio_shotsync(version)
                self.assert_blocked()
        self.pc.register("ShotSyncClient", self.pc.root / "borrada" / "ShotSync.exe")
        self.pc.refresh()
        self.assert_blocked()

    def test_quien_ya_trabaja_en_client_con_la_1_11_sigue(self):
        self.pc.install(SHOTSYNC, projects=["PROJB"], register=False)
        self.pc.install_studio_shotsync("1.11")
        self.pc.refresh()
        self.assertEqual(self.folder_used(), "ShotSync")
        self.assertFalse(cli.client_needs_update())

    def test_lo_que_queda_de_la_edicion_desinstalada_deja_en_duda_sus_proyectos(self):
        self.pc.install(PIPESYNC, projects=["PROJA"])
        self.pc.install_studio_shotsync()
        self.pc.write_config(SHOTSYNC, {})
        self.pc.refresh()
        self.assertEqual(pb.resolve_project_backend("PROJA")[2:4], ("pipesync", True))
        target = pb.resolve_project_backend("PROJZ")
        self.assertFalse(target.certain)
        self.assertEqual(target.reason, "PROJZ needs ShotSync. " + cli.CLIENT_NEEDS_UPDATE_TEXT)

    def test_quien_trabajaba_con_la_edicion_aparte_no_pierde_su_base(self):
        self.pc.install_studio_shotsync()
        self.pc.install_old_edition(projects=["PROJB"])
        self.assertEqual(self.folder_used(), "ShotSync_Client")
        self.assertEqual(pb.resolve_project_backend("PROJB").backend, "shotsync")

    def test_con_la_1_12_nunca_se_usa_la_edicion_aparte(self):
        self.pc.install_old_edition(projects=["PROJB"])
        for version, folder in (
            ("1.031", "ShotSync_Client"), ("1.11", "ShotSync_Client"), ("", "ShotSync_Client"),
            ("1.12", "ShotSync"), ("1.2", "ShotSync"), ("2.0", "ShotSync"),
        ):
            with self.subTest(version=version):
                self.pc.install_studio_shotsync(version)
                self.assertEqual(self.folder_used(), folder)

    def test_una_pc_solo_con_la_edicion_aparte_sigue_andando(self):
        self.pc.install_old_edition(projects=["PROJB"])
        self.assertEqual(self.folder_used(), "ShotSync_Client")
        self.assertFalse(cli.client_needs_update())
        self.assertEqual(ctx.get_backend_mode(), "shotsync")

    def test_el_registro_client_quedo_apuntando_a_una_carpeta_que_ya_no_esta(self):
        self.pc.install(SHOTSYNC, projects=["PROJB"], register=False)
        self.pc.register("ShotSync", self.pc.folder(SHOTSYNC) / "ShotSync.exe", "1.12")
        self.pc.register("ShotSyncClient", self.pc.root / "borrada" / "ShotSync.exe")
        self.pc.refresh()
        self.assertEqual(self.folder_used(), "ShotSync")

    def test_shotsync_solo_de_studio_no_cuenta_como_app_client(self):
        self.pc.install(PIPESYNC, projects=["PROJA"])
        self.pc.install_studio_shotsync()
        self.assertFalse(pb.both_client_apps_present())
        self.assertEqual(pb.resolve_project_backend("PROJA")[2:4], ("pipesync", True))
        self.assertFalse(pb.resolve_project_backend("PROJZ").certain)

    def test_sin_pipesync_client_la_app_es_shotsync(self):
        self.pc.install_studio_shotsync()
        self.assertEqual(ctx.get_backend_mode(), "shotsync")

    def test_la_del_repo_solo_si_no_hay_ninguna_instalada(self):
        build = self.pc.root / "repo" / "build" / "ShotSync.exe"
        build.parent.mkdir(parents=True)
        build.write_bytes(b"")
        self.pc.refresh()
        self.assert_blocked()  # no se registra: no se sabe que version es
        self.pc.register("ShotSync", build, "1.12")
        self.pc.refresh()
        self.assertEqual(cli.find_shotsync_for_data(context="client"), str(build))
        self.assertEqual(
            Path(pb.client_db_path(SHOTSYNC)), self.pc.root / "repo" / "cacheClient" / "pipesync.db"
        )
        self.pc.install_studio_shotsync("1.12")
        self.assertEqual(self.folder_used(), "ShotSync")

    def test_shotsync_exe_manda(self):
        self.pc.install(SHOTSYNC, projects=["PROJB"])
        other = self.pc.root / "otra" / "ShotSync.exe"
        other.parent.mkdir()
        other.write_bytes(b"")
        self.pc.register("ShotSync", other, "1.12")
        with mock.patch.dict(os.environ, {"SHOTSYNC_EXE": str(other)}):
            self.assertEqual(self.folder_used(), "otra")

    def test_en_mac_cuenta_la_ultima_que_se_abrio_en_client(self):
        # Las dos comparten la base, y la edicion aparte guarda su sesion para ella.
        one, old = Path("/Applications/una"), Path("/Applications/aparte")
        with mock.patch.object(pb.sys, "platform", "darwin"):
            self.assertEqual(pb._pick_shotsync([one, old], str(old)), old)
            self.assertEqual(pb._pick_shotsync([one, old], str(one)), one)
            self.assertEqual(pb._pick_shotsync([one, old], ""), one)

    def test_el_orden_en_las_dos_plataformas(self):
        for platform, one, old in (
            ("win32", r"C:\Portable\LGA\ShotSync\ShotSync.exe",
             r"C:\Portable\LGA\ShotSync_Client\ShotSync.exe"),
            ("darwin", "/Applications/LGA ShotSync.app/Contents/MacOS/LGA ShotSync",
             "/Applications/LGA ShotSync Client.app/Contents/MacOS/LGA ShotSync Client"),
        ):
            with self.subTest(platform=platform):
                for patch in self.pc._patches[-2:]:
                    patch.stop()
                try:
                    found = cli.get_shotsync_binary_candidates(
                        environ={"HOME": str(self.pc.root)}, platform_name=platform, context="client"
                    )
                    studio = cli.get_shotsync_binary_candidates(
                        environ={"HOME": str(self.pc.root)}, platform_name=platform
                    )
                finally:
                    for patch in self.pc._patches[-2:]:
                        patch.start()
                self.assertEqual(found[0], one)
                self.assertLess(found.index(one), found.index(old))
                self.assertNotIn(old, studio)


class ProyectosDeShotSync(ClientPcTest):
    def test_se_separan_los_de_shotsync_y_los_que_no_estan_en_ninguna(self):
        self.pc.install(PIPESYNC, projects=["PROJA"])
        self.pc.install(SHOTSYNC, projects=["PROJB"])
        found = pb.shotsync_projects(["VFX-PROJA", "VFX-PROJB", "VFX-PROJZ", "VFX-PROJZ", ""])
        self.assertEqual(found, (["PROJB"], ["PROJZ"]))

    def test_con_una_base_ilegible_no_se_afirma_nada(self):
        self.pc.install(PIPESYNC, projects=["PROJA"])
        self.pc.install(SHOTSYNC, projects=[])
        self.pc.db_path(PIPESYNC).write_bytes(b"esto no es una base" * 100)
        self.pc.refresh()
        self.assertEqual(pb.shotsync_projects(["PROJZ"]), ([], []))


def timeline(*projects):
    """Un timeline con un clip por nombre de `projects`, en ese orden."""
    def item(project):
        path = "N:/VFX-%s/010/%s_010_020/x.exr" % (project, project)
        info = mock.Mock(filename=lambda: path)
        return mock.Mock(**{"source.return_value.mediaSource.return_value.fileinfos.return_value": [info]})

    track = mock.Mock(items=lambda: [item(project) for project in projects])
    return mock.Mock(videoTracks=lambda: [track])


class TimelineTargets(ClientPcTest):
    def test_una_eleccion_por_proyecto_y_primero_el_que_mas_clips_tiene(self):
        self.pc.install(PIPESYNC, projects=["PROJA"])
        self.pc.install(SHOTSYNC, projects=["PROJB"])
        found = pb.resolve_timeline_targets(timeline("PROJA", "PROJB", "PROJB", "PROJZ"))
        self.assertEqual(
            [(t.project, t.backend, t.certain) for t in found],
            [("PROJB", "shotsync", True), ("PROJA", "pipesync", True), ("PROJZ", "shotsync", False)],
        )

    def test_con_una_sola_app_tambien_se_mira_el_proyecto(self):
        self.pc.install(PIPESYNC, projects=["PROJA"])
        self.assertEqual(
            [t.certain for t in pb.resolve_timeline_targets(timeline("PROJA", "PROJB"))], [True, False]
        )


class Studio(unittest.TestCase):
    def test_en_studio_es_siempre_shotsync(self):
        with ClientPC(mode="studio") as pc:
            pc.install(PIPESYNC, projects=["PROJA"])
            pc.set_mode("studio", backend="PipeSync")
            for project in ("PROJA", "PROJB", ""):
                target = pb.resolve_project_backend(project)
                self.assertEqual(target, (project, "studio", "shotsync", True, ""))
            with pb.project_scope(target):
                self.assertEqual(ctx.get_backend_mode(), "shotsync")
            self.assertEqual(pb.not_allowed_reason(target, "create_shot"), "")
            unread = mock.Mock(videoTracks=mock.Mock(side_effect=AssertionError("lo recorrio")))
            self.assertEqual(len(pb.resolve_timeline_targets(unread)), 1)


class Login(ClientPcTest):
    """El login de Prev / Next Rev y del cambio Studio/Client."""

    def login(self, **profiles):
        import LGA_NKS_Shared.LGA_NKS_ContextSwitch as switch

        for folder, data in profiles.items():
            path = self.pc.appdata / "LGA" / folder
            path.mkdir(parents=True, exist_ok=True)
            with mock.patch.dict("client_pc.PROFILES", {folder: folder}):
                self.pc.write_config(folder, data)
        return switch._read_normal_login()

    def test_sale_de_shotsync_y_pipesync_queda_de_respaldo(self):
        pipesync = {"Flow": {"Login": "Viejo@estudio.tv"}}
        self.assertEqual(self.login(), "")
        self.assertEqual(self.login(ShotSyncClient={"ShotSyncBackend": {"Email": "editora@cliente.tv"}}), "")
        self.assertEqual(self.login(PipeSync=pipesync), "viejo@estudio.tv")
        self.assertEqual(self.login(ShotSync={"Flow": {"Login": "uno@estudio.tv"}}), "uno@estudio.tv")
        self.assertEqual(
            self.login(ShotSync={"ShotSyncBackend": {"Email": "Dos@estudio.tv"}}), "dos@estudio.tv"
        )


if __name__ == "__main__":
    unittest.main()
