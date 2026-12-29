# -*- coding: utf-8 -*-
"""
____________________________________________________________________

  LGA_NKS_ProjectBackend v1.03 | Lega

  En contexto client, con qué app se trabaja cada proyecto. Todos van con ShotSync,
  salvo los que siguen en Flow, que van con PipeSync Client. En una misma PC pueden
  estar las dos apps, cada una con sus proyectos, su base, sus claves y su servidor.

  La regla vive en una sola función, `stays_in_flow()`:
    1. Sigue en Flow el proyecto que tiene PipeSync Client en esta PC: en su base
       local o, si la base no está, con su bucket cargado en el perfil.
    2. Cualquier otro es de ShotSync.
    3. Si no se puede saber, o falta la app que le toca, no se escribe nada y se
       avisa (`certain` False). Nunca se pasa a la otra app.

  Por qué hace falta un alcance por hilo: los ids de tasks y shots se repiten
  entre los dos servidores. La base de donde sale un id, las claves y el
  servidor donde se escribe tienen que salir de la MISMA elección. Cada
  operación elige una vez, al empezar, y corre adentro de `project_scope()`;
  mientras dura, get_backend_mode() y todo lo que cuelga de ahí (perfil,
  claves, base, canal de avisos) responden por la app de ese proyecto. Un hilo
  nuevo NO hereda el alcance: el worker recibe la elección y entra con
  `@in_project_scope` en su run().

  En contexto studio la app es siempre ShotSync.

  v1.03: Un proyecto va a Flow sólo si lo tiene PipeSync Client. Antes, en una PC con
         una sola de las dos apps, todo iba a esa: un proyecto de ShotSync podía
         terminar en Flow, y uno de Flow en ShotSync. Fuera de un alcance, en client
         no se escribe nunca. resolve_timeline_targets() da la app de cada proyecto
         del timeline, y reemplaza a la que elegía una para todos.
  v1.02: Hay una sola ShotSync para studio y client. Su base client se busca al
         lado de ella; la de la edición aparte de hasta la 1.11 se lee sólo si
         la única todavía no tiene proyectos. Una anterior a la 1.12 que nunca
         bajó proyectos de client no se usa ahí (`needs_update`). shotsync_projects(): cuáles de varios
         proyectos dependen de ShotSync.
  v1.01: El alcance vale también en studio (scoped_backend), donde ahora la app
         puede cambiar sola en medio de una operación.
  v1.00: Versión inicial.
____________________________________________________________________
"""

import functools
import json
import os
import sqlite3
import sys
import threading
import time
import types
from collections import namedtuple
from contextlib import contextmanager
from pathlib import Path

try:
    import LGA_NKS_ContextProfile as _ctx
except ImportError:
    from LGA_NKS_Shared import LGA_NKS_ContextProfile as _ctx

PIPESYNC = "pipesync"
SHOTSYNC = "shotsync"

DB_FILENAME = "pipesync.db"

# Cada cuánto se vuelve a mirar qué apps hay y si cambió alguna base. La
# consulta se hace muchas veces por operación; mirar el disco, no.
_RECHECK_SEC = 2.0
_DB_TIMEOUT_SEC = 2.0

_APPS = {
    PIPESYNC: {
        "label": "PipeSync Client",
        "profile": "PipeSyncClient",
        "env_db": "LGA_PIPESYNC_DB_CLIENT",
        "registry": ("PipeSyncClient", "LGA PipeSync Client"),
        "win_roots": ("C:/Portable/LGA/PipeSync_Client",),
        "win_exes": ("PipeSync_Client.exe",),
        "mac_bundle": "LGA PipeSync Client.app",
    },
    SHOTSYNC: {
        # Una sola app para los dos lados: dónde está lo sabe LGA_NKS_ShotSyncCli.
        "label": "ShotSync",
        "profile": "ShotSyncClient",
        "env_db": "LGA_SHOTSYNC_DB_CLIENT",
    },
}

