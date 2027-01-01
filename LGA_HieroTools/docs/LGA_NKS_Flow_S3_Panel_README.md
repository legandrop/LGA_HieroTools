> **Regla de documentacion**: este archivo describe el estado actual del codigo. No es un historial de cambios, changelog ni bitacora temporal.
> **Regla de documentacion**: este archivo debe incluir una seccion de referencias tecnicas con rutas completas a los archivos mas importantes relacionados, y para cada archivo nombrar las funciones, clases o metodos clave vinculados a este tema.

# Shots | S3 Panel (`LGA_NKS_Flow_S3_Panel`)

## Descripción
Shots | S3 separa en un solo dock dos etapas contiguas del trabajo de producción:
las primeras seis acciones operan sobre Flow Production Tracking y las cinco
restantes preparan o transfieren datos mediante FileManagerS3/Wasabi S3. El
nombre visible describe esa frontera; el módulo se llama `LGA_NKS_Flow_S3_Panel`,
pero la clase `FlowProdPanel` y el `objectName` del dock
(`com.lega.FlowProdPanel`) no cambian, para conservar compatibilidad con
layouts guardados.

La carpeta privada del panel es `LGA_NKS_Flow_S3_Panel_py/`, igual que el módulo.

«Flow» en este doc es el servidor de cada proyecto: Flow Production Tracking o ShotSync.
Cómo se elige, y qué botones quedan limitados en un proyecto client de ShotSync, está en
[Docu_Backend_por_Proyecto.md](Docu_Backend_por_Proyecto.md).

## Funcionalidades Principales

### 1. Create Shot
- **Función**: Crea shots automáticamente en Flow Production Tracking basándose en los clips seleccionados
- **Script utilizado**: `LGA_NKS_Flow_S3_Panel_py/LGA_NKS_Flow_CreateShot.py`
- **Comportamiento**: Analiza los clips seleccionados, extrae información del shotname y crea los shots correspondientes en Flow si no existen
- **Pre-chequeo v1.33**: Antes de mostrar la UI verifica si ya existen; si hay múltiples y alguno existe se cancela mostrando la lista, si es un único shot existente lanza Modify Shot automáticamente
- **Sequence v1.56**: Después de configurar el Shot, valida en un worker las Sequences necesarias. Si alguna falta, muestra una confirmación en UI; `Cancel` no escribe nada y `Create Sequence` autoriza únicamente los pares proyecto/nombre mostrados, que se revalidan antes de crear y continuar.
- **Carpetas v1.57**: Después de crear Shot y Tasks, calcula la ruta base con el helper del módulo de folders. Si no logra crear ni encontrar carpetas, conserva las entidades de Flow y reporta el resultado como parcial en vez de lanzar un error genérico.
- **Thumbnail v1.58**: Antes de capturar el viewer deshabilita temporalmente el VideoTrack llamado exactamente `BurnIn`, espera a que el viewer muestre el cuadro sin él (tope 0,5 s, ver el punto 4) y restaura su estado original aunque falle la captura. Si no puede ocultarlo, cancela el thumbnail. Reproduciendo, vale lo de Thumbnail (punto 4).
- **Acceso Client v1.55**: `SUP` es interno y se omite del nombre del Shot en Flow (`PROJA_010_020_SUP_comp` crea `PROJA_010_020` + Task `comp`). No recibe Group ni altas en `Project.users`, pero cada Task habilitada se asigna a Lega y la UI lo muestra en un `Flow Assignee` separado del reviewer. Un vendor externo conserva su código y se valida completo antes de escribir; el Shot nace con `sg_vendor_groups`, sus Tasks con `task_assignees` y `Project.users` suma los usuarios prevalidos sin quitar miembros existentes. Una colisión `SUP`/`vendors[]`, un Group incompleto o un token inequívoco desconocido abortan sin crear un shot largo.
- **Resultado**: las etapas se clasifican como `complete`, `partial` o `failed`; una Task, membresía o carga secundaria fallida no se anuncia como éxito total y no se hace rollback destructivo.

### 2. Modify Shot
- **Función**: Modifica un shot ya existente en Flow (agregar o quitar tasks, actualizar descripciones) sin tocar estados actuales
- **Script utilizado**: `LGA_NKS_Flow_S3_Panel_py/LGA_NKS_Flow_ModifyShot.py`
- **Restricción**: Solo admite un clip seleccionado a la vez
- **Comportamiento**: Lee la configuración real del shot en Flow, precarga la misma UI compacta y aplica únicamente las diferencias solicitadas

