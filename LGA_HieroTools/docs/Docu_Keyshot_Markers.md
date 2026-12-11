# Markers de keyshot (Flow Pull)

## Qué hace

En cada **Flow Pull** (Click o Shift+Click, haya cambios o no), al terminar de
procesar los clips, el timeline activo queda con un **marker rojo de secuencia**
sobre cada shot que en PipeSync es keyshot. Es el mismo dato que en el tab PROD de
PipeSync se ve como el rombo rojo al lado del nombre del shot.

- Icono `icons:TagRed.png` (el rojo del bin Markers de los Tag Presets de NKS).
- Nombre `<shot> Keyshot` (por ejemplo `PROJA_010_0100 Keyshot`), nota
  `Keyshot (PipeSync)`, metadata `tag.lga_keyshot = 1`.
- Es un marker de **un cuadro, en el centro** del clip del shot. En el primer
  cuadro (la primera versión cubría el rango desde ahí) quedaba pegado al corte
  y no se leía a qué clip apuntaba.
- **Dónde está el shot:** en sus tracks de task (`_comp_`, `_roto_`, `_cleanup_`,
  `_cg_` y sus `Rev`). Solo si no tiene ninguno se usa el EditRef (track o
  archivo con `EditRef` en el nombre), y si tampoco, cualquier otro track. Por
  qué: los plates se reusan debajo de otros shots (un bPlate del 0100 bajo el
  0200), y contarlos le ponía al shot del plate un segundo marker al lado del
  marker del otro shot. Si el clip de task del shot aparece en dos lugares
  separados, lleva un marker en cada uno.

**Incremental (v1.02).** Los markers propios que ya están en su lugar se
quedan; sólo se saca y se pone la diferencia (`plan_marker_changes()`). Borrar y
volver a poner los 75 markers de un timeline en cada Pull costaba 1,5 s con NKS
congelado. Los rojos ajenos (sin `tag.lga_keyshot`) y los duplicados se siguen
sacando. Si no hay nada que cambiar no se abre undo.

Además, en la **ventana de resultados del Pull** la celda New Status de un shot
keyshot lleva el rombo rojo de PipeSync a la derecha (v3.83). Usa la misma
`load_keyshot_shots()` y el mismo `_resolve_shot_for_keyshot()`, así que rombo y
marker coinciden siempre. Detalle en `LGA_NKS_Flow_Rev_Panel_README.md`.

## Por qué así

- **Marker de secuencia, no tag de clip.** El Pull borra todos los tags de cada clip
  que procesa (`delete_tags_from_clip`) para poner los de versión vieja; un tag de
  keyshot en el clip se perdería en cada corrida.
- **Se reconstruye entero en cada Pull.** Se borran los markers rojos y se vuelven a
  pintar donde están hoy los clips. Así un shot que se movió en el timeline, que dejó
  de ser keyshot o que se sacó queda bien sin tratar cada caso. Es rápido: una
  consulta a la DB y una pasada por los items.
- **Qué se borra:** los markers propios (metadata `tag.lga_keyshot`) y **cualquier
  marker de secuencia con icono rojo**, por si quedó uno puesto a mano. Se salvan los
  de **Shot Marks** (metadata `tag.lga_shotmarks`): esa herramienta usa el rojo para
  "el shot ya no está en la planilla" y no son del Pull. Los markers de otros colores
  no se tocan.
- **El nombre lleva " Keyshot" a propósito.** `hiero.core.Tag(nombre)` nace con la
  metadata de un tag que ya existió con ese nombre (medido en NKS 16 por Shot Marks,
  ver `Docu_Shot_Marks.md`). Shot Marks nombra sus marcas con el shot
  pelado: con el mismo nombre una herramienta heredaría la metadata de la otra y
  podría borrar sus marcas.
- **Sin DB legible no se toca nada.** Si `pipesync_stats.db` no existe o no se puede
  abrir, los markers que hay se dejan: borrar sin poder repintar dejaría el timeline
  sin keyshots. Se anota en el log del Pull.
- **Undo:** no abre undo propio cuando lo llama el Pull, porque el Pull ya corre
  dentro del `beginUndo` que abre el Flow Panel. Un Ctrl+Z deshace el Pull entero,
  markers incluidos (medido en NKS 16).