# Lo que se sabe de una app client en esta PC. `exe` es "" si no se encontro.
# `projects` es un frozenset de claves de proyecto, o None si la base existe pero
# no se pudo leer. `needs_update`: esa ShotSync es anterior a la 1.12, en client
# nunca bajó proyectos y no se la usa ahí, así que `exe` queda en "".
ClientApp = namedtuple(
    "ClientApp", "backend label profile db_path exe installed projects needs_update"
)

# La elección para un proyecto. `reason` es el texto para la persona cuando
# `certain` es False; en ese caso no se escribe en ningún servidor.
ProjectBackend = namedtuple("ProjectBackend", "project mode backend certain reason")


# Los módulos de LGA_NKS_Shared se importan con dos nombres (con y sin el
# paquete adelante) y Python carga dos copias. El alcance y la memoria viven en
# un único lugar del proceso para que las dos copias respondan lo mismo.
_STATE_NAME = "_lga_nks_project_backend_state"


def _shared_state():
    state = sys.modules.get(_STATE_NAME)
    if state is None:
        state = types.ModuleType(_STATE_NAME)
        state.local = threading.local()
        state.lock = threading.RLock()
        state.apps = None  # (hora, clave de entorno, {backend: ClientApp})
        state.projects = {}  # ruta de la base -> (firma, frozenset)
        state.buckets = {}  # perfil -> (firma, frozenset)
        state.merged = {}  # lector -> (hora, {PROYECTO: dato})
        state = sys.modules.setdefault(_STATE_NAME, state)
    return state


_state = _shared_state()


# ---------------------------------------------------------------------------
# Qué apps client hay en esta PC
# ---------------------------------------------------------------------------


def project_key(project_name):
    """Clave de un proyecto: mayúsculas y sin el prefijo `VFX-` de la carpeta."""
    key = str(project_name or "").strip().upper()
    if key.startswith("VFX-"):
        key = key[4:].strip()
    return key


def _registry_entry(app_name):
    try:
        path = _ctx.get_lga_appdata_root() / (app_name + ".json")
        data = json.loads(path.read_text(encoding="utf-8-sig"))
        return data if isinstance(data, dict) else {}
    except Exception:
        return {}


def _candidates(spec):
    """(bases, ejecutables) candidatos de una app client, en orden."""
    dbs, exes = [], []
    env_db = (os.getenv(spec["env_db"]) or "").strip()
    if env_db:
        dbs.append(Path(env_db))

    entries = [_registry_entry(name) for name in spec["registry"]]
    for entry in entries:
        exe = str(entry.get("executable") or "").strip()
        if exe:
            exes.append(Path(exe))

    if sys.platform == "win32":
        # En Windows la base vive adentro de la instalación.
        for entry in entries:
            root = str(entry.get("installPath") or "").strip()
            if root:
                dbs.append(Path(root) / "cacheClient" / DB_FILENAME)
        for root in spec["win_roots"]:
            dbs.append(Path(root) / "cacheClient" / DB_FILENAME)
        exes.extend(Path(spec["win_roots"][0]) / name for name in spec["win_exes"])
    elif sys.platform == "darwin":
        dbs.append(
            Path.home() / "Library" / "Caches" / "LGA" / spec["profile"] / DB_FILENAME
        )
        exes.append(Path("/Applications") / spec["mac_bundle"])
        exes.append(Path.home() / "Applications" / spec["mac_bundle"])
    else:
        dbs.append(Path.home() / ".cache" / "LGA" / spec["profile"] / DB_FILENAME)
    return dbs, exes


def _signature(*paths):
    """Fecha y tamaño de cada archivo: si no cambian, no se relee."""
    signature = []
    for path in paths:
        try:
            info = os.stat(str(path))
            signature.append((info.st_mtime_ns, info.st_size))
        except OSError:
            signature.append(None)
    return tuple(signature)