### 3. Triple Check
- **Función**: Compara la última versión publicada (EXR) de cada shot y task del timeline en Flow, en Wasabi y en el disco local; avisa los shots que faltan en Flow o en el timeline y deja bajar o subir lo que no coincide
- **Script utilizado**: `LGA_NKS_Flow_S3_Panel_py/LGA_NKS_Flow_TripleCheck.py` (lógica en `LGA_NKS_Shared/LGA_NKS_TripleCheck_Core.py`)
- **Detalle**: `docs/Docu_TripleCheck.md`
- Reemplazó a Check Shots Exist (2026-11-20), que solo cruzaba los shots del timeline contra Flow: el Triple Check hace eso y más. El script viejo se borró; está en el historial de Git.

### 4. Thumbnail
- **Click normal**: Genera un snapshot del viewer, abre la comparación contra el thumbnail actual y, al confirmar, lo reemplaza en Flow en un hilo de fondo
- **Shift+Click**: Guarda el snapshot localmente en `N:/<proyecto>/Thumbs`
- **Script utilizado**: `LGA_NKS_Flow_S3_Panel_py/LGA_NKS_Flow_Thumbs.py` y, para el reemplazo en Flow, `LGA_NKS_Flow_S3_Panel_py/LGA_NKS_Flow_UpdateThumb.py`
- **BurnIn**: Ambos gestos deshabilitan el VideoTrack `BurnIn` completo antes del zoom y de la lectura del viewer. El apagado cubre juntos todos los textos contenidos en ese track; no modifica cada soft effect por separado. Tras el refresco y la captura, restaura el estado previo incluso ante un error.
- **Espera**: se lee cuando `viewer.frameDisplayed` avisa el cuadro del playhead, contando sólo los avisos posteriores a apagar el `BurnIn`. Tope de 0,5 s, que es la pausa fija que había: se llega ahí cuando no hay nada que redibujar (sin track `BurnIn`, o ya apagado) o con el cache pausado.
- **Reproduciendo**: la imagen es la del cuadro del playhead al hacer click. El viewer se frena ahí, se captura y la reproducción sigue sola, a la misma velocidad. Mientras tanto no se atienden clicks ni teclas: quedan para después. Vale también para Slate Frame y Create Shot, que usan la misma `capture_viewer_snapshot()`.
- **Presentación**: Es el cuarto botón y comparte color con Create Shot, Modify Shot y Triple Check porque las cuatro acciones pertenecen al mismo flujo de gestión del shot

### 5. Slate Frame
- **Función**: Guarda el frame actual del viewer como imagen del slate de entrega del shot, en el campo File/Link `sg_slate_frame` del Shot en Flow. Solo contexto studio.
- **Por qué es otra imagen**: el thumbnail del shot se pisa seguido; el slate frame lo elige el coordinador una vez, parado en el frame del aPlate que quiere.
- **Script utilizado**: `LGA_NKS_Flow_S3_Panel_py/LGA_NKS_Flow_UpdateThumb.py` con el destino `slate_frame` (`main_slate_frame()`): misma captura sin BurnIn y misma ventana de comparación que Thumbnail; sube con `sg.upload(..., field_name=...)` y baja el actual con `download_attachment`.
- **Resolución**: JPG calidad 95; si la captura mide menos de 730 px de ancho, la ventana lo avisa.
- **Detalle del flujo completo**: [Docu_Slate_MXF.md](Docu_Slate_MXF.md)

### 6. Shot Priority
- **Función**: Cambia la prioridad del shot (alta ↔ normal)
- **Script utilizado**: `LGA_NKS_Flow_S3_Panel_py/LGA_NKS_Flow_ShotPriority.py`
- **Hilos**: `toggle_shot_priority_from_selected_clip()` lee los clips en el hilo principal y `PriorityWorker` hace la red, un worker por click con los shots de a uno. Queda en `hiero.core._lga_shot_priority_worker` hasta que se cierra el cartel, y lo suelta `_release_worker()` en otro evento. Mientras trabaja, otro click avisa y no escribe.
- **Presentación**: Gradiente verde/rojo. El anclaje verde lo mantiene dentro del bloque Flow; el rojo comunica prioridad.

