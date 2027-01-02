> **Regla de documentacion**: este archivo describe el estado actual del codigo. No es un historial de cambios.

# Rev Status Panel (`LGA_NKS_Flow_Panel`)

## Por qué existe

Rev Status reúne el recorrido de review sobre material ya sincronizado: traer el
estado actual desde Flow, inspeccionar un shot y sus comentarios, generar una
imagen para notas y empujar el siguiente estado de revisión. El nombre anterior,
`Flow`, era demasiado amplio y se confundía con las operaciones de creación,
consulta y acceso que viven en Shots | S3.

Solo cambia la identidad visible y la carpeta privada. El módulo
`LGA_NKS_Flow_Panel.py`, la clase `ColorChangeWidget` y el `objectName`
`com.lega.FPTPanel` se conservan para no invalidar imports ni layouts de docks
guardados por Nuke Studio.

Los datos salen de la app que tiene el proyecto, PipeSync o ShotSync, y los estados y
notas van a su servidor: ver [Docu_Backend_por_Proyecto.md](Docu_Backend_por_Proyecto.md).

## Carpeta privada

Los scripts auxiliares viven en `LGA_NKS_Flow_Rev_Panel_py/`. La ruta anterior
`LGA_NKS_Flow_Panel_py/` ya no existe y no debe usarse en código o documentación
nueva.

## Botones fijos

