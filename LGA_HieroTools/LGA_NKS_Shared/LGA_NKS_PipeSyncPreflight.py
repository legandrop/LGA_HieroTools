"""
____________________________________________________________________

  LGA_NKS_PipeSyncPreflight v1.04 | Lega

  Preflight checks para integración HieroTools <-> PipeSync / ShotSync.
  Centraliza validaciones visibles para Pull/Push y utilidades de identidad
  del usuario en el perfil normal de PipeSync.

  v1.04: En client, el ejecutable es el de la base que se lee.
  v1.03: En client valida la ShotSync client y la misma base con la que se
         eligio la app del proyecto.
  v1.02: El chequeo de un Pull en ShotSync usa get_session_snapshot(): ya no
         espera ~0,9 s al CLI cada vez que vencia la cache de 30 s (medido:
         0,87 s de los 1,86 s de un Pull). El de un Push sigue consultando la
         sesion en el momento, porque escribe. Si la base no esta donde
         decia la sesion guardada, el Pull vuelve a preguntar antes de dar
         el error.
  v1.01: _build_shotsync_state() reutiliza session_info.db_path /
         stats_db_path con fallback directo a get_shotsync_default_cache_dir(),
         evitando re-ejecutar --session-info si falla la primera consulta.
  v1.00: Version inicial.
____________________________________________________________________
"""

import os
import sys
from pathlib import Path

from LGA_NKS_ContextProfile import (
    MODE_CLIENT,
    get_backend_mode,
    get_context_mode,
    get_secure_config_path,
    get_shotsync_default_cache_dir,
    is_shotsync_backend,
)
from LGA_NKS_PipeSyncPaths import get_pipesync_db_path
from LGA_NKS_ShotSyncCli import CLIENT_NEEDS_UPDATE_TEXT
from SecureConfig_Reader import get_flow_credentials
from SecureConfig_Reader import get_flow_login_for_profile


def _build_pipesync_state(require_flow_credentials=False):
    context_mode = get_context_mode()
    config_path = Path(get_secure_config_path())
    db_path = Path(get_pipesync_db_path("pipesync.db"))

    has_config = config_path.exists()
    has_db = db_path.exists()

    has_flow_credentials = True
    missing_flow_fields = []
    if require_flow_credentials:
        sg_url, sg_login, sg_password = get_flow_credentials()
        if not sg_url:
            missing_flow_fields.append("Flow.Url")
        if not sg_login:
            missing_flow_fields.append("Flow.Login")
        if not sg_password:
            missing_flow_fields.append("Flow.Password")
        has_flow_credentials = len(missing_flow_fields) == 0

    return {
        "mode": context_mode,
        "backend": "pipesync",
        "config_path": str(config_path),
        "db_path": str(db_path),
        "has_config": has_config,
        "has_db": has_db,
        "has_flow_credentials": has_flow_credentials,
        "missing_flow_fields": missing_flow_fields,
    }


def _build_shotsync_state(require_remote_session=False):
    try:
        from LGA_NKS_Shared.LGA_NKS_ShotSyncCli import (
            ShotSyncCliError,
            client_needs_update,
            find_shotsync_for_data,
            get_session_info,
            get_session_snapshot,
        )
    except ImportError:
        from LGA_NKS_ShotSyncCli import (
            ShotSyncCliError,
            client_needs_update,
            find_shotsync_for_data,
            get_session_info,
            get_session_snapshot,
        )

    context_mode = get_context_mode()
    is_client = context_mode == MODE_CLIENT
    exe_path = find_shotsync_for_data(context=context_mode)
    session_info = None
    session_error = ""
    if exe_path:
        try:
            if require_remote_session:
                # Push: se escribe en ShotSync, hace falta la sesion de ahora.
                session_info = get_session_info(context=context_mode, force_refresh=True)
            else:
                # Pull: solo lee la base local. Alcanza con lo ultimo que se supo
                # de la sesion, que no hace esperar a la interfaz por el CLI.
                session_info = get_session_snapshot(context=context_mode, wait_on_error=True)
        except ShotSyncCliError as exc:
            session_error = str(exc)

    def _default_shotsync_db(filename):
        default_dir = get_shotsync_default_cache_dir()
        primary = default_dir / filename
        if sys.platform == "win32" and not primary.exists():
            local_app_data = str(os.getenv("LOCALAPPDATA") or "").strip()
            if local_app_data:
                alt = Path(local_app_data) / "LGA" / "ShotSync" / "cache" / filename
                if alt.exists():
                    return alt
        return primary

    def _db_paths(info):
        if is_client:
            # La misma base con la que se eligio la app del proyecto.
            return (
                Path(get_pipesync_db_path("pipesync.db")),
                Path(get_pipesync_db_path("pipesync_stats.db")),
            )
        if info is None:
            return _default_shotsync_db("pipesync.db"), _default_shotsync_db("pipesync_stats.db")
        if info.db_path:
            db = Path(info.db_path)
        elif info.cache_dir:
            db = Path(info.cache_dir) / "pipesync.db"
        else:
            db = Path(get_pipesync_db_path("pipesync.db"))

        if info.stats_db_path:
            stats = Path(info.stats_db_path)
        elif info.cache_dir:
            stats = Path(info.cache_dir) / "pipesync_stats.db"
        elif info.db_path:
            stats = Path(info.db_path).parent / "pipesync_stats.db"
        else:
            stats = Path(get_pipesync_db_path("pipesync_stats.db"))
        return db, stats

    db_path, stats_db_path = _db_paths(session_info)
    has_db = db_path.exists()
    if not has_db and session_info is not None and not require_remote_session and not is_client:
        # Pull, y la base no esta donde decia lo ultimo que se supo de la
        # sesion. Puede ser un dato viejo (ShotSync cambio de carpeta): se
        # pregunta de nuevo, esperando, antes de dar el error.
        try:
            session_info = get_session_snapshot(
                context=context_mode, wait_on_error=True, refresh=True
            )
            db_path, stats_db_path = _db_paths(session_info)
            has_db = db_path.exists()
        except ShotSyncCliError as exc:
            session_error = str(exc)

    return {
        "mode": context_mode,
        "backend": "shotsync",
        "exe_path": exe_path or "",
        "has_binary": bool(exe_path),
        "needs_update": not exe_path and client_needs_update(context_mode),
        "has_session": bool(session_info and session_info.has_session),
        "device_approved": bool(session_info and session_info.device_approved),
        "device_pending": bool(session_info and session_info.device_pending),
        "session_email": (session_info.email or session_info.login) if session_info else "",
        "session_error": session_error,
        "db_path": str(db_path),
        "stats_db_path": str(stats_db_path),
        "has_db": has_db,
        "require_remote_session": bool(require_remote_session),
    }


