# Lentitud y fugas en NKS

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

El 2026-12-22 se encontró la causa de la lentitud grande, que no era del pack,
y de paso tres cosas del pack que sumaban. Está todo en las dos secciones que
siguen; lo del 12-17 y el 12-18 queda más abajo como estaba.

## Causa principal (2026-12-22): NKS vaciaba el caché al perder el foco

**Qué es.** Un ajuste de Nuke Studio, en Preferences: «clear cache when the
application goes to the background» (knob `clear_cache_in_background`). Con el
tilde puesto, cada vez que NKS deja de ser la aplicación activa suelta su caché
de reproducción ENTERO, y al volver lo reserva de nuevo. En la PC de Lega el
caché es el 30 % de la RAM (`playbackcacheSize=30`): 58 a 59 GB por vuelta.

**Qué se siente.** Medido en una instancia aparte de NKS 17 con el caché al
30 %: durante los 30 a 40 s siguientes a volver a NKS hay 400 a 500 mil fallos
de página por segundo y la interfaz va 30 a 50 veces más lenta (repintar 315 ms
contra 7; cambiar la selección 597 ms contra 9). Quien alterna entre NKS y otra
aplicación todo el tiempo vive adentro de esa ventana.

**Confirmado en el NKS de Lega** (16.0v4), desde afuera y sin tocarlo, con
`+Building_Blocks/Monitor_Pasivo/monitor_proceso.py`:

| | Salidas de primer plano | Soltaron el caché |
|---|---|---|
| Con el ajuste prendido (08:14 a 09:19) | 5 | 5 (de ~62 GB a ~4,7 GB) |
| Con el ajuste apagado (09:19 a 10:00) | 7 | 0 |

En NKS 17 da lo mismo: con el ajuste en `true` la memoria privada cae de 15.747
a 9.847 MB al perder el foco (caché al 3 %); en `false` no se mueve.

**Dónde vive el ajuste, y qué manda.** Costó varias pruebas:

- Lo que NKS consulta es `hiero.core.ApplicationSettings()`, clave
  `viewer/playbackCacheClearOnBackground`, que se guarda en `uistate.ini`
  (sección `[viewer]`). Ese archivo lo comparten todas las versiones de NKS.
- El knob de Preferences cambiado por script NO alcanza: en NKS 17 se puso
  `clear_cache_in_background` en `True` desde Python y ni el ajuste ni el
  comportamiento cambiaron.
- **NKS 16 pisa `uistate.ini` al arrancar** con lo que tenga guardado en
  `preferences16.0.nk`. Si ahí dice `clear_cache_in_background true`, corregir
  sólo `uistate.ini` dura hasta el próximo arranque de NKS 16. Hay que cambiar
  los dos archivos. NKS 17 no lo pisa: `preferences17.0.nk` no trae ese knob.
- Un NKS abierto toma el cambio de `uistate.ini` sin reiniciar: el de Lega
  todavía soltó el caché a las 09:19:05 y desde las 09:19:41 ya no.

**Qué se cambió** (ajustes de Lega, no código del pack): `uistate.ini` con
`playbackCacheClearOnBackground=false` y `preferences16.0.nk` con
`clear_cache_in_background false`.

**El otro tilde, que quedó como estaba.** «pause caching when the application
goes to the background» (`playbackCachePauseOnBackground=true`): con NKS en
segundo plano el visor no cambia de imagen aunque el playhead se mueva (lo
mueve Remote Nav cuando se navega desde otra aplicación), y al volver queda la
imagen vieja hasta mover el playhead. Medido con la imagen real del visor en
las cuatro combinaciones de los dos tildes. No frena nada: es una decisión de
gusto de Lega.

### La otra forma de quedarse sin memoria: varios NKS a la vez

Nuke Studio reserva al ARRANCAR su caché de reproducción entero, tenga o no un
proyecto abierto: ~60 GB por instancia con el 30 %. El 2026-12-22, con el NKS de
Lega y cinco instancias de prueba abiertas a la vez, la PC se
quedó sin memoria confirmable, Windows llevó el archivo de paginación a 196 GB y
el NKS de Lega dejó de responder 32 s. Desde `devlink_aparte.py v1.03` cada
instancia aparte arranca con una carpeta de usuario privada y el caché al 3 %
(~8,7 GB reservados), y no se lanza si no alcanza la memoria confirmable libre.
`Monitor_Pasivo/monitor_sistema.py` muestra quién tiene la memoria.

## Lo que sumaba el pack (2026-12-22)

Ninguna de estas cuatro explica el «ultra lento», pero las dos primeras entraron
con el soporte de ShotSync (v4.031) y se notaban en cada click.

**1. El CLI de ShotSync en el hilo de la interfaz.** En backend ShotSync,
resolver la ruta de una base terminaba en `ShotSync.exe --session-info`:
`get_pipesync_db_path()` → `_shotsync_db_path()` → `get_session_info()`. Cada
llamada que caía después de vencer la cache de 30 s esperaba al proceso: 0,87 a
0,97 s con la interfaz frenada (hasta 8 s si ShotSync no contesta). Lo disparan
los colores de proyecto, los usuarios, los vendors, Shot Info y el Pull, que
además lo pedía dos veces más: en su chequeo previo (`validate_pull_preflight()`)
y para saber quién está sentado (`_current_flow_user()`). Ahora todo lo que
LEE la sesión sin escribir usa `get_session_snapshot()`: sólo la primera
consulta espera; las siguientes devuelven lo último que se supo y lo renuevan en
un hilo aparte. Un Push sigue pidiendo la sesión del momento con
`get_session_info(force_refresh=True)`, porque escribe.

**2. El contexto y el backend se releían del disco en cada consulta.** Un Pull
de 95 clips pregunta el backend 867 veces y el contexto 1.914. Cada una abría y
parseaba los INI candidatos: 2,5 s de los 3,75 s del Pull. `_read_ini()` ahora
mira sólo la fecha y el tamaño del archivo y relee si cambiaron.

