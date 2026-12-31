"""
____________________________________________________________________

  LGA_NKS_ShotSyncCli v1.08 | Lega

  Wrapper limpio, robusto y tipado sobre el CLI headless de ShotSync
  (`ShotSync.exe` / `LGA ShotSync`) para operar en modo `ShotSync` sin `shotgun_api3`.

  Subcomandos soportados:
    - `--session-info [--context studio|client]`
    - `--cmd <action> --payload-json <json>|--payload <file>`
    - `--upload-file <path> --upload-kind thumb|slate_frame|attachment --payload-json <json>`
    - `--download-media <url_o_/m/...> --out <path>`

  v1.08: prefetch_session_snapshot(): hace la primera consulta de la sesion en un
         hilo aparte. Quien la necesite antes espera esa misma consulta, no
         lanza otra.
  v1.07: El link a la web dice de que lado es (`?site=studio` o `?site=client`).
         Sin eso la web abre el ultimo lado usado, y los ids se repiten.
  v1.06: Hay una sola ShotSync: en client se usa la misma que en studio, con
         `--context client`. La edicion que hasta la 1.11 se instalaba aparte
         queda ultima, para quien solo tiene esa. find_shotsync_for_data() da
         el ejecutable que corresponde a la base client que se esta leyendo. Una
         ShotSync anterior a la 1.12 no se lanza del lado client.
  v1.05: sync_local_db(): le pide a ShotSync que ponga al dia su base local
         (`sync.run`, desde la 1.11). run_command() acepta grace_sec.
  v1.04: En client usa la ShotSync registrada como client. Toda escritura pasa
         por _check_can_write(): si el proyecto no es de esa ShotSync, o si la
         que contesta es la del estudio, no sale. El lado se manda tambien en
         SHOTSYNC_CONTEXT, porque hasta la 1.10 ShotSync no mira `--context`.
  v1.03: get_session_snapshot() y get_session_paths(): lo que se lee de la sesion
         sin escribir nada (rutas de las bases, login) se consulta al CLI una sola
         vez en espera; despues se devuelve lo ultimo que se supo y se renueva en
         un hilo aparte. Resolver una ruta o empezar un Pull ya no frena la
         interfaz ~0,8 s cada vez que vencia la cache de 30 s de --session-info.
         Quien ve que lo guardado no le sirve vuelve a preguntar en espera con
         get_session_snapshot(refresh=True).
  v1.02: Cache de --session-info subida a 30s con cache negativo corto de 5s
         para cortar cascadas en hilo UI, y newline='\n' al escribir payload temp.
  v1.01: Lee `ShotSync.json` del registro compartido LGA (macOS y Windows),
         normaliza rutas Windows con `ntpath` para compatibilidad multiplataforma
         y suma rutas de instalacion estandar en Windows.
____________________________________________________________________
"""

from dataclasses import dataclass, field
import json
import ntpath
import os
import subprocess
import sys
import tempfile
import threading
import time
from typing import Any, Callable, Dict, Iterable, List, Optional, Tuple


DEFAULT_SHOTREVIEW_URL = "https://shotsync.wanka.tv"
ENV_SHOTSYNC_EXE = "SHOTSYNC_EXE"

# Donde queda instalada ShotSync, que atiende los dos lados.
WIN_EXES = (
    r"C:\Portable\LGA\ShotSync\ShotSync.exe",
    r"C:\Portable\LGA_ShotSync\ShotSync.exe",
)
MAC_EXES = ("/Applications/LGA ShotSync.app/Contents/MacOS/LGA ShotSync",)
# Hasta la 1.11 el lado client era ademas otra instalacion.
OLD_CLIENT_WIN_EXES = (r"C:\Portable\LGA\ShotSync_Client\ShotSync.exe",)
OLD_CLIENT_MAC_EXES = (
    "/Applications/LGA ShotSync Client.app/Contents/MacOS/LGA ShotSync Client",
)
# Una ShotSync corrida desde su repo no se registra.
WIN_DEV_EXES = (
    r"C:\Portable\LGA_ShotSync\build\ShotSync.exe",
    r"C:\Portable\LGA_PipeSync\build\ShotSync.exe",
    r"C:\Portable\LGA_PipeSync_2\build\ShotSync.exe",
)
VALID_UPLOAD_KINDS = ("thumb", "slate_frame", "attachment")
# Acciones que solo leen. Cualquier otra escribe, y pasa por _check_can_write().
_READ_ONLY_ACTIONS = frozenset(
    (
        "media.refresh_passes",
        "people.list",
        "project.inspect",
        "project.list",
        "project.triple_check_snapshot",
        "sync.run",
        "version.list_for_task",
    )
)
_CMDLINE_PAYLOAD_LIMIT = 6000
_SESSION_CACHE_TTL_SEC = 30.0
_SESSION_ERROR_TTL_SEC = 5.0
# Foto de la sesion: pasado este tiempo se renueva en un hilo aparte, sin hacer
# esperar a quien la pide (ver get_session_snapshot).
_SNAPSHOT_FRESH_SEC = 60.0

_session_cache_lock = threading.Lock()
_session_cache = {}  # type: Dict[Tuple[str, str], Tuple[float, "ShotSyncSessionInfo"]]
_session_error_cache = {}  # type: Dict[Tuple[str, str], Tuple[float, ShotSyncCliError]]
# contexto -> (hora, sesion o None, error o None). Con sesion None, el error es el del CLI.
_snapshot_cache = {}  # type: Dict[str, Tuple[float, Optional["ShotSyncSessionInfo"], Optional[Exception]]]
_snapshot_refresh_threads = {}  # type: Dict[str, threading.Thread]


# Una ShotSync de studio anterior a la 1.12 no se usa del lado client: abre como si
# fuera otra app y pide ingresar de nuevo. Lo decide LGA_NKS_ProjectBackend.
CLIENT_NEEDS_UPDATE = "client_needs_update"
CLIENT_NEEDS_UPDATE_TEXT = "Client projects in ShotSync need ShotSync 1.12."


class ShotSyncCliError(RuntimeError):
    """Error estructurado emitido al invocar el CLI headless de ShotSync."""

    def __init__(
        self,
        message: str,
        action: str = "",
        http_status: int = 0,
        error_code: str = "",
        details: Any = None,
        raw: Optional[Dict[str, Any]] = None,
    ):
        super().__init__(message)
        self.action = action
        self.http_status = int(http_status or 0)
        self.error_code = str(error_code or "")
        self.details = details
        self.raw = raw or {}


