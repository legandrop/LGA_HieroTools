> **Regla de documentacion**: este archivo describe el estado actual del codigo. No es un historial de cambios, changelog ni bitacora temporal.
> **Regla de documentacion**: este archivo debe incluir una seccion de referencias tecnicas con rutas completas a los archivos mas importantes relacionados, y para cada archivo nombrar las funciones, clases o metodos clave vinculados a este tema.

# Panel de Proyectos LGA - Documentacion

## Concepto rapido

- El switch conserva una sola pestaña de Media Spreadsheet para la secuencia activa.
  Antes de reconstruir el timeline cierra los spreadsheets anteriores; al final
  aplica el orden Status, Clip Media, Clip, Color, Shot Name, los anchos medidos,
  el autoajuste de nombres, el ocultamiento y el orden de filas por Clip.
  El módulo compartido es `C:\Users\leg4-pc\.nuke\Python\Startup\LGA_HieroTools\LGA_NKS_Shared\LGA_NKS_MediaSpreadsheetColumns.py`:
  `close_for_refresh()`, `refresh()`, `apply()` y `tab_count()`.
  Detalle de la API y de las pruebas en `Docu_Media_Spreadsheet.md`.
- Panel `com.lega.ProjectsPanel` para Hiero/Nuke Studio que escanea `T:\` (`VFX-*/*_SUP`), detecta la ultima version `.hrox` de cada proyecto, y permite abrir proyectos y sus secuencias.
- Barra lateral derecha, en orden: `Refresh` reescanea en background; `Reload Panel` ejecuta el smart reload del dock y de sus ventanas privadas, incluido el preview de Drop media; `Settings` abre la configuracion. Debajo de un separador, `Organize Project` y `Clean Project` actuan sobre el proyecto completo con botones de icono y tooltip.
- Click en proyecto lo abre; click en secuencia la abre en timeline (cross-project) preservando ajustes de viewer, dejando apagado el Frame Number del ViewerTL y, en los proyectos que la tienen asignada, prendiendo su mascara de viewer.
- Boton `Update`: aparece al lado de proyectos abiertos cuando existe version mas nueva en disco y permite actualizar automaticamente. Cierra la version abierta con `close_project()`, que pregunta si hay cambios sin guardar; si se cancela o no se pudo guardar, no abre nada.

## Archivos clave
- `LGA_NKS_Projects_Panel.py` - Panel definitivo. Clase `ProjectsPanel`. Se auto-registra en `hiero.ui.windowManager()` (`AUTO_CREATE_PANEL`).
- `LGA_NKS_Projects_Panel_py/LGA_NKS_ProjectItem.py` - Clase `ProjectItem` para widgets de proyecto y secuencias. Gestiona el boton `Update`.
- `LGA_NKS_Projects_Panel_py/LGA_NKS_Workers.py` - Clases `WorkerSignals`, `ScanWorker` para operaciones en background.
- `LGA_NKS_Projects_Panel_py/LGA_NKS_UIManager.py` - Clase `UIManager` para configuracion y gestion de interfaz.
- `LGA_NKS_Projects_Panel_py/LGA_NKS_ScanManager.py` - Clase `ScanManager` para gestion de operaciones de escaneo.
- `LGA_NKS_Projects_Panel_py/LGA_NKS_ProjectHandler.py` - Clase `ProjectHandler` para manejo de proyectos y apertura. `on_update_project_click()` actualiza proyectos.
- `LGA_NKS_Projects_Panel_py/LGA_Projects_Panel_ScanProjects.py` - `scan_projects_on_disk()`, `obtener_clave_proyecto()`, `_clave_agrupacion_proyecto()`, `_agrupar_hrox_por_proyecto()`, `_elegir_version_mas_alta()`, `is_path_under_root()`, `get_open_projects_info(base_path)`, `is_project_open()`, `get_project_sequences()`, `get_projects_with_newer_versions()`.
- `LGA_NKS_Projects_Panel_py/LGA_Projects_Panel_SwitchSequence.py` - `switch_to_sequence_hybrid()` (V3 hibrida: preserva gain/gamma/saturation/playhead, optimiza UI, hace pre-cleanup del timeline nuevo, apaga `Frame_Only`, funciona cross-project y registra diagnostico post-event-loop de viewers/timelines). **Cierra el viewer+timeline viejos ANTES de abrir la secuencia nueva** (`CLOSE_BEFORE_OPEN`): al reves, la destruccion compite con el IO de la media recien abierta y el switch tarda entre 4 y 15 segundos en vez de menos de uno. Por eso el playhead se captura y restaura a mano, con `_get_current_playhead()` / `_restore_playhead()`. Detalle en `LGA_Projects_Panel_SwitchSequence_README.md`. `disable_frame_number_on_active_sequence()` desactiva el Frame Number del ViewerTL sin crearlo ni reposicionarlo.
- `LGA_NKS_Projects_Panel_py/LGA_NKS_ProjectsPanel_Logging.py` - Helper compartido de logging para todo el flujo del panel.
- `LGA_NKS_Projects_Panel_py/LGA_NKS_ProjectMediaPreview.py` - Clase `ProjectMediaPreviewDialog` y `_TimelineCell`: selector de track en la propia tabla y estrategia de inserción con tres botones, sobre un eje temporal continuo con color real de BinItem, playhead visible y proyección roja de la media nueva, sin mutar el timeline.
- `LGA_NKS_Shared/LGA_NKS_Timeline_PreCleanup.py` - `main()`, `remove_nukevfx_tracks()`, `extend_burnin_to_last_visible()`. Limpieza compartida de timeline para ViewerTL y Projects Panel.
- `LGA_NKS_Shared/LGA_NKS_ScrollTo_TopTrack.py` - `main()`, `obtener_limites_scrollbar()`, `scroll_to_position()`. Scroll vertical al top track, integrado al log del panel cuando se usa desde Projects Panel. Busca primero el scrollbar por contenedor (`qt_scrollarea_vcontainer`) validando su rango negativo; el camino por indices de Nuke 15 queda de respaldo porque puede devolver otro `QScrollBar` sin tirar error.
- `LGA_NKS_Projects_Panel_py/LGA_NKS_Projects_Panel_Smart_Reload.py` - `main()` recarga y redockea el panel, y reimporta sus módulos privados antes de crear el dock para que las ventanas auxiliares —incluido `ProjectMediaPreviewDialog`— no conserven clases viejas.
- `LGA_NKS_Projects_Panel_py/LGA_NKS_OrganizeProject.py` - `OrganizeProject.organize_project()` y `main()` reorganizan los clips en bins derivados de la ruta de media.
- `LGA_NKS_Projects_Panel_py/LGA_NKS_CleanProject.py` - `cleanAllUnusedClips()`, `cleanOfflineVersions()` y `main()` limpian BinItems sin uso y versiones offline.
- `LGA_NKS_Projects_Panel.ini` - Configuracion. Solo queda `[General] AutoRefreshInterval` para los re-escaneos periodicos; la seccion `[Colors]` se elimino.
- `LGA_NKS_Shared/LGA_NKS_Project_Colors_Config.py` - `load_project_colors()`, `find_project_color()`, `get_project_colors_db_path()`. Lee los colores de proyecto de la `pipesync_stats.db` del contexto activo.
- `LGA_NKS_Shared/LGA_QtAdapter_HieroTools.py` - Adapter Qt obligatorio.

## Flujo y funcionalidades
- Escaneo automatico al abrir y en cada Refresh (`QRunnable` + `QThreadPool`, no bloquea UI).
- En el mismo momento se pone al dia la base local de ShotSync, si paso su limite (`_scan()` -> `LGA_NKS_LocalSync.request_update()`, en otro hilo). Mientras dura, el renglon de abajo dice `Updating ShotSync...`. Si se esta leyendo una base que no esta al dia, sale un aviso arriba de la lista (`UIManager._build_data_notice()`); en client, sólo si algún proyecto de la lista depende de ShotSync. Ver [Docu_Base_Local_al_Dia.md](Docu_Base_Local_al_Dia.md).
- Nuke 16: se usa `QTimer.singleShot(500ms)` para esperar que Qt este completamente inicializado antes de ejecutar threads.
- Proyectos: se listan alfabeticamente con version mas alta. Click abre con `hiero.core.openProject()`.
- Nombre visible: `obtener_nombre_display_proyecto()` saca el bloque `_SUP` y la version, pero conserva lo que venga despues (`PROJA_SUP` -> `PROJA`, `PROJA_SUP_Previa` -> `PROJA_Previa`). No cortar en `_SUP` con `split()`: se come el sufijo y dos proyectos distintos se ven iguales.
- Una carpeta `*_SUP` puede tener mas de un proyecto (por ejemplo `PROJB_SUP_v040.hrox` y `PROJB_Breakdown_v004.hrox`): los `.hrox` se agrupan por nombre base ignorando version y sufijos (`_Mac`), y cada grupo entra a la lista como un proyecto propio con su version mas alta.
- Colores: cada item lleva `project_key`, el proyecto de trabajo tomado de la carpeta `VFX-<proyecto>` de la ruta, asi que todos los `.hrox` de una misma carpeta VFX comparten color aunque tengan nombres base distintos.
- El color de cada proyecto sale de PipeSync, no de este repo. La fuente de verdad es Flow (`Project.sg_pipesync_project_settings_json`, campo `project_color`) y PipeSync lo cachea en la tabla `project_settings_cache` de `pipesync_stats.db`; los nombres salen de la tabla `projects`. Se lee la DB del contexto activo (`cache/` en studio, `cacheClient/` en client), read-only. En client, cada proyecto sale de la DB de la app que lo tiene (`Docu_Backend_por_Proyecto.md`).
- Los colores se leen cada vez que se muestra la lista, no al crear el panel. En studio la ruta de la base la dice ShotSync, y la primera respuesta tarda cerca de un segundo: la espera `ScanWorker` en su hilo (`_wait_for_session()`), no la interfaz.
- Si PipeSync no sincronizo ese contexto, o el proyecto no figura en la DB, el item usa el color por defecto `#cccccc`. No hay fallback local: los colores se editan en PipeSync > Project Settings para que sean iguales en todas las maquinas.
- El color de Flow se elige como color IDENTITARIO del proyecto, no como color de texto, asi que los oscuros no se leen contra el panel. Antes de pintarlos, `ensure_min_luminance()` (en `LGA_NKS_Shared/LGA_NKS_StyleUtils.py`) les aplica un piso de luminancia de `MIN_TEXT_LUMINANCE = 150` (Rec. 709, escala 0-255). La funcion es compartida porque el Assignee Panel y el Rev Status Panel usan la inversa, `ensure_max_luminance()`: ahi el color va de FONDO con texto claro encima, asi que lo que molesta son los colores demasiado brillantes. El aclarado va en dos etapas para no lavar el color: primero sube el brillo al maximo manteniendo tono y saturacion, y solo si no alcanza mezcla hacia blanco lo justo y necesario. Los grises van directo al gris del piso, porque escalarles el brillo los mandaria a blanco puro. Esto es solo presentacion: no toca ni Flow ni la DB, y la lista read-only del panel de settings sigue mostrando el hex original.
- Update automatico: proyectos abiertos muestran boton `Update` cuando existe version mas nueva en disco. La version mas alta se busca SOLO entre archivos del mismo proyecto: `encontrar_version_mas_alta()` filtra por `obtener_clave_proyecto_archivo()`, la misma clave con la que agrupa el escaneo. No usar globs por prefijo aca — `PROJB*` tambien matchea `PROJB_BREAKDOWN_*` y termina ofreciendo la version de otro proyecto.
- Proyectos abiertos: solo se listan los que cuelgan del root del contexto activo (`T:\` en studio, `N:\` en client). Un proyecto abierto desde el otro contexto queda fuera de la lista, del chequeo de versiones nuevas y del match de "ya esta abierto". El filtro lo hace `is_path_under_root()` comparando por componentes, no por prefijo de texto.
- Post-apertura de proyecto (`after_project_open()`): al abrir un proyecto con un click o con `Update`, el panel lo deja como si se hubiera llegado con el switch. `openProject()` sola deja el timeline que el `.hrox` tenia activo, sin top track ni LUT, y el timeline y el viewer del proyecto anterior quedan ocultos pero vivos.
  - Medido con `+Building_Blocks/explore_project_open_timelines.py`: `kAfterProjectLoad` llega sin timeline nuevo; Hiero abre UNO solo ~0.16s despues y no cambia mas. Por eso se espera a que la secuencia activa sea del proyecto nuevo y se mantenga 150 ms (poll de 50 ms, tope 3 s). Limpiar antes haria reaparecer el timeline de Hiero encima.
  - Destino: el ultimo timeline usado en ese proyecto, si existe en la version abierta; si no, el que abrio Hiero; si no, la primera secuencia. Se corre `switch_to_sequence_hybrid(..., force_cleanup=True)`, que no corta con "Ya activa".
  - Si el proyecto no tiene ningun timeline (`project.sequences()` vacio: por ejemplo una version guardada con solo clips en bins), no hay switch y sale un cartel `Open project`. Antes solo quedaba en el log y el click parecia no hacer nada, porque el proyecto abria sin nada que mostrar. El cartel se difiere con `QTimer.singleShot(0)` para que salga con el repintado ya reactivado y no frene el `on_done`.
  - El ultimo timeline se anota en cada switch exitoso en `logs/ProjectsPanel_LastTimelines.json`, que sobrevive a reabrir NKS. Clave: carpeta del `.hrox` + nombre base sin version, asi que todas las versiones comparten memoria y studio/client quedan separados. Va en `logs/` porque guarda nombres reales de proyectos.
  - `File > Open` no dispara nada: solo el panel.
  - `after_project_open(project, on_done=None)`: `on_done` se llama sin argumentos cuando la post-apertura termino, con o sin switch y ya con el repintado reactivado. Lo usa `LGA_NKS_ShotNavigation` para navegar a un shot recien cuando el proyecto que abrio quedo listo (ver `Docu_RemoteNav.md`).
  - El click congela el repintado de la ventana principal ANTES de `openProject()` (`begin_project_open()`, flag `FREEZE_DURING_PROJECT_OPEN`) y lo levanta al final de la post-apertura, tambien si falla o si el proyecto no tiene secuencias. Sin eso se veia el timeline que abre Hiero y los restos del proyecto anterior.
  - Si el destino es el timeline que Hiero ya dejo activo, el switch lo REUSA: no lo cierra ni lo reabre, solo corre la limpieza. Cerrar y reabrir el mismo timeline costaba ~1s y un parpadeo.
- Colapsar y cerrar proyectos abiertos:
  - Click en el nombre o en el triangulo de un proyecto ABIERTO lo colapsa o expande (solo el panel, no toca Hiero); en uno cerrado lo abre. Antes el click en un abierto volvia a llamar a `openProject`. Lo colapsado vive en `collapsed_projects` del panel y sobrevive al rearmado de la lista, no a reabrir NKS.
  - El triangulo se DIBUJA (`_triangle_pixmap`, cuadrado de `TRIANGLE_SIZE` px): como caracteres de texto, la fuente dibujaba el que apunta a la derecha mucho mas chico que el que apunta hacia abajo. Nombre y triangulo comparten el hover (`ProjectItem.eventFilter`), porque hacen lo mismo.
  - La x de cerrar aparece solo con el mouse sobre la fila de un proyecto abierto, pegada al nombre, y reserva su lugar oculta para que la fila no salte. Usa `Style.BTN_CLOSE` con la cruz dibujada en `Color.TEXT` (12 px, `CLOSE_ICON_SIZE`) y caja de 16 px, para que el rojo del hover no sea enorme. A 10 px la cruz quedaba chica al lado de los iconos de save y upload.
  - `project.close()` desde Python NO pregunta ni guarda: descarta los cambios en silencio (medido con `+Building_Blocks/explore_project_close.py`). Por eso `close_project()` consulta `modifiedSinceLastSave()` y pregunta Cancel / Don't save / Save (`ask_save_discard_cancel` del helper de carteles); si esa llamada falla, pregunta igual. Si era el proyecto del timeline activo y no hay otro proyecto abierto al que cambiar (`_has_other_open_project_target()`), `_cleanup_project_ui_before_close()` marca con `deleteLater()` los `TimelineEditor`, `Foundry::Storm::UI::Viewer` y `SpreadsheetView` activos (seguido de `DeferredDelete`) antes de `project.close()` para que no retengan miles de `TrackItem`s ni secuencias en memoria sin crashear NKS. Si hay otro proyecto abierto en el panel, va a su ultimo timeline.
  - El panel escucha `kAfterProjectClose` y se refresca aunque el cierre venga de `File > Close`. El handler se registra una vez por proceso y se guarda en `hiero.core`, para desregistrarlo en cada reimport y no acumular handlers de paneles destruidos.
  - `project.save()` puede fallar sin excepción: con el `.hrox` en sólo lectura, Nuke muestra su cartel y sigue (medido en 17.0v4). Por eso Save, acá y en Upload, pasa por `save_project()` de `LGA_NKS_ProjectRowActions.py`: da por guardado sólo si `modifiedSinceLastSave()` queda en `False` **y** el archivo cambió (fecha, tamaño o contenido). Si no, no cierra ni sube nada. Un proyecto que nunca se guardó no se cierra con Save.
- Save incremental y Upload to Wasabi (iconos de la fila, antes de la x):
  - Por que existen: guardar una version nueva y subirla a Wasabi eran dos viajes (File > Save As con el numero a mano, y despues FileManager S3 navegando hasta la carpeta SUP). Ahora son dos clicks sobre la fila del proyecto abierto. Diseño elegido en `+Building_Blocks/Mockups/ProjectsPanel_RowIcons_Mockup.html` (opciones S1 y U1); captura de referencia con el fixture `UI_Capture/fixtures/h10_projects_panel_row_actions.py`.
  - Los iconos los dibuja `RowIconButton` (`LGA_NKS_ProjectItem.py`) con `QPainter` y tokens de `Color`: no hay hoja de estilo para un boton plano con hover gris (`BTN_ICON` trae caja y borde; `BTN_CLOSE` pinta de rojo), y el de upload tiene que mostrar spinner, check y error. Glifo de 16 px en caja de 18 px (a 12 px quedaban chicos al lado del nombre de 13 px), 2 px de aire entre icono e icono (`ACTION_SPACING`) y el mismo trazo de 1.6 px que la x. La nube se dibuja mas alta que en el mockup (llena casi toda la caja): con la proporcion original quedaba chata y se veia mas chica que el disquete. Los tooltips son los propios del pack (`set_custom_tooltip()`).
  - La logica sin host vive en `LGA_NKS_ProjectRowActions.py` (tests en `tests/test_projects_panel_row_actions.py`): `plan_incremental_save()` toma el ULTIMO `_v###` del nombre, conserva el padding y cuenta solo los archivos del mismo prefijo y sufijo (ignora `.autosave` y otros grupos como `_Previa`).
  - `save_incremental()` guarda con `project.saveAs(ruta)` sin flags, como File > Save As: el proyecto queda apuntando al archivo nuevo. Si en disco ya hay una version MAYOR a la abierta (la v+1 u otra suelta), pregunta si guardar como la mas alta +1; nunca pisa. Foundry anota en `hiero/syncreview/projectsync.py` que `saveAs` con `kProjectSaveDontChangeProjectPath` deja `project.path()` VACIO; por eso se loguea lo pedido contra lo que quedo y, si el path no coincide, se corrige con `setPath()`.
  - `upload_project()` NO sube por su cuenta: lanza FileManager S3 con `--upload-file <hrox> --notify-completion <logs/upload_project_done>`, que usa el mismo motor, credenciales y dialogo de conflicto que el resto de las subidas. `--upload` (carpetas) no sirve: la carpeta SUP tiene cientos de versiones, autosaves y `+OLD`. Si el proyecto tiene cambios sin guardar pregunta Save and upload / Upload saved file / Cancel.
  - Al terminar, FileManager S3 escribe `<task_id>.json` en esa carpeta (`success`, `items[].path`, `error_code`, `error_message`). Un `QTimer` del panel (`UPLOAD_POLL_MS`, corre solo con subidas pendientes) lo empareja por ruta normalizada y lo borra. La carpeta es PROPIA y no la del Download Clip: su watcher borra todo marcador que no reconoce. `error_code` `cancelled` (el archivo ya estaba en Wasabi y en el dialogo de conflicto se eligio Skip existing o Escape) vuelve el icono a reposo; otro error queda en rojo con el motivo en el tooltip hasta el proximo click. Sin marcador en `UPLOAD_TIMEOUT_SECONDS` (FileManager S3 cerrado o una version sin `--upload-file`), la fila vuelve a reposo.
  - El estado de cada subida vive en el panel (`_uploads`, por `nombre_base`) y no en la fila, porque la lista se rearma mientras sube.
- Menu del proyecto (clic derecho sobre el nombre o el triangulo, abierto o cerrado):
  - `Reveal in Explorer` (`Reveal in Finder` en macOS): `reveal_project_folder()` abre la CARPETA del `.hrox` con el explorador default (`os.startfile`, `open`, `xdg-open`). La carpeta y no el archivo: `os.startfile` sobre el `.hrox` abriria NKS.
  - `Convert to Nuke 16...`: `open_project_conversion()`, el mismo dialogo del drop de un `.hrox` (ver `Docu_Project_Downgrade.md`), sobre la version de la fila. Existe porque muchas veces la ultima version subida ya esta guardada en NKS 17 y arrastrarla desde el explorador era un viaje de mas. Convierte el archivo en DISCO: si el proyecto esta abierto con cambios sin guardar, esos cambios no entran.
  - Solo el boton izquierdo abre o colapsa (`ProjectHandler`, `mousePressEvent` filtrado por boton): antes el derecho tambien colapsaba. El nombre ya no es texto seleccionable (`NoTextInteraction`): con `TextSelectableByMouse` el clic derecho abria el menu propio de `QLabel` (Copy / Select All).
  - Captura de referencia: `+Building_Blocks/UI_Capture/fixtures/h10c_projects_panel_context_menus.py` (los dos menus y el dialogo en los dos modos de Naming).
- Secuencias: solo de proyectos abiertos. Click izquierdo llama `switch_to_sequence_hybrid()` y usa `hiero.ui.openInTimeline()` con el objeto `Sequence`. El click derecho NO hace el switch: abre el menu contextual.
- Renombrar y duplicar timelines (clic derecho sobre la fila > `Rename Timeline...` / `Duplicate Timeline...`):
  - Por que existen: habia que ir al bin, encontrar el timeline entre los clips y hacerlo ahi, y el duplicado de Hiero pierde cosas sin avisar.
  - El menu lo arma `ProjectItem.build_sequence_menu()`: cada accion lleva en `data()` el metodo del panel que llama. No tiene tooltips, porque cada opcion ya dice lo que hace.
  - `ask_timeline_name()` (`LGA_NKS_TimelineName_Dialog`) pide el nombre, con el propuesto ya seleccionado. Un nombre vacio o repetido en el proyecto se avisa en el momento y apaga el boton (`timeline_name_error()`): el panel, el switch y la memoria de vista distinguen los timelines SOLO por nombre. La copia propone `101_copy`, `101_copy2`... (`suggest_copy_name()`).
  - **Se renombra el `BinItem`, no la secuencia.** `bin_item.setName()` cambia los dos nombres, la pestaña y el visor, abierto o cerrado, en un solo undo. `Sequence.setName()` deja el nombre viejo en el bin.
  - **`Sequence.copy()` no es una copia completa** (igual `BinItem.copy()`). Conserva tracks, clips, versiones elegidas, retimes, transiciones, tags, In/Out y links entre clips, y la copia usa los mismos clips del bin. Pierde el link de cada efecto con su clip y, en NKS 17, todas las anotaciones. `finish_sequence_copy()` (`LGA_NKS_TrackStack`) repone las dos cosas ANTES de sumar la copia al bin: si algo falla, el proyecto queda como estaba.
  - Los efectos de la copia salen renumerados (`Frame_Only` -> `Frame_Only1`) y asi quedan: `setName()` no hace nada sobre los sueltos, y las tools que los buscan miran como empieza el nombre.
  - La copia queda en el mismo bin y el timeline abierto no cambia. `timeline_memory.carry_over()` lleva la vista guardada al nombre nuevo, y en un rename tambien el ultimo timeline del proyecto y del contexto. La entrada vieja se conserva: las versiones anteriores del `.hrox` siguen teniendo ese nombre.
  - **Ctrl+Z con la copia abierta deja un timeline "zombi":** sigue en pantalla pero `seq.project()` da `None`, y `hiero.ui.getTimelineEditor()` sobre el cierra NKS 16 y 17. Pasa igual con cualquier timeline nuevo. `capture_active()` y `_get_current_timeline_object_name()` lo saltean, asi que elegir otro timeline en el panel funciona y cierra la pestaña vieja. El resto de las tools del pack NO tiene esa guarda.
  - Medido con `+Building_Blocks/explore_duplicate_rename_timeline.py` en NKS 16.0v4 y 17.0v4: `run()` la API, `run_panel()` el menu y el dialogo reales.
- Borrar timeline (clic derecho sobre la fila > `Delete Timeline`):
  - Por que existe: borrar un timeline obligaba a ir al bin, encontrarlo entre los clips y borrarlo ahi; desde la lista del panel ya se ve cual es.
  - `ProjectItem._show_sequence_menu()` arma el menu con `_context_menu()`, que le pone `Style.MENU` y `apply_ui_font()`. Antes iba sin hoja y heredaba la del label (`color: <color del proyecto>`): el menu salia con el color del proyecto. La hoja propia de un widget le gana a la heredada sin importar la especificidad, asi que alcanza con ponersela al menu. La accion se difiere con `QTimer.singleShot(0)`: el borrado rearma la lista y destruye el label que todavia esta despachando el evento.
  - `ProjectsPanel.delete_sequence()` pregunta siempre (`ask_question`, Delete / Cancel) y borra el `BinItem` (`sequence.binItem()`, con respaldo recorriendo el bin) dentro de `beginUndo/endUndo`: medido que `project.undo()` lo devuelve y `redo()` lo vuelve a sacar.
  - **Borrar un timeline ABIERTO tira NKS 16** (access violation apenas se procesan eventos despues del `removeItem`; medido con `+Building_Blocks/explore_delete_timeline.py` en una instancia aparte). Por eso, antes de borrar, se cierra su tab con el switch, que cierra todos los timelines y visores menos el destino (`CLOSE_ALL_TIMELINES`): si es el activo se va al ultimo timeline usado del proyecto, a otro del proyecto o al de otro proyecto abierto; si esta en una tab de fondo se re-switchea al activo. Si igual sigue abierto (el unico timeline del unico proyecto abierto), avisa y no borra.
  - "Abierto" se detecta por titulo de widget (`TimelineEditor` o visor con el nombre de la secuencia). `hiero.ui.getTimelineEditor(seq)` NO sirve para esto: medido, devuelve el editor activo para cualquier secuencia, aunque no este abierta.
- Memoria de vista por timeline (`LGA_NKS_TimelineMemory`): antes de destruir el timeline viejo, el switch guarda su zoom (el slider del contenedor horizontal del TimelineView), el scroll horizontal y el playhead. El scroll vertical NO se guarda: todo switch termina en el top track. Al volver a esa secuencia la vista se aplica apenas se abre y se achica el panel izquierdo (`APPLY_MEMORY_EARLY`), sin heredar el playhead anterior si la vista trae uno valido, y despues se scrollea al top track; el zoom se reintenta procesando eventos hasta que el slider acepta el valor (recien abierto, su rango todavia recorta). Hay un segundo intento a los 150 ms que normalmente no mueve nada.
- Durante el switch la ventana principal no repinta (`FREEZE_UI_DURING_SWITCH`, con `timeline_change()` de `LGA_NKS_TimelineChange`, que la reactiva siempre; si un cambio corre adentro de otro, la reactiva el de afuera): el usuario ve solo el estado final. Los snapshots de widgets y la espera de limpieza son diagnosticos y quedan apagados (`SWITCH_DIAGNOSTIC_LOG_WIDGETS`, `SWITCH_DIAGNOSTIC_CLEANUP_WAIT`). Gain/gamma/saturation no se guardan: siguen pasando de un timeline al siguiente.
  - La vista es PERSISTENTE (`logs/ProjectsPanel_TimelineViews.json`, sobrevive a reabrir NKS) y la clave es carpeta del `.hrox` + nombre del proyecto SIN version + secuencia: el `101` de todas las versiones de un proyecto comparte la vista, y studio/client quedan separados porque viven en roots distintos. Antes de escribir se relee el archivo, asi dos NKS abiertos no se pisan las vistas. Un playhead invalido (un viewer vacio da -2**63) no se guarda, no pisa al bueno que hubiera y, si ya estaba en el archivo, vale como no guardado: el zoom y el scroll se aplican igual, el cuadro se hereda del timeline anterior y el archivo queda sano en el proximo guardado (`valid_frame()`).
  - Solo el ultimo timeline de cada contexto (toggle Studio/Client) dura la sesion: `logs/ProjectsPanel_TimelineMemory_<PID>.json`. Los tres JSON van en `logs/` porque guardan nombres reales de proyectos y esa carpeta no se versiona. Un timeline se recuerda para un contexto solo si su `.hrox` cuelga de la raiz de ese contexto: al pasar a client sin nada de client abierto, el de studio queda en pantalla pero no pasa a ser "el de client".
  - Log propio: `logs/DebugPy_TimelineMemory.log`. A diferencia del log del panel, NO se reinicia en cada switch: conserva toda la sesion, con lineas `GUARDADO` (vista al salir de cada timeline), `Controles` (widgets encontrados, vivos y muertos) y `RESTAURADO` (valor pedido contra valor que quedo, en el intento principal y en el reintento).
  - Cada dato se lee y aplica por separado y los wrappers muertos de PySide se descartan con `is_widget_alive()`: un `QSlider` destruido no puede volver a cortar el guardado del playhead.
- En el cambio de secuencia se ejecuta un pre-cleanup sobre el timeline nuevo antes de los ajustes finales de UI: elimina tracks NukeVFX y extiende BurnIn hasta el ultimo clip visible.
- Al final de cada cambio de secuencia, `disable_frame_number_on_active_sequence()` busca `Frame_Only` en el track `BurnIn` de la secuencia activa y lo deshabilita si estaba activo. No llama al toggle de posicionamiento, por lo que no crea el efecto ni lo enciende por accidente.
- Mascara de viewer por proyecto: despues del Frame Number, `apply_project_viewer_mask()` mira si el proyecto del timeline figura en `PROJECT_VIEWER_MASKS` y, si figura, deja el viewer con esa mascara (hoy un solo proyecto, `3:2` en estilo `half`, que es el 50% de opacidad). Existe porque ese proyecto se revisa siempre con ese encuadre y habia que prender la mascara a mano en cada cambio de timeline: el switch destruye el viewer y abre uno nuevo, que arranca sin mascara.
  - La tabla esta fija en el codigo a proposito; si se suman proyectos, el lugar natural es el project settings de PipeSync, como el color.
  - **La clave no es el nombre del proyecto sino su SHA-256** (nombre en mayusculas, tomado de la carpeta `VFX-<proyecto>` del `.hrox`): los proyectos estan bajo NDA y el repo es publico. Es ofuscacion contra quien lee o busca en el repo, no un secreto: un nombre corto se saca por fuerza bruta. Para sumar un proyecto se calcula la clave con `project_mask_key("NOMBRE")` y se pega el resultado; nunca se escribe el nombre, ni en un comentario. `tests/test_project_viewer_mask.py` falla si una clave no es un hash.
  - La carpeta `VFX-<proyecto>` se llama igual en el root de studio y en el de client, asi que una sola clave cubre los dos contextos.
  - Se aplica con `LGA_NKS_Viewer_Mask.set_mask()`, que fija el estilo en vez de rotarlo como el boton del ViewerTL, y que tambien devuelve a su lugar los burn-ins que una mascara `Full` hubiera dejado corridos. Corre en TODO switch exitoso (click en el panel, post-apertura de proyecto, navegacion a un shot), asi que si el usuario apaga la mascara vuelve a prenderse al cambiar de timeline. Un proyecto que no figura no se toca: no se le apaga nada.
  - El click sobre el timeline que ya esta activo corta en "Ya activa" y no pasa por aca.
- Contadores: etiqueta inferior muestra totales de proyectos encontrados y abiertos.
- Reload Panel: ejecuta el smart reload externo para probar cambios sin reiniciar Hiero. Antes de recrear el dock reimporta sus dependencias privadas, incluido el diálogo de preview de Drop media, para que el siguiente popup use el código actual. Su tooltip dice `Recargar panel`; el mecanismo interno no forma parte del nombre visible.
- Acciones de proyecto: los iconos debajo del separador llaman `ProjectsPanel.organize_project()` y `ProjectsPanel.clean_project()`. El loader comun `_run_project_tool()` valida ruta, loader y `main()` antes de ejecutar, y avisa si falla.

## Logging y debug
- El panel usa `LGA_NKS_Projects_Panel_py/LGA_NKS_ProjectsPanel_Logging.py`.
- Flags por defecto:
  - `DEBUG = True`
  - `DEBUG_CONSOLE = False`
  - `DEBUG_LOG = True`
- Archivo principal: `logs/DebugPy_ProjectsPanel.log`
- Cada `switch_to_sequence_hybrid()` reinicia el `.log` una sola vez al comienzo del cambio de timeline, dejando una traza independiente por secuencia.
- `LGA_NKS_Shared/LGA_NKS_Timeline_PreCleanup.py` y `LGA_NKS_Shared/LGA_NKS_ScrollTo_TopTrack.py` escriben en ese mismo `.log` cuando son invocados desde Projects Panel.
- El cambio de secuencia registra snapshots `[Widgets]`, targets `[Targets]`, widgets agendados con `deleteLater()` (`[DeleteLater]`), tiempos de `processEvents` / `DeferredDelete` (`[QtEvents]`) y una espera final `[CleanupWait]` para detectar si Hiero sigue cerrando/rearmando timelines despues de que las llamadas Python retornan.
- El log actual incluye:
  - pasos principales del `switch_to_sequence_hybrid()`
  - tiempos de ejecucion por etapa
  - tiempo post-event-loop real (`[Summary] Post-event cleanup wait`)
  - resultados del pre-cleanup de timeline
  - resultados del scroll vertical al top track
  - resultado de `Frame Number off`
  - resultado de `Viewer mask`: lo pedido contra el estilo con el que quedo el viewer
  - mensajes del smart reload del panel

## Referencias tecnicas
- `C:\Users\leg4-pc\.nuke\Python\Startup\LGA_HieroTools\LGA_NKS_Projects_Panel.py`: `ProjectsPanel` (`close_project()`, `_has_other_open_project_target()`, `_cleanup_project_ui_before_close()`, `_go_to_other_open_project()`, `_find_timeline()`, `duplicate_sequence()`, `rename_sequence()`, `delete_sequence()`), import y wiring de `switch_to_sequence_hybrid()`.
- `C:\Users\leg4-pc\.nuke\Python\Startup\LGA_HieroTools\LGA_NKS_Projects_Panel_py\LGA_NKS_ProjectItem.py`: `ProjectItem.show_sequences()`, `ProjectItem.on_sequence_click()`, `ProjectItem.build_sequence_menu()`, `ProjectItem.build_project_menu()`.
- `C:\Users\leg4-pc\.nuke\Python\Startup\LGA_HieroTools\LGA_NKS_Projects_Panel_py\LGA_NKS_TimelineName_Dialog.py`: `TimelineNameDialog`, `ask_timeline_name()`. Import: `from LGA_NKS_Projects_Panel_py.LGA_NKS_TimelineName_Dialog import ask_timeline_name`.
- `C:\Users\leg4-pc\.nuke\Python\Startup\LGA_HieroTools\LGA_NKS_Projects_Panel_py\LGA_NKS_ProjectRowActions.py`: `suggest_copy_name()`, `timeline_name_error()`.
- `C:\Users\leg4-pc\.nuke\Python\Startup\LGA_HieroTools\LGA_NKS_Shared\LGA_NKS_TrackStack.py`: `finish_sequence_copy()`, `warn_lost_links()`. Import: `from LGA_NKS_Shared.LGA_NKS_TrackStack import finish_sequence_copy, warn_lost_links`.
- `C:\Users\leg4-pc\.nuke\Python\Startup\LGA_HieroTools\LGA_NKS_Projects_Panel_py\LGA_Projects_Panel_SwitchSequence.py`: `switch_to_sequence_hybrid()`, `disable_frame_number_on_active_sequence()`, `import_script()`, `PROJECT_VIEWER_MASKS`, `project_mask_key()`, `apply_project_viewer_mask()`.
- `C:\Users\leg4-pc\.nuke\Python\Startup\LGA_HieroTools\LGA_NKS_ViewerTL_Panel_py\LGA_NKS_Viewer_Mask.py`: `set_mask()`, `apply_mask()`, `acomodar_burnins()`, `MASK_STYLE_BY_NAME`.
- `C:\Users\leg4-pc\.nuke\Python\Startup\LGA_HieroTools\LGA_NKS_Projects_Panel_py\LGA_NKS_TimelineMemory.py`: `capture_active()`, `restore_view()`, `carry_over()`, `remember_context()`, `recall_context()`.
- `C:\Users\leg4-pc\.nuke\Python\Startup\LGA_HieroTools\LGA_NKS_Projects_Panel_py\LGA_NKS_UIManager.py`: `setup_ui()`, `_add_project_action_button()`, `setup_connections()`, `eventFilter()`.
- `C:\Users\leg4-pc\.nuke\Python\Startup\LGA_HieroTools\LGA_NKS_Projects_Panel_py\LGA_NKS_OrganizeProject.py`: `OrganizeProject`, `main()`.
- `C:\Users\leg4-pc\.nuke\Python\Startup\LGA_HieroTools\LGA_NKS_Projects_Panel_py\LGA_NKS_CleanProject.py`: `cleanAllUnusedClips()`, `cleanOfflineVersions()`, `main()`.
- `C:\Users\leg4-pc\.nuke\Python\Startup\LGA_HieroTools\LGA_NKS_Projects_Panel_py\LGA_NKS_ProjectMediaPreview.py`: `ProjectMediaPreviewDialog`, actualización visual de estrategia, track y plan antes del Undo.
- `C:\Users\leg4-pc\.nuke\Python\Startup\LGA_HieroTools\LGA_NKS_ViewerTL_Panel_py\LGA_NKS_FrameNumber.py`: `find_frame_only_effect()`, `print_box_values()`.

## UI del panel
- Titulo centrado `Projects`.
- **Drop project:** un único `.hrox` local abre el diálogo compacto `Save a Nuke 16 copy` después de terminar el evento nativo de drop. No entra al importador de media ni consulta el timeline activo. El original se muestra de solo lectura; el switch `Naming` elige `Increment version` (default, version up puro sin `NKS16`: `PROJA_SUP_v106.hrox`) o `Rename` (misma versión con `NKS16` antes: `PROJA_SUP_NKS16_v105.hrox`) y `Save as` muestra el nombre y permite editarlo; `Folder` empieza en la carpeta original y `Browse...` permite cambiarla. Sin número de versión se propone el sufijo `_NKS16`.
  - La inspección y conversión corren fuera del hilo UI. Un formato 11 informa que ya es compatible; un formato 12 de 16.1/17 ofrece la copia; versiones desconocidas o archivos inválidos dejan Save deshabilitado.
  - Las annotations incompatibles muestran una advertencia y exigen marcar `Discard annotations in the copy`. El original y cualquier destino existente se conservan siempre. Durante el guardado se bloquean campos y cierre para evitar una confirmación ambigua.
  - Guardar actualiza la lista con `start_scan()`, sin abrir la copia ni alterar la secuencia activa. Cancelar no escribe archivos. Un segundo drop mientras el diálogo sigue abierto trae al frente el mismo diálogo.
  - Reload Panel recarga también el conversor y este diálogo. Detalle y límites: [Docu_Project_Downgrade.md](Docu_Project_Downgrade.md).
  - Referencias: `C:\Users\leg4-pc\.nuke\Python\Startup\LGA_HieroTools\LGA_NKS_Projects_Panel_py\LGA_NKS_ProjectDrop_Dialog.py` (`ProjectConversionDialog`, `_ProjectTask`); `C:\Users\leg4-pc\.nuke\Python\Startup\LGA_HieroTools\LGA_NKS_Project_Downgrade.py` (`inspect_project`, `suggest_project_name`, `convert_project`); el panel (`dropEvent`, `_handle_dropped_file`, `_on_project_copy_saved`).
- **Drop media:** al arrastrar un único archivo local `.mp4`, `.mov`, `.mxf`,
  `.jpg`, `.png` o `.exr` aparece un borde punteado. Hiero recibe directamente
  el frame arrastrado y detecta de forma nativa las secuencias JPG, PNG y EXR
  al crear el `Clip`; no se llama `rescan()` porque esa API crea una entrada
  Undo separada. El log registra el rango y duración detectados.
  - Si el track de video seleccionado tiene libre todo el intervalo
    `[playhead, playhead + duración - 1]`, se importa de inmediato. Esto admite
    correctamente un playhead en medio de un hueco: no rechaza un clip posterior
    si el hueco alcanza.
  - Sin track seleccionado, o si no entra, abre `ProjectMediaPreviewDialog` con
    ripple seleccionado de entrada. El diálogo conserva la identidad del track
    aunque haya nombres duplicados: el destino se elige haciendo click sobre el
    nombre de un track de video en la tabla, no en un dropdown. Cada fila usa el
    MISMO eje temporal continuo para que los huecos que se ven sean solo los que
    existen en el timeline; una marca blanca señala el playhead incluso dentro
    del clip nuevo rojo. El playhead no se dibuja por celda: una capa única lo
    traza de forma continua por encima de todas las filas, sin cortes en sus
    bordes. El título de la ventana identifica la importación y
    el resumen conserva solo nombre y duración de la media; una instrucción
    fija explica que el destino se elige en el nombre del track. La tabla
    calcula su alto con cabecera y filas para no introducir un scrollbar
    vertical que esconda tracks. El texto `Click a track name` usa el color
    informativo de la app para identificar la acción requerida. El switch
    compacto replica el pill Studio/Client, con una cápsula `#161616` para
    separarse del fondo del diálogo, no lleva título y comparte la fila
    con Cancel e Import: ordena `Open space`, `Use available gap`, `Timeline
    end` y recalcula la posición de la media nueva y de los clips desplazados
    antes de importar. Los
    mensajes junto al switch solo aparecen en rojo cuando el plan no se puede
    ejecutar; un gap corto informa únicamente `The selected gap is too short.`
    para mantener esa fila en una línea.
    El diálogo calcula su tamaño una sola vez al abrir; ese label ignora su
    `sizeHint` horizontal y no vuelve a agrandar la ventana al mostrarse.
    Reload Panel recarga primero `LGA_UI_Style_HieroTools` y después el propio
    preview, de modo que un cambio del switch o de sus tokens se aplica en la
    sesión actual y no queda retenido por un import previo.
    Recalcula el plan al confirmar contra la secuencia capturada antes de abrir
    el modal. No consulta `activeSequence()` tras cerrar el diálogo: Hiero puede
    devolver `None` solo porque el modal tomó el foco, aunque ese timeline siga
    siendo el mismo. El preview nunca ejecuta una decisión vieja.
  - El ripple reutiliza sin una variante propia `push_clips_right()` de Import
    Shot: mueve completos los clips y soft effects de video no-BurnIn cuyo final
    llega al playhead, de derecha a izquierda, y devuelve el primer frame real
    donde debe entrar la media. No corta clips ni recompone enlaces. `BurnIn` no
    se mueve: sus soft effects se extienden al último clip visible con el helper
    compartido de Import Shot. Los tracks de audio se muestran como contexto en
    el preview y no se alteran, igual que el contrato de Import Shot.
  - Importar bin, movimiento, colocación y extensión de BurnIn quedan en
    un único Undo `Import media: <nombre>`; si falla cualquier paso, se cancela
    el grupo en vez de cerrar un montaje parcialmente desplazado. Al final queda
    seleccionado el clip nuevo. Carpetas y drops de múltiples archivos siguen
    rechazados.
- Toolbar derecha: `Refresh`, `Reload Panel` (opcional), `Settings`; separador; `Organize Project` (carpeta con flecha) y `Clean Project` (papelera). Refresh usa la silueta bold derivada del asset de PipeSync y Reload Panel la opcion aprobada de dos flechas llenas. Los cinco botones conservan una caja de icono comun de 20 px; el aire interno se corrige en los `viewBox` de Refresh y Reload para igualar su tamano optico sin cambiar alineacion ni area clickeable. Todos los tooltips salen del diccionario `TOOLTIPS`. Usan el tooltip propio (`set_custom_tooltip()`), igual que los de las filas de proyecto: el panel ya no instala una hoja `QToolTip`.
- Lista con scroll: proyectos cerrados/abiertos y boton `Update` cuando corresponde.
- Etiqueta inferior con resumen de conteos. Se escribe siempre con `set_info_text()`.
- Toggle de contexto (pill) en una fila propia arriba de la lista, solo visible para el login habilitado (`SWITCH_ALLOWED_LOGIN`). Orden visual: **`studio` a la izquierda, `client` a la derecha**. El activo se pinta violeta.
  - `UIManager._fit_toggle_to_list()` lo alinea con el texto de los proyectos y achica un 35% la separacion con el primero. Calcula con los margenes reales de la lista (dependen del estilo del host) y con los del `ProjectItem`, repetidos como constantes en el UIManager.
  - Al cambiar de modo, el timeline activo queda guardado como el ultimo del contexto que se deja. Si el contexto de destino tiene uno guardado y su proyecto sigue abierto, el panel cambia a esa secuencia con su vista (`_return_to_context_timeline()`); si no, el timeline queda donde estaba.
  - Orden del toggle: el escaneo (hilo aparte) arranca enseguida, en paralelo con el switch de timeline; el aviso por el bus va despues del switch (`_finish_context_switch()`). El switch congela el repintado de la ventana principal y procesa eventos adentro, y todo lo que rearme UI en ese lapso queda sin dibujar hasta que NKS pierde y recupera el foco. Por eso `ScanManager.on_scan_finished()` difiere el display cada 50 ms mientras la ventana siga congelada (`⏸️ ... display diferido` en el log). `update_projects_display()` loguea `[Freeze] ... repintado=...`: tiene que salir siempre `True`.
  - Solo se aplica el escaneo mas reciente: cada `start_scan()` numera el suyo y los anteriores se descartan (`⏭️ Escaneo #N descartado`).
  - **La lista es siempre la del contexto activo.** `panel._listed_context` dice de cual es. Para volver a dibujar sin escanear (cambiaron los colores) se llama a `ScanManager.redisplay()`, nunca a `on_scan_finished()` con la lista que habia: recien cambiado el contexto, esa es la del otro.
  - `panel._scan_signals` retiene las senales del escaneo en curso. Sin esa referencia Python las destruye cuando termina el `ScanWorker`, y con la interfaz ocupada el resultado no llega nunca.
  - Las listas de proyectos y de secuencias se limpian con `takeAt()` + `hide()` + `deleteLater()`, nunca con `setParent(None)`. Un widget recien agregado a un layout visible tiene un show agendado por Qt; si queda sin padre antes de que corra, se abre como ventana suelta. Pasaba con dos displays seguidos.
  - Lo construye `UIManager._build_context_toggle()`; el estado lo pinta `_refresh_context_toggle()` del panel, que elige el boton por IDENTIDAD (`ctx_studio_btn` / `ctx_client_btn`) y no por su posicion en el layout. Por eso reordenar los `addWidget` es un cambio puramente visual.
  - Al cambiar de modo, `_write_context_mode()` reescribe `LGA_HieroTools_context.ini` en runtime. Ese archivo es estado de la maquina y NO se versiona: el repo publico lo excluye en `.git/info/exclude` y el contenedor `.nuke` en su `.gitignore`. Sin el archivo, `get_context_mode()` devuelve `studio`.
- Vista de `Settings`:
  - Dropdown `Auto-refresh interval`: `never`, `5min`, `10min`, `15min`, `30min`, `1h`, `2h`
  - Lista READ-ONLY `Project colors`: nombre, swatch y hex de cada proyecto segun su app, PipeSync o ShotSync. No se edita aca; si la DB no tiene datos se muestra el motivo en vez de una lista vacia. Se repuebla cada vez que se abre la vista.
  - Botones `Cancel` y `Save`. `Save` solo guarda el intervalo.

## Compatibilidad Qt (Nuke 15/16)
Usar siempre el adapter:

```python
from LGA_NKS_Shared.LGA_QtAdapter_HieroTools import QtWidgets, QtGui, QtCore, Qt
```

No importar PySide2/PySide6 directamente. Helpers disponibles: `horizontal_advance`, `primary_screen_geometry`, `set_layout_margin`.

### Consideraciones especificas de Nuke 16
- Threading requiere delay de inicializacion: `QTimer.singleShot(500ms)` antes de usar `QThreadPool`
- `QFontMetrics.width()` -> usar `horizontal_advance()` del adapter
- `QShortcut` se movio de `QtWidgets` a `QtGui` en PySide6
