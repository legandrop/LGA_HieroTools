# LGA_HieroTools - Contexto Studio/Client (integración con PipeSync)

## Referencia principal

Este documento complementa a:

- `C:/Portable/LGA_PipeSync_2/Docs/Doc_Studio_Client_Context.md`

PipeSync define la arquitectura de contexto. Este MD documenta cómo se aplica en
HieroTools, qué scripts quedaron adaptados y cuáles requieren revisión adicional.

## Estado actual

- Contexto `studio` por defecto, sin ningún archivo. El paquete client lleva una
  marca adentro del pack; el switch escribe un INI suelto local. Ver
  `Docu_Context_Profile.md`.
- Resolución de `config.secure/.key` y de cache/DB por contexto activo y, en client,
  por la app que tiene el proyecto (PipeSync Client o ShotSync): la regla, los
  frenos y qué hace cada tool están en
  [Docu_Backend_por_Proyecto.md](Docu_Backend_por_Proyecto.md).
- Preflight bloqueante en Pull/Push con mensajes UI cuando faltan prerequisitos.
- Projects Panel con switch Studio/Client visible solo para `lega@wanka.tv`
  (la cuenta con la que se entró a ShotSync en studio).
- Para los demás usuarios, el Projects Panel no crea ni conecta los botones del
  switch; el panel inicia normalmente y usa el contexto configurado.

## Reglas operativas

- Si falta `config.secure` o `pipesync.db`, Pull y Push muestran error claro.
- Push además valida `Flow.Url`, `Flow.Login`, `Flow.Password`, o la sesión y la
  aprobación del equipo si el proyecto es de ShotSync. Lo hace en otro hilo, y hasta
  que contesta no abre ni escribe nada. Si en el medio cambia el contexto, o la sesión
  con la nota abierta, no escribe y avisa.
- En client no se debe caer en DB studio como fallback funcional.
- El switch Studio/Client actualiza INI, fuerza recarga del Projects Panel y
  avisa por el bus a los paneles suscriptos.
- El switch tambien cambia de timeline: guarda el activo como el ultimo del
  contexto que se deja y vuelve al ultimo del contexto de destino, con su zoom,
  scroll horizontal y playhead, si su proyecto sigue abierto. Es memoria de la sesion de
  NKS (`LGA_NKS_TimelineMemory`); detalle en `LGA_NKS_Projects_Panel.md`.
- Scope de tasks por contexto:
  - `studio`: tasks `comp`, `roto`, `cleanup` (no existe `cg`).
  - `client`: tasks `comp` y `cg` (no se consideran `roto`/`cleanup`).
  - La fuente de este scope es
    [LGA_NKS_Shared/LGA_NKS_TaskScope.py](../LGA_NKS_Shared/LGA_NKS_TaskScope.py)
    (`TRACK_TASKS`, `active_track_tasks(mode)`, `is_track_task_active()`):
    NO importa hiero, así que lo consultan tanto scripts que corren dentro de
    NKS como tests y módulos compartidos que no pueden cargar `hiero`. Todo
    catálogo o UI que decida qué tasks ofrecer o revisar por contexto tiene
    que resolverlo desde ahí y no mantener su propia lista en paralelo.
  - La task `cg` agrupa todas las disciplinas/streams del shot (layout,
    lighting, anim, fx, ...); el filename de cada versión lleva el stream,
    nunca el token "cg". Ver
    [Docu_Logica_Nombres_Tracks.md](Docu_Logica_Nombres_Tracks.md) y
    [Docu_MultiTask.md](Docu_MultiTask.md) para la convención de tracks y el
    concepto de stream.
  - `normalize_task_name()` (en `LGA_NKS_Flow_NamingUtils.py`) aplica en
    client la **familia CG por exclusión**: toda task que no esté en
    `all_track_task_names()` de `LGA_NKS_TaskScope` (`comp`, `roto`,
    `cleanup`, `cg`) normaliza a `cg`. No hay una lista de streams que
    mantener. En studio esta regla no se activa. Detalle en
    [Docu_TaskName_Aliases.md](Docu_TaskName_Aliases.md).

