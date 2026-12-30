"""
____________________________________________________________________

  LGA_NKS_Vendors_Config v1.04 | Lega

  Vendor codes por proyecto para HieroTools.

  La fuente de verdad es FLOW: los vendor codes se cargan en el Projects tab
  de PipeSync y viajan en el envelope de Project Settings. PipeSync los baja en
  su sync y los deja en `project_settings_cache.settings_json` de
  `pipesync_stats.db`, bajo la clave `vendors` (lista de strings). Este modulo
  solo lee esa tabla; misma mecanica que LGA_NKS_Project_Colors_Config.

  PARA QUE SIRVE: el naming de shots es PROYECTO_SEQ_SHOT_VENDOR, y sin saber
  cuales son los vendor codes validos no hay forma segura de distinguir ese
  cuarto bloque de una task. Ejemplo real del problema: "PROJA_1048_060_Compo"
  tiene un bloque alfabetico despues de dos numeros igual que
  "PROJA_1013_0800_VEN", pero "Compo" es una TASK. Una regla estructural los
  confunde; la lista de la DB no.

  NO HAY FALLBACK estructural ni JSON local: si la DB no tiene el proyecto o
  PipeSync nunca sincronizo, se devuelve vacio y el naming se comporta como
  antes (sin soporte de vendor). Ver LGA_NKS_Flow_NamingUtils.

  Usado por runtime activo:
  - LGA_NKS_Shared/LGA_NKS_Flow_NamingUtils.py
  - LGA_NKS_Edit_Panel_py/LGA_NKS_CreateV000.py

  v1.04: studio_vendor_for_render(): el codigo del estudio que va en el nombre
         de un render nuevo cuando el shot no lo lleva.
  v1.03: shot_name_carries_vendor(): dice si en ese proyecto el vendor es parte
         del nombre del shot o solo de los archivos, mirando los shots que ya
         tiene la base. En studio el vendor propio se reconoce siempre, aunque
         el proyecto no tenga ninguno cargado.
  v1.02: En client junta las dos apps, cada proyecto de la suya (by_project).
  v1.01: Aplica el debounce de 2s por (contexto, backend) en memoria antes de
         llamar get_pipesync_db_path() y evita devolver cache del backend
         anterior si falla la lectura de la DB nueva.
  v1.00: Version inicial.
____________________________________________________________________

"""

import glob
import json
import os
import re
import sqlite3
import time
from collections import Counter, namedtuple

try:
    from LGA_NKS_ContextProfile import get_backend_mode, get_context_mode
except ImportError:  # importado como paquete desde afuera de LGA_NKS_Shared
    from LGA_NKS_Shared.LGA_NKS_ContextProfile import get_backend_mode, get_context_mode

try:
    from LGA_NKS_PipeSyncPaths import get_pipesync_db_path
except ImportError:  # importado como paquete desde afuera de LGA_NKS_Shared
    from LGA_NKS_Shared.LGA_NKS_PipeSyncPaths import get_pipesync_db_path

try:
    from LGA_NKS_ProjectBackend import by_project
except ImportError:
    from LGA_NKS_Shared.LGA_NKS_ProjectBackend import by_project

_DEFAULT_GET_PIPESYNC_DB_PATH = get_pipesync_db_path

STATS_DB_FILENAME = "pipesync_stats.db"

# En studio los archivos llevan siempre el codigo del propio estudio, y un
# proyecto sin vendors externos no lo tiene cargado en su lista.
STUDIO_VENDOR_CODE = "WAN"

# Posicion del vendor en PROYECTO_SEQ_SHOT_VENDOR.
_VENDOR_SLOT = 3

# Shots de la base con el mismo primer bloque: codigos en mayusculas y cuantas
# veces aparece cada bloque en la posicion del vendor.
ShotNames = namedtuple("ShotNames", "codes slots")

# {(contexto, backend): (chequeado, db_path, stamp, {PREFIJO: ShotNames})}
_shots_cache = {}

# Cache de proceso. El parseo de nombres corre dos veces por clip (cientos de
# veces en un pull), asi que no se puede pegar a sqlite en cada llamada. Se
# invalida sola mirando mtime+size de la DB y de su `-wal` (ver _db_stamp), para
# que un sync de PipeSync se note sin tener que reiniciar Hiero.
_cache_vendors = None
_cache_stamp = None
_cache_db_path = None
_cache_backend_key = None
_cache_checked_at = None

