# Import Shots: en qué track va cada plate

## Por qué existe

Import Shots sólo sabía ubicar plates con letra (`aPlate`, `bPlate`...) y sólo si el track ya existía.
Un `crownBallPlate`, un `witnessPlate`, un `chart_plate` o un `cbPlate` quedaban en rojo, sin track, y
había que acomodarlos a mano shot por shot. Tampoco se podían juntar dos plates cortos en un track.

Ahora todo plate sale con un track **sugerido**. Nada se toca hasta apretar Import: los tracks que
faltan se muestran como `fPlate (new)` y se crean dentro del mismo undo que el import.

## Reglas, en orden

1. **Los que coinciden van primero.** Un plate con letra va a su track; EditRef, al suyo.
2. **Los demás (plates «extra») van al siguiente track de plate libre**, del más largo al más corto. Si no
   queda ninguno, se propone la letra que sigue. Un track con nombre propio (`refPlate`) se respeta si existe.
3. **Se completan las letras que faltan.** Con un `fPlate` en disco y el timeline hasta `cPlate`, se proponen
   `dPlate`, `ePlate` y `fPlate`. Un hueco de más de 6 letras no se completa (`MAX_FILL_RUN`).
4. **El aPlate manda el largo.** Los extras que entran uno detrás del otro en esa duración comparten track.
   Un extra más largo que el aPlate se coloca recortado (`cut to 240f` en la columna Frames).
5. **Sin aPlate en disco**, el extra más largo ocupa `aPlate`, salvo que el nombre diga que es referencia
   (`_REFERENCE_WORDS`: ref, ball, chart, witness...).

La letra tiene que estar suelta: `cbPlate` no es `bPlate` ni `LocaPlate` es `aPlate`.

La versión y lo que hay entre `plate` y la versión también cuentan: `aPlate_denoise` no es una versión de
`aPlate`, es otro plate. Un MOV se compara sólo hasta `plate`, porque el proxy de un EXR suele traer un sufijo.

**Cambios a mano.** Si se elige un track ocupado, los plates **tildados** que estaban ahí se quedan si entran
todos en el largo del aPlate; si no, quedan sin track. Sólo un track de plates admite varios: en cualquier otro
va un clip solo. Una fila que se tilda y no entra en su track lo pierde ella.

**Lo que no entra se avisa.** Antes de importar se listan los ítems tildados que se van a quedar afuera (un comp
sin track `_comp_` en el timeline, un plate sin lugar) y se pregunta si seguir. No cuentan el SeqRef ni el MOV de
un plate que está en EXR, que nunca van al timeline: el SeqRef tildado se importa a su bin (`_import_seqrefs()`). El preview muestra la misma selección que se importa.

**Letras corridas.** El track de un extra se elige contando también los plates destildados: si se destilda uno
puede quedar un track nuevo vacío en el medio. El preview lo muestra, y es a propósito: las letras no saltean.

## Orden del stack

El aPlate es el **más alto** de los plates y cada letra va debajo de la anterior: `EditRef`, `fPlate` ...
`bPlate`, `aPlate`, `_comp_`, `BurnIn`, de abajo hacia arriba. `merged_stack()` ubica los nuevos ahí.

## Lo que costó descubrir

- **Hiero no tiene `insertTrack()`.** `addTrack()` siempre agrega arriba: para insertar en el medio hay que
  sacar los tracks de arriba y reponerlos, y eso **despega los soft effects de sus clips sin avisar**.
  `insert_video_tracks()` mueve sólo lo necesario y restaura los links. Create New Track, Create v000 y
  Compare Versions tenían el mismo problema y usan el mismo helper. Si algún link no se puede reponer, avisa.
- **Al reponer un efecto van `eDontRemoveLinkedItems` y `eDontCollapseSubTracks`.** Sin el primero, sacar un
  efecto que siga linkeado se lleva también a su clip. Sin el segundo la fila vacía desaparece, las de
  arriba bajan una y el efecto repuesto pisa y borra lo que había.
- **`addTrackItem(clip, tl_in)` agrega el clip entero** y recorta o borra lo que pisa: un plate recortado se
  comía el comienzo del shot siguiente. `place_clip_in_timeline()` arma el item con su largo final antes.
- **Las claves `nombre||índice` de los combos vencen** cuando otra ventana de Import inserta tracks o se hace
  undo. `rekey()` las pasa a los tracks de ahora antes de mostrar el preview y antes de importar; sin eso, el
  preview de la segunda ventana perdía un plate y el import no recreaba un track deshecho.
- **Nunca `QApplication.allWidgets()`** para buscar la pestaña: corrompe el heap si NKS está creando o
  destruyendo widgets. Va `iter_live_widgets()` (26 a 29 ms con ~3900 widgets).
- **Un `_cell_html_label` es transparente al mouse**, así que nunca recibe el Enter que dispara el tooltip.
  `_set_cell_tooltip()` lo vuelve opaco sin interacción de texto, y el click sigue llegando a la tabla.
