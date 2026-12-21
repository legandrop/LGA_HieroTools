"""
____________________________________________________________________

  LGA_NKS_ContextProfile v1.02 | Lega

  Resolver de contexto Studio/Client para LGA_HieroTools: decide qué perfil
  de PipeSync se usa al resolver config.secure y bases locales.

  El modo es STUDIO salvo que algo diga lo contrario. Una instalación de
  estudio no lleva ningún archivo de contexto: que no haya nada ES studio.
  Se mira, en este orden:

    1. LGA_HIEROTOOLS_CONTEXT_INI, si la variable apunta a un archivo.
    2. El INI suelto junto a LGA_HieroTools_Startup.py. No lo instala nadie:
       lo escribe el switch Studio/Client del Projects Panel, que existe
       para un solo usuario. Es el cambio local, y por eso gana.
    3. El INI de ADENTRO de la carpeta del pack. Es la marca del build: solo
       viaja en el paquete client, donde lo pone el generador de release.
    4. Nada de lo anterior: studio.

  v1.02: get_context_mode() recorre todos los INI candidatos hasta encontrar
         [Context] mode (un INI suelto solo con [Backend] nunca pisa la marca
         del build); write_backend_mode() usa escritura atomica con LF y
         bloquea crear un INI suelto sin [Context] en modo client.
  v1.01: La marca del build pasa a vivir adentro de la carpeta del pack.
         Antes el INI se instalaba suelto en Python/Startup en las dos
         variantes, y era un tercer item visible que el usuario no necesita
         conocer. get_override_ini_path() da la ruta donde escribe el switch,
         para que nunca caiga sobre la marca del build.
  v1.00: La cache client de Windows se resuelve en la instalación hermana
         `PipeSync_Client/cacheClient`.
____________________________________________________________________
"""

import configparser
import os
import sys
import tempfile
from pathlib import Path

MODE_STUDIO = "studio"
MODE_CLIENT = "client"

BACKEND_PIPESYNC = "pipesync"
BACKEND_SHOTSYNC = "shotsync"
ENV_BACKEND = "LGA_HIEROTOOLS_BACKEND"
INI_BACKEND_SECTION = "Backend"
INI_BACKEND_KEY = "provider"

ENV_CONTEXT_INI = "LGA_HIEROTOOLS_CONTEXT_INI"
CONTEXT_FILE_NAME = "LGA_HieroTools_context.ini"
# "context.ini" es un nombre historico del INI suelto; se sigue leyendo.
DEFAULT_CONTEXT_FILES = (CONTEXT_FILE_NAME, "context.ini")


def _normalize_mode(raw_mode):
    mode = (raw_mode or "").strip().lower()
    return MODE_CLIENT if mode == MODE_CLIENT else MODE_STUDIO


def normalize_backend_mode(raw_backend):
    backend = (raw_backend or "").strip().lower()
    return BACKEND_SHOTSYNC if backend == BACKEND_SHOTSYNC else BACKEND_PIPESYNC


def get_backend_label(backend=None):
    resolved = (
        normalize_backend_mode(backend) if backend is not None else get_backend_mode()
    )
    return "ShotSync" if resolved == BACKEND_SHOTSYNC else "PipeSync"


def _startup_root():
    # .../Startup/LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_ContextProfile.py
    # -> .../Startup
    return Path(__file__).resolve().parents[2]


def _pack_root():
    # .../Startup/LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_ContextProfile.py
    # -> .../Startup/LGA_HieroTools
    return Path(__file__).resolve().parents[1]


def get_override_ini_path():
    """
    Ruta del INI donde se guarda un cambio LOCAL de contexto.

    Es la que usa el switch del Projects Panel. Nunca es la marca del build:
    escribir ahi modificaria un archivo del pack, que se pierde en la proxima
    instalacion y dejaria al build mintiendo sobre su propia variante.
    """
    env_path = (os.getenv(ENV_CONTEXT_INI) or "").strip()
    if env_path:
        return Path(env_path)
    return _startup_root() / CONTEXT_FILE_NAME


def _candidate_context_paths():
    env_path = (os.getenv(ENV_CONTEXT_INI) or "").strip()
    if env_path:
        yield Path(env_path)

    # Cambio local: el INI suelto que escribe el switch.
    startup_root = _startup_root()
    for file_name in DEFAULT_CONTEXT_FILES:
        yield startup_root / file_name

    # Marca del build: solo existe en el paquete client.
    yield _pack_root() / CONTEXT_FILE_NAME