Medido en la misma instancia aparte de NKS 17, antes y después:

| | Antes | Ahora |
|---|---|---|
| Resolver la ruta de una base (cache del CLI vencida) | 971 ms | 0,9 a 2,7 ms |
| Pull de 95 clips, seguido de otro | 3,75 s | 1,0 s |
| Pull de 95 clips, pasados 30 s del anterior | 3,75 s + 0,87 s del CLI | 1,0 a 1,7 s |

El primer Pull de un timeline tarda más (5,8 a 8,3 s) porque escanea versiones
en disco: `doScan()` 56 veces, 3,3 a 4,2 s. Eso no cambió.

**3. El BurnIn recorría el bin para saber el colorspace.** El campo `cspace`
buscaba el clip por nombre con `hiero.core.findItemsInProject()` por cada clip
nuevo que pasaba por el visor, y otra vez cada 3 s. Cada recorrido cuesta ~19 a
32 ms en el hilo principal y deja objetos que NKS no libera nunca (ver «Lo que
costó descubrir»). `_find_project_clip()` recorre una vez por proyecto y guarda
los clips por nombre; un nombre nuevo (un import, otra versión después de un
Pull) recorre una vez más, y uno que no está en el bin, a lo sumo una vez por
minuto. Los 285 clips de un timeline: 13 a 27 ms con un recorrido, contra 806 ms
y 77.575 objetos para sólo 25 clips con el código anterior.

**4. Tres botones del Edit Panel sumaban algo por click.** El panel vuelve a
ejecutar el archivo del script en cada click (`execute_external_script()`), y
lo que el script registra a nivel de módulo se repite: Trim In y Trim Out
dejaban dos handlers del menú contextual del timeline por click (y dos entradas
repetidas en el menú), y Check Frames un menú «Herramientas» y una acción en la
barra de menús. Ahora guardan lo registrado en `hiero.core`, que es global del
proceso, y lo reemplazan. Es el mismo origen que los listeners de log huérfanos
de más abajo.

### Sin hacer: el switch de timeline también recorre el bin

`_switch_to_sequence_impl()` (el click en un timeline del Projects Panel) llama
a `project.sequences()`, que recorre el bin entero: ~20 ms y ~3.100 objetos que
no se liberan por click. También lo hacen la navegación a un shot
(`LGA_NKS_ShotNavigation.py`) y los refrescos del panel. No encarece el
repintado ni la selección; sólo hace más lento el recolector de basura de Python
(~0,5 µs por objeto en cada pasada completa: con 2,7 millones de objetos, 1,36 s)
y ocupa memoria. Se dejó como está: guardar las secuencias para no recorrer
obliga a saber cuándo una dejó de existir, y usar una secuencia ya borrada o
deshecha cierra NKS (ver `LGA_NKS_Projects_Panel.md`). Si un día molesta, hay
que medir primero cuántos clicks hacen falta para notarlo.

### Medido y descartado (2026-12-22)

Para no volver a perseguirlo sin un dato nuevo:

- **Los hilos de Python no se acumulan.** La cuenta subía por las entradas
  `_DummyThread` (ver «Lo que costó descubrir»). `hilos_python` ya no las cuenta.
- **Los widgets y los objetos que crecen por vuelta son timelines abiertos.**
  Cinco vueltas de switch + Pull + play entre dos proyectos, abriendo dos
  timelines nuevos por vuelta: +160 widgets, +120 de primer nivel y ~42.000
  objetos de Python por vuelta, sin que cambie lo que tarda repintar o
  seleccionar con NKS quieto (repintar la ventana entera 7 a 24 ms con diez
  timelines abiertos).
- **Los handles suben con el media cargado** (3.800 → 25.000 en cinco vueltas),
  como ya se había visto el 12-17. No frenan nada.
- **La barra de estado de Nuke Studio** (`hiero/ui/FnStatusBar.py`, de Foundry)
  corre cada segundo en el hilo de la interfaz y consulta el frame server y la
  red. Con NKS quieto cuesta 10 a 20 ms por segundo
  (`psutil.net_io_counters()` no suelta el GIL); no se nota.
- **Después de mover el playhead NKS sigue leyendo cuadros** (su caché de
  reproducción se llena hacia adelante: ~16 hilos, 150 a 300 MB leídos en 7 s).
  En la instancia aparte, mientras dura, repintar la ventana entera con
  `repaint()` tarda 400 a 650 ms contra 10, pero el loop de eventos sólo se
  atrasa 100 a 200 ms una o dos veces por segundo. **No se pudo confirmar que
  eso se sienta en un NKS normal**: la instancia aparte tiene el caché al 3 %
  (se llena en 5 s y cada cuadro nuevo desaloja otro) y no dibuja en pantalla, y
  parte de esas mediciones se hizo con la PC al 100 % de CPU por una compilación
  que corría a la vez. En el NKS de Lega, con el ajuste ya corregido, hubo sólo dos
  ráfagas de lectura con NKS al frente: en una la interfaz contestó en 0,1 a
  5 ms y la otra arrancó con una traba de 0,9 s. Dos ráfagas no alcanzan para
  decidir. Es lo primero a mirar con el monitor pasivo si NKS vuelve a sentirse
  lento al moverse por el timeline: `analizar_cache_fondo.py` muestra la
  latencia con NKS al frente.
- Tampoco lo causa el BurnIn: con sus efectos apagados NKS lee y trabaja lo
  mismo después de un salto.

Dos trampas de medición que costaron tiempo:

- **Mirar el CPU total de la PC antes de creerle a un tiempo.** Una compilación
  en la misma PC usa 24 de los 32 procesadores (deja libres los 8 primeros) y
  multiplica por 5 a 8 lo que tarda cualquier cosa dentro de NKS mientras
  decodifica: la misma `psutil.net_io_counters()` dio 10 a 20 ms con NKS quieto
  y 40 a 95 ms con NKS leyendo cuadros.
