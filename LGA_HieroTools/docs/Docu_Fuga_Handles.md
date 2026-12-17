# Fuga de handles en NKS (investigación abierta)

## Por qué existe este documento

El 2026-12-17, Nuke Studio 17.0v4 se iba poniendo lento con el uso, hasta
congelarse con cualquier acción de interfaz tras unas horas. Al reiniciar
andaba bien un rato. Medido desde afuera del proceso (sin tocar NKS):

- Una sesión de ~3 h 25 min llegó a ~68.500 handles. Otra, recién abierta,
  sumó: Pull +860; Pull de 18.370 a 23.400 en 30 s; Push y Convert to DWAA
  (2 secuencias, 623 cuadros) hasta 28.030. Ninguno bajó después.
- Por tipo, con ~30.200 handles en total: **Semaphore ~28.480**, Event ~720,
  Thread ~220, File ~125 (sólo ~50 de disco: logs, la base de PipeSync, un
  puñado de EXR/MOV del timeline). No es una fuga de archivos abiertos.

## Lo que sí explica la lentitud: el caché de NKS en ciclo (2026-12-17)

La cantidad de handles resultó ser un indicador de cuánto media tiene cargado
NKS, no la causa: una sesión con 41.000 handles andaba mejor que otra con
28.000. Lo que coincide con «se congela todo» es esto, medido desde afuera en
las dos sesiones que se degradaron:

- **Estado sano:** la memoria privada de NKS se queda fija en ~67 GB (el caché
  de reproducción reservado) y la memoria en uso sube y baja adentro de eso.
- **Estado roto:** a cada acción (mover el cabezal, cambiar de pestaña) NKS
  reserva los ~58 GB, carga cuadros a ~1,1 GB/s durante 3 a 8 s usando ~3,5
  núcleos y **suelta todo** (la privada cae a ~9 GB). Nada queda cacheado y cada
  acción repite el ciclo. Las trabas de «NKS trabado» del BurnIn caen adentro
  de esos ciclos. En reposo no hay ciclos (0 CPU), por eso parece que «anda»
  hasta que se lo toca.
- **Lo dispara un Convert to DWAA.** En las dos sesiones el ciclo arrancó
  durante o 1 a 3 min después del Convert (en la segunda, a las 15:14:23, al
  terminar de escribir los 524 cuadros de un clip), y antes no estaba aunque
  ya hubiera 41.000 handles. Un Pull que cambia ~110 versiones da ciclos
  parecidos pero NKS se estabiliza a los pocos minutos; tras el Convert no.
- **Es global.** Lega probó en otro timeline, lejos de los clips convertidos, y
  sigue igual de mal. No es el media de esos clips: NKS entero queda en el ciclo
  hasta reiniciarlo.
- **No es falta de RAM** (140 GB libres de 192) ni código LGA que quede
  corriendo: la Transcode Queue no deja timers ni procesos al terminar, el
  refresh hace solo `clip.rescan()` (0 handles) y el BurnIn no reacciona
  («ultima actividad del efecto: ninguna» en todas las trabas).
- **Hipótesis abierta:** la conversión mueve los originales a `Originals/` y
  escribe archivos nuevos con los mismos nombres mientras NKS tiene ese media en
  uso; algo del estado interno del caché de NKS queda inválido después.

**Mitigación hoy:** juntar los Convert to DWAA en la cola en pausa (ver
`Docu_ConvertToDWAA.md`), darle Play y reiniciar Nuke Studio al terminar.

### Cola que sobreviva al cierre (propuesta, sin hacer)

Hoy la cola vive en memoria: cerrar NKS con jobs en pausa los pierde. Cerrarlo
con un job corriendo deja el convert (proceso aparte, en un Job Object sin
`KILL_ON_JOB_CLOSE`) terminando solo, pero el borrado verificado de originales y
el rescan los hace NKS: los originales quedan en `Originals/` y la carpeta queda
rechazada por el chequeo hasta revisarla a mano. Propuesta: guardar los jobs de
Convert to DWAA en un JSON de la carpeta de settings al encolar y al terminar
cada uno, y al abrir Studio ofrecer retomarlos (en pausa); para el job que quedó
a medias, verificar la salida contra `Originals/` y terminar el borrado o
restaurar. Medio día de trabajo con pruebas.

## Qué se agregó para medir

Cada operación escribe en su log una línea `[Handles]` al empezar y al
terminar, con `handles=<N> hilos_python=<M>`:

| Operación | Log | Dónde se escribe |
|---|---|---|
| Pull | `logs/debugPy_FlowPull.log` | `FPT_Hiero()` (inicio) y `GUI_Table.update_table()` después de `pintar_markers_keyshot()` (fin) |
| Push | `logs/debugPy_FlowPush.log` | `push_from_selected_clips()` (inicio) y el `finally` de `Worker.run()` (fin de cada clip) |
| Convert to DWAA | `logs/DebugPy_ConvertToDWAA.log` | `refresh_clips_for_folder()` (inicio y fin, por carpeta) |

**Historial de Pulls.** `debugPy_FlowPull.log` se pisa en cada Pull: de una
sesión con varios Pulls sólo queda el último. Por eso cada Pull agrega además
UNA línea a `logs/debugPy_FlowPull_History.log` (append, rota a `.1` al pasar
512 KB), con fecha y hora, modo (`todo`, `todo (sin seleccion)` o `seleccion`),
duración total, clips, `doScan` y `setActiveVersion` (cantidad y segundos),
markers de keyshot (segundos), y handles e hilos al inicio y al fin. Lo escribe
`_write_pull_history()` al final de `GUI_Table.update_table()`; un Pull que
corta antes (preflight, base vacía) no deja línea.

Si `hilos_python` crece de corrida en corrida, hay hilos de Python que no
terminan. Si sólo crecen los handles, la fuga es de objetos que siguen vivos
(locks de Python o código nativo de NKS).

## Lo que costó descubrir

- **En CPython de Windows cada lock de Python es un Semaphore del kernel.**
  `threading.Lock`, `RLock`, `Event`, `Condition` y el lock interno de cada
  `Thread` usan la condición emulada de `condvar.h`, que crea un semáforo con
  `CreateSemaphore` y lo cierra recién cuando el objeto se libera. Miles de
  Semaphore vivos suelen ser miles de locks de Python que algo retiene.
- `GetProcessHandleCount` por ctypes necesita `argtypes`: sin ellos el
  pseudo-handle `-1` de 64 bits da `OverflowError`. Se usa una instancia propia
  de `ctypes.WinDLL("kernel32")` para no cambiarle los `argtypes` al
  `ctypes.windll.kernel32` que comparte todo NKS.
- Pull y Push se vuelven a ejecutar con `spec_from_file_location` en cada click:
  cada corrida es un módulo nuevo con sus globales en cero. El
  `debug_log_listener` de la corrida anterior nunca se detiene y su
  `FileHandler` sigue abierto (se ven dos handles abiertos sobre
  `debugPy_FlowPush.log`).

## Referencias técnicas

- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_ProcessStats.py`:
  `process_handle_count()`, `process_stats()`.
  Import: `from LGA_NKS_Shared.LGA_NKS_ProcessStats import process_stats`.
- `LGA_HieroTools/LGA_NKS_Flow_Rev_Panel_py/LGA_NKS_Flow_Pull.py`:
  `_handles_log_text()`, `FPT_Hiero()`, `GUI_Table.update_table()`,
  `setup_debug_logging()`, `HieroOperations.change_to_highest_version()`.
- `LGA_HieroTools/LGA_NKS_Flow_Rev_Panel_py/LGA_NKS_Flow_Push.py`:
  `_handles_log_text()`, `push_from_selected_clips()`, `Worker.run()`,
  `setup_debug_logging()`.
- `LGA_HieroTools/LGA_NKS_Edit_Panel_py/LGA_NKS_ConvertToDWAA.py`:
  `_handles_log_text()`, `refresh_clips_for_folder()`, `_read_header()`.
- `LGA_HieroTools/LGA_NKS_Edit_Panel_py/LGA_import_shots_transcode_queue.py`:
  `TranscodeQueueManager.set_held_paused()`, `held_paused()`, `has_held_jobs()`,
  `_start_next_if_idle()`, `snapshot()`.
  Import: `from LGA_NKS_Edit_Panel_py.LGA_import_shots_transcode_queue import get_manager`.
- `LGA_HieroTools/LGA_NKS_Edit_Panel_py/LGA_import_shots_transcode_queue_ui.py`:
  `TranscodeQueueWindow._toggle_held_paused()`, `_update_play_button()`,
  `_set_status_widget()`.
- `LGA_HieroTools/LGA_NKS_Edit_Panel_py/LGA_import_shots_transcode.py`:
  `TranscodeWorker._move_exrs()`, `_attach_kill_group()`.
- `LGA_HieroTools/LGA_NKS_Flow_Panel.py`: `run_FPT_pull()`,
  `run_FPT_pull_with_deselect()` (recargan el módulo del Pull en cada click).
