"""Una PC de mentira en contexto studio, con PipeSync, con ShotSync o con las dos.

Las bases viven en una carpeta temporal y traen lo que mira el pack: el último
sync y los proyectos. El CLI de ShotSync es un proceso simulado que contesta lo
que pida la prueba. Ninguna prueba mira las instalaciones reales de la máquina.
"""

import json
import os
import sqlite3
import subprocess
import sys
import tempfile
import time
from datetime import datetime, timezone
from pathlib import Path
from unittest import mock

PACK = Path(__file__).resolve().parents[1]
for _path in (PACK, PACK / "LGA_NKS_Shared"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import LGA_NKS_ContextProfile as ctx_plain
import LGA_NKS_LocalSync as local_sync_plain
import LGA_NKS_PipeSyncPaths as paths_plain
import LGA_NKS_Shared.LGA_NKS_ContextProfile as ctx
import LGA_NKS_Shared.LGA_NKS_LocalSync as local_sync
import LGA_NKS_Shared.LGA_NKS_PipeSyncPaths as paths

PIPESYNC = local_sync.PIPESYNC
SHOTSYNC = local_sync.SHOTSYNC
# La variable con la que antes se elegía la app. Tiene que dar lo mismo.
OLD_BACKEND_ENV = "LGA_HIEROTOOLS_BACKEND"
MINUTE = 60.0
DAY = 24 * 60 * MINUTE

SCHEMA = """
CREATE TABLE IF NOT EXISTS projects (id INTEGER PRIMARY KEY, project_name TEXT);
CREATE TABLE IF NOT EXISTS sync_status (id INTEGER PRIMARY KEY, sync_type TEXT, start_time TEXT,
                                        end_time TEXT, status TEXT);
"""


def utc_text(epoch):
    return datetime.fromtimestamp(epoch, timezone.utc).strftime("%Y-%m-%dT%H:%M:%SZ")


def write_base(path, age_sec, projects=("PROJA",)):
    """Deja en `path` una base sincronizada hace `age_sec` segundos."""
    path = Path(path)
    path.parent.mkdir(parents=True, exist_ok=True)
    con = sqlite3.connect(str(path))
    con.executescript(SCHEMA)
    when = utc_text(time.time() - age_sec)
    con.execute(
        "INSERT INTO sync_status (sync_type, start_time, end_time, status)"
        " VALUES ('flow_to_local', ?, ?, 'success')", (when, when)
    )
    con.execute("DELETE FROM projects")
    con.executemany("INSERT INTO projects (project_name) VALUES (?)", [(p,) for p in projects])
    con.commit()
    con.close()


def reset_local_sync():
    """Olvida todo lo que se supo de las bases, como al abrir NKS."""
    state = local_sync._state
    state.attempts.clear()
    state.data.clear()
    state.no_answer.clear()
    state.updating[:] = []
    state.listeners.clear()
    state.results.clear()
    state.opened_for = None


class FakeShotSync:
    """El CLI de ShotSync. `answer` es "" (sincroniza) o el código con el que falla."""

    def __init__(self, base_path):
        self.base_path = Path(base_path)
        self.answer = ""
        self.projects = ("PROJA",)
        self.calls = []
        self.delay = 0.0
        self.no_changes = False

    def __call__(self, cmd, **kwargs):
        args = list(cmd[1:])
        if "--cmd" not in args:
            raise AssertionError("La prueba no esperaba este pedido: %s" % args)
        context = args[args.index("--context") + 1]
        self.calls.append(
            dict(
                action=args[args.index("--cmd") + 1],
                context=context,
                env=kwargs["env"].get("SHOTSYNC_CONTEXT"),
                timeout=kwargs["timeout"],
                asked_ms=int(args[args.index("--timeout-ms") + 1]),
            )
        )
        if self.delay:
            time.sleep(self.delay)
        reply = {"ok": not self.answer, "action": "sync.run", "context": context}
        if self.answer:
            reply.update(error_code=self.answer, error="Texto de ShotSync para %s" % self.answer)
            if self.answer == "unknown_command":
                # Una ShotSync anterior a la 1.11 no dice de qué lado es.
                reply.pop("context")
                reply["http_status"] = 404
        else:
            write_base(self.base_path, 0, self.projects)
            reply["data"] = {"last_sync": utc_text(time.time()), "no_changes": self.no_changes}
        return subprocess.CompletedProcess(
            cmd, 1 if self.answer else 0, json.dumps(reply).encode("utf-8"), b""
        )


class StudioPC:
    """`with StudioPC(pipesync=<edad>, shotsync=<edad>) as pc:`. Sin edad, esa app no está."""

    def __init__(self, pipesync=None, shotsync=None, chosen="", installed=True, old_env=""):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.ini = self.root / "LGA_HieroTools_context.ini"
        self.old_env = old_env
        self.choose(chosen)
        self.pipesync_db = self.root / "PipeSync" / "cache" / "pipesync.db"
        self.shotsync_db = self.root / "ShotSync" / "cache" / "pipesync.db"
        self.exe = self.root / "ShotSync" / "ShotSync.exe"
        if pipesync is not None:
            write_base(self.pipesync_db, pipesync)
        if shotsync is not None:
            write_base(self.shotsync_db, shotsync)
        if installed:
            self.exe.parent.mkdir(parents=True, exist_ok=True)
            self.exe.write_bytes(b"")
        self.app_open = False  # la ventana de ShotSync
        self.cli = FakeShotSync(self.shotsync_db)
        self._patches = [
            mock.patch.dict(
                os.environ,
                {
                    "APPDATA": str(self.root / "AppData"),
                    "LOCALAPPDATA": str(self.root / "LocalAppData"),
                    ctx.ENV_CONTEXT_INI: str(self.ini),
                    OLD_BACKEND_ENV: self.old_env,
                },
            ),
            mock.patch("subprocess.run", self.cli),
        ]
        # Los módulos se cargan con dos nombres: hay que correr las dos copias.
        for module in (ctx, ctx_plain):
            self._patches += [
                mock.patch.object(
                    module, "_fixed_shotsync_db_candidates", lambda: iter([self.shotsync_db])
                ),
                mock.patch.object(module, "_default_cache_dir", self._cache_dir),
            ]
        for module in (paths, paths_plain):
            self._patches += [
                mock.patch.object(module, "_installed_cache_dir", lambda: self.pipesync_db.parent),
                mock.patch.object(
                    module, "_shotsync_db_path", lambda filename="pipesync.db", **_k: str(
                        self.shotsync_db.with_name(filename))
                ),
            ]
        for module in (local_sync, local_sync_plain):
            self._patches += [
                mock.patch.object(module, "find_shotsync_for_data", self._find_exe),
                mock.patch.object(module, "is_app_open", lambda *_a: self.app_open),
            ]
        for name in ("LGA_NKS_ShotSyncCli", "LGA_NKS_Shared.LGA_NKS_ShotSyncCli"):
            self._patches.append(mock.patch(name + ".find_shotsync_binary", self._find_exe))

    def _cache_dir(self, mode=None, backend=None):
        return (self.shotsync_db if backend == SHOTSYNC else self.pipesync_db).parent

    def _find_exe(self, *_args, **_kwargs):
        return str(self.exe) if self.exe.is_file() else None

    def __enter__(self):
        for patch in self._patches:
            patch.start()
        reset_local_sync()
        return self

    def __exit__(self, *_exc):
        for patch in reversed(self._patches):
            patch.stop()
        reset_local_sync()
        self._tmp.cleanup()

    def choose(self, backend):
        """Lo que dejaba escrito el botón PipeSync | ShotSync del Projects Panel."""
        text = "[Context]\nmode = studio\n"
        if backend:
            text += "[Backend]\nprovider = %s\n" % backend
        self.ini.write_text(text, encoding="utf-8")

    def refresh(self, max_age_sec=local_sync.PANEL_MAX_AGE_SEC, by_user=False):
        """Un refresco entero, sin hilos ni Qt: mirar, sincronizar si hace falta y aplicar."""
        data = local_sync._collect(
            ctx.MODE_STUDIO, local_sync.uses_shotsync(), max_age_sec, by_user
        )
        local_sync._apply(data)
        return data