def _read_projects(db_path):
    """Claves de los proyectos de la base, o None si no se pudo leer."""
    signature = _signature(db_path, str(db_path) + "-wal")
    known = _state.projects.get(str(db_path))
    if known is not None and known[0] == signature:
        return known[1]
    try:
        # Sólo lectura, pero nunca `immutable`: con la app abierta, lo último
        # está en el -wal y así no se vería.
        uri = Path(db_path).resolve().as_uri() + "?mode=ro"
        conn = sqlite3.connect(uri, uri=True, timeout=_DB_TIMEOUT_SEC)
        try:
            rows = conn.execute("SELECT project_name FROM projects").fetchall()
        finally:
            conn.close()
    except Exception as exc:
        if "no such table" not in str(exc):
            # Un bloqueo de un momento no cambia de quién es un proyecto: vale
            # lo último que se leyó. Si nunca se pudo leer, no se sabe.
            return known[1] if known is not None else None
        # App recién instalada, sin su primer sync: todavía no tiene proyectos.
        rows = []
    projects = frozenset(key for key in (project_key(row[0]) for row in rows) if key)
    _state.projects[str(db_path)] = (signature, projects)
    return projects


def _cli():
    try:
        import LGA_NKS_ShotSyncCli as cli
    except ImportError:
        from LGA_NKS_Shared import LGA_NKS_ShotSyncCli as cli
    return cli


def _shotsync_client_db(exe):
    """La base client que usa ese ejecutable. En Windows vive en su carpeta."""
    profile = _APPS[SHOTSYNC]["profile"]
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Caches" / "LGA" / profile / DB_FILENAME
    if sys.platform != "win32":
        return Path.home() / ".cache" / "LGA" / profile / DB_FILENAME
    root = Path(exe).parent
    if root.name.lower() == "build":
        root = root.parent  # corrida desde su repo
    return root / "cacheClient" / DB_FILENAME


def _replaces_client_edition(exe):
    """True si el registro dice que ese ejecutable es una ShotSync 1.12 o posterior."""
    for name in ("ShotSync", "ShotSyncClient"):
        entry = _registry_entry(name)
        major, _dot, minor = str(entry.get("version") or "").strip().partition(".")
        if not (major.isdigit() and minor.isdigit()):
            continue
        # 1.12 es 1.120: va después de la 1.031.
        if (int(major), int(minor.ljust(3, "0"))) >= (1, 120):
            if Path(str(entry.get("executable") or "")) == exe:
                return True
    return False


def _pick_shotsync(exes, client_exe):
    """Con cuál de las ShotSync presentes se lee client. `exes` viene en orden.

    Hay una sola, y es la primera. La excepción es quien venía trabajando con la
    edición client que hasta la 1.11 se instalaba aparte: tiene ahí su base, y se
    sigue leyendo esa hasta que la única tenga la suya o sea la 1.12.
    """
    if _replaces_client_edition(exes[0]):
        return exes[0]

    def has_data(exe):
        if sys.platform != "win32":
            # Las dos comparten la base: cuenta la última que se abrió en client.
            return os.path.normcase(str(exe)) == os.path.normcase(client_exe)
        db_path = _shotsync_client_db(exe)
        # None es una base que no se pudo leer: podría tenerlos.
        return db_path.is_file() and _read_projects(db_path) != frozenset()

    return next((exe for exe in exes if has_data(exe)), exes[0])


