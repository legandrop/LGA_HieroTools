# LGA_NKS_Flow_Shot_info

Muestra la informacion del shot y las versiones de la task seleccionada en el playhead, leyendo de `pipesync.db`.

Archivo: [LGA_NKS_Flow_Rev_Panel_py/LGA_NKS_Flow_Shot_info.py](../LGA_NKS_Flow_Rev_Panel_py/LGA_NKS_Flow_Shot_info.py)

## Flujo general

1. Se resuelve la task del playhead (`comp` / `roto` / `cleanup`). Si hay varias tasks en el mismo frame, se abre `LGA_NKS_TaskSelectionDialog`, donde la task se elige con el mouse o con las teclas de atajo (1-9) que muestra cada botón.
2. Se obtiene el `project_name` del segmento `VFX-NOMBRE` de la ruta del clip (`extract_project_name_from_path`), con fallback al primer bloque del nombre del clip; el `shot_code` se parsea del nombre del clip. Ver [Docu_ProjectName_Extraction.md](Docu_ProjectName_Extraction.md).
3. Se consulta `pipesync.db` (`ShotGridManager`) y se arma una estructura `shot -> tasks -> versions -> comments -> replies`.
4. La GUI (`GUIWindow`) lista cabecera del shot, franja **Task history**, Responsible/Viewers actuales, descripcion, versiones, comentarios con thumbnails clickeables y replies anidados.

## Ventana unica: todas las entradas pasan por ShotInfoOnReview

Hay **una sola ventana de Shot Info**. Todas las formas de abrirla llaman a `open_shot_info()` de `LGA_NKS_Shared/LGA_NKS_ShotInfoOnReview.py`:

1. **Boton Shot Info** del Rev Status Panel y su shortcut **Shift+T** (`LGA_NKS_Flow_Panel.py`, `run_shot_info_script`).
2. **Prev/Next Rev** del panel Viewer | TL (`LGA_NKS_ViewerTL_Panel.py`), al terminar el salto. Existe para revisar en cadena: cada shot nuevo trae su info sin un segundo click.
3. **Click en una fila del Pull Status** (`LGA_NKS_Flow_Pull.py`, `navigate_to_table_row`), con el checkbox **Shot Info** de esa ventana prendido. Vale para cualquier fila.

Reglas, iguales para las tres (Lega, 2026-11-24):

- **Si hay una abierta, se le reemplaza el contenido** (`GUIWindow.reload`): misma ventana, mismo lugar y mismo tamaño que le haya dado el usuario. Si el alto lo puso a mano, se conserva; si no, sigue al contenido nuevo. No se apilan ventanas.
- **Si no hay ninguna, se abre al costado** (borde izquierdo de la pantalla). Ya no se abre centrada desde el boton: tapaba el viewer.
- **Nunca toma el foco**, ni al abrirse ni al recargarse. Sin esto, despues de un Prev/Next Rev el teclado quedaba en el Shot Info y el shortcut del siguiente salto no llegaba a NKS.
- **Keep on top** es un checkbox en el pie de la propia ventana, prendido por defecto y guardado en `%APPDATA%\LGA\HieroTools\ShotInfo.ini` (`[ShotInfoWindow] keep_on_top`). Vale para todas las aperturas. Quedar arriba no le roba el foco a nadie.

### Quien tiene la apertura automatica

**Pull Status:** quien prenda el checkbox **Shot Info**, apagado por default y guardado en `FlowPull.ini` (clave `shot_info`).

**Prev/Next Rev del ViewerTL:** el clic recorre el estado personal y hoy abre Shot Info solo para Lega. Shift+clic recorre Review Dir y abre Shot Info para cualquier reviewer después de un salto efectivo. Por teclado, Ctrl+Alt+coma/punto recorre Review Dir y Ctrl+Alt+Shift+coma/punto recorre el estado personal. La lista para el salto personal es `REVIEWERS_WITH_AUTO_SHOT_INFO` en `LGA_NKS_ShotInfoOnReview.py`. **Para habilitarlo a otro reviewer basta con agregar su clave a ese set**: ViewerTL consulta `is_enabled_for()`. Las claves son las normalizadas que ya usan los dos paneles: `lega`, `sebas`, `juano`, `javi`, `charly`. Ojo con Sebas: en ViewerTL su `rev_type` es `sup`, y `execute_prevnext_rev` lo traduce a `sebas` antes de consultar. Para que un reviewer nuevo lo tenga, primero tiene que existir en `usuarios_config` de ViewerTL.

