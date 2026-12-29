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
        self.assertIn(("HumanUser", 60, {"projects": [{"type": "Project", "id": 10}]}), sg.updates)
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
             mock.patch.object(rb._ctx_profile, "is_client_context", return_value=False), \
             mock.patch.object(rb._ctx_profile, "is_shotsync_backend", return_value=True):
            url, login, password = rb._load_studio_flow_credentials()
        self.assertEqual(
            (url, login, password),
            ("https://wanka.shotgrid.autodesk.com", "sup@wanka.tv", "secret123"),
        )

    def test_defense_in_depth_worker_disabled_client_creds_atomic_and_corrupt_job(self):
        # 1) execute_job() con sg=None re-valida habilitacion y limpia staging_dir si esta deshabilitado
        staging = self.state_dir / "staging" / "job_disabled"
        staging.mkdir(parents=True, exist_ok=True)
        (staging / "tmp.jpg").write_bytes(b"img")
        worker = rb.ReverseFlowBackupWorker(sg=None, state_dir=self.state_dir, log_dir=self.log_dir)
        with mock.patch.object(rb, "is_reverse_backup_enabled", return_value=False), \
             mock.patch.object(worker, "_ensure_sg") as ensure_mock:
            res = worker.execute_job(
                {
                    "op": "push",
                    "staging_dir": str(staging),
                    "payload": {"project_name": "PROJA"},
                }
            )
        self.assertEqual(res["status"], "skipped")
        self.assertEqual(res["reason"], "disabled")
        ensure_mock.assert_not_called()
        self.assertFalse(staging.exists())

        # 2) _load_studio_flow_credentials() en Client devuelve (None, None, None) sin fallback
        with mock.patch.object(rb._ctx_profile, "is_client_context", return_value=True), \
             mock.patch.object(rb._secure_cfg, "get_flow_credentials") as fallback_mock:
            self.assertEqual(rb._load_studio_flow_credentials(), (None, None, None))
            fallback_mock.assert_not_called()

        # 3) enqueue_reverse_flow_backup() limpia staging_dir y job_path si retorna False
        src_img = Path(self.tmp.name) / "orphan_test.jpg"
        src_img.write_bytes(b"orphan")
        with mock.patch.object(rb._ctx_profile, "is_client_context", return_value=False), \
             mock.patch.object(rb._ctx_profile, "is_shotsync_backend", return_value=True), \
             mock.patch.object(rb, "_resolve_reverse_python", return_value=r"C:\Fake\python.exe"):
            ok = rb.enqueue_reverse_flow_backup(
                "shot_media",
                {"project_name": "PROJA", "shot_code": "PROJA_101_010", "kind": "thumb", "image_path": str(src_img)},
                temp_files=[str(src_img)],
                state_dir=self.state_dir,
                spawn_fn=lambda _py, _jp: False,
                thread_fallback=False,
            )
        self.assertFalse(ok)
        staging_root = self.state_dir / "staging"
        jobs_dir = self.state_dir / "jobs"
        self.assertEqual(list(staging_root.iterdir()) if staging_root.exists() else [], [])
        self.assertEqual(list(jobs_dir.iterdir()) if jobs_dir.exists() else [], [])

        # 4) run_job_file() ante JSON invalido no levanta excepcion y limpia staging huérfano
        corrupt_id = "badjob123"
        jobs_dir.mkdir(parents=True, exist_ok=True)
        bad_job = jobs_dir / f"{corrupt_id}.json"
        bad_job.write_text("{corrupt json", encoding="utf-8")
        orphan_staging = self.state_dir / "staging" / corrupt_id
        orphan_staging.mkdir(parents=True, exist_ok=True)
        (orphan_staging / "a.jpg").write_bytes(b"x")
        with mock.patch.object(rb, "get_reverse_log_dir", return_value=self.log_dir):
            rc = rb.run_job_file(str(bad_job))
        self.assertEqual(rc, 0)
        self.assertFalse(bad_job.exists())
        self.assertFalse(orphan_staging.exists())

    def test_find_step_prefers_code_and_falls_back_to_short_name(self):
        sg = _seed_base_sg()
        sg.steps.append({"type": "Step", "id": 71, "code": "Comp", "short_name": "cmp_code"})
        worker = rb.ReverseFlowBackupWorker(sg=sg, state_dir=self.state_dir, log_dir=self.log_dir)

        step_by_code = worker._find_step(sg, "Comp")
        self.assertEqual(step_by_code["id"], 71)
        step_by_short = worker._find_step(sg, "cmp")
        self.assertEqual(step_by_short["id"], 70)

    def test_create_and_modify_shot_reviewers_estdias_and_description(self):
        sg = _seed_base_sg()
        sg.steps.append({"type": "Step", "id": 72, "code": "Comp"})
        sg.steps.append({"type": "Step", "id": 73, "code": "Roto"})
        sg.users.extend(
            [
                {"type": "HumanUser", "id": 61, "name": "Lega Pugliese", "email": "lega@wanka.tv", "login": "lega", "sg_status_list": "act", "projects": []},
                {"type": "HumanUser", "id": 62, "name": "Sebas Romano", "email": "sebas@wanka.tv", "login": "sebas", "sg_status_list": "act", "projects": []},
            ]
        )
        worker = rb.ReverseFlowBackupWorker(sg=sg, state_dir=self.state_dir, log_dir=self.log_dir)

        res_create = worker.execute_job(
            {
                "op": "create_shot",
                "payload": {
                    "project_name": "PROJA",
                    "sequence_name": "101",
                    "shot_code": "PROJA_101_030",
                    "description": "shot con estimacion y reviewers",
                    "shot_status": "ready",
                    "priority": 1,
                    "tasks": [
                        {
                            "name": "Comp",
                            "step_code": "Comp",
                            "status": "noread",
                            "description": "shot con estimacion y reviewers",
                            "estimated_days": 2.0,
                            "reviewers": {"lega_pugliese": True, "sebas_romano": False},
                        }
                    ],
                },
            }
        )
        self.assertEqual(res_create["status"], "ok")
        comp_create = [c[1] for c in sg.creates if c[0] == "Task" and c[1].get("content") == "Comp"][-1]
        self.assertEqual(comp_create["step"], {"type": "Step", "id": 72})
        self.assertAlmostEqual(comp_create["sg_estdias"], 1.4, places=4)
        self.assertEqual(comp_create["task_reviewers"], [{"type": "HumanUser", "id": 61}])

        # ModifyShot: created_tasks con est_mins + description + reviewers; updated_tasks cambia y luego vacia reviewers
        res_mod = worker.execute_job(
            {
                "op": "modify_shot",
                "payload": {
                    "project_name": "PROJA",
                    "shot_code": "PROJA_101_010",
                    "created_tasks": [
                        {
                            "content": "Roto",
                            "step_code": "Roto",
                            "status": "noread",
                            "description": "desc roto",
                            "est_mins": 336,
                            "reviewers": ["Sebas Romano", {"email": "lega@wanka.tv"}],
                        }
                    ],
                    "updated_tasks": [
                        {
                            "name": "Comp",
                            "status": "revleg",
                            "reviewers": {"lega_pugliese": True, "sebas_romano": True},
                        }
                    ],
                },
            }
        )
        self.assertEqual(res_mod["status"], "ok")
        roto_create = [c[1] for c in sg.creates if c[0] == "Task" and c[1].get("content") == "Roto"][-1]
        self.assertEqual(roto_create["step"], {"type": "Step", "id": 73})
        self.assertEqual(roto_create["sg_description"], "desc roto")
        self.assertAlmostEqual(roto_create["sg_estdias"], 0.7, places=4)
        self.assertEqual(
            roto_create["task_reviewers"],
            [{"type": "HumanUser", "id": 62}, {"type": "HumanUser", "id": 61}],
        )
        self.assertIn(
            (
                "Task",
                40,
                {
                    "sg_status_list": "revleg",
                    "task_reviewers": [{"type": "HumanUser", "id": 61}, {"type": "HumanUser", "id": 62}],
                },
            ),
            sg.updates,
        )

        # Vaciar todos los reviewers debe escribir task_reviewers=[] explicitamente
        res_clear_rev = worker.execute_job(
            {
                "op": "modify_shot",
                "payload": {
                    "project_name": "PROJA",
                    "shot_code": "PROJA_101_010",
                    "updated_tasks": [
                        {"name": "Comp", "reviewers": {"lega_pugliese": False, "sebas_romano": False}}
                    ],
                },
            }
        )
        self.assertEqual(res_clear_rev["status"], "ok")
        self.assertIn(("Task", 40, {"task_reviewers": []}), sg.updates)

    def test_push_note_parity_subject_display_name_retries_and_no_phantom_note(self):
        sg = _seed_base_sg()
        sg.users.append(
            {
                "type": "HumanUser",
                "id": 61,
                "firstname": "Lega",
                "name": "Lega Pugliese",
                "login": "lega@wanka.tv",
                "email": "lega@wanka.tv",
                "sg_status_list": "act",
                "projects": [],
            }
        )
        rev_img_frame = Path(self.tmp.name) / "shot_0042.jpg"
        rev_img_frame.write_bytes(b"frame42")
        rev_img_plain = Path(self.tmp.name) / "overview.png"
        rev_img_plain.write_bytes(b"plain")
        extra_img = Path(self.tmp.name) / "ref_color.png"
        extra_img.write_bytes(b"extra")

        # Simular 2 fallos transitorios antes del exito en el primer upload
        attempts = {"n": 0}
        orig_upload = sg.upload

        def flaky_upload(entity, entity_id, path, field_name=None, display_name=None):
            attempts["n"] += 1
            if attempts["n"] <= 2:
                raise OSError("transient socket error")
            return orig_upload(entity, entity_id, path, field_name=field_name, display_name=display_name)

        sg.upload = flaky_upload

        worker = rb.ReverseFlowBackupWorker(
            sg=sg, state_dir=self.state_dir, log_dir=self.log_dir, notifier=lambda *_: None
        )
        worker._login = "lega@wanka.tv"

        with mock.patch.object(rb.time, "sleep") as sleep_mock:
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
                        "note_applied": True,
                        "review_images": [str(rev_img_frame), str(rev_img_plain)],
                        "extra_images": [str(extra_img)],
                    },
                    "staged_files": {
                        str(rev_img_frame): str(rev_img_frame),
                        str(rev_img_plain): str(rev_img_plain),
                        str(extra_img): str(extra_img),
                    },
                }
            )
        self.assertEqual(res["status"], "ok")
        self.assertEqual(sleep_mock.call_count, 2)
        self.assertEqual(len(sg.notes), 1)
        self.assertEqual(
            sg.notes[0]["subject"],
            "Lega's Note on PROJA_101_010_comp_v003 and PROJA_101_010",
        )
        display_names = [u[4] for u in sg.uploads]
        self.assertEqual(
            display_names,
            ["annot_version_50.0042.jpg", "overview.png", "ref_color.png"],
        )

        # No crear nota fantasma si note_applied=False o estado no note_capable (rev_su)
        sg.notes.clear()
        res_no_note_flag = worker.execute_job(
            {
                "op": "push",
                "payload": {
                    "project_name": "PROJA",
                    "shot_code": "PROJA_101_010",
                    "task_name": "Comp",
                    "version_code": "PROJA_101_010_comp_v003",
                    "sg_status": "corr",
                    "message": "No debe crearse",
                    "note_applied": False,
                },
            }
        )
        self.assertEqual(res_no_note_flag["status"], "ok")
        self.assertEqual(len(sg.notes), 0)

        res_non_note_status = worker.execute_job(
            {
                "op": "push",
                "payload": {
                    "project_name": "PROJA",
                    "shot_code": "PROJA_101_010",
                    "task_name": "Comp",
                    "version_code": "PROJA_101_010_comp_v003",
                    "sg_status": "rev_su",
                    "message": "Estado sin nota",
                },
            }
        )
        self.assertEqual(res_non_note_status["status"], "ok")
        self.assertEqual(len(sg.notes), 0)

    def test_assign_assignee_fallback_to_project_users_when_user_lacks_projects(self):
        sg = _seed_base_sg()
        sg.users[0].pop("projects", None)
        worker = rb.ReverseFlowBackupWorker(sg=sg, state_dir=self.state_dir, log_dir=self.log_dir)
        res = worker.execute_job(
            {
                "op": "assign_assignee",
                "payload": {
                    "project_name": "PROJA",
                    "shot_code": "PROJA_101_010",
                    "user_email": "legacy@wanka.tv",
                    "task_names": ["Comp"],
                },
            }
        )
        self.assertEqual(res["status"], "ok")
        self.assertIn(("Project", 10, {"users": [{"type": "HumanUser", "id": 60}]}), sg.updates)

    def test_find_version_scoped_to_shot_no_vnum_fallback_and_last_vN(self):
        self.assertEqual(rb._extract_version_number("PROJA_v01_101_010_comp_v008"), 8)
        sg = _seed_base_sg()
        # Version con mismo codigo en OTRO shot no debe matchear
        sg.versions.append(
            {
                "type": "Version",
                "id": 51,
                "code": "PROJA_101_999_comp_v004",
                "entity": {"type": "Shot", "id": 999},
                "sg_task": {"type": "Task", "id": 999},
                "project": {"type": "Project", "id": 10},
            }
        )
        # Version distinta con mismo numero v003 dentro de la misma task no debe cruzarse
        worker = rb.ReverseFlowBackupWorker(sg=sg, state_dir=self.state_dir, log_dir=self.log_dir)
        self.assertIsNone(worker._find_version(sg, 10, 30, 40, "PROJA_101_999_comp_v004"))
        self.assertIsNone(worker._find_version(sg, 10, 30, 40, "PROJA_101_010_layout_v003"))
        found_ci = worker._find_version(sg, 10, 30, 40, "proja_101_010_COMP_v003")
        self.assertIsNotNone(found_ci)
        self.assertEqual(found_ci["id"], 50)

    def test_find_human_user_skips_disabled_and_avoids_homonym_email_mismatch(self):
        sg = _seed_base_sg()
        sg.users.extend(
            [
                {"type": "HumanUser", "id": 80, "name": "Juan Perez", "email": "juan@wanka.tv", "login": "juan", "sg_status_list": "dis", "projects": []},
                {"type": "HumanUser", "id": 81, "name": "Juan Perez", "email": "juan@wanka.tv", "login": "juan", "sg_status_list": "act", "projects": []},
                {"type": "HumanUser", "id": 82, "name": "Maria Homonima", "email": "otra@wanka.tv", "login": "maria2", "sg_status_list": "act", "projects": []},
            ]
        )
        worker = rb.ReverseFlowBackupWorker(sg=sg, state_dir=self.state_dir, log_dir=self.log_dir)
        # Salta cuenta dis y devuelve la activa
        active_juan = worker._find_human_user(sg, email="juan@wanka.tv", name="Juan Perez")
        self.assertIsNotNone(active_juan)
        self.assertEqual(active_juan["id"], 81)
        # Homonimo con email distinto no matchea
        homonym = worker._find_human_user(sg, email="nueva@wanka.tv", name="Maria Homonima")
        self.assertIsNone(homonym)

    def test_find_step_prefers_shot_entity_type(self):
        sg = _seed_base_sg()
        sg.steps.extend(
            [
                {"type": "Step", "id": 75, "code": "Lighting", "entity_type": "Asset"},
                {"type": "Step", "id": 76, "code": "Lighting", "entity_type": "Shot"},
            ]
        )
        worker = rb.ReverseFlowBackupWorker(sg=sg, state_dir=self.state_dir, log_dir=self.log_dir)
        step = worker._find_step(sg, "Lighting")
        self.assertIsNotNone(step)
        self.assertEqual(step["id"], 76)

    def test_partial_status_reported_on_upload_delete_and_enqueue_errors(self):
        sg = _seed_base_sg()
        img = Path(self.tmp.name) / "fail_img.jpg"
        img.write_bytes(b"img")

        def fail_upload(*args, **kwargs):
            raise OSError("upload broken")

        def fail_delete(*args, **kwargs):
            raise RuntimeError("delete denied")

        sg.upload = fail_upload
        sg.upload_thumbnail = fail_upload
        sg.delete = fail_delete
        worker = rb.ReverseFlowBackupWorker(sg=sg, state_dir=self.state_dir, log_dir=self.log_dir, notifier=lambda *_: None)

        with mock.patch.object(rb.time, "sleep"):
            res_push = worker.execute_job(
                {
                    "op": "push",
                    "payload": {
                        "project_name": "PROJA",
                        "shot_code": "PROJA_101_010",
                        "task_name": "Comp",
                        "version_code": "PROJA_101_010_comp_v003",
                        "sg_status": "corr",
                        "message": "nota con adjunto fallido",
                        "review_images": [str(img)],
                    },
                    "staged_files": {str(img): str(img)},
                }
            )
        self.assertEqual(res_push["status"], "partial")
        self.assertTrue(res_push["detail"].get("errors"))

        res_create = worker.execute_job(
            {
                "op": "create_shot",
                "payload": {
                    "project_name": "PROJA",
                    "sequence_name": "101",
                    "shot_code": "PROJA_101_099",
                    "thumbnail_path": str(img),
                },
                "staged_files": {str(img): str(img)},
            }
        )
        self.assertEqual(res_create["status"], "partial")
        self.assertTrue(res_create["detail"].get("errors"))

        res_mod = worker.execute_job(
            {
                "op": "modify_shot",
                "payload": {
                    "project_name": "PROJA",
                    "shot_code": "PROJA_101_010",
                    "deleted_task_names": ["Comp"],
                    "thumbnail_path": str(img),
                },
                "staged_files": {str(img): str(img)},
            }
        )
        self.assertEqual(res_mod["status"], "partial")
        self.assertGreaterEqual(len(res_mod["detail"].get("errors") or []), 2)

        # Log de enqueue_failed y uso de LF en JSONL
        with mock.patch.object(rb._ctx_profile, "is_client_context", return_value=False), \
             mock.patch.object(rb._ctx_profile, "is_shotsync_backend", return_value=True), \
             mock.patch.object(rb, "get_reverse_log_dir", return_value=self.log_dir), \
             mock.patch.object(rb, "_write_json_atomic", side_effect=OSError("disk full")):
            ok = rb.enqueue_reverse_flow_backup("push", {"project_name": "PROJA"}, state_dir=self.state_dir)
        self.assertFalse(ok)
        log_path = self.log_dir / "shotsync_reverse_flow_backup.jsonl"
        self.assertNotIn(b"\r\n", log_path.read_bytes())
        self.assertTrue(any("enqueue_failed" in e.get("reason", "") for e in self._read_logs()))

    # -- lo que no llego a Flow queda contado, para el aviso del Projects Panel --

    def _run(self, op, payload, sg=None):
        worker = rb.ReverseFlowBackupWorker(
            sg=sg or _seed_base_sg(), state_dir=self.state_dir, log_dir=self.log_dir, notifier=lambda *_: None
        )
        return worker.execute_job({"op": op, "payload": payload})

    def test_una_copia_que_anda_no_cuenta_y_una_que_falla_si(self):
        shot = {"project_name": "PROJA", "shot_code": "PROJA_101_010"}
        self.assertEqual(self._run("shot_priority", {"items": [dict(shot, priority="high")]})["status"], "ok")
        self.assertEqual(rb.copy_failures(self.state_dir), (0, ""))

        broken = _seed_base_sg()
        broken.update = mock.Mock(side_effect=OSError("sin red"))
        self._run("shot_priority", {"items": [dict(shot, priority="high")]}, sg=broken)
        self._run("clear_assignees", {"project_name": "PROJA", "shot_code": "PROJA_101_999", "task_names": ["Comp"]})
        self.assertEqual(rb.copy_failures(self.state_dir), (2, "PROJA_101_999"))

        rb.dismiss_copy_failures(self.state_dir)
        self.assertEqual(rb.copy_failures(self.state_dir), (0, ""))

    def test_lo_que_solo_existe_en_shotsync_no_es_una_falla(self):
        self._run("clear_assignees", {"project_name": "PROJZ", "shot_code": "PROJZ_101_010"})
        self._run("shot_priority", {"items": [{"project_name": "PROJZ", "shot_code": "PROJZ_101_010"}]})
        self._run("assign_assignee", {
            "project_name": "PROJA", "shot_code": "PROJA_101_010",
            "user_name": "Nadie Conocido", "user_email": "nadie@estudio.tv", "task_names": ["Comp"],
        })
        self.assertEqual(rb.copy_failures(self.state_dir), (0, ""))
        for skipped, expected in ((["recipient_not_in_flow:X"], False), (["recipient_not_in_flow:X", "missing_image:a.jpg"], True)):
            result = {"status": "partial", "reason": "partial_skipped", "detail": {"skipped": skipped}}
            self.assertEqual(rb._is_copy_failure(result), expected)

    def test_un_trabajo_ilegible_o_que_no_se_pudo_encolar_tambien_cuenta(self):
        jobs = self.state_dir / "jobs"
        jobs.mkdir(parents=True)
        (jobs / "roto.json").write_text("{", encoding="utf-8")
        with mock.patch.object(rb, "get_reverse_log_dir", return_value=self.log_dir):
            rb.run_job_file(str(jobs / "roto.json"))
            self.assertEqual(rb.copy_failures(self.state_dir), (1, ""))
            with mock.patch.object(rb, "is_reverse_backup_enabled", return_value=True), \
                 mock.patch.object(rb, "_stage_temp_files", side_effect=OSError("disco lleno")):
                self.assertFalse(rb.enqueue_reverse_flow_backup(
                    "push", {"shot_code": "PROJA_101_010"}, state_dir=self.state_dir))
        self.assertEqual(rb.copy_failures(self.state_dir), (2, "PROJA_101_010"))

    def test_un_archivo_danado_no_rompe_nada(self):
        self.state_dir.mkdir(parents=True, exist_ok=True)
        for text in ("", "[]", '{"count": "x"}'):
            (self.state_dir / "copy_failures.json").write_text(text, encoding="utf-8")
            self.assertEqual(rb.copy_failures(self.state_dir), (0, ""))


if __name__ == "__main__":
    unittest.main()