@dataclass
class ShotSyncSessionInfo:
    """Respuesta tipada de `ShotSync.exe --session-info`."""

    ok: bool = False
    has_session: bool = False
    has_stored_session: bool = False
    device_approved: bool = False
    device_pending: bool = False
    device_id: str = ""
    email: str = ""
    login: str = ""
    person_id: int = 0
    person_name: str = ""
    roles: List[str] = field(default_factory=list)
    db_path: str = ""
    stats_db_path: str = ""
    playlists_db_path: str = ""
    cache_dir: str = ""
    backend_url: str = DEFAULT_SHOTREVIEW_URL
    context: str = "studio"
    raw: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, data: Dict[str, Any]) -> "ShotSyncSessionInfo":
        payload = dict(data or {})
        raw_roles = payload.get("roles")
        roles = [str(r) for r in raw_roles] if isinstance(raw_roles, list) else []
        try:
            person_id = int(payload.get("person_id") or 0)
        except (TypeError, ValueError):
            person_id = 0
        backend_url = str(payload.get("backend_url") or DEFAULT_SHOTREVIEW_URL).strip()
        if not backend_url:
            backend_url = DEFAULT_SHOTREVIEW_URL
        return cls(
            ok=bool(payload.get("ok", False)),
            has_session=bool(payload.get("has_session", False)),
            has_stored_session=bool(payload.get("has_stored_session", False)),
            device_approved=bool(payload.get("device_approved", False)),
            device_pending=bool(payload.get("device_pending", False)),
            device_id=str(payload.get("device_id") or ""),
            email=str(payload.get("email") or ""),
            login=str(payload.get("login") or ""),
            person_id=person_id,
            person_name=str(payload.get("person_name") or ""),
            roles=roles,
            db_path=str(payload.get("db_path") or ""),
            stats_db_path=str(payload.get("stats_db_path") or ""),
            playlists_db_path=str(payload.get("playlists_db_path") or ""),
            cache_dir=str(payload.get("cache_dir") or ""),
            backend_url=backend_url,
            context=str(payload.get("context") or "studio"),
            raw=payload,
        )

    def to_dict(self) -> Dict[str, Any]:
        return dict(self.raw)


@dataclass
class ShotSyncCommandResult:
    """Respuesta tipada de `ShotSync.exe --cmd <action>`."""

    ok: bool
    action: str
    http_status: int = 0
    error_code: str = ""
    error: str = ""
    details: Any = None
    data: Dict[str, Any] = field(default_factory=dict)
    raw: Dict[str, Any] = field(default_factory=dict)

    @classmethod
    def from_dict(cls, payload: Dict[str, Any], default_action: str = "") -> "ShotSyncCommandResult":
        raw = dict(payload or {})
        raw_data = raw.get("data")
        if not isinstance(raw_data, dict):
            # Algunas respuestas devuelven los campos directamente en la raiz
            raw_data = {
                k: v
                for k, v in raw.items()
                if k not in ("ok", "action", "http_status", "error_code", "error", "details")
            }
        try:
            http_status = int(raw.get("http_status") or 0)
        except (TypeError, ValueError):
            http_status = 0
        return cls(
            ok=bool(raw.get("ok", False)),
            action=str(raw.get("action") or default_action or ""),
            http_status=http_status,
            error_code=str(raw.get("error_code") or ""),
            error=str(raw.get("error") or ""),
            details=raw.get("details"),
            data=raw_data,
            raw=raw,
        )


def _normalize_context(context: Optional[str]) -> str:
    value = str(context or "studio").strip().lower()
    return "client" if value == "client" else "studio"


def _check_can_write(
    context: str,
    action: str,
    exe_path: Optional[str] = None,
    run_fn: Optional[Callable[..., Any]] = None,
) -> None:
    """Frena una escritura si el proyecto no es de ShotSync en ese contexto.

    En client conviven dos servidores con ids repetidos: sin saber de que app es
    el proyecto (LGA_NKS_ProjectBackend) no se manda nada. Tampoco si la ShotSync
    que contesta trabaja del lado del estudio.
    """
    try:
        from LGA_NKS_Shared.LGA_NKS_ProjectBackend import current_target, write_blocker
    except ImportError:
        from LGA_NKS_ProjectBackend import current_target, write_blocker

    target = current_target()
    reason = write_blocker()
    if not reason and target is not None:
        if target.mode != context or target.backend != "shotsync":
            reason = f"{target.project or 'This project'} does not belong to this ShotSync."
    if reason:
        raise ShotSyncCliError(
            f"{reason} Nothing was changed.", action=action, error_code="wrong_project"
        )
    if context == "client":
        # Hasta la 1.10 es la unica respuesta que dice de que lado trabaja: si es
        # del otro, levanta el error antes de escribir.
        get_session_info(context=context, exe_path=exe_path, run_fn=run_fn)


def get_shotsync_registry_path(
    environ: Optional[Dict[str, str]] = None,
    platform_name: Optional[str] = None,
    context: Optional[str] = "studio",
) -> Optional[str]:
    """Ruta esperada de `ShotSync.json` (`ShotSyncClient.json` en client) segun plataforma."""
    file_name = "ShotSyncClient.json" if _normalize_context(context) == "client" else "ShotSync.json"
    plat = str(sys.platform if platform_name is None else platform_name)
    use_host_fallback = environ is None
    env = os.environ if environ is None else environ

    if plat.startswith("win"):
        app_data = str(env.get("APPDATA", "") or "").strip()
        if not app_data and use_host_fallback:
            app_data = ntpath.join(os.path.expanduser("~"), "AppData", "Roaming")
        if not app_data:
            return None
        return ntpath.join(app_data, "LGA", file_name)

    if plat == "darwin":
        home = str(env.get("HOME", "") or "").strip()
        if not home and use_host_fallback:
            home = os.path.expanduser("~")
        if not home:
            return None
        return os.path.join(home, "Library", "Application Support", "LGA", file_name)

    xdg_cfg = str(env.get("XDG_CONFIG_HOME", "") or "").strip()
    if xdg_cfg:
        return os.path.join(xdg_cfg, "LGA", file_name)
    home = str(env.get("HOME", "") or "").strip()
    if not home and use_host_fallback:
        home = os.path.expanduser("~")
    if not home:
        return None
    return os.path.join(home, ".config", "LGA", file_name)


