# -*- coding: utf-8 -*-
"""
____________________________________________________________________

  LGA_NKS_ShotSync_DualWrite v1.01 | Lega

  Cliente autónomo y lanzador desacoplado de Dual-Write silencioso
  desde LGA_HieroTools hacia shotsync-gateway, manteniendo Flow como
  fuente primaria sin latencia en la UI ni dependencia de ShotSync.exe.

  v1.01: La sesión se comparte de verdad con PipeSync. Cada uno guardaba su
         llave en un lugar distinto del mismo archivo, así que al alternarlos
         se creaba una nueva por vez y el servidor daba de baja otra.

  v1.00: Implementación inicial con firma ES256 (P-256) en Python puro,
         autenticación silenciosa flow-bridge/refresh compartida con
         PipeSync v1, staging síncrono de imágenes temporales, cola de
         reintentos outbox.jsonl, kill switch cacheado y telemetría.
____________________________________________________________________
"""

import base64
from contextlib import contextmanager
import hashlib
import hmac
import json
import mimetypes
import os
from pathlib import Path
import re
import secrets
import shutil
import socket
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple
import urllib.error
import urllib.parse
import urllib.request
import uuid

_SHARED_DIR = Path(__file__).resolve().parent
_PACK_ROOT = _SHARED_DIR.parent
for _p in (str(_PACK_ROOT), str(_SHARED_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import LGA_NKS_ContextProfile as _ctx_profile
import SecureConfig_Reader as _secure_cfg


DEFAULT_GATEWAY_URL = "https://shotsync.wanka.tv"
ALLOWED_STUDIO_FLOW_HOST = "wanka.shotgrid.autodesk.com"
SOURCE_NAME = "hierotools"
KILL_SWITCH_TTL_SEC = 600
LOG_ROTATE_BYTES = 5 * 1024 * 1024
OUTBOX_MAX_ATTEMPTS = 3
HTTP_TIMEOUT_SEC = 20
# PipeSync toma `session.lock` mientras renueva (hasta 15 s) y, si no puede, mientras entra (hasta 20 s).
SESSION_LOCK_TIMEOUT_SEC = 40

ENV_DUAL_DISABLE = "SHOTSYNC_DUAL_DISABLE"
ENV_DUAL_GATEWAY_URL = "SHOTSYNC_DUAL_GATEWAY_URL"
ENV_DUAL_ALLOW_TEST_FLOW = "SHOTSYNC_DUAL_ALLOW_TEST_FLOW"
ENV_DUAL_STATE_DIR = "SHOTSYNC_DUAL_STATE_DIR"
ENV_DUAL_LOG_DIR = "SHOTSYNC_DUAL_LOG_DIR"
ENV_DUAL_PYTHON = "SHOTSYNC_DUAL_PYTHON"

# Parámetros NIST P-256 (secp256r1) para ES256 sin dependencias externas
_P256_P = 0xFFFFFFFF00000001000000000000000000000000FFFFFFFFFFFFFFFFFFFFFFFF
_P256_A = 0xFFFFFFFF00000001000000000000000000000000FFFFFFFFFFFFFFFFFFFFFFFC
_P256_B = 0x5AC635D8AA3A93E7B3EBBD55769886BC651D06B0CC53B0F63BCE3C3E27D2604B
_P256_N = 0xFFFFFFFF00000000FFFFFFFFFFFFFFFFBCE6FAADA7179E84F3B9CAC2FC632551
_P256_GX = 0x6B17D1F2E12C4247F8BCE6E563A440F277037D812DEB33A0F4A13945D898C296
_P256_GY = 0x4FE342E2FE1A7F9B8EE7EB4A7C0F9E162BCE33576B315ECECBB6406837BF51F5
_P256_G = (_P256_GX, _P256_GY)


# ---------------------------------------------------------------------------
# Utilidades Base64URL, SHA-256 y ECDSA P-256 (ES256) en Python puro
# ---------------------------------------------------------------------------


def b64url_encode(data: bytes) -> str:
    return base64.urlsafe_b64encode(data).rstrip(b"=").decode("ascii")


def b64url_decode(text: str) -> bytes:
    raw = str(text or "").strip()
    pad = "=" * ((4 - (len(raw) % 4)) % 4)
    return base64.urlsafe_b64decode((raw + pad).encode("ascii"))


def sha256_bytes(data: bytes) -> bytes:
    return hashlib.sha256(data).digest()


def sha256_b64url(data: bytes) -> str:
    return b64url_encode(sha256_bytes(data))


def _jac_double(pt: Optional[Tuple[int, int, int]]) -> Optional[Tuple[int, int, int]]:
    if pt is None:
        return None
    x1, y1, z1 = pt
    if y1 == 0 or z1 == 0:
        return None
    p = _P256_P
    z1_2 = (z1 * z1) % p
    # En P-256, a = -3: 3*X1^2 + a*Z1^4 = 3*(X1 - Z1^2)*(X1 + Z1^2)
    m = (3 * (x1 - z1_2) * (x1 + z1_2)) % p
    y1_2 = (y1 * y1) % p
    s = (4 * x1 * y1_2) % p
    x3 = (m * m - 2 * s) % p
    y1_4 = (y1_2 * y1_2) % p
    y3 = (m * (s - x3) - 8 * y1_4) % p
    z3 = (2 * y1 * z1) % p
    return (x3, y3, z3)


def _jac_add(
    p1: Optional[Tuple[int, int, int]],
    p2: Optional[Tuple[int, int, int]],
) -> Optional[Tuple[int, int, int]]:
    if p1 is None:
        return p2
    if p2 is None:
        return p1
    x1, y1, z1 = p1
    x2, y2, z2 = p2
    if z1 == 0:
        return p2
    if z2 == 0:
        return p1
    p = _P256_P
    z1_2 = (z1 * z1) % p
    z2_2 = (z2 * z2) % p
    u1 = (x1 * z2_2) % p
    u2 = (x2 * z1_2) % p
    s1 = (y1 * z2 * z2_2) % p
    s2 = (y2 * z1 * z1_2) % p
    if u1 == u2:
        if s1 != s2:
            return None
        return _jac_double(p1)
    h = (u2 - u1) % p
    r = (s2 - s1) % p
    h2 = (h * h) % p
    h3 = (h * h2) % p
    u1_h2 = (u1 * h2) % p
    x3 = (r * r - h3 - 2 * u1_h2) % p
    y3 = (r * (u1_h2 - x3) - s1 * h3) % p
    z3 = (h * z1 * z2) % p
    return (x3, y3, z3)


def _jac_to_affine(pt: Optional[Tuple[int, int, int]]) -> Optional[Tuple[int, int]]:
    if pt is None or pt[2] == 0:
        return None
    p = _P256_P
    z_inv = pow(pt[2], -1, p)
    z_inv2 = (z_inv * z_inv) % p
    z_inv3 = (z_inv2 * z_inv) % p
    return ((pt[0] * z_inv2) % p, (pt[1] * z_inv3) % p)


def p256_is_on_curve(pt: Optional[Tuple[int, int]]) -> bool:
    if pt is None:
        return False
    x, y = pt
    p = _P256_P
    if not (0 <= x < p and 0 <= y < p):
        return False
    return (y * y - (x * x * x + _P256_A * x + _P256_B)) % p == 0


def p256_scalar_mult(k: int, point: Tuple[int, int] = _P256_G) -> Optional[Tuple[int, int]]:
    scalar = k % _P256_N
    if scalar == 0:
        return None
    result: Optional[Tuple[int, int, int]] = None
    addend: Optional[Tuple[int, int, int]] = (point[0], point[1], 1)
    while scalar > 0:
        if scalar & 1:
            result = _jac_add(result, addend)
        addend = _jac_double(addend)
        scalar >>= 1
    return _jac_to_affine(result)


def generate_p256_jwk() -> Dict[str, str]:
    """Genera un par de claves ECDSA P-256 en formato JWK (incluye 'd')."""
    while True:
        d = secrets.randbelow(_P256_N - 1) + 1
        pub = p256_scalar_mult(d, _P256_G)
        if pub is not None and p256_is_on_curve(pub):
            return {
                "kty": "EC",
                "crv": "P-256",
                "x": b64url_encode(pub[0].to_bytes(32, "big")),
                "y": b64url_encode(pub[1].to_bytes(32, "big")),
                "d": b64url_encode(d.to_bytes(32, "big")),
            }


def public_jwk_from_private(jwk: Dict[str, Any]) -> Dict[str, str]:
    return {
        "kty": "EC",
        "crv": "P-256",
        "x": str(jwk["x"]),
        "y": str(jwk["y"]),
    }


def _deterministic_k(private_d: int, msg_hash: bytes, extra_entropy: bytes) -> int:
    """RFC 6979 con entropía adicional para evitar fallos de RNG."""
    x_bytes = private_d.to_bytes(32, "big")
    v = b"\x01" * 32
    k = b"\x00" * 32
    k = hmac.new(k, v + b"\x00" + x_bytes + msg_hash + extra_entropy, hashlib.sha256).digest()
    v = hmac.new(k, v, hashlib.sha256).digest()
    k = hmac.new(k, v + b"\x01" + x_bytes + msg_hash + extra_entropy, hashlib.sha256).digest()
    v = hmac.new(k, v, hashlib.sha256).digest()
    while True:
        v = hmac.new(k, v, hashlib.sha256).digest()
        cand = int.from_bytes(v, "big")
        if 1 <= cand < _P256_N:
            return cand
        k = hmac.new(k, v + b"\x00", hashlib.sha256).digest()
        v = hmac.new(k, v, hashlib.sha256).digest()


def es256_sign(jwk: Dict[str, Any], signing_input: bytes) -> bytes:
    """Firma ES256 (ECDSA P-256 + SHA-256) devolviendo 64 bytes IEEE P1363 (r || s)."""
    d_bytes = b64url_decode(str(jwk["d"]))
    d = int.from_bytes(d_bytes, "big")
    if not (1 <= d < _P256_N):
        raise ValueError("Clave privada P-256 fuera de rango")
    digest = sha256_bytes(signing_input)
    z = int.from_bytes(digest, "big")
    for _ in range(16):
        k = _deterministic_k(d, digest, os.urandom(32))
        pt = p256_scalar_mult(k, _P256_G)
        if pt is None:
            continue
        r = pt[0] % _P256_N
        if r == 0:
            continue
        s = (pow(k, -1, _P256_N) * (z + r * d)) % _P256_N
        if s == 0:
            continue
        if s > _P256_N // 2:
            s = _P256_N - s
        return r.to_bytes(32, "big") + s.to_bytes(32, "big")
    raise RuntimeError("Failed to generate ES256 signature")


def es256_verify(jwk: Dict[str, Any], signing_input: bytes, signature: bytes) -> bool:
    """Verifica una firma ES256 IEEE P1363 (64 bytes) contra un JWK público P-256."""
    if len(signature) != 64:
        return False
    try:
        qx = int.from_bytes(b64url_decode(str(jwk["x"])), "big")
        qy = int.from_bytes(b64url_decode(str(jwk["y"])), "big")
    except Exception:
        return False
    q = (qx, qy)
    if not p256_is_on_curve(q):
        return False
    r = int.from_bytes(signature[:32], "big")
    s = int.from_bytes(signature[32:], "big")
    if not (1 <= r < _P256_N and 1 <= s < _P256_N):
        return False
    z = int.from_bytes(sha256_bytes(signing_input), "big")
    w = pow(s, -1, _P256_N)
    u1 = (z * w) % _P256_N
    u2 = (r * w) % _P256_N
    p1 = p256_scalar_mult(u1, _P256_G)
    p2 = p256_scalar_mult(u2, q)
    j1 = (p1[0], p1[1], 1) if p1 else None
    j2 = (p2[0], p2[1], 1) if p2 else None
    pt = _jac_to_affine(_jac_add(j1, j2))
    if pt is None:
        return False
    return (pt[0] % _P256_N) == r


def canonical_htu(url: str) -> str:
    parsed = urllib.parse.urlsplit(url)
    scheme = parsed.scheme.lower()
    netloc = parsed.netloc
    path = parsed.path or "/"
    query = f"?{parsed.query}" if parsed.query else ""
    return f"{scheme}://{netloc}{path}{query}"


def build_nfx_proof(
    jwk: Dict[str, Any],
    method: str,
    url: str,
    bound: str,
    raw_body: bytes = b"",
    iat: Optional[int] = None,
) -> str:
    header_json = json.dumps(
        {"alg": "ES256", "typ": "nfx-proof+jwt"},
        separators=(",", ":"),
    ).encode("utf-8")
    claims_json = json.dumps(
        {
            "iat": int(time.time()) if iat is None else int(iat),
            "htm": str(method or "GET").upper(),
            "htu": canonical_htu(url),
            "jti": b64url_encode(os.urandom(18)),
            "ath": sha256_b64url(str(bound or "").encode("utf-8")),
            "bsh": sha256_b64url(raw_body or b""),
        },
        separators=(",", ":"),
    ).encode("utf-8")
    signing_input = f"{b64url_encode(header_json)}.{b64url_encode(claims_json)}".encode("ascii")
    sig = es256_sign(jwk, signing_input)
    return f"{signing_input.decode('ascii')}.{b64url_encode(sig)}"


# ---------------------------------------------------------------------------
# Rutas de estado compartido, locks inter-proceso y logs JSONL
# ---------------------------------------------------------------------------


def get_dual_write_dir() -> Path:
    env_override = (os.environ.get(ENV_DUAL_STATE_DIR) or "").strip()
    if env_override:
        return Path(env_override)
    if sys.platform == "win32":
        local_app = os.environ.get("LOCALAPPDATA") or str(Path.home() / "AppData" / "Local")
        return Path(local_app) / "LGA" / "PipeSync" / "dual_write"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "LGA" / "PipeSync" / "dual_write"
    return Path.home() / ".local" / "share" / "LGA" / "PipeSync" / "dual_write"


def _read_json_file(path: Path) -> Optional[Dict[str, Any]]:
    try:
        if not path.is_file():
            return None
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else None
    except Exception:
        return None


def _atomic_write_text(path: Path, content: str) -> None:
    path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{path.name}.",
        suffix=".tmp",
        dir=str(path.parent),
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(content)
        os.replace(tmp_name, str(path))
    except Exception:
        try:
            if os.path.exists(tmp_name):
                os.remove(tmp_name)
        except OSError:
            pass
        raise


def resolve_gateway_config(dual_dir: Optional[Path] = None) -> Tuple[str, bool]:
    """Devuelve (gateway_url, enabled) respetando env -> dual_override.json -> default."""
    if (os.environ.get(ENV_DUAL_DISABLE) or "").strip() == "1":
        return DEFAULT_GATEWAY_URL, False
    state_dir = dual_dir or get_dual_write_dir()
    override = _read_json_file(state_dir / "dual_override.json") or {}
    if override.get("enabled") is False:
        return DEFAULT_GATEWAY_URL, False

    env_url = (os.environ.get(ENV_DUAL_GATEWAY_URL) or "").strip()
    if env_url:
        return env_url.rstrip("/"), True
    override_url = str(override.get("gateway_url") or "").strip()
    if override_url:
        return override_url.rstrip("/"), True
    return DEFAULT_GATEWAY_URL, True


def is_dual_write_enabled(dual_dir: Optional[Path] = None) -> bool:
    """Guardia estricta de contexto Studio y flags de desactivación."""
    try:
        if (os.environ.get(ENV_DUAL_DISABLE) or "").strip() == "1":
            return False
        if _ctx_profile.is_client_context() or _ctx_profile.get_context_mode() != "studio":
            return False
        _url, enabled = resolve_gateway_config(dual_dir=dual_dir)
        return bool(enabled)
    except Exception:
        return False


def get_dual_write_log_path(dual_dir: Optional[Path] = None) -> Path:
    env_log_dir = (os.environ.get(ENV_DUAL_LOG_DIR) or "").strip()
    if env_log_dir:
        return Path(env_log_dir) / "shotsync_dual_write.jsonl"

    state_dir = dual_dir or get_dual_write_dir()
    if (os.environ.get(ENV_DUAL_STATE_DIR) or "").strip():
        return state_dir / "logs" / "shotsync_dual_write.jsonl"

    if sys.platform == "win32":
        for root_str in ("C:/Portable/LGA/PipeSync", "C:/Portable/LGA_PipeSync"):
            root = Path(root_str)
            if root.is_dir():
                return root / "logs" / "shotsync_dual_write.jsonl"
    elif sys.platform == "darwin":
        mac_logs = Path.home() / "Library" / "Logs" / "LGA" / "PipeSync"
        if mac_logs.is_dir() or mac_logs.parent.is_dir():
            return mac_logs / "shotsync_dual_write.jsonl"

    return state_dir / "logs" / "shotsync_dual_write.jsonl"


def append_dual_log(
    *,
    op: str,
    action: str,
    ok: bool,
    duration_ms: float = 0.0,
    entity: Any = None,
    http_status: int = 0,
    error_code: str = "",
    error: str = "",
    dual_dir: Optional[Path] = None,
) -> None:
    """Registra una línea JSONL estructurada con rotación automática a 5 MB."""
    try:
        log_path = get_dual_write_log_path(dual_dir=dual_dir)
        log_path.parent.mkdir(parents=True, exist_ok=True)
        try:
            if log_path.is_file() and log_path.stat().st_size >= LOG_ROTATE_BYTES:
                rotated = log_path.with_name(log_path.name + ".1")
                os.replace(str(log_path), str(rotated))
        except OSError:
            pass

        record = {
            "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
            "epoch": round(time.time(), 3),
            "source": SOURCE_NAME,
            "host": _safe_hostname(),
            "op": str(op or ""),
            "action": str(action or ""),
            "ok": bool(ok),
            "duration_ms": int(round(max(0.0, float(duration_ms)))),
            "entity": entity,
            "http_status": int(http_status or 0),
            "error_code": str(error_code or ""),
            "error": str(error or ""),
        }
        line = json.dumps(record, ensure_ascii=False, separators=(",", ":")) + "\n"
        with open(log_path, "a", encoding="utf-8", newline="\n") as handle:
            handle.write(line)
    except Exception:
        pass


def _safe_hostname() -> str:
    try:
        return socket.gethostname() or "unknown-host"
    except Exception:
        return "unknown-host"


@contextmanager
def cross_process_lock(lock_path: Path, timeout_sec: float = 5.0):
    """Lock de archivo multiplataforma (msvcrt.locking en Windows, fcntl.flock en macOS/POSIX)."""
    lock_path.parent.mkdir(parents=True, exist_ok=True)
    fd = os.open(str(lock_path), os.O_CREAT | os.O_RDWR, 0o600)
    locked = False
    deadline = time.monotonic() + max(0.1, float(timeout_sec))
    try:
        if os.fstat(fd).st_size == 0:
            os.write(fd, b"0")
        while True:
            try:
                if sys.platform == "win32":
                    import msvcrt

                    os.lseek(fd, 0, os.SEEK_SET)
                    msvcrt.locking(fd, msvcrt.LK_NBLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(fd, fcntl.LOCK_EX | fcntl.LOCK_NB)
                locked = True
                break
            except OSError:
                if time.monotonic() >= deadline:
                    break
                time.sleep(0.025)
        yield locked
    finally:
        if locked:
            try:
                if sys.platform == "win32":
                    import msvcrt

                    os.lseek(fd, 0, os.SEEK_SET)
                    msvcrt.locking(fd, msvcrt.LK_UNLCK, 1)
                else:
                    import fcntl

                    fcntl.flock(fd, fcntl.LOCK_UN)
            except OSError:
                pass
        try:
            os.close(fd)
        except OSError:
            pass


# ---------------------------------------------------------------------------
# Resolución segura del intérprete Python y staging síncrono de temporales
# ---------------------------------------------------------------------------


def is_safe_python_executable(exe_path: Optional[str], exists_fn: Callable[[str], bool] = os.path.isfile) -> bool:
    """Garantiza que jamás se invoque Nuke.exe / Hiero como subproceso Python."""
    if not exe_path:
        return False
    raw = str(exe_path).strip()
    if not raw:
        return False
    base = os.path.basename(raw).lower()
    if "nuke" in base or "hiero" in base:
        return False
    if not (
        base.startswith("python")
        or base.startswith("pipesync_py")
        or base.startswith("shotsync_py")
    ):
        return False
    try:
        return bool(exists_fn(raw))
    except Exception:
        return False


def resolve_background_python(
    exists_fn: Callable[[str], bool] = os.path.isfile,
    sys_executable: Optional[str] = None,
) -> Optional[str]:
    """Elige el Python embebido de PipeSync para workers desacoplados.

    NUNCA devuelve Nuke.exe / Hiero: si ningún candidato seguro existe en disco,
    devuelve None para que el llamador caiga a un hilo daemon interno.
    """
    env_py = (os.environ.get(ENV_DUAL_PYTHON) or "").strip()
    if env_py and is_safe_python_executable(env_py, exists_fn=exists_fn):
        return os.path.normpath(env_py)

    candidates: List[str] = []
    if sys.platform == "win32":
        local_app = (os.environ.get("LOCALAPPDATA") or "").strip()
        candidates.extend(
            [
                r"C:\Portable\LGA\PipeSync\python_runtime\windows\python.exe",
                r"C:\Portable\LGA\PipeSync\python_runtime\windows\PipeSync_py.exe",
                r"C:\Portable\LGA_PipeSync\python_runtime\windows\python.exe",
                r"C:\Portable\LGA_PipeSync\python_runtime\windows\PipeSync_py.exe",
                r"C:\Portable\LGA\ShotSync\python_runtime\windows\ShotSync_py.exe",
                r"C:\Portable\LGA\ShotSync\python_runtime\windows\python.exe",
            ]
        )
        if local_app:
            candidates.extend(
                [
                    os.path.join(
                        local_app,
                        "Programs",
                        "LGA",
                        "ShotSync",
                        "python_runtime",
                        "windows",
                        "ShotSync_py.exe",
                    ),
                    os.path.join(
                        local_app,
                        "Programs",
                        "LGA",
                        "ShotSync",
                        "python_runtime",
                        "windows",
                        "python.exe",
                    ),
                ]
            )
        candidates.extend(
            [
                r"C:\Portable\LGA_ShotSync\python_runtime\windows\ShotSync_py.exe",
                r"C:\Portable\LGA_ShotSync\python_runtime\windows\python.exe",
            ]
        )
    elif sys.platform == "darwin":
        candidates.extend(
            [
                "/Applications/LGA PipeSync.app/Contents/Resources/python_runtime/macos/python3/bin/python3",
                "/Applications/LGA PipeSync.app/Contents/Resources/python_runtime/macos/python3/PipeSync_py",
                "/Applications/PipeSync.app/Contents/Resources/python_runtime/macos/python3/bin/python3",
                "/Applications/PipeSync.app/Contents/Resources/python_runtime/macos/python3/PipeSync_py",
                "/Applications/LGA ShotSync.app/Contents/Resources/python_runtime/macos/python3/ShotSync_py",
                "/Applications/LGA ShotSync.app/Contents/Resources/python_runtime/macos/python3/bin/python3",
                "/usr/bin/python3",
            ]
        )
    else:
        candidates.append("/usr/bin/python3")

    for candidate in candidates:
        if is_safe_python_executable(candidate, exists_fn=exists_fn):
            return os.path.normpath(candidate)

    current_exe = sys.executable if sys_executable is None else sys_executable
    if is_safe_python_executable(current_exe, exists_fn=exists_fn):
        return os.path.normpath(str(current_exe))

    return None


def _norm_file_key(path_str: str) -> str:
    return os.path.normcase(os.path.normpath(str(path_str)))


def _stage_temp_files(
    dual_dir: Path,
    job_id: str,
    temp_files: Optional[Iterable[str]],
) -> Tuple[Optional[str], Dict[str, str]]:
    """Copia archivos temporales en <dual_write_dir>/staging/<uuid>/<idx>/<basename> antes de volver."""
    valid_paths: List[str] = []
    seen = set()
    for raw in temp_files or []:
        if not raw:
            continue
        p = str(raw).strip()
        if not p:
            continue
        key = _norm_file_key(p)
        if key in seen:
            continue
        if os.path.isfile(p):
            seen.add(key)
            valid_paths.append(p)

    if not valid_paths:
        return None, {}

    staging_root = dual_dir / "staging" / job_id
    staged_map: Dict[str, str] = {}
    for idx, src_path in enumerate(valid_paths):
        slot_dir = staging_root / f"{idx:02d}"
        slot_dir.mkdir(parents=True, exist_ok=True)
        dst_path = slot_dir / os.path.basename(src_path)
        shutil.copy2(src_path, str(dst_path))
        staged_map[_norm_file_key(src_path)] = str(dst_path)
        staged_map[str(src_path)] = str(dst_path)
    return str(staging_root), staged_map


def enqueue_dual_write(
    op_type: str,
    payload: Dict[str, Any],
    temp_files: Optional[Iterable[str]] = None,
) -> bool:
    """Copia temporales en < 1 ms y lanza el worker desacoplado sin bloquear HieroTools."""
    try:
        dual_dir = get_dual_write_dir()
        if not is_dual_write_enabled(dual_dir=dual_dir):
            return False

        job_id = uuid.uuid4().hex
        staging_dir, staged_map = _stage_temp_files(dual_dir, job_id, temp_files)

        job_data = {
            "job_id": job_id,
            "op": str(op_type or "").strip(),
            "payload": payload or {},
            "staging_dir": staging_dir,
            "staged_files": staged_map,
            "created_at": time.time(),
        }
        jobs_dir = dual_dir / "jobs"
        job_path = jobs_dir / f"job_{job_id}.json"
        _atomic_write_text(job_path, json.dumps(job_data, ensure_ascii=False))

        py_exe = resolve_background_python()
        if py_exe:
            cmd = [py_exe, str(Path(__file__).resolve()), "--run-job", str(job_path)]
            popen_kwargs: Dict[str, Any] = {
                "stdin": subprocess.DEVNULL,
                "stdout": subprocess.DEVNULL,
                "stderr": subprocess.DEVNULL,
                "close_fds": True,
            }
            if sys.platform == "win32":
                create_no_window = getattr(subprocess, "CREATE_NO_WINDOW", 0x08000000)
                new_group = getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
                below_normal = getattr(subprocess, "BELOW_NORMAL_PRIORITY_CLASS", 0x00004000)
                breakaway = getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0x01000000)
                base_flags = create_no_window | new_group | below_normal
                try:
                    subprocess.Popen(cmd, creationflags=base_flags | breakaway, **popen_kwargs)
                except OSError:
                    subprocess.Popen(cmd, creationflags=base_flags, **popen_kwargs)
            else:
                popen_kwargs["start_new_session"] = True
                subprocess.Popen(cmd, **popen_kwargs)
        else:
            worker_thread = threading.Thread(
                target=run_job_file,
                args=(str(job_path),),
                name=f"ShotSyncDualWrite-{job_id[:8]}",
                daemon=True,
            )
            worker_thread.start()
        return True
    except Exception:
        return False


# ---------------------------------------------------------------------------
# Sesión encriptada, Kill Switch, Outbox y Cliente HTTP hacia shotsync-gateway
# ---------------------------------------------------------------------------


def _get_studio_pipesync_key() -> bytes:
    """Obtiene la clave de PipeSync/.key del perfil Studio."""
    try:
        studio_key_path = _ctx_profile.get_lga_appdata_root() / "PipeSync" / ".key"
        if studio_key_path.is_file():
            data = studio_key_path.read_bytes()
            if data:
                return data
    except Exception:
        pass
    return _secure_cfg.get_encryption_key()


def _get_studio_flow_credentials() -> Tuple[str, str, str]:
    """Lee (url, login, password) desde el perfil PipeSync Studio (o SecureConfig_Reader)."""
    try:
        cfg_path = _ctx_profile.get_secure_config_path(mode="studio", backend="pipesync")
        key_path = _ctx_profile.get_key_path(mode="studio", backend="pipesync")
        if cfg_path.is_file() and key_path.is_file():
            enc = cfg_path.read_text(encoding="utf-8").strip()
            key = key_path.read_bytes()
            raw = _secure_cfg.decrypt(enc, key)
            data = json.loads(raw) if raw else {}
            flow_cfg = data.get("Flow") if isinstance(data, dict) else {}
            if isinstance(flow_cfg, dict):
                url = str(flow_cfg.get("Url") or flow_cfg.get("URL") or "").strip()
                login = str(flow_cfg.get("Login") or "").strip()
                password = str(flow_cfg.get("Password") or "")
                if url and login and password:
                    return url, login, password
    except Exception:
        pass
    url, login, password = _secure_cfg.get_flow_credentials()
    return (
        str(url or "").strip(),
        str(login or "").strip(),
        str(password or ""),
    )


def _is_valid_studio_flow_url(flow_url: str) -> bool:
    if (os.environ.get(ENV_DUAL_ALLOW_TEST_FLOW) or "").strip() == "1":
        return bool(str(flow_url or "").strip())
    try:
        parsed = urllib.parse.urlsplit(str(flow_url or "").strip())
        host = (parsed.hostname or "").strip().lower()
        return host == ALLOWED_STUDIO_FLOW_HOST
    except Exception:
        return False


def _session_file_for_login(dual_dir: Path, lower_login: str) -> Path:
    digest = hashlib.sha256(lower_login.encode("utf-8")).hexdigest()[:12]
    return dual_dir / f"session_{digest}.secure"


def _as_dict(value: Any) -> Dict[str, Any]:
    return value if isinstance(value, dict) else {}


def _jwk_from_private_int(d_int: int) -> Optional[Dict[str, str]]:
    """JWK completo {kty, crv, x, y, d} a partir del número privado, o None si está fuera de rango."""
    if not 1 <= d_int < _P256_N:
        return None
    pub = p256_scalar_mult(d_int, _P256_G)
    if pub is None or not p256_is_on_curve(pub):
        return None
    return {
        "kty": "EC",
        "crv": "P-256",
        "x": b64url_encode(pub[0].to_bytes(32, "big")),
        "y": b64url_encode(pub[1].to_bytes(32, "big")),
        "d": b64url_encode(d_int.to_bytes(32, "big")),
    }


def _jwk_from_pipesync_device(device: Any) -> Optional[Dict[str, str]]:
    """La llave como la guarda PipeSync: `device.d` es un número y `device.jwk`, la parte pública."""
    if not isinstance(device, dict) or type(device.get("d")) is not int:
        return None
    jwk = _jwk_from_private_int(device["d"])
    public = _as_dict(device.get("jwk"))
    return jwk if jwk and (public.get("x"), public.get("y")) == (jwk["x"], jwk["y"]) else None


def _normalize_loaded_jwk(session_dict: Dict[str, Any]) -> Optional[Dict[str, str]]:
    """Extrae la llave de la sesión guardada, la haya escrito HieroTools o PipeSync."""
    raw_jwk = session_dict.get("jwk")
    if not isinstance(raw_jwk, dict):
        raw_jwk = session_dict.get("device_jwk")
    d_b64 = ""
    if isinstance(raw_jwk, dict) and raw_jwk.get("d"):
        d_b64 = str(raw_jwk["d"]).strip()
    if not d_b64:
        for key in ("private_d", "private_key_d", "d"):
            if session_dict.get(key):
                d_b64 = str(session_dict[key]).strip()
                break
    if not d_b64:
        return _jwk_from_pipesync_device(session_dict.get("device"))
    try:
        d_bytes = b64url_decode(d_b64)
        return _jwk_from_private_int(int.from_bytes(d_bytes, "big")) if len(d_bytes) == 32 else None
    except Exception:
        return None


class _GatewayResponse:
    def __init__(
        self,
        ok: bool,
        http_status: int,
        data: Optional[Dict[str, Any]] = None,
        error_code: str = "",
        error: str = "",
        details: Any = None,
    ):
        self.ok = bool(ok)
        self.http_status = int(http_status or 0)
        self.data = data if isinstance(data, dict) else {}
        self.error_code = str(error_code or "")
        self.error = str(error or "")
        self.details = details

    @property
    def is_transient(self) -> bool:
        return self.http_status == 0 or self.http_status == 429 or self.http_status >= 500


def extract_review_frame_number(image_path: str) -> str:
    """Extrae el frame con la misma regla que LGA_NKS_Flow_Push_connector.py (L837-L845 / L994-L1017)."""
    try:
        filename = os.path.basename(image_path)
        stem = os.path.splitext(filename)[0]
        match = re.search(r"_(\d{4})(?:_\d+)?$", stem)
        if match:
            return match.group(1)
        match = re.search(r"_(\d+)(?:_\d+)?$", stem)
        if match:
            return match.group(1).zfill(4)
        return "0001"
    except Exception:
        return "0001"


class DualWriteWorker:
    """Ejecutor silencioso de jobs y outbox hacia shotsync-gateway."""

    def __init__(self, dual_dir: Optional[Path] = None):
        self.dual_dir = dual_dir or get_dual_write_dir()
        self.gateway_url, self.enabled = resolve_gateway_config(dual_dir=self.dual_dir)
        self.hostname = _safe_hostname()
        self._clock_offset_sec = 0
        self._session: Optional[Dict[str, Any]] = None
        self._jwk: Optional[Dict[str, str]] = None
        self._flow_url = ""
        self._flow_login = ""
        self._flow_password = ""
        self._lower_login = ""

    def _load_credentials(self) -> bool:
        url, login, password = _get_studio_flow_credentials()
        if not url or not login or not password:
            append_dual_log(
                op="auth",
                action="flow_credentials",
                ok=False,
                error_code="missing_credentials",
                error="No se encontraron credenciales de Flow Studio en config.secure",
                dual_dir=self.dual_dir,
            )
            return False
        if not _is_valid_studio_flow_url(url):
            append_dual_log(
                op="auth",
                action="flow_domain_guard",
                ok=False,
                error_code="invalid_flow_domain",
                error=f"URL de Flow rechazada para Dual-Write Studio: {url}",
                dual_dir=self.dual_dir,
            )
            return False
        self._flow_url = url
        self._flow_login = login.strip()
        self._flow_password = password
        self._lower_login = self._flow_login.lower()
        return True

    def _session_path(self) -> Path:
        return _session_file_for_login(self.dual_dir, self._lower_login)

    def _read_encrypted_session(self) -> Optional[Dict[str, Any]]:
        spath = self._session_path()
        if not spath.is_file():
            return None
        try:
            enc_text = spath.read_text(encoding="utf-8").strip()
            if not enc_text:
                return None
            key = _get_studio_pipesync_key()
            plain = _secure_cfg.decrypt(enc_text, key)
            if not plain:
                return None
            parsed = json.loads(plain)
            return parsed if isinstance(parsed, dict) else None
        except Exception:
            return None

    def _write_encrypted_session(self, data: Dict[str, Any]) -> None:
        key = _get_studio_pipesync_key()
        raw_json = json.dumps(data, ensure_ascii=False, separators=(",", ":"))
        enc_text = _secure_cfg.encrypt(raw_json, key)
        if enc_text:
            _atomic_write_text(self._session_path(), enc_text)

    def _ensure_jwk(self, loaded: Optional[Dict[str, Any]] = None) -> Dict[str, str]:
        """La llave guardada manda sobre la de memoria: PipeSync pudo haber entrado mientras tanto."""
        self._jwk = _normalize_loaded_jwk(loaded or {}) or self._jwk or generate_p256_jwk()
        return self._jwk

    def _load_session(self) -> Dict[str, Any]:
        """La sesión guardada, con su llave ya puesta. De la de otro servidor sólo se reusa la llave."""
        loaded = self._read_encrypted_session() or {}
        jwk = self._ensure_jwk(loaded)
        if loaded and str(loaded.get("gateway_url") or "").rstrip("/") != self.gateway_url:
            return {"jwk": jwk}
        return loaded

    def _base_headers(self) -> Dict[str, str]:
        return {
            "X-ShotSync-Dual-Write": "1",
            "X-Sr-Site": "studio",
            "X-ShotSync-Source": SOURCE_NAME,
            "X-ShotSync-Host": self.hostname,
            "Accept": "application/json",
            "User-Agent": "LGA-HieroTools-DualWrite/1.0",
        }

    def _raw_http_json(
        self,
        method: str,
        path: str,
        *,
        bound: str,
        body_obj: Optional[Dict[str, Any]] = None,
        access_token: Optional[str] = None,
        extra_headers: Optional[Dict[str, str]] = None,
        allow_clock_retry: bool = True,
    ) -> Tuple[_GatewayResponse, float]:
        url = f"{self.gateway_url}{path}"
        m = method.upper()
        raw_body = (
            json.dumps(body_obj or {}, ensure_ascii=False, separators=(",", ":")).encode("utf-8")
            if m == "POST"
            else b""
        )
        jwk = self._jwk or self._ensure_jwk(self._session)
        iat = int(time.time()) + int(self._clock_offset_sec)
        proof = build_nfx_proof(jwk, m, url, bound, raw_body, iat=iat)

        headers = self._base_headers()
        headers["x-nfx-proof"] = proof
        if access_token:
            headers["Authorization"] = f"Bearer {access_token}"
        if m == "POST":
            headers["Content-Type"] = "application/json; charset=utf-8"
        if extra_headers:
            headers.update(extra_headers)

        req = urllib.request.Request(
            url,
            data=raw_body if m == "POST" else None,
            headers=headers,
            method=m,
        )
        t0 = time.perf_counter()
        try:
            with urllib.request.urlopen(req, timeout=HTTP_TIMEOUT_SEC) as resp:
                elapsed_ms = (time.perf_counter() - t0) * 1000.0
                status = int(getattr(resp, "status", 200) or 200)
                raw_resp = resp.read()
                parsed = json.loads(raw_resp.decode("utf-8")) if raw_resp else {}
                if not isinstance(parsed, dict):
                    parsed = {"data": parsed}
                return _GatewayResponse(True, status, data=parsed), elapsed_ms
        except urllib.error.HTTPError as exc:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            status = int(exc.code or 0)
            err_body = b""
            try:
                err_body = exc.read() or b""
            except Exception:
                pass
            err_code = f"http_{status}"
            err_msg = str(exc.reason or f"HTTP {status}")
            details = None
            parsed_err: Dict[str, Any] = {}
            if err_body:
                try:
                    parsed_err = json.loads(err_body.decode("utf-8", errors="replace"))
                except Exception:
                    parsed_err = {}
            if isinstance(parsed_err, dict):
                err_obj = parsed_err.get("error")
                if isinstance(err_obj, dict):
                    err_code = str(err_obj.get("code") or err_code)
                    err_msg = str(err_obj.get("message") or err_msg)
                    details = err_obj.get("details")
                else:
                    if parsed_err.get("error_code"):
                        err_code = str(parsed_err["error_code"])
                    if isinstance(err_obj, str) and err_obj:
                        err_msg = err_obj
            if (
                status == 401
                and err_code == "proof_time"
                and allow_clock_retry
                and isinstance(details, dict)
                and isinstance(details.get("server_time"), (int, float))
            ):
                self._clock_offset_sec = int(details["server_time"]) - int(time.time())
                return self._raw_http_json(
                    method,
                    path,
                    bound=bound,
                    body_obj=body_obj,
                    access_token=access_token,
                    extra_headers=extra_headers,
                    allow_clock_retry=False,
                )
            return (
                _GatewayResponse(
                    False,
                    status,
                    data=parsed_err if isinstance(parsed_err, dict) else {},
                    error_code=err_code,
                    error=err_msg,
                    details=details,
                ),
                elapsed_ms,
            )
        except Exception as exc:
            elapsed_ms = (time.perf_counter() - t0) * 1000.0
            return (
                _GatewayResponse(
                    False,
                    0,
                    error_code="network_error",
                    error=f"{type(exc).__name__}: {exc}",
                ),
                elapsed_ms,
            )

    # -- Kill switch ---------------------------------------------------------

    def _is_kill_switch_cached(self) -> bool:
        cache = _read_json_file(self.dual_dir / "kill_switch_cache.json")
        if not cache:
            return False
        try:
            disabled_until = float(cache.get("disabled_until") or 0.0)
            return disabled_until > time.time()
        except (TypeError, ValueError):
            return False

    def _cache_kill_switch_disabled(self) -> None:
        now_ts = time.time()
        payload = {
            "disabled": True,
            "disabled_until": now_ts + KILL_SWITCH_TTL_SEC,
            "checked_at": now_ts,
        }
        try:
            _atomic_write_text(
                self.dual_dir / "kill_switch_cache.json",
                json.dumps(payload, separators=(",", ":")),
            )
        except Exception:
            pass

    def check_kill_switch(self, current_op: str) -> Tuple[bool, Optional[_GatewayResponse]]:
        """Devuelve (can_proceed, failure_response_if_gateway_down)."""
        if self._is_kill_switch_cached():
            append_dual_log(
                op=current_op,
                action="kill_switch",
                ok=True,
                error_code="kill_switch_cached",
                error="Dual-Write desactivado por kill_switch_cache.json",
                dual_dir=self.dual_dir,
            )
            return False, None

        tok = str(self._load_session().get("access_token") or "")
        bound = tok if tok else self._lower_login
        resp, dur_ms = self._raw_http_json(
            "GET",
            "/v1/dual-config",
            bound=bound,
            access_token=tok or None,
        )
        if resp.ok:
            data = resp.data
            nested = data.get("data") if isinstance(data.get("data"), dict) else {}
            disabled = (
                data.get("disabled") is True
                or data.get("enabled") is False
                or nested.get("disabled") is True
                or nested.get("enabled") is False
            )
            if disabled:
                self._cache_kill_switch_disabled()
                append_dual_log(
                    op=current_op,
                    action="dual-config",
                    ok=True,
                    duration_ms=dur_ms,
                    http_status=resp.http_status,
                    error_code="kill_switch_disabled",
                    error="Dual-Write desactivado remotamente por /v1/dual-config",
                    dual_dir=self.dual_dir,
                )
                return False, None
            return True, None

        if resp.http_status in (401, 403, 404):
            # Si /v1/dual-config requiere sesión nueva o no existe, continuamos a auth normal.
            return True, None

        append_dual_log(
            op=current_op,
            action="dual-config",
            ok=False,
            duration_ms=dur_ms,
            http_status=resp.http_status,
            error_code=resp.error_code,
            error=resp.error,
            dual_dir=self.dual_dir,
        )
        return False, resp

    # -- Autenticación silenciosa (flow-bridge + refresh) --------------------

    def _save_auth_bundle(self, auth_data: Dict[str, Any], jwk: Dict[str, str], prev: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        now_ts = int(time.time())
        expires_in = int(auth_data.get("access_expires_in") or 900)
        access_exp = now_ts + max(60, expires_in)
        saved = prev or {}
        person = _as_dict(auth_data.get("person")) or _as_dict(saved.get("person"))
        device = _as_dict(auth_data.get("device")) or _as_dict(saved.get("device"))
        # PipeSync lee la llave de `device`, con `d` como número, y su `person_id` y `clock_skew`. Sin
        # eso no reconoce la sesión, crea otra llave y el servidor da de baja una.
        session = {
            "gateway_url": self.gateway_url,
            "login": self._lower_login,
            "access_token": str(auth_data["access_token"]),
            "refresh_token": str(auth_data.get("refresh_token") or saved.get("refresh_token") or ""),
            "access_exp": access_exp,
            "access_expires_at": access_exp,
            "person": person,
            "person_id": int(person.get("id") or saved.get("person_id") or 0),
            "device": dict(
                device,
                d=int.from_bytes(b64url_decode(jwk["d"]), "big"),
                jwk=public_jwk_from_private(jwk),
            ),
            "clock_skew": int(self._clock_offset_sec),
            "jwk": jwk,
            "device_jwk": public_jwk_from_private(jwk),
            "private_d": jwk["d"],
            "updated_at": now_ts,
        }
        self._session = session
        self._jwk = jwk
        self._write_encrypted_session(session)
        return session

    def ensure_authenticated(
        self,
        op: str,
        force_refresh: bool = False,
        failed_token: str = "",
    ) -> Tuple[bool, Optional[_GatewayResponse]]:
        lock_path = self.dual_dir / "session.lock"
        with cross_process_lock(lock_path, timeout_sec=SESSION_LOCK_TIMEOUT_SEC):
            loaded = self._load_session()
            jwk = self._ensure_jwk()
            now_ts = int(time.time())
            if loaded:
                tok = str(loaded.get("access_token") or "")
                exp = int(loaded.get("access_exp") or loaded.get("access_expires_at") or 0)
                # Si el token guardado no es el que falló, PipeSync ya renovó: sirve ése. Renovar otra
                # vez se lo cortaría, porque el servidor acepta uno solo por sesión.
                renewed = bool(failed_token) and tok != failed_token
                if tok and exp > now_ts + 30 and (renewed or not force_refresh):
                    self._session = loaded
                    return True, None

            refresh_tok = str(loaded.get("refresh_token") or "")
            if refresh_tok:
                ref_resp, ref_ms = self._raw_http_json(
                    "POST",
                    "/v1/auth/refresh",
                    bound=refresh_tok,
                    body_obj={"refresh_token": refresh_tok},
                )
                append_dual_log(
                    op=op,
                    action="auth.refresh",
                    ok=ref_resp.ok,
                    duration_ms=ref_ms,
                    http_status=ref_resp.http_status,
                    error_code=ref_resp.error_code,
                    error=ref_resp.error,
                    dual_dir=self.dual_dir,
                )
                if ref_resp.ok and ref_resp.data.get("access_token"):
                    self._save_auth_bundle(ref_resp.data, jwk, prev=loaded)
                    return True, None
                if ref_resp.is_transient:
                    return False, ref_resp

            bridge_body = {
                "flow_url": self._flow_url,
                "flow_login": self._flow_login,
                "flow_password": self._flow_password,
                "url": self._flow_url,
                "login": self._lower_login,
                "password": self._flow_password,
                "source": SOURCE_NAME,
                "device": {
                    "jwk": public_jwk_from_private(jwk),
                    "name": self.hostname,
                    "key_storage": "software",
                },
            }
            auth_resp, auth_ms = self._raw_http_json(
                "POST",
                "/v1/auth/flow-bridge",
                bound=self._lower_login,
                body_obj=bridge_body,
            )
            append_dual_log(
                op=op,
                action="auth.flow-bridge",
                ok=auth_resp.ok,
                duration_ms=auth_ms,
                http_status=auth_resp.http_status,
                error_code=auth_resp.error_code,
                error=auth_resp.error,
                dual_dir=self.dual_dir,
            )
            if auth_resp.ok and auth_resp.data.get("access_token"):
                self._save_auth_bundle(auth_resp.data, jwk, prev=loaded)
                return True, None
            return False, auth_resp

    # -- Comandos /v1/cmd/*, subida R2 presigned y telemetría de errores -----

    def report_error(
        self,
        *,
        op: str,
        action: str,
        resp: _GatewayResponse,
        entity: Any = None,
        attempt: int = 1,
    ) -> None:
        """Envía telemetría best-effort a POST /v1/cmd/dual.report_error sin recursión ni excepciones."""
        if action == "dual.report_error":
            return
        try:
            tok = str((self._session or {}).get("access_token") or "")
            bound = tok if tok else self._lower_login
            payload = {
                "source": SOURCE_NAME,
                "host": self.hostname,
                "op": op,
                "action": action,
                "http_status": resp.http_status,
                "error_code": resp.error_code,
                "error": resp.error,
                "entity": entity,
                "attempt": int(attempt),
                "ts": int(time.time()),
            }
            self._raw_http_json(
                "POST",
                "/v1/cmd/dual.report_error",
                bound=bound,
                body_obj=payload,
                access_token=tok or None,
            )
        except Exception:
            pass

    def call_cmd(
        self,
        op: str,
        action: str,
        payload: Dict[str, Any],
        *,
        entity: Any = None,
        idem_key: Optional[str] = None,
        allow_reauth: bool = True,
        log_409_duplicate_as_ok: bool = False,
        suppress_report_statuses: Tuple[int, ...] = (),
        report_error: bool = True,
    ) -> _GatewayResponse:
        tok = str((self._session or {}).get("access_token") or "")
        extra_hdrs = {"Idempotency-Key": idem_key[:120]} if idem_key else None
        resp, dur_ms = self._raw_http_json(
            "POST",
            f"/v1/cmd/{action}",
            bound=tok,
            body_obj=payload,
            access_token=tok,
            extra_headers=extra_hdrs,
        )
        if resp.http_status == 401 and allow_reauth:
            authed, _ = self.ensure_authenticated(op, force_refresh=True, failed_token=tok)
            if authed:
                return self.call_cmd(
                    op,
                    action,
                    payload,
                    entity=entity,
                    idem_key=idem_key,
                    allow_reauth=False,
                    log_409_duplicate_as_ok=log_409_duplicate_as_ok,
                    suppress_report_statuses=suppress_report_statuses,
                    report_error=report_error,
                )

        if log_409_duplicate_as_ok and resp.http_status == 409:
            append_dual_log(
                op=op,
                action=action,
                ok=True,
                duration_ms=dur_ms,
                entity=entity,
                http_status=resp.http_status,
                error_code=resp.error_code,
                error="",
                dual_dir=self.dual_dir,
            )
            return _GatewayResponse(True, 200, data=resp.data)

        append_dual_log(
            op=op,
            action=action,
            ok=resp.ok,
            duration_ms=dur_ms,
            entity=entity,
            http_status=resp.http_status,
            error_code=resp.error_code,
            error=resp.error,
            dual_dir=self.dual_dir,
        )
        if report_error and not resp.ok and resp.http_status not in suppress_report_statuses:
            self.report_error(op=op, action=action, resp=resp, entity=entity)
        return resp

    def presigned_put_file(
        self,
        op: str,
        put_url: str,
        file_path: str,
        content_type: str,
        entity: Any = None,
    ) -> _GatewayResponse:
        t0 = time.perf_counter()
        try:
            body_bytes = Path(file_path).read_bytes()
            req = urllib.request.Request(
                put_url,
                data=body_bytes,
                headers={
                    "Content-Type": content_type,
                    "User-Agent": "LGA-HieroTools-DualWrite/1.0",
                },
                method="PUT",
            )
            with urllib.request.urlopen(req, timeout=60) as resp:
                dur_ms = (time.perf_counter() - t0) * 1000.0
                status = int(getattr(resp, "status", 200) or 200)
                ok = 200 <= status < 300
                out = _GatewayResponse(ok, status)
                append_dual_log(
                    op=op,
                    action="r2.presigned_put",
                    ok=ok,
                    duration_ms=dur_ms,
                    entity=entity,
                    http_status=status,
                    dual_dir=self.dual_dir,
                )
                return out
        except urllib.error.HTTPError as exc:
            dur_ms = (time.perf_counter() - t0) * 1000.0
            out = _GatewayResponse(
                False,
                int(exc.code or 0),
                error_code=f"r2_http_{exc.code}",
                error=str(exc.reason or f"HTTP {exc.code}"),
            )
        except Exception as exc:
            dur_ms = (time.perf_counter() - t0) * 1000.0
            out = _GatewayResponse(
                False,
                0,
                error_code="r2_upload_error",
                error=f"{type(exc).__name__}: {exc}",
            )

        append_dual_log(
            op=op,
            action="r2.presigned_put",
            ok=False,
            duration_ms=dur_ms,
            entity=entity,
            http_status=out.http_status,
            error_code=out.error_code,
            error=out.error,
            dual_dir=self.dual_dir,
        )
        self.report_error(op=op, action="r2.presigned_put", resp=out, entity=entity)
        return out

    # -- Cola de reintentos outbox.jsonl (hasta 3 intentos) ------------------

    def _outbox_path(self) -> Path:
        return self.dual_dir / "outbox.jsonl"

    def enqueue_outbox_command(
        self,
        *,
        op: str,
        action: str,
        payload: Dict[str, Any],
        entity: Any = None,
        attempts: int = 1,
        last_error: str = "",
        retry_on_404: bool = False,
    ) -> None:
        if attempts >= OUTBOX_MAX_ATTEMPTS:
            return
        entry = {
            "id": uuid.uuid4().hex,
            "kind": "cmd",
            "op": op,
            "action": action,
            "payload": payload,
            "entity": entity,
            "attempts": int(attempts),
            "max_attempts": OUTBOX_MAX_ATTEMPTS,
            "retry_on_404": bool(retry_on_404),
            "last_error": str(last_error or ""),
            "created_at": time.time(),
        }
        with cross_process_lock(self.dual_dir / "outbox.lock", timeout_sec=5.0):
            outbox_path = self._outbox_path()
            outbox_path.parent.mkdir(parents=True, exist_ok=True)
            with open(outbox_path, "a", encoding="utf-8", newline="\n") as handle:
                handle.write(json.dumps(entry, ensure_ascii=False, separators=(",", ":")) + "\n")

    def enqueue_outbox_job(
        self,
        job: Dict[str, Any],
        *,
        attempts: int = 1,
        last_error: str = "",
    ) -> bool:
        """Encola un job completo para reintento si el gateway estaba caído antes de autenticar."""
        if attempts >= OUTBOX_MAX_ATTEMPTS:
            return False
        entry = {
            "id": str(job.get("job_id") or uuid.uuid4().hex),
            "kind": "job",
            "op": str(job.get("op") or ""),
            "payload": job.get("payload") or {},
            "staging_dir": job.get("staging_dir"),
            "staged_files": job.get("staged_files") or {},
            "attempts": int(attempts),
            "max_attempts": OUTBOX_MAX_ATTEMPTS,
            "last_error": str(last_error or ""),
            "created_at": float(job.get("created_at") or time.time()),
        }
        with cross_process_lock(self.dual_dir / "outbox.lock", timeout_sec=5.0):
            outbox_path = self._outbox_path()
            outbox_path.parent.mkdir(parents=True, exist_ok=True)
            with open(outbox_path, "a", encoding="utf-8", newline="\n") as handle:
                handle.write(json.dumps(entry, ensure_ascii=False, separators=(",", ":")) + "\n")
        return True

    def drain_outbox(self) -> None:
        outbox_path = self._outbox_path()
        if not outbox_path.is_file():
            return
        with cross_process_lock(self.dual_dir / "outbox.lock", timeout_sec=5.0):
            try:
                lines = [ln.strip() for ln in outbox_path.read_text(encoding="utf-8").splitlines() if ln.strip()]
            except Exception:
                return
            if not lines:
                return

            remaining: List[str] = []
            for raw_line in lines:
                try:
                    item = json.loads(raw_line)
                except Exception:
                    continue
                if not isinstance(item, dict):
                    continue
                attempts = int(item.get("attempts") or 1)
                max_attempts = int(item.get("max_attempts") or OUTBOX_MAX_ATTEMPTS)
                kind = str(item.get("kind") or "cmd")

                if kind == "cmd":
                    action = str(item.get("action") or "")
                    payload = item.get("payload") if isinstance(item.get("payload"), dict) else {}
                    retry_404 = bool(item.get("retry_on_404"))
                    resp = self.call_cmd(
                        str(item.get("op") or "outbox"),
                        action,
                        payload,
                        entity=item.get("entity"),
                        idem_key=f"outbox_{item.get('id')}",
                        suppress_report_statuses=(404,) if retry_404 else (),
                    )
                    if resp.ok:
                        continue
                    should_retry = resp.is_transient or (retry_404 and resp.http_status == 404)
                    next_attempts = attempts + 1
                    if should_retry and next_attempts < max_attempts:
                        item["attempts"] = next_attempts
                        item["last_error"] = resp.error
                        remaining.append(json.dumps(item, ensure_ascii=False, separators=(",", ":")))
                    elif retry_404 and resp.http_status == 404:
                        self.report_error(
                            op=str(item.get("op") or "outbox"),
                            action=action,
                            resp=resp,
                            entity=item.get("entity"),
                            attempt=next_attempts,
                        )
                elif kind == "job":
                    staging_dir = item.get("staging_dir")
                    retain = self._dispatch_operation(
                        str(item.get("op") or ""),
                        item.get("payload") or {},
                        item.get("staged_files") or {},
                        from_outbox=True,
                    )
                    if not retain:
                        if staging_dir and os.path.isdir(str(staging_dir)):
                            shutil.rmtree(str(staging_dir), ignore_errors=True)
                    else:
                        next_attempts = attempts + 1
                        if next_attempts < max_attempts:
                            item["attempts"] = next_attempts
                            remaining.append(json.dumps(item, ensure_ascii=False, separators=(",", ":")))
                        elif staging_dir and os.path.isdir(str(staging_dir)):
                            shutil.rmtree(str(staging_dir), ignore_errors=True)

            if remaining:
                _atomic_write_text(outbox_path, "\n".join(remaining) + "\n")
            else:
                try:
                    outbox_path.unlink()
                except OSError:
                    pass

    # -- Helpers de resolución de archivos en staging y subidas media --------

    @staticmethod
    def _resolve_staged_path(raw_path: Optional[str], staged_files: Dict[str, str]) -> Optional[str]:
        if not raw_path:
            return None
        direct = staged_files.get(str(raw_path)) or staged_files.get(_norm_file_key(str(raw_path)))
        if direct and os.path.isfile(direct):
            return direct
        if os.path.isfile(str(raw_path)):
            return str(raw_path)
        return None

    def _call_or_queue(
        self,
        op: str,
        action: str,
        payload: Dict[str, Any],
        *,
        entity: Any = None,
        idem_key: Optional[str] = None,
        retry_on_404: bool = False,
        log_409_duplicate_as_ok: bool = False,
        from_outbox: bool = False,
        suppress_report_statuses: Tuple[int, ...] = (),
        report_error: bool = True,
    ) -> _GatewayResponse:
        suppressed = tuple(suppress_report_statuses) + ((404,) if retry_on_404 else ())
        resp = self.call_cmd(
            op,
            action,
            payload,
            entity=entity,
            idem_key=idem_key,
            log_409_duplicate_as_ok=log_409_duplicate_as_ok,
            suppress_report_statuses=suppressed,
            report_error=report_error,
        )
        if not resp.ok and not from_outbox:
            if resp.is_transient or (retry_on_404 and resp.http_status == 404):
                self.enqueue_outbox_command(
                    op=op,
                    action=action,
                    payload=payload,
                    entity=entity,
                    attempts=1,
                    last_error=resp.error,
                    retry_on_404=retry_on_404,
                )
        return resp

    def _upload_shot_media_file(
        self,
        op: str,
        shot_id: int,
        kind: str,
        file_path: str,
        entity: Any = None,
    ) -> Tuple[bool, bool]:
        mime_type = mimetypes.guess_type(file_path)[0] or "image/jpeg"
        prep = self.call_cmd(
            op,
            "shot.prepare_media_upload",
            {"shot_id": int(shot_id), "kind": kind, "content_type": mime_type},
            entity=entity,
        )
        if not prep.ok:
            return False, prep.is_transient
        pdata = prep.data.get("data") if isinstance(prep.data.get("data"), dict) else prep.data
        put_url = str(pdata.get("put_url") or pdata.get("upload_url") or "").strip()
        r2_key = str(pdata.get("r2_key") or pdata.get("media_key") or "").strip()
        if not put_url or not r2_key:
            return False, False
        put_res = self.presigned_put_file(op, put_url, file_path, mime_type, entity=entity)
        if not put_res.ok:
            return False, put_res.is_transient
        set_res = self._call_or_queue(
            op,
            "shot.set_media",
            {"shot_id": int(shot_id), "kind": kind, "r2_key": r2_key},
            entity=entity,
        )
        return set_res.ok, False

    # -- Handlers de las 7 rutas de escritura de HieroTools ------------------

    def _handle_push(self, payload: Dict[str, Any], staged_files: Dict[str, str], from_outbox: bool) -> bool:
        flow_ids = payload.get("flow_ids") if isinstance(payload.get("flow_ids"), dict) else payload
        project_id = flow_ids.get("project_id")
        shot_id = flow_ids.get("shot_id")
        shot_code = flow_ids.get("shot_code")
        task_id = flow_ids.get("task_id")
        task_name = flow_ids.get("task_name")
        task_status_pushed = flow_ids.get("task_status_pushed")
        version_id = flow_ids.get("version_id")
        version_status_pushed = flow_ids.get("version_status_pushed")
        submission_fields = flow_ids.get("submission_fields_pushed")
        note_id = flow_ids.get("note_id")
        note_content = flow_ids.get("note_content")
        recipient_ids = flow_ids.get("recipient_ids") or []

        entity_meta = {
            "project_id": project_id,
            "shot_id": shot_id,
            "shot_code": shot_code,
            "task_id": task_id,
            "version_id": version_id,
            "note_id": note_id,
        }

        # 1. Version: usar SIEMPRE el version_id exacto de Flow (jamás caer a una versión anterior).
        if version_id is not None and (submission_fields or version_status_pushed):
            ver_payload: Dict[str, Any] = {"version_id": int(version_id)}
            if isinstance(submission_fields, dict):
                for field_key in ("submitting_for", "media_color", "submission_note"):
                    if field_key in submission_fields:
                        ver_payload[field_key] = submission_fields[field_key]
            if version_status_pushed:
                ver_payload["status"] = str(version_status_pushed)
            self._call_or_queue(
                "push",
                "version.update",
                ver_payload,
                entity=entity_meta,
                retry_on_404=True,
                from_outbox=from_outbox,
            )

        # 2. Task status
        if task_status_pushed and task_id is not None:
            task_payload: Dict[str, Any] = {
                "task_id": int(task_id),
                "status": str(task_status_pushed),
            }
            if project_id is not None:
                task_payload["project_id"] = int(project_id)
            if shot_code:
                task_payload["shot_code"] = str(shot_code)
            if task_name:
                task_payload["task_name"] = str(task_name)
            self._call_or_queue(
                "push",
                "task.set_status",
                task_payload,
                entity=entity_meta,
                from_outbox=from_outbox,
            )

        # 3. Note + Attachments en R2 con el ID exacto de Flow
        if note_id is not None and project_id is not None:
            attachments: List[Dict[str, Any]] = []
            review_images = payload.get("review_images") or []
            extra_images = payload.get("extra_images") or []

            for raw_img in review_images:
                local_path = self._resolve_staged_path(raw_img, staged_files)
                if not local_path:
                    continue
                frame_str = extract_review_frame_number(local_path)
                ext = os.path.splitext(local_path)[1] or ".jpg"
                att_filename = f"annot_version_{version_id}.{frame_str}{ext}"
                mime_type = mimetypes.guess_type(local_path)[0] or "image/jpeg"
                prep = self.call_cmd(
                    "push",
                    "note.prepare_attachment",
                    {
                        "project_id": int(project_id),
                        "filename": att_filename,
                        "content_type": mime_type,
                        "with_thumb": False,
                    },
                    entity=entity_meta,
                )
                if not prep.ok:
                    if prep.is_transient and not from_outbox:
                        return True
                    continue
                pdata = prep.data.get("data") if isinstance(prep.data.get("data"), dict) else prep.data
                put_url = str(pdata.get("put_url") or pdata.get("upload_url") or "").strip()
                r2_key = str(pdata.get("r2_key") or pdata.get("media_key") or "").strip()
                if not put_url or not r2_key:
                    continue
                put_res = self.presigned_put_file("push", put_url, local_path, mime_type, entity=entity_meta)
                if not put_res.ok:
                    if put_res.is_transient and not from_outbox:
                        return True
                    continue
                att_entry: Dict[str, Any] = {
                    "r2_key": r2_key,
                    "filename": att_filename,
                    "content_type": mime_type,
                    "frame_number": int(frame_str),
                }
                if pdata.get("thumb_key"):
                    att_entry["thumb_key"] = pdata["thumb_key"]
                attachments.append(att_entry)

            for raw_extra in extra_images:
                local_path = self._resolve_staged_path(raw_extra, staged_files)
                if not local_path:
                    continue
                att_filename = os.path.basename(local_path)
                mime_type = mimetypes.guess_type(local_path)[0] or "image/jpeg"
                prep = self.call_cmd(
                    "push",
                    "note.prepare_attachment",
                    {
                        "project_id": int(project_id),
                        "filename": att_filename,
                        "content_type": mime_type,
                        "with_thumb": False,
                    },
                    entity=entity_meta,
                )
                if not prep.ok:
                    if prep.is_transient and not from_outbox:
                        return True
                    continue
                pdata = prep.data.get("data") if isinstance(prep.data.get("data"), dict) else prep.data
                put_url = str(pdata.get("put_url") or pdata.get("upload_url") or "").strip()
                r2_key = str(pdata.get("r2_key") or pdata.get("media_key") or "").strip()
                if not put_url or not r2_key:
                    continue
                put_res = self.presigned_put_file("push", put_url, local_path, mime_type, entity=entity_meta)
                if not put_res.ok:
                    if put_res.is_transient and not from_outbox:
                        return True
                    continue
                att_entry = {
                    "r2_key": r2_key,
                    "filename": att_filename,
                    "content_type": mime_type,
                }
                if pdata.get("thumb_key"):
                    att_entry["thumb_key"] = pdata["thumb_key"]
                attachments.append(att_entry)

            note_payload: Dict[str, Any] = {
                "id": int(note_id),
                "project_id": int(project_id),
                "shot_id": int(shot_id) if shot_id is not None else None,
                "task_id": int(task_id) if task_id is not None else None,
                "version_id": int(version_id) if version_id is not None else None,
                "content": str(note_content or ""),
                "recipient_ids": [int(rid) for rid in recipient_ids if rid is not None],
                "attachments": attachments,
            }
            has_image_only_fallback = bool(attachments) and not str(note_content or "").strip()
            note_resp = self._call_or_queue(
                "push",
                "note.create",
                note_payload,
                entity=entity_meta,
                idem_key=f"dual_note_{note_id}",
                from_outbox=from_outbox,
                suppress_report_statuses=(400,) if has_image_only_fallback else (),
            )
            if (
                not note_resp.ok
                and note_resp.http_status == 400
                and has_image_only_fallback
            ):
                # Fallback si el gateway exige texto no vacío en notas de solo imagen
                fallback_payload = dict(note_payload, content="[Attachment]")
                self._call_or_queue(
                    "push",
                    "note.create",
                    fallback_payload,
                    entity=entity_meta,
                    idem_key=f"dual_note_att_{note_id}",
                    from_outbox=from_outbox,
                )
        return False

    def _handle_assign_assignee(self, payload: Dict[str, Any], from_outbox: bool) -> bool:
        project_id = payload.get("project_id")
        user_id = payload.get("user_id")
        project_assigned = payload.get("project_assigned", True)
        tasks = payload.get("tasks") or []

        if project_id is not None and user_id is not None and project_assigned:
            self._call_or_queue(
                "assign_assignee",
                "people.update_projects",
                {"person_id": int(user_id), "add_project_ids": [int(project_id)]},
                entity={"project_id": project_id, "user_id": user_id},
                from_outbox=from_outbox,
            )

        for item in tasks:
            if not isinstance(item, dict) or item.get("task_id") is None:
                continue
            tid = int(item["task_id"])
            resp_ids = [int(uid) for uid in (item.get("responsible_ids") or []) if uid is not None]
            self._call_or_queue(
                "assign_assignee",
                "task.set_people",
                {"task_id": tid, "responsible_ids": resp_ids},
                entity={"task_id": tid, "user_id": user_id},
                from_outbox=from_outbox,
            )
        return False

    def _handle_clear_assignees(self, payload: Dict[str, Any], from_outbox: bool) -> bool:
        for item in payload.get("tasks") or []:
            tid = item.get("task_id") if isinstance(item, dict) else item
            if tid is None:
                continue
            self._call_or_queue(
                "clear_assignees",
                "task.set_people",
                {"task_id": int(tid), "responsible_ids": []},
                entity={"task_id": int(tid)},
                from_outbox=from_outbox,
            )
        return False

    def _handle_create_shot(self, payload: Dict[str, Any], staged_files: Dict[str, str], from_outbox: bool) -> bool:
        project_id = int(payload["project_id"])
        sequence_id = int(payload["sequence_id"])
        sequence_name = str(payload.get("sequence_name") or "")
        shot_id = int(payload["shot_id"])
        shot_code = str(payload["shot_code"])
        description = str(payload.get("description") or "")
        shot_status = str(payload.get("shot_status") or "ready")
        priority = int(payload.get("priority") or 0)
        entity_meta = {"project_id": project_id, "shot_id": shot_id, "shot_code": shot_code}

        eff_seq_id = sequence_id
        if sequence_name:
            seq_resp = self._call_or_queue(
                "create_shot",
                "sequence.ensure",
                {"id": sequence_id, "project_id": project_id, "code": sequence_name},
                entity=entity_meta,
                from_outbox=from_outbox,
            )
            if seq_resp.ok:
                sdata = seq_resp.data.get("data") if isinstance(seq_resp.data.get("data"), dict) else seq_resp.data
                if sdata.get("id"):
                    eff_seq_id = int(sdata["id"])

        shot_payload: Dict[str, Any] = {
            "id": shot_id,
            "project_id": project_id,
            "sequence_id": eff_seq_id,
            "sequence_code": sequence_name,
            "code": shot_code,
            "status": shot_status,
            "priority": priority,
            "description": description,
        }
        if payload.get("vendor_id") is not None:
            shot_payload["vendor_id"] = int(payload["vendor_id"])

        self._call_or_queue(
            "create_shot",
            "shot.create",
            shot_payload,
            entity=entity_meta,
            idem_key=f"dual_shot_create_{shot_id}",
            log_409_duplicate_as_ok=True,
            from_outbox=from_outbox,
        )

        for t in payload.get("tasks") or []:
            if not isinstance(t, dict) or t.get("id") is None:
                continue
            tid = int(t["id"])
            task_payload: Dict[str, Any] = {
                "id": tid,
                "shot_id": shot_id,
                "content": str(t.get("content") or ""),
                "step_code": str(t.get("step_code") or t.get("content") or ""),
                "status": str(t.get("status") or "noread"),
                "description": str(t.get("description") or ""),
            }
            if t.get("est_mins") is not None:
                task_payload["est_mins"] = int(t["est_mins"])
            self._call_or_queue(
                "create_shot",
                "task.create",
                task_payload,
                entity={"shot_id": shot_id, "task_id": tid},
                idem_key=f"dual_task_create_{tid}",
                log_409_duplicate_as_ok=True,
                from_outbox=from_outbox,
            )
            rev_ids = [int(r) for r in (t.get("reviewer_ids") or []) if r is not None]
            if rev_ids:
                self._call_or_queue(
                    "create_shot",
                    "task.set_people",
                    {"task_id": tid, "reviewer_ids": rev_ids},
                    entity={"shot_id": shot_id, "task_id": tid},
                    from_outbox=from_outbox,
                )

        raw_thumb = payload.get("thumbnail_path")
        local_thumb = self._resolve_staged_path(raw_thumb, staged_files)
        if not local_thumb and staged_files:
            first_staged = next((p for p in staged_files.values() if os.path.isfile(p)), None)
            local_thumb = first_staged
        if local_thumb:
            self._upload_shot_media_file("create_shot", shot_id, "thumb", local_thumb, entity=entity_meta)
        return False

    def _handle_modify_shot(self, payload: Dict[str, Any], staged_files: Dict[str, str], from_outbox: bool) -> bool:
        project_id = payload.get("project_id")
        shot_id = int(payload["shot_id"])
        shot_code = str(payload.get("shot_code") or "")
        entity_meta = {"project_id": project_id, "shot_id": shot_id, "shot_code": shot_code}

        for del_tid in payload.get("deleted_task_ids") or []:
            if del_tid is None:
                continue
            self._call_or_queue(
                "modify_shot",
                "task.delete",
                {"task_id": int(del_tid)},
                entity={"shot_id": shot_id, "task_id": int(del_tid)},
                from_outbox=from_outbox,
            )

        for t in payload.get("created_tasks") or []:
            if not isinstance(t, dict) or t.get("id") is None:
                continue
            tid = int(t["id"])
            task_payload: Dict[str, Any] = {
                "id": tid,
                "shot_id": shot_id,
                "content": str(t.get("content") or ""),
                "step_code": str(t.get("step_code") or t.get("content") or ""),
                "status": str(t.get("status") or "noread"),
                "description": str(t.get("description") or ""),
            }
            if t.get("est_mins") is not None:
                task_payload["est_mins"] = int(t["est_mins"])
            self._call_or_queue(
                "modify_shot",
                "task.create",
                task_payload,
                entity={"shot_id": shot_id, "task_id": tid},
                idem_key=f"dual_task_create_{tid}",
                log_409_duplicate_as_ok=True,
                from_outbox=from_outbox,
            )
            rev_ids = [int(r) for r in (t.get("reviewer_ids") or []) if r is not None]
            if rev_ids:
                self._call_or_queue(
                    "modify_shot",
                    "task.set_people",
                    {"task_id": tid, "reviewer_ids": rev_ids},
                    entity={"shot_id": shot_id, "task_id": tid},
                    from_outbox=from_outbox,
                )

        if payload.get("description_changed"):
            new_desc = str(payload.get("description") or "")
            if project_id is not None and shot_code:
                shot_entry: Dict[str, Any] = {
                    "id": shot_id,
                    "code": shot_code,
                    "description": new_desc,
                }
                if payload.get("sequence_id"):
                    shot_entry["sequence_id"] = int(payload["sequence_id"])
                if payload.get("sequence_name"):
                    shot_entry["sequence_code"] = str(payload["sequence_name"])
                self._call_or_queue(
                    "modify_shot",
                    "bid.import",
                    {"project_id": int(project_id), "shots": [shot_entry]},
                    entity=entity_meta,
                    from_outbox=from_outbox,
                )
            for desc_tid in payload.get("description_task_ids") or []:
                if desc_tid is None:
                    continue
                self._call_or_queue(
                    "modify_shot",
                    "task.update_fields",
                    {"task_id": int(desc_tid), "description": new_desc},
                    entity={"shot_id": shot_id, "task_id": int(desc_tid)},
                    from_outbox=from_outbox,
                )

        if payload.get("new_shot_status"):
            self._call_or_queue(
                "modify_shot",
                "shot.set_status",
                {"shot_id": shot_id, "status": str(payload["new_shot_status"])},
                entity=entity_meta,
                from_outbox=from_outbox,
            )

        if payload.get("new_priority") is not None:
            self._call_or_queue(
                "modify_shot",
                "shot.set_priority",
                {"shot_id": shot_id, "priority": int(payload["new_priority"])},
                entity=entity_meta,
                from_outbox=from_outbox,
            )

        for ut in payload.get("updated_tasks") or []:
            if not isinstance(ut, dict) or ut.get("task_id") is None:
                continue
            tid = int(ut["task_id"])
            if ut.get("status"):
                self._call_or_queue(
                    "modify_shot",
                    "task.set_status",
                    {"task_id": tid, "status": str(ut["status"])},
                    entity={"shot_id": shot_id, "task_id": tid},
                    from_outbox=from_outbox,
                )
            if "reviewer_ids" in ut and ut["reviewer_ids"] is not None:
                rev_ids = [int(r) for r in ut["reviewer_ids"] if r is not None]
                self._call_or_queue(
                    "modify_shot",
                    "task.set_people",
                    {"task_id": tid, "reviewer_ids": rev_ids},
                    entity={"shot_id": shot_id, "task_id": tid},
                    from_outbox=from_outbox,
                )

        raw_thumb = payload.get("thumbnail_path")
        local_thumb = self._resolve_staged_path(raw_thumb, staged_files)
        if not local_thumb and staged_files:
            local_thumb = next((p for p in staged_files.values() if os.path.isfile(p)), None)
        if local_thumb:
            self._upload_shot_media_file("modify_shot", shot_id, "thumb", local_thumb, entity=entity_meta)
        return False

    def _handle_shot_priority(self, payload: Dict[str, Any], from_outbox: bool) -> bool:
        for item in payload.get("items") or []:
            if not isinstance(item, dict) or item.get("shot_id") is None:
                continue
            sid = int(item["shot_id"])
            prio = int(item.get("priority") or 0)
            self._call_or_queue(
                "shot_priority",
                "shot.set_priority",
                {"shot_id": sid, "priority": prio},
                entity={"shot_id": sid, "shot_code": item.get("shot_code"), "project_id": item.get("project_id")},
                from_outbox=from_outbox,
            )
        return False

    def _handle_shot_media(self, payload: Dict[str, Any], staged_files: Dict[str, str], from_outbox: bool = False) -> bool:
        shot_id = int(payload["shot_id"])
        kind = "slate_frame" if str(payload.get("kind") or "") == "slate_frame" else "thumb"
        raw_img = payload.get("image_path")
        local_img = self._resolve_staged_path(raw_img, staged_files)
        if not local_img and staged_files:
            local_img = next((p for p in staged_files.values() if os.path.isfile(p)), None)
        if not local_img:
            return False
        entity_meta = {
            "shot_id": shot_id,
            "kind": kind,
            "project_name": payload.get("project_name"),
            "shot_code": payload.get("shot_code"),
        }
        ok, is_transient = self._upload_shot_media_file("shot_media", shot_id, kind, local_img, entity=entity_meta)
        return bool(not ok and is_transient and not from_outbox)

    def _dispatch_operation(
        self,
        op: str,
        payload: Dict[str, Any],
        staged_files: Dict[str, str],
        from_outbox: bool = False,
    ) -> bool:
        """Despacha la operación y devuelve True solo si un job en outbox debe retener staging_dir."""
        if op == "push":
            return self._handle_push(payload, staged_files, from_outbox)
        if op == "assign_assignee":
            return self._handle_assign_assignee(payload, from_outbox)
        if op == "clear_assignees":
            return self._handle_clear_assignees(payload, from_outbox)
        if op == "create_shot":
            return self._handle_create_shot(payload, staged_files, from_outbox)
        if op == "modify_shot":
            return self._handle_modify_shot(payload, staged_files, from_outbox)
        if op == "shot_priority":
            return self._handle_shot_priority(payload, from_outbox)
        if op == "shot_media":
            return self._handle_shot_media(payload, staged_files, from_outbox)
        append_dual_log(
            op=op,
            action="dispatch",
            ok=False,
            error_code="unknown_op",
            error=f"Operación Dual-Write desconocida: {op}",
            dual_dir=self.dual_dir,
        )
        return False

    def execute_job(self, job: Dict[str, Any]) -> None:
        op = str(job.get("op") or "unknown")
        staging_dir = job.get("staging_dir")
        staged_files = job.get("staged_files") if isinstance(job.get("staged_files"), dict) else {}
        payload = job.get("payload") if isinstance(job.get("payload"), dict) else {}
        retain_staging = False
        try:
            if not is_dual_write_enabled(dual_dir=self.dual_dir):
                return
            if not self._load_credentials():
                return

            can_proceed, ks_err = self.check_kill_switch(op)
            if not can_proceed:
                if ks_err is not None and ks_err.is_transient:
                    retain_staging = self.enqueue_outbox_job(job, attempts=1, last_error=ks_err.error)
                    self.report_error(op=op, action="dual-config", resp=ks_err)
                return

            authed, auth_err = self.ensure_authenticated(op)
            if not authed:
                if auth_err is not None:
                    if auth_err.is_transient:
                        retain_staging = self.enqueue_outbox_job(job, attempts=1, last_error=auth_err.error)
                    self.report_error(op=op, action="auth.flow-bridge", resp=auth_err)
                return

            # Drenar pendientes previos antes del job actual para preservar orden causal
            self.drain_outbox()

            need_retry = self._dispatch_operation(op, payload, staged_files, from_outbox=False)
            if need_retry:
                retain_staging = self.enqueue_outbox_job(job, attempts=1, last_error="attachment_upload_transient")
        except Exception as exc:
            append_dual_log(
                op=op,
                action="execute_job",
                ok=False,
                error_code="worker_exception",
                error=f"{type(exc).__name__}: {exc}",
                dual_dir=self.dual_dir,
            )
        finally:
            if not retain_staging and staging_dir and os.path.isdir(str(staging_dir)):
                shutil.rmtree(str(staging_dir), ignore_errors=True)


def run_job_file(job_file_path: str) -> int:
    """Punto de entrada silencioso de `--run-job <job.json>`; siempre retorna código 0."""
    job_path = Path(job_file_path)
    job: Optional[Dict[str, Any]] = None
    try:
        job = _read_json_file(job_path)
        try:
            if job_path.is_file():
                job_path.unlink()
        except OSError:
            pass
        if not job:
            return 0
        worker = DualWriteWorker()
        worker.execute_job(job)
    except Exception:
        if isinstance(job, dict):
            sdir = job.get("staging_dir")
            if sdir and os.path.isdir(str(sdir)):
                shutil.rmtree(str(sdir), ignore_errors=True)
    return 0


def _cli_main(argv: List[str]) -> int:
    try:
        if len(argv) >= 3 and argv[1] == "--run-job":
            return run_job_file(argv[2])
    except Exception:
        pass
    return 0


if __name__ == "__main__":
    sys.exit(_cli_main(sys.argv))
