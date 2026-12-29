# Dual-Write silencioso a ShotSync Gateway

> **Hoy no corre en ningún caso.** Copiaba a ShotSync lo que se escribía en Flow desde studio. Studio escribe siempre en ShotSync, y en client `is_dual_write_enabled()` da `False`. El código sigue en el pack; sacarlo está en `ROADMAP.md`. Lo que sigue describe cómo era.

## Por qué existe

Durante la etapa de convivencia en `main`, **Flow Production Tracking sigue siendo el backend primario** de `LGA_HieroTools` (las bases SQLite locales `pipesync.db` y `pipesync_stats.db`, los eventos `LGA_NKS_PipeSyncEvents` y `wasabi_policy_sync.py` siguen intactos). Al mismo tiempo, cada mutación confirmada en Flow en modo `studio` debe replicarse en segundo plano hacia `shotsync-gateway` sin pedirle al usuario que tenga instalado `ShotSync.exe`, sin agregar latencia perceptible en Nuke Studio/Hiero y sin mostrar ningún cartel si el gateway está caído o desactivado.

El cliente `LGA_NKS_ShotSync_DualWrite.py` resuelve esto de forma autónoma usando únicamente la biblioteca estándar de Python más `LGA_NKS_ContextProfile` y `SecureConfig_Reader`.

## Decisiones críticas y trampas evitadas

1. **Guardia estricta de contexto Studio y dominio de Flow**
   - Si `LGA_NKS_ContextProfile.is_client_context()` (`get_context_mode() != "studio"`), `SHOTSYNC_DUAL_DISABLE=1` o `dual_override.json` trae `"enabled": false`, `enqueue_dual_write()` sale de inmediato con **cero llamadas de red** y sin tocar disco.
   - Antes de autenticar con `/v1/auth/flow-bridge`, el worker verifica que la URL de `config.secure` pertenezca al host `wanka.shotgrid.autodesk.com` (salvo `SHOTSYNC_DUAL_ALLOW_TEST_FLOW=1` en pruebas automatizadas). Así ninguna credencial de un sitio externo puede replicarse por accidente al gateway del estudio.

2. **Prohibido lanzar `sys.executable` dentro de Nuke Studio / Hiero**
   - Dentro de Nuke Studio / Hiero, `sys.executable` apunta al binario del host (`Nuke16.0.exe`, `Hiero.exe`, etc.). Ejecutar `subprocess.Popen([sys.executable, ...])` abriría otra instancia completa de Nuke Studio.
   - `resolve_background_python()` valida con `is_safe_python_executable()` que el nombre del binario empiece con `python` o `pipesync_py` y no contenga `nuke` ni `hiero`, priorizando el Python embebido de PipeSync (`C:\Portable\LGA\PipeSync\python_runtime\windows\python.exe`, `C:\Portable\LGA_PipeSync\python_runtime\windows\python.exe`, `/Applications/LGA PipeSync.app/Contents/Resources/python_runtime/...`). Si ningún intérprete externo seguro existe en disco, cae a un `threading.Thread(..., daemon=True)` interno para no invocar jamás al ejecutable del host.

3. **Carrera con el borrado de imágenes temporales (`staging/<uuid>/`)**
   - Las herramientas de Hiero borran sus capturas temporales apenas termina la escritura en Flow: `LGA_NKS_Flow_Push.py` borra `ReviewPic_Cache` en `finally:`, `LGA_NKS_Flow_CreateShot.py` ejecuta `cleanup_thumbnail_file()`, `LGA_NKS_Flow_ModifyShot.py` elimina `self.thumbnail_path` en `finally:` y `LGA_NKS_Flow_UpdateThumb.py` borra `_temp_new_thumb` al cerrarse la ventana tras la cuenta regresiva de 4 segundos.
   - Por eso `enqueue_dual_write()` copia **síncronamente** (~1 ms) los archivos de `temp_files` a `<dual_write_dir>/staging/<uuid>/<idx>/<nombre_original>` **antes de retornar**. Conserva el `basename` exacto (necesario para extraer el número de cuadro de `ReviewPic_Cache` y conservar el nombre de `extra_images`) y el worker desacoplado borra `<staging>/<uuid>/` al finalizar `--run-job`.