def read_shotsync_registry_executable(
    environ: Optional[Dict[str, str]] = None,
    platform_name: Optional[str] = None,
    read_text_fn: Optional[Callable[[str], str]] = None,
    context: Optional[str] = "studio",
) -> Optional[str]:
    """Lee el campo `executable` desde el registro de ShotSync si existe y es valido."""
    reg_path = get_shotsync_registry_path(
        environ=environ, platform_name=platform_name, context=context
    )
    if not reg_path:
        return None
    try:
        if read_text_fn is not None:
            raw_text = read_text_fn(reg_path)
        else:
            if not os.path.isfile(reg_path):
                return None
            with open(reg_path, "r", encoding="utf-8-sig") as handle:
                raw_text = handle.read()
        data = json.loads(raw_text)
        if not isinstance(data, dict):
            return None
        exe = str(data.get("executable") or "").strip()
        return exe or None
    except Exception:
        return None


def get_shotsync_binary_candidates(
    environ: Optional[Dict[str, str]] = None,
    platform_name: Optional[str] = None,
    registry_executable: Optional[str] = None,
    context: Optional[str] = "studio",
) -> List[str]:
    """Devuelve candidatos al binario `ShotSync.exe` / `LGA ShotSync` en orden.

    Es la misma ShotSync para los dos lados: el lado lo decide `--context`. En
    client, despues de ella va la edicion que hasta la 1.11 se instalaba aparte:
    hay PCs que solo tienen esa.
    """
    is_client = _normalize_context(context) == "client"
    env = os.environ if environ is None else environ
    plat = str(sys.platform if platform_name is None else platform_name)
    is_win = plat.startswith("win")
    candidates: List[str] = []

    env_exe = str(env.get(ENV_SHOTSYNC_EXE, "") or "").strip()
    if env_exe:
        candidates.append(env_exe)

    reg_exe = (
        str(registry_executable).strip()
        if registry_executable is not None
        else read_shotsync_registry_executable(
            environ=environ, platform_name=plat
        )
    )
    if reg_exe:
        candidates.append(reg_exe)

    if is_win:
        candidates.extend(WIN_EXES)
        local_app_data = str(env.get("LOCALAPPDATA", "") or "").strip()
        if local_app_data:
            candidates.append(
                ntpath.join(local_app_data, "Programs", "LGA", "ShotSync", "ShotSync.exe")
            )
    elif plat == "darwin":
        candidates.extend(MAC_EXES)

    if is_client:
        # Desde la 1.12 esta entrada apunta a la misma ShotSync de arriba.
        client_exe = read_shotsync_registry_executable(
            environ=environ, platform_name=plat, context="client"
        )
        if client_exe:
            candidates.append(client_exe)
        if is_win:
            candidates.extend(OLD_CLIENT_WIN_EXES)
        elif plat == "darwin":
            candidates.extend(OLD_CLIENT_MAC_EXES)

    if is_win:
        candidates.extend(WIN_DEV_EXES)

    deduped: List[str] = []
    seen = set()
    for path in candidates:
        norm = (
            ntpath.normcase(ntpath.normpath(path))
            if is_win
            else os.path.normcase(os.path.normpath(path))
        )
        if norm not in seen:
            seen.add(norm)
            deduped.append(path)
    return deduped


def find_shotsync_binary(
    exists: Callable[[str], bool] = os.path.isfile,
    environ: Optional[Dict[str, str]] = None,
    platform_name: Optional[str] = None,
    registry_executable: Optional[str] = None,
    context: Optional[str] = "studio",
) -> Optional[str]:
    """Busca el ejecutable de ShotSync respetando el orden canonico."""
    for candidate in get_shotsync_binary_candidates(
        environ=environ,
        platform_name=platform_name,
        registry_executable=registry_executable,
        context=context,
    ):
        if candidate and exists(candidate):
            return candidate
    return None


def find_shotsync_for_data(context: Optional[str] = "studio") -> Optional[str]:
    """El ejecutable de la base que se esta leyendo: el que la sincroniza y el que se abre.

    En studio es find_shotsync_binary(). En client lo elige LGA_NKS_ProjectBackend
    junto con la base: en Windows la base vive al lado del ejecutable, y tomar cada
    uno de una instalacion distinta sincronizaria una base y leeria otra. None si
    no hay, o si la que hay no sirve para client (client_needs_update()).

    Todo lo que lanza a ShotSync pasa por aca.
    """
    if _normalize_context(context) == "client":
        return _client_app().exe or None
    return find_shotsync_binary(context=context)


def _client_app():
    try:
        from LGA_NKS_Shared.LGA_NKS_ProjectBackend import SHOTSYNC, client_apps
    except ImportError:
        from LGA_NKS_ProjectBackend import SHOTSYNC, client_apps

    return client_apps()[SHOTSYNC]


def client_needs_update(context: Optional[str] = "client") -> bool:
    """True si para el lado client de esta PC hace falta actualizar ShotSync."""
    return _normalize_context(context) == "client" and _client_app().needs_update


def _no_binary_error(context: Optional[str], action: str) -> ShotSyncCliError:
    if client_needs_update(context):
        return ShotSyncCliError(
            CLIENT_NEEDS_UPDATE_TEXT, action=action, error_code=CLIENT_NEEDS_UPDATE
        )
    checked = ", ".join(get_shotsync_binary_candidates(context=context))
    return ShotSyncCliError(
        f"No se encontro el binario de ShotSync. Rutas verificadas: {checked}",
        action=action,
        error_code="binary_not_found",
    )


def invalidate_session_cache() -> None:
    """Limpia la cache en memoria de `--session-info` y la foto de la sesion."""
    with _session_cache_lock:
        _session_cache.clear()
        _session_error_cache.clear()
        _snapshot_cache.clear()