- 🔴 **`setInTime()` / `setOutTime()` sobre una secuencia que no está abierta cierra NKS 16.0v4** (access
  violation). La ventana no es modal, así que alcanzaba con cambiar de secuencia o cerrar la pestaña del
  timeline antes de Import. Medido en instancias limpias: 3 de 3 variantes se caen a la primera; con la
  secuencia abierta, 12 de 12 vueltas bien.
  - `activeSequence()` y `seq.project()` **no sirven para detectarlo**: siguen devolviendo los objetos viejos
    después de cerrar la pestaña o el proyecto. Sirven `hiero.core.projects()` y el título del `TimelineEditor`.
  - `openInTimeline()` **no se puede llamar siempre**: abre otra pestaña y otro visor aunque ya esté abierta.
    Una pestaña de fondo se trae al frente con el `setCurrentWidget()` de su `QStackedWidget`.
  - Cualquier ventana no modal que guarde la secuencia tiene el mismo riesgo. Usan `ensure_sequence_open()`
    Import Shot, el Preview In/Out de Create v000, el cartel Task / Track Mismatch y las filas de Flow Pull.
  - Límite conocido: el título no distingue dos secuencias con el mismo nombre en proyectos distintos.

## Verificado

En NKS 16.0v4 y 17.0v4, instancias aparte, con media ficticia y el mismo resultado en las dos: import, preview y
undo con dos ventanas abiertas, conflictos a mano, ítems sin track, secuencia en otra pestaña, cerrada o con el
proyecto cerrado, y la inserción de tracks de Import, Create New Track, Create v000 y Compare Versions.

## Referencias técnicas

- `LGA_HieroTools/LGA_NKS_Edit_Panel_py/LGA_import_shots_tracks.py`
  (`from LGA_NKS_Edit_Panel_py import LGA_import_shots_tracks`): lógica pura, sin hiero ni Qt.
  `plate_letter()`, `mark_plates()`, `plate_capacity()`, `assign_tracks()`, `tracks_to_create()`,
  `can_share()`, `pack_offsets()`, `merged_stack()`, `remap_keys()`, `rekey()`, `same_plate()`, `is_mov_proxy()`.
- `LGA_HieroTools/LGA_NKS_Edit_Panel_py/LGA_import_shots.py`: `_scan_input_folder()`,
  `_shot_exists_in_timeline()`, `_is_seqref()`, `_import_seqrefs()`, `_create_missing_tracks()`, `_master_frames()`, `_timeline_offsets()`, `_placed_span()`, `_confirm_skipped()`,
  `_set_cell_tooltip()`, `_TrackComboBox`; en `ImportShotDialog`, `_plan_input_tracks()`, `_track_options()`,
  `_refresh_track_combo_options()`, `_track_conflicts()`, `_split_checked_rows()`, `_on_track_combo_changed()`,
  `_build_clips_cell()`, `_do_import()`; en el bulk, `_do_bulk_import()`.
- `LGA_HieroTools/LGA_NKS_Edit_Panel_py/LGA_import_shots_timeline.py`: `ensure_sequence_open()`,
  `place_clip_in_timeline()`, `set_viewer_to_shot()`.
- `LGA_HieroTools/LGA_NKS_Edit_Panel_py/LGA_import_shots_bin.py`: `find_or_create_shot_bin()` (en el proyecto de la
  secuencia, no en el primero abierto), `import_item_to_bin()`.
- `LGA_HieroTools/LGA_NKS_Edit_Panel_py/LGA_import_shots_preview.py`: `build_import_preview_data()`,
  `classify_track_type()`.
- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_TrackStack.py`
  (`from LGA_NKS_Shared.LGA_NKS_TrackStack import insert_video_tracks`): también `warn_lost_links()`. Desbloquea un
  momento los tracks bloqueados: sobre ellos, reponer un efecto tira error.
- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_SequenceTab.py`
  (`from LGA_NKS_Shared.LGA_NKS_SequenceTab import ensure_sequence_open`): también `has_timeline_tab()`.
- `LGA_HieroTools/LGA_NKS_Review_Panel_py/LGA_NKS_Compare_Versions.py`: `reorder_tracks_and_add_compare()`.
- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_TaskMismatchDialog.py`: `navigate_to_mismatch()`.
- `LGA_HieroTools/LGA_NKS_Flow_Rev_Panel_py/LGA_NKS_Flow_Pull.py`: `_ensure_pull_result_sequence_active()`.
- `LGA_HieroTools/LGA_NKS_Edit_Panel_py/LGA_NKS_CreateNewTrack.py`: `create_new_track()`.
- `LGA_HieroTools/LGA_NKS_Edit_Panel_py/LGA_NKS_CreateV000.py`: `_insert_task_track()`,
  `_preview_in_out()`.
- Pruebas: `LGA_HieroTools/tests/test_import_shots_tracks.py`, `tests/test_import_shots_placement.py`.
- Nombres de tracks: [Docu_Logica_Nombres_Tracks.md](Docu_Logica_Nombres_Tracks.md).
