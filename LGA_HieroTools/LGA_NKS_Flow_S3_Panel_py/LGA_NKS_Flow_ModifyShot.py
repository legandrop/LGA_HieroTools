"""
____________________________________________________________________

  LGA_NKS_Flow_ModifyShot v1.46 | Lega

  Script para modificar shots existentes en ShotGrid sin afectar estados.
  - Carga información actual del shot (descripción, tasks) desde Flow.
  - Reutiliza la UI compacta del script de creación para garantizar consistencia.
  - Permite agregar o eliminar tasks y actualizar la descripción de forma segura.
  - Reutiliza los componentes de Create Shot sin compartir su versionado interno.
  - Desde v1.33, Create Shot dispara este flujo automáticamente cuando detecta un shot único que ya existe.

  v1.46: Los textos de la ventana ya no nombran a Flow.
  v1.45: Los reviewers que el usuario no ve en el proyecto salen apagados, y si
         uno no se puede asignar lo dice.
  v1.44: Trabaja con la app que tiene el proyecto y apaga, diciendo por que,
         lo que ahi no se puede cambiar. tasks_by_name(): una task "comp" es
         la misma "Comp" del dialogo; antes se creaba otra al lado.
  v1.43: Limpia temporales LGA_ModifyThumb_*.jpg al fallar o quedar vacios;
         acumula failed_ops en todos los mutadores, valida retorno de
         descripcion antes de reportar/replicar y respeta success en show_error.
  v1.42: Dispara Dual-Write silencioso hacia shotsync-gateway en contexto
         Studio replicando bajas/altas de tasks, descripción, estado,
         prioridad, reviewers y nuevo thumbnail antes del borrado en finally.
  v1.41: Usa calculate_shot_base_path() desde el modulo de folders al crear
         carpetas para Tasks nuevas; evita llamar un metodo ya inexistente.
  v1.40: Los carteles de aviso pasan al helper LGA_NKS_MessageBox con el
         estilo del pack.
  v1.39: Campos EDITABLES y prefilled con datos reales de Flow (estado del shot y
         de cada task con dropdowns coloreados, prioridad, reviewers). El
         ModifyShotWorker aplica los cambios de estado de shot, prioridad, y estado
         + reviewers de tasks existentes. Ver docs/Docu_Flow_Estados_Colores.md.
  v1.38: Si el shot no tiene thumbnail en Flow, el dialogo ofrece "Take Snapshot"
         para capturar uno; al confirmar "Modify Shot" el ModifyShotWorker lo sube
         a Flow (sg.upload_thumbnail) y borra el temporal.
  v1.37: Muestra el thumbnail actual del shot (descargado de Flow) en el
         placeholder del dialogo. La descarga ocurre en el LoadShotInfoWorker
         (hilo) y se pasa al dialogo via existing_thumb_path.
  v1.36: La secuencia se obtiene del segmento de carpeta que sigue a VFX-NOMBRE
         en el path del clip (get_active_sequence_name(file_path)), con fallback
         al nombre del timeline de Hiero. Ver docs/Docu_ProjectName_Extraction.md.
  v1.35: El diálogo de configuración heredado de Create Shot ahora corre
         no modal y continúa por callback, evitando bloquear el foco de Hiero.
  v1.34: Creación automática de carpetas para nuevas tasks agregadas
         Integración con módulo LGA_NKS_Flow_CreateShot_Folders
____________________________________________________________________
"""

from LGA_NKS_Shared.LGA_QtAdapter_HieroTools import QtWidgets, QtGui, QtCore, Qt
from LGA_NKS_Shared.LGA_NKS_MessageBox import show_warning
QApplication = QtWidgets.QApplication
QMessageBox = QtWidgets.QMessageBox
QDialog = QtWidgets.QDialog
QObject = QtCore.QObject
QRunnable = QtCore.QRunnable
QThreadPool = QtCore.QThreadPool
Signal = QtCore.Signal
Slot = QtCore.Slot

# Agregar el directorio actual al sys.path para importar módulos locales
import sys
import os
import tempfile
import urllib.request
from pathlib import Path
current_dir = Path(__file__).parent
if str(current_dir) not in sys.path:
    sys.path.insert(0, str(current_dir))

from LGA_NKS_Flow_CreateShot import (
    FlowStatusWindow,
    HieroOperations,
    ShotConfigDialog,
    ShotGridManager,
    WorkerSignals,
    debug_print,
    get_active_sequence_name,
    get_flow_credentials_secure,
    print_debug_messages,
    reviewers_config_from_task,
)

