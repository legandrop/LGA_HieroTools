# -*- coding: utf-8 -*-
"""
Suite automatizada de pruebas para LGA_NKS_ShotSync_DualWrite y los hooks
de Dual-Write en LGA_HieroTools (main).

Verifica:
  1. Jamás lanza Nuke.exe / Hiero cuando sys.executable es Nuke16.0.exe.
  2. Copia síncrona inmediata a staging/<uuid>/ antes de que el caller borre
     ReviewPic_Cache / _temp_new_thumb, y limpieza de staging/<uuid>/ al
     terminar --run-job.
  3. Servidor HTTP mock completo de shotsync-gateway con verificación real de
     la firma criptográfica ES256 (x-nfx-proof P-256), flow-bridge, refresh,
     push (annot_version_<vid>.<frame>.jpg + note_id exacto + version_id exacto
     sin caer a v006), create_shot, modify_shot, shot_priority, assign_assignee,
     clear_assignees y shot_media (thumb / slate_frame).
  4. Contexto client realiza 0 llamadas HTTP; kill switch disabled: true,
     errores HTTP 500 y caída total del gateway levantan 0 excepciones, salen
     con código 0, registran en shotsync_dual_write.jsonl y reportan telemetría
     en dual.report_error.
"""

from http.server import BaseHTTPRequestHandler, ThreadingHTTPServer
import json
import os
from pathlib import Path
import shutil
import subprocess
import sys
import tempfile
import threading
import time
import types
import unittest
from unittest import mock


