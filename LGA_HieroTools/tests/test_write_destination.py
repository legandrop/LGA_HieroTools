# -*- coding: utf-8 -*-
"""A qué servidor llega lo que escribe cada herramienta, corrida entera.

En studio todo va a ShotSync y nada a Flow ni a PipeSync. En client, un proyecto de
ShotSync tampoco llega a Flow, y el que sigue en Flow va sólo a Flow. Se simulan el
proceso de ShotSync, el conector del Push y la conexión a Flow: no sale nada a la red.
"""

import json
import platform
import subprocess
import sys
import types
import unittest
from contextlib import ExitStack, contextmanager
from pathlib import Path
from unittest import mock

sys.path.insert(0, str(Path(__file__).resolve().parent))

import test_shotsync_flows as flows
import test_client_panels as client
from client_pc import PIPESYNC, SHOTSYNC, ClientPC
from fake_flow import FakeShotgun
from studio_pc import MINUTE, StudioPC

import LGA_NKS_PipeSyncEvents as events_plain
import LGA_NKS_Shared.LGA_NKS_PipeSyncEvents as events
import LGA_NKS_Shared.LGA_NKS_ProjectBackend as pb
import LGA_NKS_Shared.LGA_NKS_ShotSyncCli as cli
import LGA_NKS_Flow_S3_Panel_py.LGA_NKS_ShotSync_Shots as shotsync_shots

platform.system()  # la primera vez lanza un proceso, y acá subprocess.run se reemplaza

FOLDERS_DONE = ({"created": [], "existing": ["Comp"], "failed": []}, [])


class Servers:
    """Los dos servidores, simulados. Anota cada escritura en `flow` o en `shotsync`."""

    READS = ("project.list", "project.inspect", "people.list", "version.list_for_task", "session.info")

    def __init__(self, project):
        self.project = project
        self.shot = project + "_010_020"
        self.created = []
        self.shotsync, self.push_to_flow, self.logins, self.launched, self.channels = [], [], [], [], []
        ref = {"type": "Project", "id": 10}
        shot = {"type": "Shot", "id": 300}
        self.sg = FakeShotgun(
            projects=[{"type": "Project", "id": 10, "name": project, "users": []}],
            sequences=[{"type": "Sequence", "id": 20, "code": "010", "project": ref}],
            shots=[{"type": "Shot", "id": 300, "code": self.shot, "description": "", "sg_status_list": "ready",
                    "sg_prioridad": None, "project": ref}],
            tasks=[{"type": "Task", "id": 400, "content": "Comp", "sg_status_list": "wip", "task_assignees": [],
                    "task_reviewers": [], "entity": shot, "project": ref}],
            users=[{"type": "HumanUser", "id": 55, "name": "Ana Artista", "sg_status_list": "act", "projects": [ref]}],
            steps=[{"type": "Step", "id": 70, "code": code} for code in ("Comp", "Compo", "Roto", "Cleanup")],
        )

    def login(self, *args, **_kwargs):
        self.logins.append(args)
        return self.sg

    def no_network(self, _socket, address):
        raise AssertionError("La prueba quiso salir a la red: %s" % (address,))

    @property
    def flow(self):
        sg = self.sg
        done = [("update", kind, number, *fields) for kind, number, fields in sg.updates] + [("create", c[0]) for c in sg.creates]
        done += [("delete",) + d for d in sg.deletes] + [("upload", u[0]) for u in sg.uploads]
        return done + [("thumbnail", t[0]) for t in sg.thumbnails] + self.push_to_flow

    def _answer(self, action, payload):
        if action == "project.list":
            return {"projects": [{"id": 10, "name": self.project, "code": self.project}]}
        if action == "people.list":
            return {"people": [{"id": 55, "name": "Ana Artista", "project_ids": []}]}
        if action == "version.list_for_task":
            return {"versions": [{"id": 900, "code": self.shot + "_comp_v005"}]}
        if action == "project.inspect":
            shots = [{"id": 300, "sequence_id": 20, "code": self.shot}]
            tasks = [{"id": 400, "shot_id": 300, "content": "Comp", "status": "wip"}]
            return {
                "project": {"id": 10, "name": self.project, "code": self.project},
                "sequences": [{"id": 20, "code": "010"}], "shots": shots + self.created, "tasks": tasks,
                "task_people": [], "people": [{"id": 55, "name": "Ana Artista"}],
            }
        if action == "shot.create":
            self.created.append({"id": 301, "sequence_id": 20, "code": payload["code"]})
            return {"id": 301}
        return {"id": 777, "r2_key": "clave"}

    def run(self, cmd, **kwargs):
        cmd = [str(part) for part in cmd]
        if cmd[1].endswith("LGA_NKS_Flow_Push_connector.py"):
            self.push_to_flow.append(("push", cmd[2]))
            reply = {"success": True, "applied": {"task_status": True, "note": True}, "flow_ids": {"task_id": 400}}
            return subprocess.CompletedProcess(cmd, 0, json.dumps(reply), "")
        side = kwargs["env"]["SHOTSYNC_CONTEXT"]
        if "--cmd" in cmd:
            action = cmd[cmd.index("--cmd") + 1]
        else:
            action = "upload" if "--upload-file" in cmd else "session.info"
        payload = json.loads(cmd[cmd.index("--payload-json") + 1]) if "--payload-json" in cmd else {}
        if action not in self.READS:
            self.shotsync.append((action, side))
        reply = {"ok": True, "action": action, "context": side, "data": self._answer(action, payload)}
        return subprocess.CompletedProcess(cmd, 0, json.dumps(reply).encode("utf-8"), b"")

    def send(self, name, _data):
        self.channels.append(name)
        return True, ""