## De dónde sale el dato

`tasks.keyshot` de `pipesync_stats.db` del contexto activo (studio o client, la misma
resolución que el resto del Pull: `get_pipesync_db_path`). PipeSync lo llena desde el
campo de Task `sg_pipesync_keyshot` de Flow. Un shot es keyshot si **alguna** de sus
tasks tiene el flag, igual que el rombo de PipeSync.

El shot del clip se resuelve con el mismo parseo que el Pull (`clean_base_name`,
`extract_shot_code`, proyecto desde el segmento `VFX-<PROYECTO>` de la ruta) y se
cruza con `shots.code` + `projects.project_name` sin distinguir mayúsculas. Verificado
el 2026-12-03: los `shots.code` keyshot de la stats DB coinciden uno a uno con
`shots.shot_name` de `pipesync.db`, que es lo que ya usa el Pull.

Clips sin archivo, efectos y clips cuyo nombre no da proyecto y shot se ignoran.

## Prueba

- `tests/test_keyshot_markers.py`: unión de rangos, filtro de keyshots, qué markers
  se borran y lectura de la stats DB (sin host).
- Medido en una instancia aparte de NKS 16 (2026-12-03) con una secuencia de prueba:
  borra el rojo manual, respeta el rojo de Shot Marks y un verde, la segunda corrida
  deja lo mismo, un clip movido arrastra su marker y el undo exterior lo revierte.

## Referencias técnicas

- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_KeyshotMarkers.py`
  (`from LGA_NKS_Shared.LGA_NKS_KeyshotMarkers import rebuild_keyshot_markers`)
  - `load_keyshot_shots(stats_db_path)`: set de (proyecto, shot) keyshot; `None` sin DB.
  - `collect_shot_ranges(sequence, resolve_shot, log)`: rangos por shot de todos los tracks.
  - `track_rank(track_name, file_path, task_tracks)`: task 0, EditRef 1, resto 2.
  - `merge_ranges(ranges)` y `keyshot_ranges(shot_ranges, keyshots)`: se queda con el
    mejor rango de cada shot, une y filtra.
  - `marker_frame(frame_in, frame_out)`: el cuadro del centro.
  - `plan_marker_changes(existing, desired)`: qué markers sacar y cuáles poner.
  - `is_removable_red_marker(tag)`: la regla de qué se borra.
  - `rebuild_keyshot_markers(sequence, stats_db_path, resolve_shot, log, undo)`: borra y repinta.
- `LGA_HieroTools/LGA_NKS_Flow_Rev_Panel_py/LGA_NKS_Flow_Pull.py`
  - `GUI_Table.update_table()` llama a `pintar_markers_keyshot()` después de
    `process_selected_clips()` y de `fix_colorspaces_si_proyecto_managed()`.
  - `pintar_markers_keyshot()`: wrapper sin undo propio que nunca voltea el Pull.
    Recarga `LGA_NKS_KeyshotMarkers` con `importlib.reload` en cada corrida: el
    panel recarga el Pull pero no sus imports, y sin eso un cambio en el módulo no
    entraba hasta reiniciar NKS (el Pull nuevo fallaba contra la firma vieja).
  - `_resolve_shot_for_keyshot(file_path)`: el parseo de proyecto y shot del Pull.
  - `GUI_Table.is_keyshot_file()` y `ColorMixDelegate.paint_keyshot_diamond()`: el rombo de la celda New Status.
  - `TASK_EXR_TRACKS` (más sus `Rev`) se pasa como `task_tracks`.
- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_PipeSyncPaths.py`
  - `get_pipesync_db_path("pipesync_stats.db")`: la DB del contexto activo.
- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_Flow_NamingUtils.py`
  - `clean_base_name()`, `extract_shot_code()`, `extract_project_name_from_path()`,
    `extract_project_name()`.
- `LGA_HieroTools/LGA_NKS_Review_Panel_py/LGA_NKS_ShotMarks.py`
  - `TAG_KEY = "tag.lga_shotmarks"`, `own_tags()`: los markers que el Pull no borra.
