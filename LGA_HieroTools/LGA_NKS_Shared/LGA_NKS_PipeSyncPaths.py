# -*- coding: utf-8 -*-
"""
____________________________________________________________________

  LGA_NKS_PipeSyncPaths v1.08 | Lega

  Helpers de rutas de PipeSync para LGA_HieroTools.
  Centraliza resolución de DB/cache por contexto (studio/client).

  IMPORTANTE: La ruta de la DB/cache se resuelve SIEMPRE a la instalación
  estándar de PipeSync (C:/Portable/LGA/PipeSync/...), nunca al CachePath
  guardado en config.secure. Ese CachePath puede apuntar a un build de
  desarrollo (C:/Portable/LGA_PipeSync_2/...) cuando se corrió el PipeSync de
  dev, y no queremos que HieroTools lea/escriba ahí.

  v1.08: known_shotsync_db_path(): la base de studio sin preguntarle a ShotSync.
  v1.07: Si ShotSync no contesta, su base se busca en todas las instalaciones
         conocidas. Antes solo en dos carpetas, y se veia como si no hubiera datos.
  v1.06: En client la base es la de la app que tiene el proyecto
         (LGA_NKS_ProjectBackend.client_db_path).
  v1.05: En ShotSync las rutas de las bases salen de get_session_paths(), que no
         frena la interfaz: antes cada resolución podía esperar ~0,8 s al CLI.
  v1.04: Suma C:/Portable/LGA/ShotSync y C:/Portable/LGA_PipeSync en las rutas
         Windows del runtime de ShotSync.
  v1.03: Expone rutas absolutas del runtime y scripts instalados de PipeSync;
         permite fijar el contexto de cada ruta durante una operación.
  v1.02: La cache del perfil client usa el layout instalado `PipeSync_Client/cacheClient`.
  v1.01: get_pipesync_db_path resuelve siempre a la instalación estándar e ignora
         el CachePath del config.secure (que podía apuntar al build de dev).
         Eliminados helpers de fallback (_legacy_cache_candidates, get_db_path).
  v1.00: Versión inicial - resolución de DB/cache y AltTPath por contexto.
____________________________________________________________________

"""

import os
import sys
from pathlib import Path

from LGA_NKS_ContextProfile import (
    BACKEND_SHOTSYNC,
    MODE_CLIENT,
    get_backend_mode,
    get_context_mode,
    get_shotsync_default_cache_dir,
    is_client_context,
    normalize_backend_mode,
    shotsync_studio_db_candidates,
)
from LGA_NKS_ProjectBackend import client_backend, client_db_path
from SecureConfig_Reader import read_secure_config


def _is_shotsync_active(backend=None):
    resolved_backend = (
        normalize_backend_mode(backend) if backend is not None else get_backend_mode()
    )
    return resolved_backend == BACKEND_SHOTSYNC


def _shotsync_db_path(filename="pipesync.db", exists=os.path.exists):
    """Resuelve DB de ShotSync con las rutas de `--session-info` y fallback a ContextProfile.

    Usa `get_session_paths()` y no `get_session_info()`: esta funcion corre en el
    hilo de la interfaz en cada click que abre una base, y la segunda espera al
    CLI (~0,8 s) cada vez que vence su cache de 30 s.
    """
    try:
        try:
            from LGA_NKS_Shared.LGA_NKS_ShotSyncCli import get_session_paths
        except ImportError:
            from LGA_NKS_ShotSyncCli import get_session_paths

        rutas = get_session_paths(context="studio")
        if filename == "pipesync.db" and rutas.get("db_path"):
            return os.path.normpath(rutas["db_path"])
        if filename == "pipesync_stats.db" and rutas.get("stats_db_path"):
            return os.path.normpath(rutas["stats_db_path"])
        if filename == "playlists.db" and rutas.get("playlists_db_path"):
            return os.path.normpath(rutas["playlists_db_path"])
        if rutas.get("cache_dir"):
            return os.path.normpath(str(Path(rutas["cache_dir"]) / filename))
    except Exception:
        pass

    # ShotSync no contesto o no esta: sirve la ultima base que haya bajado.
    return known_shotsync_db_path(filename, exists)


def known_shotsync_db_path(filename="pipesync.db", exists=os.path.exists):
    """La base de studio en las instalaciones conocidas, sin preguntarle a ShotSync.

    No reemplaza a get_pipesync_db_path(): la ruta que vale es la que dice
    ShotSync. Sirve para mostrar algo mientras contesta.
    """
    default_dir = get_shotsync_default_cache_dir()
    for base in shotsync_studio_db_candidates():
        candidate = Path(base).with_name(filename)
        if exists(str(candidate)):
            return os.path.normpath(str(candidate))
    return os.path.normpath(str(default_dir / filename))


def _installed_cache_dir():
    """Directorio de cache INSTALADO estándar de PipeSync Studio, por plataforma."""
    if sys.platform == "win32":
        return Path("C:/Portable/LGA/PipeSync/cache")
    if sys.platform == "darwin":
        return Path.home() / "Library" / "Caches" / "LGA" / "PipeSync"
    return Path.home() / ".cache" / "LGA" / "PipeSync"


