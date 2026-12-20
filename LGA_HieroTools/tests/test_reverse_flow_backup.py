# -*- coding: utf-8 -*-
"""
Pruebas unitarias para LGA_NKS_Flow_ReverseBackup (espejo inverso ShotSync -> Flow).

Usa un cliente Flow simulado (cero llamadas de red) para verificar:
  - push sobre shot/task/version existente: actualiza Task.sg_status_list,
    Version.sg_status_list, crea Note con recipients y sube adjuntos staged,
    notifica PipeSync_Events (backend='pipesync') y nunca dispara enqueue_dual_write.
  - push sobre version o shot solo en ShotSync: registra partial/skipped sin error.
  - assign_assignee (usuario existente vs solo ShotSync).
  - clear_assignees, shot_priority, shot_media (thumb y slate_frame).
  - create_shot (con lookup de Step y thumbnail staged).
  - modify_shot (delete/create/update tasks, descripcion shot+tasks, prioridad, thumbnail).
  - Staging sincrono antes de borrar temp_files y limpieza de staging/<uuid>/.
  - Guardias: client context, SHOTSYNC_REVERSE_FLOW_DISABLE, reverse_flow_override.json,
    dominio de Flow no permitido, y proteccion contra lanzar Nuke16.0.exe.
"""

import json
import os
from pathlib import Path
import sys
import tempfile
import unittest
from unittest import mock

REPO_ROOT = Path(__file__).resolve().parents[1]
SHARED_DIR = REPO_ROOT / "LGA_NKS_Shared"
for _p in (str(REPO_ROOT), str(SHARED_DIR)):
    if _p not in sys.path:
        sys.path.insert(0, _p)

import LGA_NKS_Shared.LGA_NKS_Flow_ReverseBackup as rb


class _FakeShotgun:
    def __init__(self, *, projects=None, shots=None, tasks=None, versions=None, users=None, steps=None, sequences=None):
        self.projects = list(projects or [])
        self.shots = list(shots or [])
        self.tasks = list(tasks or [])
        self.versions = list(versions or [])
        self.users = list(users or [])
        self.steps = list(steps or [])
        self.sequences = list(sequences or [])
        self.notes = []
        self.updates = []
        self.creates = []
        self.deletes = []
        self.uploads = []
        self.thumbnails = []
        self._next_id = 9000

    def _new_id(self):
        self._next_id += 1
        return self._next_id

    def _table(self, entity):
        return {
            "Project": self.projects,
            "Shot": self.shots,
            "Task": self.tasks,
            "Version": self.versions,
            "HumanUser": self.users,
            "Step": self.steps,
            "Sequence": self.sequences,
            "Note": self.notes,
        }.get(entity, [])

    def _matches(self, row, filters):
        for field, op, val in filters or []:
            if op != "is":
                return False
            actual = row.get(field)
            if isinstance(val, dict) and "id" in val:
                if not isinstance(actual, dict) or actual.get("id") != val.get("id"):
                    return False
            else:
                if actual != val:
                    return False
        return True

    def find(self, entity, filters, fields=None):
        return [dict(r) for r in self._table(entity) if self._matches(r, filters)]

    def find_one(self, entity, filters, fields=None):
        rows = self.find(entity, filters, fields)
        return rows[0] if rows else None

    def create(self, entity, data):
        row = dict(data)
        row["id"] = self._new_id()
        row["type"] = entity
        self._table(entity).append(row)
        self.creates.append((entity, dict(data), row["id"]))
        return row

    def update(self, entity, entity_id, data):
        self.updates.append((entity, int(entity_id), dict(data)))
        for row in self._table(entity):
            if int(row.get("id") or 0) == int(entity_id):
                row.update(data)
                return dict(row)
        return {"id": int(entity_id), **data}

    def delete(self, entity, entity_id):
        self.deletes.append((entity, int(entity_id)))
        tbl = self._table(entity)
        for i, row in enumerate(tbl):
            if int(row.get("id") or 0) == int(entity_id):
                tbl.pop(i)
                return True
        return False

    def upload(self, entity, entity_id, path, field_name=None, display_name=None):
        assert os.path.isfile(path), f"Missing upload file: {path}"
        self.uploads.append((entity, int(entity_id), path, field_name, display_name))
        return 1

    def upload_thumbnail(self, entity, entity_id, path):
        assert os.path.isfile(path), f"Missing thumbnail file: {path}"
        self.thumbnails.append((entity, int(entity_id), path))
        return 1