1. **Pull Status** — click procesa todos los shots del timeline; Shift+click solo el seleccionado.
   Antes de comparar pone al día la base local de ShotSync (`pull_when_updated()`): el botón
   dice `Updating...` y NKS queda libre. Corre siempre; si comparó contra datos viejos, lo dice
   abajo de la tabla. Ver [Docu_Base_Local_al_Dia.md](Docu_Base_Local_al_Dia.md).
   Mientras trabaja, el botón dice `Reading...` y después `Applying...`.
   Sin un timeline de un proyecto abierto avisa y no cambia nada. El undo lo abre `FPT_Hiero(undo=True)`
   en el proyecto del timeline, y sólo cuando hay datos para aplicar.
   Click en una fila de resultados navega al shot; con el checkbox **Shot Info** prendido abre
   además el Shot Info de esa fila arriba de la ventana, sin sacarle el foco. Ver
   [LGA_NKS_Flow_Shot_Info.md](LGA_NKS_Flow_Shot_Info.md#apertura-automatica-desde-viewertl-y-pull-status).
   Si el timeline de la fila ya es el activo, la navegación no llama al switch del Projects
   Panel ni a `processEvents()` (`_ensure_pull_result_sequence_active()`, v3.89): ese
   `processEvents()` vaciaba trabajo pendiente de NKS y un click llegaba a trabar 2 s.

   **El click en una fila tiene que costar poco (v4.08).** Lo que no hay que deshacer:
   - Se selecciona una sola vez, el clip final (`EditRef` si hay). Cada `setSelection()` repinta el timeline.
   - `_zoom_timeline_to_fit()` llama al slot `zoomToFit` del widget `timelineView`. La acción del menú
     está apagada si NKS no es la ventana activa, y activar NKS para devolverle el foco al Pull cuesta
     unos 50 ms de repintado. Si el slot no existe, se usa el camino viejo. Si otra app tapa a NKS
     (`_covered_by_other_app()`) se activa igual, para traerla adelante. Ojo: el `window()` de un
     timeline es su panel, no la ventana de NKS.
   - Con **Shot Info** apagado NKS sí se activa, como siempre: el foco queda en el timeline.
   - `navigate_to_table_row()` sólo anota la fila. Si hay más clicks esperando (`_mouse_clicks_waiting()`)
     entran primero, y se navega una vez, a la última. Un click durante un cambio de timeline
     espera a que termine también la navegación que lo pidió (`_navigating`); si no, ésa lo pisa.
   - Fila de otro timeline: el cambio restaura el playhead guardado y lo reintenta 150 ms después.
     `cancel_view_retry()` corta ese reintento; si no, el playhead se iba del shot elegido.

   **Lo que congela a NKS (medido el 2026-12-11, v3.85).** El Pull corre entero
   en el hilo principal porque casi todo es API de Hiero. En un timeline de 180
   shots tardaba ~11,6 s hasta abrir la ventana, repartidos así (log del Pull,
   tiempos relativos por línea):
   - ~5 s: tags de XYplorer. Cada shot lanzaba su hilo y en NKS 16 el Pull lo
     esperaba con `join()`, así que corría en el hilo principal, buscando la
     ventana de XYplorer y releyendo sus ini en cada shot. Ahora
     `tag_shot_folder()` sólo anota y `flush_xyplorer_tags()` manda el lote al
     final del Pull en UN hilo que no se espera (`_send_xyplorer_tags()`:
     ventana y labels una sola vez; sólo ctypes y archivos).
   - ~1,5 s: borrar y volver a poner los markers de keyshot. Ahora son
     incrementales (ver `Docu_Keyshot_Markers.md`). Leer los 630 clips y los
     markers tarda 10 ms (medido en NKS 17 por dev-link).
   - ~2 s: los clips con versión atrasada (doScan, `setActiveVersion`, tag
     Version Mismatch). Es API de Hiero: no se puede pasar a otro hilo.
   - El resto, unos ms por clip (parseo, color, habilitar/deshabilitar).
     `enable_or_disable_clips()` buscaba cada clip en las listas de todos los tracks y
     escribía `setEnabled()` aunque ya estuviera bien; ahora usa `parentTrack()` y
     escribe sólo lo que cambia.

   Con v3.85 quedó en ~3,1 s. **v3.86** saca otro ~1,3 s: el Pull borraba
   todos los tags de cada clip al empezar y volvía a poner el Version Mismatch
   al final, y `removeTag`/`addTag` cuestan ~5-7 ms cada uno (en el log se ve
   como el salto entre «Procesando clip» y «File path obtenido» de los clips
   con tag). Ahora `_sync_mismatch_tags()` reconcilia al final: un clip con el
   tag correcto (nombre, nota con la versión de Flow y assignee) y sin otros
   tags no se toca; el estado final es el mismo de antes (tag de mismatch o
   ningún tag). `change_to_highest_version()` saltea `setActiveVersion` si el
   escaneo no encontró nada más alto que la activa. El doScan se mantiene:
   es lo que mira el disco (~3 ms por clip) y un chequeo propio en `N:` no
   sería más barato.

   Un shot con varios clips (comp, roto, cleanup) se lee de la base una sola vez por Pull
   (`shots_read` en `process_selected_clips()`); antes cada clip releía el shot entero,
   con sus tasks, asignados y versiones.

   **Qué filas lista (v3.84).** Todos los shots que el Pull procesa, no solo los
   que cambiaron. Hasta v3.83 una fila entraba solo si cambiaba el estado, la
   versión, el CG o si era un review propio, y el filtro no podía mostrar, por
   ejemplo, los Review Dir que ya estaban en Review Dir. Las filas sin cambios
   llevan Previous igual a New y no tocan el timeline: no prenden
   `changes_made`, así que tampoco disparan Fix Colorspaces. La ventana se abre
   aunque no haya cambios; el cartel «No Changes» queda para cuando no hay
   ninguna fila. `add_row_to_table()` ya no llama a `resizeColumnsToContents()`
   por fila (con todo el timeline era cuadrático): lo mide
   `adjust_window_size()` una vez.

   **Dónde se abre (v3.83).** Contra el borde derecho de la pantalla de NKS
   (la de `hiero.ui.mainWindow()`, no la primaria), centrada en alto. El Shot
   Info se abre contra el izquierdo: así el viewer, al centro, queda libre.
   `adjust_window_size()` la ubica antes del show con el ancho del contenido y
   `snap_to_right()` la corrige después del show con `frameGeometry()`, que
   recién ahí incluye la barra de título y los bordes. Un Apply del filtro no
   la mueve: solo la corre si se sale de la pantalla.

   **Rombo de keyshot (v3.83).** En los shots que PipeSync marca como keyshot,
   la celda New Status lleva el rombo rojo del Prod tab de PipeSync (`#FF4444`,
   9 px) a la derecha, con 8 px de aire al borde. El dato sale de
   `load_keyshot_shots()`, la misma consulta que los markers rojos, leída una
   vez por ventana; sin DB no hay rombos. Lo dibuja `ColorMixDelegate`, también
   en la fila seleccionada. Con algún keyshot en la tabla, la columna suma el
   ancho del rombo a los dos lados: el texto va centrado y si no se le encima.

   **Warning de versión sin bajar (v3.86).** Los shots que terminan el Pull con
   el tag rojo Version Mismatch (Flow tiene una versión más alta que la que el
   timeline encontró en disco) llevan un triángulo amarillo con borde oscuro a
   la IZQUIERDA de la celda New Status, espejo del rombo. Se marca con el mismo
   dato que pone el tag (`version_mismatch` en los datos de la fila), así que
   tag y warning coinciden. El aire de la columna es el mayor de los dos.

   **Filtro de estados (v3.82).** En el header, último a la derecha (después de
   **Shot Info** y **Keep on top**, v3.83), un icono de filtro abre un popup copiado del filtro de Tasks de
   PipeSync (`ShotsFilter::setupUIFilterMenu`): los estados de task del sitio
   de Flow del contexto activo, en el orden de Flow (`get_task_status_codes`),
   cada uno con el punto del color de la celda New Status y cuántas filas del
   Pull hay en ese estado, separados en los mismos tres grupos que PipeSync
   (sin empezar / en el estudio / afuera, `_status_group`). Los íconos son los
   de PipeSync (`LGA_NKS_Shared/icons/filter.svg` y `filter_active.svg`); el
   activo (degradado) avisa que hay estados ocultos.
   - **Nada se aplica hasta Apply**, como en PipeSync: cerrar el popup sin Apply
     descarta lo tocado (el popup se arma de nuevo en cada apertura).
   - **Shift+click** en un estado lo deja solo. A diferencia de PipeSync, no hay
     Shift+click que prenda todos: Lega no lo quiere nunca.
   - **Only in review** y **Only for me** viven arriba del popup como atajos que
     pisan la lista: el primero deja los reviews por persona del contexto
     (`PERSONAL_REVIEW_CODES` ∩ estados del sitio: en studio Sebas, Charly,
     Juano, Javi y Lega; en client Review Lega y Review Prod), el segundo solo el
     review propio. Cada uno se tilda solo si la lista es exactamente la suya,
     así nunca están los dos prendidos y tocar un estado a mano apaga el que ya
     no describe lo que se ve. Destildar un atajo prende todos los estados.
     Antes "Only in review" buscaba la palabra "review" en el nombre y dejaba
     pasar Review Hold, Review Dir y Review Prod; ahora va por código.
   - Una fila con un código que el contexto no lista (data vieja o del otro
     sitio; `review_charly` y `pbshed` se traducen antes) solo se ve con todos
     los estados prendidos: no hay casilla que la prenda.
   - El checkbox del popup se toglea en todo su ancho (`_RowCheckBox.hitButton`):
     el de Qt solo acepta el click sobre el cuadrito y el texto, y la fila se
     estira hasta la cantidad.
   - Es una ventana `Qt.Popup` hija del Pull: se cierra al hacer click afuera y,
     al ser ventana "owned", queda arriba del Pull aunque éste sea topmost.

   Por qué existe el filtro: después de un Pull lo que se va a mirar son los
   shots en review; el resto de los cambios ya quedó aplicado en el timeline.
   Es solo vista, el Pull colorea y sube versiones igual. Las filas se ocultan
   con `setRowHidden`, no se borran: la navegación y la actualización tras un
   Push van por índice de fila. Una fila que un Push cambia de estado sigue
   visible hasta el próximo Apply.

   **Shot Info** (apagado por default) decide si el click en una fila abre el
   Shot Info. Antes lo decidía una lista de reviewers en el código y sólo para
   las filas del review propio; ahora cada uno lo elige.

   **Persistencia.** Shot Info y Keep on top se guardan al tocarlos en
   `%APPDATA%/LGA/HieroTools/FlowPull.ini`, sección `[FlowPullWindow]`, claves
   `shot_info` y `keep_on_top`; el filtro de estados, al apretar Apply, en
   `status_filter_studio` / `status_filter_client` (lista de códigos separada
   por comas): cada sitio de Flow tiene sus propios estados. Quien todavía no
   tiene filtro guardado arranca con lo que tenían los checkboxes viejos
   (`only_for_me` si estaba prendido y hay review propio, si no
   `only_in_review`, default prendido); esas dos claves ya no se escriben.
   Por qué: cada reviewer mira el Pull siempre igual, y volver a elegir lo mismo
   en cada Pull era el paso que sobraba. Si el usuario no se resuelve como
   reviewer, Only for me se muestra deshabilitado.

   Test: `tests/test_flow_pull_window_settings.py`. Capturas: fixtures
   `h3_flow_pull.py` y `h3b_flow_pull_only_me.py` del harness de UI.

   **De dónde sale el usuario:** de `get_normal_login()` (la cuenta de ShotSync de studio),
   igual que los botones Prev/Next Rev del ViewerTL. No del contexto activo: en
   modo client ese perfil es el de la editora, y con ese login el Pull no
   reconocía los reviews de quien está en la máquina, ni para este filtro ni para
   las filas de review propio ni para el Shot Info automático.

   Si el filtro no deja ninguna fila, un mensaje reemplaza a la tabla (con su
   propio título cuando el filtro es Only for me u Only in review) y dice cuántos
   cambios hay ocultos y que se ven abriendo el filtro.

   Dos trampas de Qt en esa ventana, las dos por tamaños mínimos: un
   `QStackedWidget` toma el mínimo de su página más grande aunque esté oculta
   (por eso el alto mínimo del mensaje se pone solo mientras se ve), y una tabla
   sin mínimo propio usa el `minimumSizeHint` del scroll area, más alto que una
   fila (por eso lleva `setMinimumHeight(1)`).

   **Columnas:** Shot, Task, v_Pub, v_NKS, descarga, Previous Status, New
   Status. Desde v3.75 no hay columna v_Status (el status de la versión en Flow
   no se usaba para decidir nada) y v_SG pasó a llamarse v_Pub y a ir antes
   que v_NKS, para leer "lo que hay en Flow / lo que tengo".

   **v_NKS es la versión DESPUÉS del Pull** (v3.76). La fila se agrega recién
   cuando terminó el escaneo de versiones (`change_to_highest_version`) o el
   reemplazo de CG: si el clip ya subió a la última que había en disco, v_NKS
   muestra esa y la fila queda neutra. Hasta v3.75 se agregaba antes del
   escaneo, con la versión vieja, y un clip ya actualizado aparecía en violeta
   pidiendo una descarga que no hacía falta. El violeta queda solo cuando el
   escaneo no encontró la versión de Flow en disco: ahí sí falta bajarla.

   **Botón de descarga por fila** (columna sin título después de v_NKS; hasta
   v3.74 era un botón **Download Clip** en el header que actuaba sobre la fila
   seleccionada). Baja de Wasabi la última versión del clip de ESA fila. La
   celda entera es el botón: no hay una caja adentro, el hover ilumina la celda
   completa. Es un cell widget, así que se come el click: no selecciona la fila
   ni navega al clip, y no hace falta seleccionar nada antes. Cuando
   v_NKS < v_Pub, la celda de v_NKS y la de descarga van en el violeta de
   acción (`Color.ACCENT`, hover `ACCENT_HOVER`): el color une "estás atrasado"
   con "esto lo arregla". Al día la celda queda neutra (hover `SURFACE_HOVER`)
   y vuelve a bajar la última. El glifo es el de EXR Publish de PipeSync,
   dibujado con `QPainterPath`.

   **Por qué el violeta lo pinta el item y no el botón:** la celda tiene un
   `QTableWidgetItem` vacío con el fondo, y encima un botón (`Style.BTN_ICON`
   sin caja) transparente salvo en el hover. Si el violeta fuera del botón, al
   seleccionar la fila v_NKS se aclararía (lo pinta el `ColorMixDelegate`) y la
   celda de descarga no, y dejarían de leerse como un bloque. En la fila
   seleccionada el texto sobre el violeta no se aclara, porque llegaría a
   blanco. La fila se captura por índice: las filas nunca se borran, los
   filtros solo las ocultan. Los tooltips de la ventana (celda de descarga y
   checkboxes) usan el tooltip propio de los packs, no el nativo: ver
   `Docu_CustomTooltip.md`. Por qué existe la descarga: el Pull sube los clips a la
   versión de Flow, que muchas veces todavía no está en disco y queda offline;
   antes había que buscar ese clip en el timeline, seleccionarlo e ir al panel
   Flow S3. Hace lo mismo que el click en **Download Clip** de ese panel
   (`--download-latest` / `--download-latest-file` con `--notify-completion`, y
   el watcher lo reconecta al terminar): reusa
   `LGA_NKS_FileManagerS3_DownloadClip.main(download_latest=True, clips=[clip])`,
   que acepta clips explícitos en vez de leer la selección del timeline. El clip
   se vuelve a buscar en la secuencia con `_find_clip_for_navigation`, como al
   navegar, porque la fila se armó antes de que el Pull lo cambiara de versión.
   **Markers de keyshot:** al terminar cada Pull se borran los markers rojos de la
   secuencia (salvo los de Shot Marks) y se pone uno por shot keyshot de PipeSync
   en el centro de su clip de task. Detalle: [Docu_Keyshot_Markers.md](Docu_Keyshot_Markers.md).
2. **Shot Info** — muestra datos del shot y comentarios/versiones de la task; shortcut `Shift+T`.
3. **Review Pic** — captura el viewer con número de frame y la abre en FrameRev para anotarla; Save en FrameRev deja la anotación en ese mismo JPG, que Push Status sube con la nota (ver `Docu_FrameRev.md`).

## Botones de estado

Se construyen desde `LGA_NKS_Flow_Status_Config.PUSH_BUTTONS` y conservan el
orden real de `sg_status_list`. No se mantiene una segunda lista en el panel.

- **Studio y Client:** cada contexto expone únicamente sus estados válidos de
  review y entrega, en el orden definido por Flow. La lista vigente se obtiene
  desde la configuración compartida; no se duplican nombres personales aquí.

**Rev Dir, Ctrl+Alt+Click** (solo studio, un clip): escribe la Submission Note del
slate de entrega. Abre el diálogo de notas con los selectores Submitting For y
Media Color, precargados con lo que ya tiene la Version exacta del clip, y guarda
los tres campos en esa Version en vez de crear una Note (los artistas no la
reciben). Si la task ya está en la cola de entrega ofrece guardar solo la nota.
Detalle: [Docu_Slate_MXF.md](Docu_Slate_MXF.md).

**Gestos de los botones de estado** (el tooltip de cada botón los nombra en una línea
corta cada uno; el detalle es este):

- **Click:** pasa la task a ese estado en Flow y pinta el clip (selección o clip
  del playhead). Si el estado pide nota (`is_note_capable()`), la nota va a la
  Version de Flow del clip. Rev Dir y Corrections además borran los tags del clip.
- **Shift+Click** (solo estados con nota, un clip): igual, pero abre un selector
  para elegir a qué Version de Flow va la nota. En los estados sin nota hace lo
  mismo que el Click y el tooltip no lo anuncia.
- **Ctrl+Alt+Click** (solo Rev Dir, solo studio): la Submission Note de arriba.
  El tooltip lo muestra solo en studio, que es donde funciona.

Los textos salen de `PUSH_TOOLTIPS` y `status_button_tooltip()` en
`LGA_NKS_Flow_Panel.py` (la línea de Ctrl+Alt+Click, de `TOOLTIPS` en
`LGA_NKS_Slate_Config.py`), aparte de los widgets para la futura versión bilingüe.
`tests/test_flow_panel_tooltips.py` verifica que cada botón de los dos contextos
anuncie sus gestos.

El cambio de contexto reconstruye la lista en caliente. Los colores visibles son
los colores de estado de Flow con un techo de luminancia para conservar el texto
legible; el color aplicado al clip sigue siendo el valor real sin esa corrección.

## Responsabilidades

- **Pull Status** lee Flow/PipeSync y actualiza el timeline.
- **Shot Info** es observación: consulta y presenta historial, notas y versiones.
- **Review Pic** crea material auxiliar para comunicar feedback.
- **Botones de estado** realizan Push Status; el Shift+Click elige la Version de
  Flow de la nota (ver "Gestos de los botones de estado").

El panel no crea shots, no administra vendor groups y no lanza operaciones S3.
Esas responsabilidades pertenecen a Shots | S3 y Assignee.

## Referencias técnicas

- `LGA_HieroTools/LGA_NKS_Flow_Panel.py`
  - `ColorChangeWidget.__init__()` fija `Rev Status` como título visible sin cambiar el `objectName`.
  - `build_buttons(mode)` arma los tres botones fijos y agrega los estados del contexto.
  - `on_context_changed(mode)` reconstruye el panel al alternar Studio/Client.
  - `run_FPT_pull_with_deselect()` y `run_FPT_pull()` ejecutan los dos alcances de Pull.
  - `handle_color_button_click()` y `handle_color_button_shift_click()` enrutan Push Status.
  - `set_push_waiting()` apaga los botones de estado mientras Push espera su chequeo.
  - `push_and_clear_tags()`: Clear Tag corre al terminar el Push, con los clips del click que sigan en ese timeline. Si Nuke Studio o el proyecto se cierran, no.
- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_Flow_Status_Config.py`
  - `PUSH_BUTTONS` y `get_push_buttons(mode)` son la fuente única de labels, códigos, colores y orden.
  - `get_task_status_codes(mode)` da los estados del popup de filtro del Pull; `PERSONAL_REVIEW_CODES`, los de "Only in review".
- `LGA_HieroTools/LGA_NKS_Flow_Rev_Panel_py/LGA_NKS_Flow_Pull.py`
  - `FPT_Hiero()` y `ShotGridManager` resuelven consulta, comparación y aplicación al timeline.
  - `pintar_markers_keyshot()` reconstruye los markers de keyshot al final de cada Pull.
  - `tag_shot_folder()`, `flush_xyplorer_tags()` y `_send_xyplorer_tags()`: los tags de XYplorer en lote, en un hilo aparte.
  - `GUI_Table.snap_to_right()` y `_host_screen_geometry()`: la ventana contra el borde derecho de la pantalla de NKS.
  - `GUI_Table.is_keyshot_file()` / `_row_is_keyshot()` y `ColorMixDelegate.paint_keyshot_diamond()`: el rombo de keyshot en New Status.
  - `GUI_Table._row_is_version_mismatch()` y `ColorMixDelegate.paint_warning()`: el warning de versión sin bajar en New Status.
  - `HieroOperations._sync_mismatch_tags()`: deja cada clip con el tag Version Mismatch o sin tags, tocando solo los que cambian.
  - `GUI_Table.open_status_filter()` abre `StatusFilterPopup`; `_on_status_filter_applied()` guarda y refiltra; `apply_review_filter()` oculta filas con `_row_passes_filter()`; `_load_status_filter()` lee el INI o migra los checkboxes viejos.
  - `StatusFilterPopup` (con `_ShiftSoloFilter` y `_RowCheckBox`): el popup, los atajos `_apply_preset()` / `_sync_presets()` y `solo_status()`.
  - `_load_window_text()` / `_save_window_text()` y `_load_window_setting()` / `_save_window_setting()`: persistencia en `FlowPull.ini`.
- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_KeyshotMarkers.py`
  - `rebuild_keyshot_markers()` lee `pipesync_stats.db`, borra los markers rojos y repinta.
- `LGA_HieroTools/LGA_NKS_Flow_Rev_Panel_py/LGA_NKS_Flow_Push.py`
  - `push_from_selected_clips()` lee del timeline los clips, en el click, y lanza el chequeo previo.
  - `PushPreflight` corre `validate_push_preflight()` en otro hilo y sigue con Nuke Studio libre; a los 30 s
    ocupado, cancela y avisa. Si el chequeo no contesta en `CHECK_LIMIT_SEC`, también, y lo que llegue se descarta.
  - `_when_free()` y `CloseWatch`: seguir sin un cartel, un menú, un arrastre o un cierre en el medio.
  - `_push_checked_clips()` sigue cuando contestó: diálogo de nota y Workers. No lee el timeline.
  - `PushCheck.blocker()` corre en el Worker antes de escribir: contexto y sesión siguen siendo los del chequeo.
    Si no se puede repetir, con Shift+Click y Submission Note no escribe.
    `clips_text()` nombra los que salieron y los que no.
- `LGA_HieroTools/LGA_NKS_Flow_Rev_Panel_py/LGA_NKS_Flow_Shot_info.py`
  - `main()` resuelve el clip y abre `GUIWindow`; `ShotGridManager` consulta la información.
- `LGA_HieroTools/LGA_NKS_Flow_Rev_Panel_py/LGA_NKS_ReviewPic.py`
  - `main()` captura el viewer, guarda el JPG en `ReviewPic_Cache` y lo abre en FrameRev.
- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_FrameRev.py`
  - `find_framerev()` ubica FrameRev por el registro de apps LGA; `edit_image()` lo lanza con `--edit-image`.
