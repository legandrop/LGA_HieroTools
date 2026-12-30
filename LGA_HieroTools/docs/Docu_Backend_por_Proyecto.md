# Con qué app se trabaja cada proyecto (PipeSync o ShotSync)

## Por qué existe

Los proyectos client se reparten entre dos servidores: unos siguen en Flow, con
PipeSync Client, y otros están en ShotSync. En una misma PC
pueden estar las dos apps, cada una con su base local, sus claves y su servidor.

**Los ids se repiten entre los dos servidores.** La task 412 existe en los dos y es
de planos distintos. Tomar el id de la base de una app y mandarlo al servidor de la
otra no da error: le cambia el estado al plano de otro proyecto. Por eso la base, las
claves, el servidor y el aviso a la app salen siempre de una única elección, hecha
por proyecto. Hasta la v4.031 client usaba siempre PipeSync, y un proyecto de ShotSync
no se veía.

En studio la app es siempre ShotSync, y no se escribe en Flow ni en PipeSync: ver «Studio no escribe en Flow»
y [Docu_Base_Local_al_Dia.md](Docu_Base_Local_al_Dia.md).

## La regla

En client todo proyecto es de **ShotSync**, salvo los que siguen en Flow. Esa excepción se
decide en una sola función, `stays_in_flow()`, y la aplica `resolve_project_backend()`:

| Qué se sabe del proyecto | Qué se hace |
|---|---|
| Está en la base de PipeSync Client de esta PC | Flow |
| La base de PipeSync Client no está o no se puede leer, y su perfil le tiene un bucket cargado (`Wasabi.ProjectBucketOverrides`) | Flow. Si la app se desinstaló, se avisa que hace falta |
| Está en ShotSync, o ShotSync le tiene un bucket cargado | ShotSync |
| Está en las dos bases | No se escribe. Sólo si ShotSync es la única con su bucket, es de ShotSync |
| No está en ninguna | No se escribe. Un Pull primero pone al día ShotSync y vuelve a mirar |
| Es de ShotSync y falta ShotSync, o necesita la 1.12 | No se escribe y se avisa |

**Nunca se pasa a la otra app.** Hasta la v4.035, en una PC con una sola de las dos, todo iba a
esa: un proyecto de ShotSync podía terminar en Flow, y uno de Flow en ShotSync.

**Por qué la base de PipeSync Client y no una lista de nombres.** El repo es público y no puede
nombrar proyectos. Esa app entra al sitio de Flow del cliente, que es otro que el del estudio, y
su base trae sólo lo que hay ahí. Hay un límite: en una PC que nunca tuvo PipeSync Client no hay
cómo saber que un proyecto sigue en Flow. Mientras no esté en ShotSync no se escribe, y el aviso
dice que puede faltar PipeSync Client.

Cuando termine el último proyecto que sigue en Flow, `stays_in_flow()` devuelve `False` y se va
con el código que cuelga de ella.

FileManagerS3 tiene su propia copia de la regla (`ClientProjectRouter`): se cambian juntas.

PipeSync Client se busca en el registro compartido (`%APPDATA%/LGA/PipeSyncClient.json`,
campos `executable` e `installPath`) y después en su carpeta de instalación.

## Una sola ShotSync

ShotSync es un solo programa para studio y client, y el lado se lo dice `--context`. La que
se usa en client es la misma que en studio: la de `ShotSync.json` o la de la carpeta de
instalación. En Windows cada ejecutable tiene su base client al lado, en `cacheClient`; en
macOS la base es una sola.

Hasta la 1.11 había además otra instalación para el lado client. Va última en la lista:

| En la PC | Qué base se lee | Qué ventana se abre |
|---|---|---|
| ShotSync 1.12 o posterior, con o sin la aparte | La de ShotSync, siempre | ShotSync |
| ShotSync anterior, con proyectos de client bajados | La suya | ShotSync |
| ShotSync anterior sin proyectos de client, y la aparte con proyectos | La de la aparte | La aparte |
| ShotSync anterior, y nadie bajó proyectos de client | Ninguna | Ninguna: hace falta la 1.12 |
| Sólo la aparte | La de la aparte | La aparte |

La versión sale de `ShotSync.json` o `ShotSyncClient.json`, de la entrada que apunta a ese
ejecutable; sin ese dato cuenta como anterior. `1.12` es `1.120`, mayor que `1.031`.

- **La base y el ejecutable que la sincroniza salen de la misma instalación**
  (`find_shotsync_for_data()`). Tomarlos por separado sincronizaría una base y leería otra.
- **`needs_update`: ShotSync es anterior a la 1.12 y en client nunca bajó proyectos.** Ahí
  abriría como si fuera otra app y pediría ingresar de nuevo, así que `exe` queda vacío y
  nada la lanza. El texto para la persona es `CLIENT_NEEDS_UPDATE_TEXT`.