- **Lo que mide no puede frenar lo que mide.** `CreateToolhelp32Snapshot` (contar
  los hilos del proceso) tarda 200 a 400 ms: llamado adentro de la ventana que
  se está midiendo aparece como una traba de NKS. Se llama antes y después.

## Cómo medirlo otra vez

1. **Primero, sin tocar el NKS de Lega:**
   `Monitor_Pasivo/monitor_proceso.py --pid <pid> --salida <csv>` en segundo
   plano, y `Monitor_Pasivo/analizar_cache_fondo.py <csv>` cuando haya un rato
   de uso. Si cada salida de primer plano suelta decenas de GB, es el ajuste de
   arriba (alguien lo volvió a tildar, o NKS 16 lo pisó).
2. **Después, en una instancia aparte**
   (`+Building_Blocks/DevLink_Aparte/devlink_aparte.py`), con copias de los
   proyectos: `+Building_Blocks/explore_nks_lentitud_ciclos.py`. Repite la rutina
   real por ciclos y mide qué crece. `aislar()` va primero.
3. Para simular en el escritorio oculto que NKS pierde el foco no alcanza con
   mandarle `WM_KILLFOCUS`: Qt mira `GetFocus()` y la aplicación sigue activa.
   Hay que sacarle el foco de verdad con `SetFocus(None)` desde su hilo de
   interfaz, y confirmar con `QGuiApplication.applicationState()`.

## El caché de NKS en ciclo (2026-12-17): lo que se vio antes de saber la causa

> Leído con lo del 12-22, este «estado roto» es lo que hace el ajuste de vaciar
> el caché en segundo plano: reserva al volver a NKS, suelta al irse. Esas
> sesiones no registraron si NKS estaba en primer plano, así que no se puede
> probar hacia atrás; el ajuste estaba prendido (`uistate.ini` lo comparten
> NKS 16 y 17). La relación con Convert to DWAA quedó sin confirmar: si con el
> ajuste apagado NKS vuelve a quedar lento después de un Convert, esa hipótesis
> sigue viva y hay que medirla con el monitor pasivo.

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

**Mitigación de ese momento:** juntar los Convert to DWAA en la cola en pausa
(ver `Docu_ConvertToDWAA.md`), darle Play y reiniciar Nuke Studio al terminar.
Con el ajuste apagado el reinicio no debería hacer falta; falta confirmarlo con
uso real.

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

Desde `LGA_NKS_ProcessStats v1.01` ese número cuenta sólo los hilos que creó
Python (`python_thread_count()`). Hasta v1.00 salía de
`threading.active_count()`, que subía sola de a uno por Pull sin que quedara
ningún hilo colgado (ver «Lo que costó descubrir»): en un historial viejo, una
suba de `hilos` no prueba una fuga.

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
- **`threading.active_count()` no cuenta hilos vivos.** Cuando un hilo que no
  creó Python (un `QThread` de PySide, un hilo de render de NKS que evalúa una
  expresión) ejecuta código Python que pregunta por el hilo actual —alcanza con
  un `logging`—, Python anota un `_DummyThread` y en Python 3.11 no lo borra
  cuando el hilo termina. Medido el 2026-12-22 en NKS 17.0v4 después de cinco
  vueltas de switch y Pull: `active_count()` pasó de 23 a 29, y de las 9
  entradas `_DummyThread` 7 eran de hilos que Windows ya no tenía
  (`OpenThread` falla con error 87), mientras los hilos reales del proceso
  seguían en ~220. Para contar hilos de Python, filtrar los `_DummyThread`
  (`python_thread_count()`); para saber si un hilo existe, preguntarle a Windows.
- **Recorrer el bin deja objetos de Python que NKS no libera nunca** (medido el
  2026-12-22 en NKS 17.0v4). `hiero.core.findItemsInProject(proj, "Clips")`,
  `project.sequences()` y `Bin.items()` / `bins()` / `clips()` / `sequences()`
  dejan un envoltorio por cada item que devuelven, y ni `gc.collect()` se los
  lleva. En un proyecto de 2.652 clips cada recorrido completo deja 3.102
  (2.409 `BinItem` y 694 `Bin`), ~2,3 MB, y tarda ~19 ms. Recorrer el timeline
  (`videoTracks()`, `items()`, `source()`) no deja nada y tarda 0,7 ms, y
  `hiero.ui.activeSequence()` tampoco. Regla práctica: nunca recorrer el bin
  desde un evento frecuente, un timer o el render; recorrerlo una vez, guardar
  lo que se necesita y saber cuándo deja de valer.
- **`hiero.ui.flushAllViewersCache()` deja clavado el visor de NKS 17.0v4**,
  igual que `viewer.flushCache()`: suelta el caché (5,6 GB medidos) pero después
  el visor no muestra más cuadros al mover el playhead (`frameDisplayed` no
  llega) hasta pasar a otro timeline y volver. No usarlo para «limpiar» desde
  una tool.
- **Un módulo que el panel vuelve a ejecutar en cada click no puede registrar
  nada a nivel de módulo** sin guardar la referencia en algo global del proceso
  (`hiero.core`, el logger): handlers de `hiero.core.events`, acciones, menús,
  listeners, timers. El módulo anterior ya no es alcanzable para darlos de baja.
- **Nuke Studio reserva su caché de reproducción entero al arrancar**, sin
  proyecto abierto. No es memoria en uso, pero cuenta contra la memoria
  confirmable de la PC: varias instancias la agotan aunque sobre RAM.
- **`get_context_mode()` y `get_backend_mode()` se llaman cientos de veces por
  operación** (9 veces por clip en un Pull). Todo lo que hagan se multiplica por
  eso: nada de abrir archivos, resolver rutas con `Path.resolve()` ni lanzar
  procesos ahí adentro. Por lo mismo hay dos copias de esos módulos cargadas
  (`LGA_NKS_ContextProfile` y `LGA_NKS_Shared.LGA_NKS_ContextProfile`), cada una
  con su cache: una cache por tiempo dejaría a una copia leyendo el contexto
  viejo justo después de que la otra lo cambió. Por eso `_read_ini()` mira el
  archivo en cada consulta en vez de recordar el valor por un rato.