### Como decide cada entrada la task

- **Boton / Shift+T y ViewerTL**: se resuelve en el playhead (si hay varias, pregunta). ViewerTL solo abre si hubo salto: `LGA_NKS_PrevNext_Rev.main()` devuelve `True`/`False`.
- **Pull**: la task sale de la fila y se pasa como `task_name`, asi no pregunta.

### Detalles que costo resolver

- ViewerTL y Pull corren con un `QTimer.singleShot(0)` encolado despues del `Zoom to Fit` que deja la navegacion, asi el Shot Info lee el playhead ya movido. En ViewerTL, si se acumularon varios saltos antes de abrirlo, se arma una sola vez, despues del ultimo (`_shot_info_pending`).
- **Sin foco hacen falta dos cosas:** `WA_ShowWithoutActivating` **antes del primer `show()`** y `SWP_NOACTIVATE` en el `SetWindowPos` del topmost. Hasta v2.05 el atributo se ponia despues de `display_results`, que es donde ocurre el primer `show()`: no tenia efecto, y desde el Pull no se notaba porque el Pull se reactiva solo despues. Medido en NKS 17 por dev-link: la ventana queda topmost y `GetForegroundWindow()` sigue en NKS, en la apertura y en la recarga.
- **Recarga sin parpadeo:** al agregar widgets a una ventana ya visible, Qt los muestra recien en el ciclo siguiente, y ocultos no ocupan lugar en el layout: la ventana se achicaba vacia un instante. `_open_fitted` los muestra antes de medir.
- El topmost es nativo (`_set_topmost_native`, `SetWindowPos`) porque una ventana normal nunca queda arriba de otra topmost como el Pull. Fuera de Windows se usa `WindowStaysOnTopHint` y la ventana se vuelve a mostrar sin activar. La recarga reafirma el topmost por si el Pull quedo arriba.
- Una ventana minimizada o maximizada no se reusa: se cierra y se abre una nueva al costado.
- Log de cada pedido: `LGA_HieroTools/logs/DebugPy_ShotInfoOnReview.log`.

## Que se arma y cuando

Objetivo: el texto enseguida, y nada que trabe a NKS. Vale para todas las entradas.

- **El modulo se carga una vez** (`_shot_info_module()`), y de nuevo solo si cambio el archivo. Los datos no se guardan: cada apertura lee la base (unos 4 ms en el shot mas cargado), asi una nota nueva se ve al instante.
- **Las imagenes se leen en otro hilo** (`ThumbnailLoader`), ya achicadas y de a un lector por ventana: al terminar pide las que se agregaron mientras tanto. El boton nace del tamaño final y la imagen entra despues; las ultimas 300 quedan en memoria, por ruta, fecha y tamaño del archivo. Al cambiar de shot o cerrar se cancelan, y una que llega tarde no encuentra boton: nunca se ve la de otro shot. Mientras ese hilo trabaja el recolector de Python esta en pausa (`pause_gc()`), y lo suelta el hilo principal: si corriera en el otro destruiria widgets ahi y Nuke se puede cerrar.
- **Las versiones que no entran en la ventana se arman despues**, de a `PENDING_WIDGETS_SLICE` (`_add_pending_widgets`). La primera tanda se mide al agregarla (`_section_height`) y corta cuando la ventana ya esta llena: nunca se ve un hueco. Lo que crece mientras se completa es la barra.
- **El tamaño del contenido lo pone `_resize_content()`**, no `QScrollArea`: con `widgetResizable` Qt vuelve a medir todo varias veces por cambio. Por lo mismo las secciones se muestran con el layout apagado (`_show_sections`), y pasado el tope no se mide el alto (`_surely_overflows`).
- Leer el shot no llama a `processEvents()`: un click que entraba ahi podia dejar en pantalla el shot anterior.