def _build_shotsync(only_app):
    """La ShotSync del lado client. `only_app`: en esta PC no está PipeSync Client."""
    spec = _APPS[SHOTSYNC]
    cli = _cli()
    candidates = [Path(path) for path in cli.get_shotsync_binary_candidates(context="client")]
    client_exe = cli.read_shotsync_registry_executable(context="client") or ""
    studio = [Path(path) for path in cli.get_shotsync_binary_candidates(context="studio")]
    old_edition = [Path(path) for path in cli.OLD_CLIENT_WIN_EXES + cli.OLD_CLIENT_MAC_EXES]
    if client_exe and Path(client_exe) not in studio:
        old_edition.append(Path(client_exe))
    dev_builds = [Path(path) for path in cli.WIN_DEV_EXES]

    present = [path for path in candidates if path.is_file()]
    # Una corrida desde su repo cuenta sólo si no hay ninguna instalada.
    exes = [path for path in present if path not in dev_builds] or present
    forced = (os.getenv(cli.ENV_SHOTSYNC_EXE) or "").strip()
    if not exes:
        exe = None
        dbs = [_shotsync_client_db(path) for path in candidates]
        db_path = next((path for path in dbs if path.is_file()), dbs[0])
    else:
        exe = exes[0] if forced and exes[0] == Path(forced) else _pick_shotsync(exes, client_exe)
        db_path = _shotsync_client_db(exe)
    env_db = (os.getenv(spec["env_db"]) or "").strip()
    if env_db:
        db_path = Path(env_db)

    has_db = db_path.is_file()
    # Que ShotSync esté en la PC no dice que se use en client: puede ser de alguien
    # que ahí trabaja sólo con PipeSync. Lo dicen su registro o su perfil de ese lado,
    # que siguen estando si después se desinstaló la edición aparte.
    used_in_client = (
        bool(client_exe)
        or any(path in exes for path in old_edition)
        or (_ctx.get_lga_appdata_root() / spec["profile"] / "config.secure").is_file()
    )
    projects = _read_projects(db_path) if has_db else frozenset()
    # Con proyectos bajados (o una base que no se pudo leer), en client ya se
    # trabaja con esa ShotSync: anda, y no se le corta.
    needs_update = (
        exe is not None
        and projects == frozenset()
        and exe not in old_edition
        and not _replaces_client_edition(exe)
    )
    return ClientApp(
        SHOTSYNC, spec["label"], spec["profile"], os.path.normpath(str(db_path)),
        str(exe) if exe and not needs_update else "",
        has_db or (exe is not None and (used_in_client or only_app)),
        projects, needs_update,
    )


def _build_pipesync():
    spec = _APPS[PIPESYNC]
    dbs, exes = _candidates(spec)
    db_path = next((path for path in dbs if path.is_file()), None)
    exe = next((str(path) for path in exes if path.exists()), "")
    installed = db_path is not None or bool(exe)
    if db_path is None:
        # Sin base todavía: la ruta donde la va a dejar la app instalada.
        db_path = dbs[0]
        projects = frozenset()
    else:
        projects = _read_projects(db_path)
    return ClientApp(
        PIPESYNC, spec["label"], spec["profile"], os.path.normpath(str(db_path)),
        exe, installed, projects, False,
    )


def client_apps(refresh=False):
    """{backend: ClientApp} de las dos apps client de esta PC."""
    env_key = tuple(
        os.getenv(name) or ""
        for name in (
            "APPDATA", "SHOTSYNC_EXE", _APPS[PIPESYNC]["env_db"], _APPS[SHOTSYNC]["env_db"]
        )
    )
    now = time.monotonic()
    with _state.lock:
        cached = _state.apps
        if (
            not refresh
            and cached is not None
            and cached[1] == env_key
            and now - cached[0] < _RECHECK_SEC
        ):
            return cached[2]
        pipesync = _build_pipesync()
        apps = {PIPESYNC: pipesync, SHOTSYNC: _build_shotsync(not pipesync.installed)}
        _state.apps = (now, env_key, apps)
        _state.merged.clear()
        return apps


def client_db_path(backend, filename=DB_FILENAME):
    """Ruta de una base local de la app client indicada."""
    app = client_apps()[SHOTSYNC if backend == SHOTSYNC else PIPESYNC]
    if filename == DB_FILENAME:
        return app.db_path
    return os.path.join(os.path.dirname(app.db_path), filename)


def both_client_apps_present():
    return all(app.installed for app in client_apps().values())


# ---------------------------------------------------------------------------
# De quién es un proyecto
# ---------------------------------------------------------------------------


def _projects_with_bucket(app):
    """Claves de los proyectos que tienen un bucket cargado en el perfil de esa app."""
    signature = _signature(_ctx.get_lga_appdata_root() / app.profile / "config.secure")
    known = _state.buckets.get(app.profile)
    if known is not None and known[0] == signature:
        return known[1]
    try:
        try:
            from SecureConfig_Reader import read_secure_config_for_profile
        except ImportError:
            from LGA_NKS_Shared.SecureConfig_Reader import read_secure_config_for_profile
        config = read_secure_config_for_profile(app.profile) or {}
        overrides = (config.get("Wasabi") or {}).get("ProjectBucketOverrides") or {}
        projects = frozenset(
            project_key(name) for name, bucket in overrides.items() if str(bucket or "").strip()
        )
    except Exception:
        return frozenset()
    _state.buckets[app.profile] = (signature, projects)
    return projects