# Importar módulo de creación de carpetas
from LGA_NKS_Flow_CreateShot_Folders import (
    calculate_shot_base_path,
    create_folders_for_shot_tasks,
)
from LGA_NKS_Shared.LGA_NKS_ContextProfile import get_context_mode, is_shotsync_backend
from LGA_NKS_Shared.LGA_NKS_ProjectBackend import (
    in_project_scope,
    not_written_message,
    resolve_clip_backend,
)
from LGA_NKS_Shared.LGA_NKS_ShotSyncCli import (
    download_media as sp_download_media,
    run_command as sp_run_command,
)
from LGA_NKS_Shared.LGA_NKS_Flow_Task_Config import AVAILABLE_TASKS, get_available_task_names
from LGA_NKS_Shared.LGA_NKS_Flow_Reviewer_Config import REVIEWER_KEY_TO_NAME
from LGA_NKS_Shared.LGA_NKS_Flow_ReverseBackup import enqueue_reverse_flow_backup
from LGA_NKS_Shared.LGA_NKS_ShotSync_DualWrite import enqueue_dual_write


def tasks_by_name(tasks):
    """Las tasks del shot por el nombre con que las conoce el dialogo.

    El servidor puede tener "comp" donde el pack dice "Comp". Comparadas tal cual, la
    task figuraba como inexistente y Modify Shot creaba otra al lado.
    """
    known = {name.lower(): name for name in get_available_task_names()}
    named = {known.get(task["content"].lower(), task["content"]): task for task in tasks}
    named.update((task["content"], task) for task in tasks if task["content"] in named)
    return named


def _download_thumbnail(image_url):
    """Descarga la URL del thumbnail actual del shot a un JPG temporal.
    Returns: ruta temporal o None si no hay URL o falla la descarga."""
    if not image_url:
        return None
    try:
        fd, temp_path = tempfile.mkstemp(prefix="LGA_ModifyThumb_", suffix=".jpg")
        os.close(fd)
        with urllib.request.urlopen(image_url, timeout=15) as resp:
            data = resp.read()
        with open(temp_path, "wb") as f:
            f.write(data)
        if os.path.getsize(temp_path) > 0:
            return temp_path
        return None
    except Exception as e:
        debug_print(f"No se pudo descargar el thumbnail actual del shot: {e}")
        return None


class ShotDataSignals(QObject):
    loaded = Signal(object, object, int)  # shot, tasks, project_id
    error = Signal(str)
    debug_output = Signal()