def _seed_base_sg():
    proj = {"type": "Project", "id": 10, "name": "PROJA", "users": []}
    seq = {"type": "Sequence", "id": 20, "code": "101", "project": {"type": "Project", "id": 10}}
    shot = {
        "type": "Shot",
        "id": 30,
        "code": "PROJA_101_010",
        "description": "old desc",
        "sg_status_list": "ip",
        "sg_prioridad": None,
        "sg_sequence": {"type": "Sequence", "id": 20},
        "project": {"type": "Project", "id": 10},
    }
    task = {
        "type": "Task",
        "id": 40,
        "content": "Comp",
        "sg_status_list": "wip",
        "task_assignees": [],
        "task_reviewers": [],
        "entity": {"type": "Shot", "id": 30},
        "project": {"type": "Project", "id": 10},
    }
    ver = {
        "type": "Version",
        "id": 50,
        "code": "PROJA_101_010_comp_v003",
        "sg_status_list": "rev",
        "entity": {"type": "Shot", "id": 30},
        "sg_task": {"type": "Task", "id": 40},
        "project": {"type": "Project", "id": 10},
    }
    user = {
        "type": "HumanUser",
        "id": 60,
        "name": "Legacy Artist",
        "email": "legacy@wanka.tv",
        "login": "legacy",
        "sg_status_list": "act",
        "projects": [],
    }
    step = {"type": "Step", "id": 70, "short_name": "cmp"}
    return _FakeShotgun(
        projects=[proj],
        sequences=[seq],
        shots=[shot],
        tasks=[task],
        versions=[ver],
        users=[user],
        steps=[step],
    )


