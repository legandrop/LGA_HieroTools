"""Una PC de mentira en contexto client, para los tests del backend por proyecto.

Arma en una carpeta temporal el APPDATA, el registro de apps LGA, la base local
y las claves client de PipeSync y de ShotSync. Ninguna prueba mira las
instalaciones reales de la maquina: las rutas fijas quedan apuntando a la
carpeta temporal.
"""

import base64
import json
import os
import sqlite3
import sys
import tempfile
from pathlib import Path
from unittest import mock

PACK = Path(__file__).resolve().parents[1]
for _path in (PACK, PACK / "LGA_NKS_Shared"):
    if str(_path) not in sys.path:
        sys.path.insert(0, str(_path))

import LGA_NKS_ProjectBackend as project_backend_plain
import LGA_NKS_ShotSyncCli as cli_plain
import LGA_NKS_Shared.LGA_NKS_ProjectBackend as project_backend
import LGA_NKS_Shared.LGA_NKS_ShotSyncCli as cli

PIPESYNC = project_backend.PIPESYNC
SHOTSYNC = project_backend.SHOTSYNC
FOLDERS = {PIPESYNC: "PipeSync_Client", SHOTSYNC: "ShotSync"}
# Hasta la 1.11 el lado client de ShotSync era ademas otra instalacion.
OLD_EDITION = "ShotSync_Client"
EXES = {PIPESYNC: "PipeSync_Client.exe", SHOTSYNC: "ShotSync.exe"}
PROFILES = {PIPESYNC: "PipeSyncClient", SHOTSYNC: "ShotSyncClient"}
KEY = b"clave-de-prueba"

SCHEMA = """
CREATE TABLE projects (id INTEGER PRIMARY KEY, project_name TEXT, project_sg_id INTEGER);
CREATE TABLE shots (id INTEGER PRIMARY KEY, shot_name TEXT, shot_sg_id INTEGER, project_id INTEGER);
CREATE TABLE tasks (id INTEGER PRIMARY KEY, shot_id INTEGER, task_type TEXT, task_id INTEGER,
                    task_status TEXT);
CREATE TABLE versions (id INTEGER PRIMARY KEY, task_id INTEGER, version_number INTEGER,
                       version_sg_id INTEGER, version_code TEXT, status TEXT, created_on TEXT);
CREATE TABLE version_notes (id INTEGER PRIMARY KEY, version_id INTEGER, note_sg_id INTEGER,
                            content TEXT, created_by TEXT, created_on TEXT);
"""