def _parse_json_stdout(stdout_text: str, stderr_text: str = "", action: str = "") -> Dict[str, Any]:
    text = (stdout_text or "").strip()
    if text:
        try:
            parsed = json.loads(text)
            if isinstance(parsed, dict):
                return parsed
        except ValueError:
            pass
        for line in reversed(text.splitlines()):
            candidate = line.strip()
            if not candidate.startswith("{"):
                continue
            try:
                parsed = json.loads(candidate)
                if isinstance(parsed, dict):
                    return parsed
            except ValueError:
                continue

    err_preview = (stderr_text or stdout_text or "").strip()
    if len(err_preview) > 400:
        err_preview = err_preview[:400] + "..."
    raise ShotSyncCliError(
        f"ShotSync CLI devolvio una salida JSON invalida{f' ({err_preview})' if err_preview else ''}.",
        action=action,
        error_code="invalid_json",
    )


def _format_cli_error_message(raw: Dict[str, Any], action: str = "", fallback: str = "") -> str:
    error_text = str(raw.get("error") or "").strip()
    error_code = str(raw.get("error_code") or "").strip()
    http_status = raw.get("http_status")
    prefix = f"[{action}] " if action else ""
    if error_text and error_code:
        if error_code in error_text:
            base = error_text
        else:
            base = f"{error_text} ({error_code})"
    elif error_text:
        base = error_text
    elif error_code:
        base = f"Error ShotSync: {error_code}"
    else:
        base = fallback or "La operacion en ShotSync fallo sin detalle."
    if http_status:
        return f"{prefix}{base} [HTTP {http_status}]"
    return f"{prefix}{base}"


def _run_shotsync_process(
    args: List[str],
    timeout_sec: float = 35.0,
    exe_path: Optional[str] = None,
    run_fn: Optional[Callable[..., Any]] = None,
    action: str = "",
    context: Optional[str] = "studio",
) -> Tuple[int, Dict[str, Any]]:
    exe = exe_path or find_shotsync_for_data(context=context)
    if not exe:
        raise _no_binary_error(context, action)

    cmd = [exe] + list(args)
    runner = run_fn or subprocess.run
    kwargs: Dict[str, Any] = {
        "capture_output": True,
        "timeout": max(1.0, float(timeout_sec)),
        # Hasta la 1.10 ShotSync decide el lado antes de leer `--context`: sin esto,
        # un pedido client lo atiende la del estudio, o la que haya abierto a NKS.
        "env": dict(os.environ, SHOTSYNC_CONTEXT=_normalize_context(context)),
    }
    if sys.platform.startswith("win"):
        creationflags = getattr(subprocess, "CREATE_NO_WINDOW", 0)
        if creationflags:
            kwargs["creationflags"] = creationflags

    try:
        completed = runner(cmd, **kwargs)
    except subprocess.TimeoutExpired as exc:
        raise ShotSyncCliError(
            f"Timeout ejecutando ShotSync CLI ({action or args[0]} tras {timeout_sec:.1f}s).",
            action=action,
            error_code="timeout",
        ) from exc
    except OSError as exc:
        raise ShotSyncCliError(
            f"No se pudo ejecutar ShotSync CLI ({exe}): {exc}",
            action=action,
            error_code="exec_failed",
        ) from exc

    stdout_bytes = getattr(completed, "stdout", b"") or b""
    stderr_bytes = getattr(completed, "stderr", b"") or b""
    stdout_text = (
        stdout_bytes.decode("utf-8", errors="replace")
        if isinstance(stdout_bytes, (bytes, bytearray))
        else str(stdout_bytes)
    )
    stderr_text = (
        stderr_bytes.decode("utf-8", errors="replace")
        if isinstance(stderr_bytes, (bytes, bytearray))
        else str(stderr_bytes)
    )
    parsed = _parse_json_stdout(stdout_text, stderr_text=stderr_text, action=action)
    returncode = int(getattr(completed, "returncode", 0) or 0)
    # Desde la 1.11 toda respuesta dice de que lado es; hasta la 1.10, solo --session-info.
    side = str(parsed.get("context") or "").strip()
    if side and _normalize_context(side) != _normalize_context(context):
        raise ShotSyncCliError(
            "The ShotSync on this computer is not the one for this project. Nothing was changed.",
            action=action,
            error_code="wrong_side",
            raw=parsed,
        )
    return returncode, parsed


def get_session_info(
    context: Optional[str] = "studio",
    force_refresh: bool = False,
    timeout_ms: int = 5000,
    exe_path: Optional[str] = None,
    run_fn: Optional[Callable[..., Any]] = None,
    as_dict: bool = False,
) -> Any:
    """Consulta `ShotSync.exe --session-info` (cache breve salvo force_refresh)."""
    norm_ctx = _normalize_context(context)
    resolved_exe = exe_path or find_shotsync_for_data(context=norm_ctx)
    if not resolved_exe:
        raise _no_binary_error(norm_ctx, "session_info")

    cache_key = (os.path.normcase(os.path.normpath(resolved_exe)), norm_ctx)
    now = time.monotonic()
    if not force_refresh and run_fn is None:
        with _session_cache_lock:
            cached = _session_cache.get(cache_key)
            if cached and (now - cached[0]) < _SESSION_CACHE_TTL_SEC:
                info = cached[1]
                return info.to_dict() if as_dict else info
            cached_err = _session_error_cache.get(cache_key)
            if cached_err and (now - cached_err[0]) < _SESSION_ERROR_TTL_SEC:
                raise cached_err[1]

    try:
        _rc, raw = _run_shotsync_process(
            ["--session-info", "--context", norm_ctx],
            timeout_sec=max(5.0, float(timeout_ms) / 1000.0 + 3.0),
            exe_path=resolved_exe,
            run_fn=run_fn,
            action="session_info",
            context=norm_ctx,
        )
    except ShotSyncCliError as exc:
        if run_fn is None:
            with _session_cache_lock:
                _session_error_cache[cache_key] = (time.monotonic(), exc)
                if force_refresh:
                    _session_cache.pop(cache_key, None)
        raise

    info = ShotSyncSessionInfo.from_dict(raw)
    if run_fn is None:
        with _session_cache_lock:
            _session_error_cache.pop(cache_key, None)
            _session_cache[cache_key] = (time.monotonic(), info)
    return info.to_dict() if as_dict else info


def _paths_from_info(info: Any) -> Dict[str, str]:
    return {
        "db_path": str(getattr(info, "db_path", "") or ""),
        "stats_db_path": str(getattr(info, "stats_db_path", "") or ""),
        "playlists_db_path": str(getattr(info, "playlists_db_path", "") or ""),
        "cache_dir": str(getattr(info, "cache_dir", "") or ""),
    }