def find_context_ini():
    seen = set()
    for candidate in _candidate_context_paths():
        try:
            candidate = candidate.resolve()
        except Exception:
            continue
        if candidate in seen:
            continue
        seen.add(candidate)
        if candidate.exists() and candidate.is_file():
            return candidate
    return None


def _extract_context_mode_from_parser(parser):
    candidates = [
        parser.get("Context", "mode", fallback=""),
        parser.get("Context", "Mode", fallback=""),
        parser.get("DEFAULT", "mode", fallback=""),
        parser.get("DEFAULT", "Mode", fallback=""),
    ]
    for value in candidates:
        cleaned = str(value or "").strip()
        if cleaned:
            return cleaned
    return ""


def get_context_mode():
    seen = set()
    for candidate in _candidate_context_paths():
        try:
            ini_path = candidate.resolve()
        except Exception:
            continue
        if ini_path in seen:
            continue
        seen.add(ini_path)
        if not (ini_path.exists() and ini_path.is_file()):
            continue

        parser = configparser.ConfigParser()
        try:
            parser.read(ini_path, encoding="utf-8")
        except Exception:
            continue

        value = _extract_context_mode_from_parser(parser)
        if value:
            return _normalize_mode(value)
    return MODE_STUDIO


def is_client_context():
    return get_context_mode() == MODE_CLIENT


def _has_local_shotsync_db(exists=os.path.isfile):
    """True si existe una cache local de ShotSync Studio instalada en esta estacion."""
    candidates = []
    try:
        candidates.append(get_shotsync_default_cache_dir() / "pipesync.db")
    except Exception:
        pass
    if sys.platform == "win32":
        candidates.append(Path("C:/Portable/LGA/ShotSync/cache/pipesync.db"))
        candidates.append(Path("C:/Portable/LGA_ShotSync/cache/pipesync.db"))
        local_app = (os.getenv("LOCALAPPDATA") or "").strip()
        if local_app:
            candidates.append(
                Path(local_app) / "Programs" / "LGA" / "ShotSync" / "cache" / "pipesync.db"
            )
            candidates.append(
                Path(local_app) / "LGA" / "ShotSync" / "cache" / "pipesync.db"
            )
        try:
            reg_path = get_lga_appdata_root() / "ShotSync.json"
            if exists(str(reg_path)):
                import json

                data = json.loads(reg_path.read_text(encoding="utf-8-sig"))
                exe_raw = str((data or {}).get("executable") or "").strip()
                if exe_raw:
                    exe_parent = Path(exe_raw).parent
                    candidates.append(exe_parent / "cache" / "pipesync.db")
                    candidates.append(exe_parent.parent / "cache" / "pipesync.db")
        except Exception:
            pass
    for cand in candidates:
        try:
            if exists(str(cand)):
                return True
        except Exception:
            continue
    return False


def get_configured_backend_mode():
    """Lee el backend configurado en env/INI sin aplicar el bloqueo de `client`."""
    env_backend = (os.getenv(ENV_BACKEND) or "").strip()
    if env_backend:
        return normalize_backend_mode(env_backend)

    for ini_path in _candidate_context_paths():
        try:
            resolved = ini_path.resolve()
        except Exception:
            continue
        if not (resolved.exists() and resolved.is_file()):
            continue
        parser = configparser.ConfigParser()
        try:
            parser.read(resolved, encoding="utf-8")
        except Exception:
            continue
        candidates = [
            parser.get(INI_BACKEND_SECTION, INI_BACKEND_KEY, fallback=""),
            parser.get(INI_BACKEND_SECTION, "backend", fallback=""),
            parser.get(INI_BACKEND_SECTION, "mode", fallback=""),
            parser.get("Context", "backend", fallback=""),
            parser.get("DEFAULT", "backend", fallback=""),
        ]
        for value in candidates:
            if value:
                return normalize_backend_mode(value)
    if _has_local_shotsync_db():
        return BACKEND_SHOTSYNC
    return BACKEND_PIPESYNC


def get_backend_mode():
    """Devuelve 'pipesync' o 'shotsync'. En contexto `client`, fuerza 'pipesync'."""
    if is_client_context():
        return BACKEND_PIPESYNC
    return get_configured_backend_mode()


def is_shotsync_backend():
    return get_backend_mode() == BACKEND_SHOTSYNC