## Paneles dinamicos por contexto

El switch existe para **un solo usuario**. El resto tiene contexto FIJO, definido
por el zip que instalo (ver Packaging), y nunca lo cambia en caliente. Por eso
toda la maquinaria dinamica esta detras de un gate:

- `LGA_NKS_Shared/LGA_NKS_ContextSwitch.py` resuelve `has_context_switch()`
  comparando la cuenta de ShotSync de **studio** contra `SWITCH_USER_LOGIN`; si nunca
  se entró a ShotSync, el `Flow.Login` del perfil de PipeSync. El resultado no cambia durante la sesion, asi que se
  memoiza: resolverlo implica leer y desencriptar `config.secure`, y antes lo
  hacian por separado el Projects Panel (dos veces), el UIManager y el ViewerTL.
- Si el gate da **False**, `subscribe()` y `notify()` no hacen nada: no se
  instancia el QObject del bus, no se conecta ninguna senal y no queda ningun
  callback vivo. El panel lee `get_context_mode()` una vez en `__init__` — una
  lectura de INI que ya ocurria — arma su UI y ahi termina.
- Si da **True**, recien ahi se crea el bus. `ProjectsPanel.set_context_mode()`
  emite **despues** de escribir el INI, porque los suscriptos releen el contexto
  y tienen que ver el valor nuevo.

Paneles suscriptos: Rev Status Panel (`on_context_changed` -> `build_buttons`) y
Assignee Panel (`on_context_changed` -> `build_buttons`).

### Estados de Flow por contexto

Los dos sitios de Flow no tienen la misma lista de `sg_status_list`, asi que los
botones del Rev Status Panel y los dropdowns de Create Shot se filtran por contexto.
Detalle completo en [Docu_Flow_Estados_Colores.md](Docu_Flow_Estados_Colores.md).

### Assignee Panel en client

En client el panel queda **deshabilitado**, con el motivo a la vista. No se
asignan artistas individualmente desde ese panel. Esto no impide que Create Shot
cree automáticamente `task_assignees` para los usuarios prevalidos del vendor.

- El envelope `HumanUser.sg_pipesync_user_json` es un custom field que solo
  existe en el sitio de studio. En client todos los usuarios llegan con
  `assignable = 0`.
- La `pipesync_stats.db` de client tampoco tiene las columnas `panel_order` y
  `skip_wasabi_policy`, asi que la query de `load_flow_users()` levantaba
  `OperationalError` y devolvia lista vacia.
- Las policies de Wasabi por shot no aplican: en client el acceso se resuelve con
  Vendor Groups y permission rules de Flow.
- En los proyectos de ShotSync sí hay asignados, y se cambian en ShotSync.

La guarda existe también en runtime: incluso si se invoca el wrapper compartido
fuera del panel, contexto Client devuelve un no-op antes de resolver o ejecutar
el motor de Wasabi.

Antes de este cambio el panel se dibujaba igual, con los dos botones fijos y
ningun usuario — indistinguible de "PipeSync todavia no sincronizo", que es un
problema distinto y con arreglo.

## Impacto en herramientas de Edit

