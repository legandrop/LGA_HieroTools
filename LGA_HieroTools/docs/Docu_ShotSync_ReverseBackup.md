# Backup inverso silencioso ShotSync -> Flow

## Por qué existe

Durante la migración gradual de estudio, los artistas nuevos trabajan directamente contra **ShotSync** (sin usuario en Flow y sin acceso web), mientras que el resto del equipo continúa usando **PipeSync** (con Flow como fuente). Cuando un reviewer o coordinador opera `LGA_HieroTools` en modo **ShotSync**, los cambios confirmados se aplican primero en ShotSync y `LGA_NKS_Flow_ReverseBackup.py` los replica en segundo plano hacia **Flow** (`wanka.shotgrid.autodesk.com`) vía `shotgun_api3`, para que los artistas que siguen en `PipeSync` vean las devoluciones, prioridades, asignaciones y media sin fricción.

## Auto-detección de backend

En `LGA_NKS_ContextProfile.py`, cuando no hay variable de entorno `LGA_HIEROTOOLS_BACKEND` ni override explícito `[Backend]` en `LGA_HieroTools_context.ini`:
- En contexto **Studio**, si existe una cache local de ShotSync (`pipesync.db` en la ruta de cache por defecto, `C:/Portable/LGA/ShotSync/cache/`, `C:/Portable/LGA_ShotSync/cache/`, `%LOCALAPPDATA%/Programs/LGA/ShotSync/cache/`, `%LOCALAPPDATA%/LGA/ShotSync/cache/`, o junto al `executable` de `ShotSync.json`), `get_configured_backend_mode()` selecciona `shotsync` automáticamente.
- Si no existe ninguna cache local de ShotSync, continúa usando `pipesync`.
- El contexto `client` sigue forzando `pipesync`.

## Guardias y reglas de diseño

1. **Solo Studio + ShotSync**: se desactiva de inmediato en contexto `client`, cuando el backend activo es `pipesync`, con `SHOTSYNC_REVERSE_FLOW_DISABLE=1` o con `<state_dir>/reverse_flow_override.json` (`{"enabled": false}`).
2. **Dominio estricto de Flow**: solo escribe contra `wanka.shotgrid.autodesk.com` (salvo `SHOTSYNC_REVERSE_ALLOW_TEST_FLOW=1` en pruebas).
3. **Cero bucles**: usa `shotgun_api3` directamente y nunca invoca `enqueue_dual_write()`.
4. **Cero lanzamiento de Nuke/Hiero**: reutiliza `is_safe_python_executable()` y `resolve_background_python()` de `LGA_NKS_ShotSync_DualWrite.py`; si no hay intérprete externo seguro, ejecuta en `threading.Thread(..., daemon=True)`.
5. **Staging síncrono (`staging/<uuid>/`)**: antes de retornar, copia los archivos temporales que Hiero borra al cerrar el diálogo o en `finally:` (`ReviewPic_Cache`, capturas de thumbnail/slate) y el worker elimina la carpeta temporal al finalizar el job.
6. **Resolución por claves naturales y skip limpio**: resuelve `Project`, `Shot`, `Task`, `Version`, `Step` y `HumanUser` por nombre/code/email/login. Si un shot, versión o usuario existe solo en ShotSync, registra `status: "skipped"` o `"partial"` en `shotsync_reverse_flow_backup.jsonl` (rotado a 5 MB) sin mostrar errores al usuario.
7. **Notificación local a PipeSync**: en `push`, tras actualizar `Task.sg_status_list`, avisa a `PipeSync_Events` (`backend="pipesync"`).

## Las 7 rutas conectadas

| Ruta | `op` | Qué replica en Flow |
| --- | --- | --- |
| Flow Review Push (`LGA_NKS_Flow_Push.py` + `LGA_NKS_ShotSync_Push.py`) | `push` | `Submission Note` (si aplica), `Task.sg_status_list`, `Version.sg_status_list` (`vwd`/`rev`), `Note` con destinatarios y adjuntos staged |
| Assign Assignee (`LGA_NKS_Flow_Assign_Assignee.py`) | `assign_assignee` | Alta en `Project.users` y `Task.task_assignees` (saltea usuarios solo en ShotSync) |
| Clear Assignees (`LGA_NKS_Flow_Clear_Assignees.py`) | `clear_assignees` | Limpia `Task.task_assignees` |
| Shot Priority (`LGA_NKS_Flow_ShotPriority.py`) | `shot_priority` | Actualiza `Shot.sg_prioridad` (`high` / `None`) |
| Update Thumb / Slate Frame (`LGA_NKS_Flow_UpdateThumb.py`) | `shot_media` | Sube thumbnail o `sg_slate_frame` desde staging |
| Create Shot (`LGA_NKS_Flow_CreateShot.py`) | `create_shot` | Asegura `Sequence`, crea `Shot`, `Task` (con `Step` si existe) y thumbnail |
| Modify Shot (`LGA_NKS_Flow_ModifyShot.py`) | `modify_shot` | Borra/crea/actualiza tasks (con `Step`), actualiza descripción en Shot y Tasks, estado, prioridad y thumbnail (sin disparar `enqueue_dual_write()` en modo ShotSync) |

## Referencias técnicas

- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_Flow_ReverseBackup.py`
- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_ContextProfile.py`
- `LGA_HieroTools/LGA_NKS_Flow_Rev_Panel_py/LGA_NKS_ShotSync_Push.py`
- `LGA_HieroTools/tests/test_reverse_flow_backup.py`
