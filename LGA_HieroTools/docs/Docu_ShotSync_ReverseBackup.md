# Backup inverso silencioso ShotSync -> Flow

## Por qué existe

Durante la migración gradual de estudio, los artistas nuevos trabajan directamente contra **ShotSync** (sin usuario en Flow y sin acceso web), mientras que el resto del equipo continúa usando **PipeSync** (con Flow como fuente). Cuando un reviewer o coordinador opera `LGA_HieroTools` en modo **ShotSync**, los cambios confirmados se aplican primero en ShotSync y `LGA_NKS_Flow_ReverseBackup.py` los replica en segundo plano hacia **Flow** (`wanka.shotgrid.autodesk.com`) vía `shotgun_api3`, para que los artistas que siguen en `PipeSync` vean las devoluciones, prioridades, asignaciones y media sin fricción.

## Guardias y reglas de diseño

1. **Solo Studio + ShotSync**: se desactiva de inmediato en contexto `client`, con `SHOTSYNC_REVERSE_FLOW_DISABLE=1` o con `<state_dir>/reverse_flow_override.json` (`{"enabled": false}`). Además, el worker re-valida `is_reverse_backup_enabled()` dentro de `execute_job()` antes de conectar a Flow y `_load_studio_flow_credentials()` devuelve `(None, None, None)` en contexto `client` sin caer al fallback genérico.
2. **Dominio estricto de Flow**: solo escribe contra `wanka.shotgrid.autodesk.com` (salvo `SHOTSYNC_REVERSE_ALLOW_TEST_FLOW=1` en pruebas).
3. **Cero bucles**: usa `shotgun_api3` directamente y nunca invoca `enqueue_dual_write()`.
4. **Cero lanzamiento de Nuke/Hiero**: reutiliza `is_safe_python_executable()` y `resolve_background_python()` de `LGA_NKS_ShotSync_DualWrite.py` (incluyendo los runtimes embebidos de PipeSync y ShotSync como `ShotSync_py.exe` / `ShotSync_py`); si no hay intérprete externo seguro, ejecuta en `threading.Thread(..., daemon=True)`.
5. **Escritura atómica, lock inter-proceso y staging síncrono (`staging/<uuid>/`)**: antes de retornar, copia los archivos temporales que Hiero borra al cerrar el diálogo o en `finally:` (`ReviewPic_Cache`, capturas de thumbnail/slate) y escribe el archivo de job de forma atómica (`tempfile.mkstemp` + `os.replace`). Si el encolado falla o retorna `False`, registra el error y limpia `staging/<uuid>/` y el job para no dejar temporales huérfanos; al finalizar normalmente, el worker elimina `staging/<uuid>/` en `finally:`. En corridas reales (`sg=None`), `_reverse_lock()` serializa procesos concurrentes sobre `reverse.lock` y protege la rotación del JSONL (`reverse_log.lock`).
6. **Resolución por claves naturales y reporte fiel**: resuelve `Project`, `Shot`, `Task`, `Version` (acotada al `Shot` y sin cruce ambiguo por `_vNNN`, tomando la última ocurrencia `_vN`), `Step` (priorizando `entity_type='Shot'` por `code`/`short_name` con fallback general) y `HumanUser` (con `find_person()`, ver «Buscar personas en Flow»). Si un shot, versión o usuario existe solo en ShotSync, o si falla parcialmente una subida/creación/borrado en `push`, `create_shot` o `modify_shot`, registra `status: "skipped"` o `"partial"` con `errors`/`skipped` en `shotsync_reverse_flow_backup.jsonl` (LF, rotado a 5 MB) sin mostrar errores al usuario.
7. **Notificación local a PipeSync**: en `push`, tras actualizar `Task.sg_status_list`, avisa a `PipeSync_Events` (`backend="pipesync"`).

## Buscar personas en Flow

Una cuenta de Flow puede no tener permiso para leer el mail de los demás. En ese caso `sg.find("HumanUser", [["email", "is", ...]])` no falla: Flow ignora la condición y devuelve a todos, empezando por la cuenta más vieja, que es la de plantilla. Tomar la primera fila manda la nota a esa cuenta. Con una cuenta de administrador no se nota.

Por eso toda búsqueda de personas pasa por `find_person()` (`LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_Flow_People.py`):