## Listeners de log huérfanos (arreglado en todos los módulos)

Los módulos que el panel vuelve a ejecutar con `spec_from_file_location` en cada
click arrancan su `QueueListener` a nivel de módulo. El global
`debug_log_listener` del módulo nuevo empieza en `None`, así que el `.stop()`
del anterior nunca corría: cada recarga dejaba un hilo y su `FileHandler`
abiertos. Medido el 2026-12-17: Push 19 → 42 hilos en 9 corridas (dos recargas
por Push), Pull +1 hilo por corrida. Arreglo inicial (Pull v3.90, Push v4.27) y
migración completa de los **28 módulos** restantes el 2026-12-18: el
listener se guarda en el logger (`logger._lga_queue_listener`), que es global
del proceso, y `_stop_previous_listener()` lo detiene y cierra sus handlers
antes de crear el nuevo.

Módulos migrados al patrón `_stop_previous_listener()`:
`LGA_NKS_Assignee_Panel.py`, `LGA_NKS_Edit_Panel.py`,
`LGA_NKS_Edit_Panel_py/LGA_NKS_CreateV000.py`,
`LGA_NKS_Edit_Panel_py/LGA_NKS_Reconnect.py`,
`LGA_NKS_Edit_Panel_py/LGA_import_shots.py`,
`LGA_NKS_Edit_Panel_py/LGA_import_shots_transcode_queue.py`,
`LGA_NKS_Flow_Panel.py`, `LGA_NKS_Flow_Rev_Panel_py/LGA_NKS_Flow_Shot_info.py`,
`LGA_NKS_Flow_S3_Panel.py`, `LGA_NKS_Flow_S3_Panel_py/LGA_NKS_DownloadClip_Watcher.py`,
`LGA_NKS_Flow_S3_Panel_py/LGA_NKS_FileManagerS3_Download.py`,
`LGA_NKS_Flow_S3_Panel_py/LGA_NKS_FileManagerS3_DownloadAmf.py`,
`LGA_NKS_Flow_S3_Panel_py/LGA_NKS_FileManagerS3_DownloadClip.py`,
`LGA_NKS_Flow_S3_Panel_py/LGA_NKS_FileManagerS3_OpenPath.py`,
`LGA_NKS_Flow_S3_Panel_py/LGA_NKS_FileManagerS3_Upload.py`,
`LGA_NKS_Flow_S3_Panel_py/LGA_NKS_Flow_CreateShot.py`,
`LGA_NKS_Flow_S3_Panel_py/LGA_NKS_PipeSync_CreatePsync.py`,
`LGA_NKS_Flow_S3_Panel_py/LGA_NKS_PipeSync_OpenPath.py`,
`LGA_NKS_Projects_Panel_py/LGA_NKS_CleanProject.py`,
`LGA_NKS_Projects_Panel_py/LGA_NKS_OrganizeProject.py`,
`LGA_NKS_Projects_Panel_py/LGA_NKS_ProjectsPanel_Logging.py`,
`LGA_NKS_Review_Panel.py`, `LGA_NKS_Review_Panel_py/LGA_Contact_Sheet_OpenInNukeX.py`,
`LGA_NKS_Shared/LGA_NKS_SelfReplaceClip.py`, `LGA_NKS_ViewerTL_Panel.py`,
`LGA_NKS_ViewerTL_Panel_py/LGA_NKS_PrevNext_Rev.py`,
`LGA_NKS_ViewerTL_Panel_py/LGA_NKS_Timeline_Refresh.py`,
`LGA_NKS_ViewerTL_Panel_py/LGA_NKS_Timeline_Refresh_Wrap.py`.
`LGA_NKS_Shared/LGA_EXR_Convert.py` también tiene uno, pero corre en un proceso
aparte y muere con él.

## Fugas de ventanas, referencias Hiero, `doScan()`, BurnIn y `close_project()` (2026-12-18)

Con la sonda `+Building_Blocks/explore_nks_slowdown_debug.py` en instancia aparte
de NKS 17 y smoke en NKS 16 (proyecto de prueba tipo `PROJA`) se aislaron y
corrigieron cinco causas adicionales de degradación progresiva:

1. **Retención en `CustomTooltip` (`v1.01`)**: `_texts`, `_pending_ref` y
   `_anchor_ref` guardaban referencias fuertes a widgets y diálogos cerrados.
   Ahora usan `weakref.ref` y `_resolve_widget()` / `_on_widget_gc()` limpian
   entradas muertas. La firma pública `set_custom_tooltip()` no cambia (sin
   romper módulos ya cargados en `sys.modules`).
