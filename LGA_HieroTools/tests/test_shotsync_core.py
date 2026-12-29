"""Pruebas unitarias del nucleo ShotSync: CLI wrapper, ContextProfile, paths, IPC, preflight y guard A4."""

import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import types
import unittest
from pathlib import Path
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
SHARED_DIR = REPO_ROOT / "LGA_NKS_Shared"
if str(REPO_ROOT) not in sys.path:
    sys.path.insert(0, str(REPO_ROOT))
if str(SHARED_DIR) not in sys.path:
    sys.path.insert(0, str(SHARED_DIR))
sys.path.insert(0, str(Path(__file__).resolve().parent))

from client_pc import PIPESYNC, ClientPC

import LGA_NKS_Shared.LGA_NKS_ContextProfile as ctx_profile
import LGA_NKS_Shared.LGA_NKS_PipeSyncEvents as ps_events
import LGA_NKS_Shared.LGA_NKS_PipeSyncPaths as ps_paths
import LGA_NKS_Shared.LGA_NKS_PipeSyncPreflight as ps_preflight
import LGA_NKS_Shared.LGA_NKS_ShotSyncCli as sp_cli
import LGA_NKS_Shared.LGA_NKS_AssignmentSaga as saga
import LGA_NKS_Shared.LGA_NKS_ColorManagement_Config as cm_cfg
import LGA_NKS_Shared.LGA_NKS_Vendors_Config as vendors_cfg
import LGA_NKS_Shared.LGA_NKS_Vendor_Colors_Config as vendor_colors_cfg


class ShotSyncBinaryLookupTests(unittest.TestCase):
    def test_binary_candidates_order_windows(self):
        env = {"SHOTSYNC_EXE": r"D:\Custom\ShotSync.exe", "LOCALAPPDATA": r"C:\Users\u\AppData\Local"}
        cands = sp_cli.get_shotsync_binary_candidates(environ=env, platform_name="win32")
        self.assertEqual(
            cands,
            [
                r"D:\Custom\ShotSync.exe",
                r"C:\Portable\LGA\ShotSync\ShotSync.exe",
                r"C:\Portable\LGA_ShotSync\ShotSync.exe",
                r"C:\Users\u\AppData\Local\Programs\LGA\ShotSync\ShotSync.exe",
                r"C:\Portable\LGA_ShotSync\build\ShotSync.exe",
                r"C:\Portable\LGA_PipeSync\build\ShotSync.exe",
                r"C:\Portable\LGA_PipeSync_2\build\ShotSync.exe",
            ],
        )

    def test_binary_candidates_macos(self):
        cands = sp_cli.get_shotsync_binary_candidates(environ={}, platform_name="darwin")
        self.assertEqual(
            cands,
            ["/Applications/LGA ShotSync.app/Contents/MacOS/LGA ShotSync"],
        )

    def test_binary_candidates_reads_shotsync_json_registry_macos_and_windows(self):
        with tempfile.TemporaryDirectory() as tmp:
            mac_reg = Path(tmp) / "Library" / "Application Support" / "LGA" / "ShotSync.json"
            mac_reg.parent.mkdir(parents=True, exist_ok=True)
            mac_reg.write_text(
                json.dumps({"executable": "/Users/test/Applications/LGA ShotSync.app/Contents/MacOS/LGA ShotSync"}),
                encoding="utf-8",
            )
            mac_cands = sp_cli.get_shotsync_binary_candidates(
                environ={"HOME": tmp},
                platform_name="darwin",
            )
            self.assertEqual(
                mac_cands[0],
                "/Users/test/Applications/LGA ShotSync.app/Contents/MacOS/LGA ShotSync",
            )
            self.assertIn("/Applications/LGA ShotSync.app/Contents/MacOS/LGA ShotSync", mac_cands)

            win_reg = Path(tmp) / "LGA" / "ShotSync.json"
            win_reg.parent.mkdir(parents=True, exist_ok=True)
            win_reg.write_text(
                json.dumps({"executable": r"D:\Apps\LGA ShotSync\ShotSync.exe"}),
                encoding="utf-8",
            )
            win_exe = sp_cli.read_shotsync_registry_executable(
                environ={"APPDATA": r"C:\Users\u\AppData\Roaming"},
                platform_name="win32",
                read_text_fn=lambda p: win_reg.read_text(encoding="utf-8") if p.endswith(r"LGA\ShotSync.json") else "",
            )
            self.assertEqual(win_exe, r"D:\Apps\LGA ShotSync\ShotSync.exe")
            win_cands = sp_cli.get_shotsync_binary_candidates(
                environ={"SHOTSYNC_EXE": r"D:\Env\ShotSync.exe"},
                platform_name="win32",
                registry_executable=win_exe,
            )
            self.assertEqual(win_cands[:2], [r"D:\Env\ShotSync.exe", r"D:\Apps\LGA ShotSync\ShotSync.exe"])

    def test_find_shotsync_binary_picks_first_existing(self):
        env = {"LOCALAPPDATA": r"C:\Users\u\AppData\Local"}
        existing = {r"C:\Portable\LGA_PipeSync_2\build\ShotSync.exe"}
        found = sp_cli.find_shotsync_binary(
            exists=lambda p: p in existing,
            environ=env,
            platform_name="win32",
        )
        self.assertEqual(found, r"C:\Portable\LGA_PipeSync_2\build\ShotSync.exe")