## Tamaño y ubicacion de la ventana

### Alto automatico

La ventana se abre a 900 de ancho y **al alto que pide su contenido**. Los 700 px que antes eran el alto fijo ahora son el tope (`WINDOW_MAX_AUTO_HEIGHT`): un shot con una sola version sin notas abria una ventana casi vacia. Pasado el tope aparece el scroll. En un monitor mas bajo que el tope, el tope es el alto util de la pantalla menos `WINDOW_SCREEN_MARGIN`.

- El alto se mide **antes de mostrar la ventana** (`GUIWindow._open_fitted`), asi aparece ya en su tamaño y en su lugar, sin un salto. Se vuelve a verificar una vez en pantalla (`_after_show`).
- La medida es `scroll_content.heightForWidth(ancho - 1)`: la misma cuenta que usa `QScrollArea` para decidir si hace falta el scroll. Por eso el contenido entra justo.
- **El alto sigue al contenido** mientras el usuario no toque la ventana: al expandir Task history o al llegar thumbnails nuevos, crece o se achica (`eventFilter` sobre `LayoutRequest` del contenido). Si al crecer se pasa del borde de abajo de la pantalla, sube.
- **Un resize a mano lo libera.** Cualquier tamaño que no haya puesto el ajuste (`resizeEvent` lo compara contra `_auto_size`) apaga el alto automatico para esa ventana; el usuario la puede agrandar mas alla del tope.

Lo que costo descubrir: **cuando el contenido entra entero, el scroll vertical se pone en `ScrollBarAlwaysOff`**, no en `AsNeeded`. Con `AsNeeded` el estado es biestable: una barra que aparece un instante le saca 8 px al viewport, los textos envuelven en mas lineas, el contenido pasa a medir mas que la ventana y la barra ya no se va, aunque la ventana tenga el alto justo. Vuelve a `AsNeeded` cuando el contenido supera el tope o cuando el usuario redimensiona.

### Ubicacion

| Caso | Donde |
| --- | --- |
| No hay ventana abierta (cualquier entrada) | Borde izquierdo del monitor donde esta el host |
| Ya hay una abierta | Se recarga en su lugar y con su tamaño |

- Alineada a la izquierda, el borde de **arriba** no depende del alto de esa ventana: es el que tendria una ventana de alto maximo centrada. Asi el titulo queda en el mismo lugar de un shot al siguiente aunque el alto cambie, y la ventana crece hacia abajo.
- La ubicacion se le pasa a `main(align_left=..., previous_placement=...)` y la aplica `GUIWindow._opening_position` antes del `show()`. Moverla despues de abrir (como hacia `ShotInfoOnReview` con `setGeometry`) la muestra un instante en el centro.
- En la recarga se conserva `pos()` (esquina del marco), `width()` y, si el usuario la redimensiono, el alto (`GUIWindow.placement()`).
- El pie con **Keep on top** va fuera del scroll: su alto se suma al del contenido en `_fit_height`.
- Cada apertura deja en `logs/DebugPy_FlowShotInfo.log` el tamaño, la posicion y si reemplazo a otra.

## Origen de los datos

Tablas usadas en `pipesync.db`: `projects`, `shots`, `tasks`, `task_assignments`, `versions`, `version_notes`, `version_note_replies`, `task_timelogs`.

Historial de artistas (Task history / Assigned then): `task_assignment_history` (+ assignees actuales en `task_assignments`/`users`) de `pipesync_stats.db`, via `LGA_NKS_Shared/LGA_NKS_TaskAssignmentHistory.py`. La clave es `tasks.task_id` de la main DB (id de Flow), no el `id` local.

Detalle de la main DB en [Documentacion_DB PipeSync.md](../LGA_NKS_Flow_Rev_Panel_py/Documentacion_DB%20PipeSync.md).

Mapeo:

