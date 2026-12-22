# -*- coding: utf-8 -*-
"""
HieroTools y PipeSync comparten la sesión del Dual-Write: un archivo, una llave.

Los dos guardan su sesión en `session_<huella>.secure`. Si uno no entiende lo que
escribió el otro, crea una llave nueva, y el servidor, que tiene un cupo por persona,
da de baja la que hace más que no se usa. Esa puede ser la de ShotSync.

Cada turno corre en un proceso aparte con el código real de cada lado, igual que en la
PC de una persona: el de este repo y el `shotsync_dual_write.py` de una PipeSync. El
servidor es de mentira, con las reglas del real: reconoce la PC por su llave, y renovar
la sesión invalida en el acto el token anterior.

Sin una PipeSync en la PC se saltean los turnos y quedan los tests del formato.
`LGA_PIPESYNC_PY_SCR` apunta a otra carpeta `py_scr`.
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
import unittest
from unittest import mock


PACK_ROOT = Path(__file__).resolve().parents[1]
SHARED_DIR = PACK_ROOT / "LGA_NKS_Shared"
for _p in (str(PACK_ROOT), str(SHARED_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import SecureConfig_Reader as secure_cfg
from LGA_NKS_Shared import LGA_NKS_ShotSync_DualWrite as dw


LOGIN = "persona@example.test"
PRIORITY = {"shot_id": 420, "priority": 1, "project_id": 42, "shot_code": "PROJA_101_010"}


def _find_pipesync_script():
    for root in (
        os.environ.get("LGA_PIPESYNC_PY_SCR"),
        "C:/Portable/LGA/PipeSync/py_scr",
        "C:/Portable/LGA_PipeSync/py_scr",
        "/Applications/LGA PipeSync.app/Contents/Resources/py_scr",
    ):
        if root and (Path(root) / "shotsync_dual_write.py").is_file():
            return Path(root) / "shotsync_dual_write.py"
    return None


SCRIPTS = {"hierotools": SHARED_DIR / "LGA_NKS_ShotSync_DualWrite.py", "pipesync": _find_pipesync_script()}


class _Gateway:
    """Servidor de mentira que anota quién ingresa, quién renueva y con cuántas llaves."""

    def __init__(self):
        self.lock = threading.RLock()
        self.sessions = {}
        self.logins = []
        self.refreshes = []
        self.commands = []
        self.rejected = []
        self.tokens = set()
        self.login_delay = 0.0
        self.login_started = threading.Event()
        self._count = 0
        gateway = self

        class Handler(BaseHTTPRequestHandler):
            def log_message(self, fmt, *args):
                return

            def _send(self, code, payload):
                raw = json.dumps(payload).encode("utf-8")
                self.send_response(code)
                self.send_header("Content-Type", "application/json; charset=utf-8")
                self.send_header("Content-Length", str(len(raw)))
                self.end_headers()
                self.wfile.write(raw)

            def _token(self):
                token = (self.headers.get("Authorization") or "").replace("Bearer ", "", 1)
                gateway.tokens.add(token)
                return token

            def do_GET(self):
                self._token()
                self._send(200, {"enabled": True, "disabled": False})

            def do_POST(self):
                raw = self.rfile.read(int(self.headers.get("Content-Length") or 0))
                who = self.headers.get("X-ShotSync-Source") or ""
                token = self._token()

                def signed_by(jwk, bound):
                    head, claims, sig = (self.headers.get("x-nfx-proof") or "..").split(".")
                    data = json.loads(dw.b64url_decode(claims).decode("utf-8"))
                    return (
                        data["htu"] == gateway.url + self.path
                        and data["ath"] == dw.sha256_b64url(bound.encode("utf-8"))
                        and data["bsh"] == dw.sha256_b64url(raw)
                        and dw.es256_verify(jwk, f"{head}.{claims}".encode("ascii"), dw.b64url_decode(sig))
                    )

                self._send(*gateway.answer(who, self.path, json.loads(raw.decode("utf-8")), token, signed_by))

        self.httpd = ThreadingHTTPServer(("127.0.0.1", 0), Handler)
        self.url = f"http://127.0.0.1:{self.httpd.server_address[1]}"
        threading.Thread(target=self.httpd.serve_forever, daemon=True).start()

    def close(self):
        self.httpd.shutdown()
        self.httpd.server_close()

    def _renew(self, jwk):
        self._count += 1
        session = {"jwk": jwk, "access": f"sr1.access_{self._count}", "refresh": f"srr_refresh_{self._count}"}
        self.sessions[(jwk["x"], jwk["y"])] = session
        return {
            "access_token": session["access"],
            "access_expires_in": 900,
            "refresh_token": session["refresh"],
        }

    def _session_by(self, field, value):
        return next((s for s in self.sessions.values() if value and s[field] == value), None)

    def expire_access(self):
        """Pasaron los 15 minutos: el token ya no vale, la sesión se puede renovar."""
        with self.lock:
            for session in self.sessions.values():
                session["access"] = ""

    def answer(self, who, path, body, token, signed_by):
        denied = (401, {"error": {"code": "unauthenticated", "message": "Sin sesion"}})
        if path == "/v1/auth/flow-bridge":
            jwk = body["device"]["jwk"]
            if not signed_by(jwk, body["flow_login"].lower()):
                return denied
            self.login_started.set()
            time.sleep(self.login_delay)
            with self.lock:
                self.logins.append(who)
                return 200, dict(
                    self._renew(jwk),
                    person={"id": 10, "login": LOGIN},
                    device={"id": "dd_1", "app": "shotsync-desktop", "name": "DualWrite:PC", "status": "approved"},
                )
        with self.lock:
            if path == "/v1/auth/refresh":
                session = self._session_by("refresh", body["refresh_token"])
                if session and signed_by(session["jwk"], body["refresh_token"]):
                    self.refreshes.append(who)
                    return 200, self._renew(session["jwk"])
            else:
                session = self._session_by("access", token)
                if session and signed_by(session["jwk"], token):
                    self.commands.append(who)
                    return 200, {"ok": True}
            self.rejected.append((who, path))
        return denied


class _SessionTestCase(unittest.TestCase):
    def setUp(self):
        self.root = Path(tempfile.mkdtemp(prefix="lga_sesion_"))
        self.addCleanup(shutil.rmtree, str(self.root), ignore_errors=True)
        self.gateway = self._gateway()
        self.state = self.root / "dual_write"
        self.state.mkdir()
        profile = self.root / "appdata" / "LGA" / "PipeSync"
        profile.mkdir(parents=True)
        key = b"0123456789abcdef0123456789abcdef"
        (profile / ".key").write_bytes(key)
        flow = {"Url": "https://flow.example.test", "Login": LOGIN.title(), "Password": "clave_de_prueba"}
        (profile / "config.secure").write_text(secure_cfg.encrypt(json.dumps({"Flow": flow}), key), encoding="utf-8")
        (self.root / "context.ini").write_text("[Context]\nmode = studio\n", encoding="utf-8")

        # Todo apunta a la carpeta de la prueba: ni el perfil ni la sesión de quien la corre.
        env = {k: v for k, v in os.environ.items() if not k.startswith(("SHOTPIPE_", "PIPESYNC_", "FILEMANAGERS3_"))}
        env.update(
            {
                "APPDATA": str(self.root / "appdata"),
                "LOCALAPPDATA": str(self.root / "localappdata"),
                "HOME": str(self.root),
                "LGA_HIEROTOOLS_CONTEXT_INI": str(self.root / "context.ini"),
                "FILEMANAGERS3_SECURE_CONFIG_PATH": str(profile / "config.secure"),
                "FILEMANAGERS3_KEY_PATH": str(profile / ".key"),
                "PIPESYNC_CONTEXT": "studio",
                "PIPESYNC_LOGS_DIR": str(self.root / "logs"),
                "PIPESYNC_CACHE_DIR": str(self.root / "cache"),
                "PYTHONDONTWRITEBYTECODE": "1",
                "SHOTSYNC_DUAL_WRITE_DISABLE": "0",
                dw.ENV_DUAL_DISABLE: "0",
                dw.ENV_DUAL_STATE_DIR: str(self.state),
                dw.ENV_DUAL_LOG_DIR: str(self.root / "logs"),
                dw.ENV_DUAL_GATEWAY_URL: self.gateway.url,
                dw.ENV_DUAL_ALLOW_TEST_FLOW: "1",
            }
        )
        patcher = mock.patch.dict(os.environ, env, clear=True)
        patcher.start()
        self.addCleanup(patcher.stop)

    def _gateway(self):
        gateway = _Gateway()
        self.addCleanup(gateway.close)
        return gateway

    def _worker(self):
        worker = dw.DualWriteWorker(dual_dir=self.state)
        self.assertTrue(worker._load_credentials())
        return worker

    def _saved(self):
        return self._worker()._read_encrypted_session()

    def _write(self, session):
        self._worker()._write_encrypted_session(session)


class SessionFormatTests(_SessionTestCase):
    """Lo que se lee y se escribe, sin necesitar una PipeSync."""

    @staticmethod
    def _pipesync_device(**changes):
        jwk = dw.generate_p256_jwk()
        device = {
            "name": "DualWrite:PC",
            "d": int.from_bytes(dw.b64url_decode(jwk["d"]), "big"),
            "jwk": dw.public_jwk_from_private(jwk),
        }
        device.update(changes)
        return jwk, device

    def test_reads_the_key_where_pipesync_keeps_it(self):
        jwk, device = self._pipesync_device()
        self.assertEqual(dw._normalize_loaded_jwk({"device": device}), jwk)
        device["jwk"]["alg"] = "ES256"
        self.assertEqual(dw._normalize_loaded_jwk({"device": device}), jwk)

    def test_a_damaged_key_is_not_used(self):
        other = dw.public_jwk_from_private(dw.generate_p256_jwk())
        for changes in ({"d": None}, {"d": 0}, {"d": True}, {"d": "abc"}, {"d": dw._P256_N}, {"jwk": None}, {"jwk": {}}, {"jwk": other}):
            with self.subTest(changes=changes):
                self.assertIsNone(dw._normalize_loaded_jwk({"device": self._pipesync_device(**changes)[1]}))
        self.assertIsNone(dw._normalize_loaded_jwk({"device": "nada"}))

    def test_writes_what_pipesync_and_an_older_hierotools_read(self):
        self.assertEqual(self._worker().ensure_authenticated("prueba"), (True, None))
        saved = self._saved()
        d = int.from_bytes(dw.b64url_decode(saved["jwk"]["d"]), "big")
        public = dw.public_jwk_from_private(saved["jwk"])

        # PipeSync: `_apply_session_dict` y `make_proof`.
        self.assertEqual(saved["device"]["d"], d)
        self.assertEqual(saved["device"]["jwk"], public)
        self.assertEqual(saved["gateway_url"], self.gateway.url)
        self.assertEqual(saved["person_id"], 10)
        self.assertIsInstance(saved["clock_skew"], int)
        # Lo que ya estaba.
        self.assertEqual(saved["device"]["id"], "dd_1")
        self.assertEqual(saved["private_d"], saved["jwk"]["d"])
        self.assertEqual(saved["device_jwk"], public)
        self.assertEqual(saved["access_expires_at"], saved["access_exp"])
        self.assertEqual(saved["person"]["id"], 10)

    def test_a_damaged_file_signs_in_again(self):
        self._worker()._session_path().write_text("esto no es una sesion", encoding="utf-8")
        self.assertEqual(self._worker().ensure_authenticated("prueba"), (True, None))
        self.assertEqual(self.gateway.logins, ["hierotools"])
        self.assertTrue(self._saved()["device"]["d"])

    def test_a_session_of_another_server_signs_in_again(self):
        _jwk, device = self._pipesync_device()
        self._write(
            {
                "gateway_url": "http://otro.example.test",
                "login": LOGIN,
                "device": device,
                "access_token": "sr1.de_otro",
                "access_exp": int(time.time()) + 900,
                "refresh_token": "srr_de_otro",
            }
        )
        dw.DualWriteWorker(dual_dir=self.state).execute_job({"op": "shot_priority", "payload": {"items": [PRIORITY]}})
        self.assertEqual((self.gateway.logins, self.gateway.commands), (["hierotools"], ["hierotools"]))
        self.assertEqual(self.gateway.rejected, [])
        self.assertNotIn("sr1.de_otro", self.gateway.tokens)
        self.assertEqual(self._saved()["gateway_url"], self.gateway.url)


@unittest.skipUnless(SCRIPTS["pipesync"], "No hay una PipeSync en esta PC")
class SharedSessionTests(_SessionTestCase):
    """Turnos reales: cada uno es el proceso que lanza su app."""

    def _start(self, who):
        jobs = {
            "hierotools": {"op": "shot_priority", "payload": {"items": [PRIORITY]}},
            "pipesync": {
                "op_type": "raw_commands",
                "source": "pipesync",
                "context_mode": "studio",
                "payload": {"steps": [{"action": "shot.set_priority", "payload": PRIORITY}]},
            },
        }
        job = self.root / f"job_{who}.json"
        job.write_text(json.dumps(jobs[who]), encoding="utf-8")
        return subprocess.Popen(
            [sys.executable, "-B", str(SCRIPTS[who]), "--run-job", str(job)],
            stdin=subprocess.DEVNULL,
            stdout=subprocess.PIPE,
            stderr=subprocess.STDOUT,
            creationflags=getattr(subprocess, "CREATE_NO_WINDOW", 0),
        )

    def _turn(self, who):
        before = len(self.gateway.commands)
        output = self._start(who).communicate(timeout=60)[0]
        self.assertEqual(self.gateway.commands[before:], [who], output.decode("utf-8", "replace"))

    def _assert_one_key(self, first):
        self.assertEqual(len(self.gateway.sessions), 1, f"llaves creadas; ingresos: {self.gateway.logins}")
        self.assertEqual(self.gateway.logins, [first])

    def test_hierotools_reuses_the_session_of_pipesync(self):
        self._turn("pipesync")
        self._turn("hierotools")
        self._assert_one_key("pipesync")

    def test_pipesync_reuses_the_session_of_hierotools(self):
        self._turn("hierotools")
        self._turn("pipesync")
        self._assert_one_key("hierotools")

    def test_eight_switches_leave_one_key(self):
        for turn in range(9):
            # La mitad de las veces el token venció y le toca renovar, una y una, a cada lado.
            if turn in (2, 3, 6, 7):
                self.gateway.expire_access()
            self._turn("hierotools" if turn % 2 else "pipesync")
        self._assert_one_key("pipesync")
        self.assertEqual(self.gateway.refreshes, ["pipesync", "hierotools"] * 2)

    def test_signing_in_at_the_same_time_leaves_one_key(self):
        # Verificar la clave de Flow puede tardar: HieroTools espera a que PipeSync termine de entrar.
        self.gateway.login_delay = 6.0
        pipesync = self._start("pipesync")
        self.assertTrue(self.gateway.login_started.wait(30))
        self._start("hierotools").communicate(timeout=60)
        pipesync.communicate(timeout=60)
        self.assertEqual(sorted(self.gateway.commands), ["hierotools", "pipesync"])
        self._assert_one_key("pipesync")

    def test_does_not_renew_what_pipesync_just_renewed(self):
        worker = self._worker()
        self.assertEqual(worker.ensure_authenticated("prueba"), (True, None))
        self.gateway.expire_access()
        self._turn("pipesync")
        # El token que tenía HieroTools ya no sirve, pero el nuevo está en el archivo. Renovar otra vez
        # le cortaría el suyo a PipeSync.
        self.assertTrue(worker.call_cmd("shot_priority", "shot.set_priority", PRIORITY).ok)
        self.assertEqual(self.gateway.refreshes, ["pipesync"])
        self._assert_one_key("hierotools")


if __name__ == "__main__":
    unittest.main()