### 7. Reveal in Web
- **Shortcut**: `Ctrl+Shift+F` (abre el Shot completo)
- **Función Click normal**: Abre la task preferida del contexto en el navegador predeterminado: Comp, o CG en Client si no existe Comp
- **Función Shift+Click/Shortcut**: Abre el Shot completo en el navegador predeterminado (sin la task específica)
- **Tooltip**: Se muestra el shortcut y funcionalidad de Shift+Click al hacer hover sobre el botón
- **Script utilizado**: `LGA_NKS_Flow_S3_Panel_py/LGA_NKS_Flow_ShowInFlow.py`
- **Comportamiento**: Click normal busca el shot y la task preferida correspondiente al clip seleccionado. Shift+Click o Ctrl+Shift+F abre directamente la URL del shot completo sin especificar una task.
- **Hilos**: un worker por clip, de a 2 como mucho, en un pool propio (`_thread_pool()`) que vive en `hiero.core` durante toda la sesión. No cambia el tope de `QThreadPool.globalInstance()`, que comparten Push, Assign, Shot Info, las marcas y el refresco de Projects.
- **Link de ShotSync**: termina en `?site=studio` o `?site=client` (`build_shotreview_url()`, en `LGA_NKS_Shared/LGA_NKS_ShotSyncCli.py`). La web es una sola y los números de shots y tasks se repiten entre los dos lados: sin eso abre el último que se usó.
- **Presentación**: Gradiente verde/gris. Cierra el bloque Flow conservando el gris histórico de Reveal in Web.

### Herramienta retirada: .Psync
- **Estado**: Fuera de uso y oculta en la interfaz. No forma parte del listado de botones visibles.
- **Motivo de conservarla**: El script queda como referencia histórica por si fuera necesario inspeccionar el formato de intercambio anterior; no debe interpretarse como un flujo activo.
- **Script conservado**: `LGA_NKS_Flow_S3_Panel_py/LGA_NKS_PipeSync_CreatePsync.py`

### 8. FileManagerS3
- **Función**: Abre la carpeta del shot en FileManagerS3
- **Script utilizado**: `LGA_NKS_Flow_S3_Panel_py/LGA_NKS_FileManagerS3_OpenPath.py`

### 9. Download Shot
- **Función**: Descarga el shot desde Wasabi S3
- **Script utilizado**: `LGA_NKS_Flow_S3_Panel_py/LGA_NKS_FileManagerS3_Download.py`

### 10. Upload Shot
- **Función**: Sube el shot a Wasabi S3
- **Script utilizado**: `LGA_NKS_Flow_S3_Panel_py/LGA_NKS_FileManagerS3_Upload.py`

### 11. Download Clip
- **Click normal**: Descarga la última versión disponible del clip
- **Shift+Click**: Descarga exactamente la versión seleccionada
- **Ctrl+Alt+Click**: abre el selector de carpetas del sistema y baja la última versión a la carpeta elegida (se recuerda en `%APPDATA%/LGA/HieroTools/DownloadClip.ini`)
- **Ctrl+Alt+Shift+Click**: baja la última versión a la última carpeta elegida, sin preguntar; si todavía no hay ninguna, avisa
- **Por qué**: FileManagerS3 baja por defecto a la ruta local que replica la del bucket; con carpeta destino se pasa `--dest-dir` al CLI. Sin `--notify-completion`: el archivo ya no cae en la ruta del clip, así que el watcher no reconecta nada
- **Script utilizado**: `LGA_NKS_Flow_S3_Panel_py/LGA_NKS_FileManagerS3_DownloadClip.py`

### 12. Download AMF
- **Función**: Descarga la carpeta `_input/Look_Files` del shot desde Wasabi S3 (los `.amf`/`.cdl`/`.clf`/`.cube` necesarios para ver bien los renders de comp)
- **Script utilizado**: `LGA_NKS_Flow_S3_Panel_py/LGA_NKS_FileManagerS3_DownloadAmf.py`
- **De qué shots** (`get_target_clips`, constante `SELECCION_MINIMA`):
  - **2 o más clips seleccionados**: el shot de cada uno, todos en una sola llamada al CLI (`--download "<Look_Files 1>" "<Look_Files 2>" ...`). Existe para no ir shot por shot al bajar el look de una tanda, igual que Download Clip con los clips.
  - **1 o ninguno**: el shot bajo el playhead (método híbrido de `LGA_NKS_GetClip`). Hiero autoselecciona el clip bajo el playhead, así que un solo clip seleccionado no distingue una elección del usuario.