2. **Ventanas y popups sin destrucción ni limpieza al cerrar**:
   - `Flow Pull` (`v3.91`): `close_previous_flow_pull_windows()` cierra ventanas
     previas al abrir; `GUI_Table` y `StatusFilterPopup` llevan `WA_DeleteOnClose`;
     `StatusFilterPopup._apply()` preserva el callback antes de `close()`; cuando
     `update_table()` no muestra ventana (`rowCount() == 0`), `_dismiss_hidden_window()`
     cierra y destruye `GUI_Table`; las continuaciones diferidas (`run_next_action`
     de `show_task_mismatch_warning()` y `_open_pending_shot_info()`) validan
     `_is_widget_alive(self)` y `not self._closing`; se reemplazaron lambdas de
     señales (`GlobalReceiver`) por métodos ligados; `setup_debug_logging()`
     detiene el listener previo antes de truncar el log; y `_cleanup_on_close()`
     en `closeEvent()` vacía tablas, `row_navigation_data`, `hiero_ops` y popups.
   - Diálogos y popups transitorios con `WA_DeleteOnClose` y limpieza al cerrar:
     `ShotMarkInfoWindow` (`v1.18`), `ShotMarkFindWindow` (`v1.08`),
     `ShotMarksDialog` (`v1.16`, con guarda `_is_widget_alive(dialog)` en los
     `finally:` de `exec_()`), `GUIWindow` de Shot Info (`v2.07`, con guarda
     `_closing` en `_handle_refresh_note_attachments_result()`,
     `_handle_refresh_note_attachments_error()` y `_rebuild_note_thumbnails()`),
     `BurnInPanel` (`v3.07`, `reject()` redirige `ESC`/`Close` a `close()`,
     `closeEvent()` vuelca `_flush_sliders()` antes de destruir),
     `TranscodeQueueWindow` (`v0.08`, sin lambda en `held_state_changed`,
     `reject()` redirige `ESC` a `close()`), `ProjectConversionDialog` (`v1.05`) y
     `ReconnectPopup` en `LGA_NKS_Edit_Panel.py` (`v3.19`). Además
     `LGA_NKS_Edit_Panel_py/LGA_NKS_Reconnect.py` (`v1.21`) corrige `QtGui.QColor`
     en `fallback_color_from_track()`.
3. **`VersionScanner().doScan()` innecesario en `Flow Pull` (`v3.91`)**:
   `HieroOperations._disk_max_version_for_clip()` pre-chequea con caché por corrida
   si existe en disco una versión mayor a `bin_max`. Distingue secuencias de
   imágenes vs archivos sueltos (evitando confundir carpetas como
   `seq_v02/shot_v001.mov` o subcarpetas intermedias `.../comp_v003/exr/...`),
   acepta sufijos estilo `extract_version_number()` (`_v004-wip`, `_v004_DWAA`,
   `_v004 (1)`) y usa **fallback seguro**: ante carpeta intermedia, `fileinfos()`
   vacío u `OSError` devuelve `None` sin cachear el error y `change_to_highest_version()`
   ejecuta `doScan()`. Solo salta `doScan()` cuando `disk_max is not None`,
   `bin_max > 0` y `disk_max <= bin_max`.
4. **Invalidaciones falsas en `LGA_NKS_BurnIn._mask_tick()` (`v1.13`)**:
   Hiero devuelve wrappers Python efímeros con distinto `id(seq)` para la misma
   secuencia, y `viewer_mask_aspect()` devuelve `0.0` transitorio durante
   `SwitchSequence` o sobre secuencias zombi ya cerradas. Ahora `_seq_stable_key()`
   usa `seq.guid()`, `_seq_project_open()` ignora proyectos fuera de
   `hiero.core.projects()`, y `_viewer_matches_sequence()` aplica debounce selectivo
   (`_MASK_ZERO_DEBOUNCE_TICKS = 2`): solo debouncea `0.0` tras cambio de
   secuencia o transición de viewer (`mask_in_transition`), aplicando `0.0` en el
   mismo tick si la secuencia ya estaba estable.
5. **Secuencia zombi y editores retenidos al cerrar el último proyecto (`v2.56`)**:
   `ProjectsPanel.close_project()` protege cierres concurrentes con
   `_closing_project_keys` y `_has_other_open_project_target()` consulta todos
   los `hiero.core.projects()` reales por `guid()` (sin limitarse a
   `project_items` ni a `path == ""`). Solo usa `clean_all_if_last=True` en
   `_cleanup_project_ui_before_close()` cuando realmente no queda otro proyecto
   abierto con secuencias (llamando `deleteLater()` sobre `TimelineEditor`,
   `Foundry::Storm::UI::Viewer` y `SpreadsheetView` + `DeferredDelete` antes de
   `project.close()`). Sus últimos 3 tooltips pasaron a `set_custom_tooltip(..., TOOLTIPS[...])`.
   Además, `LGA_NKS_Heartbeat` (`v1.01`) valida la secuencia activa con
   `_sequence_in_open_projects()`.
6. **`ConvertToDWAA` (`run_test_e_clean()`)**: Se verificó de nuevo si
   `hiero.ui.flushAllViewersCache()` + `clip.mediaSource().refresh()` podía
   reemplazar a `clip.rescan()` sin romper la lectura: no actualiza
   `exr/compressionName` (quedó en `PIZ Wavelet (32 scanlines)` y mostró cuadros
   negros `[0, 0, 0, 255]`), mientras `clip.rescan()` actualizó a `DWAA`
   (`exr/compression = 8`). Se conserva `clip.rescan()` en `ConvertToDWAA`.

### Verificación antes vs después (sonda `explore_nks_slowdown_debug.py`)

| Caso medido | Antes (Sonda 1 / Doc) | Post-fix NKS 17 (`54331`) | Smoke NKS 16 (`54330`) |
|---|---|---|---|
| `GUI_Table` tras 3x Flow Pull + `close()` | Retenida en memoria | `0 / 0 / 0` vivas | `0` vivas |
| `StatusFilterPopup` al cerrar | Retenido si no se destruía | `0` vivos al soltar ref local | `0` vivos |
| `CustomTooltip._texts` (Pull / `ShotMarkInfoWindow`) | Crecía por referencias fuertes | `50 -> 50` / `50 -> 60 -> 50` | `50 -> 50` |
| `doScan()` en `change_to_highest_version()` | `13/13` innecesarias en timeline real | `0` innecesarias (`doscan_probe`) | — |
| Hilos `QueueListener` en recargas | Push `19 -> 42`, Pull `+1/corrida` | `+0` (`ShotInfo 23`, `PrevNextRev 23`) | `+0` (`21 -> 21 -> 21`) |
| `LGA_NKS_BurnIn._mask_tick()` | `id(seq)` cambió `8/10`; `0.0` `16/26`; zombi `bi_rev 4->5` | `mask_tick_id_changes=0` (`9` wrappers), `DEBOUNCE_OK`, zombi `False` | Cargado sin errores |
| `ProjectsPanel.close_project()` último proyecto | `2502` `TrackItem`s retenidos (o crash con cierre agresivo) | Sin crash; `TrackItem: 9`, `TimelineEditor: 0`, `Heartbeat sequence: None` | Sin errores |