def stays_in_flow(key, apps):
    """True si el proyecto sigue en Flow, False si es de ShotSync, None si no se sabe.

    La única excepción a que todo sea de ShotSync, y el único lugar donde se decide.
    No hay una lista de nombres: siguen en Flow los proyectos que tiene PipeSync
    Client, que entra a otro sitio de Flow que el del estudio. Cuando el último
    termine, esta función devuelve False y se va con lo que cuelga de ella.
    """
    pipesync, shotsync = apps[PIPESYNC], apps[SHOTSYNC]
    in_pipesync, in_shotsync = (key in (app.projects or ()) for app in (pipesync, shotsync))
    has_bucket, other_has_bucket = (
        key in _projects_with_bucket(app) for app in (pipesync, shotsync)
    )
    # Si no hay base que leer, el perfil dice qué proyectos tenía: queda en la PC
    # aunque se desinstale la app.
    if in_pipesync or (has_bucket and not pipesync.projects):
        if in_shotsync or (other_has_bucket and not in_pipesync):
            # Los dos lo tienen. Mandarlo a Flow por las dudas perdería datos: sólo
            # se resuelve si el bucket lo tiene cargado nada más que ShotSync.
            return False if other_has_bucket and not has_bucket else None
        return True
    if pipesync.projects is None and not in_shotsync and not other_has_bucket:
        return None  # la base está y no se pudo leer: podría tenerlo
    return False


def _resolve_client(key):
    apps = client_apps()
    pipesync, shotsync = apps[PIPESYNC], apps[SHOTSYNC]

    def answer(backend, reason=""):
        return ProjectBackend(key, _ctx.MODE_CLIENT, backend, not reason, reason)

    if not key:
        return answer(SHOTSYNC, "Could not tell which project this clip belongs to.")

    in_flow = stays_in_flow(key, apps)
    if in_flow:
        if pipesync.installed:
            return answer(PIPESYNC)
        return answer(
            PIPESYNC,
            "%s is still in Flow and needs PipeSync Client, which is not installed "
            "on this computer." % key,
        )
    if in_flow is None:
        if pipesync.projects is None:
            return answer(
                SHOTSYNC,
                "Could not read the local database of PipeSync Client, so it is not clear "
                "which app has %s. Try again in a moment." % key,
            )
        return answer(
            SHOTSYNC,
            "%s is in both PipeSync Client and ShotSync, so it is not "
            "clear which one it belongs to." % key,
        )

    if shotsync.needs_update:
        return answer(SHOTSYNC, "%s needs ShotSync. %s" % (key, _cli().CLIENT_NEEDS_UPDATE_TEXT))
    if key in (shotsync.projects or ()) or key in _projects_with_bucket(shotsync):
        return answer(SHOTSYNC)
    if not shotsync.installed:
        return answer(
            SHOTSYNC, "%s needs ShotSync, which is not set up on this computer." % key
        )
    if shotsync.projects is None:
        return answer(
            SHOTSYNC,
            "Could not read the local database of ShotSync, so it is not clear if it "
            "has %s. Try again in a moment." % key,
        )
    # Puede ser uno nuevo de ShotSync que todavía no se bajó, o uno de Flow en una
    # PC sin PipeSync Client. Un Pull primero pone al día ShotSync y vuelve a mirar.
    if pipesync.installed:
        return answer(
            SHOTSYNC,
            "%s is not in ShotSync or in PipeSync Client on this computer. "
            "Sync the app that has it and try again." % key,
        )
    return answer(
        SHOTSYNC,
        "%s is not in ShotSync on this computer. Open ShotSync, sync and try again. "
        "If the project is still in Flow, it needs PipeSync Client." % key,
    )