def write_backend_mode(backend_mode, ini_path=None):
    """Persiste el backend elegido en el INI local preservando la seccion [Context]."""
    normalized = normalize_backend_mode(backend_mode)
    in_client = is_client_context()
    if in_client and normalized == BACKEND_SHOTSYNC:
        raise ValueError("ShotSync is not available in this profile.")

    target_path = Path(ini_path) if ini_path else get_override_ini_path()
    parser = configparser.ConfigParser()
    if target_path.exists():
        try:
            parser.read(str(target_path), encoding="utf-8")
        except Exception:
            pass

    if in_client and not _extract_context_mode_from_parser(parser):
        raise ValueError(
            "Cannot write a backend override INI without an explicit [Context] mode."
        )

    target_path.parent.mkdir(parents=True, exist_ok=True)
    if not parser.has_section(INI_BACKEND_SECTION):
        parser.add_section(INI_BACKEND_SECTION)
    parser.set(
        INI_BACKEND_SECTION,
        INI_BACKEND_KEY,
        "ShotSync" if normalized == BACKEND_SHOTSYNC else "PipeSync",
    )

    fd, tmp_name = tempfile.mkstemp(
        prefix=f".{target_path.stem}.",
        suffix=".tmp",
        dir=str(target_path.parent),
    )
    try:
        with os.fdopen(fd, "w", encoding="utf-8", newline="\n") as ini_file:
            parser.write(ini_file)
            ini_file.flush()
        os.replace(tmp_name, str(target_path))
    except Exception:
        try:
            os.unlink(tmp_name)
        except OSError:
            pass
        raise
    return target_path


def get_pipesync_profile_folder(mode=None, backend=None):
    resolved_mode = _normalize_mode(mode) if mode is not None else get_context_mode()
    if resolved_mode == MODE_CLIENT:
        return "PipeSyncClient"
    resolved_backend = (
        normalize_backend_mode(backend) if backend is not None else get_backend_mode()
    )
    if resolved_backend == BACKEND_SHOTSYNC:
        return "ShotSync"
    return "PipeSync"


def get_lga_appdata_root():
    if sys.platform == "win32":
        app_data = os.getenv("APPDATA") or str(Path.home() / "AppData" / "Roaming")
        return Path(app_data) / "LGA"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Application Support" / "LGA"
    return Path.home() / ".config" / "LGA"


def get_pipesync_config_dir(mode=None, backend=None):
    return get_lga_appdata_root() / get_pipesync_profile_folder(
        mode=mode, backend=backend
    )


def get_secure_config_path(mode=None, backend=None):
    return get_pipesync_config_dir(mode=mode, backend=backend) / "config.secure"


def get_key_path(mode=None, backend=None):
    return get_pipesync_config_dir(mode=mode, backend=backend) / ".key"


def get_shotsync_default_cache_dir():
    """Directorio de cache default de ShotSync Studio segun plataforma."""
    if sys.platform == "win32":
        return get_lga_appdata_root() / "ShotSync" / "cache"
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Caches" / "LGA" / "ShotSync"
    return Path.home() / ".cache" / "LGA" / "ShotSync"


def _default_cache_dir(mode=None, backend=None):
    resolved_mode = _normalize_mode(mode) if mode is not None else get_context_mode()
    resolved_backend = (
        normalize_backend_mode(backend) if backend is not None else get_backend_mode()
    )
    if resolved_mode != MODE_CLIENT and resolved_backend == BACKEND_SHOTSYNC:
        return get_shotsync_default_cache_dir()

    if sys.platform == "win32":
        # Mantenemos compatibilidad con el layout histórico del entorno portable.
        if resolved_mode == MODE_CLIENT:
            return Path("C:/Portable/LGA/PipeSync_Client/cacheClient")
        return Path("C:/Portable/LGA/PipeSync/cache")
    if sys.platform == "darwin":
        if resolved_mode == MODE_CLIENT:
            return Path.home() / "Library" / "Caches" / "LGA" / "PipeSyncClient"
        return Path.home() / "Library" / "Caches" / "LGA" / "PipeSync"
    if resolved_mode == MODE_CLIENT:
        return Path.home() / ".cache" / "LGA" / "PipeSyncClient"
    return Path.home() / ".cache" / "LGA" / "PipeSync"


def get_cache_dir_from_config(config_dict):
    if isinstance(config_dict, dict):
        app_cfg = config_dict.get("App", {})
        if isinstance(app_cfg, dict):
            cache_path = str(app_cfg.get("CachePath") or "").strip()
            if cache_path:
                normalized = cache_path.replace("\\", "/").rstrip("/").lower()
                if is_client_context() and (
                    normalized.endswith("/cacheproject")
                    or normalized.endswith("/cache/project")
                ):
                    return _default_cache_dir()
                return Path(cache_path)
    return _default_cache_dir()


def get_db_path(config_dict=None, filename="pipesync.db"):
    return get_cache_dir_from_config(config_dict) / filename