| Campo UI | Origen DB |
| --- | --- |
| `shot_code` | `shots.shot_name` |
| `description` | `tasks.task_description` (de la task resuelta) |
| `responsible_assignees` / `viewers` | Todas las filas de `task_assignments` de la task, separadas por `is_viewer`; cache anterior sin columna se lee como legacy |
| Titulo de ventana | `shot_code | task_type` via `setWindowTitle` |
| `task_sg_id` | `tasks.task_id` (id de Flow) |
| Version `version_number` | `versions.version_number` (formateado `vNNN`) |
| Version `created_by` | `versions.created_by` |
| Version `version_description` | `versions.description` |
| Version `version_date` | `versions.created_on` |
| Comment `user` | `version_notes.created_by` |
| Comment `text` | `version_notes.content` |
| Comment `date` | `version_notes.created_on` |
| Comment `attachments` | `version_notes.local_attachment_paths` (separados por `;`) |
| Reply `user` | `version_note_replies.created_by` |
| Reply `text` | `version_note_replies.content` |
| Reply `date` | `version_note_replies.created_on` |

## Hilos de comentarios

`C:/Users/leg4-pc/.nuke/Python/Startup/LGA_HieroTools/LGA_NKS_Flow_Rev_Panel_py/LGA_NKS_Flow_Shot_info.py::ShotGridManager.find_shot()`
lee todos los asignados, sin elegir arbitrariamente la primera fila.
`GUIWindow.create_task_description_widget()` muestra Responsible y Viewers,
además de Access groups y Assigned (type unavailable). La identidad procede de
`task_assignments.entity_type/entity_id` de PipeSync: sólo HumanUser con ID
positivo puede ser responsable; Group conserva acceso y no se imputa como persona.
Una DB legacy sin tipo/ID conserva nombres como identidad desconocida, sin
adivinar por nombre. El sync de PipeSync completa esa evidencia desde Flow;
Shot Info no modifica asignaciones ni migra la base.
todos Viewers significa Unassigned. Viewer conserva el acceso existente y no
promete sólo lectura. Task history/Assigned then describe historia de acceso,
no acredita responsabilidad histórica; autores de versiones/logs se conservan.

Si existe `version_note_replies`, cada reply se carga por `version_note_id` en orden cronologico y se muestra debajo de su comentario raiz. La linea vertical izquierda se aplica exclusivamente al contenedor `flowVersionCommentReply`; los labels de autor y contenido no reciben bordes propios.

## Task history (artistas de la task)

Port de la franja de PipeSync (`FlowNotesPopover::buildAssignmentHistoryBand`):

- Modulo de datos: `LGA_NKS_Shared/LGA_NKS_TaskAssignmentHistory.py` (`load_for_task`, `active_at`, `currently_active`, `persons_from_spans`).
- UI: `LGA_NKS_Shared/LGA_NKS_TaskHistoryBand.py` (`build_assignment_history_band`).
- Arranca **colapsada** con chips (borde del color, circulito lleno = activo / hueco = past). Click en chevron + "Task history" expande el grafico de nodos.
- Scrollbar de chips **externo**, debajo del header e indentado bajo el area de chips (no debajo del titulo).
- Colores: mismo mix atenuado que PipeSync (`readable` + blend 0.55 hacia `#3C3C3C`). Autores de notas `from_playlist` van en `#d6c94a` fijo, sin mix.
- Bajo el header de cada comentario, si los assignees de ese momento no son los de hoy: linea `Assigned then:`.

Funciones clave en `LGA_NKS_Flow_Shot_info.py`: `_get_history_accent_color`, `_playlist_author_span`, `_assigned_then_html`, `GUIWindow._make_assigned_then_label`, `GUIWindow.display_results`.

## Filtro de notas auto-generadas por upload de version

PipeSync, al subir una version, escribe en paralelo:

- `versions.description` con el mensaje del review.
- `version_notes` con un registro de mismo `content`, mismo `created_by` y `created_on` cercano al de la version.

Para no mostrar ese comentario duplicado, en `find_shot` se descarta toda `version_note` que cumpla:

1. `note.created_by == version.created_by` (mismo autor, comparado tras `strip()`).
2. `note.content.strip() == version.description.strip()` (mismo texto exacto).
3. `abs(note.created_on - version.created_on) <= VERSION_DUPLICATE_NOTE_WINDOW_SECONDS`.