def resolve_project_backend(project_name):
    """Con qué app se trabaja `project_name`. No toca la red ni frena la interfaz."""
    key = project_key(project_name)
    mode = _ctx.get_context_mode()
    if mode != _ctx.MODE_CLIENT:
        return ProjectBackend(key, mode, SHOTSYNC, True, "")
    return _resolve_client(key)


def shotsync_projects(project_names):
    """(de ShotSync, sin app) entre esos proyectos client, como claves y en orden.

    Los que no están en ninguna de las dos bases van aparte: podrían ser de una
    ShotSync en la que todavía no se ingresó.
    """
    apps = client_apps()
    from_shotsync, unknown = [], []
    for key in dict.fromkeys(project_key(name) for name in project_names):
        if not key:
            continue
        target = _resolve_client(key)
        if target.certain:
            if target.backend == SHOTSYNC:
                from_shotsync.append(key)
        elif not any(app.projects is None or key in app.projects for app in apps.values()):
            unknown.append(key)
    return from_shotsync, unknown


def _naming():
    try:
        import LGA_NKS_Flow_NamingUtils as naming
    except ImportError:
        from LGA_NKS_Shared import LGA_NKS_Flow_NamingUtils as naming
    return naming


def resolve_clip_backend(file_path, base_name=""):
    """Como resolve_project_backend(), a partir de la ruta y el nombre de un clip."""
    naming = _naming()
    project = naming.extract_project_name_from_path(file_path) if file_path else None
    if not project and base_name:
        project = naming.extract_project_name(base_name)
    return resolve_project_backend(project)


def resolve_clips_backend(clips):
    """La app de varios clips, `[(ruta, nombre)]`, para lo que los trata juntos.

    Con clips de dos apps distintas `certain` es False: esa operacion no se hace.
    """
    targets = [resolve_clip_backend(path, name) for path, name in clips]
    unknown = next((target for target in targets if not target.certain), None)
    if unknown is not None:
        return unknown
    if len({target.backend for target in targets}) > 1:
        return ProjectBackend(
            "", _ctx.MODE_CLIENT, SHOTSYNC, False,
            "The selected clips belong to projects of different apps. "
            "Select clips from a single project.",
        )
    return targets[0] if targets else resolve_project_backend("")


def _timeline_projects(sequence):
    """Los proyectos de los clips del timeline, del que más tiene al que menos.

    Sin ningún clip con proyecto en la ruta, el del .hrox.
    """
    naming = _naming()
    counts = {}
    for track in sequence.videoTracks():
        for item in track.items():
            try:
                path = item.source().mediaSource().fileinfos()[0].filename()
            except Exception:
                continue  # efectos y clips sin media
            project = project_key(naming.extract_project_name_from_path(path))
            if project:
                counts[project] = counts.get(project, 0) + 1
    if counts:
        return sorted(counts, key=lambda project: -counts[project])
    try:
        return [sequence.project().name().split("_", 1)[0]]
    except Exception:
        return [""]


def resolve_timeline_targets(sequence=None):
    """La app de cada proyecto del timeline activo, uno por proyecto. Nunca vacío.

    Sólo desde el hilo de la interfaz. En studio la app es una sola y el timeline
    no se recorre.
    """
    if _ctx.get_context_mode() != _ctx.MODE_CLIENT:
        return [resolve_project_backend("")]
    if sequence is None:
        import hiero.ui

        sequence = hiero.ui.activeSequence()
    projects = _timeline_projects(sequence) if sequence else [""]
    return [resolve_project_backend(project) for project in projects]


def not_written_message(target):
    """Texto del aviso cuando no se escribe porque no se sabe de qué app es."""
    return "%s\n\nNothing was changed." % target.reason


# ---------------------------------------------------------------------------
# Alcance por hilo
# ---------------------------------------------------------------------------


def _stack():
    stack = getattr(_state.local, "stack", None)
    if stack is None:
        stack = _state.local.stack = []
    return stack


def current_target():
    """La elección con la que corre este hilo, o None si no entró en ninguna."""
    stack = _stack()
    return stack[-1] if stack else None