- **Una carpeta por shot** (`look_files_paths`): varios clips del mismo shot (aPlate, bPlate, `_comp_`) comparten `Look_Files`, y mandarla repetida abriría la misma descarga varias veces.
- **Comportamiento**: No chequea si la carpeta existe localmente; siempre dispara la descarga vía FileManagerS3 CLI sobre `<shot>/_input/Look_Files`. Un shot que no tiene `Look_Files` en Wasabi lo informa FileManagerS3 con un cartel `Download failed` por shot, y la tanda sigue con los demás (cada ruta se encola por separado).
- **Sin reconexión**: a diferencia de Download Clip no pasa `--notify-completion`, porque no hay clip que reconectar; después de bajar se aplica el look con **Apply AMF** del Edit Panel.

## Compatibilidad de Nomenclatura

El panel es compatible con ambos sistemas de nomenclatura utilizados en la empresa:

### Formato con Descripción (5 bloques)
```
PROYECTO_SEQ_SHOT_DESC1_DESC2_TASK_vVERSION
Ejemplo: PROJA_000_140_Chroma_Auto_comp_v19
```

### Formato Simplificado (3 bloques)
```
PROYECTO_SEQ_SHOT_TASK_vVERSION
Ejemplo: PROJB_080_010_comp_v007
```

El sistema detecta automáticamente el formato utilizado sin necesidad de configuración previa.

## Estructura del Panel

La lectura visual es intencional:

- **Flow:** cinco botones verdes, Shot Priority verde/rojo y Reveal in Web verde/gris.
- **S3:** los cinco botones siguientes comparten el gradiente violeta.
- El color refuerza el grupo, pero cada acción conserva un label explícito; no se depende solo del color.

### Botones Disponibles
1. **Create Shot** - Crea shots automáticamente en Flow
2. **Modify Shot** - Modifica un shot existente en Flow
3. **Triple Check** - Compara la última versión publicada en Flow, Wasabi y local, con Download/Upload por fila
4. **Thumbnail** - Reemplaza el thumbnail en Flow; con Shift guarda el snapshot local
5. **Slate Frame** - Guarda el frame del viewer como imagen del slate de entrega (solo studio)
6. **Shot Priority** - Cambia la prioridad del shot (alta ↔ normal)
7. **Reveal in Web** - `Ctrl+Shift+F` - Abre la task preferida o el Shot en Flow
8. **FileManagerS3** - Abre carpeta del shot en FileManagerS3
9. **Download Shot** - Descarga el shot desde Wasabi S3
10. **Upload Shot** - Sube el shot a Wasabi S3
11. **Download Clip** - Descarga la última versión; con Shift descarga el clip seleccionado
12. **Download AMF** - Descarga la carpeta `_input/Look_Files` del shot bajo el playhead, o de todos los shots con 2 o más clips seleccionados

## Requisitos

- Hiero/Nuke Studio con acceso a Flow Production Tracking
- Credenciales configuradas en `SecureConfig_Reader.py`
- Clips con nombres de archivo que sigan el formato de nomenclatura estándar

## Uso

1. Seleccionar uno o más clips en el timeline de Hiero
2. Hacer clic en el botón deseado del panel
3. El script correspondiente se ejecutará automáticamente

## Notas Técnicas

- El panel utiliza funciones compartidas de `LGA_NKS_Flow_NamingUtils.py` para el parsing de nombres
- La detección de formato es automática y transparente para el usuario
- Los scripts llamados manejan sus propias interfaces de usuario (ventanas de estado, errores, etc.)
- Cada script conserva su propio contrato de ejecución. Las consultas remotas y
  transferencias que pueden demorar usan workers; la lectura o modificación de
  widgets y timeline vuelve al hilo principal.
- Cada ejecución de Thumbnail pisa su log de captura: el click normal escribe
  `LGA_NKS_Flow_S3_Panel_py/logs/DebugPy_LGA_NKS_Flow_UpdateThumb.log` y
  Shift+Click escribe `LGA_NKS_Flow_S3_Panel_py/logs/DebugPy_LGA_NKS_Flow_Thumbs.log`.
  Allí quedan el hallazgo de `BurnIn`, el apagado, la espera, la captura y la restauración.