La constante `VERSION_DUPLICATE_NOTE_WINDOW_SECONDS` (default `600`, 10 minutos) vive en el modulo y se puede ajustar. Si alguna fecha no se puede parsear pero el resto coincide, la nota se considera duplicada.

Helpers involucrados en `LGA_NKS_Flow_Shot_info.py`:

- `_parse_pipesync_datetime(value)`: parsea el formato `YYYY-MM-DD HH:MM:SS[+/-HH:MM]` que guarda SQLite a `datetime` con tzinfo.
- `_is_version_upload_duplicate_note(note, version_description, version_created_by, version_created_on)`: aplica las tres reglas anteriores.

## Nota sobre prototipos standalone

El prototipo standalone `_prototype_shot_info.py` fue eliminado.

No reinstalar `PySide6`/`shiboken6` en `miniconda` ni en el user-site de Python para iterar esta UI. En Hiero/Nuke 15 eso puede contaminar el runtime Qt del host y provocar crash al abrir.

La UI productiva debe ejecutarse dentro de Hiero usando `LGA_QtAdapter_HieroTools`, que resuelve el binding Qt compatible con la version activa del host.
La comprobación offline puede importar la clase real `GUIWindow`, el adapter y
los estilos del pack desde un runtime de repositorio verificado, con bindings
Qt aislados en una carpeta privada de QA y stubs únicamente del host. No se
instalan bindings en Nuke/Hiero ni en el user-site y no se copia la UI. Se
verifican las dependencias nativas antes del render, que corre sin escritorio;
esto no sustituye una prueba nativa del host en la otra plataforma.

## Referencias tecnicas

- `LGA_HieroTools/LGA_NKS_Flow_Rev_Panel_py/LGA_NKS_Flow_Shot_info.py` (se carga por ruta con `importlib`): `main`, `GUIWindow` (`reload`, `placement`, `apply_keep_on_top`, `_open_fitted`, `_fit_height`, `_opening_position`, `display_results`), `load_keep_on_top` / `save_keep_on_top`, `ShotGridManager`, `HieroOperations.process_selected_clips`.
- `from LGA_NKS_Shared.LGA_NKS_ShotInfoOnReview import open_shot_info, is_enabled_for, _set_topmost_native`: ventana unica (`_reusable_window`), lista `REVIEWERS_WITH_AUTO_SHOT_INFO`.
- `LGA_HieroTools/LGA_NKS_Flow_Panel.py`: `run_shot_info_script` (boton y Shift+T).
- `LGA_HieroTools/LGA_NKS_ViewerTL_Panel_py/LGA_NKS_PrevNext_Rev.py`: `main` y `find_clip_with_color` buscan el destino; el color de `rev_di` sale de `from LGA_NKS_Shared.LGA_NKS_Flow_Status_Config import get_status_color`.
- `LGA_HieroTools/LGA_NKS_ViewerTL_Panel.py`: `create_dynamic_buttons`, `execute_prevnext_rev`, `_schedule_shot_info_after_rev`, `_open_shot_info_after_rev`.
- `LGA_HieroTools/LGA_NKS_Flow_Rev_Panel_py/LGA_NKS_Flow_Pull.py`: `navigate_to_table_row`, `_row_opens_shot_info`, `_open_shot_info`.
- `from LGA_NKS_Shared.LGA_UI_CustomTooltip_HieroTools import set_custom_tooltip, tooltip_label`: tooltips de la ventana.
- `from LGA_NKS_Shared.LGA_NKS_TaskSelectionDialog import ...`: selector de task cuando hay varias en el playhead.

## Pendiente

- Mantener la UI productiva dentro de Hiero mediante `LGA_QtAdapter_HieroTools`; no usar prototipos standalone con PySide externo.
- Sumar la consulta a `task_timelogs` para calcular `Time logged` por version (regex `v0*N` en `description`, sumar `duration` en minutos).
- Filtrar tambien notas duplicadas por `content` exacto (segun PipeSync hace en `displayedNoteContents`).