- Prueba por mail, después por login y al final por nombre exacto. Una fila vale sólo si trae ese dato y coincide, sin distinguir mayúsculas.
- Si queda más de un candidato, no elige. Un homónimo con otro mail a la vista se descarta.
- Nunca devuelve una cuenta deshabilitada ni una de `NOT_PEOPLE`.

Si no encuentra a nadie, la nota se manda sin ese destinatario y el resultado es `partial`, con `recipient_not_in_flow:<nombre>` en `skipped`. Un reviewer que falta queda como `reviewer_not_in_flow:<nombre>`; si no aparece ninguno de los pedidos, la lista que tenía la task no se toca.

`own_firstname()` resuelve el nombre de pila de la cuenta que entró, para el asunto de la nota.

La usan también `LGA_NKS_Flow_Push_connector.py` (`get_author_firstname`), `LGA_NKS_Flow_CreateShot.py` (`resolve_reviewer_ids`) y `LGA_NKS_Flow_Assign_Assignee.py` (`ShotGridManager.find_user_by_name`). Pruebas: `LGA_HieroTools/tests/test_flow_people.py`.

## Cuando una copia no llega

La copia corre en otro proceso y termina después de la acción, que ya quedó en ShotSync. Lo que no llega a Flow se cuenta en `<state_dir>/copy_failures.json` (`{"count": 3, "shot": "PROJA_101_0010"}`) y el Projects Panel lo muestra en una línea, con un botón `Dismiss` que borra ese archivo. No frena ni demora nada, y no reintenta: el detalle está en `shotsync_reverse_flow_backup.jsonl`.

- **Cuenta:** un error, credenciales de Flow que faltan, un shot, task o versión que no está en Flow, o un adjunto que no subió (`_is_copy_failure()`).
- **No cuenta:** lo que sólo existe en ShotSync, porque no hay a quién avisarle: un proyecto o una persona que no están en Flow (`_NOT_A_FAILURE`, `_NOT_A_FAILURE_ITEMS`).
- **Cómo se entera el panel:** `_refresh_copy_notice()` lee el archivo con cada escaneo, y un `QFileSystemWatcher` sobre la carpeta avisa cuando cambia. No hay timer. Si la carpeta todavía no existe, se empieza a mirar en el escaneo siguiente.
- En client no hay copia, así que la línea no sale.

## Cómo sacar la copia

Cuando nadie del estudio use PipeSync:

1. Las siete llamadas a `enqueue_reverse_flow_backup()` de la tabla de abajo, con su import, y lo que arma sus datos (`reverse_meta`, `reverse_items`).
2. En `LGA_NKS_Projects_Panel.py`: el import `flow_copy`, `_copy_watcher`, `_refresh_copy_notice()` y `on_copy_notice_dismissed()`. En `LGA_NKS_UIManager.py`: `_build_copy_notice()`, su conexión y el tooltip `copy_failures`.
3. `LGA_NKS_Flow_ReverseBackup.py`, `tests/test_reverse_flow_backup.py`, `CopyNoticeTests` de `tests/test_local_sync.py` y este documento.

`LGA_NKS_Flow_People.py` se queda: lo usan las tools que trabajan contra Flow en client.

## Las 7 rutas conectadas

| Ruta | `op` | Qué replica en Flow |
| --- | --- | --- |
| Review Status Push (`LGA_NKS_Flow_Push.py` + `LGA_NKS_ShotSync_Push.py`) | `push` | `Submission Note` (si aplica), `Task.sg_status_list`, `Version.sg_status_list` (`vwd`/`rev`), `Note` con `subject` consistente, destinatarios y adjuntos staged (`annot_version_<id>.<frame:04d><ext>` en `review_images`, basename en `extra_images`, con hasta 2 reintentos), creando nota solo si `note_applied` es `True` y el estado es `note_capable` |
| Assign Assignee (`LGA_NKS_Flow_Assign_Assignee.py`) | `assign_assignee` | Alta del proyecto en `HumanUser.projects` (con fallback a `Project.users`) y asignación en `Task.task_assignees` (saltea usuarios solo en ShotSync) |
| Clear Assignees (`LGA_NKS_Flow_Clear_Assignees.py`) | `clear_assignees` | Limpia `Task.task_assignees` |
| Shot Priority (`LGA_NKS_Flow_ShotPriority.py`) | `shot_priority` | Actualiza `Shot.sg_prioridad` (`high` / `None`) |
| Update Thumb / Slate Frame (`LGA_NKS_Flow_UpdateThumb.py`) | `shot_media` | Sube thumbnail o `sg_slate_frame` desde staging |
| Create Shot (`LGA_NKS_Flow_CreateShot.py`) | `create_shot` | Asegura `Sequence`, crea `Shot`, `Task` (con `Step` por `code`/`short_name`, `sg_estdias` con reducción 30% y `task_reviewers`) y thumbnail |
| Modify Shot (`LGA_NKS_Flow_ModifyShot.py`) | `modify_shot` | Borra/crea/actualiza tasks (con `Step`, `sg_description`, `sg_estdias` y `task_reviewers`, incluyendo vaciar reviewers a `[]`), actualiza descripción en Shot y Tasks, estado, prioridad y thumbnail (sin disparar `enqueue_dual_write()` en modo ShotSync) |