class Tools:
    """Las siete acciones que escriben. Cada una corre entera, sin ventana."""

    ASSIGNEES = ("assign", "clear")

    def __init__(self, servers, folder, side):
        self.servers, self.side = servers, side
        self.project = servers.project
        self.image = folder / "captura.jpg"
        self.image.write_bytes(b"jpg")
        self.modules = {}
        for key, base, name in (
            ("push", flows.REV_DIR, "LGA_NKS_Flow_Push"), ("priority", flows.S3_DIR, "LGA_NKS_Flow_ShotPriority"),
            ("thumb", flows.S3_DIR, "LGA_NKS_Flow_UpdateThumb"), ("create", flows.S3_DIR, "LGA_NKS_Flow_CreateShot"),
            ("modify", flows.S3_DIR, "LGA_NKS_Flow_ModifyShot"), ("assign", flows.ASSIGN_DIR, "LGA_NKS_Flow_Assign_Assignee"),
            ("clear", flows.ASSIGN_DIR, "LGA_NKS_Flow_Clear_Assignees"),
        ):
            self.modules[key] = flows._load_module("destination_" + key, base / (name + ".py"))
        self.path = str(folder / ("VFX-" + self.project) / "010" / servers.shot / "Comp" / "4_publish" / (servers.shot + "_comp_v005") / (servers.shot + "_comp_v005_%04d.exr"))

    @property
    def target(self):
        return pb.resolve_project_backend(self.project)

    def clip(self, shot=None):
        shot = shot or self.servers.shot
        return {
            "project_name": self.project, "shot_code": shot, "base_name": shot + "_comp_v005",
            "file_path": self.path.replace(self.servers.shot, shot), "project_backend": self.target,
        }

    def _run(self, worker):
        said = []
        worker.signals.error.connect(lambda text: said.append(("error", text)))
        worker.signals.finished.connect(lambda ok, text: said.append((ok, text)))
        worker.run()
        return said

    def push(self):
        name = self.servers.shot + "_comp_v005"
        worker = self.modules["push"].Worker(
            "Corrections", message="nota", base_name=name, original_file_name=name + "_%04d.exr", file_path=self.path,
        )
        worker.review_images = [str(self.image)]
        errors = []
        worker.signals.error.connect(errors.append)
        with mock.patch.object(self.modules["push"].Worker, "apply_xyplorer_tag"):
            worker.run()
        return [(not errors, str(errors))]

    def priority(self):
        module, said = self.modules["priority"], []
        with mock.patch.object(module, "show_info", lambda *a: said.append((True, a[-1]))), \
             mock.patch.object(module, "show_warning", lambda *a: said.append((False, a[-1]))), \
             pb.project_scope(self.target):
            module._toggle_priority([self.clip()])
        return said

    def _upload(self, target):
        module, said = self.modules["thumb"], []
        worker = module.UploadThumbWorker(
            300, str(self.image), target, self.servers.shot, self.project, self.target
        )
        worker.signals.finished.connect(lambda ok, text: said.append((ok, text)))
        worker.run()
        return said

    def thumb(self):
        return self._upload(self.modules["thumb"].TARGET_THUMBNAIL)

    def slate(self):
        return self._upload(self.modules["thumb"].TARGET_SLATE_FRAME)

    def _config(self, **tasks):
        return {
            "sequence_name": "010", "description": "nueva", "shot_status": "progre", "high_priority": True,
            "tasks": {
                name: {"enabled": True, "task_status": status, "reviewers": {}, "copy_description": True, "estimated_days": 1}
                for name, status in tasks.items()
            },
        }

    def create(self):
        return self._run(self.modules["create"].CreateShotWorker(
            None, self._config(Comp="ready"), [self.clip(self.project + "_010_030")], str(self.image), self.side
        ))

    def modify(self):
        shot = {"id": 300, "code": self.servers.shot, "sg_status_list": "ready", "sg_prioridad": None}
        tasks = [{"id": 400, "content": "Comp", "sg_status_list": "wip", "task_reviewers": []}]
        return self._run(self.modules["modify"].ModifyShotWorker(
            self._config(Comp="corr", Roto="ready"), self.clip(), shot, tasks, 10, "vieja", str(self.image)
        ))

    def assign(self):
        return self._run(self.modules["assign"].AssignSelectedTasksWorker(
            self.project, self.servers.shot, "Ana Artista", [{"id": 400, "name": "Comp", "assignees": []}], self.side
        ))

    def clear(self):
        return self._run(self.modules["clear"].ClearSelectedTasksWorker(
            self.project, self.servers.shot, [{"id": 400, "name": "Comp"}], self.side
        ))