def _query_session_snapshot(
    norm_ctx: str,
    force: bool = False,
) -> Tuple[float, Optional[ShotSyncSessionInfo], Optional[Exception]]:
    """Consulta el CLI en espera y deja el resultado (sesion o error) en la foto.

    Con `force` saltea la cache de 30 s de `get_session_info()`: pregunta de verdad.
    """
    try:
        entry = (
            time.monotonic(),
            get_session_info(context=norm_ctx, force_refresh=bool(force)),
            None,
        )
    except ShotSyncCliError as exc:
        entry = (time.monotonic(), None, exc)
    with _session_cache_lock:
        previa = _snapshot_cache.get(norm_ctx)
        if entry[1] is None and previa is not None and previa[1] is not None:
            # Un fallo del CLI no borra lo que ya se sabia: solo renueva la
            # hora, para no reintentar en cada pedido.
            entry = (entry[0], previa[1], None)
        _snapshot_cache[norm_ctx] = entry
    return entry


def _refresh_session_snapshot_async(norm_ctx: str) -> None:
    """Renueva la foto en un hilo aparte. Como mucho, una consulta en curso por contexto."""

    def _run() -> None:
        try:
            _query_session_snapshot(norm_ctx)
        except Exception:
            pass
        finally:
            with _session_cache_lock:
                _snapshot_refresh_threads.pop(norm_ctx, None)

    with _session_cache_lock:
        if norm_ctx in _snapshot_refresh_threads:
            return
        hilo = threading.Thread(target=_run, name="LGA_ShotSyncSnapshot", daemon=True)
        try:
            # Arranca con el candado tomado: quien lo encuentre anotado ya puede
            # esperarlo, y el hilo no puede borrarse de la lista antes de estar.
            hilo.start()
        except Exception:
            # El proceso no pudo crear el hilo: no se anota, o este contexto no
            # se renovaria nunca mas.
            return
        _snapshot_refresh_threads[norm_ctx] = hilo


def session_snapshot_ready(context: Optional[str] = "studio") -> bool:
    """False mientras la primera consulta de la sesion sigue en marcha en su hilo."""
    norm_ctx = _normalize_context(context)
    with _session_cache_lock:
        return norm_ctx in _snapshot_cache or norm_ctx not in _snapshot_refresh_threads


def prefetch_session_snapshot(context: Optional[str] = "studio") -> bool:
    """Empieza la primera consulta de la sesion en un hilo, si todavia no se hizo.

    Es para el arranque de Hiero: el CLI tarda ~0,85 s en contestar. No espera.
    Devuelve session_snapshot_ready().
    """
    norm_ctx = _normalize_context(context)
    with _session_cache_lock:
        known = norm_ctx in _snapshot_cache
    if not known:
        _refresh_session_snapshot_async(norm_ctx)
    return session_snapshot_ready(norm_ctx)


def get_session_snapshot(
    context: Optional[str] = "studio",
    wait_on_error: bool = False,
    refresh: bool = False,
) -> ShotSyncSessionInfo:
    """Lo ultimo que se supo de la sesion de ShotSync, sin frenar la interfaz.

    Es la forma de leer la sesion desde el hilo de la interfaz cuando NO se va
    a escribir nada: las rutas de las bases locales, el login de quien esta
    sentado, el chequeo previo de un Pull. Con `get_session_info()` cada pedido
    que caia despues de vencer su cache de 30 s esperaba al CLI: ~0,8 s de
    interfaz frenada (medido: 0,87 s de los 1,86 s de un Pull), y hasta 8 s si
    ShotSync no contestaba. Aca solo la PRIMERA consulta espera. Las siguientes
    devuelven lo ultimo que se supo y, pasados `_SNAPSHOT_FRESH_SEC`, piden la
    renovacion en un hilo aparte.

    Si el CLI nunca pudo contestar, levanta `ShotSyncCliError`. Mientras siga
    asi se reintenta cada `_SESSION_ERROR_TTL_SEC`: en un hilo aparte, o en
    espera con `wait_on_error=True` (el chequeo de un Pull, donde la persona
    acaba de arreglar ShotSync y vuelve a apretar el boton).

    `refresh=True` es para quien ya vio que lo guardado no le sirve (la base
    no esta donde decia la sesion): pregunta de nuevo en espera y salteando
    la cache de 30 s, salvo que se haya preguntado hace menos de
    `_SESSION_ERROR_TTL_SEC`. Sin esto, un dato viejo se podia devolver una
    vez mas despues de cualquier rato sin consultas.

    Lo que SI se escribe en ShotSync -Push, notas, uploads- necesita la sesion
    y la aprobacion del equipo de este momento: eso se sigue pidiendo con
    `get_session_info(force_refresh=True)`.
    """
    norm_ctx = _normalize_context(context)
    with _session_cache_lock:
        entry = _snapshot_cache.get(norm_ctx)
        en_curso = _snapshot_refresh_threads.get(norm_ctx)
    if entry is None and en_curso is not None:
        # La primera consulta ya esta en marcha: se espera esa, no se lanza otra.
        en_curso.join()
        with _session_cache_lock:
            entry = _snapshot_cache.get(norm_ctx)
    if entry is None:
        entry = _query_session_snapshot(norm_ctx)
    else:
        age = time.monotonic() - entry[0]
        if refresh:
            if age >= _SESSION_ERROR_TTL_SEC:
                entry = _query_session_snapshot(norm_ctx, force=True)
        elif entry[1] is None:
            if age >= _SESSION_ERROR_TTL_SEC:
                if wait_on_error:
                    entry = _query_session_snapshot(norm_ctx)
                else:
                    _refresh_session_snapshot_async(norm_ctx)
        elif age >= _SNAPSHOT_FRESH_SEC:
            _refresh_session_snapshot_async(norm_ctx)
    if entry[1] is None:
        raise entry[2] or ShotSyncCliError(
            "ShotSync CLI no informo la sesion.", action="session_info"
        )
    return entry[1]