## Referencias técnicas

- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_Flow_ReverseBackup.py` (`from LGA_NKS_Shared.LGA_NKS_Flow_ReverseBackup import enqueue_reverse_flow_backup, is_reverse_backup_enabled, ReverseFlowBackupWorker, run_job_file, append_reverse_log`; helpers internos `_reverse_lock`, `_stage_temp_files`, `_write_json_atomic`, `_load_studio_flow_credentials`, `_extract_version_number`, `_find_version`, `_find_human_user`, `_find_step`)
- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_ShotSync_DualWrite.py` (`from LGA_NKS_Shared.LGA_NKS_ShotSync_DualWrite import is_safe_python_executable, resolve_background_python, enqueue_dual_write`)
- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_PipeSyncEvents.py` (`from LGA_NKS_Shared.LGA_NKS_PipeSyncEvents import notify_task_status_changed, server_name`)
- `LGA_HieroTools/LGA_NKS_Shared/SecureConfig_Reader.py` (`from LGA_NKS_Shared.SecureConfig_Reader import decrypt, get_flow_credentials`)
- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_ContextProfile.py` (`from LGA_NKS_Shared.LGA_NKS_ContextProfile import get_context_mode, get_backend_mode, is_client_context, is_shotsync_backend, get_pipesync_config_dir, get_secure_config_path, get_key_path`)
- `LGA_HieroTools/LGA_NKS_Flow_Rev_Panel_py/LGA_NKS_Flow_Push.py` (`Worker.run`, `Push_Task_Status`, `push_from_selected_clips`)
- `LGA_HieroTools/LGA_NKS_Flow_Rev_Panel_py/LGA_NKS_ShotSync_Push.py` (`execute_shotsync_push_operation`, `_build_reverse_meta`, `_filter_versions`, `_pick_version`, `_extract_version_number`)
- `LGA_HieroTools/LGA_NKS_Assignee_Panel_py/LGA_NKS_Flow_Assign_Assignee.py` (`ShotSyncAssignManager`, `AssignSelectedTasksWorker.run`)
- `LGA_HieroTools/LGA_NKS_Assignee_Panel_py/LGA_NKS_Flow_Clear_Assignees.py` (`ClearSelectedTasksWorker.run`)
- `LGA_HieroTools/LGA_NKS_Flow_S3_Panel_py/LGA_NKS_Flow_ShotPriority.py` (`ShotSyncPriorityManager`, `toggle_shot_priority_from_selected_clip`)
- `LGA_HieroTools/LGA_NKS_Flow_S3_Panel_py/LGA_NKS_Flow_UpdateThumb.py` (`LoadShotWorker.run`, `UploadThumbWorker.run`)
- `LGA_HieroTools/LGA_NKS_Flow_S3_Panel_py/LGA_NKS_Flow_CreateShot.py` (`CreateShotWorker.run`) y `LGA_HieroTools/LGA_NKS_Flow_S3_Panel_py/LGA_NKS_ShotSync_Shots.py` (`ShotSyncShotManager.find_shot_and_tasks`, `create_shot`, `create_task_for_shot`)
- `LGA_HieroTools/LGA_NKS_Flow_S3_Panel_py/LGA_NKS_Flow_ModifyShot.py` (`LoadShotInfoWorker.run`, `ModifyShotWorker.run`)
- `LGA_HieroTools/tests/test_reverse_flow_backup.py`