- `Create v000` ([LGA_NKS_Edit_Panel_py/LGA_NKS_CreateV000.py](../LGA_NKS_Edit_Panel_py/LGA_NKS_CreateV000.py)):
  - Las tasks activas salen de `_active_tasks()`, que resuelve
    `LGA_NKS_TaskScope.active_track_tasks()` **en cada llamada** (no hay
    constante `CLIENT_TASKS`/`ALL_TASKS` ni función `_resolve_active_tasks()`:
    ese diseño se reemplazó porque una constante de módulo quedaba fijada al
    valor del arranque y no reflejaba un switch de contexto en caliente). En
    `client` esto resuelve a `("comp", "cg")`, y la UI muestra los botones
    `comp` y `cg`.
  - `TASK_FOLDER` sale de `_task_folder_map()` (deriva de
    `LGA_NKS_TaskScope.task_folder_name()`) y resuelve `"cg" -> "CG"`. No
    existe un dict `TASK_COLORS` local: el color de cada task sale de
    `get_task_color()` del catálogo compartido
    ([LGA_NKS_Flow_Task_Config.py](../LGA_NKS_Shared/LGA_NKS_Flow_Task_Config.py)),
    y el de `cg` es `#CA7A3B` (naranja de la familia 3D), no cyan.
  - Orden de tracks en el timeline de client: `BurnIn` > `_comp_` > `_cg_` >
    plates.
  - El chequeo de solape/versions en timeline para elegibilidad de shot
    considera ambas tasks de client.
- `Import Shot` ([LGA_NKS_Edit_Panel_py/LGA_import_shots.py](../LGA_NKS_Edit_Panel_py/LGA_import_shots.py)
  y [LGA_import_shots_preview.py](../LGA_NKS_Edit_Panel_py/LGA_import_shots_preview.py)):
  - En `client`, CG es una task de primera clase del import: tiene su color
    (`_CLR_CG`, vía `get_task_color(CG_TASK_NAME)`), su lugar en el orden de
    tracks (`_cg_` justo debajo de `_comp_`) y su carpeta de publish
    (`_task_folders_for_context()` suma `CG` a `TASK_FOLDERS` solo si
    `is_track_task_active(CG_TASK_NAME)`; en studio esa función devuelve
    `TASK_FOLDERS` sin cambios). La detección es siempre por carpeta de
    publish y por nombre de track, nunca por filename.
  - Dentro de la carpeta `CG`, la versión "más alta" se calcula **por
    stream** (`_stream_token()`), porque una sola carpeta CG agrupa
    disciplinas (layout, lighting, anim, ...) con numeración independiente
    cada una; un máximo global dejaría a todas menos una sin marcar como
    última.
  - En `client`, el flujo post-import `Create v000` hereda el scope de tasks
    del contexto (`comp` y `cg`).
- `Create NK v000` ([LGA_NKS_Edit_Panel_py/LGA_NKS_CreateNKScript.py](../LGA_NKS_Edit_Panel_py/LGA_NKS_CreateNKScript.py))
  es **solo de la task comp, a propósito y por decisión cerrada**: las
  entregas de CG llegan renderizadas del vendor y no se componen en Nuke, así
  que esa task no necesita script `.nk`. No es una limitación pendiente de
  resolver; si alguna vez cambia el flujo, hay que reabrir la decisión antes
  de tocar el código.

## Nombre de las carpetas de task en disco

**Para crear** (convención de Lega del 2026-12-02): `Comp`, `Roto`,
`Cleanup`, `DMP`, `CG`, y las 3D bajo `3D/` (D mayúscula) con su subcarpeta
numerada en minúscula: `3D/1_matchmove`, `3D/2_model`, `3D/3_retopo`,
`3D/4_rigging`, `3D/5_shaders`, `3D/6_animation`, `3D/7_fx`,
`3D/8_lighting`. Las variantes numeradas agregan el número al último tramo:
`Comp2`, `Roto3`, `3D/1_matchmove2`.

Subcarpetas de cada task:

| Tasks | Subcarpetas |
|---|---|
| Comp, Roto, Cleanup, CG | `0_assets`, `1_projects`, `2_prerenders`, `3_review`, `4_publish` |
| DMP y todas las 3D | `1_projects`, `2_review`, `3_publish` |