# Cada cuanto, como maximo, se vuelve a mirar el estado de la DB. Sin esto, el
# chequeo corre 2 veces por clip (shot code + task) y resolver la ruta de la DB
# cuesta ~0.4 ms, o sea ~0.8 s de puro overhead en un pull de 400 clips. Con el
# debounce, un pull entero hace UN solo chequeo y el costo desaparece; el precio
# es que un cambio en PipeSync puede tardar hasta este tiempo en verse.
_STAMP_TTL_SEGUNDOS = 2.0


def get_vendors_db_path():
    """Ruta a la pipesync_stats.db del contexto activo (studio o client)."""
    return get_pipesync_db_path(STATS_DB_FILENAME)


_DEFAULT_GET_VENDORS_DB_PATH = get_vendors_db_path


def _db_stamp(db_path):
    """
    Huella de la DB para invalidar el cache: (mtime, size) del archivo principal
    Y del `-wal`.

    El `-wal` NO es opcional: pipesync_stats.db esta en journal_mode=wal, asi que
    los commits de PipeSync se escriben ahi y el .db principal no cambia ni de
    mtime ni de tamanio hasta el checkpoint, que puede tardar dias. Mirando solo
    el .db, un vendor code cargado hoy en el Projects tab no se veria hasta
    reiniciar Hiero.

    Devuelve None si no existe el archivo principal.
    """
    try:
        info = os.stat(db_path)
    except OSError:
        return None

    stamp = [info.st_mtime, info.st_size]
    try:
        wal = os.stat(db_path + "-wal")
        stamp += [wal.st_mtime, wal.st_size]
    except OSError:
        stamp += [None, None]

    return tuple(stamp)


def _extraer_vendors(settings_json):
    """Saca la lista `vendors` de un envelope de Project Settings."""
    if not settings_json:
        return []

    try:
        envelope = json.loads(settings_json)
    except (ValueError, TypeError):
        return []

    if not isinstance(envelope, dict):
        return []

    raw = envelope.get("vendors")
    if not isinstance(raw, list):
        return []

    vendors = []
    for item in raw:
        code = str(item or "").strip()
        if code:
            vendors.append(code.upper())
    return vendors


def _load_vendors_uncached(db_path=None):
    """
    Lee la DB y devuelve (vendors, leyo_ok).

    `leyo_ok` distingue "lei la DB y no hay datos" de "no pude leer la DB". La
    diferencia importa porque el resultado se cachea: un error transitorio
    (p. ej. `database is locked` con PipeSync escribiendo) no puede quedar
    congelado como "este proyecto no tiene vendors" hasta el proximo cambio de
    la DB. El sintoma seria exactamente el bug que este modulo vino a arreglar,
    y sin ningun aviso.
    """
    if db_path is None:
        db_path = get_vendors_db_path()
    if not os.path.exists(db_path):
        # No es un error: PipeSync todavia no sincronizo en esta maquina. Se
        # cachea, porque el stamp cambia solo con que aparezca el archivo.
        return {}, True

    query = (
        "SELECT p.project_name, c.settings_json "
        "FROM projects p "
        "JOIN project_settings_cache c ON c.project_id = p.id"
    )

    connection = None
    try:
        # Read-only: HieroTools nunca escribe en la DB de PipeSync.
        connection = sqlite3.connect("file:{0}?mode=ro".format(db_path), uri=True)
        rows = connection.execute(query).fetchall()
    except sqlite3.Error:
        # Incluye el caso de que el archivo exista pero todavia no tenga las
        # tablas (OperationalError). Se reintenta en la proxima consulta.
        return {}, False
    finally:
        if connection is not None:
            connection.close()

    vendors_por_proyecto = {}
    for project_name, settings_json in rows:
        name = (project_name or "").strip()
        if not name:
            continue
        vendors_por_proyecto[name.upper()] = _extraer_vendors(settings_json)

    return vendors_por_proyecto, True


def load_project_vendors():
    """
    Devuelve {PROYECTO_EN_MAYUSCULAS: [VENDOR, ...]} para el contexto activo.

    Un proyecto sin vendors configurados aparece con lista vacia; un proyecto que
    no esta en la DB no aparece. Esa diferencia importa: ver get_vendor_codes().
    """
    return by_project(_load_active_vendors)


