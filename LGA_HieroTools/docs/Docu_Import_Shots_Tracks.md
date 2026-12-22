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

**Cambios a mano.** Si se elige un track ocupado, los plates que estaban ahí se quedan si entran todos en el
largo del aPlate; si no, quedan sin track.

## Orden del stack

El aPlate es el **más alto** de los plates y cada letra va debajo de la anterior: `EditRef`, `fPlate` ...
`bPlate`, `aPlate`, `_comp_`, `BurnIn`, de abajo hacia arriba. `merged_stack()` ubica los nuevos ahí.

## Lo que costó descubrir

- **Hiero no tiene `insertTrack()`.** `addTrack()` siempre agrega arriba: para insertar en el medio hay que
  sacar los tracks de arriba y reponerlos, y eso **despega los soft effects de sus clips sin avisar**.
  `insert_video_tracks()` mueve sólo lo necesario y restaura los links. Create New Track y Create v000
  tenían el mismo problema y usan el mismo helper.
- **Al reponer un efecto hay que pasar `eDontCollapseSubTracks`.** Sin eso la fila vacía desaparece, las de
  arriba bajan una y el efecto repuesto pisa y borra lo que había.
- **`addTrackItem(clip, tl_in)` agrega el clip entero** y recorta o borra lo que pisa: un plate recortado se
  comía el comienzo del shot siguiente. `place_clip_in_timeline()` arma el item con su largo final antes.
- 🔴 **`setInTime()` / `setOutTime()` sobre una secuencia que no está abierta cierra NKS 16.0v4** (access
  violation). La ventana no es modal, así que alcanzaba con cambiar de secuencia o cerrar la pestaña del
  timeline antes de Import. Medido en instancias limpias: 3 de 3 variantes se caen a la primera; con la
  secuencia abierta, 12 de 12 vueltas bien.
  - `activeSequence()` y `seq.project()` **no sirven para detectarlo**: siguen devolviendo los objetos viejos
    después de cerrar la pestaña o el proyecto. Sirven `hiero.core.projects()` y el título del `TimelineEditor`.
  - `openInTimeline()` **no se puede llamar siempre**: abre otra pestaña y otro visor aunque ya esté abierta.
  - Límite conocido: el título no distingue dos secuencias con el mismo nombre en proyectos distintos.

## Verificado

En NKS 16.0v4, instancia aparte, con media ficticia: siete shots de a uno, bulk de cuatro, un undo y un redo.
En NKS 17 no se corrió.

## Referencias técnicas

- `LGA_HieroTools/LGA_NKS_Edit_Panel_py/LGA_import_shots_tracks.py`
  (`from LGA_NKS_Edit_Panel_py import LGA_import_shots_tracks`): lógica pura, sin hiero ni Qt.
  `plate_letter()`, `mark_plates()`, `plate_capacity()`, `assign_tracks()`, `tracks_to_create()`,
  `can_share()`, `pack_offsets()`, `merged_stack()`, `remap_keys()`.
- `LGA_HieroTools/LGA_NKS_Edit_Panel_py/LGA_import_shots.py`: `_scan_input_folder()`,
  `_create_missing_tracks()`, `_master_frames()`, `_timeline_offsets()`, `_TrackComboBox`; en
  `ImportShotDialog`, `_plan_input_tracks()`, `_track_options()`, `_on_track_combo_changed()`,
  `_build_clips_cell()`, `_do_import()`; en el bulk, `_do_bulk_import()`.
- `LGA_HieroTools/LGA_NKS_Edit_Panel_py/LGA_import_shots_timeline.py`: `ensure_sequence_open()`,
  `place_clip_in_timeline()`, `set_viewer_to_shot()`.
- `LGA_HieroTools/LGA_NKS_Edit_Panel_py/LGA_import_shots_preview.py`: `build_import_preview_data()`,
  `classify_track_type()`.
- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_TrackStack.py`
  (`from LGA_NKS_Shared.LGA_NKS_TrackStack import insert_video_tracks`).
- `LGA_HieroTools/LGA_NKS_Edit_Panel_py/LGA_NKS_CreateNewTrack.py`: `create_new_track()`.
- `LGA_HieroTools/LGA_NKS_Edit_Panel_py/LGA_NKS_CreateV000.py`: `_insert_task_track()`.
- Pruebas: `LGA_HieroTools/tests/test_import_shots_tracks.py`, `tests/test_import_shots_placement.py`.
- Nombres de tracks: [Docu_Logica_Nombres_Tracks.md](Docu_Logica_Nombres_Tracks.md).