class ShotSyncCliExecutionTests(unittest.TestCase):
    def setUp(self):
        sp_cli.invalidate_session_cache()

    def tearDown(self):
        sp_cli.invalidate_session_cache()

    def test_session_info_parses_typed_fields_and_create_no_window(self):
        calls = []

        def fake_run(cmd, **kwargs):
            calls.append((cmd, kwargs))
            payload = {
                "ok": True,
                "has_session": True,
                "device_approved": True,
                "email": "lega@wanka.tv",
                "login": "lega@wanka.tv",
                "person_id": 7,
                "person_name": "Lega",
                "roles": ["admin", "supervisor"],
                "db_path": r"C:\Portable\LGA\ShotSync\cache\pipesync.db",
                "stats_db_path": r"C:\Portable\LGA\ShotSync\cache\pipesync_stats.db",
                "cache_dir": r"C:\Portable\LGA\ShotSync\cache",
                "backend_url": "https://shotsync.wanka.tv/",
                "context": "studio",
            }
            return subprocess.CompletedProcess(
                cmd, 0, stdout=json.dumps(payload).encode("utf-8"), stderr=b""
            )

        info = sp_cli.get_session_info(
            context="studio",
            force_refresh=True,
            exe_path=r"C:\Fake\ShotSync.exe",
            run_fn=fake_run,
        )
        self.assertTrue(info.ok)
        self.assertTrue(info.has_session)
        self.assertTrue(info.device_approved)
        self.assertEqual(info.person_id, 7)
        self.assertEqual(info.roles, ["admin", "supervisor"])
        self.assertEqual(calls[0][0][:3], [r"C:\Fake\ShotSync.exe", "--session-info", "--context"])
        if sys.platform.startswith("win"):
            self.assertEqual(calls[0][1].get("creationflags"), getattr(subprocess, "CREATE_NO_WINDOW", 0))

    def test_run_command_large_payload_uses_temp_file_and_cleans_up(self):
        observed_payload_files = []

        def fake_run(cmd, **kwargs):
            idx = cmd.index("--payload")
            payload_file = cmd[idx + 1]
            self.assertTrue(os.path.isfile(payload_file))
            observed_payload_files.append(payload_file)
            return subprocess.CompletedProcess(
                cmd,
                0,
                stdout=json.dumps({"ok": True, "action": "note.create", "data": {"id": 99}}).encode("utf-8"),
                stderr=b"",
            )

        big_text = "x" * 7000
        res = sp_cli.run_command(
            "note.create",
            {"content": big_text},
            exe_path=r"C:\Fake\ShotSync.exe",
            run_fn=fake_run,
        )
        self.assertTrue(res.ok)
        self.assertEqual(res.data["id"], 99)
        self.assertEqual(len(observed_payload_files), 1)
        self.assertFalse(os.path.exists(observed_payload_files[0]))

    def test_run_command_error_raises_structured_error(self):
        def fake_run(cmd, **kwargs):
            return subprocess.CompletedProcess(
                cmd,
                1,
                stdout=json.dumps(
                    {
                        "ok": False,
                        "action": "shot.set_status",
                        "http_status": 403,
                        "error_code": "forbidden",
                        "error": "Sin permiso",
                    }
                ).encode("utf-8"),
                stderr=b"",
            )

        with self.assertRaises(sp_cli.ShotSyncCliError) as ctx:
            sp_cli.run_command(
                "shot.set_status",
                {"shot_id": 1, "status": "revleg"},
                exe_path=r"C:\Fake\ShotSync.exe",
                run_fn=fake_run,
            )
        self.assertEqual(ctx.exception.http_status, 403)
        self.assertEqual(ctx.exception.error_code, "forbidden")
        self.assertIn("Sin permiso", str(ctx.exception))

    def test_upload_file_and_download_media_and_urls(self):
        with tempfile.TemporaryDirectory() as tmp:
            img = Path(tmp) / "frame.jpg"
            img.write_bytes(b"jpgdata")
            out = Path(tmp) / "sub" / "downloaded.jpg"

            def fake_upload_run(cmd, **kwargs):
                self.assertIn("--upload-file", cmd)
                self.assertIn("--upload-kind", cmd)
                self.assertIn("slate_frame", cmd)
                return subprocess.CompletedProcess(
                    cmd,
                    0,
                    stdout=json.dumps({"ok": True, "upload_kind": "slate_frame", "media_key": "slates/1/a.jpg"}).encode("utf-8"),
                    stderr=b"",
                )

            up = sp_cli.upload_file(
                str(img),
                "slate_frame",
                {"shot_id": 12},
                exe_path=r"C:\Fake\ShotSync.exe",
                run_fn=fake_upload_run,
            )
            self.assertEqual(up["media_key"], "slates/1/a.jpg")

            def fake_dl_run(cmd, **kwargs):
                self.assertEqual(cmd[:3], [r"C:\Fake\ShotSync.exe", "--download-media", "/m/abc"])
                return subprocess.CompletedProcess(
                    cmd,
                    0,
                    stdout=json.dumps({"ok": True, "out": str(out), "bytes": 7}).encode("utf-8"),
                    stderr=b"",
                )

            dl = sp_cli.download_media(
                "/m/abc",
                str(out),
                exe_path=r"C:\Fake\ShotSync.exe",
                run_fn=fake_dl_run,
            )
            self.assertEqual(dl["bytes"], 7)

            fake_session = sp_cli.ShotSyncSessionInfo(backend_url="https://shotsync.wanka.tv/")
            self.assertEqual(
                sp_cli.build_shotreview_url("task", 42, session_info=fake_session),
                "https://shotsync.wanka.tv/tasks/42?site=studio",
            )
            self.assertEqual(
                sp_cli.build_shotreview_url("shot", 9, session_info=fake_session),
                "https://shotsync.wanka.tv/shots/9?site=studio",
            )
            for kind, path in (("task", "tasks"), ("shot", "shots")):
                self.assertEqual(
                    sp_cli.build_shotreview_url(kind, 9, context="client", session_info=fake_session),
                    f"https://shotsync.wanka.tv/{path}/9?site=client",
                )


class ContextAndBackendProfileTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ini_path = Path(self.tmp.name) / "LGA_HieroTools_context.ini"
        self.env_patch = mock.patch.dict(
            os.environ,
            {
                ctx_profile.ENV_CONTEXT_INI: str(self.ini_path),
            },
            clear=False,
        )
        self.env_patch.start()
        self.startup_patch = mock.patch.object(
            ctx_profile, "_startup_root", return_value=Path(self.tmp.name)
        )
        self.pack_patch = mock.patch.object(
            ctx_profile, "_pack_root", return_value=Path(self.tmp.name)
        )
        self.startup_patch.start()
        self.pack_patch.start()

    def tearDown(self):
        self.pack_patch.stop()
        self.startup_patch.stop()
        self.env_patch.stop()
        self.tmp.cleanup()

    def test_studio_is_always_shotsync(self):
        self.assertEqual(ctx_profile.get_context_mode(), "studio")
        for exists in (False, True):
            with mock.patch.object(ctx_profile, "_has_local_shotsync_db", return_value=exists):
                self.assertEqual(ctx_profile.get_backend_mode(), "shotsync")
                self.assertTrue(ctx_profile.is_shotsync_backend())
                self.assertEqual(ctx_profile.get_pipesync_profile_folder(), "ShotSync")

        if sys.platform == "win32":
            portable_db = os.path.normcase(os.path.normpath(r"C:\Portable\LGA\ShotSync\cache\pipesync.db"))
            self.assertTrue(
                ctx_profile._has_local_shotsync_db(
                    exists=lambda p: os.path.normcase(os.path.normpath(p)) == portable_db
                )
            )
            self.assertFalse(ctx_profile._has_local_shotsync_db(exists=lambda _p: False))

    def test_client_context_ignores_ini_backend(self):
        # En client manda la app que tiene el proyecto (test_project_backend.py).
        with ClientPC() as pc:
            pc.install(PIPESYNC, projects=["PROJA"])
            pc.ini.write_text("[Context]\nmode = client\n[Backend]\nprovider = ShotSync\n", encoding="utf-8")
            self.assertEqual(ctx_profile.get_context_mode(), "client")
            self.assertEqual(ctx_profile.get_backend_mode(), "pipesync")
            self.assertFalse(ctx_profile.is_shotsync_backend())
            self.assertEqual(ctx_profile.get_pipesync_profile_folder(), "PipeSyncClient")

    def test_studio_base_is_found_when_the_app_does_not_answer(self):
        base = Path(self.tmp.name) / "otra" / "cache" / "pipesync.db"
        base.parent.mkdir(parents=True)
        base.write_bytes(b"")
        base.with_name("pipesync_stats.db").write_bytes(b"")
        import LGA_NKS_PipeSyncPaths as paths

        fails = mock.Mock(side_effect=sp_cli.ShotSyncCliError("sin respuesta"))
        with mock.patch("LGA_NKS_Shared.LGA_NKS_ShotSyncCli.get_session_paths", fails), \
             mock.patch.object(
                 paths, "shotsync_studio_db_candidates",
                 lambda: iter([Path("Q:/no/esta/pipesync.db"), base]),
             ):
            self.assertEqual(Path(paths._shotsync_db_path()), base)
            self.assertEqual(
                Path(paths._shotsync_db_path("pipesync_stats.db")), base.with_name("pipesync_stats.db")
            )

    def test_ipc_event_channel_routing(self):
        self.assertEqual(ps_events.server_name("studio", backend="pipesync"), "PipeSync_Events")
        self.assertEqual(ps_events.server_name("studio", backend="shotsync"), "ShotSync_Events")
        self.assertEqual(ps_events.server_name("client", backend="pipesync"), "PipeSync_Events_Client")
        self.assertEqual(ps_events.server_name("client", backend="shotsync"), "ShotSync_Events_Client")


class PathsPreflightAndCachesTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.ini_path = Path(self.tmp.name) / "LGA_HieroTools_context.ini"
        self.ini_path.write_text("[Context]\nmode = studio\n[Backend]\nprovider = ShotSync\n", encoding="utf-8")
        self.env_patch = mock.patch.dict(
            os.environ,
            {
                ctx_profile.ENV_CONTEXT_INI: str(self.ini_path),
            },
            clear=False,
        )
        self.env_patch.start()
        sp_cli.invalidate_session_cache()

    def tearDown(self):
        self.env_patch.stop()
        sp_cli.invalidate_session_cache()
        cm_cfg.refresh_cache()
        vendors_cfg.refresh_vendors_cache()
        self.tmp.cleanup()

    def _join_snapshot_refresh(self):
        hilo = sp_cli._snapshot_refresh_threads.get("studio")
        if hilo is not None:
            hilo.join(5)

    def test_pipesync_paths_uses_shotsync_session_info_and_fallback(self):
        sp_cache = Path(self.tmp.name) / "sp_cache"
        sp_cache.mkdir()
        fake_session = sp_cli.ShotSyncSessionInfo(
            ok=True,
            has_session=True,
            device_approved=True,
            db_path=str(sp_cache / "pipesync.db"),
            stats_db_path=str(sp_cache / "pipesync_stats.db"),
            cache_dir=str(sp_cache),
        )
        with mock.patch.object(sp_cli, "get_session_info", return_value=fake_session) as info_mock:
            self.assertEqual(
                os.path.normpath(ps_paths.get_pipesync_db_path("pipesync.db")),
                os.path.normpath(str(sp_cache / "pipesync.db")),
            )
            self.assertEqual(
                os.path.normpath(ps_paths.get_pipesync_db_path("pipesync_stats.db")),
                os.path.normpath(str(sp_cache / "pipesync_stats.db")),
            )
            # Resolver dos bases seguidas consulta el CLI una sola vez
            self.assertEqual(info_mock.call_count, 1)

        sp_cli.invalidate_session_cache()
        with mock.patch.object(sp_cli, "get_session_info", side_effect=sp_cli.ShotSyncCliError("no bin")):
            fallback_db = ps_paths.get_pipesync_db_path("pipesync.db")
            self.assertIn("ShotSync", fallback_db)

    def test_session_paths_only_wait_for_cli_on_first_query(self):
        first = sp_cli.ShotSyncSessionInfo(ok=True, db_path=r"C:\A\pipesync.db", cache_dir=r"C:\A")
        second = sp_cli.ShotSyncSessionInfo(ok=True, db_path=r"C:\B\pipesync.db", cache_dir=r"C:\B")
        with mock.patch.object(sp_cli, "get_session_info", return_value=first) as info_mock:
            self.assertEqual(sp_cli.get_session_paths("studio")["db_path"], r"C:\A\pipesync.db")
            self.assertEqual(sp_cli.get_session_paths("studio")["db_path"], r"C:\A\pipesync.db")
            self.assertEqual(info_mock.call_count, 1)

        # Vencidas: devuelve lo ultimo que se supo y renueva en un hilo aparte
        with mock.patch.object(sp_cli, "_SNAPSHOT_FRESH_SEC", 0.0), \
             mock.patch.object(sp_cli, "get_session_info", return_value=second) as info_mock:
            self.assertEqual(sp_cli.get_session_paths("studio")["db_path"], r"C:\A\pipesync.db")
            self._join_snapshot_refresh()
            self.assertEqual(info_mock.call_count, 1)

        with mock.patch.object(sp_cli, "get_session_info", side_effect=AssertionError("no debe consultar")):
            self.assertEqual(sp_cli.get_session_paths("studio")["db_path"], r"C:\B\pipesync.db")

        # Un fallo del CLI al renovar no borra las rutas que ya se conocian
        with mock.patch.object(sp_cli, "_SNAPSHOT_FRESH_SEC", 0.0), \
             mock.patch.object(sp_cli, "get_session_info", side_effect=sp_cli.ShotSyncCliError("down")):
            self.assertEqual(sp_cli.get_session_paths("studio")["db_path"], r"C:\B\pipesync.db")
            self._join_snapshot_refresh()
        with mock.patch.object(sp_cli, "get_session_info", side_effect=AssertionError("no debe consultar")):
            self.assertEqual(sp_cli.get_session_paths("studio")["db_path"], r"C:\B\pipesync.db")

    def test_session_paths_error_is_not_retried_while_waiting(self):
        calls = {"n": 0}

        def failing(*args, **kwargs):
            calls["n"] += 1
            raise sp_cli.ShotSyncCliError("down", action="session_info", error_code="timeout")

        with mock.patch.object(sp_cli, "get_session_info", side_effect=failing):
            with self.assertRaises(sp_cli.ShotSyncCliError):
                sp_cli.get_session_paths("studio")
            with self.assertRaises(sp_cli.ShotSyncCliError):
                sp_cli.get_session_paths("studio")
            self.assertEqual(calls["n"], 1)
            # Resolver una base cae a la ruta por defecto sin volver a esperar al CLI
            self.assertIn("ShotSync", ps_paths.get_pipesync_db_path("pipesync.db"))
            self.assertIn("ShotSync", ps_paths.get_pipesync_db_path("pipesync_stats.db"))
            self.assertEqual(calls["n"], 1)

    def test_preflight_shotsync_without_flow_credentials(self):
        db_file = Path(self.tmp.name) / "pipesync.db"
        db_file.write_bytes(b"sqlite")

        approved_session = sp_cli.ShotSyncSessionInfo(
            ok=True, has_session=True, device_approved=True, email="artist@example.com"
        )
        with mock.patch.object(sp_cli, "find_shotsync_binary", return_value=r"C:\Fake\ShotSync.exe"), \
             mock.patch.object(sp_cli, "get_session_info", return_value=approved_session), \
             mock.patch.object(ps_preflight, "get_pipesync_db_path", return_value=str(db_file)):
            ok_pull, msg_pull, st_pull = ps_preflight.validate_pull_preflight()
            ok_push, msg_push, st_push = ps_preflight.validate_push_preflight()
            self.assertTrue(ok_pull, msg_pull)
            self.assertTrue(ok_push, msg_push)
            self.assertEqual(st_pull["backend"], "shotsync")
            self.assertEqual(st_push["backend"], "shotsync")

        pending_session = sp_cli.ShotSyncSessionInfo(
            ok=True, has_session=True, device_approved=False, device_pending=True
        )
        with mock.patch.object(sp_cli, "find_shotsync_binary", return_value=r"C:\Fake\ShotSync.exe"), \
             mock.patch.object(sp_cli, "get_session_info", return_value=pending_session), \
             mock.patch.object(ps_preflight, "get_pipesync_db_path", return_value=str(db_file)):
            ok_push, msg_push, _ = ps_preflight.validate_push_preflight()
            self.assertFalse(ok_push)
            self.assertIn("pendiente de aprobación", msg_push)

    def test_pull_preflight_only_waits_for_cli_on_first_query(self):
        db_file = Path(self.tmp.name) / "pipesync.db"
        db_file.write_bytes(b"sqlite")
        session = sp_cli.ShotSyncSessionInfo(
            ok=True, has_session=True, device_approved=True, email="artist@example.com", db_path=str(db_file)
        )
        with mock.patch.object(sp_cli, "find_shotsync_binary", return_value=r"C:\Fake\ShotSync.exe"), \
             mock.patch.object(sp_cli, "get_session_info", return_value=session) as info_mock:
            for _ in range(3):
                ok, msg, st = ps_preflight.validate_pull_preflight()
                self.assertTrue(ok, msg)
                self.assertEqual(st["session_email"], "artist@example.com")
            # Tres Pull seguidos: el CLI se consulto una sola vez
            self.assertEqual(info_mock.call_count, 1)
            self.assertEqual(sp_cli.get_session_snapshot("studio").email, "artist@example.com")
            self.assertEqual(info_mock.call_count, 1)

            # Un Push escribe: consulta la sesion de ese momento, siempre
            ps_preflight.validate_push_preflight()
            ps_preflight.validate_push_preflight()
            self.assertEqual(info_mock.call_count, 3)
            for llamada in info_mock.call_args_list[1:]:
                self.assertTrue(llamada.kwargs.get("force_refresh"))

        # Con la foto vencida, el Pull usa lo ultimo que se supo y no espera
        with mock.patch.object(sp_cli, "find_shotsync_binary", return_value=r"C:\Fake\ShotSync.exe"), \
             mock.patch.object(sp_cli, "_SNAPSHOT_FRESH_SEC", 0.0), \
             mock.patch.object(sp_cli, "get_session_info", side_effect=sp_cli.ShotSyncCliError("down")):
            ok, msg, _st = ps_preflight.validate_pull_preflight()
            self.assertTrue(ok, msg)
            self._join_snapshot_refresh()

    def test_pull_preflight_retries_cli_after_error(self):
        db_file = Path(self.tmp.name) / "pipesync.db"
        db_file.write_bytes(b"sqlite")
        session = sp_cli.ShotSyncSessionInfo(ok=True, has_session=True, device_approved=True, db_path=str(db_file))
        calls = {"n": 0}

        def failing(*args, **kwargs):
            calls["n"] += 1
            raise sp_cli.ShotSyncCliError("down", action="session_info", error_code="timeout")

        with mock.patch.object(sp_cli, "find_shotsync_binary", return_value=r"C:\Fake\ShotSync.exe"):
            with mock.patch.object(sp_cli, "get_session_info", side_effect=failing):
                ok, msg, _st = ps_preflight.validate_pull_preflight()
                self.assertFalse(ok)
                self.assertIn("down", msg)
                # Enseguida otra vez: no se vuelve a esperar al CLI
                ok, msg, _st = ps_preflight.validate_pull_preflight()
                self.assertFalse(ok)
                self.assertEqual(calls["n"], 1)

            # ShotSync ya contesta y paso el tiempo de reintento: el Pull lo
            # consulta en espera y sigue, sin quedarse con el error viejo
            with mock.patch.object(sp_cli, "_SESSION_ERROR_TTL_SEC", 0.0), \
                 mock.patch.object(sp_cli, "get_session_info", return_value=session) as info_mock:
                ok, msg, _st = ps_preflight.validate_pull_preflight()
                self.assertTrue(ok, msg)
                self.assertEqual(info_mock.call_count, 1)

    def test_session_snapshot_error_retries_in_background_for_paths(self):
        session = sp_cli.ShotSyncSessionInfo(ok=True, db_path=r"C:\A\pipesync.db", cache_dir=r"C:\A")
        with mock.patch.object(sp_cli, "get_session_info", side_effect=sp_cli.ShotSyncCliError("down")):
            with self.assertRaises(sp_cli.ShotSyncCliError):
                sp_cli.get_session_paths("studio")
        # Paso el tiempo de reintento: quien pide rutas NO espera; se renueva aparte
        with mock.patch.object(sp_cli, "_SESSION_ERROR_TTL_SEC", 0.0), \
             mock.patch.object(sp_cli, "get_session_info", return_value=session):
            with self.assertRaises(sp_cli.ShotSyncCliError):
                sp_cli.get_session_paths("studio")
            self._join_snapshot_refresh()
            self.assertEqual(sp_cli.get_session_paths("studio")["db_path"], r"C:\A\pipesync.db")

    def test_pull_preflight_asks_again_when_db_is_not_where_session_said(self):
        missing = Path(self.tmp.name) / "vieja" / "pipesync.db"
        present = Path(self.tmp.name) / "nueva" / "pipesync.db"
        present.parent.mkdir()
        present.write_bytes(b"sqlite")
        old = sp_cli.ShotSyncSessionInfo(ok=True, has_session=True, db_path=str(missing))
        new = sp_cli.ShotSyncSessionInfo(ok=True, has_session=True, db_path=str(present))

        with mock.patch.object(sp_cli, "find_shotsync_binary", return_value=r"C:\Fake\ShotSync.exe"):
            with mock.patch.object(sp_cli, "get_session_info", return_value=old) as info_mock:
                ok, msg, st = ps_preflight.validate_pull_preflight()
                self.assertFalse(ok)
                self.assertIn("no encontrada", msg)
                # Se acaba de preguntar: no se espera al CLI dos veces seguidas
                self.assertEqual(info_mock.call_count, 1)

            # ShotSync paso a guardar la base en otra carpeta: el Pull vuelve a
            # preguntar (salteando la cache) antes de dar el error
            with mock.patch.object(sp_cli, "_SESSION_ERROR_TTL_SEC", 0.0), \
                 mock.patch.object(sp_cli, "get_session_info", return_value=new) as info_mock:
                ok, msg, st = ps_preflight.validate_pull_preflight()
                self.assertTrue(ok, msg)
                self.assertEqual(st["db_path"], str(present))
                self.assertEqual(info_mock.call_count, 1)
                self.assertTrue(info_mock.call_args.kwargs.get("force_refresh"))

            # Con la base en su lugar no se vuelve a preguntar
            with mock.patch.object(sp_cli, "_SESSION_ERROR_TTL_SEC", 0.0), \
                 mock.patch.object(sp_cli, "get_session_info", side_effect=AssertionError("no debe consultar")):
                ok, msg, _st = ps_preflight.validate_pull_preflight()
                self.assertTrue(ok, msg)

    def test_snapshot_refresh_gives_turn_back_if_thread_cannot_start(self):
        session = sp_cli.ShotSyncSessionInfo(ok=True, db_path=r"C:\A\pipesync.db", cache_dir=r"C:\A")
        with mock.patch.object(sp_cli, "get_session_info", return_value=session):
            sp_cli.get_session_paths("studio")
            with mock.patch.object(sp_cli, "_SNAPSHOT_FRESH_SEC", 0.0):
                with mock.patch.object(sp_cli.threading.Thread, "start", side_effect=RuntimeError("sin hilos")):
                    # No se cae y devuelve lo ultimo que se supo
                    self.assertEqual(sp_cli.get_session_paths("studio")["db_path"], r"C:\A\pipesync.db")
                # El turno quedo libre: el pedido siguiente si renueva
                self.assertNotIn("studio", sp_cli._snapshot_refresh_threads)
                sp_cli.get_session_paths("studio")
                self._join_snapshot_refresh()

    def test_config_caches_invalidate_when_db_path_changes(self):
        db1 = Path(self.tmp.name) / "ps_stats.db"
        db2 = Path(self.tmp.name) / "sp_stats.db"
        for db, vendor_code, workspace in (
            (db1, "VND1", "acescg"),
            (db2, "VND2", "aces2065-1"),
        ):
            conn = sqlite3.connect(str(db))
            conn.execute("CREATE TABLE projects (id INTEGER PRIMARY KEY, project_name TEXT)")
            conn.execute("CREATE TABLE project_settings_cache (project_id INTEGER PRIMARY KEY, settings_json TEXT)")
            conn.execute("INSERT INTO projects VALUES (1, 'PROJA')")
            conn.execute(
                "INSERT INTO project_settings_cache VALUES (1, ?)",
                (json.dumps({"vendors": [vendor_code], "color_management": {"enabled": True, "workspace": workspace}}),),
            )
            conn.commit()
            conn.close()

        active = [str(db1)]
        with mock.patch.object(cm_cfg, "get_pipesync_db_path", side_effect=lambda *a, **k: active[0]), \
             mock.patch.object(vendors_cfg, "get_pipesync_db_path", side_effect=lambda *a, **k: active[0]):
            cm_cfg.refresh_cache()
            vendors_cfg.refresh_vendors_cache()
            self.assertEqual(vendors_cfg.get_vendor_codes("PROJA"), {"VND1"})
            self.assertEqual(cm_cfg.get_color_management("PROJA")["workspace"], "acescg")

            # Cambio inmediato de backend (mismo segundo, sin esperar _STAMP_TTL_SEGUNDOS)
            active[0] = str(db2)
            self.assertEqual(vendors_cfg.get_vendor_codes("PROJA"), {"VND2"})
            self.assertEqual(cm_cfg.get_color_management("PROJA")["workspace"], "aces2065-1")

    def test_wasabi_a4_guard_propagates_overlap_warning_on_nonzero_exit(self):
        payload = {
            "ok": False,
            "blocked_by_legacy_overlap": True,
            "overlapping_projects": ["PROJA", "PROJB"],
            "error": "Overlap detectado con PipeSync Studio en PROJA, PROJB.",
        }

        def fake_runner(cmd, **kwargs):
            return subprocess.CompletedProcess(
                cmd,
                1,
                stdout=f"WASABI_POLICY_SYNC_JSON:{json.dumps(payload)}\n",
                stderr="",
            )

        res = saga.run_canonical_wasabi_grant(
            "Ana",
            is_client=False,
            profile={"wasabi_user": "ana", "skip_wasabi_policy": False},
            runner=fake_runner,
            path_resolver=lambda script: ("py.exe", "wasabi_policy_sync.py"),
        )
        self.assertEqual(res["status"], "partial")
        self.assertTrue(res.get("blocked_by_legacy_overlap"))
        self.assertEqual(res.get("overlapping_projects"), ["PROJA", "PROJB"])
        self.assertIn("PROJA", res["error"])

    def test_wasabi_grant_in_shotsync_passes_explicit_db_paths_and_cache_env(self):
        observed = {}

        def fake_runner(cmd, **kwargs):
            observed["cmd"] = list(cmd)
            observed["env"] = dict(kwargs.get("env") or {})
            return subprocess.CompletedProcess(
                cmd,
                0,
                stdout='WASABI_POLICY_SYNC_JSON:{"ok": true, "failed_users": [], "total_add": 1, "applied_users": 1}\n',
                stderr="",
            )

        fake_stats = str(Path(self.tmp.name) / "sp_cache" / "pipesync_stats.db")
        fake_main = str(Path(self.tmp.name) / "sp_cache" / "pipesync.db")

        def fake_db_path(filename="pipesync.db", **kwargs):
            return fake_stats if filename == "pipesync_stats.db" else fake_main

        with mock.patch.object(saga, "get_pipesync_db_path", side_effect=fake_db_path):
            res = saga.run_canonical_wasabi_grant(
                "Ana",
                is_client=False,
                profile={"wasabi_user": "ana", "skip_wasabi_policy": False},
                runner=fake_runner,
                path_resolver=lambda script: ("ShotSync_py.exe", "wasabi_policy_sync.py"),
            )

        self.assertEqual(res["status"], "complete")
        cmd = observed["cmd"]
        self.assertIn("--allow-legacy-overlap", cmd)
        self.assertIn("--stats-db", cmd)
        self.assertEqual(cmd[cmd.index("--stats-db") + 1], fake_stats)
        self.assertIn("--main-db", cmd)
        self.assertEqual(cmd[cmd.index("--main-db") + 1], fake_main)
        self.assertEqual(observed["env"].get("SHOTSYNC_CONTEXT"), "studio")
        self.assertEqual(observed["env"].get("SHOTSYNC_CACHE_DIR"), os.path.dirname(fake_stats))

    def test_normalize_task_record_exposes_sg_estdias_from_est_mins(self):
        t1 = sp_cli.normalize_task_record({"id": 1, "content": "Comp", "status": "wip", "est_mins": 336})
        self.assertAlmostEqual(t1["sg_estdias"], 0.7, places=3)
        t2 = sp_cli.normalize_task_record({"id": 2, "content": "Comp", "status": "wip", "est_mins": 672})
        self.assertAlmostEqual(t2["sg_estdias"], 1.4, places=3)
        t3 = sp_cli.normalize_task_record({"id": 3, "content": "Comp", "status": "wip", "est_mins": None})
        self.assertIsNone(t3["sg_estdias"])

    def test_backend_switch_keyed_subscription_replaces_previous_without_duplicates(self):
        import LGA_NKS_Shared.LGA_NKS_ContextSwitch as ctx_sw

        calls_a = []
        calls_b = []

        cb_a = lambda b: calls_a.append(b)
        cb_b = lambda b: calls_b.append(b)
        self.assertTrue(ctx_sw.subscribe_backend_change(cb_a, key="test_reload_key"))
        self.assertTrue(ctx_sw.subscribe_backend_change(cb_b, key="test_reload_key"))
        ctx_sw.notify_backend_change("shotsync")
        self.assertEqual(calls_a, [])
        self.assertEqual(calls_b, ["shotsync"])
        self.assertTrue(ctx_sw.unsubscribe_backend_change(cb_b, key="test_reload_key"))
        ctx_sw.notify_backend_change("pipesync")
        self.assertEqual(calls_b, ["shotsync"])

    def test_session_info_negative_cache_blocks_error_cascade(self):
        sp_cli.invalidate_session_cache()
        calls = {"n": 0}

        def failing_proc(*args, **kwargs):
            calls["n"] += 1
            raise sp_cli.ShotSyncCliError("timeout", action="session_info", error_code="timeout")

        with mock.patch.object(sp_cli, "find_shotsync_binary", return_value=r"C:\Fake\ShotSync.exe"), \
             mock.patch.object(sp_cli, "_run_shotsync_process", side_effect=failing_proc):
            with self.assertRaises(sp_cli.ShotSyncCliError):
                sp_cli.get_session_info(context="studio", force_refresh=False)
            with self.assertRaises(sp_cli.ShotSyncCliError):
                sp_cli.get_session_info(context="studio", force_refresh=False)
            self.assertEqual(calls["n"], 1)

            # force_refresh ignora el cache negativo y reintenta
            with self.assertRaises(sp_cli.ShotSyncCliError):
                sp_cli.get_session_info(context="studio", force_refresh=True)
            self.assertEqual(calls["n"], 2)
        sp_cli.invalidate_session_cache()

    def test_preflight_reuses_session_paths_and_avoids_extra_calls_on_error(self):
        sp_cache = Path(self.tmp.name) / "sp_preflight_cache"
        sp_cache.mkdir(parents=True, exist_ok=True)
        db_file = sp_cache / "pipesync.db"
        db_file.write_bytes(b"sqlite")
        stats_file = sp_cache / "pipesync_stats.db"
        stats_file.write_bytes(b"sqlite")

        rich_session = sp_cli.ShotSyncSessionInfo(
            ok=True,
            has_session=True,
            device_approved=True,
            db_path=str(db_file),
            stats_db_path=str(stats_file),
            cache_dir=str(sp_cache),
        )
        with mock.patch.object(sp_cli, "find_shotsync_binary", return_value=r"C:\Fake\ShotSync.exe"), \
             mock.patch.object(sp_cli, "get_session_info", return_value=rich_session), \
             mock.patch.object(ps_preflight, "get_pipesync_db_path") as db_path_mock:
            ok, msg, st = ps_preflight.validate_pull_preflight()
            self.assertTrue(ok, msg)
            db_path_mock.assert_not_called()
            self.assertEqual(os.path.normpath(st["db_path"]), os.path.normpath(str(db_file)))
            self.assertEqual(os.path.normpath(st["stats_db_path"]), os.path.normpath(str(stats_file)))

        with mock.patch.object(sp_cli, "find_shotsync_binary", return_value=r"C:\Fake\ShotSync.exe"), \
             mock.patch.object(sp_cli, "get_session_info", side_effect=sp_cli.ShotSyncCliError("down")), \
             mock.patch.object(ps_preflight, "get_pipesync_db_path") as db_path_mock:
            ok, msg, st = ps_preflight.validate_push_preflight()
            self.assertFalse(ok)
            self.assertIn("down", msg)
            db_path_mock.assert_not_called()

    def test_config_caches_do_not_leak_previous_backend_data_on_read_error(self):
        db1 = Path(self.tmp.name) / "ok_stats.db"
        db_bad = Path(self.tmp.name) / "corrupt_stats.db"
        conn = sqlite3.connect(str(db1))
        conn.execute("CREATE TABLE projects (id INTEGER PRIMARY KEY, project_name TEXT)")
        conn.execute("CREATE TABLE project_settings_cache (project_id INTEGER PRIMARY KEY, settings_json TEXT)")
        conn.execute("INSERT INTO projects VALUES (1, 'PROJA')")
        conn.execute(
            "INSERT INTO project_settings_cache VALUES (1, ?)",
            (json.dumps({"vendors": ["VND1"], "color_management": {"enabled": True, "workspace": "acescg"}, "vendor_colors": {"VND1": "#112233"}}),),
        )
        conn.commit()
        conn.close()
        db_bad.write_bytes(b"not-a-valid-sqlite-database")

        active = [str(db1)]
        with mock.patch.object(vendors_cfg, "get_pipesync_db_path", side_effect=lambda *a, **k: active[0]), \
             mock.patch.object(cm_cfg, "get_pipesync_db_path", side_effect=lambda *a, **k: active[0]), \
             mock.patch.object(vendor_colors_cfg, "get_pipesync_db_path", side_effect=lambda *a, **k: active[0]):
            vendors_cfg.refresh_vendors_cache()
            cm_cfg.refresh_cache()
            vendor_colors_cfg.refresh_vendor_colors_cache()
            self.assertEqual(vendors_cfg.get_vendor_codes("PROJA"), {"VND1"})
            self.assertEqual(cm_cfg.get_color_management("PROJA")["workspace"], "acescg")
            self.assertEqual(vendor_colors_cfg.find_vendor_color("VND1", "PROJA"), "#112233")

            active[0] = str(db_bad)
            self.assertEqual(vendors_cfg.get_vendor_codes("PROJA"), set())
            self.assertIsNone(cm_cfg.get_color_management("PROJA"))
            self.assertIsNone(vendor_colors_cfg.find_vendor_color("VND1", "PROJA"))


if __name__ == "__main__":
    unittest.main()