def get_pipesync_db_path(filename="pipesync.db", mode=None, backend=None):
    """Devuelve la ruta de la DB para PipeSync o ShotSync segun el backend activo.

    En client la app sale del proyecto con el que se esta trabajando, igual que
    las claves y el servidor (LGA_NKS_ProjectBackend).
    """
    resolved_mode = (mode or get_context_mode() or "studio").strip().lower()
    if resolved_mode == MODE_CLIENT:
        app_backend = normalize_backend_mode(backend) if backend is not None else client_backend()
        return os.path.normpath(client_db_path(app_backend, filename))
    if _is_shotsync_active(backend=backend):
        return _shotsync_db_path(filename=filename)
    return os.path.normpath(str(_installed_cache_dir() / filename))


def _get_shotsync_runtime_paths(script_name, exists=os.path.isfile):
    """Devuelve (python, script) de ShotSync (instalado o dev) sin consultar PATH."""
    try:
        try:
            from LGA_NKS_Shared.LGA_NKS_ShotSyncCli import find_shotsync_binary
        except ImportError:
            from LGA_NKS_ShotSyncCli import find_shotsync_binary
        exe_path = find_shotsync_binary(exists=exists)
    except Exception:
        exe_path = None

    if sys.platform == "win32":
        roots = []
        if exe_path:
            roots.append(Path(exe_path).resolve().parent)
        roots.append(Path("C:/Portable/LGA/ShotSync"))
        roots.append(Path("C:/Portable/LGA_ShotSync"))
        local_app_data = str(os.getenv("LOCALAPPDATA") or "").strip()
        if local_app_data:
            roots.append(Path(local_app_data) / "Programs" / "LGA" / "ShotSync")
        roots.append(Path("C:/Portable/LGA_PipeSync"))
        roots.append(Path("C:/Portable/LGA_PipeSync_2"))

        for root in roots:
            script_path = root / "py_scr" / script_name
            if not exists(str(script_path)):
                continue
            python_candidates = [
                root / "python_runtime" / "windows" / "ShotSync_py.exe",
                root / "python_runtime" / "windows" / "python.exe",
            ]
            python_path = next((p for p in python_candidates if exists(str(p))), None)
            if python_path is not None:
                return os.path.normpath(str(python_path)), os.path.normpath(str(script_path))
    elif sys.platform == "darwin":
        resource_candidates = []
        if exe_path:
            resource_candidates.append(Path(exe_path).resolve().parents[1] / "Resources")
        resource_candidates.append(Path("/Applications/LGA ShotSync.app/Contents/Resources"))
        for resources in resource_candidates:
            script_path = resources / "py_scr" / script_name
            if not exists(str(script_path)):
                continue
            python_candidates = [
                resources / "python_runtime" / "macos" / "python3" / "ShotSync_py",
                resources / "python_runtime" / "macos" / "python3" / "bin" / "python3",
            ]
            python_path = next((p for p in python_candidates if exists(str(p))), None)
            if python_path is not None:
                return os.path.normpath(str(python_path)), os.path.normpath(str(script_path))
    else:
        raise FileNotFoundError("ShotSync no tiene runtime instalado soportado en esta plataforma.")

    raise FileNotFoundError("No se encontró el runtime o el script instalado de ShotSync.")


def get_pipesync_runtime_paths(script_name, exists=os.path.isfile, backend=None):
    """Devuelve (python, script) de la instalación (PipeSync o ShotSync), sin consultar el PATH."""
    if _is_shotsync_active(backend=backend):
        return _get_shotsync_runtime_paths(script_name, exists=exists)
    if sys.platform == "win32":
        root = Path("C:/Portable/LGA/PipeSync")
        python_candidates = [
            root / "python_runtime" / "windows" / "PipeSync_py.exe",
            root / "python_runtime" / "windows" / "python.exe",
        ]
        script_path = root / "py_scr" / script_name
    elif sys.platform == "darwin":
        resource_candidates = [
            Path("/Applications/LGA PipeSync.app/Contents/Resources"),
            Path("/Applications/PipeSync.app/Contents/Resources"),
        ]
        resources = next(
            (root for root in resource_candidates if exists(str(root / "py_scr" / script_name))),
            resource_candidates[0],
        )
        python_candidates = [
            resources / "python_runtime" / "macos" / "python3" / "PipeSync_py",
            resources / "python_runtime" / "macos" / "python3" / "bin" / "python3",
        ]
        script_path = resources / "py_scr" / script_name
    else:
        raise FileNotFoundError("PipeSync no tiene runtime instalado soportado en esta plataforma.")
    python_path = next((path for path in python_candidates if exists(str(path))), None)
    if python_path is None or not exists(str(script_path)):
        raise FileNotFoundError("No se encontró el runtime o el script instalado de PipeSync.")
    return os.path.normpath(str(python_path)), os.path.normpath(str(script_path))


def get_alt_work_root(default_root=None):
    if default_root is None:
        default_root = "N:\\" if is_client_context() else "T:\\"

    config = read_secure_config() or {}
    app_cfg = config.get("App", {}) if isinstance(config, dict) else {}
    raw_alt = str(app_cfg.get("AltTPath", "")).strip()
    if raw_alt:
        return os.path.normpath(raw_alt)
    return os.path.normpath(default_root)