- Compatible con caracteres Unicode (nombres con acentos, etc.)

## Scripts Relacionados

- `LGA_HieroTools/LGA_NKS_Flow_S3_Panel.py` - `FlowProdPanel.__init__()` define identidad visible, orden y categoría visual; `FlowProdPanel.create_buttons()` construye el layout; `create_thumbnail_for_selected_clip()` y `update_thumbnail_in_flow_for_selected_clip()` resuelven los dos gestos de Thumbnail; `update_slate_frame_for_selected_clip()` resuelve Slate Frame. El id del dock `com.lega.FlowProdPanel` se conserva por compatibilidad con los layouts guardados.
- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_StyleUtils.py` - `GRADIENT_COLORS` contiene los gradientes semánticos; `create_gradient_style()` compone estados normal, hover y pressed.
- `LGA_HieroTools/LGA_NKS_Flow_S3_Panel_py/LGA_NKS_Flow_ShowInFlow.py` - Funcionalidad de Reveal in Web
- `LGA_HieroTools/LGA_NKS_Flow_S3_Panel_py/LGA_NKS_Flow_Thumbs.py` - `main()` guarda el snapshot local; `zoom_to_fill_simple()` y `crop_to_aspect_ratio()` preparan la imagen
- `LGA_HieroTools/LGA_NKS_Flow_S3_Panel_py/LGA_NKS_Flow_UpdateThumb.py` - `update_thumbnail_in_flow()` inicia el reemplazo; `ThumbReplaceDialog` presenta la comparación; `UploadThumbWorker` sube sin bloquear la UI
- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_ThumbnailCapture.py` - `capture_viewer_snapshot()` es la captura entera de Thumbnail, Slate Frame y Create Shot: frena, apaga el BurnIn, espera, lee, restaura y reanuda; `capture_viewer_image_without_burnin()` protege la lectura del viewer; `temporarily_disable_burnin_tracks()` identifica, apaga y restaura todos los tracks de burn-in.
- `LGA_HieroTools/LGA_NKS_Flow_S3_Panel_py/LGA_NKS_Flow_CreateShot.py` - Funcionalidad de Create Shot
- `LGA_HieroTools/LGA_NKS_Flow_S3_Panel_py/LGA_NKS_Flow_ModifyShot.py` - Funcionalidad de Modify Shot
- `LGA_HieroTools/LGA_NKS_Flow_S3_Panel_py/LGA_NKS_Flow_TripleCheck.py` - Funcionalidad de Triple Check (`main()`, `TripleCheckWorker`, `TripleCheckDialog`)
- `LGA_HieroTools/LGA_NKS_Flow_S3_Panel_py/LGA_NKS_Flow_ShotPriority.py` - Funcionalidad de Shot Priority
- `LGA_HieroTools/LGA_NKS_Flow_S3_Panel_py/LGA_NKS_PipeSync_CreatePsync.py` - Generación de archivos `.psync` portables
- `LGA_HieroTools/LGA_NKS_Flow_S3_Panel_py/LGA_NKS_PipeSync_OpenPath.py` - Funcionalidad de PipeSync (Open)
- `LGA_HieroTools/LGA_NKS_Flow_S3_Panel_py/LGA_NKS_FileManagerS3_OpenPath.py` - Funcionalidad de FileManagerS3 (Open)
- `LGA_HieroTools/LGA_NKS_Flow_S3_Panel_py/LGA_NKS_FileManagerS3_Download.py` - Funcionalidad de Download Shot
- `LGA_HieroTools/LGA_NKS_Flow_S3_Panel_py/LGA_NKS_FileManagerS3_Upload.py` - Funcionalidad de Upload Shot
- `LGA_HieroTools/LGA_NKS_Flow_S3_Panel_py/LGA_NKS_FileManagerS3_DownloadClip.py` - Funcionalidad de Download Clip
- `LGA_HieroTools/LGA_NKS_Flow_S3_Panel_py/LGA_NKS_FileManagerS3_DownloadAmf.py` - Funcionalidad de Download AMF (carpeta `_input/Look_Files`)
- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_Flow_NamingUtils.py` - Utilidades compartidas de nomenclatura (usado por los scripts de producción)