def get_session_paths(context: Optional[str] = "studio") -> Dict[str, str]:
    """Rutas de las bases locales de ShotSync: db_path, stats_db_path, playlists_db_path y cache_dir.

    Salen de `get_session_snapshot()`, asi que pedirlas no frena la interfaz:
    resolver la ruta de una base se hace en cada click (colores de proyecto,
    usuarios, vendors, Pull, Shot Info). Si el CLI nunca pudo contestar,
    levanta `ShotSyncCliError` y quien llama usa su ruta por defecto.
    """
    return _paths_from_info(get_session_snapshot(context))


def run_command(
    action: str,
    payload: Optional[Dict[str, Any]] = None,
    context: Optional[str] = "studio",
    idempotency_key: Optional[str] = None,
    timeout_ms: int = 30000,
    exe_path: Optional[str] = None,
    run_fn: Optional[Callable[..., Any]] = None,
    raise_on_error: bool = True,
    grace_sec: float = 5.0,
) -> ShotSyncCommandResult:
    """Ejecuta `ShotSync.exe --cmd <action>` con payload JSON y parseo tipado.

    `grace_sec` es lo que se le deja, pasado `timeout_ms`, para contestar solo
    antes de cortarlo.
    """
    action_name = str(action or "").strip()
    if not action_name:
        raise ShotSyncCliError("Se requiere el nombre de accion para --cmd.", error_code="invalid")

    norm_ctx = _normalize_context(context)
    if action_name not in _READ_ONLY_ACTIONS:
        _check_can_write(norm_ctx, action_name, exe_path, run_fn)
    payload_obj = dict(payload) if payload is not None else {}
    payload_str = json.dumps(payload_obj, ensure_ascii=False)

    args = [
        "--cmd",
        action_name,
        "--context",
        norm_ctx,
        "--timeout-ms",
        str(int(timeout_ms)),
    ]
    if idempotency_key:
        args.extend(["--idempotency-key", str(idempotency_key)])

    temp_payload_path = None
    try:
        if len(payload_str) > _CMDLINE_PAYLOAD_LIMIT:
            fd, temp_payload_path = tempfile.mkstemp(prefix="LGA_ShotSyncCmd_", suffix=".json")
            os.close(fd)
            with open(temp_payload_path, "w", encoding="utf-8", newline="\n") as handle:
                handle.write(payload_str)
            args.extend(["--payload", temp_payload_path])
        else:
            args.extend(["--payload-json", payload_str])

        returncode, raw = _run_shotsync_process(
            args,
            timeout_sec=max(5.0, float(timeout_ms) / 1000.0 + float(grace_sec)),
            exe_path=exe_path,
            run_fn=run_fn,
            action=action_name,
            context=norm_ctx,
        )
    finally:
        if temp_payload_path and os.path.exists(temp_payload_path):
            try:
                os.remove(temp_payload_path)
            except OSError:
                pass

    result = ShotSyncCommandResult.from_dict(raw, default_action=action_name)
    if (not result.ok or returncode != 0) and raise_on_error:
        raise ShotSyncCliError(
            _format_cli_error_message(raw, action=action_name),
            action=action_name,
            http_status=result.http_status,
            error_code=result.error_code or ("cli_error" if returncode else ""),
            details=result.details,
            raw=raw,
        )
    return result


def sync_local_db(
    context: Optional[str] = "studio",
    timeout_ms: int = 60000,
    exe_path: Optional[str] = None,
    run_fn: Optional[Callable[..., Any]] = None,
) -> Dict[str, Any]:
    """Pone al dia las bases locales de ShotSync sin abrir la app (`sync.run`).

    Devuelve `last_sync` (UTC) y `no_changes`. Tarda segundos: no se llama desde
    el hilo de la interfaz. Existe desde ShotSync 1.11; una anterior contesta
    `unknown_command`. Nunca se corta antes de `timeout_ms` + 60 s: es lo que
    puede tardar en cerrar las bases si el tiempo se le acaba a mitad de camino.
    """
    result = run_command(
        "sync.run",
        {},
        context=context,
        timeout_ms=timeout_ms,
        exe_path=exe_path,
        run_fn=run_fn,
        grace_sec=60.0,
    )
    return dict(result.data or {})


def upload_file(
    file_path: str,
    upload_kind: str,
    payload: Optional[Dict[str, Any]] = None,
    context: Optional[str] = "studio",
    timeout_ms: int = 60000,
    exe_path: Optional[str] = None,
    run_fn: Optional[Callable[..., Any]] = None,
    raise_on_error: bool = True,
) -> Dict[str, Any]:
    """Ejecuta `ShotSync.exe --upload-file <path> --upload-kind ... --payload-json ...`."""
    kind = str(upload_kind or "").strip().lower()
    if kind not in VALID_UPLOAD_KINDS:
        raise ShotSyncCliError(
            f"upload_kind invalido '{upload_kind}'. Esperado: {', '.join(VALID_UPLOAD_KINDS)}.",
            action=f"upload:{kind}",
            error_code="invalid",
        )
    if not file_path or not os.path.isfile(file_path):
        raise ShotSyncCliError(
            f"No existe el archivo a subir: {file_path}",
            action=f"upload:{kind}",
            error_code="invalid_file",
        )

    norm_ctx = _normalize_context(context)
    _check_can_write(norm_ctx, f"upload:{kind}", exe_path, run_fn)
    payload_obj = dict(payload) if payload is not None else {}
    if kind in ("thumb", "slate_frame") and "kind" not in payload_obj:
        payload_obj["kind"] = kind
    payload_str = json.dumps(payload_obj, ensure_ascii=False)

    args = [
        "--upload-file",
        str(file_path),
        "--upload-kind",
        kind,
        "--payload-json",
        payload_str,
        "--context",
        norm_ctx,
    ]
    returncode, raw = _run_shotsync_process(
        args,
        timeout_sec=max(10.0, float(timeout_ms) / 1000.0 + 5.0),
        exe_path=exe_path,
        run_fn=run_fn,
        action=f"upload:{kind}",
        context=norm_ctx,
    )
    if (not bool(raw.get("ok")) or returncode != 0) and raise_on_error:
        raise ShotSyncCliError(
            _format_cli_error_message(raw, action=f"upload:{kind}"),
            action=f"upload:{kind}",
            http_status=int(raw.get("http_status") or 0),
            error_code=str(raw.get("error_code") or "upload_failed"),
            details=raw.get("details"),
            raw=raw,
        )
    return raw