- **Que `ShotSync.exe` esté en la PC no dice que se use en client.** Con PipeSync Client al
  lado, ShotSync cuenta como app client sólo si ya tiene base client, si está
  `ShotSyncClient.json` (la app lo crea al abrirse en client), si está el perfil client
  (`config.secure`) o si está la instalación aparte. Si contara siempre, a quien trabaja en client sólo con PipeSync le quedaría en
  duda todo proyecto que no esté en su base, y no podría escribir.
- En macOS las dos instalaciones comparten la base: se usa la última que se abrió en client.

Una base que existe pero no se pudo leer podría tener el proyecto: hay duda si la otra app
no lo tiene, o si la ilegible le tiene un bucket cargado. Una app recién instalada, sin su
primer sync, cuenta como que no tiene ninguno.

## El alcance por hilo

Decenas de funciones preguntan `get_backend_mode()` sin saber de qué clip se trata:
perfil, claves, base, estados, canal de avisos. En vez de pasarle el proyecto a cada
una, la operación elige una vez, al empezar, y corre adentro de `project_scope(target)`.
Mientras dura, todo ese hilo responde por la app de ese proyecto.

Lo que hay que saber para tocarlo:

- **Un hilo nuevo no hereda el alcance.** El worker recibe la elección en
  `self.project_backend` y su `run()` lleva `@in_project_scope`.
- **La elección se hace una vez y viaja** (en el worker, en `clip_info`). Si se
  volviera a elegir a mitad de camino, un sync en el medio podría cambiarla.
- **El módulo está cargado dos veces** (`LGA_NKS_ProjectBackend` y
  `LGA_NKS_Shared.LGA_NKS_ProjectBackend`). El alcance y la memoria viven en un lugar
  único del proceso (`_STATE_NAME`, en `sys.modules`); con uno por copia, la mitad del
  pack no se enteraría.
- **Costo:** las bases se vuelven a mirar como mucho cada 2 s, y se releen sólo si
  cambiaron la fecha o el tamaño del `.db` o de su `-wal`. Se abren en `mode=ro`,
  nunca `immutable`: con la app abierta, lo último está en el `-wal`.

Los datos que se consultan antes de saber el proyecto (colores, vendors y color
management) se juntan de las dos bases con `by_project()`: cada proyecto, de la suya.

## Cómo se frena una escritura equivocada

Son tres frenos, y cada uno alcanza por sí solo:

1. La tool elige la app al empezar. Si no se sabe, avisa y no arranca.
2. `write_blocker()`, en los puntos por donde sale todo (`call_flow_connector()` y
   `_check_can_write()`): en client, sin alcance no sale nada. Tampoco
   si se cambió entre Studio y Client con la operación en curso.
3. La ShotSync que contesta tiene que ser del lado pedido. Desde la 1.11 toda respuesta
   trae `context` y, si es del otro, cuenta como fallo (`wrong_side`). Hasta la 1.10 sólo
   lo dice `--session-info`: por eso `_check_can_write()` lo consulta antes de escribir en
   client. Esas versiones además deciden el lado antes de leer `--context`, y un pedido
   client hecho con el ejecutable del estudio lo atiende el estudio: el lado va siempre
   también en la variable `SHOTSYNC_CONTEXT`.

Al abrir la **ventana** de ShotSync (`open_shotsync()` y `LGA_NKS_PipeSync_OpenPath`) el lado
también va dos veces. Hasta la 1.11 la ventana sólo mira la variable y saltea `--context`;
desde la 1.12 mira el argumento y no la variable, que se hereda de quien abrió Nuke Studio. A
PipeSync no se le pasa: no conoce ese argumento.

El espejo hacia ShotSync ([Docu_ShotSync_DualWrite.md](Docu_ShotSync_DualWrite.md)) no corre en client.

**Asignados no usa el alcance por proyecto**, porque en client el panel está apagado. Su freno es el
contexto: la ventana guarda el lado con el que buscó las tasks, y si al confirmar es otro, no escribe.
`Clear Assignees` no lo miraba hasta la v4.036: con la ventana abierta en studio y el cambio a client,
mandaba a Flow ids de ShotSync.

## Studio no escribe en Flow

Hasta la v4.036, cada cambio hecho en ShotSync se copiaba además a Flow, en segundo plano, para quien
seguía en PipeSync. Con el equipo entero en ShotSync se sacó la copia, y con ella el aviso del Projects
Panel «N changes were not copied to PipeSync».