class ClientPC:
    """`with ClientPC() as pc:` deja el proceso en client, sin ninguna app instalada."""

    def __init__(self, mode="client"):
        self._tmp = tempfile.TemporaryDirectory()
        self.root = Path(self._tmp.name)
        self.appdata = self.root / "AppData"
        self.ini = self.root / "LGA_HieroTools_context.ini"
        (self.appdata / "LGA").mkdir(parents=True)
        self.set_mode(mode)
        self.old_edition = False
        installed = self.root / "instaladas"
        apps = {
            PIPESYNC: dict(
                project_backend._APPS[PIPESYNC],
                win_roots=(str(installed / FOLDERS[PIPESYNC]),),
                mac_bundle=str(self.root / "sin_app"),
            )
        }
        shotsync = {
            "WIN_EXES": (str(installed / FOLDERS[SHOTSYNC] / "ShotSync.exe"),),
            "OLD_CLIENT_WIN_EXES": (str(installed / OLD_EDITION / "ShotSync.exe"),),
            "WIN_DEV_EXES": (str(self.root / "repo" / "build" / "ShotSync.exe"),),
            "MAC_EXES": (),
            "OLD_CLIENT_MAC_EXES": (),
        }
        self._patches = [
            mock.patch.dict(
                os.environ,
                {
                    "APPDATA": str(self.appdata),
                    "LOCALAPPDATA": str(self.root / "LocalAppData"),
                    "LGA_HIEROTOOLS_CONTEXT_INI": str(self.ini),
                    "LGA_HIEROTOOLS_BACKEND": "",
                    "LGA_PIPESYNC_DB_CLIENT": "",
                    "LGA_SHOTSYNC_DB_CLIENT": "",
                    "SHOTSYNC_EXE": "",
                },
            ),
            # El modulo se carga con dos nombres: hay que correr las dos copias.
            mock.patch.dict(project_backend._APPS, apps),
            mock.patch.dict(project_backend_plain._APPS, apps),
            mock.patch.multiple(cli, **shotsync),
            mock.patch.multiple(cli_plain, **shotsync),
        ]

    def __enter__(self):
        for patch in self._patches:
            patch.start()
        self.refresh()
        return self

    def __exit__(self, *_exc):
        for patch in reversed(self._patches):
            patch.stop()
        self.refresh()
        self._tmp.cleanup()

    def set_mode(self, mode, backend=""):
        text = "[Context]\nmode = %s\n" % mode
        if backend:
            text += "[Backend]\nprovider = %s\n" % backend
        self.ini.write_text(text, encoding="utf-8")

    def refresh(self):
        state = project_backend._state
        state.apps = None
        state.projects.clear()
        state.buckets.clear()
        state.merged.clear()

    def folder(self, app):
        if app == SHOTSYNC and self.old_edition:
            return self.root / "instaladas" / OLD_EDITION
        return self.root / "instaladas" / FOLDERS[app]

    def db_path(self, app, name="pipesync.db"):
        return self.folder(app) / "cacheClient" / name

    def install_old_edition(self, projects=None):
        """La ShotSync del lado client que hasta la 1.11 se instalaba aparte."""
        self.old_edition = True
        try:
            self.install(SHOTSYNC, projects=projects)
        finally:
            self.old_edition = False

    def install_studio_shotsync(self, version="1.11"):
        """ShotSync instalada y abierta solo en studio: en client nadie la uso."""
        self.install(SHOTSYNC, register=False)
        self.register("ShotSync", self.folder(SHOTSYNC) / "ShotSync.exe", version)
        self.refresh()

    def register(self, name, exe, version="1.11"):
        (self.appdata / "LGA" / (name + ".json")).write_text(
            json.dumps(
                {"executable": str(exe), "installPath": str(Path(exe).parent), "version": version}
            ),
            encoding="utf-8",
        )

    def install(self, app, projects=None, buckets=None, config=None, register=True):
        """Instala una app. `projects` en None: todavia no hizo su primer sync."""
        folder = self.folder(app)
        folder.mkdir(parents=True, exist_ok=True)
        exe = folder / EXES[app]
        exe.write_bytes(b"")
        if register:
            self.register(PROFILES[app], exe, "1.11" if self.old_edition else "1.12")
        if projects is not None:
            self.write_projects(app, projects)
        if buckets is not None or config is not None:
            data = dict(config or {})
            data.setdefault("Wasabi", {})["ProjectBucketOverrides"] = dict(buckets or {})
            self.write_config(app, data)
        self.refresh()

    def write_projects(self, app, projects):
        path = self.db_path(app)
        path.parent.mkdir(parents=True, exist_ok=True)
        con = sqlite3.connect(str(path))
        con.executescript(SCHEMA)
        con.executemany(
            "INSERT INTO projects (project_name, project_sg_id) VALUES (?, ?)",
            [(name, 100 + index) for index, name in enumerate(projects)],
        )
        con.commit()
        con.close()

    def add_shot(self, app, shot, task="Comp", task_status="old", versions=()):
        """Un shot con una task. Los ids arrancan en 1 en las dos bases, a proposito:
        el mismo numero es otra cosa en cada servidor."""
        project = shot.split("_", 1)[0]
        con = sqlite3.connect(str(self.db_path(app)))
        project_id = con.execute(
            "SELECT id FROM projects WHERE project_name = ?", (project,)
        ).fetchone()[0]
        shot_id = con.execute(
            "INSERT INTO shots (shot_name, shot_sg_id, project_id) VALUES (?, 300, ?)",
            (shot, project_id),
        ).lastrowid
        task_id = con.execute(
            "INSERT INTO tasks (shot_id, task_type, task_id, task_status) VALUES (?, ?, 400, ?)",
            (shot_id, task, task_status),
        ).lastrowid
        con.executemany(
            "INSERT INTO versions (task_id, version_number, version_sg_id, version_code, status,"
            " created_on) VALUES (?, ?, 900, ?, 'old', ?)",
            [(task_id, number, code, created) for number, code, created in versions],
        )
        con.commit()
        con.close()

    def task_status(self, app, shot):
        con = sqlite3.connect(str(self.db_path(app)))
        row = con.execute(
            "SELECT t.task_status FROM tasks t JOIN shots s ON s.id = t.shot_id"
            " WHERE s.shot_name = ?", (shot,)
        ).fetchone()
        con.close()
        return row[0] if row else None

    def notes(self, app):
        """[(version, estado de esa version, texto)] de las notas de la base local."""
        con = sqlite3.connect(str(self.db_path(app)))
        rows = con.execute(
            "SELECT v.version_number, v.status, n.content FROM version_notes n"
            " JOIN versions v ON v.id = n.version_id"
        ).fetchall()
        con.close()
        return rows

    def write_config(self, app, data):
        folder = self.appdata / "LGA" / PROFILES[app]
        folder.mkdir(parents=True, exist_ok=True)
        (folder / ".key").write_bytes(KEY)
        raw = json.dumps(data).encode("utf-8")
        cipher = bytes(byte ^ KEY[i % len(KEY)] for i, byte in enumerate(raw))
        (folder / "config.secure").write_text(
            base64.b64encode(cipher).decode("ascii"), encoding="utf-8"
        )