class ReverseFlowBackupWorkerTests(unittest.TestCase):
    def setUp(self):
        self.tmp = tempfile.TemporaryDirectory()
        self.state_dir = Path(self.tmp.name) / "state"
        self.log_dir = Path(self.tmp.name) / "logs"

    def tearDown(self):
        self.tmp.cleanup()

    def _read_logs(self):
        log_path = self.log_dir / "shotsync_reverse_flow_backup.jsonl"
        if not log_path.is_file():
            return []
        return [
            json.loads(line)
            for line in log_path.read_text(encoding="utf-8").splitlines()
            if line.strip()
        ]

    def test_push_updates_task_version_note_attachments_and_notifies_without_dual_write(self):
        sg = _seed_base_sg()
        events = []
        img = Path(self.tmp.name) / "annot_0010.jpg"
        img.write_bytes(b"fakejpg")

        worker = rb.ReverseFlowBackupWorker(
            sg=sg,
            state_dir=self.state_dir,
            log_dir=self.log_dir,
            notifier=lambda tid, st: events.append((tid, st)),
        )
        res = worker.execute_job(
            {
                "op": "push",
                "payload": {
                    "project_name": "PROJA",
                    "shot_code": "PROJA_101_010",
                    "task_name": "Comp",
                    "version_code": "PROJA_101_010_comp_v003",
                    "sg_status": "corr",
                    "version_status": "vwd",
                    "message": "Ajustar borde",
                    "recipients": [{"email": "legacy@wanka.tv", "login": "legacy", "name": "Legacy Artist"}],
                    "review_images": [str(img)],
                    "extra_images": [],
                },
                "staged_files": {str(img): str(img)},
            }
        )
        self.assertEqual(res["status"], "ok")
        self.assertIn(("Task", 40, {"sg_status_list": "corr"}), sg.updates)
        self.assertIn(("Version", 50, {"sg_status_list": "vwd"}), sg.updates)
        self.assertEqual(events, [(40, "corr")])
        self.assertEqual(len(sg.notes), 1)
        self.assertEqual(sg.notes[0]["addressings_to"], [{"type": "HumanUser", "id": 60}])
        self.assertEqual(len(sg.uploads), 1)
        self.assertEqual(sg.uploads[0][3], "attachments")

    def test_push_skips_shotsync_only_shot_and_marks_partial_for_missing_version(self):
        sg = _seed_base_sg()
        worker = rb.ReverseFlowBackupWorker(sg=sg, state_dir=self.state_dir, log_dir=self.log_dir, notifier=lambda *_: None)

        res_missing_shot = worker.execute_job(
            {
                "op": "push",
                "payload": {
                    "project_name": "PROJA",
                    "shot_code": "PROJA_999_999",
                    "task_name": "Comp",
                    "version_code": "PROJA_999_999_comp_v001",
                    "sg_status": "corr",
                },
            }
        )
        self.assertEqual(res_missing_shot["status"], "skipped")
        self.assertEqual(res_missing_shot["reason"], "shot_not_in_flow")

        res_missing_ver = worker.execute_job(
            {
                "op": "push",
                "payload": {
                    "project_name": "PROJA",
                    "shot_code": "PROJA_101_010",
                    "task_name": "Comp",
                    "version_code": "PROJA_101_010_comp_v099",
                    "sg_status": "corr",
                    "version_status": "vwd",
                },
            }
        )
        self.assertEqual(res_missing_ver["status"], "partial")
        self.assertEqual(res_missing_ver["reason"], "version_not_in_flow")
        self.assertIn(("Task", 40, {"sg_status_list": "corr"}), sg.updates)
        self.assertFalse(any(u[0] == "Version" for u in sg.updates))

    def test_assign_assignee_legacy_vs_shotsync_only_user(self):
        sg = _seed_base_sg()
        worker = rb.ReverseFlowBackupWorker(sg=sg, state_dir=self.state_dir, log_dir=self.log_dir)

        res_ok = worker.execute_job(
            {
                "op": "assign_assignee",
                "payload": {
                    "project_name": "PROJA",
                    "shot_code": "PROJA_101_010",
                    "user_email": "legacy@wanka.tv",
                    "user_login": "legacy",
                    "user_name": "Legacy Artist",
                    "task_names": ["Comp"],
                },
            }
        )
        self.assertEqual(res_ok["status"], "ok")
        self.assertIn(("Project", 10, {"users": [{"type": "HumanUser", "id": 60}]}), sg.updates)
        self.assertIn(("Task", 40, {"task_assignees": [{"type": "HumanUser", "id": 60}]}), sg.updates)

        res_skip = worker.execute_job(
            {
                "op": "assign_assignee",
                "payload": {
                    "project_name": "PROJA",
                    "shot_code": "PROJA_101_010",
                    "user_email": "newartist@wanka.tv",
                    "user_login": "newartist",
                    "user_name": "New Artist",
                    "task_names": ["Comp"],
                },
            }
        )
        self.assertEqual(res_skip["status"], "skipped")
        self.assertEqual(res_skip["reason"], "user_not_in_flow")

    def test_clear_priority_media_create_and_modify_shot(self):
        sg = _seed_base_sg()
        sg.tasks[0]["task_assignees"] = [{"type": "HumanUser", "id": 60}]
        img = Path(self.tmp.name) / "thumb.jpg"
        img.write_bytes(b"imgdata")
        worker = rb.ReverseFlowBackupWorker(sg=sg, state_dir=self.state_dir, log_dir=self.log_dir)

        self.assertEqual(
            worker.execute_job(
                {
                    "op": "clear_assignees",
                    "payload": {"project_name": "PROJA", "shot_code": "PROJA_101_010", "task_names": ["Comp"]},
                }
            )["status"],
            "ok",
        )
        self.assertIn(("Task", 40, {"task_assignees": []}), sg.updates)

        self.assertEqual(
            worker.execute_job(
                {
                    "op": "shot_priority",
                    "payload": {"items": [{"project_name": "PROJA", "shot_code": "PROJA_101_010", "priority": 1}]},
                }
            )["status"],
            "ok",
        )
        self.assertIn(("Shot", 30, {"sg_prioridad": "high"}), sg.updates)

        self.assertEqual(
            worker.execute_job(
                {
                    "op": "shot_media",
                    "payload": {"project_name": "PROJA", "shot_code": "PROJA_101_010", "kind": "thumb", "image_path": str(img)},
                    "staged_files": {str(img): str(img)},
                }
            )["status"],
            "ok",
        )
        self.assertEqual(
            worker.execute_job(
                {
                    "op": "shot_media",
                    "payload": {"project_name": "PROJA", "shot_code": "PROJA_101_010", "kind": "slate_frame", "image_path": str(img)},
                    "staged_files": {str(img): str(img)},
                }
            )["status"],
            "ok",
        )
        self.assertEqual(len(sg.thumbnails), 1)
        self.assertEqual(sg.uploads[-1][3], "sg_slate_frame")

        res_create = worker.execute_job(
            {
                "op": "create_shot",
                "payload": {
                    "project_name": "PROJA",
                    "sequence_name": "101",
                    "shot_code": "PROJA_101_020",
                    "description": "new shot",
                    "shot_status": "ready",
                    "priority": 1,
                    "tasks": [{"name": "Comp", "step_code": "cmp", "status": "noread", "description": "new shot"}],
                    "thumbnail_path": str(img),
                },
                "staged_files": {str(img): str(img)},
            }
        )
        self.assertEqual(res_create["status"], "ok")
        task_creates = [c for c in sg.creates if c[0] == "Task" and c[1].get("content") == "Comp"]
        self.assertEqual(task_creates[-1][1].get("step"), {"type": "Step", "id": 70})

        res_mod = worker.execute_job(
            {
                "op": "modify_shot",
                "payload": {
                    "project_name": "PROJA",
                    "shot_code": "PROJA_101_010",
                    "deleted_task_names": [],
                    "created_tasks": [{"content": "Roto", "step_code": "cmp", "status": "noread"}],
                    "description_changed": True,
                    "description": "updated desc",
                    "description_task_names": ["Comp"],
                    "new_shot_status": "ip",
                    "new_priority": 0,
                    "updated_tasks": [{"name": "Comp", "status": "rev"}],
                    "thumbnail_path": str(img),
                },
                "staged_files": {str(img): str(img)},
            }
        )
        self.assertEqual(res_mod["status"], "ok")
        self.assertIn(("Task", 40, {"sg_description": "updated desc"}), sg.updates)
        self.assertIn(("Task", 40, {"sg_status_list": "rev"}), sg.updates)
        self.assertTrue(any(u[0] == "Shot" and u[1] == 30 and u[2].get("sg_prioridad") is None for u in sg.updates))
        self.assertEqual(len(self._read_logs()), 6)

    def test_enqueue_staging_survives_source_delete_and_cleans_up(self):
        src_img = Path(self.tmp.name) / "cache_shot.jpg"
        src_img.write_bytes(b"staged-bytes")
        spawned = []

        with mock.patch.object(rb._ctx_profile, "is_client_context", return_value=False), \
             mock.patch.object(rb._ctx_profile, "is_shotsync_backend", return_value=True), \
             mock.patch.object(rb, "_resolve_reverse_python", return_value=r"C:\Portable\LGA_PipeSync\python_runtime\windows\python.exe"):
            ok = rb.enqueue_reverse_flow_backup(
                "shot_media",
                {"project_name": "PROJA", "shot_code": "PROJA_101_010", "kind": "thumb", "image_path": str(src_img)},
                temp_files=[str(src_img)],
                state_dir=self.state_dir,
                spawn_fn=lambda py, jp: spawned.append((py, jp)) or True,
                thread_fallback=False,
            )
        self.assertTrue(ok)
        src_img.unlink()  # caller deletes source immediately
        self.assertEqual(len(spawned), 1)
        job = json.loads(spawned[0][1].read_text(encoding="utf-8"))
        staging_dir = Path(job["staging_dir"])
        staged_path = Path(job["staged_files"][str(src_img)])
        self.assertTrue(staged_path.is_file())
        self.assertEqual(staged_path.read_bytes(), b"staged-bytes")

        sg = _seed_base_sg()
        worker = rb.ReverseFlowBackupWorker(sg=sg, state_dir=self.state_dir, log_dir=self.log_dir)
        res = worker.execute_job(job)
        self.assertEqual(res["status"], "ok")
        self.assertFalse(staging_dir.exists())

    def test_guards_client_disable_override_domain_and_nuke_exe(self):
        with mock.patch.object(rb._ctx_profile, "is_client_context", return_value=True), \
             mock.patch.object(rb._ctx_profile, "is_shotsync_backend", return_value=True):
            self.assertFalse(rb.is_reverse_backup_enabled(state_dir=self.state_dir))
            self.assertFalse(rb.enqueue_reverse_flow_backup("shot_priority", {"items": []}, state_dir=self.state_dir))

        with mock.patch.object(rb._ctx_profile, "is_client_context", return_value=False), \
             mock.patch.object(rb._ctx_profile, "is_shotsync_backend", return_value=True), \
             mock.patch.dict(os.environ, {rb.ENV_REVERSE_DISABLE: "1"}, clear=False):
            self.assertFalse(rb.is_reverse_backup_enabled(state_dir=self.state_dir))

        self.state_dir.mkdir(parents=True, exist_ok=True)
        (self.state_dir / "reverse_flow_override.json").write_text('{"enabled": false}', encoding="utf-8")
        with mock.patch.object(rb._ctx_profile, "is_client_context", return_value=False), \
             mock.patch.object(rb._ctx_profile, "is_shotsync_backend", return_value=True), \
             mock.patch.dict(os.environ, {rb.ENV_REVERSE_DISABLE: ""}, clear=False):
            self.assertFalse(rb.is_reverse_backup_enabled(state_dir=self.state_dir))

        with mock.patch.dict(os.environ, {rb.ENV_REVERSE_ALLOW_TEST_FLOW: ""}, clear=False):
            self.assertFalse(rb._is_valid_studio_flow_url("https://other.shotgrid.autodesk.com"))
            self.assertTrue(rb._is_valid_studio_flow_url("https://wanka.shotgrid.autodesk.com"))

        with mock.patch.dict(os.environ, {rb.ENV_REVERSE_PYTHON: r"C:\Program Files\Nuke16.0v4\Nuke16.0.exe"}, clear=False), \
             mock.patch.object(rb, "resolve_background_python", return_value=None):
            self.assertIsNone(rb._resolve_reverse_python(exists_fn=lambda _p: True))

    def test_load_studio_flow_credentials_reads_binary_pipesync_key_in_shotsync_mode(self):
        appdata = Path(self.tmp.name) / "appdata"
        ps_dir = appdata / "LGA" / "PipeSync"
        ps_dir.mkdir(parents=True, exist_ok=True)
        raw_key = bytes(range(224, 256))
        (ps_dir / ".key").write_bytes(raw_key)
        cfg_json = json.dumps(
            {
                "Flow": {
                    "Url": "https://wanka.shotgrid.autodesk.com",
                    "Login": "sup@wanka.tv",
                    "Password": "secret123",
                }
            }
        )
        (ps_dir / "config.secure").write_text(
            rb._secure_cfg.encrypt(cfg_json, raw_key),
            encoding="utf-8",
        )
        with mock.patch.dict(os.environ, {"APPDATA": str(appdata)}, clear=False), \
             mock.patch.object(rb._ctx_profile, "is_shotsync_backend", return_value=True):
            url, login, password = rb._load_studio_flow_credentials()
        self.assertEqual(
            (url, login, password),
            ("https://wanka.shotgrid.autodesk.com", "sup@wanka.tv", "secret123"),
        )


if __name__ == "__main__":
    unittest.main()