@contextmanager
def tools_on(pc, project, side):
    servers = Servers(project)
    cli.invalidate_session_cache()
    folder = pc.root / "trabajo"
    folder.mkdir()
    with ExitStack() as stack:
        stack.enter_context(mock.patch("subprocess.run", servers.run))
        stack.enter_context(mock.patch("subprocess.Popen", lambda cmd, **_kw: servers.launched.append(cmd)))
        stack.enter_context(mock.patch("socket.socket.connect", servers.no_network))
        for module in (events, events_plain):
            stack.enter_context(mock.patch.object(module, "_send_windows", servers.send))
            stack.enter_context(mock.patch.object(module, "_send_unix", servers.send))
        tools = Tools(servers, folder, side)
        # Modify Shot toma el ShotGridManager de Create Shot: se reemplaza en la librería.
        for name, module in list(sys.modules.items()):
            if name.split(".")[-1] == "shotgun_api3" and hasattr(module, "Shotgun"):
                stack.enter_context(mock.patch.object(module, "Shotgun", servers.login))
        for module in list(tools.modules.values()) + [shotsync_shots]:
            if hasattr(module, "create_folders_for_shot_tasks"):
                stack.enter_context(mock.patch.object(module, "create_folders_for_shot_tasks", lambda *_a: FOLDERS_DONE))
        for key in Tools.ASSIGNEES:
            for name, value in (
                ("find_user_by_name", lambda _name: {}), ("run_post_flow_saga", lambda *_a: {"status": "complete"}),
            ):
                if hasattr(tools.modules[key], name):
                    stack.enter_context(mock.patch.object(tools.modules[key], name, value))
        yield tools, servers


class DestinationTest(unittest.TestCase):
    def assert_ok(self, name, said):
        self.assertTrue(said and all(ok is True for ok, _text in said), (name, said))