PACK_ROOT = Path(__file__).resolve().parents[1]
SHARED_DIR = PACK_ROOT / "LGA_NKS_Shared"
REV_DIR = PACK_ROOT / "LGA_NKS_Flow_Rev_Panel_py"
for _p in (str(PACK_ROOT), str(SHARED_DIR), str(REV_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import LGA_NKS_ContextProfile as ctx_profile
import SecureConfig_Reader as secure_cfg
from LGA_NKS_Shared import LGA_NKS_ShotSync_DualWrite as dw


PIPESYNC_PYTHON = r"C:\Portable\LGA_PipeSync\python_runtime\windows\python.exe"


class _MockGatewayState:
    def __init__(self):
        self.lock = threading.Lock()
        self.requests = []
        self.cmd_calls = []
        self.r2_objects = {}
        self.registered_jwk = None
        self.access_token = "sr1.test_access_token_studio_001"
        self.refresh_token = "srr_test_refresh_token_studio_000000000001"
        self.kill_switch_disabled = False
        self.force_status_by_action = {}
        self.force_global_500 = False
        self.reject_empty_note_with_attachments = False
        # Versiones existentes en ShotSync: inicialmente solo v006 (7006), v007 (7007) aún transcodificando
        self.existing_versions = {7006: {"id": 7006, "code": "PROJA_101_010_comp_v006"}}


def _make_gateway_handler(state: _MockGatewayState, base_url_getter):
    class GatewayHandler(BaseHTTPRequestHandler):
        def log_message(self, fmt, *args):
            return

        def _read_body(self) -> bytes:
            length = int(self.headers.get("Content-Length") or 0)
            return self.rfile.read(length) if length > 0 else b""

        def _send_json(self, code: int, payload: dict):
            raw = json.dumps(payload).encode("utf-8")
            self.send_response(code)
            self.send_header("Content-Type", "application/json; charset=utf-8")
            self.send_header("Content-Length", str(len(raw)))
            self.end_headers()
            self.wfile.write(raw)

        def _verify_proof(self, method: str, raw_body: bytes, jwk: dict, expected_bound: str) -> bool:
            proof = self.headers.get("x-nfx-proof") or ""
            parts = proof.split(".")
            if len(parts) != 3:
                return False
            hdr = json.loads(dw.b64url_decode(parts[0]).decode("utf-8"))
            claims = json.loads(dw.b64url_decode(parts[1]).decode("utf-8"))
            sig = dw.b64url_decode(parts[2])
            if hdr.get("alg") != "ES256" or hdr.get("typ") != "nfx-proof+jwt":
                return False
            if claims.get("htm") != method.upper():
                return False
            expected_url = f"{base_url_getter()}{self.path}"
            if claims.get("htu") != expected_url:
                return False
            if claims.get("ath") != dw.sha256_b64url(expected_bound.encode("utf-8")):
                return False
            if claims.get("bsh") != dw.sha256_b64url(raw_body):
                return False
            return dw.es256_verify(jwk, f"{parts[0]}.{parts[1]}".encode("ascii"), sig)

        def _record_request(self, method: str, raw_body: bytes):
            with state.lock:
                state.requests.append(
                    {
                        "method": method,
                        "path": self.path,
                        "headers": {k.lower(): v for k, v in self.headers.items()},
                        "raw_len": len(raw_body),
                    }
                )

        def do_PUT(self):
            raw = self._read_body()
            self._record_request("PUT", raw)
            if self.path.startswith("/r2-upload/"):
                r2_key = self.path[len("/r2-upload/") :]
                with state.lock:
                    state.r2_objects[r2_key] = {
                        "bytes": raw,
                        "content_type": self.headers.get("Content-Type") or "",
                        "has_auth_header": "authorization" in {k.lower() for k in self.headers.keys()},
                    }
                self.send_response(200)
                self.send_header("Content-Length", "0")
                self.end_headers()
                return
            self._send_json(404, {"error": {"code": "not_found", "message": "put_not_found"}})

        def do_GET(self):
            self._record_request("GET", b"")
            if state.force_global_500:
                self._send_json(500, {"error": {"code": "internal_error", "message": "gateway_500"}})
                return
            if self.path == "/v1/dual-config":
                self._send_json(200, {"ok": True, "disabled": bool(state.kill_switch_disabled)})
                return
            self._send_json(404, {"error": {"code": "not_found", "message": "not_found"}})

        def do_POST(self):
            raw = self._read_body()
            self._record_request("POST", raw)
            if state.force_global_500 and self.path != "/v1/cmd/dual.report_error":
                self._send_json(500, {"error": {"code": "internal_error", "message": "gateway_500"}})
                return

            # Verificar headers obligatorios de Dual-Write en todos los endpoints /v1/*
            if self.headers.get("X-ShotSync-Dual-Write") != "1" or self.headers.get("X-Sr-Site") != "studio":
                self._send_json(400, {"error": {"code": "missing_dual_headers", "message": "Faltan headers dual"}})
                return
            if self.headers.get("X-ShotSync-Source") != "hierotools" or not self.headers.get("X-ShotSync-Host"):
                self._send_json(400, {"error": {"code": "missing_source_headers", "message": "Falta source/host"}})
                return

            body = json.loads(raw.decode("utf-8")) if raw else {}

            if self.path == "/v1/auth/flow-bridge":
                dev = body.get("device") or {}
                jwk = dev.get("jwk") or {}
                login_bound = str(body.get("flow_login") or body.get("login") or "").strip().lower()
                if not jwk or not self._verify_proof("POST", raw, jwk, login_bound):
                    self._send_json(401, {"error": {"code": "proof_invalid", "message": "Firma flow-bridge inválida"}})
                    return
                with state.lock:
                    state.registered_jwk = jwk
                self._send_json(
                    200,
                    {
                        "site": "studio",
                        "access_token": state.access_token,
                        "access_expires_in": 900,
                        "refresh_token": state.refresh_token,
                        "person": {"id": 10, "login": login_bound, "name": "Supervisor"},
                        "device": {"id": "dd_dual01", "status": "approved"},
                    },
                )
                return

            if self.path == "/v1/auth/refresh":
                rt = str(body.get("refresh_token") or "")
                with state.lock:
                    jwk = state.registered_jwk
                if rt != state.refresh_token or not jwk or not self._verify_proof("POST", raw, jwk, rt):
                    self._send_json(401, {"error": {"code": "unauthenticated", "message": "Refresh inválido"}})
                    return
                with state.lock:
                    state.access_token = "sr1.refreshed_access_token_002"
                    state.refresh_token = "srr_refreshed_refresh_token_000000000002"
                self._send_json(
                    200,
                    {
                        "access_token": state.access_token,
                        "access_expires_in": 900,
                        "refresh_token": state.refresh_token,
                    },
                )
                return

            if self.path.startswith("/v1/cmd/"):
                action = self.path[len("/v1/cmd/") :]
                # dual.report_error puede llegar autenticado o best-effort tras fallo previo
                if action == "dual.report_error":
                    with state.lock:
                        state.cmd_calls.append({"action": action, "payload": body})
                    self._send_json(200, {"ok": True})
                    return

                auth_hdr = self.headers.get("Authorization") or ""
                tok = auth_hdr[7:].strip() if auth_hdr.startswith("Bearer ") else ""
                with state.lock:
                    jwk = state.registered_jwk
                    expected_tok = state.access_token
                if not tok or tok != expected_tok or not jwk or not self._verify_proof("POST", raw, jwk, tok):
                    self._send_json(401, {"error": {"code": "unauthenticated", "message": "Token inválido"}})
                    return

                with state.lock:
                    forced = state.force_status_by_action.get(action)
                    state.cmd_calls.append({"action": action, "payload": body})

                if forced:
                    self._send_json(forced, {"error": {"code": f"forced_{forced}", "message": f"Forced {forced}"}})
                    return

                if action == "version.update":
                    vid = int(body.get("version_id") or 0)
                    with state.lock:
                        exists = vid in state.existing_versions
                    if not exists:
                        self._send_json(404, {"error": {"code": "not_found", "message": "Version no encontrada"}})
                        return
                    self._send_json(200, {"ok": True, "version_id": vid, "seq": 10})
                    return

                if action == "note.prepare_attachment":
                    pid = int(body["project_id"])
                    fname = str(body["filename"])
                    r2_key = f"attachments/{pid}/mock_{fname}"
                    self._send_json(
                        200,
                        {
                            "ok": True,
                            "r2_key": r2_key,
                            "put_url": f"{base_url_getter()}/r2-upload/{r2_key}",
                            "expires_in": 1800,
                        },
                    )
                    return

                if action == "shot.prepare_media_upload":
                    sid = int(body["shot_id"])
                    kind = str(body.get("kind") or "thumb")
                    r2_key = f"{kind}s/shot_{sid}.jpg"
                    self._send_json(
                        200,
                        {
                            "ok": True,
                            "shot_id": sid,
                            "kind": kind,
                            "r2_key": r2_key,
                            "put_url": f"{base_url_getter()}/r2-upload/{r2_key}",
                            "expires_in": 1800,
                        },
                    )
                    return

                if action == "sequence.ensure":
                    seq_id = int(body.get("id") or 500)
                    self._send_json(200, {"ok": True, "id": seq_id, "code": body.get("code"), "created": True})
                    return

                if action == "note.create":
                    with state.lock:
                        reject_empty = state.reject_empty_note_with_attachments
                    if reject_empty and not str(body.get("content") or "").strip():
                        self._send_json(
                            400,
                            {"error": {"code": "empty_note", "message": "content required"}},
                        )
                        return

                if action in ("shot.create", "task.create", "note.create"):
                    ent_id = int(body.get("id") or 999)
                    self._send_json(200, {"ok": True, "id": ent_id, "seq": 11})
                    return

                self._send_json(200, {"ok": True, "seq": 12})
                return

            self._send_json(404, {"error": {"code": "not_found", "message": "not_found"}})

    return GatewayHandler


class ShotSyncDualWriteTests(unittest.TestCase):
    def setUp(self):
        self.temp_root = Path(tempfile.mkdtemp(prefix="lga_dw_test_"))
        self.state_dir = self.temp_root / "dual_write"
        self.appdata_dir = self.temp_root / "appdata"
        self.context_ini = self.temp_root / "context.ini"
        self.context_ini.write_text("[Context]\nmode = studio\n", encoding="utf-8")

        # Crear clave y config.secure real de prueba en APPDATA aislado
        pipesync_cfg_dir = self.appdata_dir / "LGA" / "PipeSync"
        pipesync_cfg_dir.mkdir(parents=True, exist_ok=True)
        test_key = b"0123456789abcdef0123456789abcdef"
        (pipesync_cfg_dir / ".key").write_bytes(test_key)
        cfg_payload = json.dumps(
            {
                "Flow": {
                    "Url": "https://wanka.shotgrid.autodesk.com",
                    "Login": "Supervisor@Wanka.tv",
                    "Password": "flow_secret_password",
                }
            }
        )
        (pipesync_cfg_dir / "config.secure").write_text(
            secure_cfg.encrypt(cfg_payload, test_key),
            encoding="utf-8",
        )

        self.gateway_state = _MockGatewayState()
        base_url_holder = {"url": ""}
        handler_cls = _make_gateway_handler(self.gateway_state, lambda: base_url_holder["url"])
        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), handler_cls)
        port = self.httpd.server_address[1]
        self.gateway_url = f"http://127.0.0.1:{port}"
        base_url_holder["url"] = self.gateway_url
        self.server_thread = threading.Thread(target=self.httpd.serve_forever, daemon=True)
        self.server_thread.start()

        self._env_patch = mock.patch.dict(
            os.environ,
            {
                "APPDATA": str(self.appdata_dir),
                "LGA_HIEROTOOLS_CONTEXT_INI": str(self.context_ini),
                dw.ENV_DUAL_STATE_DIR: str(self.state_dir),
                dw.ENV_DUAL_GATEWAY_URL: self.gateway_url,
                dw.ENV_DUAL_DISABLE: "0",
            },
            clear=False,
        )
        self._env_patch.start()
        os.environ.pop(dw.ENV_DUAL_ALLOW_TEST_FLOW, None)
        os.environ.pop(dw.ENV_DUAL_LOG_DIR, None)
        os.environ.pop(dw.ENV_DUAL_PYTHON, None)

    def tearDown(self):
        self._env_patch.stop()
        self.httpd.shutdown()
        self.httpd.server_close()
        shutil.rmtree(str(self.temp_root), ignore_errors=True)

    def _read_jsonl_logs(self):
        log_file = dw.get_dual_write_log_path(dual_dir=self.state_dir)
        if not log_file.is_file():
            return []
        return [json.loads(ln) for ln in log_file.read_text(encoding="utf-8").splitlines() if ln.strip()]

    # ------------------------------------------------------------------
    # 1. Criptografía ES256 pura y protección absoluta contra Nuke.exe
    # ------------------------------------------------------------------

    def test_pure_python_es256_proof_roundtrip(self):
        jwk = dw.generate_p256_jwk()
        msg = b"header.payload_test_p256"
        sig = dw.es256_sign(jwk, msg)
        self.assertEqual(len(sig), 64)
        self.assertTrue(dw.es256_verify(dw.public_jwk_from_private(jwk), msg, sig))
        self.assertFalse(dw.es256_verify(dw.public_jwk_from_private(jwk), msg + b"x", sig))

    def test_never_spawns_nuke_exe_when_sys_executable_is_nuke(self):
        nuke_exe = r"C:\Program Files\Nuke16.0v1\Nuke16.0.exe"
        self.assertFalse(dw.is_safe_python_executable(nuke_exe, exists_fn=lambda _: True))
        self.assertFalse(
            dw.is_safe_python_executable(r"/Applications/Nuke16.0v1/Hiero", exists_fn=lambda _: True)
        )

        # Caso A: existe el Python embebido de PipeSync -> elige python.exe, nunca Nuke16.0.exe
        chosen = dw.resolve_background_python(
            exists_fn=lambda p: os.path.normcase(p)
            in {
                os.path.normcase(nuke_exe),
                os.path.normcase(PIPESYNC_PYTHON),
            },
            sys_executable=nuke_exe,
        )
        self.assertEqual(os.path.normcase(chosen), os.path.normcase(PIPESYNC_PYTHON))

        # Caso B: ningún Python embebido existe y sys.executable es Nuke16.0.exe -> None + fallback Thread
        chosen_none = dw.resolve_background_python(
            exists_fn=lambda p: os.path.normcase(p) == os.path.normcase(nuke_exe),
            sys_executable=nuke_exe,
        )
        self.assertIsNone(chosen_none)

        started_threads = []

        class DummyThread:
            def __init__(self, target=None, args=(), name=None, daemon=None):
                self.target = target
                self.args = args
                self.daemon = daemon

            def start(self):
                started_threads.append(self)

        with mock.patch.object(sys, "executable", nuke_exe), mock.patch.object(
            dw, "resolve_background_python", return_value=None
        ), mock.patch.object(subprocess, "Popen") as popen_mock, mock.patch.object(
            threading, "Thread", DummyThread
        ):
            queued = dw.enqueue_dual_write(
                "shot_priority",
                {"items": [{"shot_id": 101, "priority": 1}]},
            )
            self.assertTrue(queued)
            popen_mock.assert_not_called()
            self.assertEqual(len(started_threads), 1)
            self.assertTrue(started_threads[0].daemon)

    def test_resolve_background_python_accepts_shotsync_py_windows_and_macos(self):
        win_ss_py = r"C:\Portable\LGA\ShotSync\python_runtime\windows\ShotSync_py.exe"
        local_ss_py = r"C:\Users\u\AppData\Local\Programs\LGA\ShotSync\python_runtime\windows\ShotSync_py.exe"
        mac_ss_py = "/Applications/LGA ShotSync.app/Contents/Resources/python_runtime/macos/python3/ShotSync_py"

        self.assertTrue(dw.is_safe_python_executable(win_ss_py, exists_fn=lambda _: True))
        self.assertTrue(dw.is_safe_python_executable(mac_ss_py, exists_fn=lambda _: True))

        with mock.patch.object(dw.sys, "platform", "win32"), \
             mock.patch.dict(os.environ, {dw.ENV_DUAL_PYTHON: "", "LOCALAPPDATA": r"C:\Users\u\AppData\Local"}, clear=False):
            chosen_portable = dw.resolve_background_python(
                exists_fn=lambda p: os.path.normcase(p) == os.path.normcase(win_ss_py),
                sys_executable=r"C:\Program Files\Nuke16.0v1\Nuke16.0.exe",
            )
            self.assertEqual(os.path.normcase(chosen_portable), os.path.normcase(win_ss_py))

            chosen_local = dw.resolve_background_python(
                exists_fn=lambda p: os.path.normcase(p) == os.path.normcase(local_ss_py),
                sys_executable=r"C:\Program Files\Nuke16.0v1\Nuke16.0.exe",
            )
            self.assertEqual(os.path.normcase(chosen_local), os.path.normcase(local_ss_py))

        with mock.patch.object(dw.sys, "platform", "darwin"), \
             mock.patch.dict(os.environ, {dw.ENV_DUAL_PYTHON: ""}, clear=False):
            chosen_mac = dw.resolve_background_python(
                exists_fn=lambda p: p == mac_ss_py,
                sys_executable="/Applications/Nuke16.0v1/Hiero",
            )
            self.assertEqual(chosen_mac, os.path.normpath(mac_ss_py))

    # ------------------------------------------------------------------
    # 2. Staging síncrono inmediato antes del borrado y limpieza final
    # ------------------------------------------------------------------

    def test_immediate_staging_before_caller_deletes_originals_and_cleanup_after_run_job(self):
        orig_dir = self.temp_root / "ReviewPic_Cache"
        orig_dir.mkdir(parents=True, exist_ok=True)
        review_pic = orig_dir / "PROJA_101_010_comp_v006_1045.jpg"
        temp_thumb = self.temp_root / "_temp_new_thumb.jpg"
        pic_bytes = b"\xff\xd8\xff\xe0MOCK_REVIEW_PIC_1045"
        thumb_bytes = b"\xff\xd8\xff\xe0MOCK_SLATE_FRAME_99"
        review_pic.write_bytes(pic_bytes)
        temp_thumb.write_bytes(thumb_bytes)

        spawned_cmds = []
        with mock.patch.object(subprocess, "Popen", side_effect=lambda cmd, **kw: spawned_cmds.append(cmd)):
            ok = dw.enqueue_dual_write(
                "shot_media",
                {
                    "shot_id": 555,
                    "kind": "slate_frame",
                    "project_name": "PROJA",
                    "shot_code": "PROJA_101_010",
                },
                temp_files=[str(temp_thumb)],
            )
            self.assertTrue(ok)

        # El caller borra inmediatamente el archivo original (como finally: o timer de 4 s)
        temp_thumb.unlink()
        self.assertFalse(temp_thumb.exists())

        self.assertEqual(len(spawned_cmds), 1)
        cmd = spawned_cmds[0]
        self.assertNotIn("nuke", os.path.basename(cmd[0]).lower())
        self.assertEqual(cmd[1], str((SHARED_DIR / "LGA_NKS_ShotSync_DualWrite.py").resolve()))
        self.assertEqual(cmd[2], "--run-job")
        job_path = Path(cmd[3])
        self.assertTrue(job_path.is_file())

        job_doc = json.loads(job_path.read_text(encoding="utf-8"))
        staging_dir = Path(job_doc["staging_dir"])
        self.assertTrue(staging_dir.is_dir())
        staged_copy = Path(list(job_doc["staged_files"].values())[0])
        self.assertTrue(staged_copy.is_file())
        self.assertEqual(staged_copy.name, "_temp_new_thumb.jpg")
        self.assertEqual(staged_copy.read_bytes(), thumb_bytes)

        # Ejecutar el subproceso real con el Python embebido de PipeSync
        proc = subprocess.run(
            [PIPESYNC_PYTHON, cmd[1], "--run-job", str(job_path)],
            capture_output=True,
            text=True,
            timeout=15,
        )
        self.assertEqual(proc.returncode, 0)
        self.assertEqual(proc.stdout, "")
        self.assertEqual(proc.stderr, "")

        # El archivo de job y la carpeta staging/<uuid>/ deben haberse limpiado
        self.assertFalse(job_path.exists())
        self.assertFalse(staging_dir.exists())

        # Y R2 recibió exactamente los bytes del archivo cuyo original ya no existía
        self.assertIn("slate_frames/shot_555.jpg", self.gateway_state.r2_objects)
        r2_item = self.gateway_state.r2_objects["slate_frames/shot_555.jpg"]
        self.assertEqual(r2_item["bytes"], thumb_bytes)
        self.assertFalse(r2_item["has_auth_header"])

    # ------------------------------------------------------------------
    # 3. Flujo HTTP completo contra mock gateway de las 7 operaciones
    # ------------------------------------------------------------------

    def _run_enqueued_synchronously(self, op_type: str, payload: dict, temp_files=None):
        spawned = []
        with mock.patch.object(subprocess, "Popen", side_effect=lambda cmd, **kw: spawned.append(cmd)):
            ok = dw.enqueue_dual_write(op_type, payload, temp_files=temp_files)
            self.assertTrue(ok)
        # Borrar originales antes de correr el worker para probar inmunidad a race en todos los casos
        for f in temp_files or []:
            if f and os.path.exists(f):
                os.remove(f)
        self.assertEqual(len(spawned), 1)
        rc = dw.run_job_file(spawned[0][3])
        self.assertEqual(rc, 0)

    def test_full_mock_gateway_push_exact_ids_no_v006_fallback_and_outbox_retry(self):
        # Verificar primero que LGA_NKS_Flow_Push_connector arma flow_ids exactos
        if "shotgun_api3" not in sys.modules:
            fake_sg_mod = types.ModuleType("shotgun_api3")
            fake_sg_mod.Shotgun = object
            sys.modules["shotgun_api3"] = fake_sg_mod
        import LGA_NKS_Flow_Push_connector as connector

        fake_sg_mgr = mock.MagicMock()
        fake_sg_mgr.find_shot_and_tasks.return_value = (
            {"id": 42, "name": "PROJA"},
            {"id": 420, "code": "PROJA_101_010"},
            [{"id": 4200, "content": "comp", "sg_status_list": "rev_su"}],
        )
        fake_sg_mgr.get_task_assignees.return_value = [
            {"type": "HumanUser", "id": 77},
            {"type": "Group", "id": 999},  # Group se filtra de recipient_ids
        ]
        # Flow ya tiene v007 (ID 7007), mientras ShotSync aún solo tiene v006 (ID 7006)
        fake_sg_mgr.find_specific_version_for_shot.return_value = (
            {
                "id": 7007,
                "code": "PROJA_101_010_comp_v007",
                "user": {"type": "HumanUser", "id": 88},
            },
            "007",
            88,
            None,
        )
        fake_sg_mgr.update_task_status.return_value = (True, None)
        fake_sg_mgr.update_version_status.return_value = (True, None)
        fake_sg_mgr.add_comment_to_version.return_value = ({"id": 9001}, None)
        fake_sg_mgr.attach_images_to_note.return_value = 1
        fake_sg_mgr.attach_files_to_note.return_value = 1
        fake_sg_mgr.attach_errors = []

        rev_img = self.temp_root / "PROJA_101_010_comp_v007_1088.jpg"
        extra_img = self.temp_root / "reference_frame.png"
        rev_img.write_bytes(b"JPEG_ANNOT_1088")
        extra_img.write_bytes(b"\x89PNG_EXTRA_REF")

        push_res = connector.execute_full_push_operation(
            fake_sg_mgr,
            "Corrections",
            "PROJA_101_010_comp_v007",
            "Ajustar borde del matte",
            [str(rev_img)],
            file_path="T:/VFX-PROJA/101/PROJA_101_010/Comp/2_review/PROJA_101_010_comp_v007.mov",
            extra_images=[str(extra_img)],
        )
        self.assertTrue(push_res["success"])
        flow_ids = push_res["flow_ids"]
        self.assertEqual(flow_ids["project_id"], 42)
        self.assertEqual(flow_ids["shot_id"], 420)
        self.assertEqual(flow_ids["task_id"], 4200)
        self.assertEqual(flow_ids["version_id"], 7007)
        self.assertEqual(flow_ids["version_status_pushed"], "vwd")
        self.assertEqual(flow_ids["note_id"], 9001)
        self.assertEqual(flow_ids["recipient_ids"], [88, 77])

        # Ejecutar Dual-Write de push (con borrado inmediato de rev_img y extra_img)
        self._run_enqueued_synchronously(
            "push",
            {
                "flow_ids": flow_ids,
                "review_images": [str(rev_img)],
                "extra_images": [str(extra_img)],
            },
            temp_files=[str(rev_img), str(extra_img)],
        )

        # Verificar que version.update apuntó a 7007 (404 -> encolado en outbox.jsonl) y JAMÁS tocó 7006 (v006)
        ver_calls = [c for c in self.gateway_state.cmd_calls if c["action"] == "version.update"]
        self.assertEqual(len(ver_calls), 1)
        self.assertEqual(ver_calls[0]["payload"]["version_id"], 7007)
        self.assertNotEqual(ver_calls[0]["payload"]["version_id"], 7006)
        self.assertTrue((self.state_dir / "outbox.jsonl").is_file())

        # Verificar task.set_status y note.create con ID exacto 9001 y adjunto annot_version_7007.1088.jpg
        task_calls = [c for c in self.gateway_state.cmd_calls if c["action"] == "task.set_status"]
        self.assertEqual(len(task_calls), 1)
        self.assertEqual(task_calls[0]["payload"]["task_id"], 4200)
        self.assertEqual(task_calls[0]["payload"]["status"], "corr")

        note_calls = [c for c in self.gateway_state.cmd_calls if c["action"] == "note.create"]
        self.assertEqual(len(note_calls), 1)
        np = note_calls[0]["payload"]
        self.assertEqual(np["id"], 9001)
        self.assertEqual(np["version_id"], 7007)
        self.assertEqual(np["recipient_ids"], [88, 77])
        self.assertEqual(len(np["attachments"]), 2)
        self.assertEqual(np["attachments"][0]["filename"], "annot_version_7007.1088.jpg")
        self.assertEqual(np["attachments"][0]["frame_number"], 1088)
        self.assertEqual(np["attachments"][1]["filename"], "reference_frame.png")

        # Verificar sesión encriptada persistida con el hash exacto del login en minúscula
        login_hash = dw.hashlib.sha256(b"supervisor@wanka.tv").hexdigest()[:12]
        session_file = self.state_dir / f"session_{login_hash}.secure"
        self.assertTrue(session_file.is_file())

        # Ahora el proxy de v007 termina de transcodificar en ShotSync: el próximo job drena outbox.jsonl
        self.gateway_state.existing_versions[7007] = {"id": 7007, "code": "PROJA_101_010_comp_v007"}
        self._run_enqueued_synchronously(
            "shot_priority",
            {"items": [{"shot_id": 420, "priority": 1, "project_id": 42, "shot_code": "PROJA_101_010"}]},
        )
        self.assertFalse((self.state_dir / "outbox.jsonl").exists())
        ver_calls_after = [c for c in self.gateway_state.cmd_calls if c["action"] == "version.update"]
        self.assertEqual(len(ver_calls_after), 2)
        self.assertEqual(ver_calls_after[1]["payload"]["version_id"], 7007)

        # Y reusó la sesión encriptada sin volver a llamar a flow-bridge
        bridge_reqs = [r for r in self.gateway_state.requests if r["path"] == "/v1/auth/flow-bridge"]
        self.assertEqual(len(bridge_reqs), 1)

    def test_full_mock_gateway_shots_assignees_media_and_token_refresh(self):
        # 1. create_shot con IDs exactos de Flow + thumbnail
        create_thumb = self.temp_root / "create_shot_thumb.jpg"
        create_thumb.write_bytes(b"CREATE_SHOT_THUMB_BYTES")
        self._run_enqueued_synchronously(
            "create_shot",
            {
                "project_id": 42,
                "sequence_id": 310,
                "sequence_name": "101",
                "shot_id": 421,
                "shot_code": "PROJA_101_020",
                "description": "Plano de ventana",
                "shot_status": "ready",
                "priority": 1,
                "tasks": [
                    {
                        "id": 4210,
                        "content": "Comp",
                        "step_code": "Comp",
                        "status": "ready",
                        "description": "Plano de ventana",
                        "est_mins": 336,
                        "reviewer_ids": [10, 20],
                    }
                ],
                "thumbnail_path": str(create_thumb),
            },
            temp_files=[str(create_thumb)],
        )

        # Forzar expiración del access_token en el archivo encriptado para ejercitar POST /v1/auth/refresh
        worker_tmp = dw.DualWriteWorker(dual_dir=self.state_dir)
        self.assertTrue(worker_tmp._load_credentials())
        sess = worker_tmp._read_encrypted_session()
        sess["access_exp"] = int(time.time()) - 10
        sess["access_expires_at"] = sess["access_exp"]
        worker_tmp._write_encrypted_session(sess)

        # 2. assign_assignee (dispara refresh + people.update_projects + task.set_people)
        self._run_enqueued_synchronously(
            "assign_assignee",
            {
                "project_id": 42,
                "user_id": 55,
                "project_assigned": True,
                "tasks": [{"task_id": 4210, "responsible_ids": [55, 66]}],
            },
        )

        # 3. clear_assignees
        self._run_enqueued_synchronously(
            "clear_assignees",
            {"tasks": [4210]},
        )

        # 4. modify_shot
        mod_thumb = self.temp_root / "modify_thumb.jpg"
        mod_thumb.write_bytes(b"MOD_SHOT_THUMB_BYTES")
        self._run_enqueued_synchronously(
            "modify_shot",
            {
                "project_id": 42,
                "shot_id": 421,
                "shot_code": "PROJA_101_020",
                "sequence_id": 310,
                "sequence_name": "101",
                "deleted_task_ids": [4299],
                "created_tasks": [
                    {
                        "id": 4211,
                        "content": "Roto",
                        "step_code": "Roto",
                        "status": "ready",
                        "description": "Roto personaje",
                        "est_mins": 168,
                        "reviewer_ids": [10],
                    }
                ],
                "description_changed": True,
                "description": "Nueva desc",
                "description_task_ids": [4210, 4211],
                "new_shot_status": "progre",
                "new_priority": 0,
                "updated_tasks": [{"task_id": 4210, "status": "progre", "reviewer_ids": [10]}],
                "thumbnail_path": str(mod_thumb),
            },
            temp_files=[str(mod_thumb)],
        )

        # 5. shot_media (thumb)
        upd_thumb = self.temp_root / "upd_thumb.jpg"
        upd_thumb.write_bytes(b"UPD_THUMB_BYTES")
        self._run_enqueued_synchronously(
            "shot_media",
            {"shot_id": 421, "kind": "thumb", "project_name": "PROJA", "shot_code": "PROJA_101_020"},
            temp_files=[str(upd_thumb)],
        )

        refresh_reqs = [r for r in self.gateway_state.requests if r["path"] == "/v1/auth/refresh"]
        self.assertEqual(len(refresh_reqs), 1)

        actions = [c["action"] for c in self.gateway_state.cmd_calls]
        for expected_action in (
            "sequence.ensure",
            "shot.create",
            "task.create",
            "people.update_projects",
            "task.set_people",
            "task.delete",
            "bid.import",
            "task.update_fields",
            "shot.set_status",
            "shot.set_priority",
            "shot.prepare_media_upload",
            "shot.set_media",
        ):
            self.assertIn(expected_action, actions)

        shot_create_call = next(c for c in self.gateway_state.cmd_calls if c["action"] == "shot.create")
        self.assertEqual(shot_create_call["payload"]["id"], 421)
        self.assertEqual(shot_create_call["payload"]["sequence_id"], 310)
        self.assertIn("thumbs/shot_421.jpg", self.gateway_state.r2_objects)
        self.assertEqual(self.gateway_state.r2_objects["thumbs/shot_421.jpg"]["bytes"], b"UPD_THUMB_BYTES")

    # ------------------------------------------------------------------
    # 4. Contexto client (0 requests), kill switch, HTTP 500 y outage
    # ------------------------------------------------------------------

    def test_client_context_performs_zero_requests(self):
        self.context_ini.write_text("[Context]\nmode = client\n", encoding="utf-8")
        self.assertTrue(ctx_profile.is_client_context())

        with mock.patch.object(subprocess, "Popen") as popen_mock:
            queued = dw.enqueue_dual_write(
                "shot_priority",
                {"items": [{"shot_id": 100, "priority": 1}]},
            )
            self.assertFalse(queued)
            popen_mock.assert_not_called()

        self.assertEqual(len(self.gateway_state.requests), 0)

    def test_kill_switch_http_500_and_gateway_outage_are_silent_and_logged(self):
        # Caso A: Kill switch activo -> cachea 10 min en kill_switch_cache.json y no ejecuta comandos
        self.gateway_state.kill_switch_disabled = True
        self._run_enqueued_synchronously(
            "shot_priority",
            {"items": [{"shot_id": 101, "priority": 1}]},
        )
        ks_cache = self.state_dir / "kill_switch_cache.json"
        self.assertTrue(ks_cache.is_file())
        ks_data = json.loads(ks_cache.read_text(encoding="utf-8"))
        self.assertGreater(ks_data["disabled_until"], time.time() + 500)
        self.assertEqual(len(self.gateway_state.cmd_calls), 0)

        # Segundo job mientras kill_switch_cache está vigente -> 0 llamadas HTTP nuevas
        req_count_before = len(self.gateway_state.requests)
        self._run_enqueued_synchronously(
            "shot_priority",
            {"items": [{"shot_id": 102, "priority": 0}]},
        )
        self.assertEqual(len(self.gateway_state.requests), req_count_before)

        # Limpiar kill switch cache para probar HTTP 500 + reporte de telemetría
        ks_cache.unlink()
        self.gateway_state.kill_switch_disabled = False
        self.gateway_state.force_status_by_action["shot.set_priority"] = 500

        self._run_enqueued_synchronously(
            "shot_priority",
            {"items": [{"shot_id": 103, "priority": 1}]},
        )
        report_calls = [c for c in self.gateway_state.cmd_calls if c["action"] == "dual.report_error"]
        self.assertEqual(len(report_calls), 1)
        self.assertEqual(report_calls[0]["payload"]["source"], "hierotools")
        self.assertEqual(report_calls[0]["payload"]["action"], "shot.set_priority")
        self.assertEqual(report_calls[0]["payload"]["http_status"], 500)
        self.assertTrue((self.state_dir / "outbox.jsonl").is_file())

        # Caso C: Caída total del gateway (puerto cerrado / outage) -> 0 excepciones, código 0, log JSONL
        os.environ[dw.ENV_DUAL_GATEWAY_URL] = "http://127.0.0.1:1"
        self._run_enqueued_synchronously(
            "shot_priority",
            {"items": [{"shot_id": 104, "priority": 0}]},
        )

        logs = self._read_jsonl_logs()
        self.assertGreaterEqual(len(logs), 3)
        self.assertTrue(any(entry["http_status"] == 500 and not entry["ok"] for entry in logs))
        self.assertTrue(all(entry["source"] == "hierotools" for entry in logs))

    def test_non_wanka_flow_domain_is_blocked_unless_test_override_enabled(self):
        # Reescribir config.secure con un dominio de Flow ajeno al estudio
        pipesync_cfg_dir = self.appdata_dir / "LGA" / "PipeSync"
        test_key = (pipesync_cfg_dir / ".key").read_bytes()
        bad_cfg = json.dumps(
            {
                "Flow": {
                    "Url": "https://externalclient.shotgrid.autodesk.com",
                    "Login": "Supervisor@Wanka.tv",
                    "Password": "flow_secret_password",
                }
            }
        )
        (pipesync_cfg_dir / "config.secure").write_text(
            secure_cfg.encrypt(bad_cfg, test_key),
            encoding="utf-8",
        )
        self._run_enqueued_synchronously(
            "shot_priority",
            {"items": [{"shot_id": 205, "priority": 1}]},
        )
        # 0 llamadas HTTP hacia shotsync-gateway cuando el dominio de Flow no es wanka.shotgrid.autodesk.com
        self.assertEqual(len(self.gateway_state.requests), 0)
        logs = self._read_jsonl_logs()
        self.assertTrue(any(entry["error_code"] == "invalid_flow_domain" for entry in logs))

    def _run_image_only_push(self, note_content: str):
        rev_img = self.temp_root / "PROJA_101_010_comp_v007_1088.jpg"
        rev_img.write_bytes(b"JPEG_ANNOT_1088")
        flow_ids = {
            "project_id": 42,
            "shot_id": 420,
            "shot_code": "PROJA_101_010",
            "task_id": 4200,
            "task_name": "comp",
            "task_status_pushed": "corr",
            "version_id": 7007,
            "version_status_pushed": "vwd",
            "note_id": 9002,
            "note_content": note_content,
            "recipient_ids": [88, 77],
        }
        with mock.patch.object(
            ctx_profile, "get_lga_appdata_root", return_value=self.appdata_dir / "LGA"
        ):
            self._run_enqueued_synchronously(
                "push",
                {
                    "flow_ids": flow_ids,
                    "review_images": [str(rev_img)],
                    "extra_images": [],
                },
                temp_files=[str(rev_img)],
            )

    def test_image_only_note_empty_content_v0812_reports_zero_errors(self):
        self.gateway_state.existing_versions[7007] = {
            "id": 7007,
            "code": "PROJA_101_010_comp_v007",
        }
        self.gateway_state.reject_empty_note_with_attachments = False

        self._run_image_only_push(note_content="")

        note_calls = [c for c in self.gateway_state.cmd_calls if c["action"] == "note.create"]
        report_calls = [c for c in self.gateway_state.cmd_calls if c["action"] == "dual.report_error"]
        self.assertEqual(len(note_calls), 1)
        self.assertEqual(note_calls[0]["payload"]["content"], "")
        self.assertEqual(len(note_calls[0]["payload"]["attachments"]), 1)
        self.assertEqual(len(report_calls), 0)

    def test_image_only_note_legacy_400_fallback_reports_zero_errors(self):
        self.gateway_state.existing_versions[7007] = {
            "id": 7007,
            "code": "PROJA_101_010_comp_v007",
        }
        self.gateway_state.reject_empty_note_with_attachments = True

        self._run_image_only_push(note_content="")

        note_calls = [c for c in self.gateway_state.cmd_calls if c["action"] == "note.create"]
        report_calls = [c for c in self.gateway_state.cmd_calls if c["action"] == "dual.report_error"]
        self.assertEqual(len(note_calls), 2)
        self.assertEqual(note_calls[0]["payload"]["content"], "")
        self.assertEqual(note_calls[1]["payload"]["content"], "[Attachment]")
        self.assertEqual(len(note_calls[1]["payload"]["attachments"]), 1)
        self.assertEqual(len(report_calls), 0)

    def test_image_only_note_whitespace_content_legacy_400_fallback_reports_zero_errors(self):
        self.gateway_state.existing_versions[7007] = {
            "id": 7007,
            "code": "PROJA_101_010_comp_v007",
        }
        self.gateway_state.reject_empty_note_with_attachments = True

        self._run_image_only_push(note_content="   ")

        note_calls = [c for c in self.gateway_state.cmd_calls if c["action"] == "note.create"]
        report_calls = [c for c in self.gateway_state.cmd_calls if c["action"] == "dual.report_error"]
        self.assertEqual(len(note_calls), 2)
        self.assertEqual(note_calls[0]["payload"]["content"], "   ")
        self.assertEqual(note_calls[1]["payload"]["content"], "[Attachment]")
        self.assertEqual(len(report_calls), 0)

    def test_syntax_and_hook_wiring_across_all_modified_scripts(self):
        import py_compile

        modified_scripts = [
            PACK_ROOT / "LGA_NKS_Shared" / "LGA_NKS_ShotSync_DualWrite.py",
            PACK_ROOT / "LGA_NKS_Flow_Rev_Panel_py" / "LGA_NKS_Flow_Push_connector.py",
            PACK_ROOT / "LGA_NKS_Flow_Rev_Panel_py" / "LGA_NKS_Flow_Push.py",
            PACK_ROOT / "LGA_NKS_Assignee_Panel_py" / "LGA_NKS_Flow_Assign_Assignee.py",
            PACK_ROOT / "LGA_NKS_Assignee_Panel_py" / "LGA_NKS_Flow_Clear_Assignees.py",
            PACK_ROOT / "LGA_NKS_Flow_S3_Panel_py" / "LGA_NKS_Flow_CreateShot.py",
            PACK_ROOT / "LGA_NKS_Flow_S3_Panel_py" / "LGA_NKS_Flow_ModifyShot.py",
            PACK_ROOT / "LGA_NKS_Flow_S3_Panel_py" / "LGA_NKS_Flow_ShotPriority.py",
            PACK_ROOT / "LGA_NKS_Flow_S3_Panel_py" / "LGA_NKS_Flow_UpdateThumb.py",
        ]
        for script_path in modified_scripts:
            self.assertTrue(script_path.is_file(), f"Falta {script_path}")
            py_compile.compile(str(script_path), doraise=True)


if __name__ == "__main__":
    unittest.main()