- **Quien abra PipeSync del estudio ve datos viejos:** nada de lo que se hace en Hiero le llega.
- **En las PCs que actualizan puede quedar** la carpeta `reverse_flow_backup` del perfil `PipeSync`
  (`%APPDATA%/LGA/PipeSync` en Windows, `~/Library/Application Support/LGA/PipeSync` en macOS), con
  trabajos en `jobs`, imágenes en `staging` y el contador `copy_failures.json`. Nadie la lee: cada trabajo
  lo corría un proceso propio, lanzado al encolarlo, y no había cola que se retomara. Se puede borrar.
  El registro es `shotsync_reverse_flow_backup.jsonl`, en `%LOCALAPPDATA%/LGA/PipeSync/logs` o
  `~/Library/Logs/LGA/PipeSync`.
- **Un Hiero abierto durante la actualización** sigue con el código anterior en memoria hasta reiniciarlo.

## Qué hace cada tool con un proyecto de ShotSync en client

| Tool | Qué hace |
|---|---|
| Pull Status | Pone al día la base client de ShotSync y la lee. Cada shot se compara con la base de la app de su proyecto |
| Botones de estado (Push) | Estado de la task, estado de la versión, nota e imágenes a ShotSync. Con clips de dos apps, cada clip va a la suya |
| Shot Info | Lee la base client de ShotSync y pide ahí los adjuntos de las notas. La app sale del clip del playhead |
| Create Shot | No se puede: los planos entran por la importación del BID en ShotSync. Si el plano ya existe, abre Modify Shot |
| Modify Shot | Estado y reviewers de las tasks (los que el usuario ve en el proyecto), prioridad y miniatura. Apagados, con el motivo a la vista: estado del plano, descripción y lista de tasks |
| Shot Priority, Thumbnail, Reveal in Web | Igual que siempre, contra ShotSync |
| Slate Frame, Submission Note | Sólo existen en studio |
| Triple Check | Un chequeo por app: cada proyecto se compara con su servidor y con las claves de Wasabi de esa app |
| Abrir el plano en la app (`LGA_NKS_PipeSync_OpenPath`) | Abre ShotSync del lado client |
| FileManagerS3, Download, Upload | Los resuelve FileManagerS3, que elige con la misma regla |
| Assignee Panel | Deshabilitado, igual que con PipeSync Client |
| Import Shot | La última versión de CG sale de la base del proyecto |
| Create v000 | Lee vendors y shots, para saber si el render lleva el vendor (`studio_vendor_for_render()`) |

**Quién puede qué lo decide el servidor.** En client, ShotSync rechaza con 403 el estado
del plano y crear planos o tasks, sea quien sea la persona. `not_allowed_reason()` lo dice
antes de intentarlo. Si el servidor cambia esa regla, se cambia ahí y en ningún otro lado.

`people.list` también está prohibido en client para quien no administra: los nombres salen
de `project.inspect`.

## Un timeline con proyectos de las dos apps

- **Pull:** `TimelineData` abre la base de cada app y busca cada shot en la suya. Si la de un
  proyecto no se puede leer, el Pull corre con los demás y la ventana dice cuántos shots quedaron
  afuera y por qué. También nombra los shots que no están en la base. Con shots sin leer no se
  tocan los markers de keyshot: rehacerlos les sacaría los que ya tienen.
- **Shot Info:** `HieroOperations.load()` elige la app por el clip que muestra. La ventana que se
  recarga sola (`LGA_NKS_ShotInfoOnReview`) cambia de base si el shot nuevo es de la otra.
- **Antes del Pull** se pone al día ShotSync si algún proyecto del timeline la usa.

## Trampas

- **Los reviewers se conservan.** `task.set_people` reemplaza la lista entera, y en client
  el diálogo sólo ofrece a Lega: aceptar borraba a los demás reviewers.
  `update_task_reviewers()` deja a los que el diálogo no ofrece. En client,
  `project.inspect` le manda a un editor sólo las personas del proyecto y nunca al owner: a esos
  reviewers `disable_missing_reviewers()` los muestra apagados, con el motivo en el tooltip.
- **Un estado que el pack no conoce se muestra tal cual** en Create y Modify Shot. Si el
  dropdown se quedaba en su primer valor, aceptar escribía ese estado encima del real.
- **Las fechas de ShotSync vienen en UTC** (`2026-12-01T13:00:00Z`) y las de PipeSync en
  hora local con su diferencia (`2026-12-01 10:00:00-03:00`). `datetime.fromisoformat()`
  no acepta la `Z` antes de Python 3.11 (Nuke 15): hay que cambiarla por `+00:00`.