class LoadShotInfoWorker(QRunnable):
    def __init__(self, project_name, shot_code, project_backend=None):
        super(LoadShotInfoWorker, self).__init__()
        self.project_name = project_name
        self.shot_code = shot_code
        self.project_backend = project_backend
        self.signals = ShotDataSignals()

    @Slot()
    @in_project_scope
    def run(self):
        try:
            debug_print(
                f"Iniciando carga de informacion del shot: {self.project_name} / {self.shot_code}"
            )
            if is_shotsync_backend():
                try:
                    from LGA_NKS_Flow_S3_Panel_py.LGA_NKS_ShotSync_Shots import (
                        ShotSyncShotManager,
                    )
                except ImportError:
                    from LGA_NKS_ShotSync_Shots import ShotSyncShotManager

                ctx = get_context_mode()
                sg_manager = ShotSyncShotManager(context_mode=ctx, logger=debug_print)
                project_id = sg_manager.get_project_id(self.project_name)
                if not project_id:
                    self.signals.debug_output.emit()
                    self.signals.error.emit(
                        f"No se encontró el proyecto '{self.project_name}' en ShotSync."
                    )
                    return
                shot, tasks, _ = sg_manager.find_shot_and_tasks(
                    self.project_name,
                    self.shot_code,
                    shot_config=None,
                    thumbnail_path=None,
                    create_if_missing=False,
                )
                if not shot:
                    self.signals.debug_output.emit()
                    self.signals.error.emit(
                        f"El shot '{self.shot_code}' no existe en ShotSync (usa Create Shot)."
                    )
                    return

                media_url = shot.get("thumb_url") or ""
                if not media_url and shot.get("thumb_key"):
                    try:
                        passes = sp_run_command(
                            "media.refresh_passes",
                            {"shot_ids": [int(shot["id"])]},
                            context=ctx,
                        )
                        shot_passes = (passes.data.get("shots") or {}).get(
                            str(shot["id"])
                        ) or {}
                        media_url = shot_passes.get("thumb_url") or ""
                    except Exception:
                        media_url = ""
                local_thumb = None
                if media_url:
                    fd, temp_path = tempfile.mkstemp(prefix="LGA_ModifyThumb_", suffix=".jpg")
                    os.close(fd)
                    try:
                        sp_download_media(media_url, temp_path, context=ctx)
                        if os.path.exists(temp_path) and os.path.getsize(temp_path) > 0:
                            local_thumb = temp_path
                    except Exception as exc:
                        debug_print(f"[ShotSync] Error descargando thumb actual: {exc}")
                    finally:
                        if local_thumb is None and os.path.exists(temp_path):
                            try:
                                os.remove(temp_path)
                            except OSError:
                                pass
                shot["_local_thumb_path"] = local_thumb
                shot["_missing_reviewers"] = sg_manager.missing_reviewer_keys(
                    project_id, list(REVIEWER_KEY_TO_NAME)
                )
                self.signals.loaded.emit(shot, tasks or [], project_id)
                self.signals.debug_output.emit()
                return

            sg_url, sg_login, sg_password = get_flow_credentials_secure()
            if not all([sg_url, sg_login, sg_password]):
                self.signals.debug_output.emit()
                self.signals.error.emit(
                    "No se pudieron obtener las credenciales de Flow desde SecureConfig."
                )
                return

            sg_manager = ShotGridManager(sg_url, sg_login, sg_password)
            if not sg_manager.sg:
                self.signals.debug_output.emit()
                self.signals.error.emit("No se pudo inicializar la conexión a ShotGrid.")
                return

            project_id = sg_manager.get_project_id(self.project_name)
            if not project_id:
                self.signals.debug_output.emit()
                self.signals.error.emit(
                    f"No se encontró el proyecto '{self.project_name}' en Flow."
                )
                return

            shot, tasks, _ = sg_manager.find_shot_and_tasks(
                self.project_name,
                self.shot_code,
                shot_config=None,
                thumbnail_path=None,
                create_if_missing=False,
            )

            if not shot:
                self.signals.debug_output.emit()
                self.signals.error.emit(
                    f"El shot '{self.shot_code}' no existe en Flow (usa Create Shot)."
                )
                return

            # Descargar el thumbnail actual del shot (si tiene) para mostrarlo en el
            # dialogo. Se hace aca porque ya estamos en un hilo separado.
            shot["_local_thumb_path"] = _download_thumbnail(shot.get("image"))

            debug_print(
                f"Informacion cargada correctamente para shot '{self.shot_code}'"
            )
            self.signals.loaded.emit(shot, tasks or [], project_id)
            self.signals.debug_output.emit()
        except Exception as e:
            debug_print(f"Error cargando informacion del shot: {e}")
            self.signals.debug_output.emit()
            self.signals.error.emit(str(e))


