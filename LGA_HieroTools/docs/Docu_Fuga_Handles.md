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

## Qué se agregó para medir

Cada operación escribe en su log una línea `[Handles]` al empezar y al
terminar, con `handles=<N> hilos_python=<M>`:

| Operación | Log | Dónde se escribe |
|---|---|---|
| Pull | `logs/debugPy_FlowPull.log` | `FPT_Hiero()` (inicio) y `GUI_Table.update_table()` después de `pintar_markers_keyshot()` (fin) |
| Push | `logs/debugPy_FlowPush.log` | `push_from_selected_clips()` (inicio) y el `finally` de `Worker.run()` (fin de cada clip) |
| Convert to DWAA | `logs/DebugPy_ConvertToDWAA.log` | `refresh_clips_for_folder()` (inicio y fin, por carpeta) |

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
- `LGA_HieroTools/LGA_NKS_Flow_Panel.py`: `run_FPT_pull()`,
  `run_FPT_pull_with_deselect()` (recargan el módulo del Pull en cada click).