La tabla vive en un solo lugar: `TASK_FOLDERS` de
`LGA_NKS_Shared/LGA_NKS_TaskScope.py`, espejo de
`TaskVersioningManager::initializeConfigs()` de `LGA_FileManagerS3` (si se
toca una, se toca la otra). `task_folder_name()` da la carpeta,
`task_subfolders()` las subcarpetas y `task_stage_folder()` el nombre
canónico de una etapa (`publish` -> `4_publish` en Comp, `3_publish` en
DMP). El texto para mostrar en la UI (`Comp`, `CG`) sale de
`task_display_name()`.

**Para leer, nunca se depende del caso.** Hay shots con carpetas de
convenciones anteriores (`comp/`, `3d/`, `dmp/`), y en un filesystem que
distingue mayúsculas `comp/` y `Comp/` son dos carpetas distintas. Por eso
nada arma la ruta con un literal:

- La carpeta de la task: `resolve_task_folder(shot_root, task)` resuelve
  tramo por tramo contra el disco y reusa lo que existe con otro caso
  (`3d/1_matchmove` si ya hay un `3d/`); si no existe, el canónico.
- Review, publish o projects: `resolve_stage_folder(task_dir, etapa, task)`
  busca por sufijo (`*_publish`, `*_review`, `*_projects`) un directorio
  `<n>_<etapa>`, así una task 3D o DMP encuentra `3_publish` y un DMP viejo
  con `4_publish` se sigue leyendo. Nadie exige `4_publish` literal.
- Para **crear**, `resolve_existing_case()` (de TaskScope, usado por
  `LGA_NKS_Flow_CreateShot_Folders`) respeta el caso de los tramos que ya
  existen, así un shot histórico no queda partido en dos carpetas.

## Impacto en Shots | S3 Panel

- `Create Shot` ([LGA_NKS_Flow_S3_Panel_py/LGA_NKS_Flow_CreateShot.py](../LGA_NKS_Flow_S3_Panel_py/LGA_NKS_Flow_CreateShot.py)):
  el diálogo de creación genera una sección por task con
  `get_available_tasks()` de `LGA_NKS_Flow_Task_Config` en vez de iterar
  `AVAILABLE_TASKS` completo. En `client` eso ofrece únicamente `Comp` y
  `CG`; en `studio`, todo el catálogo salvo `CG`.
  En `client`, además, `SUP` es un token interno de naming sin Group ni altas
  de acceso en `Project.users`, y se omite del Shot en Flow
  (`PROJA_010_020_SUP_comp` crea `PROJA_010_020`). Cada Task habilitada del
  falso vendor SUP se asigna siempre a Lega.
  Un vendor externo pasa un preflight de catálogo, Group, `sg_vendor_group`,
  `HumanUser.groups` y usuarios antes de toda mutación; el Shot nace con
  `sg_vendor_groups`, las Tasks con `task_assignees` y `Project.users` se amplía
  sin quitar miembros. Ver
  [Docu_Vendor_Access_CreateShot.md](Docu_Vendor_Access_CreateShot.md).
  ([LGA_NKS_Flow_CreateShot_Folders.py](../LGA_NKS_Flow_S3_Panel_py/LGA_NKS_Flow_CreateShot_Folders.py)
  suma la estructura de carpetas de `CG` — una sola carpeta para todas las
  disciplinas, sin subdividir por stream.)
- `Reveal in Web` ([LGA_NKS_Flow_S3_Panel_py/LGA_NKS_Flow_ShowInFlow.py](../LGA_NKS_Flow_S3_Panel_py/LGA_NKS_Flow_ShowInFlow.py)):
  la task a abrir sale de `_task_preferida()` / `_nombres_preferidos()`. En
  `studio` el orden de preferencia sigue siendo únicamente `("Comp",)`,
  idéntico al comportamiento histórico. En `client` es `("Comp", "CG")`: si
  el shot no tiene task Comp, cae a CG en vez de abrir la URL del shot
  pelado.
