"""
____________________________________________________________________

  LGA_NKS_ContextProfile v1.05 | Lega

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

  v1.05: Sin eleccion a mano, el backend de studio es el que deja
         LGA_NKS_LocalSync: ShotSync, o PipeSync mientras ShotSync no se pueda
         poner al dia. Una PC solo con ShotSync ya no cae en PipeSync, y
         write_backend_mode("") borra la eleccion.
  v1.04: En client el backend no se fuerza mas a PipeSync: lo da el proyecto
         (LGA_NKS_ProjectBackend). Suma el perfil ShotSyncClient.
  v1.03: Consultar el contexto o el backend ya no relee los INI en cada
         llamada: se vuelven a leer solo si el archivo cambio (_read_ini).
         Un Pull de 95 clips preguntaba el backend 867 veces y se le iban
         2,5 s de 3,75 en eso. La ruta del modulo se resuelve una sola vez y
         ShotSync.json se lee solo si ninguna ruta fija tiene la base.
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
import stat
import sys
import tempfile
import time
from pathlib import Path

# Ruta de este modulo, resuelta una sola vez. Resolverla en cada consulta
# costaba ~0,15 ms y se hacia dos veces por lectura del contexto.
_MODULE_PATH = Path(__file__).resolve()

# INI ya leidos: ruta -> ((fecha de modificacion en ns, tamaño), ConfigParser).
_ini_cache = {}
# Un INI recien escrito no se recuerda: se relee en cada consulta hasta que
# lleva este tiempo quieto. La fecha y el tamaño no alcanzan para detectar dos
# escrituras seguidas ("studio" y "client" miden lo mismo, y hay discos que
# guardan la fecha con 2 s de resolucion). Pasado ese tiempo, cualquier
# escritura nueva cambia la fecha y se nota.
_INI_SETTLE_SEC = 3.0

MODE_STUDIO = "studio"
MODE_CLIENT = "client"

BACKEND_PIPESYNC = "pipesync"
BACKEND_SHOTSYNC = "shotsync"
ENV_BACKEND = "LGA_HIEROTOOLS_BACKEND"
INI_BACKEND_SECTION = "Backend"
INI_BACKEND_KEY = "provider"

# Donde LGA_NKS_LocalSync deja lo que decidio, en sys.modules: este modulo y aquel
# se cargan con dos nombres (con y sin el paquete adelante) y son dos copias.
LOCAL_SYNC_STATE = "_lga_nks_local_sync_state"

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
    return _MODULE_PATH.parents[2]


def _pack_root():
    # .../Startup/LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_ContextProfile.py
    # -> .../Startup/LGA_HieroTools
    return _MODULE_PATH.parents[1]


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


def _context_ini_paths():
    """Rutas de los INI candidatos como texto, en orden de prioridad y sin repetir."""
    seen = set()
    for candidate in _candidate_context_paths():
        try:
            path_text = os.path.abspath(str(candidate))
        except Exception:
            continue
        key = os.path.normcase(path_text)
        if key in seen:
            continue
        seen.add(key)
        yield path_text


def _read_ini(path_text):
    """ConfigParser del INI, o None si no existe o no se pudo leer.

    Contexto y backend se consultan cientos de veces por operacion (cada
    resolucion de una base, cada clip de un Pull). Leer y parsear el INI en
    cada una costaba ~0,4 ms por archivo. Aca solo se mira la fecha y el
    tamaño, y se relee cuando cambian. Un archivo recien escrito no se
    recuerda (ver _INI_SETTLE_SEC), asi que un cambio de contexto o de
    backend se ve siempre en la consulta siguiente.
    """
    try:
        info = os.stat(path_text)
    except OSError:
        _ini_cache.pop(path_text, None)
        return None
    if not stat.S_ISREG(info.st_mode):
        return None
    signature = (info.st_mtime_ns, info.st_size)
    cached = _ini_cache.get(path_text)
    if cached is not None and cached[0] == signature:
        return cached[1]

    parser = configparser.ConfigParser()
    try:
        was_read = parser.read(path_text, encoding="utf-8")
    except Exception:
        _ini_cache.pop(path_text, None)
        return None
    if was_read and (time.time() - info.st_mtime) >= _INI_SETTLE_SEC:
        _ini_cache[path_text] = (signature, parser)
    else:
        # Recien escrito, o no se pudo abrir justo ahora: no se recuerda.
        _ini_cache.pop(path_text, None)
    return parser


def get_context_mode():
    for path_text in _context_ini_paths():
        parser = _read_ini(path_text)
        if parser is None:
            continue
        value = _extract_context_mode_from_parser(parser)
        if value:
            return _normalize_mode(value)
    return MODE_STUDIO


def is_client_context():
    return get_context_mode() == MODE_CLIENT


def _any_exists(candidates, exists):
    for cand in candidates:
        try:
            if exists(str(cand)):
                return True
        except Exception:
            continue
    return False


def _shotsync_json_db_candidates(exists):
    """Bases candidatas que salen del `executable` de ShotSync.json (solo Windows)."""
    candidates = []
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
    return candidates


def _fixed_shotsync_db_candidates():
    """Rutas fijas donde puede estar la base local de ShotSync, de a una."""
    try:
        yield get_shotsync_default_cache_dir() / "pipesync.db"
    except Exception:
        pass
    if sys.platform == "win32":
        yield Path("C:/Portable/LGA/ShotSync/cache/pipesync.db")
        yield Path("C:/Portable/LGA_ShotSync/cache/pipesync.db")
        local_app = (os.getenv("LOCALAPPDATA") or "").strip()
        if local_app:
            yield Path(local_app) / "Programs" / "LGA" / "ShotSync" / "cache" / "pipesync.db"
            yield Path(local_app) / "LGA" / "ShotSync" / "cache" / "pipesync.db"


def _has_local_shotsync_db(exists=os.path.isfile):
    """True si existe una cache local de ShotSync Studio instalada en esta estacion.

    Primero las rutas fijas, de a una y cortando en la primera que existe;
    ShotSync.json se lee solo si ninguna tiene la base. El resultado es el
    mismo que mirarlas todas juntas, pero esta funcion corre en cada consulta
    del backend y armar todas las rutas y leer el JSON costaba mas que el resto.
    """
    if _any_exists(_fixed_shotsync_db_candidates(), exists):
        return True
    if sys.platform == "win32":
        return _any_exists(_shotsync_json_db_candidates(exists), exists)
    return False


def _has_local_pipesync_db(exists=os.path.isfile):
    """True si existe la base local de PipeSync Studio en esta estacion."""
    return _any_exists(
        [_default_cache_dir(MODE_STUDIO, BACKEND_PIPESYNC) / "pipesync.db"], exists
    )


def _shotsync_installed():
    """True si ShotSync esta instalada, aunque todavia no haya hecho su primer sync."""
    try:
        try:
            from LGA_NKS_ShotSyncCli import find_shotsync_binary
        except ImportError:
            from LGA_NKS_Shared.LGA_NKS_ShotSyncCli import find_shotsync_binary
    except ImportError:
        return False
    return find_shotsync_binary() is not None


def _read_chosen_backend():
    """El backend escrito en env/INI, o "" si no hay ninguno."""
    env_backend = (os.getenv(ENV_BACKEND) or "").strip()
    if env_backend:
        return normalize_backend_mode(env_backend)

    for path_text in _context_ini_paths():
        parser = _read_ini(path_text)
        if parser is None:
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
    return ""


def get_chosen_backend():
    """El backend que alguien eligio a mano, o "" si se elige solo.

    A quien eligio PipeSync y ya no lo tiene en la PC, esa eleccion no lo deja
    sin datos: se usa ShotSync.
    """
    chosen = _read_chosen_backend()
    if chosen == BACKEND_PIPESYNC and not _has_local_pipesync_db() and _has_local_shotsync_db():
        return ""
    return chosen


def can_choose_backend():
    """True si en esta PC hay con que elegir entre PipeSync y ShotSync.

    Quien eligio ShotSync antes de que tuviera su base tambien puede volver.
    """
    return _has_local_pipesync_db() and (
        _has_local_shotsync_db() or _read_chosen_backend() == BACKEND_SHOTSYNC
    )


def get_preferred_backend():
    """El backend de studio cuando nadie eligio: ShotSync si esta en la PC."""
    if _has_local_shotsync_db():
        return BACKEND_SHOTSYNC
    if not _has_local_pipesync_db() and _shotsync_installed():
        # PC nueva, solo con ShotSync: la base aparece con su primer sync.
        return BACKEND_SHOTSYNC
    return BACKEND_PIPESYNC


def get_configured_backend_mode():
    """Backend de studio: el elegido a mano o, si nadie eligio, el automatico.

    El automatico es get_preferred_backend(), salvo mientras ShotSync no se pueda
    poner al dia y la base de PipeSync este mas nueva. Eso lo decide
    LGA_NKS_LocalSync en momentos puntuales y aca solo se mira el resultado:
    esta funcion corre cientos de veces por operacion.
    """
    chosen = get_chosen_backend()
    if chosen:
        return chosen
    preferred = get_preferred_backend()
    if preferred == BACKEND_SHOTSYNC:
        local_sync = sys.modules.get(LOCAL_SYNC_STATE)
        if local_sync is not None and local_sync.use_pipesync:
            return BACKEND_PIPESYNC
    return preferred


def _scoped_studio_backend():
    """El backend con el que empezo la operacion de este hilo, o "" si no hay ninguna."""
    project_backend = sys.modules.get(
        "LGA_NKS_ProjectBackend"
    ) or sys.modules.get("LGA_NKS_Shared.LGA_NKS_ProjectBackend")
    return project_backend.scoped_backend(MODE_STUDIO) if project_backend else ""


def _client_backend():
    """Backend en `client`: depende del proyecto, ver LGA_NKS_ProjectBackend."""
    try:
        try:
            from LGA_NKS_ProjectBackend import client_backend
        except ImportError:
            from LGA_NKS_Shared.LGA_NKS_ProjectBackend import client_backend
    except ImportError:
        return BACKEND_PIPESYNC
    return client_backend()


def get_backend_mode():
    """Devuelve 'pipesync' o 'shotsync'.

    En `studio` es el backend configurado; una operacion en curso sigue con el
    que empezo. En `client` no se configura: cada proyecto usa la app que lo
    tiene (LGA_NKS_ProjectBackend).
    """
    if is_client_context():
        return _client_backend()
    return _scoped_studio_backend() or get_configured_backend_mode()


def is_shotsync_backend():
    return get_backend_mode() == BACKEND_SHOTSYNC


def write_backend_mode(backend_mode, ini_path=None):
    """Persiste el backend elegido en el INI local preservando la seccion [Context].

    Con "" borra la eleccion y se vuelve al automatico.
    """
    normalized = normalize_backend_mode(backend_mode)
    in_client = is_client_context()
    if in_client and normalized == BACKEND_SHOTSYNC:
        raise ValueError("Here each project uses the app that has it.")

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
    if backend_mode:
        parser.set(INI_BACKEND_SECTION, INI_BACKEND_KEY, get_backend_label(normalized))
    else:
        parser.remove_option(INI_BACKEND_SECTION, INI_BACKEND_KEY)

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
        resolved_backend = (
            normalize_backend_mode(backend) if backend is not None else _client_backend()
        )
        return "ShotSyncClient" if resolved_backend == BACKEND_SHOTSYNC else "PipeSyncClient"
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