## Referencias técnicas

Lo del 2026-12-22:

- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_ShotSyncCli.py`:
  `get_session_snapshot()` (lo último que se supo de la sesión, sin esperar),
  `get_session_paths()`, `get_session_info()` (espera al CLI; cache de 30 s),
  `invalidate_session_cache()`, `_query_session_snapshot()`,
  `_refresh_session_snapshot_async()`.
  Import: `from LGA_NKS_Shared.LGA_NKS_ShotSyncCli import get_session_snapshot`.
- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_PipeSyncPaths.py`:
  `get_pipesync_db_path()`, `_shotsync_db_path()`.
  Import: `from LGA_NKS_Shared.LGA_NKS_PipeSyncPaths import get_pipesync_db_path`.
- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_PipeSyncPreflight.py`:
  `validate_pull_preflight()`, `validate_push_preflight()`,
  `_build_shotsync_state()`.
  Import: `from LGA_NKS_Shared.LGA_NKS_PipeSyncPreflight import validate_pull_preflight`.
- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_ContextProfile.py`:
  `get_context_mode()`, `get_backend_mode()`, `get_configured_backend_mode()`,
  `_read_ini()`, `_context_ini_paths()`, `_has_local_shotsync_db()`.
  Import: `from LGA_NKS_Shared.LGA_NKS_ContextProfile import get_backend_mode`.
- `LGA_HieroTools/LGA_NKS_Flow_Rev_Panel_py/LGA_NKS_Flow_Pull.py`:
  `_current_flow_user()`.
- `LGA_HieroTools/LGA_NKS_BurnIn_py/LGA_NKS_BurnIn_Logic.py`:
  `_clip_colorspace()`, `_find_project_clip()`, `invalidate_cache()`.
  Import: `import LGA_NKS_BurnIn_Logic` (lo carga `LGA_NKS_BurnIn.py`).
- `LGA_HieroTools/LGA_NKS_Edit_Panel.py`: `execute_external_script()`, que
  vuelve a ejecutar el archivo del script en cada click.
- `LGA_HieroTools/LGA_NKS_Edit_Panel_py/LGA_NKS_Trim_In.py`:
  `TrimInToPlayhead._register_context_menu()`.
  `LGA_HieroTools/LGA_NKS_Edit_Panel_py/LGA_NKS_Trim_Out.py`:
  `TrimOutToPlayhead._register_context_menu()`.
  `LGA_HieroTools/LGA_NKS_Edit_Panel_py/LGA_NKS_mediaMissingFrames.py`:
  `_register_menu_action()`.
- `LGA_HieroTools/LGA_NKS_Projects_Panel_py/LGA_Projects_Panel_SwitchSequence.py`:
  `_switch_to_sequence_impl()` (recorre el bin en cada switch; sin tocar).
- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_ProcessStats.py`:
  `python_thread_count()` (hilos creados por Python, sin los `_DummyThread`),
  `process_stats()`, `process_handle_count()`.
  Import: `from LGA_NKS_Shared.LGA_NKS_ProcessStats import python_thread_count`.
  Lo usa `_process_counts()` de `LGA_NKS_Flow_Pull.py` para el historial.
- `LGA_HieroTools/+Building_Blocks/Monitor_Pasivo/`: `monitor_proceso.py`,
  `monitor_sistema.py`, `analizar_cache_fondo.py`.
- `LGA_HieroTools/+Building_Blocks/explore_nks_lentitud_ciclos.py`: sonda por
  ciclos (`iniciar()`, `aislar()`, `abrir_proyecto()`, `contexto()`, `switch()`,
  `pull()`, `snap()`, `comparar()`, `regla()`, `lag()`, `procesos()`).
- `LGA_HieroTools/+Building_Blocks/DevLink_Aparte/devlink_aparte.py`:
  `preparar_perfil()` (carpeta de usuario privada y caché al 3 %).
- Pruebas: `LGA_HieroTools/tests/test_shotsync_core.py`,
  `LGA_HieroTools/tests/test_context_profile.py`.

Lo anterior:

- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_ProcessStats.py`:
  `process_handle_count()`, `process_stats()`.
  Import: `from LGA_NKS_Shared.LGA_NKS_ProcessStats import process_stats`.
- `LGA_HieroTools/LGA_NKS_Shared/LGA_QtAdapter_HieroTools.py`:
  `QtWidgets`, `QtGui`, `QtCore`, `Qt`, `is_widget_alive()`, `iter_live_widgets()`.
  Import: `from LGA_NKS_Shared.LGA_QtAdapter_HieroTools import QtWidgets, QtGui, QtCore, Qt, is_widget_alive`.
- `LGA_HieroTools/LGA_NKS_Shared/LGA_UI_CustomTooltip_HieroTools.py`:
  `CustomTooltip` (`_resolve_widget()`, `_on_widget_gc()`, `set_tooltip()`, `refresh_if_visible()`, `_forget()`),
  `set_custom_tooltip()`, `refresh_custom_tooltip()`, `hide_custom_tooltip()`.
  Import: `from LGA_NKS_Shared.LGA_UI_CustomTooltip_HieroTools import set_custom_tooltip`.
- `LGA_HieroTools/LGA_NKS_Flow_Rev_Panel_py/LGA_NKS_Flow_Pull.py`:
  `_handles_log_text()`, `FPT_Hiero()`, `close_previous_flow_pull_windows()`,
  `StatusFilterPopup` (`_apply()`, `closeEvent()`),
  `GUI_Table` (`update_table()`, `open_status_filter()`, `_open_pending_shot_info()`, `_dismiss_hidden_window()`, `_cleanup_on_close()`, `closeEvent()`),
  `setup_debug_logging()`, `_stop_previous_listener()`,
  `HieroOperations` (`_extract_disk_version()`, `_disk_max_version_for_clip()`, `change_to_highest_version()`).
  Carga dinámica desde `LGA_NKS_Flow_Panel.py` vía `importlib.util.spec_from_file_location`.