- `Triple Check` ([LGA_NKS_Flow_S3_Panel_py/LGA_NKS_Flow_TripleCheck.py](../LGA_NKS_Flow_S3_Panel_py/LGA_NKS_Flow_TripleCheck.py)):
  revisa los tracks de las tasks del contexto (`active_track_tasks()`): en
  `studio` `_comp_`, `_roto_` y `_cleanup_`; en `client` `_comp_` y TODOS
  los `_cg_`, porque puede haber varios en el mismo timeline (uno por
  stream). Reemplazó a Check Shots, borrado el 2026-11-20.

## Impacto en Viewer | TL Panel

- El segundo botón ON/OFF ya no es siempre `_roto_`: `_segunda_task()`
  ([LGA_NKS_ViewerTL_Panel.py](../LGA_NKS_ViewerTL_Panel.py)) resuelve la
  segunda task activa desde `LGA_NKS_TaskScope.active_track_tasks()`. En
  `studio` sigue siendo `roto` (`LGA_NKS_Clip_DisableRoto.py`); en `client`
  es `cg`, con el wrapper nuevo
  [LGA_NKS_Clip_DisableCG.py](../LGA_NKS_ViewerTL_Panel_py/LGA_NKS_Clip_DisableCG.py)
  (mismo patrón que `DisableRoto`: envuelve `LGA_NKS_Clip_DisableEXR` con
  `track_name=exr_track_for_task("cg")` y `enable_rev_fallback=False`). El
  atajo de teclado (`Ctrl+Shift+D`) es el mismo en los dos contextos.

## Archivos adaptados (confirmados)

### Núcleo de contexto

- `LGA_HieroTools_context.ini` (suelto: switch local; adentro del pack: marca del paquete client)
- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_ContextProfile.py`
- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_ContextSwitch.py`
- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_ProjectBackend.py`
- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_Flow_Status_Config.py`
- `LGA_HieroTools/LGA_NKS_Shared/SecureConfig_Reader.py`
- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_BucketResolver.py`
- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_PipeSyncPaths.py`
- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_PipeSyncPreflight.py`
- `LGA_HieroTools/docs/Docu_Context_Profile.md`

### Pull Status / Push

- `LGA_HieroTools/LGA_NKS_Flow_Panel.py`
- `LGA_HieroTools/LGA_NKS_Flow_Rev_Panel_py/LGA_NKS_Flow_Pull.py`
- `LGA_HieroTools/LGA_NKS_Flow_Rev_Panel_py/LGA_NKS_Flow_Push.py`
- `LGA_HieroTools/LGA_NKS_Flow_Rev_Panel_py/LGA_NKS_Flow_Shot_info.py`

### Projects

- `LGA_HieroTools/LGA_NKS_Projects_Panel.py`
- `LGA_HieroTools/LGA_NKS_Projects_Panel_py/LGA_Projects_Panel_ScanProjects.py`
- `LGA_HieroTools/LGA_NKS_Projects_Panel_py/LGA_Projects_Panel_SwitchSequence.py`

### Edit / CreateV000

- `LGA_HieroTools/LGA_NKS_Edit_Panel_py/LGA_NKS_CreateV000.py`
- `LGA_HieroTools/LGA_NKS_Edit_Panel_py/LGA_import_shots.py` (flujo post-import hacia CreateV000; reconoce la task/track CG)
- `LGA_HieroTools/LGA_NKS_Edit_Panel_py/LGA_import_shots_preview.py` (clasifica tracks `_cg_` en el preview)

### Scope de tasks por contexto (TaskScope)

- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_TaskScope.py` (módulo nuevo; no importa hiero)
- `LGA_HieroTools/LGA_NKS_Shared/tests/test_task_scope.py` (verifica consistencia contra `LGA_NKS_GetClip.py` leyéndolo como texto)
- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_Flow_Task_Config.py` (`contexts` por task, `get_available_tasks()`)
- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_Flow_NamingUtils.py` (familia CG lee `all_track_task_names()` de TaskScope)

### Shots | S3 Panel (Create Shot / Reveal in Web / Triple Check)

