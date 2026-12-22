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
        # Aunque el proyecto no este en su base: la que manda es la unica que hay.
        target = pb.resolve_project_backend("PROJZ")
        self.assertEqual((target.backend, target.certain), ("pipesync", True))

    def test_shotsync_recien_instalada_sin_base_ni_registro(self):
        self.pc.install(SHOTSYNC, register=False)
        self.assertEqual(ctx.get_backend_mode(), "shotsync")
        self.assertTrue(pb.resolve_project_backend("PROJB").certain)

    def test_sin_ninguna_app_responde_como_siempre(self):
        self.assertEqual(ctx.get_backend_mode(), "pipesync")
        self.assertEqual(ctx.get_pipesync_profile_folder(), "PipeSyncClient")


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
        self.assertIn("PROJZ is not in PipeSync Client or in ShotSync Client", target.reason)
        self.assertIn("Nothing was changed", pb.not_written_message(target))
        self.assertFalse(pb.resolve_project_backend("").certain)

    def test_en_las_dos_manda_la_que_le_tiene_bucket(self):
        con = sqlite3.connect(str(self.pc.db_path(SHOTSYNC)))
        con.execute("INSERT INTO projects (project_name) VALUES ('PROJA')")
        con.commit()
        con.close()
        self.pc.refresh()
        self.assertEqual(pb.resolve_project_backend("PROJA")[2:4], ("pipesync", True))
        self.pc.write_config(
            SHOTSYNC, {"Wasabi": {"ProjectBucketOverrides": {"PROJA": "otro", "PROJB": "b"}}}
        )
        self.pc.refresh()
        target = pb.resolve_project_backend("PROJA")
        self.assertFalse(target.certain)
        self.assertIn("in both", target.reason)

    def test_en_ninguna_manda_la_que_le_tiene_bucket(self):
        # La regla de FileManagerS3: las dos apps tienen que decidir lo mismo.
        self.pc.write_config(
            SHOTSYNC, {"Wasabi": {"ProjectBucketOverrides": {"PROJZ": "projz-client"}}}
        )
        self.pc.refresh()
        self.assertEqual(pb.resolve_project_backend("PROJZ")[2:4], ("shotsync", True))
        self.pc.write_config(
            PIPESYNC, {"Wasabi": {"ProjectBucketOverrides": {"PROJZ": "otro"}}}
        )
        self.pc.refresh()
        target = pb.resolve_project_backend("PROJZ")
        self.assertFalse(target.certain)
        self.assertIn("in both", target.reason)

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
        self.assertIn("Could not read the local database of ShotSync Client", target.reason)
        # Alcanza con que PipeSync lo tenga, aunque ninguna le haya cargado un bucket.
        self.pc.write_config(PIPESYNC, {})
        self.pc.refresh()
        self.assertEqual(pb.resolve_project_backend("PROJA")[2:4], ("pipesync", True))
        # Con un bucket cargado del lado que no se puede leer, ya no se sabe.
        self.pc.write_config(SHOTSYNC, {"Wasabi": {"ProjectBucketOverrides": {"PROJA": "x"}}})
        self.pc.refresh()
        self.assertFalse(pb.resolve_project_backend("PROJA").certain)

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


class BinarioDeShotSync(ClientPcTest):
    def test_client_usa_la_shotsync_registrada_como_client(self):
        self.pc.install(SHOTSYNC, projects=[])
        found = cli.find_shotsync_binary(context="client")
        self.assertEqual(Path(found), self.pc.folder(SHOTSYNC) / "ShotSync.exe")
        self.assertNotIn(found, cli.get_shotsync_binary_candidates(context="studio"))

    def test_sin_registro_client_sirve_la_de_studio(self):
        studio = self.pc.root / "ShotSync" / "ShotSync.exe"
        studio.parent.mkdir()
        studio.write_bytes(b"")
        (self.pc.appdata / "LGA" / "ShotSync.json").write_text(
            json.dumps({"executable": str(studio)}), encoding="utf-8"
        )
        candidates = cli.get_shotsync_binary_candidates(context="client")
        self.assertIn(str(studio), candidates)
        self.assertLess(
            candidates.index(r"C:\Portable\LGA\ShotSync_Client\ShotSync.exe"),
            candidates.index(str(studio)),
        )


class Studio(unittest.TestCase):
    def test_en_studio_la_eleccion_es_el_backend_configurado(self):
        with ClientPC(mode="studio") as pc:
            pc.install(SHOTSYNC, projects=["PROJB"])
            pc.set_mode("studio", backend="PipeSync")
            target = pb.resolve_project_backend("PROJB")
            self.assertEqual(target, ("PROJB", "studio", "pipesync", True, ""))
            with pb.project_scope(target):
                self.assertEqual(ctx.get_backend_mode(), "pipesync")
            self.assertEqual(pb.not_allowed_reason(target, "create_shot"), "")


if __name__ == "__main__":
    unittest.main()