- `LGA_HieroTools/LGA_NKS_Flow_Rev_Panel_py/LGA_NKS_Flow_Push.py`:
  `_handles_log_text()`, `push_from_selected_clips()`, `Worker.run()`,
  `setup_debug_logging()`, `_stop_previous_listener()`.
  Carga dinámica desde `LGA_NKS_Flow_Panel.py` vía `importlib.util.spec_from_file_location`.
- `LGA_HieroTools/LGA_NKS_Flow_Rev_Panel_py/LGA_NKS_Flow_Shot_info.py`:
  `GUIWindow` (`closeEvent()`, `_rebuild_note_thumbnails()`, `_handle_refresh_note_attachments_result()`, `_handle_refresh_note_attachments_error()`),
  `setup_debug_logging()`, `_stop_previous_listener()`.
  Import: `import LGA_NKS_Flow_Rev_Panel_py.LGA_NKS_Flow_Shot_info as shot_info`.
- `LGA_HieroTools/LGA_NKS_Review_Panel_py/LGA_NKS_ShotMarks_Nav.py`:
  `ShotMarkInfoWindow` (`follow()`, `unfollow()`, `_set_marks()`, `closeEvent()`), `info_window()`.
  Import: `import LGA_NKS_Review_Panel_py.LGA_NKS_ShotMarks_Nav as nav`.
- `LGA_HieroTools/LGA_NKS_Review_Panel_py/LGA_NKS_ShotMarks_Find.py`:
  `ShotMarkFindWindow.closeEvent()`, `find_window()`.
  Import: `import LGA_NKS_Review_Panel_py.LGA_NKS_ShotMarks_Find as find_win`.
- `LGA_HieroTools/LGA_NKS_Review_Panel_py/LGA_NKS_ShotMarks.py`:
  `ShotMarksDialog` (`_release_refs()`, `closeEvent()`), `main()`.
  Import: `import LGA_NKS_Review_Panel_py.LGA_NKS_ShotMarks as shotmarks`.
- `LGA_HieroTools/LGA_NKS_BurnIn.py`:
  `_seq_project_open()`, `_seq_stable_key()`, `_viewer_matches_sequence()`,
  `_mask_tick()`, `_burnins_of()`.
  Import (startup): `from LGA_HieroTools import LGA_NKS_BurnIn`.
- `LGA_HieroTools/LGA_NKS_BurnIn_py/LGA_NKS_BurnIn_Panel.py`:
  `BurnInPanel` (`reject()`, `closeEvent()`, `_flush_sliders()`), `show_panel()`.
  Import: `import LGA_NKS_BurnIn_py.LGA_NKS_BurnIn_Panel as burnin_panel`.
- `LGA_HieroTools/LGA_NKS_Projects_Panel.py`:
  `TOOLTIPS`, `ProjectsPanel` (`close_project()`, `_has_other_open_project_in_panel()`, `_has_other_open_project_target()`, `_cleanup_project_ui_before_close()`, `_go_to_other_open_project()`, `_refresh_context_toggle()`, `_add_settings_row()`).
  Import: `from LGA_HieroTools import LGA_NKS_Projects_Panel`.
- `LGA_HieroTools/LGA_NKS_Projects_Panel_py/LGA_NKS_ProjectDrop_Dialog.py`:
  `ProjectConversionDialog.closeEvent()`.
  Import: `from LGA_NKS_Projects_Panel_py.LGA_NKS_ProjectDrop_Dialog import ProjectConversionDialog`.
- `LGA_HieroTools/LGA_NKS_Heartbeat.py`:
  `_sequence_in_open_projects()`, `snapshot()`.
  Import: `from LGA_HieroTools import LGA_NKS_Heartbeat`.
- `LGA_HieroTools/LGA_NKS_Edit_Panel.py`:
  `ReconnectPopup`, `ReconnectMediaWidget.show_reconnect_popup()`,
  `setup_debug_logging()`, `_stop_previous_listener()`.
  Import: `from LGA_HieroTools import LGA_NKS_Edit_Panel`.
- `LGA_HieroTools/LGA_NKS_Edit_Panel_py/LGA_NKS_Reconnect.py`:
  `fallback_color_from_track()`, `setup_debug_logging()`, `_stop_previous_listener()`.
  Import: `from LGA_NKS_Edit_Panel_py import LGA_NKS_Reconnect`.
- `LGA_HieroTools/LGA_NKS_Edit_Panel_py/LGA_NKS_ConvertToDWAA.py`:
  `_handles_log_text()`, `refresh_clips_for_folder()`, `_read_header()`.
  Import: `from LGA_NKS_Edit_Panel_py import LGA_NKS_ConvertToDWAA`.
- `LGA_HieroTools/LGA_NKS_Edit_Panel_py/LGA_import_shots_transcode_queue.py`:
  `TranscodeQueueManager.set_held_paused()`, `held_paused()`, `has_held_jobs()`,
  `_start_next_if_idle()`, `snapshot()`, `_stop_previous_listener()`.
  Import: `from LGA_NKS_Edit_Panel_py.LGA_import_shots_transcode_queue import get_manager`.
- `LGA_HieroTools/LGA_NKS_Edit_Panel_py/LGA_import_shots_transcode_queue_ui.py`:
  `TranscodeQueueWindow` (`_connect_manager()`, `_on_held_state_changed()`,
  `_disconnect_manager()`, `reject()`, `closeEvent()`), `show_queue_window()`.
  Import: `from LGA_NKS_Edit_Panel_py.LGA_import_shots_transcode_queue_ui import show_queue_window`.
- `LGA_HieroTools/LGA_NKS_Edit_Panel_py/LGA_import_shots_transcode.py`:
  `TranscodeWorker._move_exrs()`, `_attach_kill_group()`.
  Import: `from LGA_NKS_Edit_Panel_py import LGA_import_shots_transcode`.
