"""
____________________________________________________________________

  LGA_NKS_ContextProfile v1.07 | Lega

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

  v1.07: Las rutas de los INI se arman una sola vez, y fixed_context() mira el
         contexto una vez por operacion larga. Un Pull lo consultaba ~3.500 veces.
  v1.06: Studio es siempre ShotSync. Se van la eleccion a mano (LGA_HIEROTOOLS_BACKEND
         y [Backend] del INI, que si quedaron escritos se ignoran), can_choose_backend()
         y la caida a PipeSync. Suma get_server_label(), y PipeSync, que solo queda
         en client, se nombra "PipeSync Client".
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
import threading
import time
import types
from contextlib import contextmanager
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

# (variable de entorno, carpetas) -> rutas de los INI candidatos.
_ini_paths_cache = {}


def _shared_fixed_context():
    """El contexto fijo de cada hilo, uno solo para las dos copias de este modulo."""
    name = "_lga_nks_fixed_context"
    if name not in sys.modules:
        state = types.ModuleType(name)
        state.local = threading.local()
        sys.modules.setdefault(name, state)
    return sys.modules[name].local


_fixed = _shared_fixed_context()

MODE_STUDIO = "studio"
MODE_CLIENT = "client"

BACKEND_PIPESYNC = "pipesync"
BACKEND_SHOTSYNC = "shotsync"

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
    """La app que la persona tiene que abrir: "ShotSync" o "PipeSync Client"."""
    resolved = (
        normalize_backend_mode(backend) if backend is not None else get_backend_mode()
    )
    return "ShotSync" if resolved == BACKEND_SHOTSYNC else "PipeSync Client"


def get_server_label(backend=None):
    """El servidor donde se lee y se escribe: "ShotSync" o "Flow"."""
    resolved = (
        normalize_backend_mode(backend) if backend is not None else get_backend_mode()
    )
    return "ShotSync" if resolved == BACKEND_SHOTSYNC else "Flow"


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
    """Rutas de los INI candidatos como texto, en orden de prioridad y sin repetir.

    Se arman una vez: solo dependen de la variable de entorno y de donde esta el
    pack. Con una ruta relativa en la variable dependen de la carpeta actual, y ahi
    se arman siempre.
    """
    env_path = (os.getenv(ENV_CONTEXT_INI) or "").strip()
    key = (env_path, _startup_root(), _pack_root())
    paths = _ini_paths_cache.get(key)
    if paths is None:
        paths = tuple(_build_context_ini_paths())
        if not env_path or os.path.isabs(env_path):
            _ini_paths_cache[key] = paths
    return paths


def _build_context_ini_paths():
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


@contextmanager
def fixed_context():
    """Mira el contexto al entrar y lo deja fijo en este hilo hasta salir.

    Para una operacion que lo consulta por cada clip. Tambien sirve de decorador. No
    va alrededor de un dialogo: mientras esta abierto corren los timers de los otros
    paneles, que verian el contexto viejo si se cambia.
    """
    if getattr(_fixed, "mode", None):
        yield
        return
    _fixed.mode = get_context_mode()
    try:
        yield
    finally:
        _fixed.mode = None


def get_context_mode():
    fixed = getattr(_fixed, "mode", None)
    if fixed:
        return fixed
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


def shotsync_studio_db_candidates():
    """Donde puede estar la base local de ShotSync Studio, de la mas probable a la menos.

    Primero las rutas fijas; ShotSync.json se lee recien si se llega hasta el final.
    """
    yield from _fixed_shotsync_db_candidates()
    if sys.platform == "win32":
        yield from _shotsync_json_db_candidates(os.path.isfile)


def _has_local_shotsync_db(exists=os.path.isfile):
    """True si existe una cache local de ShotSync Studio instalada en esta estacion."""
    return _any_exists(shotsync_studio_db_candidates(), exists)


def _client_backend():
    """Backend en `client`: depende del proyecto, ver LGA_NKS_ProjectBackend."""
    try:
        try:
            from LGA_NKS_ProjectBackend import client_backend
        except ImportError:
            from LGA_NKS_Shared.LGA_NKS_ProjectBackend import client_backend
    except ImportError:
        return BACKEND_SHOTSYNC
    return client_backend()


def get_backend_mode():
    """Devuelve 'pipesync' o 'shotsync'.

    En `studio` es siempre ShotSync: si falta o no esta al dia se avisa, nunca se
    pasa a otra app. En `client` depende del proyecto (LGA_NKS_ProjectBackend).
    """
    return _client_backend() if is_client_context() else BACKEND_SHOTSYNC


def is_shotsync_backend():
    return get_backend_mode() == BACKEND_SHOTSYNC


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