@contextmanager
def project_scope(target):
    """Corre el bloque con la app de `target` (una elección o un nombre de proyecto).

    `None` no cambia nada: sirve para no preguntar antes de entrar.
    """
    if target is not None and not hasattr(target, "backend"):
        target = resolve_project_backend(target)
    if target is None:
        yield None
        return
    stack = _stack()
    stack.append(target)
    try:
        yield target
    finally:
        stack.pop()


def in_project_scope(method=None, attribute="project_backend"):
    """Decora el run() de un worker: corre con la app que lleva en `attribute`."""

    def decorate(function):
        @functools.wraps(function)
        def wrapper(self, *args, **kwargs):
            with project_scope(getattr(self, attribute, None)):
                return function(self, *args, **kwargs)

        return wrapper

    return decorate(method) if method is not None else decorate


def scoped_backend(mode):
    """La app con la que corre este hilo en ese contexto, o "" si no hay alcance."""
    target = current_target()
    return target.backend if target is not None and target.mode == mode else ""


def client_backend():
    """Backend de este hilo en client: el del alcance y, sin alcance, el de la PC.

    Sin alcance responde PipeSync Client si está instalada. Eso vale para leer lo
    que no es de un proyecto; lo que escribe entra siempre en un alcance.
    """
    scoped = scoped_backend(_ctx.MODE_CLIENT)
    if scoped:
        return scoped
    return PIPESYNC if client_apps()[PIPESYNC].installed else SHOTSYNC


def write_blocker():
    """Por qué este hilo no puede escribir en ningún servidor, o "" si puede.

    Es el freno de los puntos por donde sale toda escritura: aunque a una
    operación le falte entrar en su alcance, no puede mandar un cambio al
    servidor equivocado.
    """
    mode = _ctx.get_context_mode()
    target = current_target()
    if target is not None and target.mode != mode:
        return "The Studio/Client context changed during the operation."
    if mode != _ctx.MODE_CLIENT:
        return ""
    if target is not None:
        return target.reason
    return "Could not tell which project this change belongs to."


def by_project(loader):
    """`{PROYECTO: dato}` de `loader`, juntando las dos apps client si están las dos.

    Colores, vendors y color management se consultan antes de saber de qué
    proyecto es un clip. Con las dos apps en la PC, cada proyecto sale de la
    base de la suya. En studio, con una sola app o adentro de un alcance, es
    una lectura común de `loader`.
    """
    if (
        _ctx.get_context_mode() != _ctx.MODE_CLIENT
        or current_target() is not None
        or not both_client_apps_present()
    ):
        return loader()
    key = (loader.__module__, loader.__name__)
    now = time.monotonic()
    cached = _state.merged.get(key)
    if cached is not None and now - cached[0] < _RECHECK_SEC:
        return cached[1]
    found = {}
    for backend in (PIPESYNC, SHOTSYNC):
        with project_scope(ProjectBackend("", _ctx.MODE_CLIENT, backend, True, "")):
            found[backend] = loader()
    merged = dict(found[SHOTSYNC])
    merged.update(found[PIPESYNC])
    for name in set(found[PIPESYNC]) & set(found[SHOTSYNC]):
        merged[name] = found[_resolve_client(project_key(name)).backend][name]
    _state.merged[key] = (now, merged)
    return merged


# ---------------------------------------------------------------------------
# Lo que ShotSync no permite en client
# ---------------------------------------------------------------------------

_NOT_ALLOWED = {
    "create_shot": (
        "Shots can't be created from Hiero in this project. "
        "They come from the BID import in ShotSync."
    ),
    "edit_shot": (
        "In this project the shot status, the description and the list of tasks "
        "can't be changed from Hiero."
    ),
}


def not_allowed_reason(target, action):
    """Por qué `action` no se puede hacer en este proyecto, o "" si se puede.

    ShotSync rechaza estas acciones en client, sea quien sea la persona. Se
    dice antes de intentarlo en vez de dejar que falle.
    """
    if target and target.mode == _ctx.MODE_CLIENT and target.backend == SHOTSYNC:
        return _NOT_ALLOWED.get(action, "")
    return ""