class ModifyShotWorker(QRunnable):
    def __init__(
        self,
        shot_config,
        clip_info,
        shot_data,
        existing_tasks,
        project_id,
        original_description,
        thumbnail_path=None,
    ):
        super(ModifyShotWorker, self).__init__()
        self.shot_config = shot_config
        self.clip_info = clip_info
        self.project_backend = clip_info.get("project_backend")
        self.shot_data = shot_data
        self.existing_tasks = existing_tasks or []
        self.project_id = project_id
        self.original_description = original_description or ""
        self.thumbnail_path = thumbnail_path
        self.signals = WorkerSignals()

    def _create_folders_for_new_tasks(self, created_task_names):
        """Crea carpetas en disco para las tasks nuevas y devuelve texto de error si fallo."""
        if not (created_task_names and self.clip_info.get("file_path")):
            return None
        debug_print(
            f"Creando carpetas - created_task_names: {len(created_task_names)}, "
            f"file_path: {self.clip_info.get('file_path')}"
        )
        shot_base_path = calculate_shot_base_path(self.clip_info["file_path"])
        debug_print(f"shot_base_path calculado: {shot_base_path}")
        if not shot_base_path:
            debug_print("No se pudo calcular shot_base_path")
            self.signals.step_update.emit(
                "No se pudo calcular la ruta base para crear carpetas"
            )
            return "calcular ruta base de carpetas"

        new_task_names = list(created_task_names)
        debug_print(f"new_task_names: {new_task_names}")
        self.signals.step_update.emit(
            f"Creando carpetas para {len(new_task_names)} task(s) nueva(s)..."
        )
        try:
            folder_result, folder_logs = create_folders_for_shot_tasks(
                shot_base_path, new_task_names
            )
            for log_msg in folder_logs:
                debug_print(log_msg)

            if (
                isinstance(folder_result, dict)
                and "created" in folder_result
                and "existing" in folder_result
            ):
                created_folders = len(folder_result["created"])
                existing_folders = len(folder_result["existing"])
                failed_folders = folder_result.get("failed") or []
                self.signals.step_update.emit(
                    f"Carpetas procesadas: {created_folders} creadas, {existing_folders} ya existían"
                )
                if failed_folders:
                    return f"crear {len(failed_folders)} carpeta(s)"
                return None

            debug_print(
                f"ERROR: folder_result no tiene el formato esperado: {type(folder_result)}"
            )
            debug_print(f"folder_result contenido: {folder_result}")
            self.signals.step_update.emit(
                "ERROR: Resultado de creación de carpetas inválido"
            )
            return "crear carpetas (resultado invalido)"
        except Exception as exc:
            debug_print(f"ERROR creando carpetas: {exc}")
            self.signals.step_update.emit(f"ERROR creando carpetas: {exc}")
            return f"crear carpetas ({exc})"

    @Slot()
    @in_project_scope
    def run(self):
        try:
            debug_print(
                f"Iniciando modificacion del shot: {self.clip_info.get('shot_code')}"
            )
            self.signals.shot_info_ready.emit(
                self.clip_info["shot_code"], self.clip_info["project_name"]
            )
            self.signals.step_update.emit("Preparando modificación del shot...")

            if is_shotsync_backend():
                try:
                    from LGA_NKS_Flow_S3_Panel_py.LGA_NKS_ShotSync_Shots import (
                        ShotSyncShotManager,
                    )
                except ImportError:
                    from LGA_NKS_ShotSync_Shots import ShotSyncShotManager

                sg_manager = ShotSyncShotManager(
                    context_mode=get_context_mode(), logger=debug_print
                )
                sg_manager._shot_project_map[int(self.shot_data["id"])] = int(
                    self.project_id
                )
                sg_manager._inspect(int(self.project_id))
            else:
                sg_url, sg_login, sg_password = get_flow_credentials_secure()
                if not all([sg_url, sg_login, sg_password]):
                    self.signals.debug_output.emit()
                    self.signals.error.emit(
                        "No se pudieron obtener las credenciales de Flow desde SecureConfig."
                    )
                    return

                sg_manager = ShotGridManager(sg_url, sg_login, sg_password)
                if not sg_manager.sg:
                    self.signals.debug_output.emit()
                    self.signals.error.emit("No se pudo inicializar la conexión a ShotGrid.")
                    return

            shot_id = self.shot_data["id"]
            existing_task_map = tasks_by_name(self.existing_tasks)
            tasks_config = self.shot_config.get("tasks", {})

            tasks_to_create = []
            tasks_to_delete = []

            for task_name, task_cfg in tasks_config.items():
                enabled_now = task_cfg.get("enabled", False)
                existed = task_name in existing_task_map

                if existed and not enabled_now:
                    tasks_to_delete.append(existing_task_map[task_name])
                elif not existed and enabled_now:
                    tasks_to_create.append((task_name, task_cfg))

            created_count = 0
            deleted_count = 0
            dual_deleted_task_ids = []
            deleted_task_names = []
            created_task_names = []
            dual_created_tasks = []
            failed_ops = []

            for task in tasks_to_delete:
                task_name = task["content"]
                self.signals.step_update.emit(f"Eliminando task '{task_name}'...")
                if sg_manager.delete_task(task["id"]):
                    deleted_count += 1
                    dual_deleted_task_ids.append(int(task["id"]))
                    deleted_task_names.append(task_name)
                else:
                    failed_ops.append(f"eliminar task '{task_name}'")
                    self.signals.step_update.emit(
                        f"ERROR eliminando task '{task_name}'."
                    )

            for task_name, task_cfg in tasks_to_create:
                self.signals.step_update.emit(f"Creando task '{task_name}'...")
                success = sg_manager.create_task_for_shot(
                    project_id=self.project_id,
                    shot_id=shot_id,
                    task_name=task_name,
                    task_config=task_cfg,
                    shot_description=self.shot_config["description"],
                )
                if success:
                    created_count += 1
                    created_task_names.append(task_name)
                    if isinstance(success, dict) and success.get("_reviewers_error"):
                        failed_ops.append(
                            f"reviewers de task '{task_name}' ({success['_reviewers_error']})"
                        )
                    if isinstance(success, dict) and success.get("_dual_meta"):
                        dual_created_tasks.append(success["_dual_meta"])
                    elif isinstance(success, dict) and success.get("id"):
                        step_code = next(
                            (
                                cfg["pipeline_step"]
                                for cfg in AVAILABLE_TASKS
                                if cfg["name"] == task_name
                            ),
                            task_name,
                        )
                        est_days = float(task_cfg.get("estimated_days") or 0)
                        dual_created_tasks.append(
                            {
                                "id": int(success["id"]),
                                "content": task_name,
                                "step_code": step_code,
                                "status": task_cfg.get("task_status", "noread"),
                                "description": (
                                    str(self.shot_config["description"])
                                    if task_cfg.get("copy_description", False)
                                    and self.shot_config["description"]
                                    else ""
                                ),
                                "estimated_days": est_days,
                                "est_mins": (
                                    int(round(est_days * 0.7 * 480))
                                    if est_days > 0
                                    else None
                                ),
                                "reviewer_ids": [],
                                "reviewers": dict(task_cfg.get("reviewers") or {}),
                            }
                        )
                else:
                    failed_ops.append(f"crear task '{task_name}'")
                    self.signals.step_update.emit(
                        f"ERROR creando task '{task_name}'. Revisa los logs."
                    )

            # ==================================================================================
            # CREAR CARPETAS PARA LAS NUEVAS TASKS
            # ==================================================================================
            folder_err = self._create_folders_for_new_tasks(created_task_names)
            if folder_err:
                failed_ops.append(folder_err)

            updated_tasks = sg_manager.find_tasks_for_shot(shot_id)
            new_description = self.shot_config["description"] or ""
            description_changed = (
                new_description.strip() != self.original_description.strip()
            )
            shot_desc_ok = False
            updated_desc_tasks = []
            description_applied = False

            if description_changed:
                self.signals.step_update.emit(
                    "Actualizando descripcion del shot y sus tasks..."
                )
                shot_desc_ok = bool(
                    sg_manager.update_shot_description(shot_id, new_description)
                )
                if not shot_desc_ok:
                    failed_ops.append("descripcion del shot")
                for task in updated_tasks:
                    if sg_manager.update_task_description(task["id"], new_description):
                        updated_desc_tasks.append(task)
                    else:
                        t_label = task.get("content") or task.get("id")
                        failed_ops.append(f"descripcion de task '{t_label}'")
                description_applied = shot_desc_ok or bool(updated_desc_tasks)

            # ----- Estado y prioridad del SHOT -----
            shot_status_changed = False
            new_shot_status = self.shot_config.get("shot_status")
            if new_shot_status and new_shot_status != self.shot_data.get("sg_status_list"):
                self.signals.step_update.emit("Actualizando estado del shot...")
                if sg_manager.update_shot_status(shot_id, new_shot_status):
                    shot_status_changed = True
                else:
                    failed_ops.append("estado del shot")

            priority_changed = False
            new_priority = "high" if self.shot_config.get("high_priority") else "normal"
            old_priority = (self.shot_data.get("sg_prioridad") or "normal").lower()
            if new_priority != old_priority:
                self.signals.step_update.emit("Actualizando prioridad del shot...")
                if sg_manager.update_shot_priority(shot_id, new_priority):
                    priority_changed = True
                else:
                    failed_ops.append("prioridad del shot")

            # ----- Estado y reviewers de TASKS existentes habilitadas -----
            tasks_updated = 0
            dual_updated_tasks = []
            for task_name, task_cfg in tasks_config.items():
                if not task_cfg.get("enabled", False):
                    continue
                existing = existing_task_map.get(task_name)
                if not existing:
                    continue  # task nueva: ya se creo con su estado/reviewers
                changed_here = False
                dual_task_diff = {"task_id": int(existing["id"]), "name": task_name}
                new_status = task_cfg.get("task_status")
                if new_status and new_status != existing.get("sg_status_list"):
                    self.signals.step_update.emit(
                        f"Actualizando estado de task '{task_name}'..."
                    )
                    if sg_manager.update_task_status(existing["id"], new_status):
                        changed_here = True
                        dual_task_diff["status"] = new_status
                    else:
                        failed_ops.append(f"estado de task '{task_name}'")
                # Reviewers: comparar UI vs Flow y actualizar solo si cambiaron
                desired_rev = task_cfg.get("reviewers", {})
                current_rev = reviewers_config_from_task(existing)
                if desired_rev != current_rev:
                    self.signals.step_update.emit(
                        f"Actualizando reviewers de task '{task_name}'..."
                    )
                    if sg_manager.update_task_reviewers(existing["id"], desired_rev):
                        changed_here = True
                        dual_task_diff["reviewer_ids"] = list(
                            getattr(sg_manager, "last_resolved_reviewer_ids", []) or []
                        )
                        dual_task_diff["reviewers"] = dict(desired_rev or {})
                    else:
                        reason = getattr(sg_manager, "last_error", "")
                        failed_ops.append(
                            f"reviewers de task '{task_name}'" + (f" ({reason})" if reason else "")
                        )
                if changed_here:
                    tasks_updated += 1
                    dual_updated_tasks.append(dual_task_diff)

            # Subir el thumbnail capturado en el dialogo (si el usuario tomo uno)
            thumb_uploaded = False
            if self.thumbnail_path:
                self.signals.step_update.emit("Uploading thumbnail...")
                if sg_manager.upload_thumbnail("Shot", shot_id, self.thumbnail_path):
                    thumb_uploaded = True
                else:
                    failed_ops.append("subir thumbnail")
                    self.signals.step_update.emit("ERROR subiendo el thumbnail.")

            # Dual-Write silencioso ANTES de que finally borre self.thumbnail_path
            if any(
                [
                    dual_deleted_task_ids,
                    dual_created_tasks,
                    description_applied,
                    shot_status_changed,
                    priority_changed,
                    dual_updated_tasks,
                    thumb_uploaded,
                ]
            ):
                seq_entity = (
                    self.shot_data.get("sg_sequence")
                    if isinstance(self.shot_data, dict)
                    else None
                )
                seq_id = (
                    seq_entity.get("id") if isinstance(seq_entity, dict) else None
                )
                seq_name = (
                    (seq_entity.get("name") or seq_entity.get("code"))
                    if isinstance(seq_entity, dict)
                    else None
                ) or self.shot_config.get("sequence_name")
                has_new_thumb = bool(
                    thumb_uploaded
                    and self.thumbnail_path
                    and os.path.exists(self.thumbnail_path)
                )
                shot_code_str = str(
                    (self.shot_data.get("code") if isinstance(self.shot_data, dict) else None)
                    or self.clip_info.get("shot_code")
                    or ""
                )
                if is_shotsync_backend():
                    enqueue_reverse_flow_backup(
                        "modify_shot",
                        {
                            "project_name": str(self.clip_info.get("project_name") or ""),
                            "shot_code": shot_code_str,
                            "deleted_task_names": deleted_task_names,
                            "created_tasks": dual_created_tasks,
                            "description_changed": bool(description_applied),
                            "shot_description_changed": bool(shot_desc_ok),
                            "description": new_description if description_applied else None,
                            "description_task_names": (
                                [
                                    str(t["content"])
                                    for t in updated_desc_tasks
                                    if isinstance(t, dict) and t.get("content")
                                ]
                                if description_applied
                                else []
                            ),
                            "new_shot_status": new_shot_status if shot_status_changed else None,
                            "new_priority": (
                                (1 if new_priority == "high" else 0)
                                if priority_changed
                                else None
                            ),
                            "updated_tasks": dual_updated_tasks,
                            "thumbnail_path": self.thumbnail_path if has_new_thumb else None,
                        },
                        temp_files=[self.thumbnail_path] if has_new_thumb else None,
                    )
                else:
                    enqueue_dual_write(
                        "modify_shot",
                        {
                            "project_id": int(self.project_id) if self.project_id else None,
                            "shot_id": int(shot_id),
                            "shot_code": shot_code_str,
                            "sequence_id": int(seq_id) if seq_id else None,
                            "sequence_name": str(seq_name or ""),
                            "deleted_task_ids": dual_deleted_task_ids,
                            "created_tasks": dual_created_tasks,
                            "description_changed": bool(description_applied),
                            "description": new_description if description_applied else None,
                            "description_task_ids": (
                                [
                                    int(t["id"])
                                    for t in updated_desc_tasks
                                    if isinstance(t, dict) and t.get("id")
                                ]
                                if description_applied
                                else []
                            ),
                            "new_shot_status": new_shot_status if shot_status_changed else None,
                            "new_priority": (
                                (1 if new_priority == "high" else 0)
                                if priority_changed
                                else None
                            ),
                            "updated_tasks": dual_updated_tasks,
                            "thumbnail_path": self.thumbnail_path if has_new_thumb else None,
                        },
                        temp_files=[self.thumbnail_path] if has_new_thumb else None,
                    )

            self.signals.debug_output.emit()

            summary_parts = []
            if created_count:
                summary_parts.append(f"{created_count} task(s) nueva(s)")
            if deleted_count:
                summary_parts.append(f"{deleted_count} task(s) eliminada(s)")
            if description_applied:
                summary_parts.append("descripcion actualizada")
            if shot_status_changed:
                summary_parts.append("estado del shot")
            if priority_changed:
                summary_parts.append("prioridad")
            if tasks_updated:
                summary_parts.append(f"{tasks_updated} task(s) actualizada(s)")
            if thumb_uploaded:
                summary_parts.append("thumbnail actualizado")

            if failed_ops:
                failed_text = ", ".join(failed_ops)
                if summary_parts:
                    summary = ", ".join(summary_parts)
                    self.signals.finished.emit(
                        False,
                        f"Modificacion parcial ({summary}). Fallo: {failed_text}.",
                    )
                else:
                    self.signals.finished.emit(
                        False,
                        f"No se pudieron aplicar los cambios. Fallo: {failed_text}.",
                    )
            elif summary_parts:
                summary = ", ".join(summary_parts)
                self.signals.finished.emit(
                    True, f"Shot modificado correctamente ({summary})."
                )
            else:
                self.signals.finished.emit(
                    True, "No se detectaron cambios para aplicar en el shot."
                )
        except Exception as e:
            debug_print(f"Error en ModifyShotWorker: {e}")
            self.signals.debug_output.emit()
            self.signals.error.emit(f"Error modificando shot: {str(e)}")
        finally:
            # Borrar el thumbnail temporal capturado (ya fue subido o ya no se usa)
            if self.thumbnail_path and os.path.exists(self.thumbnail_path):
                try:
                    os.remove(self.thumbnail_path)
                except Exception as e:
                    debug_print(f"No se pudo borrar el thumbnail temporal: {e}")


