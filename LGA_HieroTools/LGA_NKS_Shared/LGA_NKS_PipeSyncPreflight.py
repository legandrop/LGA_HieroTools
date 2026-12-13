"""
Preflight checks para integración HieroTools <-> PipeSync.

Centraliza validaciones visibles para Pull/Push y utilidades de identidad
del usuario en el perfil normal de PipeSync.
"""

from pathlib import Path

from LGA_NKS_ContextProfile import (
    get_backend_mode,
    get_context_mode,
    get_secure_config_path,
    is_shotpipe_backend,
)
from LGA_NKS_PipeSyncPaths import get_pipesync_db_path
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


def _build_shotpipe_state(require_remote_session=False):
    try:
        from LGA_NKS_Shared.LGA_NKS_ShotPipeCli import (
            ShotPipeCliError,
            find_shotpipe_binary,
            get_session_info,
        )
    except ImportError:
        from LGA_NKS_ShotPipeCli import (
            ShotPipeCliError,
            find_shotpipe_binary,
            get_session_info,
        )

    context_mode = get_context_mode()
    exe_path = find_shotpipe_binary()
    session_info = None
    session_error = ""
    if exe_path:
        try:
            session_info = get_session_info(
                context=context_mode,
                force_refresh=bool(require_remote_session),
            )
        except ShotPipeCliError as exc:
            session_error = str(exc)

    db_path = Path(get_pipesync_db_path("pipesync.db"))
    stats_db_path = Path(get_pipesync_db_path("pipesync_stats.db"))
    has_db = db_path.exists()

    return {
        "mode": context_mode,
        "backend": "shotpipe",
        "exe_path": exe_path or "",
        "has_binary": bool(exe_path),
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
    if is_shotpipe_backend():
        return _build_shotpipe_state(require_remote_session=require_flow_credentials)
    return _build_pipesync_state(require_flow_credentials=require_flow_credentials)


def _build_shotpipe_error_text(action_name, state, require_remote_session=False):
    missing = []
    if not state.get("has_binary"):
        missing.append("- No se encontró el ejecutable de ShotPipe (ShotPipe.exe / SHOTPIPE_EXE).")
    elif state.get("session_error"):
        missing.append(f"- Error consultando sesión de ShotPipe:\n  {state['session_error']}")
    elif require_remote_session:
        if not state.get("has_session"):
            missing.append("- No hay sesión activa en ShotPipe. Iniciá sesión en ShotPipe.")
        elif not state.get("device_approved"):
            if state.get("device_pending"):
                missing.append("- Este equipo está pendiente de aprobación en ShotReview.")
            else:
                missing.append("- Este equipo no está aprobado en ShotReview.")

    if not require_remote_session and not state.get("has_db"):
        missing.append(f"- pipesync.db de ShotPipe no encontrada:\n  {state['db_path']}")

    if not missing:
        return ""

    lines = [
        f"No se puede ejecutar {action_name} en modo ShotPipe ('{state['mode']}').",
        "",
        "Faltan los siguientes prerequisitos de ShotPipe:",
        *missing,
        "",
        "Abrí ShotPipe, verificá tu sesión/dispositivo y sincronizá para generar la cache local.",
    ]
    return "\n".join(lines)


def _build_error_text(action_name, state, require_flow_credentials=False):
    if state.get("backend") == "shotpipe":
        return _build_shotpipe_error_text(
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
    action_label = "ShotPipe Pull" if state.get("backend") == "shotpipe" else "Flow Pull"
    message = _build_error_text(action_label, state, require_flow_credentials=False)
    return message == "", message, state


def validate_push_preflight():
    state = _build_state(require_flow_credentials=True)
    action_label = "ShotPipe Push" if state.get("backend") == "shotpipe" else "Flow Push"
    message = _build_error_text(action_label, state, require_flow_credentials=True)
    return message == "", message, state


def get_normal_pipesync_flow_login():
    """
    Devuelve Flow.Login del perfil normal (%APPDATA%/LGA/PipeSync/config.secure).
    Independiente del contexto activo de HieroTools.
    """
    return get_flow_login_for_profile("PipeSync")

