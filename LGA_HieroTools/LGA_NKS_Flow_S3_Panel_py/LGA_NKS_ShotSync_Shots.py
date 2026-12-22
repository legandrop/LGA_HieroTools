"""
____________________________________________________________________

  LGA_NKS_ShotSync_Shots v1.03 | Lega

  Manager equivalente a `ShotGridManager` (Create Shot y Modify Shot)
  para operar contra ShotSync CLI (`ShotSync.exe --cmd` / `--upload-file`)
  sin `shotgun_api3`.

  v1.03: Un reviewer que el servidor no le muestra al usuario se informa: antes
         se salteaba y la operacion figuraba como completa.
         missing_reviewer_keys() le dice a Modify Shot a quienes apagar.
  v1.02: update_task_reviewers() conserva los reviewers que el dialogo no
         ofrece: guardar Modify Shot los borraba.
  v1.01: Verifica resultado de carpetas (y shot_base_path None), separa
         errores de task.create y task.set_people, protege sequence.ensure,
         sp_find_shot_and_tasks e _inspect post-creacion, y usa status='error'
         antes de intentar escribir el shot.
  v1.00: Implementacion inicial.
____________________________________________________________________
"""

import os
from typing import Any, Dict, List, Optional, Set, Tuple

try:
    from LGA_NKS_Flow_CreateShot_Folders import (
        calculate_shot_base_path,
        create_folders_for_shot_tasks,
        folder_summary_has_results,
    )
except ImportError:
    from LGA_NKS_Flow_S3_Panel_py.LGA_NKS_Flow_CreateShot_Folders import (
        calculate_shot_base_path,
        create_folders_for_shot_tasks,
        folder_summary_has_results,
    )

try:
    from LGA_NKS_Flow_NamingUtils import (
        extract_project_name,
        extract_project_name_from_path,
        extract_sequence_name_from_path,
    )
except ImportError:
    from LGA_NKS_Shared.LGA_NKS_Flow_NamingUtils import (
        extract_project_name,
        extract_project_name_from_path,
        extract_sequence_name_from_path,
    )
from LGA_NKS_Shared.LGA_NKS_Flow_Reviewer_Config import (
    REVIEWER_KEY_TO_NAME,
    REVIEWERS,
)
from LGA_NKS_Shared.LGA_NKS_Flow_Sequence import SequencePreflightError
from LGA_NKS_Shared.LGA_NKS_Flow_Task_Config import AVAILABLE_TASKS
from LGA_NKS_Shared.LGA_NKS_ShotSyncCli import (
    ShotSyncCliError,
    find_shot_and_tasks as sp_find_shot_and_tasks,
    inspect_project as sp_inspect_project,
    normalize_shot_record,
    normalize_task_record,
    priority_to_shotsync_value,
    resolve_project as sp_resolve_project,
    run_command as sp_run_command,
    upload_file as sp_upload_file,
)


def _norm_text(value: Any) -> str:
    return str(value or "").strip().lower()