_loader_window = None
_status_window = None
_config_dialog = None


def _show_error(message):
    show_warning(None, "Modify Shot", message)


def _launch_config_dialog(
    clip_info, sequence_name, shot_data, tasks, project_id, loader_window
):
    global _loader_window, _config_dialog

    if loader_window:
        loader_window.hide()
    if _loader_window is loader_window:
        _loader_window = None

    debug_print("Mostrando dialogo de configuracion en modo Modify Shot")
    dialog = ShotConfigDialog(
        clips_info=[clip_info],
        sequence_name=sequence_name,
        dialog_mode="modify",
        action_button_label="Modify Shot",
        allow_thumbnail_creation=False,
        existing_thumb_path=shot_data.get("_local_thumb_path"),
    )

    existing_tasks_map = tasks_by_name(tasks)
    # Modify Shot: campos EDITABLES (estado, prioridad, reviewers) y prefilled con
    # los valores reales de Flow.
    dialog.prefill_from_existing_shot(
        shot_data, existing_tasks_map, lock_existing_task_fields=False
    )
    dialog.disable_not_allowed(clip_info.get("project_backend"))
    dialog.disable_missing_reviewers(shot_data.get("_missing_reviewers"))

    _config_dialog = dialog
    dialog.finished.connect(
        lambda result, config_dialog=dialog: _handle_config_dialog_finished(
            result,
            config_dialog,
            clip_info,
            shot_data,
            tasks,
            project_id,
        )
    )
    dialog.show()