def download_media(
    url_or_path: str,
    out_path: str,
    context: Optional[str] = "studio",
    timeout_ms: int = 60000,
    exe_path: Optional[str] = None,
    run_fn: Optional[Callable[..., Any]] = None,
    raise_on_error: bool = True,
) -> Dict[str, Any]:
    """Ejecuta `ShotSync.exe --download-media <url_or_path> --out <out_path>`."""
    target = str(url_or_path or "").strip()
    dest = str(out_path or "").strip()
    if not target or not dest:
        raise ShotSyncCliError(
            "--download-media requiere url/ruta y destino --out.",
            action="download_media",
            error_code="invalid",
        )

    out_dir = os.path.dirname(os.path.abspath(dest))
    if out_dir:
        os.makedirs(out_dir, exist_ok=True)

    norm_ctx = _normalize_context(context)
    args = [
        "--download-media",
        target,
        "--out",
        dest,
        "--context",
        norm_ctx,
    ]
    returncode, raw = _run_shotsync_process(
        args,
        timeout_sec=max(10.0, float(timeout_ms) / 1000.0 + 5.0),
        exe_path=exe_path,
        run_fn=run_fn,
        action="download_media",
        context=norm_ctx,
    )
    if (not bool(raw.get("ok")) or returncode != 0) and raise_on_error:
        raise ShotSyncCliError(
            _format_cli_error_message(raw, action="download_media"),
            action="download_media",
            http_status=int(raw.get("http_status") or 0),
            error_code=str(raw.get("error_code") or "download_failed"),
            details=raw.get("details"),
            raw=raw,
        )
    return raw


# ---------------------------------------------------------------------------
# Helpers de alto nivel sobre comandos de ShotSync (cero shotgun_api3)
# ---------------------------------------------------------------------------

def get_shotreview_base_url(
    context: Optional[str] = "studio",
    session_info: Optional[ShotSyncSessionInfo] = None,
) -> str:
    """Devuelve la URL base de ShotReview para abrir shots/tasks en el navegador."""
    info = session_info
    if info is None:
        try:
            info = get_session_info(context=context)
        except ShotSyncCliError:
            info = None
    url = (info.backend_url if info else "") or DEFAULT_SHOTREVIEW_URL
    url = str(url).strip().rstrip("/")
    if not (url.startswith("http://") or url.startswith("https://")):
        return DEFAULT_SHOTREVIEW_URL
    return url


def build_shotreview_url(
    entity_type: str,
    entity_id: int,
    context: Optional[str] = "studio",
    session_info: Optional[ShotSyncSessionInfo] = None,
) -> str:
    """Link a la web para un shot o una task.

    Lleva el lado porque cada uno numera por su cuenta: sin `site`, la web abre
    el ultimo usado y ese id puede ser otro shot. Es la forma que arma la web.
    """
    site = _normalize_context(context)
    base = get_shotreview_base_url(context=context, session_info=session_info)
    kind = str(entity_type or "").strip().lower()
    if kind == "task":
        return f"{base}/tasks/{int(entity_id)}?site={site}"
    if kind == "shot":
        return f"{base}/shots/{int(entity_id)}?site={site}"
    raise ValueError(f"Tipo de entidad no soportado para URL ShotReview: {entity_type}")


def list_projects(
    project_ids: Optional[Iterable[int]] = None,
    context: Optional[str] = "studio",
) -> List[Dict[str, Any]]:
    payload: Dict[str, Any] = {}
    if project_ids is not None:
        payload["project_ids"] = [int(pid) for pid in project_ids]
    res = run_command("project.list", payload=payload, context=context)
    projects = res.data.get("projects")
    return list(projects) if isinstance(projects, list) else []


def resolve_project(
    project_name: str,
    context: Optional[str] = "studio",
) -> Optional[Dict[str, Any]]:
    """Busca un proyecto en ShotSync por nombre o code (case-insensitive)."""
    needle = str(project_name or "").strip().lower()
    if not needle:
        return None
    projects = list_projects(context=context)
    for proj in projects:
        if str(proj.get("name") or "").strip().lower() == needle:
            return proj
    for proj in projects:
        if str(proj.get("code") or "").strip().lower() == needle:
            return proj
    return None


def inspect_project(project_id: int, context: Optional[str] = "studio") -> Dict[str, Any]:
    """Obtiene el snapshot estructural de un proyecto (`project.inspect`)."""
    res = run_command("project.inspect", {"project_id": int(project_id)}, context=context)
    return dict(res.data or {})


def list_people(context: Optional[str] = "studio") -> Dict[str, Any]:
    """Obtiene directorio de personas, vendors y proyectos (`people.list`)."""
    res = run_command("people.list", {}, context=context)
    return dict(res.data or {})


def priority_from_shotsync_value(value: Any) -> Optional[str]:
    """Mapea el campo numerico/string de ShotReview al token HieroTools (`'high'` o `None`)."""
    if str(value).strip().lower() in ("1", "high"):
        return "high"
    return None


def priority_to_shotsync_value(value: Any) -> int:
    """Mapea `'high'`/True/1 -> 1, `'normal'`/None/0 -> 0."""
    if isinstance(value, bool):
        return 1 if value else 0
    if str(value or "").strip().lower() in ("1", "high", "true"):
        return 1
    return 0


def _person_dict(person_row: Optional[Dict[str, Any]], person_id: int) -> Dict[str, Any]:
    if not person_row:
        return {"type": "HumanUser", "id": int(person_id), "name": ""}
    return {
        "type": "HumanUser",
        "id": int(person_row.get("id") or person_id),
        "name": str(person_row.get("name") or ""),
        "login": str(person_row.get("login") or ""),
        "email": str(person_row.get("email") or ""),
        "short_name": str(person_row.get("short_name") or ""),
        "vendor_id": person_row.get("vendor_id"),
    }