def _load_active_vendors():
    """load_project_vendors() de una sola base, la activa, cacheada."""
    global _cache_vendors, _cache_stamp, _cache_db_path, _cache_backend_key, _cache_checked_at

    backend_key = (get_context_mode(), get_backend_mode())
    ahora = time.monotonic()
    uses_default_resolver = (
        get_pipesync_db_path is _DEFAULT_GET_PIPESYNC_DB_PATH
        and get_vendors_db_path is _DEFAULT_GET_VENDORS_DB_PATH
    )
    if (
        uses_default_resolver
        and _cache_vendors is not None
        and _cache_checked_at is not None
        and backend_key == _cache_backend_key
        and (ahora - _cache_checked_at) < _STAMP_TTL_SEGUNDOS
    ):
        return _cache_vendors

    db_path = get_vendors_db_path()
    if (
        _cache_vendors is not None
        and _cache_checked_at is not None
        and backend_key == _cache_backend_key
        and db_path == _cache_db_path
        and (ahora - _cache_checked_at) < _STAMP_TTL_SEGUNDOS
    ):
        return _cache_vendors

    _cache_checked_at = ahora
    stamp = _db_stamp(db_path)
    if (
        _cache_vendors is not None
        and backend_key == _cache_backend_key
        and db_path == _cache_db_path
        and stamp == _cache_stamp
    ):
        return _cache_vendors

    vendors, leyo_ok = _load_vendors_uncached(db_path=db_path)
    if not leyo_ok:
        # Lectura fallida: se devuelve lo que haya (o vacio) SIN cachear, asi el
        # proximo llamado reintenta en vez de quedarse pegado al error. Si cambio
        # el backend o la DB, nunca se devuelven datos cacheados del backend anterior.
        _cache_checked_at = None
        if db_path != _cache_db_path or backend_key != _cache_backend_key:
            return {}
        return _cache_vendors if _cache_vendors is not None else {}

    _cache_vendors = vendors
    _cache_stamp = stamp
    _cache_db_path = db_path
    _cache_backend_key = backend_key
    return _cache_vendors


def refresh_vendors_cache():
    """Fuerza la relectura de la DB en la proxima consulta."""
    global _cache_vendors, _cache_stamp, _cache_db_path, _cache_backend_key, _cache_checked_at
    _cache_vendors = None
    _cache_stamp = None
    _cache_db_path = None
    _cache_backend_key = None
    _cache_checked_at = None
    _shots_cache.clear()


def _load_shots_uncached(db_path):
    """{PREFIJO: ShotNames} de la base, o None si no se pudo leer."""
    if not os.path.exists(db_path):
        return {}
    connection = None
    try:
        connection = sqlite3.connect("file:{0}?mode=ro".format(db_path), uri=True)
        rows = connection.execute("SELECT code FROM shots").fetchall()
    except sqlite3.Error:
        return None
    finally:
        if connection is not None:
            connection.close()

    codes = {}
    for (code,) in rows:
        code = str(code or "").strip().upper()
        if code:
            codes.setdefault(code.split("_")[0], set()).add(code)

    result = {}
    for prefix, names in codes.items():
        slots = Counter()
        for name in names:
            blocks = name.split("_")
            if len(blocks) > _VENDOR_SLOT:
                slots[blocks[_VENDOR_SLOT]] += 1
        result[prefix] = ShotNames(frozenset(names), slots)
    return result


def _load_active_shots():
    """Shots de la base activa, con el mismo criterio de cache que los vendors."""
    key = (get_context_mode(), get_backend_mode())
    now = time.monotonic()
    cached = _shots_cache.get(key)
    if cached is not None and now - cached[0] < _STAMP_TTL_SEGUNDOS:
        return cached[3]

    db_path = get_vendors_db_path()
    stamp = _db_stamp(db_path)
    if cached is not None and cached[1:3] == (db_path, stamp):
        shots = cached[3]
    else:
        shots = _load_shots_uncached(db_path)
        if shots is None:
            # Lectura fallida: no se cachea, el proximo llamado reintenta.
            return cached[3] if cached is not None and cached[1] == db_path else {}
    _shots_cache[key] = (now, db_path, stamp, shots)
    return shots


def shot_name_carries_vendor(shot_codes, extra_tokens=()):
    """True si el vendor es parte del nombre del shot; False si es solo del archivo.

    Hay proyectos con el vendor en el nombre del shot (PROJA_010_020_VEN) y
    otros donde solo lo llevan los renders. El nombre del archivo es igual en
    los dos: lo que los distingue son los shots que ya existen.

    `shot_codes` son los nombres CON vendor que saldrian de ese archivo. Si uno
    existe, lo lleva. Si no, decide la mayoria de los shots con el mismo primer
    bloque. Se agrupa por ese bloque y no por proyecto porque es lo unico que
    trae el nombre del archivo, y puede no coincidir con el del proyecto.

    Sin shots de donde aprender devuelve True, que es como se comportaba antes.
    `extra_tokens` son bloques que cuentan como vendor sin estar en la base (SUP).
    """
    wanted = [str(code or "").strip().upper() for code in shot_codes]
    wanted = [code for code in wanted if code]
    if not wanted:
        return True
    prefix = wanted[0].split("_")[0]
    names = by_project(_load_active_shots).get(prefix)
    if names is None:
        return True
    if any(code in names.codes for code in wanted):
        return True
    with_vendor = sum(
        count
        for block, count in names.slots.items()
        if block in extra_tokens or is_vendor_code(block, prefix)
    )
    return with_vendor * 2 >= len(names.codes)