- **Disco:** en client el trabajo está en `N:`. Sin `AltTPath` en el perfil se usa `N:\`,
  nunca `T:\`.
- **La instalación aparte no se le nombra a la persona.** En los textos hay una sola app,
  `ShotSync`. Si hace falta decir el lado, se dice «the Client side».

## Pruebas

- `LGA_HieroTools/tests/client_pc.py`: una PC simulada con las dos apps client, sin tocar
  las instalaciones reales.
- `LGA_HieroTools/tests/test_project_backend.py`: la regla, el alcance, la memoria y qué
  ShotSync se usa (`UnaSolaShotSync`).
- `LGA_HieroTools/tests/test_client_panels.py`: de punta a punta. Se reemplaza el proceso
  que se lanza y se mira a qué servidor salió cada cosa, con los ids repetidos a propósito.
- `LGA_HieroTools/tests/test_write_destination.py`: las herramientas que escriben, corridas enteras.
  En studio y en un proyecto client de ShotSync, nada llega a Flow; en el que sigue en Flow, la lista
  exacta de lo que se escribe. También con restos de la copia en la PC.

## Referencias técnicas

- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_ProjectBackend.py`:
  `resolve_project_backend()`, `resolve_clip_backend()`, `resolve_clips_backend()`,
  `resolve_timeline_targets()`, `stays_in_flow()`, `project_scope()`, `in_project_scope()`,
  `current_target()`, `scoped_backend()`, `client_backend()`, `client_apps()`, `client_db_path()`,
  `both_client_apps_present()`, `write_blocker()`, `by_project()`,
  `not_allowed_reason()`, `not_written_message()`, `shotsync_projects()`,
  `_build_shotsync()`, `_pick_shotsync()`, `_replaces_client_edition()`.
  Import: `from LGA_NKS_Shared.LGA_NKS_ProjectBackend import resolve_project_backend`.
- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_ContextProfile.py`: `get_backend_mode()`,
  `get_backend_label()` (la app), `get_server_label()` (el servidor), `get_pipesync_profile_folder()`.
- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_PipeSyncPaths.py`: `get_pipesync_db_path()`,
  `get_alt_work_root()`.
- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_ShotSyncCli.py`: `find_shotsync_binary()`,
  `find_shotsync_for_data()`, `get_shotsync_binary_candidates()`, `get_shotsync_registry_path()`, `_check_can_write()`, `_run_shotsync_process()`,
  `run_command()`, `upload_file()`.
- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_PipeSyncPreflight.py`: `validate_pull_preflight()`,
  `validate_push_preflight()`.
- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_PipeSyncEvents.py`: `notify_task_status_changed()`,
  `server_name()`.
- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_BucketResolver.py`: `load_snapshot()`.
- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_AssignmentSaga.py`: `load_in_stable_context()`, `ContextChangedError`.
- `LGA_HieroTools/LGA_NKS_Assignee_Panel_py/LGA_NKS_Flow_Assign_Assignee.py` (`AssignSelectedTasksWorker`) y
  `LGA_NKS_Flow_Clear_Assignees.py` (`ClearSelectedTasksWorker`).
- `LGA_HieroTools/LGA_NKS_Shared/` `LGA_NKS_Vendors_Config.py`,
  `LGA_NKS_Vendor_Colors_Config.py`, `LGA_NKS_Project_Colors_Config.py` y
  `LGA_NKS_ColorManagement_Config.py`: leen con `by_project()`.
- `LGA_HieroTools/LGA_NKS_Flow_Rev_Panel_py/LGA_NKS_Flow_Push.py`: `Push_Task_Status()`,
  `push_from_selected_clips()`, `call_flow_connector()`, `Worker`.
- `LGA_HieroTools/LGA_NKS_Flow_Rev_Panel_py/LGA_NKS_ShotSync_Push.py`:
  `execute_shotsync_push_operation()`.
- `LGA_HieroTools/LGA_NKS_Flow_Rev_Panel_py/LGA_NKS_Flow_Pull.py`: `FPT_Hiero()`,
  `TimelineData`, `_open_local_data()`, `_run_pull()`.
- `LGA_HieroTools/LGA_NKS_Flow_Rev_Panel_py/LGA_NKS_Flow_Shot_info.py`: `main()`,
  `HieroOperations.load()`, `HieroOperations.open_data()`,
  `_format_friendly_date()`.
- `LGA_HieroTools/LGA_NKS_Flow_S3_Panel_py/`: `LGA_NKS_Flow_CreateShot.py`
  (`ShotConfigDialog.disable_not_allowed()`), `LGA_NKS_Flow_ModifyShot.py`
  (`tasks_by_name()`), `LGA_NKS_ShotSync_Shots.py` (`ShotSyncShotManager`),
  `LGA_NKS_Flow_ShotPriority.py`, `LGA_NKS_Flow_ShowInFlow.py`,
  `LGA_NKS_Flow_UpdateThumb.py`, `LGA_NKS_Flow_Thumbs.py` (`get_work_root_drive()`),
  `LGA_NKS_Flow_TripleCheck.py` (`TripleCheckWorker._run_by_app()`),
  `LGA_NKS_PipeSync_OpenPath.py` (`build_pipesync_cmd()`).