def _build_state(require_flow_credentials=False):
    if is_shotsync_backend():
        return _build_shotsync_state(require_remote_session=require_flow_credentials)
    return _build_pipesync_state(require_flow_credentials=require_flow_credentials)


def _build_shotsync_error_text(action_name, state, require_remote_session=False):
    missing = []
    if state.get("needs_update"):
        return CLIENT_NEEDS_UPDATE_TEXT
    if not state.get("has_binary"):
        missing.append("- No se encontró el ejecutable de ShotSync (ShotSync.exe / SHOTSYNC_EXE).")
    elif state.get("session_error"):
        missing.append(f"- Error consultando sesión de ShotSync:\n  {state['session_error']}")
    elif require_remote_session:
        if not state.get("has_session"):
            missing.append("- No hay sesión activa en ShotSync. Iniciá sesión en ShotSync.")
        elif not state.get("device_approved"):
            if state.get("device_pending"):
                missing.append("- Este equipo está pendiente de aprobación en ShotReview.")
            else:
                missing.append("- Este equipo no está aprobado en ShotReview.")

    if not require_remote_session and not state.get("has_db"):
        missing.append(f"- pipesync.db de ShotSync no encontrada:\n  {state['db_path']}")

    if not missing:
        return ""

    lines = [
        f"No se puede ejecutar {action_name} en modo ShotSync ('{state['mode']}').",
        "",
        "Faltan los siguientes prerequisitos de ShotSync:",
        *missing,
        "",
        "Abrí ShotSync, verificá tu sesión/dispositivo y sincronizá para generar la cache local.",
    ]
    return "\n".join(lines)


def _build_error_text(action_name, state, require_flow_credentials=False):
    if state.get("backend") == "shotsync":
        return _build_shotsync_error_text(
            action_name, state, require_remote_session=require_flow_credentials
        )

    missing = []
    if not state["has_config"]:
        missing.append(f"- config.secure no encontrado:\n  {state['config_path']}")
    if not state["has_db"]:
        missing.append(f"- pipesync.db no encontrado:\n  {state['db_path']}")
    if require_flow_credentials and not state["has_flow_credentials"]:
        missing_fields = ", ".join(state["missing_flow_fields"])
        missing.append(
            "- Credenciales de Flow incompletas en config.secure:\n"
            f"  faltan: {missing_fields}"
        )

    if not missing:
        return ""

    lines = [
        f"No se puede ejecutar {action_name} en modo '{state['mode']}'.",
        "",
        "Faltan los siguientes prerequisitos de PipeSync:",
        *missing,
        "",
        "Abrí PipeSync, configurá Flow y sincronizá para generar cache/DB local.",
    ]
    return "\n".join(lines)


def validate_pull_preflight():
    state = _build_state(require_flow_credentials=False)
    action_label = "ShotSync Pull" if state.get("backend") == "shotsync" else "Flow Pull"
    message = _build_error_text(action_label, state, require_flow_credentials=False)
    return message == "", message, state


def validate_push_preflight():
    state = _build_state(require_flow_credentials=True)
    action_label = "ShotSync Push" if state.get("backend") == "shotsync" else "Flow Push"
    message = _build_error_text(action_label, state, require_flow_credentials=True)
    return message == "", message, state


def get_normal_pipesync_flow_login():
    """
    Devuelve Flow.Login del perfil normal (%APPDATA%/LGA/PipeSync/config.secure).
    Independiente del contexto activo de HieroTools.
    """
    return get_flow_login_for_profile("PipeSync")