class ShotSyncShotManager:
    """Interfaz compatible con ShotGridManager para CreateShot / ModifyShot."""

    def __init__(self, context_mode: str = "studio", logger=None):
        self.context_mode = context_mode
        self.logger = logger
        self.sg = self  # truthiness check usado por callers de Create/ModifyShot
        self.last_create_result: Optional[Dict[str, Any]] = None
        self.last_resolved_reviewer_ids: List[int] = []
        self.last_error = ""
        self._last_created_tasks: List[Dict[str, Any]] = []
        self._project_cache: Dict[str, Dict[str, Any]] = {}
        self._inspect_cache: Dict[int, Dict[str, Any]] = {}
        self._shot_project_map: Dict[int, int] = {}

    def _log(self, msg: str) -> None:
        if self.logger:
            self.logger(msg)

    def get_project_id(self, project_name: str) -> Optional[int]:
        key = _norm_text(project_name)
        if not key:
            return None
        cached = self._project_cache.get(key)
        if cached:
            return int(cached["id"])
        proj = sp_resolve_project(project_name, context=self.context_mode)
        if not proj:
            return None
        self._project_cache[key] = proj
        return int(proj["id"])

    def _inspect(self, project_id: int, refresh: bool = False) -> Dict[str, Any]:
        pid = int(project_id)
        if refresh or pid not in self._inspect_cache:
            data = sp_inspect_project(pid, context=self.context_mode)
            self._inspect_cache[pid] = data
            for s in data.get("shots") or []:
                if s.get("id") is not None:
                    self._shot_project_map[int(s["id"])] = pid
        return self._inspect_cache[pid]

    def shot_exists(self, project_name: str, shot_code: str) -> Tuple[bool, Optional[Dict[str, Any]]]:
        _proj, shot, _tasks, inspect_data = sp_find_shot_and_tasks(
            project_name, shot_code, context=self.context_mode
        )
        if _proj and inspect_data:
            pid = int(_proj["id"])
            self._project_cache[_norm_text(project_name)] = _proj
            self._inspect_cache[pid] = inspect_data
            if shot and shot.get("id") is not None:
                self._shot_project_map[int(shot["id"])] = pid
        return (shot is not None), shot

    def find_missing_sequences(
        self, clips_info: List[Dict[str, Any]], fallback_sequence_name: Optional[str] = None
    ) -> List[Dict[str, Any]]:
        missing: List[Dict[str, Any]] = []
        checked: Set[Tuple[int, str]] = set()
        for clip_info in clips_info or []:
            file_path = clip_info.get("file_path")
            project_name = (
                clip_info.get("project_name")
                or (extract_project_name_from_path(file_path) if file_path else None)
                or extract_project_name(clip_info.get("base_name") or "")
            )
            sequence_name = (
                (extract_sequence_name_from_path(file_path) if file_path else None)
                or fallback_sequence_name
            )
            if not project_name:
                raise SequencePreflightError("The ShotSync project could not be determined.")
            if not sequence_name:
                raise SequencePreflightError("The Sequence name could not be determined.")

            project_id = self.get_project_id(project_name)
            if not project_id:
                raise SequencePreflightError(
                    f"Project '{project_name}' was not found in ShotSync."
                )

            key = (project_id, sequence_name)
            if key in checked:
                continue
            checked.add(key)

            inspect_data = self._inspect(project_id)
            seq_codes = {
                _norm_text(sq.get("code"))
                for sq in (inspect_data.get("sequences") or [])
            }
            if _norm_text(sequence_name) not in seq_codes:
                missing.append(
                    {
                        "project_id": project_id,
                        "project_name": project_name,
                        "sequence_name": sequence_name,
                    }
                )
        return missing

    def _resolve_reviewer_ids(self, project_id: int, reviewers_config: Dict[str, Any]) -> List[int]:
        if not reviewers_config:
            return []
        inspect_data = self._inspect(project_id)
        people = inspect_data.get("people") or []
        label_by_key = {r["key"]: r["label"] for r in REVIEWERS}

        ids: List[int] = []
        for rev_key, enabled in reviewers_config.items():
            if not enabled:
                continue
            target_full = _norm_text(REVIEWER_KEY_TO_NAME.get(rev_key, ""))
            target_label = _norm_text(label_by_key.get(rev_key, ""))
            matched = None
            for person in people:
                candidates = (
                    _norm_text(person.get("name")),
                    _norm_text(person.get("short_name")),
                    _norm_text(person.get("login")),
                )
                if target_full and target_full in candidates:
                    matched = person
                    break
            if not matched and target_label:
                for person in people:
                    name_low = _norm_text(person.get("name"))
                    if target_label == name_low or name_low.startswith(target_label + " "):
                        matched = person
                        break
            if matched and matched.get("id") is not None:
                pid = int(matched["id"])
                if pid not in ids:
                    ids.append(pid)
        return ids

    def missing_reviewer_keys(self, project_id: int, keys) -> List[str]:
        """Los reviewers que este usuario no ve en el proyecto: no los puede poner ni sacar."""
        return [k for k in keys if not self._resolve_reviewer_ids(project_id, {k: True})]

    def _reviewers_not_found(self, project_id: int, reviewers_config: Dict[str, Any]) -> str:
        """Texto para el usuario con los reviewers tildados que no ve ("" si estan todos)."""
        labels = {r["key"]: r["label"] for r in REVIEWERS}
        ticked = [key for key, enabled in (reviewers_config or {}).items() if enabled]
        missing = [labels.get(k, k) for k in self.missing_reviewer_keys(project_id, ticked)]
        return f"tu usuario no ve a {', '.join(missing)} en este proyecto" if missing else ""

    def _resolve_vendor_id(self, project_id: int, vendor_token: str) -> Optional[int]:
        tok = _norm_text(vendor_token).upper()
        if not tok:
            return None
        inspect_data = self._inspect(project_id)
        for pv in inspect_data.get("project_vendors") or []:
            if str(pv.get("token") or "").strip().upper() == tok and pv.get("vendor_id") is not None:
                return int(pv["vendor_id"])
        return None

    def find_shot_and_tasks(
        self,
        project_name: str,
        shot_code: str,
        shot_config: Optional[Dict[str, Any]] = None,
        thumbnail_path: Optional[str] = None,
        create_if_missing: bool = True,
        file_path: Optional[str] = None,
        approved_sequence_keys=None,
    ) -> Tuple[Optional[Dict[str, Any]], List[Dict[str, Any]], bool]:
        self.last_create_result = None
        try:
            project, shot, tasks, inspect_data = sp_find_shot_and_tasks(
                project_name, shot_code, context=self.context_mode
            )
        except ShotSyncCliError as exc:
            self._log(f"[ShotSync] Error buscando shot '{shot_code}': {exc}")
            self.last_create_result = {
                "status": "error",
                "errors": [str(exc)],
                "flags": {"shot_write_attempted": False},
            }
            return None, [], False
        if not project:
            self.last_create_result = {
                "status": "error",
                "errors": [f"Proyecto '{project_name}' no encontrado en ShotSync."],
                "flags": {"shot_write_attempted": False},
            }
            return None, [], False
        pid = int(project["id"])
        self._project_cache[_norm_text(project_name)] = project
        if inspect_data:
            self._inspect_cache[pid] = inspect_data

        if shot:
            self._shot_project_map[int(shot["id"])] = pid
            return shot, tasks, False

        if not create_if_missing or not shot_config:
            return None, [], False

        created_shot = self.create_shot(
            pid,
            shot_code,
            shot_config,
            thumbnail_path=thumbnail_path,
            file_path=file_path,
            approved_sequence_keys=approved_sequence_keys,
        )
        if not created_shot:
            return None, [], False
        try:
            created_tasks = self.find_tasks_for_shot(int(created_shot["id"]))
        except ShotSyncCliError as exc:
            self._log(
                f"[ShotSync] Shot '{shot_code}' creado, pero fallo refrescar sus tasks: {exc}"
            )
            created_tasks = list(self._last_created_tasks)
        return created_shot, created_tasks, True

    def find_tasks_for_shot(self, shot_id: int, shot_config=None) -> List[Dict[str, Any]]:
        sid = int(shot_id)
        pid = self._shot_project_map.get(sid)
        if pid is None:
            return []
        inspect_data = self._inspect(pid, refresh=True)
        people_by_id = {
            int(p["id"]): p for p in (inspect_data.get("people") or []) if p.get("id") is not None
        }
        task_people = inspect_data.get("task_people") or []
        return [
            normalize_task_record(t, people_by_id=people_by_id, task_people_rows=task_people)
            for t in (inspect_data.get("tasks") or [])
            if int(t.get("shot_id") or 0) == sid
        ]

    def delete_task(self, task_id: int) -> bool:
        try:
            sp_run_command("task.delete", {"task_id": int(task_id)}, context=self.context_mode)
            return True
        except ShotSyncCliError as exc:
            self._log(f"[ShotSync] Error eliminando task {task_id}: {exc}")
            return False

    def update_shot_description(self, shot_id: int, description: str) -> bool:
        sid = int(shot_id)
        pid = self._shot_project_map.get(sid)
        if pid is None:
            return False
        inspect_data = self._inspect(pid)
        shot_row = next(
            (s for s in (inspect_data.get("shots") or []) if int(s.get("id") or 0) == sid),
            None,
        )
        if not shot_row:
            return False
        payload = {
            "project_id": pid,
            "shots": [
                {
                    "id": sid,
                    "code": shot_row.get("code") or "",
                    "sequence_id": shot_row.get("sequence_id"),
                    "description": str(description or ""),
                }
            ],
        }
        try:
            sp_run_command("bid.import", payload, context=self.context_mode)
            return True
        except ShotSyncCliError as exc:
            self._log(f"[ShotSync] Error actualizando descripcion del shot {sid}: {exc}")
            return False

    def update_shot_status(self, shot_id: int, status_code: str) -> bool:
        if not status_code:
            return False
        try:
            sp_run_command(
                "shot.set_status",
                {"shot_id": int(shot_id), "status": str(status_code)},
                context=self.context_mode,
            )
            return True
        except ShotSyncCliError as exc:
            self._log(f"[ShotSync] Error actualizando estado del shot {shot_id}: {exc}")
            return False

    def update_shot_priority(self, shot_id: int, priority_code: str) -> bool:
        if not priority_code:
            return False
        try:
            sp_run_command(
                "shot.set_priority",
                {"shot_id": int(shot_id), "priority": priority_to_shotsync_value(priority_code)},
                context=self.context_mode,
            )
            return True
        except ShotSyncCliError as exc:
            self._log(f"[ShotSync] Error actualizando prioridad del shot {shot_id}: {exc}")
            return False

    def update_task_reviewers(self, task_id: int, reviewers_config: Dict[str, Any]) -> bool:
        tid = int(task_id)
        self.last_resolved_reviewer_ids = []
        self.last_error = ""
        pid = None
        for cached_pid, inspect_data in self._inspect_cache.items():
            if any(int(t.get("id") or 0) == tid for t in (inspect_data.get("tasks") or [])):
                pid = cached_pid
                break
        if pid is None:
            return False
        self.last_error = self._reviewers_not_found(pid, reviewers_config)
        if self.last_error:
            return False
        # El dialogo ofrece una lista fija de reviewers y el comando reemplaza a
        # todos: los que la task tenga por afuera de esa lista se conservan.
        offered = self._resolve_reviewer_ids(pid, dict.fromkeys(reviewers_config or {}, True))
        reviewer_ids = self._resolve_reviewer_ids(pid, reviewers_config)
        for row in self._inspect_cache[pid].get("task_people") or []:
            person_id = int(row.get("person_id") or 0)
            if (
                int(row.get("task_id") or 0) == tid
                and _norm_text(row.get("relation") or row.get("role")) == "reviewer"
                and person_id not in offered + reviewer_ids
            ):
                reviewer_ids.append(person_id)
        self.last_resolved_reviewer_ids = list(reviewer_ids)
        try:
            sp_run_command(
                "task.set_people",
                {"task_id": tid, "reviewer_ids": reviewer_ids},
                context=self.context_mode,
            )
            return True
        except ShotSyncCliError as exc:
            self._log(f"[ShotSync] Error actualizando reviewers de task {tid}: {exc}")
            return False

    def update_task_status(self, task_id: int, status: str) -> bool:
        try:
            sp_run_command(
                "task.set_status",
                {"task_id": int(task_id), "status": str(status)},
                context=self.context_mode,
            )
            return True
        except ShotSyncCliError as exc:
            self._log(f"[ShotSync] Error actualizando estado de task {task_id}: {exc}")
            return False

    def update_task_description(self, task_id: int, description: str) -> bool:
        try:
            sp_run_command(
                "task.update_fields",
                {"task_id": int(task_id), "description": str(description or "")},
                context=self.context_mode,
            )
            return True
        except ShotSyncCliError as exc:
            self._log(f"[ShotSync] Error actualizando descripcion de task {task_id}: {exc}")
            return False

    def upload_thumbnail(self, entity_type: str, entity_id: int, thumbnail_path: str) -> bool:
        if not thumbnail_path or not os.path.isfile(thumbnail_path):
            return False
        try:
            sp_upload_file(
                thumbnail_path,
                "thumb",
                payload={"shot_id": int(entity_id)},
                context=self.context_mode,
            )
            return True
        except ShotSyncCliError as exc:
            self._log(f"[ShotSync] Error subiendo thumbnail de shot {entity_id}: {exc}")
            return False

    def create_task_for_shot(
        self,
        project_id: int,
        shot_id: int,
        task_name: str,
        task_config: Dict[str, Any],
        shot_description: str,
        vendor_plan=None,
        task_preflight=None,
    ):
        pipeline_step = next(
            (cfg["pipeline_step"] for cfg in AVAILABLE_TASKS if cfg["name"] == task_name),
            task_name,
        )
        payload: Dict[str, Any] = {
            "shot_id": int(shot_id),
            "content": task_name,
            "step_code": pipeline_step,
            "status": task_config.get("task_status", "noread"),
        }
        if task_config.get("copy_description", False) and shot_description:
            payload["description"] = str(shot_description)

        estimated_days = float(task_config.get("estimated_days") or 0)
        if estimated_days > 0:
            # Misma reduccion del 30% que CreateShot; ShotReview almacena minutos (8h = 480 min)
            payload["est_mins"] = int(round(estimated_days * 0.7 * 480))

        try:
            res = sp_run_command("task.create", payload, context=self.context_mode)
            task_id = int(res.data.get("id") or 0)
        except ShotSyncCliError as exc:
            self._log(f"[ShotSync] Error creando task '{task_name}': {exc}")
            return False

        if task_id <= 0:
            self._log(f"[ShotSync] task.create no devolvio un ID valido para '{task_name}'.")
            return False

        task_result: Dict[str, Any] = {"type": "Task", "id": task_id, "content": task_name}
        try:
            reviewers_config = task_config.get("reviewers", {})
            reviewer_ids = self._resolve_reviewer_ids(int(project_id), reviewers_config)
            missing = self._reviewers_not_found(int(project_id), reviewers_config)
            if missing:
                task_result["_reviewers_error"] = missing
            if reviewer_ids:
                sp_run_command(
                    "task.set_people",
                    {"task_id": task_id, "reviewer_ids": reviewer_ids},
                    context=self.context_mode,
                )
        except ShotSyncCliError as exc:
            self._log(
                f"[ShotSync] Task '{task_name}' creada (id={task_id}), pero fallo asignar reviewers: {exc}"
            )
            task_result["_reviewers_error"] = str(exc)
        return task_result

    def create_shot(
        self,
        project_id: int,
        shot_code: str,
        shot_config: Dict[str, Any],
        thumbnail_path: Optional[str] = None,
        file_path: Optional[str] = None,
        approved_sequence_keys=None,
    ) -> Optional[Dict[str, Any]]:
        self._last_created_tasks = []
        self.last_create_result = {
            "status": "complete",
            "errors": [],
            "flags": {"shot_write_attempted": False, "thumbnail_failed": False},
        }
        pid = int(project_id)
        seq_name = (
            (extract_sequence_name_from_path(file_path) if file_path else None)
            or shot_config.get("sequence_name")
        )
        if not seq_name:
            self.last_create_result["status"] = "error"
            self.last_create_result["errors"].append("No se pudo determinar la Sequence.")
            return None

        try:
            inspect_data = self._inspect(pid)
        except ShotSyncCliError as exc:
            self.last_create_result["status"] = "error"
            self.last_create_result["errors"].append(str(exc))
            return None

        seq_row = next(
            (sq for sq in (inspect_data.get("sequences") or []) if _norm_text(sq.get("code")) == _norm_text(seq_name)),
            None,
        )
        if seq_row:
            sequence_id = int(seq_row["id"])
        else:
            approved = approved_sequence_keys or set()
            if (pid, seq_name) not in approved:
                self.last_create_result["status"] = "error"
                self.last_create_result["errors"].append(
                    f"Sequence '{seq_name}' no fue confirmada para creación."
                )
                return None
            try:
                seq_res = sp_run_command(
                    "sequence.ensure",
                    {"project_id": pid, "code": seq_name},
                    context=self.context_mode,
                )
                sequence_id = int(seq_res.data.get("id") or 0)
            except ShotSyncCliError as exc:
                self.last_create_result["status"] = "error"
                self.last_create_result["errors"].append(
                    f"Error asegurando Sequence '{seq_name}': {exc}"
                )
                return None
            if sequence_id <= 0:
                self.last_create_result["status"] = "error"
                self.last_create_result["errors"].append(
                    f"ShotSync no devolvio ID para la Sequence '{seq_name}'."
                )
                return None

        shot_payload: Dict[str, Any] = {
            "project_id": pid,
            "sequence_id": sequence_id,
            "code": shot_code,
            "status": shot_config.get("shot_status", "ready"),
            "priority": priority_to_shotsync_value(shot_config.get("high_priority")),
            "description": str(shot_config.get("description") or ""),
        }
        vendor_id = self._resolve_vendor_id(pid, shot_config.get("_vendor_token") or "")
        if vendor_id is not None:
            shot_payload["vendor_id"] = vendor_id

        try:
            self.last_create_result["flags"]["shot_write_attempted"] = True
            created = sp_run_command("shot.create", shot_payload, context=self.context_mode)
            shot_id = int(created.data.get("id") or 0)
            self._shot_project_map[shot_id] = pid
        except ShotSyncCliError as exc:
            self.last_create_result["status"] = "partial"
            self.last_create_result["errors"].append(str(exc))
            return None

        enabled_task_names: List[str] = []
        for task_name, task_cfg in (shot_config.get("tasks") or {}).items():
            if not task_cfg.get("enabled", False):
                continue
            created_task = self.create_task_for_shot(
                pid,
                shot_id,
                task_name,
                task_cfg,
                shot_config.get("description") or "",
            )
            if created_task:
                enabled_task_names.append(task_name)
                if isinstance(created_task, dict):
                    self._last_created_tasks.append(created_task)
                    if created_task.get("_reviewers_error"):
                        self.last_create_result["status"] = "partial"
                        self.last_create_result["errors"].append(
                            f"Error asignando reviewers en task '{task_name}': {created_task['_reviewers_error']}"
                        )
            else:
                self.last_create_result["status"] = "partial"
                self.last_create_result["errors"].append(f"Error creando task '{task_name}'.")

        if thumbnail_path and os.path.isfile(thumbnail_path):
            if not self.upload_thumbnail("Shot", shot_id, thumbnail_path):
                self.last_create_result["status"] = "partial"
                self.last_create_result["flags"]["thumbnail_failed"] = True
                self.last_create_result["errors"].append("No se pudo subir el thumbnail.")

        if file_path and enabled_task_names:
            try:
                shot_base_path = calculate_shot_base_path(file_path)
                if shot_base_path:
                    folder_result, _folder_logs = create_folders_for_shot_tasks(
                        shot_base_path, enabled_task_names
                    )
                    if not folder_summary_has_results(folder_result):
                        failed_folders = (
                            folder_result.get("failed")
                            if isinstance(folder_result, dict)
                            else None
                        )
                        detail = (
                            f": {', '.join(str(f) for f in failed_folders[:3])}"
                            if failed_folders
                            else ""
                        )
                        self.last_create_result["status"] = "partial"
                        self.last_create_result["errors"].append(
                            f"Task folders could not be created{detail}."
                        )
                else:
                    self.last_create_result["status"] = "partial"
                    self.last_create_result["errors"].append(
                        "No se pudo calcular la ruta base del shot para crear carpetas."
                    )
            except Exception as exc:
                self.last_create_result["status"] = "partial"
                self.last_create_result["errors"].append(f"Error creando carpetas: {exc}")

        try:
            self._inspect(pid, refresh=True)
        except ShotSyncCliError as exc:
            self._log(
                f"[ShotSync] Shot '{shot_code}' creado, pero fallo refrescar el snapshot del proyecto: {exc}"
            )
        return {
            "type": "Shot",
            "id": shot_id,
            "code": shot_code,
            "description": str(shot_config.get("description") or ""),
            "sg_status_list": shot_config.get("shot_status", "ready"),
        }