class Studio(DestinationTest):
    ALL = ("push", "priority", "thumb", "slate", "create", "modify", "assign", "clear")

    def run_all(self, before=lambda pc: None):
        """Corre todo en una PC con PipeSync instalado y con sus claves de Flow."""
        with StudioPC(pipesync=5 * MINUTE, shotsync=5 * MINUTE) as pc:
            profile = pc.root / "AppData" / "LGA" / "PipeSync"
            with mock.patch.dict("client_pc.PROFILES", {PIPESYNC: "PipeSync"}):
                ClientPC.write_config(
                    types.SimpleNamespace(appdata=pc.root / "AppData"), PIPESYNC,
                    {"Flow": {"Url": "https://wanka.shotgrid.autodesk.com", "Login": "x@y.z", "Password": "p"}},
                )
            before(profile)
            seen = self.pipesync_files(pc)
            with tools_on(pc, "PROJB", "studio") as (tools, servers):
                for name in self.ALL:
                    with self.subTest(tool=name):
                        del servers.shotsync[:]
                        self.assert_ok(name, getattr(tools, name)())
                        self.assertTrue(servers.shotsync, name)
                        self.assertEqual({side for _action, side in servers.shotsync}, {"studio"})
                        self.assertEqual((servers.flow, servers.logins, servers.launched), ([], [], []))
                        self.assertEqual(self.pipesync_files(pc), seen)
            self.assertEqual({name for name in servers.channels if "PipeSync" in name}, set())

    @staticmethod
    def pipesync_files(pc):
        return {
            str(path.relative_to(pc.root)): path.read_bytes()
            for path in pc.root.rglob("*") if path.is_file() and "PipeSync" in path.parts
        }

    def test_todo_va_a_shotsync_y_nada_a_flow_ni_a_pipesync(self):
        self.run_all()

    def test_lo_que_dejo_la_copia_anterior_ni_se_corre_ni_se_toca(self):
        def leftovers(profile):
            folder = profile / "reverse_flow_backup"
            (folder / "jobs").mkdir(parents=True)
            (folder / "jobs" / "a1.json").write_text('{"op": "push", "payload": {}}', encoding="utf-8")
            (folder / "copy_failures.json").write_text('{"count": 3, "shot": "PROJB_010_020"}', encoding="utf-8")

        self.run_all(leftovers)


class Client(client.TwoAppsTest, DestinationTest):
    def test_un_proyecto_de_shotsync_no_llega_a_flow(self):
        with tools_on(self.pc, "PROJB", "client") as (tools, servers):
            for name in ("push", "priority", "thumb", "modify"):
                with self.subTest(tool=name):
                    del servers.shotsync[:]
                    self.assert_ok(name, getattr(tools, name)())
                    self.assertEqual({side for _action, side in servers.shotsync}, {"client"})
                    self.assertEqual((servers.flow, servers.logins, servers.launched), ([], [], []))
            self.assertEqual(set(servers.channels), {"ShotSync_Events_Client"})

    def test_el_proyecto_que_sigue_en_flow_va_solo_a_flow(self):
        expected = {
            "push": [("push", "execute_full_push")],
            "priority": [("update", "Shot", 300, "sg_prioridad")],
            "thumb": [("thumbnail", "Shot")],
            "slate": [("upload", "Shot")],
            "create": [("create", "Shot"), ("create", "Task"), ("thumbnail", "Shot")],
            "modify": [
                ("update", "Shot", 300, "description"), ("update", "Shot", 300, "sg_status_list"),
                ("update", "Shot", 300, "sg_prioridad"), ("update", "Task", 400, "sg_status_list"),
                ("update", "Task", 400, "sg_description"), ("update", "Task", 400, "task_reviewers"),
                ("create", "Task"), ("thumbnail", "Shot"),
            ],
        }
        for name, writes in expected.items():
            folder = self.pc.root / "trabajo"
            if folder.exists():
                folder.rename(self.pc.root / ("trabajo_antes_de_" + name))
            with self.subTest(tool=name), tools_on(self.pc, "PROJA", "client") as (tools, servers):
                said = getattr(tools, name)()
                # update_task_description() de Flow escribe y no dice si anduvo, y
                # Modify Shot lo cuenta como parcial. Acá importa qué se escribió.
                if name != "modify":
                    self.assert_ok(name, said)
                found = [w for w in servers.flow if w[:2] != ("update", "Task") or w[2] == 400]
                self.assertEqual(sorted(map(str, found)), sorted(map(str, writes)))
                self.assertEqual((servers.shotsync, servers.launched), ([], []))
                self.assertLessEqual(set(servers.channels), {"PipeSync_Events_Client"})

    def test_cambiar_de_lado_con_la_ventana_de_asignados_abierta_no_escribe(self):
        # Las tasks se eligieron en studio, con ids de ShotSync: en el Flow de client son otras.
        with tools_on(self.pc, "PROJA", "studio") as (tools, servers):
            for name in Tools.ASSIGNEES:
                with self.subTest(tool=name):
                    said = getattr(tools, name)()
                    self.assertEqual(said[0][0], "error")
                    self.assertIn("context changed before the operation", said[0][1])
                    self.assertEqual((servers.flow, servers.shotsync), ([], []))


if __name__ == "__main__":
    unittest.main()