- `LGA_HieroTools/LGA_NKS_Flow_Panel.py`: `run_FPT_pull()`,
  `run_FPT_pull_with_deselect()`, `_stop_previous_listener()`.
  Import: `from LGA_HieroTools import LGA_NKS_Flow_Panel`.
- Otros módulos migrados con `_stop_previous_listener()` y `logger._lga_queue_listener` (mismo patrón en `setup_debug_logging()`):
  - `LGA_HieroTools/LGA_NKS_Assignee_Panel.py` (`from LGA_HieroTools import LGA_NKS_Assignee_Panel`)
  - `LGA_HieroTools/LGA_NKS_Edit_Panel_py/LGA_NKS_CreateV000.py` (`from LGA_NKS_Edit_Panel_py import LGA_NKS_CreateV000`)
  - `LGA_HieroTools/LGA_NKS_Edit_Panel_py/LGA_import_shots.py` (`from LGA_NKS_Edit_Panel_py import LGA_import_shots`)
  - `LGA_HieroTools/LGA_NKS_Flow_S3_Panel.py` (`from LGA_HieroTools import LGA_NKS_Flow_S3_Panel`)
  - `LGA_HieroTools/LGA_NKS_Flow_S3_Panel_py/LGA_NKS_DownloadClip_Watcher.py` (`from LGA_NKS_Flow_S3_Panel_py import LGA_NKS_DownloadClip_Watcher`)
  - `LGA_HieroTools/LGA_NKS_Flow_S3_Panel_py/LGA_NKS_FileManagerS3_Download.py` (`from LGA_NKS_Flow_S3_Panel_py import LGA_NKS_FileManagerS3_Download`)
  - `LGA_HieroTools/LGA_NKS_Flow_S3_Panel_py/LGA_NKS_FileManagerS3_DownloadAmf.py` (`from LGA_NKS_Flow_S3_Panel_py import LGA_NKS_FileManagerS3_DownloadAmf`)
  - `LGA_HieroTools/LGA_NKS_Flow_S3_Panel_py/LGA_NKS_FileManagerS3_DownloadClip.py` (`from LGA_NKS_Flow_S3_Panel_py import LGA_NKS_FileManagerS3_DownloadClip`)
  - `LGA_HieroTools/LGA_NKS_Flow_S3_Panel_py/LGA_NKS_FileManagerS3_OpenPath.py` (`from LGA_NKS_Flow_S3_Panel_py import LGA_NKS_FileManagerS3_OpenPath`)
  - `LGA_HieroTools/LGA_NKS_Flow_S3_Panel_py/LGA_NKS_FileManagerS3_Upload.py` (`from LGA_NKS_Flow_S3_Panel_py import LGA_NKS_FileManagerS3_Upload`)
  - `LGA_HieroTools/LGA_NKS_Flow_S3_Panel_py/LGA_NKS_Flow_CreateShot.py` (`from LGA_NKS_Flow_S3_Panel_py import LGA_NKS_Flow_CreateShot`)
  - `LGA_HieroTools/LGA_NKS_Flow_S3_Panel_py/LGA_NKS_PipeSync_CreatePsync.py` (`from LGA_NKS_Flow_S3_Panel_py import LGA_NKS_PipeSync_CreatePsync`)
  - `LGA_HieroTools/LGA_NKS_Flow_S3_Panel_py/LGA_NKS_PipeSync_OpenPath.py` (`from LGA_NKS_Flow_S3_Panel_py import LGA_NKS_PipeSync_OpenPath`)
  - `LGA_HieroTools/LGA_NKS_Projects_Panel_py/LGA_NKS_CleanProject.py` (`from LGA_NKS_Projects_Panel_py import LGA_NKS_CleanProject`)
  - `LGA_HieroTools/LGA_NKS_Projects_Panel_py/LGA_NKS_OrganizeProject.py` (`from LGA_NKS_Projects_Panel_py import LGA_NKS_OrganizeProject`)
  - `LGA_HieroTools/LGA_NKS_Projects_Panel_py/LGA_NKS_ProjectsPanel_Logging.py` (`from LGA_NKS_Projects_Panel_py import LGA_NKS_ProjectsPanel_Logging`)
  - `LGA_HieroTools/LGA_NKS_Review_Panel.py` (`from LGA_HieroTools import LGA_NKS_Review_Panel`)
  - `LGA_HieroTools/LGA_NKS_Review_Panel_py/LGA_Contact_Sheet_OpenInNukeX.py` (`from LGA_NKS_Review_Panel_py import LGA_Contact_Sheet_OpenInNukeX`)
  - `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_SelfReplaceClip.py` (`from LGA_NKS_Shared import LGA_NKS_SelfReplaceClip`)
  - `LGA_HieroTools/LGA_NKS_ViewerTL_Panel.py` (`from LGA_HieroTools import LGA_NKS_ViewerTL_Panel`)
  - `LGA_HieroTools/LGA_NKS_ViewerTL_Panel_py/LGA_NKS_PrevNext_Rev.py` (`from LGA_NKS_ViewerTL_Panel_py import LGA_NKS_PrevNext_Rev`)
  - `LGA_HieroTools/LGA_NKS_ViewerTL_Panel_py/LGA_NKS_Timeline_Refresh.py` (`from LGA_NKS_ViewerTL_Panel_py import LGA_NKS_Timeline_Refresh`)
  - `LGA_HieroTools/LGA_NKS_ViewerTL_Panel_py/LGA_NKS_Timeline_Refresh_Wrap.py` (`from LGA_NKS_ViewerTL_Panel_py import LGA_NKS_Timeline_Refresh_Wrap`)
- `LGA_HieroTools/+Building_Blocks/explore_nks_slowdown_debug.py`:
  sonda de verificación antes/después en instancia aparte (`run_test_a`..`run_test_e_clean`).