4. **Prohibido caer a una Version anterior en `push`**
   - Si el supervisor pushea sobre `v007` recién publicada en Flow mientras el proxy de video todavía se está transcodificando hacia ShotSync, `version.update` con el `version_id` exacto de Flow puede devolver `HTTP 404`.
   - El worker **jamás** busca ni modifica `v006`: encola `version.update` con ese `version_id` exacto en `outbox.jsonl` (hasta 3 intentos) mientras aplica normalmente `task.set_status` y `note.create`.

5. **Estado compartido con PipeSync v1**
   - Carpeta de estado: `%LOCALAPPDATA%\LGA\PipeSync\dual_write\` (Windows) / `~/Library/Application Support/LGA/PipeSync/dual_write/` (macOS).
   - Sesión encriptada: `session_<sha256(lower_login)[:12]>.secure` cifrada con `PipeSync/.key` (XOR+Base64 de `SecureConfig_Reader`) bajo lock inter-proceso `session.lock` (`msvcrt.locking` / `fcntl.flock`).
   - **Un archivo, una llave.** El servidor reconoce a la PC por su llave y tiene un cupo por persona: cada llave nueva puede dar de baja otra, incluida la de ShotSync, que también entra por `flow-bridge`. Por eso HieroTools y PipeSync tienen que entender el archivo que escribió el otro.

     | Campo | Quién lo lee | Qué es |
     | --- | --- | --- |
     | `gateway_url`, `login`, `access_token`, `access_exp`, `refresh_token` | los dos | la sesión |
     | `device.d` y `device.jwk` | PipeSync, y HieroTools si no encuentra los suyos | la llave: `d` como **número entero** y la parte pública |
     | `person_id`, `clock_skew` | PipeSync | la persona y el desfase del reloj, en segundos |
     | `jwk` (con `d` en base64url), `device_jwk`, `private_d`, `access_expires_at`, `person` | HieroTools, también las versiones anteriores a la v4.032 | la misma llave y la misma sesión |

   - PipeSync reescribe el archivo sólo con sus campos; HieroTools escribe todos. Una llave ilegible, o un `device.jwk` que no corresponde a su `d`, vale como si no hubiera: se ingresa de nuevo. De la sesión de otro servidor sólo se reusa la llave; sus tokens no se mandan (`_load_session`).
   - La llave del archivo manda sobre la que el worker tenga en memoria (`_ensure_jwk`). `session.lock` se espera hasta 40 s (`SESSION_LOCK_TIMEOUT_SEC`), porque PipeSync lo tiene tomado mientras ingresa. Ante un 401, si el token guardado no es el que falló, se usa ése en vez de renovar: renovar invalida en el acto el token anterior, que puede estar usando PipeSync.
   - Una HieroTools anterior a la v4.032 no lee la llave de PipeSync: alternadas, siguen creando una por cambio hasta que se actualiza.
   - Firma criptográfica: ES256 (ECDSA NIST P-256 + SHA-256 en coordenadas jacobianas, Python puro) en el header `x-nfx-proof`, acompañada de `X-ShotSync-Dual-Write: 1`, `X-Sr-Site: studio`, `X-ShotSync-Source: hierotools` y `X-ShotSync-Host: <hostname>`.
   - Kill switch: `GET /v1/dual-config`; si devuelve `disabled: true`, se cachea 10 minutos en `kill_switch_cache.json` (`disabled_until`).
   - Log JSONL rotado a 5 MB en `<PipeSync logs>/shotsync_dual_write.jsonl` (fallback `<dual_write_dir>/logs/shotsync_dual_write.jsonl`) y reporte de fallos vía `POST /v1/cmd/dual.report_error`.

## Las 7 rutas de escritura conectadas

| Ruta | Operación `op_type` | Comandos en `shotsync-gateway` |
| --- | --- | --- |
| Rev Status Push | `push` | `version.update`, `task.set_status`, `note.prepare_attachment` + PUT R2 + `note.create` (`id` exacto de Flow) |
| Assign Assignee | `assign_assignee` | `people.update_projects` (si se sumó al proyecto) + `task.set_people` (`responsible_ids`) |
| Clear Assignees | `clear_assignees` | `task.set_people` (`responsible_ids: []`) |
| Create Shot | `create_shot` | `sequence.ensure`, `shot.create`, `task.create`, `task.set_people` (`reviewer_ids`), `shot.prepare_media_upload` + PUT R2 + `shot.set_media` |
| Modify Shot | `modify_shot` | `task.delete`, `task.create`, `bid.import` / `task.update_fields`, `shot.set_status`, `shot.set_priority`, `task.set_status`, `task.set_people`, `shot.prepare_media_upload` + `shot.set_media` |
| Shot Priority | `shot_priority` | `shot.set_priority` (`1` alta / `0` normal) |
| Update Thumb / Slate Frame | `shot_media` | `shot.prepare_media_upload` (`thumb` o `slate_frame`) + PUT R2 + `shot.set_media` |

## Referencias técnicas

- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_ShotSync_DualWrite.py` — `from LGA_NKS_Shared.LGA_NKS_ShotSync_DualWrite import enqueue_dual_write, run_job_file, DualWriteWorker, resolve_background_python, is_safe_python_executable, build_nfx_proof, es256_sign, es256_verify, generate_p256_jwk, extract_review_frame_number`
- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_ContextProfile.py` — `from LGA_NKS_Shared.LGA_NKS_ContextProfile import get_context_mode, is_client_context, get_lga_appdata_root`
- `LGA_HieroTools/LGA_NKS_Shared/SecureConfig_Reader.py` — `from LGA_NKS_Shared.SecureConfig_Reader import get_flow_credentials, get_encryption_key, encrypt, decrypt`
- `LGA_HieroTools/LGA_NKS_Flow_Rev_Panel_py/LGA_NKS_Flow_Push_connector.py` — `_build_push_flow_ids`, `_extract_human_recipient_ids`, `execute_full_push_operation`
- `LGA_HieroTools/LGA_NKS_Flow_Rev_Panel_py/LGA_NKS_Flow_Push.py` — `Worker.run`, `call_flow_connector`, `delete_review_pic_cache`
- `LGA_HieroTools/LGA_NKS_Assignee_Panel_py/LGA_NKS_Flow_Assign_Assignee.py` — `AssignSelectedTasksWorker.run`, `ShotGridManager.add_assignee_to_task`
- `LGA_HieroTools/LGA_NKS_Assignee_Panel_py/LGA_NKS_Flow_Clear_Assignees.py` — `ClearSelectedTasksWorker.run`, `ShotGridManager.clear_task_assignees`
- `LGA_HieroTools/LGA_NKS_Flow_S3_Panel_py/LGA_NKS_Flow_CreateShot.py` — `ShotGridManager.create_shot`, `ShotGridManager.create_task_for_shot`, `ShotGridManager.update_task_status`, `ShotGridManager.update_task_reviewers`, `cleanup_thumbnail_file`
- `LGA_HieroTools/LGA_NKS_Flow_S3_Panel_py/LGA_NKS_Flow_ModifyShot.py` — `ModifyShotWorker.run`
- `LGA_HieroTools/LGA_NKS_Flow_S3_Panel_py/LGA_NKS_Flow_ShotPriority.py` — `ShotGridManager.find_shot`, `ShotGridManager.toggle_shot_priority`, `toggle_shot_priority_from_selected_clip`
- `LGA_HieroTools/LGA_NKS_Flow_S3_Panel_py/LGA_NKS_Flow_UpdateThumb.py` — `UploadThumbWorker.run`, `update_thumbnail_in_flow`, `_on_replace_confirmed`
- `LGA_HieroTools/tests/test_dual_write.py` — suite automatizada de pruebas unitarias y servidor HTTP mock del gateway
- `LGA_HieroTools/tests/test_dual_write_shared_session.py` — la sesión compartida, con turnos reales de HieroTools y de PipeSync en procesos aparte (se saltean si no hay una PipeSync en la PC)
- `LGA_PipeSync/py_scr/shotsync_dual_write.py` (otro repo) — `DualWriteClient._apply_session_dict`, `_save_encrypted_session_unlocked`, `ensure_authenticated`, `make_proof`: el otro lector y escritor del archivo de sesión