def _handle_config_dialog_finished(
    result, dialog, clip_info, shot_data, tasks, project_id
):
    global _config_dialog, _status_window

    if result != QDialog.Accepted:
        debug_print("Dialogo Modify Shot cancelado por el usuario", level="warning")
        dialog.cleanup_thumbnail()
        if _config_dialog is dialog:
            _config_dialog = None
        dialog.deleteLater()
        return

    shot_config = dialog.get_config()
    # Snapshot capturado en el dialogo (Take Snapshot), si hubo. Lo leemos ANTES de
    # cleanup y lo desligamos del dialogo para que cleanup_thumbnail no lo borre:
    # lo sube y lo borra el worker.
    new_thumbnail_path = dialog.thumbnail_path
    dialog.thumbnail_path = None
    dialog.cleanup_thumbnail()
    if _config_dialog is dialog:
        _config_dialog = None
    dialog.deleteLater()
    if not shot_config:
        debug_print("No se obtuvo configuracion para Modify Shot", level="warning")
        if new_thumbnail_path and os.path.exists(new_thumbnail_path):
            try:
                os.remove(new_thumbnail_path)
            except Exception:
                pass
        return

    _status_window = FlowStatusWindow("modificar shot")
    _status_window.show()
    _status_window.show_processing_message()

    worker = ModifyShotWorker(
        shot_config=shot_config,
        clip_info=clip_info,
        shot_data=shot_data,
        existing_tasks=tasks,
        project_id=project_id,
        original_description=shot_data.get("description", "") or "",
        thumbnail_path=new_thumbnail_path,
    )

    worker.signals.shot_info_ready.connect(
        lambda shot_name, project_name, window=_status_window: window.update_shot_info(
            shot_name, project_name
        )
    )
    worker.signals.step_update.connect(
        lambda message, window=_status_window: window.show_step_message(message)
    )
    worker.signals.finished.connect(
        lambda success, message, window=_status_window: (
            (window.show_success(message) if success else window.show_error(message))
            if window
            else None
        )
    )
    worker.signals.error.connect(
        lambda error_msg, window=_status_window: (
            window.show_error(error_msg) if window else None
        )
    )
    worker.signals.debug_output.connect(lambda: print_debug_messages())

    QThreadPool.globalInstance().start(worker)