def normalize_task_record(
    task_row: Dict[str, Any],
    people_by_id: Optional[Dict[int, Dict[str, Any]]] = None,
    task_people_rows: Optional[List[Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Normaliza una fila `tasks` + `task_people` de ShotSync al shape ShotGrid/HieroTools."""
    tid = int(task_row["id"])
    pmap = people_by_id or {}
    assignees: List[Dict[str, Any]] = []
    reviewers: List[Dict[str, Any]] = []
    watchers: List[Dict[str, Any]] = []

    if task_people_rows is not None:
        for tp in task_people_rows:
            if int(tp.get("task_id") or 0) != tid:
                continue
            pid = int(tp.get("person_id") or 0)
            if pid <= 0:
                continue
            role = str(tp.get("relation") or tp.get("role") or "").strip().lower()
            entry = _person_dict(pmap.get(pid), pid)
            if role == "responsible":
                assignees.append(entry)
            elif role == "reviewer":
                reviewers.append(entry)
            elif role == "watcher":
                watchers.append(entry)
    else:
        for pid in task_row.get("responsible_ids") or []:
            assignees.append(_person_dict(pmap.get(int(pid)), int(pid)))
        for pid in task_row.get("reviewer_ids") or []:
            reviewers.append(_person_dict(pmap.get(int(pid)), int(pid)))
        for pid in task_row.get("watcher_ids") or []:
            watchers.append(_person_dict(pmap.get(int(pid)), int(pid)))

    raw_est_mins = task_row.get("est_mins")
    sg_estdias = None
    if raw_est_mins is not None:
        try:
            est_mins_val = float(raw_est_mins)
            if est_mins_val > 0:
                sg_estdias = round(est_mins_val / 480.0, 3)
        except (TypeError, ValueError):
            sg_estdias = None
    if sg_estdias is None and task_row.get("sg_estdias") is not None:
        sg_estdias = task_row.get("sg_estdias")

    return {
        "type": "Task",
        "id": tid,
        "shot_id": task_row.get("shot_id"),
        "project_id": task_row.get("project_id"),
        "content": str(task_row.get("content") or ""),
        "step_code": str(task_row.get("step_code") or ""),
        "sg_status_list": str(task_row.get("status") or ""),
        "status": str(task_row.get("status") or ""),
        "est_in_mins": raw_est_mins,
        "est_mins": raw_est_mins,
        "sg_estdias": sg_estdias,
        "start_date": task_row.get("start_date"),
        "due_date": task_row.get("due_date"),
        "description": str(task_row.get("description") or ""),
        "sg_description": str(task_row.get("description") or ""),
        "sg_entrega": str(task_row.get("delivery_name") or ""),
        "sg_notas_de_entrega": str(task_row.get("delivery_notes") or ""),
        "sg_keyshot": str(task_row.get("keyshot") or ""),
        "sg_comentarios_de_coord": str(task_row.get("coord_notes") or ""),
        "assigned_vendor_id": task_row.get("assigned_vendor_id"),
        "task_assignees": assignees,
        "task_reviewers": reviewers,
        "addressings_cc": watchers,
    }


def normalize_shot_record(
    shot_row: Dict[str, Any],
    project: Optional[Dict[str, Any]] = None,
    sequences_by_id: Optional[Dict[int, Dict[str, Any]]] = None,
) -> Dict[str, Any]:
    """Normaliza una fila `shots` de ShotSync al shape ShotGrid/HieroTools."""
    sid = int(shot_row["id"])
    seq_id = shot_row.get("sequence_id")
    seq_info = None
    if seq_id and sequences_by_id and int(seq_id) in sequences_by_id:
        seq_row = sequences_by_id[int(seq_id)]
        seq_info = {"type": "Sequence", "id": int(seq_row["id"]), "name": str(seq_row.get("code") or "")}
    proj_info = None
    if project:
        proj_info = {"type": "Project", "id": int(project["id"]), "name": str(project.get("name") or "")}

    return {
        "type": "Shot",
        "id": sid,
        "code": str(shot_row.get("code") or ""),
        "description": str(shot_row.get("description") or ""),
        "sg_status_list": str(shot_row.get("status") or ""),
        "status": str(shot_row.get("status") or ""),
        "sg_prioridad": priority_from_shotsync_value(shot_row.get("priority")),
        "priority": shot_row.get("priority"),
        "vendor_id": shot_row.get("vendor_id"),
        "sg_sequence": seq_info,
        "project": proj_info,
        "thumb_key": shot_row.get("thumb_key"),
        "slate_frame_key": shot_row.get("slate_frame_key"),
        "image": shot_row.get("thumb_url") or shot_row.get("thumb_key"),
        "thumb_url": shot_row.get("thumb_url"),
        "slate_frame_url": shot_row.get("slate_frame_url"),
    }


def find_shot_and_tasks(
    project_name: str,
    shot_code: str,
    context: Optional[str] = "studio",
) -> Tuple[Optional[Dict[str, Any]], Optional[Dict[str, Any]], List[Dict[str, Any]], Dict[str, Any]]:
    """Busca un shot y sus tasks usando `project.list` + `project.inspect`."""
    project = resolve_project(project_name, context=context)
    if not project:
        return None, None, [], {}

    inspect_data = inspect_project(int(project["id"]), context=context)
    sequences = inspect_data.get("sequences") or []
    shots = inspect_data.get("shots") or []
    tasks = inspect_data.get("tasks") or []
    task_people = inspect_data.get("task_people") or []
    people = inspect_data.get("people") or []

    seq_by_id = {int(sq["id"]): sq for sq in sequences if sq.get("id") is not None}
    people_by_id = {int(p["id"]): p for p in people if p.get("id") is not None}

    target_code = str(shot_code or "").strip().lower()
    matched_shot_row = None
    for s in shots:
        if str(s.get("code") or "").strip().lower() == target_code:
            matched_shot_row = s
            break
    if not matched_shot_row:
        return project, None, [], inspect_data

    shot_id = int(matched_shot_row["id"])
    shot_norm = normalize_shot_record(matched_shot_row, project=project, sequences_by_id=seq_by_id)
    tasks_norm = [
        normalize_task_record(t, people_by_id=people_by_id, task_people_rows=task_people)
        for t in tasks
        if int(t.get("shot_id") or 0) == shot_id
    ]
    return project, shot_norm, tasks_norm, inspect_data


def list_versions_for_task(task_id: int, context: Optional[str] = "studio") -> List[Dict[str, Any]]:
    """Lista las versiones asociadas a una task en ShotSync."""
    res = run_command("version.list_for_task", {"task_id": int(task_id)}, context=context)
    versions = res.data.get("versions")
    return list(versions) if isinstance(versions, list) else []
