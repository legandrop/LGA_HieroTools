# -*- coding: utf-8 -*-
"""
____________________________________________________________________

  LGA_NKS_Flow_ReverseBackup v1.04 | Lega

  Espejo inverso silencioso y desacoplado ShotSync -> Flow (Studio).
  Cuando LGA_HieroTools opera en modo ShotSync (Studio), replica en
  segundo plano las mutaciones confirmadas hacia Flow via shotgun_api3
  sin bloquear la UI, sin mostrar errores y sin disparar Dual-Write
  (cero bucles). Las entidades o usuarios que solo existen en ShotSync
  se saltean limpiamente registrando status='skipped' en el log JSONL.

  v1.04: Lo que no llego a Flow queda contado en copy_failures.json, para que el
         Projects Panel lo muestre (copy_failures, dismiss_copy_failures).
  v1.03: _find_human_user usa LGA_NKS_Flow_People: comprueba que la fila sea la
         persona buscada en vez de tomar la primera. Un destinatario o reviewer
         que no esta en Flow queda en el log con su nombre; la nota sale igual
         y la lista de reviewers no se vacia.
  v1.02: Lock inter-proceso (_reverse_lock) en ejecucion de jobs y rotacion de
         log (LF explicito); loguea fallos de encolado; _extract_version_number
         toma el ultimo _vN; _find_version acotado a Shot sin cruce por _vNNN;
         _find_human_user filtra cuentas deshabilitadas y evita homonimos;
         _find_step prioriza entity_type='Shot'; push/create/modify reportan
         status='partial' con detalle ante errores o faltantes.
  v1.01: Re-validacion de habilitacion en worker, bloqueo Client en carga de
         credenciales, escritura atomica y limpieza de staging al fallar,
         lookup Step por code+short_name, paridad de task_reviewers/sg_estdias
         en Create/ModifyShot, paridad de Note (subject, display_name con frame,
         reintentos, guard note_applied/is_note_capable) y HumanUser.projects.
  v1.00: Implementacion inicial para convivencia hibrida ShotSync + PipeSync.
____________________________________________________________________
"""

import contextlib
import json
import os
from pathlib import Path
import re
import shutil
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple
import urllib.parse
import uuid

if sys.platform == "win32":
    import msvcrt
else:
    try:
        import fcntl
    except ImportError:
        fcntl = None