def studio_vendor_for_render(shot_code, shot_root, timeline_names=()):
    """Codigo del estudio que lleva un render nuevo de ese shot, o "".

    Solo donde el vendor va en los renders y no en el shot. La base no alcanza
    para saberlo: en studio hay proyectos sin vendors cargados que lo llevan y
    otros que no. Alcanza con que el codigo este en la lista del proyecto, en
    un clip del timeline (sirve aunque el archivo no este bajado), en el nombre
    del template (ASSETS) o en algun render de comp ya hecho.
    """
    blocks = str(shot_code or "").strip().upper().split("_")
    if not shot_root or len(blocks) < _VENDOR_SLOT:
        return ""
    if any(b == "SUP" or is_vendor_code(b, blocks[0]) for b in blocks[_VENDOR_SLOT:]):
        return ""
    if shot_name_carries_vendor(["_".join(blocks + [STUDIO_VENDOR_CODE])], ("SUP",)):
        return ""
    if STUDIO_VENDOR_CODE in (load_project_vendors().get(blocks[0]) or ()):
        return STUDIO_VENDOR_CODE
    name_re = re.compile(
        r"%s_.+_%s_comp_v\d" % (re.escape(blocks[0]), STUDIO_VENDOR_CODE), re.IGNORECASE
    )
    if any(name_re.match(str(name or "")) for name in timeline_names):
        return STUDIO_VENDOR_CODE

    parts = str(shot_root).replace("\\", "/").rstrip("/").split("/")
    project_root = next(
        ("/".join(parts[: i + 1]) for i, p in enumerate(parts) if p.upper().startswith("VFX-")),
        "/".join(parts[:-2]),
    )
    if not project_root:
        return ""
    name = "%s_*_%s_comp_v*" % (str(shot_code).split("_")[0], STUDIO_VENDOR_CODE)
    for tail in ("ASSETS/%s.nk" % name, "*/*/[Cc]omp/*_publish/%s" % name):
        if next(glob.iglob(glob.escape(project_root) + "/" + tail), None):
            return STUDIO_VENDOR_CODE
    return ""


def get_vendor_codes(project_name):
    """
    Devuelve el set de vendor codes (en mayusculas) validos para un proyecto.

    Si el proyecto SI esta en la DB, se devuelven SOLO sus vendors (un set vacio
    si no tiene ninguno cargado): ahi la DB es la respuesta correcta y no hay
    que inventar.

    Si el proyecto NO esta en la DB, se devuelve la union de los vendors de
    todos los proyectos. Es un compromiso deliberado:

    - A favor: el nombre que llega puede no coincidir con el de la DB. El
      prefijo del filename y el segmento VFX-NOMBRE de la ruta no siempre son
      iguales (ver extract_project_name_from_path), y _analyze_shotname solo
      tiene el filename. Sin la union, esos proyectos se quedarian sin soporte
      de vendor y volveria el bug original.
    - En contra: si algun dia se registra un vendor code que coincide con una
      palabra que OTRO proyecto usa como bloque de descripcion, ese otro
      proyecto empieza a parsear mal. Hoy no pasa, pero es la falla a vigilar si
      aparece un shot code raro despues de agregar un vendor nuevo.
    """
    vendors_por_proyecto = load_project_vendors()
    if not vendors_por_proyecto:
        return set()

    target = (project_name or "").strip().upper()
    if target in vendors_por_proyecto:
        return set(vendors_por_proyecto[target])

    todos = set()
    for codes in vendors_por_proyecto.values():
        todos.update(codes)
    return todos


def is_vendor_code(block, project_name=None):
    """True si `block` es un vendor code conocido (del proyecto, o de cualquiera)."""
    code = (block or "").strip().upper()
    if not code:
        return False
    if code == STUDIO_VENDOR_CODE and get_context_mode() == "studio":
        return True
    return code in get_vendor_codes(project_name)