def modify_shot_from_selected_clip():
    debug_print("=== Iniciando LGA_NKS_Flow_ModifyShot ===")
    app = QApplication.instance()
    if app is None:
        app = QApplication([])

    hiero_ops_temp = HieroOperations(None)
    clips_info = hiero_ops_temp.get_selected_clips_info()

    if not clips_info:
        debug_print("No se encontraron clips seleccionados para modificar", level="warning")
        _show_error("No se encontraron clips seleccionados en Hiero.")
        return

    if len(clips_info) != 1:
        debug_print("Modify Shot requiere un solo clip", level="warning")
        _show_error("Modify Shot solo admite un clip seleccionado a la vez.")
        return

    clip_info = clips_info[0]

    if not clip_info.get("project_name") or not clip_info.get("shot_code"):
        debug_print("No se pudo extraer proyecto/shot del clip", level="warning")
        _show_error("No se pudo extraer el proyecto o shot del clip seleccionado.")
        return

    # Con que app se trabaja este plano. Se elige una vez y viaja en clip_info.
    target = resolve_clip_backend(clip_info["file_path"], clip_info["base_name"])
    if not target.certain:
        _show_error(not_written_message(target))
        return
    clip_info["project_backend"] = target

    # Secuencia: primario desde la ruta del clip (segmento despues de VFX-NOMBRE),
    # fallback al nombre del timeline de Hiero. Ver docs/Docu_ProjectName_Extraction.md.
    sequence_name = get_active_sequence_name(clip_info.get("file_path"))
    if not sequence_name:
        debug_print("No se pudo obtener nombre de secuencia activa", level="warning")
        _show_error(
            "No se pudo obtener el nombre de la secuencia activa en Hiero."
        )
        return

    global _loader_window
    _loader_window = FlowStatusWindow("modificar shot")
    _loader_window.show()
    _loader_window.show_step_message("Loading shot...")

    loader = LoadShotInfoWorker(
        clip_info["project_name"],
        clip_info["shot_code"],
        target,
    )

    loader.signals.loaded.connect(
        lambda shot, tasks, project_id: _launch_config_dialog(
            clip_info, sequence_name, shot, tasks, project_id, _loader_window
        )
    )
    loader.signals.error.connect(
        lambda message: (
            _loader_window.show_error(message) if _loader_window else None
        )
    )
    loader.signals.debug_output.connect(lambda: print_debug_messages())

    QThreadPool.globalInstance().start(loader)


def main():
    modify_shot_from_selected_clip()


if __name__ == "__main__":
    main()