_SHARED_DIR = Path(__file__).resolve().parent
_PACK_ROOT = _SHARED_DIR.parent
for _p in (str(_PACK_ROOT), str(_SHARED_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import LGA_NKS_ContextProfile as _ctx_profile
import SecureConfig_Reader as _secure_cfg
from LGA_NKS_Flow_People import find_person, own_firstname
from LGA_NKS_ShotSync_DualWrite import (
    is_safe_python_executable,
    resolve_background_python,
)

try:
    from LGA_NKS_Flow_Reviewer_Config import REVIEWER_KEY_TO_NAME, REVIEWERS
except ImportError:
    try:
        from LGA_NKS_Shared.LGA_NKS_Flow_Reviewer_Config import REVIEWER_KEY_TO_NAME, REVIEWERS
    except ImportError:
        REVIEWER_KEY_TO_NAME = {}
        REVIEWERS = []

try:
    from LGA_NKS_Flow_Status_Config import is_note_capable
except ImportError:
    try:
        from LGA_NKS_Shared.LGA_NKS_Flow_Status_Config import is_note_capable
    except ImportError:
        def is_note_capable(_code: str) -> bool:
            return True


ALLOWED_STUDIO_FLOW_HOST = "wanka.shotgrid.autodesk.com"
LOG_ROTATE_BYTES = 5 * 1024 * 1024
UPLOAD_MAX_RETRIES = 2
UPLOAD_RETRY_DELAY_S = 0.5

ENV_REVERSE_DISABLE = "SHOTSYNC_REVERSE_FLOW_DISABLE"
ENV_REVERSE_ALLOW_TEST_FLOW = "SHOTSYNC_REVERSE_ALLOW_TEST_FLOW"
ENV_REVERSE_STATE_DIR = "SHOTSYNC_REVERSE_STATE_DIR"
ENV_REVERSE_LOG_DIR = "SHOTSYNC_REVERSE_LOG_DIR"
ENV_REVERSE_PYTHON = "SHOTSYNC_REVERSE_PYTHON"

_FIELD_SLATE_FRAME = "sg_slate_frame"
_SUBMISSION_FIELDS = ("sg_submitting_for", "sg_media_color", "sg_submission_note")
_log_lock = threading.Lock()


def _norm_key(value: Any) -> str:
    return str(value or "").strip().lower()


def _norm_file_key(path_str: str) -> str:
    return os.path.normcase(os.path.normpath(str(path_str)))


def get_reverse_backup_dir() -> Path:
    env_override = (os.environ.get(ENV_REVERSE_STATE_DIR) or "").strip()
    if env_override:
        return Path(env_override)
    return _ctx_profile.get_pipesync_config_dir(mode="studio", backend="pipesync") / "reverse_flow_backup"


def get_reverse_log_dir() -> Path:
    env_override = (os.environ.get(ENV_REVERSE_LOG_DIR) or "").strip()
    if env_override:
        return Path(env_override)
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Logs" / "LGA" / "PipeSync"
    local_app = (os.getenv("LOCALAPPDATA") or "").strip()
    if local_app:
        return Path(local_app) / "LGA" / "PipeSync" / "logs"
    return get_reverse_backup_dir() / "logs"


def is_reverse_backup_enabled(state_dir: Optional[Path] = None) -> bool:
    """True si el backup inverso ShotSync -> Flow esta habilitado en Studio."""
    if _ctx_profile.is_client_context():
        return False
    if not _ctx_profile.is_shotsync_backend():
        return False
    if (os.environ.get(ENV_REVERSE_DISABLE) or "").strip().lower() in ("1", "true", "yes", "on"):
        return False
    target_dir = Path(state_dir) if state_dir is not None else get_reverse_backup_dir()
    override_path = target_dir / "reverse_flow_override.json"
    if override_path.is_file():
        try:
            data = json.loads(override_path.read_text(encoding="utf-8"))
            if isinstance(data, dict) and data.get("enabled") is False:
                return False
        except Exception:
            pass
    return True


# ---------------------------------------------------------------------------
# Copias que no llegaron
# ---------------------------------------------------------------------------
# La copia corre en otro proceso y termina despues de la accion: lo que falla se
# cuenta en un archivo y el Projects Panel lo muestra.

# Lo que solo existe en ShotSync no se puede copiar, y no es una falla.
_NOT_A_FAILURE = ("disabled", "project_not_in_flow", "user_not_in_flow")
_NOT_A_FAILURE_ITEMS = ("recipient_not_in_flow", "reviewer_not_in_flow")


def _is_copy_failure(result: Dict[str, Any]) -> bool:
    if result.get("status") == "ok" or result.get("reason") in _NOT_A_FAILURE:
        return False
    if result.get("reason") == "partial_skipped":
        skipped = (result.get("detail") or {}).get("skipped") or []
        return any(not str(item).startswith(_NOT_A_FAILURE_ITEMS) for item in skipped)
    return True


def _copy_failures_path(state_dir: Optional[Path] = None) -> Path:
    return (Path(state_dir) if state_dir is not None else get_reverse_backup_dir()) / "copy_failures.json"


def copy_failures(state_dir: Optional[Path] = None) -> Tuple[int, str]:
    """(cuantos cambios no llegaron a Flow, shot del ultimo), o (0, "")."""
    try:
        data = json.loads(_copy_failures_path(state_dir).read_text(encoding="utf-8"))
        return max(0, int(data["count"])), str(data.get("shot") or "")
    except (OSError, ValueError, KeyError, TypeError):
        return 0, ""


def dismiss_copy_failures(state_dir: Optional[Path] = None) -> None:
    try:
        _copy_failures_path(state_dir).unlink()
    except OSError:
        pass


def _count_copy_failure(state_dir: Path, payload: Optional[Dict[str, Any]], lock_timeout: float = 5.0) -> None:
    payload = payload or {}
    items = payload.get("items") or [{}]
    shot = payload.get("shot_code") or items[-1].get("shot_code") or ""
    try:
        with _reverse_lock(state_dir, lock_name="copy_failures.lock", timeout_sec=lock_timeout):
            count, _last = copy_failures(state_dir)
            _write_json_atomic(_copy_failures_path(state_dir), {"count": count + 1, "shot": str(shot)})
    except Exception as exc:
        append_reverse_log(op="copy_failures", status="error", reason=f"{type(exc).__name__}: {exc}")


def _is_valid_studio_flow_url(url: str) -> bool:
    if (os.environ.get(ENV_REVERSE_ALLOW_TEST_FLOW) or "").strip() in ("1", "true", "yes"):
        return bool(str(url or "").strip())
    try:
        parsed = urllib.parse.urlsplit(str(url or "").strip())
        host = (parsed.hostname or "").lower()
        return host == ALLOWED_STUDIO_FLOW_HOST
    except Exception:
        return False


@contextlib.contextmanager
def _reverse_lock(
    lock_dir: Path,
    *,
    lock_name: str = "reverse.lock",
    timeout_sec: float = 15.0,
):
    """Lock inter-proceso sobre `<lock_dir>/<lock_name>` con timeout acotado."""
    fh = None
    locked = False
    try:
        target_dir = Path(lock_dir)
        target_dir.mkdir(parents=True, exist_ok=True)
        lock_path = target_dir / lock_name
        fh = open(lock_path, "a+b")
        if sys.platform == "win32":
            fh.seek(0, os.SEEK_END)
            if fh.tell() == 0:
                fh.write(b"\0")
                fh.flush()
            deadline = time.monotonic() + max(0.0, float(timeout_sec))
            while True:
                try:
                    fh.seek(0)
                    msvcrt.locking(fh.fileno(), msvcrt.LK_NBLCK, 1)
                    locked = True
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        break
                    time.sleep(0.05)
        elif fcntl is not None:
            deadline = time.monotonic() + max(0.0, float(timeout_sec))
            while True:
                try:
                    fcntl.flock(fh.fileno(), fcntl.LOCK_EX | fcntl.LOCK_NB)
                    locked = True
                    break
                except OSError:
                    if time.monotonic() >= deadline:
                        break
                    time.sleep(0.05)
    except Exception:
        pass

    try:
        yield locked
    finally:
        if fh is not None:
            try:
                if locked:
                    if sys.platform == "win32":
                        fh.seek(0)
                        msvcrt.locking(fh.fileno(), msvcrt.LK_UNLCK, 1)
                    elif fcntl is not None:
                        fcntl.flock(fh.fileno(), fcntl.LOCK_UN)
            except OSError:
                pass
            try:
                fh.close()
            except OSError:
                pass


def append_reverse_log(
    *,
    op: str,
    status: str,
    reason: str = "",
    detail: Optional[Dict[str, Any]] = None,
    log_dir: Optional[Path] = None,
) -> None:
    """Registra eventos del espejo inverso en shotsync_reverse_flow_backup.jsonl (rotado a 5 MB)."""
    try:
        target_dir = Path(log_dir) if log_dir is not None else get_reverse_log_dir()
        target_dir.mkdir(parents=True, exist_ok=True)
        log_path = target_dir / "shotsync_reverse_flow_backup.jsonl"
        with _log_lock:
            with _reverse_lock(target_dir, lock_name="reverse_log.lock", timeout_sec=5.0):
                if log_path.is_file() and log_path.stat().st_size >= LOG_ROTATE_BYTES:
                    backup = target_dir / "shotsync_reverse_flow_backup.jsonl.1"
                    try:
                        os.replace(str(log_path), str(backup))
                    except OSError:
                        pass
                entry: Dict[str, Any] = {
                    "ts": time.strftime("%Y-%m-%dT%H:%M:%SZ", time.gmtime()),
                    "op": str(op or ""),
                    "status": str(status or ""),
                }
                if reason:
                    entry["reason"] = str(reason)
                if detail:
                    entry["detail"] = detail
                with open(log_path, "a", encoding="utf-8", newline="\n") as fh:
                    fh.write(json.dumps(entry, ensure_ascii=False, default=str) + "\n")
    except Exception:
        pass


def _stage_temp_files(
    state_dir: Path,
    job_id: str,
    temp_files: Optional[Iterable[str]],
) -> Tuple[Optional[str], Dict[str, str]]:
    """Copia archivos temporales de forma sincrona antes de que Hiero los borre."""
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

    staging_root = state_dir / "staging" / job_id
    staged_map: Dict[str, str] = {}
    for idx, src_path in enumerate(valid_paths):
        slot_dir = staging_root / f"{idx:02d}"
        slot_dir.mkdir(parents=True, exist_ok=True)
        dst_path = slot_dir / os.path.basename(src_path)
        shutil.copy2(src_path, str(dst_path))
        staged_map[_norm_file_key(src_path)] = str(dst_path)
        staged_map[str(src_path)] = str(dst_path)
    return str(staging_root), staged_map


def _resolve_staged_path(raw_path: Optional[str], staged_files: Dict[str, str]) -> Optional[str]:
    if not raw_path:
        return None
    p = str(raw_path).strip()
    if not p:
        return None
    mapped = staged_files.get(_norm_file_key(p)) or staged_files.get(p)
    if mapped and os.path.isfile(mapped):
        return mapped
    if os.path.isfile(p):
        return p
    return None


def _resolve_reverse_python(
    exists_fn: Callable[[str], bool] = os.path.isfile,
) -> Optional[str]:
    env_py = (os.environ.get(ENV_REVERSE_PYTHON) or "").strip()
    if env_py and is_safe_python_executable(env_py, exists_fn=exists_fn):
        return os.path.normpath(env_py)
    return resolve_background_python(exists_fn=exists_fn)


def _spawn_detached(python_exe: str, job_path: Path) -> bool:
    script_path = str(Path(__file__).resolve())
    cmd = [python_exe, script_path, "--run-job", str(job_path)]
    kwargs: Dict[str, Any] = {
        "stdin": subprocess.DEVNULL,
        "stdout": subprocess.DEVNULL,
        "stderr": subprocess.DEVNULL,
        "close_fds": True,
    }
    if sys.platform == "win32":
        flags = 0
        for name in (
            "DETACHED_PROCESS",
            "CREATE_NO_WINDOW",
            "CREATE_NEW_PROCESS_GROUP",
            "BELOW_NORMAL_PRIORITY_CLASS",
        ):
            flags |= int(getattr(subprocess, name, 0))
        breakaway = int(getattr(subprocess, "CREATE_BREAKAWAY_FROM_JOB", 0x01000000))
        try:
            subprocess.Popen(cmd, creationflags=flags | breakaway, **kwargs)
            return True
        except OSError:
            subprocess.Popen(cmd, creationflags=flags, **kwargs)
            return True
    kwargs["start_new_session"] = True
    subprocess.Popen(cmd, **kwargs)
    return True


def _load_studio_flow_credentials() -> Tuple[Optional[str], Optional[str], Optional[str]]:
    if _ctx_profile.is_client_context():
        return None, None, None
    cfg_path = _ctx_profile.get_secure_config_path(mode="studio", backend="pipesync")
    key_path = _ctx_profile.get_key_path(mode="studio", backend="pipesync")
    if cfg_path.is_file() and key_path.is_file():
        try:
            enc = cfg_path.read_text(encoding="utf-8").strip()
            key = key_path.read_bytes()
            raw = _secure_cfg.decrypt(enc, key)
            data = json.loads(raw) if raw else {}
            flow_cfg = data.get("Flow") if isinstance(data, dict) else {}
            if isinstance(flow_cfg, dict):
                url = str(flow_cfg.get("URL") or flow_cfg.get("Url") or "").strip()
                login = str(flow_cfg.get("Login") or "").strip()
                password = str(flow_cfg.get("Password") or "")
                if url and login and password:
                    return url, login, password
        except Exception:
            pass
    try:
        return _secure_cfg.get_flow_credentials()
    except Exception:
        return None, None, None


def _connect_flow_client(url: str, login: str, password: str):
    import shotgun_api3

    return shotgun_api3.Shotgun(url, login=login, password=password)


def _extract_version_number(code: Any) -> Optional[int]:
    matches = re.findall(r"_v(\d+)", str(code or ""), re.IGNORECASE)
    if not matches:
        return None
    try:
        return int(matches[-1])
    except ValueError:
        return None


def _extract_frame_number_from_path(image_path: str) -> Optional[int]:
    try:
        filename = os.path.basename(str(image_path or ""))
        stem = os.path.splitext(filename)[0]
        match = re.search(r"_(\d{4})(?:_\d+)?$", stem)
        if not match:
            match = re.search(r"_(\d+)(?:_\d+)?$", stem)
        if match:
            return int(match.group(1))
    except Exception:
        pass
    return None


def _compute_sg_estdias(t_spec: Dict[str, Any]) -> Optional[float]:
    raw_days = t_spec.get("estimated_days")
    if raw_days is not None:
        try:
            days = float(raw_days)
            if days > 0:
                return days * 0.7
        except (TypeError, ValueError):
            pass
    raw_sg_est = t_spec.get("sg_estdias")
    if raw_sg_est is not None:
        try:
            est_val = float(raw_sg_est)
            if est_val > 0:
                return est_val
        except (TypeError, ValueError):
            pass
    raw_mins = t_spec.get("est_mins")
    if raw_mins is not None:
        try:
            mins = float(raw_mins)
            if mins > 0:
                return round(mins / 480.0, 4)
        except (TypeError, ValueError):
            pass
    return None


def _notify_pipesync_task_status(task_id: Optional[int], status: Optional[str]) -> None:
    if not task_id or not status:
        return
    try:
        import LGA_NKS_PipeSyncEvents as _ps_events

        _ps_events.notify_task_status_changed(
            int(task_id),
            str(status),
            source="shotsync_reverse_backup",
            backend="pipesync",
        )
    except Exception:
        pass


class ReverseFlowBackupWorker:
    """Ejecuta operaciones de backup inverso ShotSync -> Flow por claves naturales."""

    def __init__(
        self,
        *,
        sg: Any = None,
        state_dir: Optional[Path] = None,
        log_dir: Optional[Path] = None,
        notifier: Optional[Callable[[Optional[int], Optional[str]], None]] = None,
    ):
        self._sg = sg
        self._login: Optional[str] = None
        self._author_firstname: Optional[str] = None
        self.state_dir = Path(state_dir) if state_dir is not None else get_reverse_backup_dir()
        self.log_dir = Path(log_dir) if log_dir is not None else get_reverse_log_dir()
        self._notifier = notifier if notifier is not None else _notify_pipesync_task_status

    def _log(self, op: str, status: str, reason: str = "", detail: Optional[Dict[str, Any]] = None) -> Dict[str, Any]:
        append_reverse_log(op=op, status=status, reason=reason, detail=detail, log_dir=self.log_dir)
        out: Dict[str, Any] = {"op": op, "status": status}
        if reason:
            out["reason"] = reason
        if detail:
            out["detail"] = detail
        return out

    def _ensure_sg(self, op: str) -> Tuple[Any, Optional[Dict[str, Any]]]:
        if self._sg is not None:
            return self._sg, None
        url, login, password = _load_studio_flow_credentials()
        if not all([url, login, password]):
            return None, self._log(op, "skipped", "missing_flow_credentials")
        if not _is_valid_studio_flow_url(str(url)):
            return None, self._log(op, "skipped", "invalid_flow_domain", {"url": str(url)})
        try:
            self._sg = _connect_flow_client(str(url), str(login), str(password))
            self._login = str(login)
            return self._sg, None
        except Exception as exc:
            return None, self._log(op, "error", f"flow_connect_failed: {type(exc).__name__}: {exc}")

    def _find_project(self, sg: Any, project_name: str) -> Optional[Dict[str, Any]]:
        clean = str(project_name or "").strip()
        if not clean:
            return None
        proj = sg.find_one("Project", [["name", "is", clean]], ["id", "name", "users"])
        if proj:
            return proj
        for cand in sg.find("Project", [], ["id", "name", "users"]) or []:
            if _norm_key(cand.get("name")) == _norm_key(clean):
                return cand
        return None

    def _find_shot(self, sg: Any, project_id: int, shot_code: str) -> Optional[Dict[str, Any]]:
        clean = str(shot_code or "").strip()
        if not project_id or not clean:
            return None
        shot = sg.find_one(
            "Shot",
            [
                ["project", "is", {"type": "Project", "id": int(project_id)}],
                ["code", "is", clean],
            ],
            ["id", "code", "description", "sg_status_list", "sg_prioridad", "sg_sequence"],
        )
        if shot:
            return shot
        for cand in sg.find(
            "Shot",
            [["project", "is", {"type": "Project", "id": int(project_id)}]],
            ["id", "code", "description", "sg_status_list", "sg_prioridad", "sg_sequence"],
        ) or []:
            if _norm_key(cand.get("code")) == _norm_key(clean):
                return cand
        return None

    def _find_task(self, sg: Any, shot_id: int, task_name: str) -> Optional[Dict[str, Any]]:
        clean = str(task_name or "").strip()
        if not shot_id or not clean:
            return None
        tasks = sg.find(
            "Task",
            [["entity", "is", {"type": "Shot", "id": int(shot_id)}]],
            ["id", "content", "sg_status_list", "task_assignees", "task_reviewers", "step"],
        ) or []
        for t in tasks:
            if _norm_key(t.get("content")) == _norm_key(clean):
                return t
        return None

    def _find_version(
        self,
        sg: Any,
        project_id: int,
        shot_id: int,
        task_id: Optional[int],
        version_code: str,
    ) -> Optional[Dict[str, Any]]:
        clean_code = str(version_code or "").strip()
        if not clean_code:
            return None
        fields = ["id", "code", "entity", "sg_task", "sg_status_list"]
        primary_filters: List[Any] = [
            ["project", "is", {"type": "Project", "id": int(project_id)}],
            ["entity", "is", {"type": "Shot", "id": int(shot_id)}],
            ["code", "is", clean_code],
        ]
        if task_id:
            ver = sg.find_one(
                "Version",
                primary_filters + [["sg_task", "is", {"type": "Task", "id": int(task_id)}]],
                fields,
            )
            if ver:
                return ver
        ver = sg.find_one("Version", primary_filters, fields)
        if ver:
            return ver
        # Fallback case-insensitive exacto por code dentro de la task del shot
        # (nunca matchear otra version distinta solo por compartir _vNNN).
        if task_id:
            candidates = sg.find(
                "Version",
                [
                    ["project", "is", {"type": "Project", "id": int(project_id)}],
                    ["entity", "is", {"type": "Shot", "id": int(shot_id)}],
                    ["sg_task", "is", {"type": "Task", "id": int(task_id)}],
                ],
                fields,
            ) or []
            target_norm = _norm_key(clean_code)
            for c in candidates:
                if _norm_key(c.get("code")) == target_norm:
                    return c
        return None

    def _find_human_user(
        self,
        sg: Any,
        *,
        email: str = "",
        login: str = "",
        name: str = "",
    ) -> Optional[Dict[str, Any]]:
        return find_person(sg, email=email, login=login, name=name, extra_fields=("projects",))

    def _resolve_note_recipients(
        self,
        sg: Any,
        payload: Dict[str, Any],
        missing: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """Destinatarios en Flow. En `missing` deja el nombre de los que no estan."""
        ids: List[int] = []
        not_found: List[str] = []

        def _add(**who: str) -> None:
            user = self._find_human_user(sg, **who)
            if not user:
                not_found.append(who.get("name") or who.get("login") or who.get("email") or "")
            elif int(user["id"]) not in ids:
                ids.append(int(user["id"]))

        for entry in payload.get("recipients") or []:
            if isinstance(entry, dict):
                _add(**{k: str(entry.get(k) or "").strip() for k in ("email", "login", "name")})
        if not ids:
            # Listas sueltas: pueden nombrar dos veces a la misma persona.
            for email in payload.get("recipient_emails") or []:
                _add(email=str(email))
            for name in payload.get("recipient_names") or []:
                _add(name=str(name))
            if ids:
                not_found = []
        if missing is not None:
            missing.extend(dict.fromkeys(n for n in not_found if n))
        return [{"type": "HumanUser", "id": uid} for uid in ids]

    def _resolve_reviewers_to_flow(
        self,
        sg: Any,
        reviewers_cfg: Any,
        missing: Optional[List[str]] = None,
    ) -> List[Dict[str, Any]]:
        """Reviewers en Flow. En `missing` deja el nombre de los que no estan."""
        seen = set()
        resolved: List[Dict[str, Any]] = []
        label_to_name = {
            str(r.get("label") or "").strip().lower(): str(r.get("flow_name") or "").strip()
            for r in (REVIEWERS or [])
            if isinstance(r, dict) and r.get("label") and r.get("flow_name")
        }

        def _add_user(user: Optional[Dict[str, Any]], wanted: str) -> None:
            if not user and wanted and missing is not None and wanted not in missing:
                missing.append(wanted)
            if user and user.get("id") is not None:
                uid = int(user["id"])
                if uid not in seen:
                    seen.add(uid)
                    resolved.append({"type": "HumanUser", "id": uid})

        if isinstance(reviewers_cfg, dict):
            for key, enabled in reviewers_cfg.items():
                if not enabled:
                    continue
                key_str = str(key or "").strip()
                if not key_str:
                    continue
                target_name = (
                    REVIEWER_KEY_TO_NAME.get(key_str)
                    or REVIEWER_KEY_TO_NAME.get(key_str.lower())
                    or label_to_name.get(key_str.lower())
                    or key_str
                )
                user = self._find_human_user(sg, name=target_name)
                if not user and "@" in key_str:
                    user = self._find_human_user(sg, email=key_str, login=key_str)
                _add_user(user, target_name)
        elif isinstance(reviewers_cfg, (list, tuple, set)):
            for entry in reviewers_cfg:
                if isinstance(entry, dict):
                    user = self._find_human_user(
                        sg,
                        email=str(entry.get("email") or ""),
                        login=str(entry.get("login") or ""),
                        name=str(entry.get("name") or ""),
                    )
                    _add_user(
                        user,
                        str(entry.get("name") or entry.get("login") or entry.get("email") or "").strip(),
                    )
                elif isinstance(entry, str):
                    raw = entry.strip()
                    if not raw:
                        continue
                    mapped = (
                        REVIEWER_KEY_TO_NAME.get(raw)
                        or REVIEWER_KEY_TO_NAME.get(raw.lower())
                        or label_to_name.get(raw.lower())
                    )
                    if mapped:
                        user = self._find_human_user(sg, name=mapped)
                    elif "@" in raw:
                        user = self._find_human_user(sg, email=raw, login=raw)
                    else:
                        user = self._find_human_user(sg, name=raw, login=raw)
                    _add_user(user, mapped or raw)
        return resolved

    def _get_author_firstname(self, sg: Any, payload: Optional[Dict[str, Any]] = None) -> str:
        if self._author_firstname is not None:
            return self._author_firstname
        firstname = ""
        if self._login:
            try:
                firstname = own_firstname(sg, self._login)
            except Exception:
                firstname = ""
            self._author_firstname = firstname
        if not firstname and isinstance(payload, dict):
            raw_author = str(
                payload.get("author_firstname") or payload.get("author_name") or ""
            ).strip()
            if raw_author:
                firstname = raw_author.split()[0]
        return firstname

    def _upload_with_retries(
        self,
        sg: Any,
        entity_type: str,
        entity_id: int,
        path: str,
        *,
        field_name: str,
        display_name: Optional[str] = None,
        max_retries: int = UPLOAD_MAX_RETRIES,
        retry_delay: float = UPLOAD_RETRY_DELAY_S,
    ) -> bool:
        for attempt in range(max_retries + 1):
            try:
                res = sg.upload(
                    entity_type,
                    entity_id,
                    path,
                    field_name=field_name,
                    display_name=display_name,
                )
                if res:
                    return True
            except Exception:
                pass
            if attempt < max_retries:
                time.sleep(retry_delay)
        return False

    def _handle_push(self, sg: Any, payload: Dict[str, Any], staged_files: Dict[str, str]) -> Dict[str, Any]:
        project_name = str(payload.get("project_name") or "").strip()
        shot_code = str(payload.get("shot_code") or "").strip()
        task_name = str(payload.get("task_name") or "").strip()
        version_code = str(payload.get("version_code") or "").strip()
        sg_status = str(payload.get("sg_status") or "").strip()
        message = payload.get("message")
        submission = payload.get("submission") if isinstance(payload.get("submission"), dict) else None
        submission_only = bool(payload.get("submission_only"))
        review_images = list(payload.get("review_images") or [])
        extra_images = list(payload.get("extra_images") or [])

        proj = self._find_project(sg, project_name)
        if not proj:
            return self._log("push", "skipped", "project_not_in_flow", {"project_name": project_name})
        shot = self._find_shot(sg, int(proj["id"]), shot_code)
        if not shot:
            return self._log("push", "skipped", "shot_not_in_flow", {"project": project_name, "shot_code": shot_code})
        task = self._find_task(sg, int(shot["id"]), task_name)
        if not task:
            return self._log("push", "skipped", "task_not_in_flow", {"shot_code": shot_code, "task_name": task_name})

        ver = self._find_version(sg, int(proj["id"]), int(shot["id"]), int(task["id"]), version_code)
        did: Dict[str, Any] = {
            "project_id": int(proj["id"]),
            "shot_id": int(shot["id"]),
            "task_id": int(task["id"]),
            "version_id": int(ver["id"]) if ver else None,
        }

        errors: List[str] = []
        skipped: List[str] = []

        if submission and ver:
            sub_data = {k: str(submission.get(k, "") or "") for k in _SUBMISSION_FIELDS if k in submission}
            if sub_data:
                sg.update("Version", int(ver["id"]), sub_data)
                did["submission_updated"] = True
            if submission_only:
                return self._log("push", "ok", "submission_only", did)
        elif submission_only and not ver:
            return self._log("push", "skipped", "version_not_in_flow", did)
        elif submission and not ver:
            skipped.append("submission_version_not_in_flow")

        if sg_status:
            sg.update("Task", int(task["id"]), {"sg_status_list": sg_status})
            did["task_status"] = sg_status
            self._notifier(int(task["id"]), sg_status)

        version_status = str(payload.get("version_status") or "").strip()
        if ver and version_status:
            sg.update("Version", int(ver["id"]), {"sg_status_list": version_status})
            did["version_status"] = version_status

        resolved_review_imgs: List[str] = []
        for raw_img in review_images:
            resolved = _resolve_staged_path(raw_img, staged_files)
            if resolved:
                resolved_review_imgs.append(resolved)
            elif str(raw_img or "").strip():
                skipped.append(f"missing_review_image:{os.path.basename(str(raw_img))}")

        resolved_extra_imgs: List[str] = []
        for raw_img in extra_images:
            resolved = _resolve_staged_path(raw_img, staged_files)
            if resolved:
                resolved_extra_imgs.append(resolved)
            elif str(raw_img or "").strip():
                skipped.append(f"missing_extra_image:{os.path.basename(str(raw_img))}")

        note_applied = payload.get("note_applied", True)
        can_create_note = (
            bool(note_applied)
            and not submission
            and not submission_only
            and (not sg_status or is_note_capable(sg_status))
        )

        if can_create_note and (message or resolved_review_imgs or resolved_extra_imgs):
            note_links = [{"type": "Shot", "id": int(shot["id"])}]
            if ver:
                note_links.append({"type": "Version", "id": int(ver["id"])})
            note_data: Dict[str, Any] = {
                "project": {"type": "Project", "id": int(proj["id"])},
                "note_links": note_links,
                "tasks": [{"type": "Task", "id": int(task["id"])}],
                "content": str(message or ""),
            }
            ver_code_label = str((ver.get("code") if isinstance(ver, dict) else None) or version_code or "").strip()
            firstname = self._get_author_firstname(sg, payload=payload)
            if firstname and ver_code_label and shot_code:
                note_data["subject"] = f"{firstname}'s Note on {ver_code_label} and {shot_code}"
            elif ver_code_label and shot_code:
                note_data["subject"] = f"Note on {ver_code_label} and {shot_code}"
            elif shot_code:
                note_data["subject"] = f"Note on {shot_code}"

            missing: List[str] = []
            recipients = self._resolve_note_recipients(sg, payload, missing)
            skipped.extend(f"recipient_not_in_flow:{who}" for who in missing)
            if recipients:
                note_data["addressings_to"] = recipients
            created_note = sg.create("Note", note_data)
            if isinstance(created_note, dict) and created_note.get("id"):
                note_id = int(created_note["id"])
                did["note_id"] = note_id
                uploaded = 0
                for img_path in resolved_review_imgs:
                    if ver and ver.get("id"):
                        frame_num = _extract_frame_number_from_path(img_path)
                        ext = os.path.splitext(img_path)[1] or ".jpg"
                        display_name = (
                            f"annot_version_{int(ver['id'])}.{frame_num:04d}{ext}"
                            if frame_num is not None
                            else os.path.basename(img_path)
                        )
                    else:
                        display_name = os.path.basename(img_path)
                    if self._upload_with_retries(
                        sg,
                        "Note",
                        note_id,
                        img_path,
                        field_name="attachments",
                        display_name=display_name,
                    ):
                        uploaded += 1
                    else:
                        errors.append(f"attachment_upload_failed:{display_name}")
                for img_path in resolved_extra_imgs:
                    extra_display = os.path.basename(img_path)
                    if self._upload_with_retries(
                        sg,
                        "Note",
                        note_id,
                        img_path,
                        field_name="attachments",
                        display_name=extra_display,
                    ):
                        uploaded += 1
                    else:
                        errors.append(f"attachment_upload_failed:{extra_display}")
                did["attachments_uploaded"] = uploaded
            else:
                errors.append("note_create_failed")

        if errors:
            did["errors"] = errors
        if skipped:
            did["skipped"] = skipped

        if not ver and version_code:
            return self._log("push", "partial", "version_not_in_flow", did)
        if errors:
            return self._log("push", "partial", "partial_failure", did)
        if skipped:
            return self._log("push", "partial", "partial_skipped", did)
        return self._log("push", "ok", "", did)

    def _handle_assign_assignee(self, sg: Any, payload: Dict[str, Any]) -> Dict[str, Any]:
        project_name = str(payload.get("project_name") or "").strip()
        shot_code = str(payload.get("shot_code") or "").strip()
        user_email = str(payload.get("user_email") or "").strip()
        user_login = str(payload.get("user_login") or "").strip()
        user_name = str(payload.get("user_name") or "").strip()
        task_names = [str(t).strip() for t in (payload.get("task_names") or []) if str(t).strip()]

        proj = self._find_project(sg, project_name)
        if not proj:
            return self._log("assign_assignee", "skipped", "project_not_in_flow", {"project_name": project_name})
        user = self._find_human_user(sg, email=user_email, login=user_login, name=user_name)
        if not user:
            return self._log("assign_assignee", "skipped", "user_not_in_flow", {"user_name": user_name, "user_email": user_email})
        shot = self._find_shot(sg, int(proj["id"]), shot_code)
        if not shot:
            return self._log("assign_assignee", "skipped", "shot_not_in_flow", {"shot_code": shot_code})

        project_id = int(proj["id"])
        user_id = int(user["id"])
        project_added = False
        if "projects" in user and isinstance(user.get("projects"), list):
            user_projects = list(user.get("projects") or [])
            if not any(isinstance(p, dict) and int(p.get("id") or 0) == project_id for p in user_projects):
                user_projects.append({"type": "Project", "id": project_id})
                sg.update("HumanUser", user_id, {"projects": user_projects})
                project_added = True
        else:
            proj_users = list(proj.get("users") or [])
            if not any(isinstance(u, dict) and int(u.get("id") or 0) == user_id for u in proj_users):
                proj_users.append({"type": "HumanUser", "id": user_id})
                sg.update("Project", project_id, {"users": proj_users})
                project_added = True

        updated_tasks: List[str] = []
        skipped_tasks: List[str] = []
        for task_name in task_names:
            task = self._find_task(sg, int(shot["id"]), task_name)
            if not task:
                skipped_tasks.append(task_name)
                continue
            assignees = list(task.get("task_assignees") or [])
            if not any(isinstance(a, dict) and int(a.get("id") or 0) == user_id for a in assignees):
                assignees.append({"type": "HumanUser", "id": user_id})
                sg.update("Task", int(task["id"]), {"task_assignees": assignees})
            updated_tasks.append(task_name)

        if updated_tasks and not skipped_tasks:
            status = "ok"
        elif updated_tasks or (project_added and not task_names):
            status = "ok" if (project_added and not task_names) else "partial"
        elif project_added and skipped_tasks:
            status = "partial"
        else:
            status = "skipped"
        return self._log(
            "assign_assignee",
            status,
            "task_not_in_flow" if skipped_tasks else "",
            {
                "shot_code": shot_code,
                "user": user.get("name"),
                "project_added": project_added,
                "updated": updated_tasks,
                "skipped": skipped_tasks,
            },
        )

    def _handle_clear_assignees(self, sg: Any, payload: Dict[str, Any]) -> Dict[str, Any]:
        project_name = str(payload.get("project_name") or "").strip()
        shot_code = str(payload.get("shot_code") or "").strip()
        task_names = [str(t).strip() for t in (payload.get("task_names") or []) if str(t).strip()]

        proj = self._find_project(sg, project_name)
        if not proj:
            return self._log("clear_assignees", "skipped", "project_not_in_flow", {"project_name": project_name})
        shot = self._find_shot(sg, int(proj["id"]), shot_code)
        if not shot:
            return self._log("clear_assignees", "skipped", "shot_not_in_flow", {"shot_code": shot_code})

        cleared: List[str] = []
        skipped: List[str] = []
        for task_name in task_names:
            task = self._find_task(sg, int(shot["id"]), task_name)
            if not task:
                skipped.append(task_name)
                continue
            sg.update("Task", int(task["id"]), {"task_assignees": []})
            cleared.append(task_name)

        status = "ok" if cleared and not skipped else ("partial" if cleared else "skipped")
        return self._log("clear_assignees", status, "", {"shot_code": shot_code, "cleared": cleared, "skipped": skipped})

    def _handle_shot_priority(self, sg: Any, payload: Dict[str, Any]) -> Dict[str, Any]:
        updated = 0
        skipped = 0
        in_flow = 0  # salteados cuyo proyecto si esta en Flow
        for item in payload.get("items") or []:
            if not isinstance(item, dict):
                continue
            project_name = str(item.get("project_name") or "").strip()
            shot_code = str(item.get("shot_code") or "").strip()
            prio_raw = item.get("priority")
            prio_val = "high" if str(prio_raw).lower() in ("1", "true", "high") else None
            proj = self._find_project(sg, project_name)
            shot = self._find_shot(sg, int(proj["id"]), shot_code) if proj else None
            if not shot:
                skipped += 1
                in_flow += bool(proj)
                continue
            sg.update("Shot", int(shot["id"]), {"sg_prioridad": prio_val})
            updated += 1
        status = "ok" if updated and not skipped else ("partial" if updated else "skipped")
        # Solo si los que faltan son todos de proyectos que no estan en Flow.
        reason = "project_not_in_flow" if skipped and not in_flow else ""
        return self._log("shot_priority", status, reason, {"updated": updated, "skipped": skipped})

    def _handle_shot_media(self, sg: Any, payload: Dict[str, Any], staged_files: Dict[str, str]) -> Dict[str, Any]:
        project_name = str(payload.get("project_name") or "").strip()
        shot_code = str(payload.get("shot_code") or "").strip()
        kind = "slate_frame" if str(payload.get("kind") or "") == "slate_frame" else "thumb"
        local_img = _resolve_staged_path(payload.get("image_path"), staged_files)
        if not local_img and staged_files:
            local_img = next((p for p in staged_files.values() if os.path.isfile(p)), None)
        if not local_img:
            return self._log("shot_media", "skipped", "missing_image")

        proj = self._find_project(sg, project_name)
        if not proj:
            return self._log("shot_media", "skipped", "project_not_in_flow", {"project_name": project_name})
        shot = self._find_shot(sg, int(proj["id"]), shot_code)
        if not shot:
            return self._log("shot_media", "skipped", "shot_not_in_flow", {"shot_code": shot_code})

        if kind == "slate_frame":
            sg.upload(
                "Shot",
                int(shot["id"]),
                local_img,
                field_name=_FIELD_SLATE_FRAME,
                display_name=f"{shot_code or shot['id']}_slate_frame.jpg",
            )
        else:
            sg.upload_thumbnail("Shot", int(shot["id"]), local_img)
        return self._log("shot_media", "ok", "", {"shot_code": shot_code, "kind": kind})

    def _ensure_sequence(self, sg: Any, project_id: int, sequence_name: str) -> Optional[Dict[str, Any]]:
        clean = str(sequence_name or "").strip()
        if not clean:
            return None
        seq = sg.find_one(
            "Sequence",
            [
                ["project", "is", {"type": "Project", "id": int(project_id)}],
                ["code", "is", clean],
            ],
            ["id", "code"],
        )
        if seq:
            return seq
        return sg.create(
            "Sequence",
            {"project": {"type": "Project", "id": int(project_id)}, "code": clean},
        )

    def _find_step(self, sg: Any, step_code: str) -> Optional[Dict[str, Any]]:
        clean = str(step_code or "").strip()
        if not clean:
            return None
        queries = (
            [["code", "is", clean], ["entity_type", "is", "Shot"]],
            [["short_name", "is", clean], ["entity_type", "is", "Shot"]],
            [["code", "is", clean]],
            [["short_name", "is", clean]],
        )
        for filters in queries:
            try:
                found = sg.find_one("Step", filters, ["id", "entity_type"])
                if found:
                    return found
            except Exception:
                continue
        return None

    def _handle_create_shot(self, sg: Any, payload: Dict[str, Any], staged_files: Dict[str, str]) -> Dict[str, Any]:
        project_name = str(payload.get("project_name") or "").strip()
        shot_code = str(payload.get("shot_code") or "").strip()
        sequence_name = str(payload.get("sequence_name") or "").strip()
        proj = self._find_project(sg, project_name)
        if not proj:
            return self._log("create_shot", "skipped", "project_not_in_flow", {"project_name": project_name})

        shot = self._find_shot(sg, int(proj["id"]), shot_code)
        created_shot = False
        if not shot:
            seq = self._ensure_sequence(sg, int(proj["id"]), sequence_name) if sequence_name else None
            shot_data: Dict[str, Any] = {
                "project": {"type": "Project", "id": int(proj["id"])},
                "code": shot_code,
                "description": str(payload.get("description") or ""),
            }
            if payload.get("shot_status"):
                shot_data["sg_status_list"] = str(payload["shot_status"])
            if payload.get("priority"):
                shot_data["sg_prioridad"] = "high"
            if isinstance(seq, dict) and seq.get("id"):
                shot_data["sg_sequence"] = {"type": "Sequence", "id": int(seq["id"])}
            shot = sg.create("Shot", shot_data)
            created_shot = True

        if not (isinstance(shot, dict) and shot.get("id")):
            return self._log("create_shot", "error", "shot_create_failed", {"shot_code": shot_code})

        created_tasks: List[str] = []
        errors: List[str] = []
        skipped: List[str] = []

        for t_spec in payload.get("tasks") or []:
            if not isinstance(t_spec, dict):
                continue
            t_name = str(t_spec.get("name") or t_spec.get("content") or "").strip()
            if not t_name:
                continue
            if self._find_task(sg, int(shot["id"]), t_name):
                continue
            t_data: Dict[str, Any] = {
                "project": {"type": "Project", "id": int(proj["id"])},
                "entity": {"type": "Shot", "id": int(shot["id"])},
                "content": t_name,
            }
            if t_spec.get("status"):
                t_data["sg_status_list"] = str(t_spec["status"])
            if t_spec.get("description") is not None:
                t_data["sg_description"] = str(t_spec["description"])
            est_dias = _compute_sg_estdias(t_spec)
            if est_dias is not None:
                t_data["sg_estdias"] = est_dias
            if t_spec.get("step_code"):
                step = self._find_step(sg, str(t_spec["step_code"]))
                if isinstance(step, dict) and step.get("id"):
                    t_data["step"] = {"type": "Step", "id": int(step["id"])}
            if t_spec.get("reviewers"):
                missing = []
                rev_refs = self._resolve_reviewers_to_flow(sg, t_spec.get("reviewers"), missing)
                skipped.extend(f"reviewer_not_in_flow:{who}" for who in missing)
                if rev_refs:
                    t_data["task_reviewers"] = rev_refs
            try:
                sg.create("Task", t_data)
                created_tasks.append(t_name)
            except Exception as exc:
                errors.append(f"create_task:{t_name}:{type(exc).__name__}: {exc}")

        raw_thumb = payload.get("thumbnail_path")
        if raw_thumb:
            local_thumb = _resolve_staged_path(raw_thumb, staged_files)
            if not local_thumb:
                skipped.append("missing_thumbnail")
            else:
                try:
                    sg.upload_thumbnail("Shot", int(shot["id"]), local_thumb)
                except Exception as exc:
                    errors.append(f"thumbnail_upload:{type(exc).__name__}: {exc}")

        detail: Dict[str, Any] = {
            "shot_code": shot_code,
            "created_shot": created_shot,
            "created_tasks": created_tasks,
        }
        if errors:
            detail["errors"] = errors
        if skipped:
            detail["skipped"] = skipped
        status = "partial" if (errors or skipped) else "ok"
        reason = (
            "partial_failure"
            if errors
            else ("partial_skipped" if skipped else ("already_existed" if not created_shot else ""))
        )
        return self._log("create_shot", status, reason, detail)

    def _handle_modify_shot(self, sg: Any, payload: Dict[str, Any], staged_files: Dict[str, str]) -> Dict[str, Any]:
        project_name = str(payload.get("project_name") or "").strip()
        shot_code = str(payload.get("shot_code") or "").strip()
        proj = self._find_project(sg, project_name)
        if not proj:
            return self._log("modify_shot", "skipped", "project_not_in_flow", {"project_name": project_name})
        shot = self._find_shot(sg, int(proj["id"]), shot_code)
        if not shot:
            return self._log("modify_shot", "skipped", "shot_not_in_flow", {"shot_code": shot_code})

        errors: List[str] = []
        skipped: List[str] = []

        shot_updates: Dict[str, Any] = {}
        shot_desc_changed = payload.get("shot_description_changed")
        if shot_desc_changed is None:
            shot_desc_changed = bool(payload.get("description_changed"))
        if shot_desc_changed:
            shot_updates["description"] = str(payload.get("description") or "")
        if payload.get("new_shot_status"):
            shot_updates["sg_status_list"] = str(payload["new_shot_status"])
        if payload.get("new_priority") is not None:
            prio = payload.get("new_priority")
            shot_updates["sg_prioridad"] = "high" if str(prio).lower() in ("1", "true", "high") else None
        if shot_updates:
            try:
                sg.update("Shot", int(shot["id"]), shot_updates)
            except Exception as exc:
                errors.append(f"update_shot:{type(exc).__name__}: {exc}")

        for t_name in payload.get("deleted_task_names") or []:
            task = self._find_task(sg, int(shot["id"]), str(t_name))
            if not task:
                skipped.append(f"delete_missing_task:{t_name}")
                continue
            try:
                sg.delete("Task", int(task["id"]))
            except Exception as exc:
                errors.append(f"delete_task:{t_name}:{type(exc).__name__}: {exc}")

        for t_spec in payload.get("created_tasks") or []:
            if not isinstance(t_spec, dict):
                continue
            t_name = str(t_spec.get("name") or t_spec.get("content") or "").strip()
            if not t_name or self._find_task(sg, int(shot["id"]), t_name):
                continue
            t_data: Dict[str, Any] = {
                "project": {"type": "Project", "id": int(proj["id"])},
                "entity": {"type": "Shot", "id": int(shot["id"])},
                "content": t_name,
            }
            if t_spec.get("status"):
                t_data["sg_status_list"] = str(t_spec["status"])
            if t_spec.get("description"):
                t_data["sg_description"] = str(t_spec["description"])
            est_dias = _compute_sg_estdias(t_spec)
            if est_dias is not None:
                t_data["sg_estdias"] = est_dias
            if t_spec.get("step_code"):
                step = self._find_step(sg, str(t_spec["step_code"]))
                if isinstance(step, dict) and step.get("id"):
                    t_data["step"] = {"type": "Step", "id": int(step["id"])}
            if t_spec.get("reviewers"):
                missing = []
                rev_refs = self._resolve_reviewers_to_flow(sg, t_spec.get("reviewers"), missing)
                skipped.extend(f"reviewer_not_in_flow:{who}" for who in missing)
                if rev_refs:
                    t_data["task_reviewers"] = rev_refs
            try:
                sg.create("Task", t_data)
            except Exception as exc:
                errors.append(f"create_task:{t_name}:{type(exc).__name__}: {exc}")

        if payload.get("description_changed"):
            desc_val = str(payload.get("description") or "")
            for t_name in payload.get("description_task_names") or []:
                task = self._find_task(sg, int(shot["id"]), str(t_name))
                if not task:
                    skipped.append(f"desc_missing_task:{t_name}")
                    continue
                try:
                    sg.update("Task", int(task["id"]), {"sg_description": desc_val})
                except Exception as exc:
                    errors.append(f"desc_task:{t_name}:{type(exc).__name__}: {exc}")

        for ut in payload.get("updated_tasks") or []:
            if not isinstance(ut, dict):
                continue
            t_name = str(ut.get("name") or ut.get("content") or "").strip()
            task = self._find_task(sg, int(shot["id"]), t_name)
            if not task:
                skipped.append(f"update_missing_task:{t_name}")
                continue
            t_updates: Dict[str, Any] = {}
            if ut.get("status"):
                t_updates["sg_status_list"] = str(ut["status"])
            if ut.get("description") is not None:
                t_updates["sg_description"] = str(ut["description"])
            if "reviewers" in ut:
                missing: List[str] = []
                rev_refs = self._resolve_reviewers_to_flow(sg, ut.get("reviewers"), missing)
                skipped.extend(f"reviewer_not_in_flow:{who}" for who in missing)
                # Si no aparecio ninguno de los pedidos, queda la lista que habia.
                if rev_refs or not missing:
                    t_updates["task_reviewers"] = rev_refs
            if t_updates:
                try:
                    sg.update("Task", int(task["id"]), t_updates)
                except Exception as exc:
                    errors.append(f"update_task:{t_name}:{type(exc).__name__}: {exc}")

        raw_thumb = payload.get("thumbnail_path")
        if raw_thumb:
            local_thumb = _resolve_staged_path(raw_thumb, staged_files)
            if not local_thumb:
                skipped.append("missing_thumbnail")
            else:
                try:
                    sg.upload_thumbnail("Shot", int(shot["id"]), local_thumb)
                except Exception as exc:
                    errors.append(f"thumbnail_upload:{type(exc).__name__}: {exc}")

        detail: Dict[str, Any] = {"shot_code": shot_code}
        if errors:
            detail["errors"] = errors
        if skipped:
            detail["skipped"] = skipped
        status = "partial" if (errors or skipped) else "ok"
        reason = "partial_failure" if errors else ("partial_skipped" if skipped else "")
        return self._log("modify_shot", status, reason, detail)

    def _dispatch_job(
        self,
        op: str,
        payload: Dict[str, Any],
        staged_files: Dict[str, str],
    ) -> Dict[str, Any]:
        if self._sg is None and not is_reverse_backup_enabled(state_dir=self.state_dir):
            return self._log(op, "skipped", "disabled")
        sg, err = self._ensure_sg(op)
        if err is not None:
            return err
        if op == "push":
            return self._handle_push(sg, payload, staged_files)
        if op == "assign_assignee":
            return self._handle_assign_assignee(sg, payload)
        if op == "clear_assignees":
            return self._handle_clear_assignees(sg, payload)
        if op == "shot_priority":
            return self._handle_shot_priority(sg, payload)
        if op == "shot_media":
            return self._handle_shot_media(sg, payload, staged_files)
        if op == "create_shot":
            return self._handle_create_shot(sg, payload, staged_files)
        if op == "modify_shot":
            return self._handle_modify_shot(sg, payload, staged_files)
        return self._log(op, "skipped", f"unknown_op:{op}")

    def execute_job(self, job: Dict[str, Any]) -> Dict[str, Any]:
        result = self._execute_job(job)
        if _is_copy_failure(result):
            payload = job.get("payload")
            _count_copy_failure(self.state_dir, payload if isinstance(payload, dict) else None)
        return result

    def _execute_job(self, job: Dict[str, Any]) -> Dict[str, Any]:
        op = str(job.get("op") or "unknown")
        staging_dir = job.get("staging_dir")
        staged_files = job.get("staged_files") if isinstance(job.get("staged_files"), dict) else {}
        payload = job.get("payload") if isinstance(job.get("payload"), dict) else {}
        try:
            if self._sg is None:
                with _reverse_lock(self.state_dir, lock_name="reverse.lock", timeout_sec=15.0):
                    return self._dispatch_job(op, payload, staged_files)
            return self._dispatch_job(op, payload, staged_files)
        except Exception as exc:
            return self._log(op, "error", f"{type(exc).__name__}: {exc}")
        finally:
            if staging_dir and os.path.isdir(str(staging_dir)):
                shutil.rmtree(str(staging_dir), ignore_errors=True)


def run_job_file(job_path: str) -> int:
    path = Path(job_path)
    inferred_state_dir = path.parent.parent if path.parent.name == "jobs" else None
    staging_cleaned = False
    try:
        raw_text = path.read_text(encoding="utf-8")
        job = json.loads(raw_text)
        if isinstance(job, dict):
            worker_state_dir = Path(job["state_dir"]) if job.get("state_dir") else inferred_state_dir
            ReverseFlowBackupWorker(state_dir=worker_state_dir).execute_job(job)
            staging_cleaned = True
    except Exception as exc:
        append_reverse_log(op="runner", status="error", reason=f"{type(exc).__name__}: {exc}")
        if inferred_state_dir is not None:
            _count_copy_failure(inferred_state_dir, None)
    finally:
        if not staging_cleaned and inferred_state_dir is not None:
            orphan_staging = inferred_state_dir / "staging" / path.stem
            if orphan_staging.is_dir():
                shutil.rmtree(str(orphan_staging), ignore_errors=True)
        try:
            path.unlink()
        except OSError:
            pass
    return 0


def _write_json_atomic(target_path: Path, data: Dict[str, Any]) -> None:
    target_path.parent.mkdir(parents=True, exist_ok=True)
    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{target_path.stem}.",
        suffix=".tmp",
        dir=str(target_path.parent),
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as fh:
            fh.write(json.dumps(data, ensure_ascii=False, default=str))
            fh.flush()
        os.replace(tmp_name, str(target_path))
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise


def enqueue_reverse_flow_backup(
    op: str,
    payload: Dict[str, Any],
    *,
    temp_files: Optional[Iterable[str]] = None,
    state_dir: Optional[Path] = None,
    spawn_fn: Optional[Callable[[str, Path], bool]] = None,
    thread_fallback: bool = True,
) -> bool:
    """Encola backup inverso ShotSync -> Flow en segundo plano sin bloquear nunca a la UI."""
    staging_dir: Optional[str] = None
    job_path: Optional[Path] = None
    try:
        target_dir = Path(state_dir) if state_dir is not None else get_reverse_backup_dir()
        if not is_reverse_backup_enabled(state_dir=target_dir):
            return False

        job_id = uuid.uuid4().hex
        staging_dir, staged_files = _stage_temp_files(target_dir, job_id, temp_files)
        job: Dict[str, Any] = {
            "id": job_id,
            "op": str(op),
            "created_at": int(time.time()),
            "state_dir": str(target_dir),
            "payload": dict(payload or {}),
            "staging_dir": staging_dir,
            "staged_files": staged_files,
        }

        jobs_dir = target_dir / "jobs"
        job_path = jobs_dir / f"{job_id}.json"
        _write_json_atomic(job_path, job)

        python_exe = _resolve_reverse_python()
        if python_exe:
            spawner = spawn_fn if spawn_fn is not None else _spawn_detached
            try:
                if spawner(python_exe, job_path):
                    return True
            except Exception:
                pass

        if thread_fallback:
            t = threading.Thread(target=run_job_file, args=(str(job_path),), daemon=True)
            t.start()
            return True
    except Exception as exc:
        append_reverse_log(
            op=op,
            status="error",
            reason=f"enqueue_failed: {type(exc).__name__}: {exc}",
        )
        # Esto corre en el hilo que llamo, que puede ser el de la interfaz.
        _count_copy_failure(
            Path(state_dir) if state_dir is not None else get_reverse_backup_dir(), payload, lock_timeout=0.1
        )

    if staging_dir and os.path.isdir(staging_dir):
        shutil.rmtree(staging_dir, ignore_errors=True)
    if job_path is not None:
        try:
            job_path.unlink()
        except OSError:
            pass
    return False


def main(argv: Optional[List[str]] = None) -> int:
    args = list(sys.argv[1:] if argv is None else argv)
    if len(args) >= 2 and args[0] == "--run-job":
        return run_job_file(args[1])
    return 0


if __name__ == "__main__":
    raise SystemExit(main())