- `LGA_HieroTools/LGA_NKS_Flow_S3_Panel_py/LGA_NKS_Flow_CreateShot.py`
- `LGA_HieroTools/LGA_NKS_Flow_S3_Panel_py/LGA_NKS_Flow_CreateShot_Folders.py`
- `LGA_HieroTools/LGA_NKS_Flow_S3_Panel_py/LGA_NKS_Flow_ShowInFlow.py`
- `LGA_HieroTools/LGA_NKS_Flow_S3_Panel_py/LGA_NKS_Flow_TripleCheck.py`

### Viewer | TL Panel

- `LGA_HieroTools/LGA_NKS_ViewerTL_Panel.py` (segundo botón ON/OFF por contexto)
- `LGA_HieroTools/LGA_NKS_ViewerTL_Panel_py/LGA_NKS_Clip_DisableCG.py` (wrapper contextual de Client)

## Archivos revisados que siguen parciales o con deuda

- `LGA_HieroTools/LGA_NKS_Flow_S3_Panel_py/LGA_NKS_PipeSync_CreatePsync.py`
  - requiere confirmar matriz Studio/Client en entorno deploy.
- `LGA_HieroTools/+Building_Blocks/PipeSync_Usuario_Actual.md`
  - documentación desactualizada respecto a estructura actual shared/contexto.
- `LGA_HieroTools/LGA_NKS_Flow_Rev_Panel_py/LGA_NKS_Flow_Pull_README.md`
  - referencias históricas y ejemplos con paths legacy.

## Packaging (release generator)

- El `_LGA_ReleaseGen-HieroTools.bat` genera dos zips del mismo build,
  `*_studio.zip` y `*_client.zip`, independientes del contexto que Lega tenga
  activo al momento de releasar.
- **El zip studio no lleva ningún archivo de contexto.** Sin archivo, el runtime
  resuelve `studio`.
- **El zip client lleva la marca adentro de la carpeta del pack**:
  `Startup/LGA_HieroTools/LGA_HieroTools_context.ini` con `mode = client`. La
  plantilla vive en el repo privado de release, no en este.
- El generador verifica el contenido real de los dos zips antes de publicar:
  ningún archivo de contexto en el studio, exactamente uno y en esa ruta en el
  client. Si no se cumple, aborta.
- Los instaladores son idénticos en las dos variantes: copian el script de
  arranque y la carpeta del pack. No copian ni exigen ningún INI. Si quedó el
  INI suelto de una instalación anterior a v3.98 lo borran en silencio, porque
  le ganaría a la marca del paquete recién instalado.
- Nada de esto se le nombra al usuario: ni la guía de instalación, ni los
  mensajes del instalador, ni las notas del release mencionan el contexto.
- Consecuencia: la editora del cliente siempre arranca en modo client sin
  intervención manual, y los demás reviewers de estudio siempre arrancan en
  studio (sin ver el switch, porque su `Flow.Login` de PipeSync normal no
  es `lega@wanka.tv`).

## Decisiones de diseño implementadas

- Switch en Projects Panel:
  - persistencia en el INI suelto `Python/Startup/LGA_HieroTools_context.ini`,
    nunca en la marca del build;
  - override de sesión vía `LGA_HIEROTOOLS_CONTEXT_INI` y `PIPESYNC_CONTEXT`;
  - recarga de panel/proyectos sin reinicio obligatorio.
- Visibilidad del switch:
  - solo si `Flow.Login` de `%APPDATA%/LGA/PipeSync/config.secure` es
    `lega@wanka.tv`.
- Preflight:
  - validación común para Pull/Push con mensajes de error accionables.

## Gaps detectados (seguimiento)

- Unificar paths de runtime/ejecutable de PipeSync en módulos de Shots | S3.
- Revisar documentación auxiliar para eliminar ejemplos studio-only.
- Validar en QA que todos los paneles abiertos en sesión refrescan contexto sin
  reinicio en escenarios edge.
