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

El 2026-12-22 se encontraron las tres causas de la lentitud grande, ninguna del
pack —un ajuste de NKS que vaciaba el caché al perder el foco; el guardado del
proyecto, que deja degradada la memoria del proceso; y la barra de estado de
NKS, que espera al frame server en el hilo de la interfaz una vez por segundo—,
y de paso cuatro cosas del pack que sumaban. Está todo en las cuatro secciones
que siguen; lo del 12-17 y el 12-18 queda más abajo como estaba.

Lo que hay que dejar ajustado en un Nuke Studio recién instalado, en limpio y
sin las mediciones: `Docu_NKS_Recien_Instalado.md`.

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

## Segunda causa (2026-12-22): cada guardado del proyecto degrada el heap de NKS

**Qué es.** Cada vez que Nuke Studio guarda el proyecto —el autoguardado o un
Ctrl+S, da lo mismo— el administrador de memoria del proceso (el «heap» de
Windows, de donde sale todo `malloc`) queda fragmentado, y desde ese momento
pedirle un bloque mediano, de 64 a 480 KB, cuesta 50 a 200 veces más que con NKS
recién abierto. No se recupera hasta reiniciar NKS: cerrar el proyecto no
alcanza. No es del pack: el guardado es código de Foundry, sin una línea de
Python.

**Qué se siente.** Con NKS quieto, nada. El costo aparece cuando NKS trabaja de
fondo —los ~16 hilos que leen cuadros durante 10 a 25 s después de cambiar de
timeline o de mover el playhead—, porque todos piden bloques de ese tamaño y
cada pedido retiene el candado del heap mientras recorre listas. El hilo de la
interfaz espera ese candado. Medido en una instancia aparte de NKS 17.0v4, con
la PC sin otra carga, antes y después del primer autoguardado:

| Cambio de timeline | Sin guardados | Después de un guardado |
|---|---|---|
| Trabajo de fondo hasta quedar quieto | 9,2 s | 23,7 s |
| Repintar el timeline mientras dura | 5,6 ms | 185 ms |
| 100 pedidos de 32 KB en el hilo de la interfaz | 0,7 ms | 290 ms |

Es lo de «se va poniendo lento con el uso y al reiniciar anda bien un rato»: el
primer guardado de la sesión cae dentro de los cinco minutos de tocar algo.

**El número que lo delata.** Microsegundos por par «pedir y liberar» al heap del
proceso, con NKS quieto (`+Building_Blocks/Heap_Guardado/medir_heap_nks.py`):

| | 64 KB | 128 KB | 300 KB | 480 KB | 1 MB |
|---|---|---|---|---|---|
| NKS recién abierto | 0,9 | 0,9 | 1,0 | 1,0 | ~7 |
| Proyecto abierto (`.hrox` de ~54 MB) | 1 a 2 | 1 a 3 | 17 a 19 | 18 a 20 | ~6 |
| Después de un Ctrl+S | 45 a 48 | 64 a 78 | 182 a 213 | 210 a 225 | ~14 |
| Después del segundo | 58 a 66 | 85 a 92 | 179 | 206 a 220 | ~6 |
| Después de cerrar el proyecto | 92 a 108 | 80 a 105 | 186 a 210 | 182 a 221 | ~6 |

Con el autoguardado da lo mismo: 300 KB en 203 a 238 después del primero y 380
a 393 después del segundo y del tercero. Los bloques de 1 MB no cambian porque
Windows los pide directo al sistema, sin pasar por las listas del heap; los de
menos de 16 KB tampoco, porque los atiende otra parte del heap (el LFH).

**Qué hace el guardado.** Muestreando las pilas nativas de la instancia
(`Heap_Guardado/pila_nativa.py`): un hilo del pool de Qt, `studio-17.0.4.dll` →
`Qt6Xml` (`QDomDocument`) → `malloc`. Arma el proyecto entero como un árbol XML
en memoria —millones de bloques chicos, 0,8 a 2,7 GB de pico según la sesión—,
lo escribe y lo libera. Dura 6 a 15 s y puede dejar hasta 1,3 GB retenidos. Un
Ctrl+S hace el mismo trabajo en el hilo de la interfaz (5,5 a 6 s). El `.hrox`
pesa lo que pesa por la metadata de los EXR que guarda Hiero (`media.exr.*`:
31 % del archivo, 194 mil valores); los tags del pack son el 0,1 %.

**Por qué degrada.** Medido: el 75 a 90 % del costo de un pedido mediano es
tiempo de usuario dentro de `ntdll` (recorrer listas), no del kernel; y un
pedido de 300 KB compromete 480 KB (0x78000, el tamaño máximo de un subsegmento
del LFH). Lo que cuadra con eso: al liberar el árbol, el LFH devuelve al heap
miles de subsegmentos de hasta 480 KB, que quedan como bloques libres sueltos
porque entre ellos sobreviven bloques chicos que el resto de NKS pidió mientras
el árbol estaba armado, y el heap clásico de Windows (el «heap NT») recorre de a
uno su lista de bloques libres grandes. `HeapCompact` (0 ms) y
`HeapSetInformation(HeapOptimizeResources)` (4,4 s) no lo arreglan.

**Reproducido fuera de Nuke.** `Heap_Guardado/repro_heap_guardado.py` hace lo
mismo sobre un heap privado —2 GB de bloques de 48 a 400 bytes, un sobreviviente
cada 2.000, y liberar el resto— y mide los bloques medianos. Microsegundos por
par, antes y después de tres «guardados»:

| Heap | 300 KB | 480 KB | 1 MB |
|---|---|---|---|
| NT (el que usa Nuke) | 0,8 → 67 → 92 → 93 | 0,7 → 65 → 117 → 114 | ~8 siempre |
| Segment heap de Windows 10 y 11 | 1,1 a 2,2 | 1,0 a 2,2 | 0,9 a 1,7 |

Liberando los sobrevivientes el heap NT vuelve a 6,4 y 8,1: lo que degrada no es
el árbol sino los pocos bloques que quedan vivos adentro. El proceso de NKS
17.0v4 usa el heap NT (firma `0xFFEEFFEE` en `+0x10` del heap del proceso; el
segment heap lleva `0xDDEEDDEE`). En esa prueba el segment heap retuvo ~2,4 GB
medidos al instante de liberar: falta ver cuánto retiene en un NKS real.

**En el NKS de Lega**, desde afuera (`Monitor_Pasivo/detectar_guardados.py`
sobre el CSV de `monitor_proceso.py`): dos autoguardados en una sesión de hora y
media, a las 13:19:15 y 13:29:13, a 598 s uno del otro y con NKS en segundo
plano. Cada uno arrancó con una traba de la interfaz de 1,2 a 1,8 s y un bulto
de 0,8 a 1,0 GB de memoria privada durante 8 a 15 s.

**Qué se puede hacer.** Desde el pack, nada: no hay forma de cambiarle el heap a
un proceso ya arrancado ni de guardar sin pasar por ese código.

- **Usar el segment heap para Nuke** (confirmado en 17.0v4 el 2026-12-22; el
  cambio necesita permisos de administrador). Windows deja elegirlo por ejecutable en el registro:
  `HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Image File Execution Options\Nuke17.0.exe`,
  valor DWORD `FrontEndHeapDebugOptions` = `8`. Vale para todo proceso con ese
  nombre que arranque después (NKS, NukeX, los workers del frame server) y se
  deshace borrando el valor. `Heap_Guardado/segment_heap_nuke.ps1` lo muestra,
  lo pone y lo saca (`estado`, `activar`, `desactivar`) para todos los
  `Nuke<versión>.exe` instalados. Los números
  están en «Con el segment heap», más abajo.
- **Cambiar el intervalo del autoguardado no sirve**: el daño llega con el
  primer guardado y un Ctrl+S hace lo mismo.
- **Reiniciar NKS** lo deja como nuevo hasta el primer guardado.
- **Avisarle a Foundry**: el borrador, con los números y el repro, está en
  `Heap_Guardado/Reporte_Foundry_borrador.md`.

**Serie de referencia con el heap NT** (2026-12-22, 15:00; instancia aparte de
NKS 17.0v4 con el caché al 3 %, un proyecto con dos timelines y dos guardados
de la copia con `project.saveAs()` a una carpeta temporal):

| Cambio de timeline | Antes de guardar | Después de los dos guardados |
|---|---|---|
| Trabajo de fondo hasta quedar quieto | 10,1 y 7,5 s | 35,4, 26,6 y 35,6 s |
| Repintar el timeline mientras dura (mediana) | 7,6 y 9,7 ms | 279, 193 y 304 ms |
| 100 pedidos de 32 KB en el hilo de la interfaz | 0,7 y 1,2 ms | 647, 332 y 523 ms |
| Un bloque de 300 KB, con NKS quieto | 10 a 14 µs | 258 a 268 µs |

Con NKS quieto el repintado vuelve a 2 a 5 ms en los dos casos: el costo aparece
sólo mientras lee cuadros de fondo. Es una segunda corrida, en otra instancia,
de la tabla de arriba, y da lo mismo.

**Con el segment heap** (2026-12-22, 18:04; misma copia, mismos pasos, firma
`0xDDEEDDEE`):

| Cambio de timeline | Antes de guardar | Después de los dos guardados |
|---|---|---|
| Trabajo de fondo hasta quedar quieto | 8,7 y 7,3 s | 7,7 y 4,9 s |
| Repintar el timeline mientras dura (mediana) | 3,0 y 3,6 ms | 3,2 y 4,6 ms |
| 100 pedidos de 32 KB en el hilo de la interfaz | 0,2 y 0,3 ms | 0,2 y 0,4 ms |
| Un bloque de 300 KB, con NKS quieto | 1,0 µs | 1,1 µs |

Guardar tarda 4,3 y 3,9 s (con el heap NT, 9,8 y 10,3), y la memoria privada
pasa de 12,9 a 13,3 GB (con el NT, de 13,5 a 14,1): no se ve la retención de 2,4 GB del repro.
Lo que no se midió: NKS 16.0v4, una sesión de varias horas y la reproducción. Una
diferencia con la serie de referencia: la copia se abrió con
`hiero.core.openProject()` y no desde el Projects Panel, que desde la v4.032 no
la lista; lo que se mide después es igual.

Lo que costó medirlo, para no repetirlo:

- **Medir con NKS quieto.** Con los hilos de lectura trabajando, el mismo
  termómetro da 52 y 116 µs para 300 y 480 KB sin ningún guardado, y hasta el de
  1 MB sube a 56: compite por el candado. Esperar a que el CPU del proceso baje.
- **No recorrer el heap con `HeapWalk` desde Python dentro de NKS.** Las dos
  veces se trabó: el intérprete cede el GIL cada 5 ms con el heap bloqueado y
  otro hilo que tiene el GIL pide memoria. La segunda dejó abierto un diálogo
  de Foundry en el escritorio oculto.
- **El guardado nace en un hilo nuevo.** Un muestreo que enumera los hilos al
  empezar no lo ve: `pila_nativa.py --hilos 0` vuelve a enumerar en cada ronda.
- **El tick del autoguardado es periódico desde que arranca la aplicación**
  (cada `autosave/intervalSecs` de `uistate.ini`, 300 por defecto) y guarda sólo
  si el proyecto cambió desde el anterior. Cambiar de timeline no lo ensucia; un
  Pull sí, aunque no cambie nada.
- **Una traba con el proceso sin CPU es otra cosa, y tampoco es «la PC sin
  procesadores».** El mismo día, de 13:17 a 13:29, el NKS de Lega contestó en
  150 a 300 ms estando quieto (CPU del proceso en 0), y acá se anotó como una
  compilación que usaba los 32 procesadores. Era la tercera causa (sección de
  abajo): el hilo de la interfaz esperando la respuesta del frame server, que
  con la PC ocupada llega tarde. Por eso el proceso figura sin CPU: espera, no
  trabaja. `Monitor_Pasivo/resumen_latencia.py` separa una traba con el hilo de
  la interfaz ocupado (NKS trabajando) de una con el proceso quieto, y
  `Monitor_Pasivo/detectar_ticks.py` reconoce la de la barra por su firma.

## Tercera causa (2026-12-22): la barra de estado espera al frame server en el hilo de la interfaz

**Qué es.** La barra de estado de Nuke Studio (`hiero/ui/FnStatusBar.py`, código
de Foundry, igual en 16.0v4 y 17.0v4) corre `updateStatusBar()` una vez por
segundo en el hilo de la interfaz, y adentro llama a
`frameServerInstance.isRunning(0.25)`: abre una conexión nueva al frame server
—el proceso de Nuke que hace los renders de fondo—, le pide el estado y espera
la respuesta hasta 250 ms. Mientras espera, la interfaz no atiende nada. No es
del pack.

**Por qué la respuesta llega tarde.** El frame server es uno solo para toda la
PC, en puertos fijos de `localhost` (5558 a 5561): el primer Nuke Studio que
arranca lo lanza como proceso hijo (`python.exe` con `runframeserver.py`, más
sus workers) y los que arrancan después se enganchan a ese. Corre con prioridad
por debajo de la normal, así que cuando la PC está ocupada —una compilación, un
render de otra aplicación— Windows le da turno tarde y la respuesta no llega a
tiempo. Y si el frame server se muere, cada consulta agota la espera entera
hasta que alguno de los Nuke Studio enganchados lanza otro.

**Medido en el NKS de Lega**, desde afuera y sin tocarlo
(`Monitor_Pasivo/detectar_ticks.py` sobre el CSV de `monitor_proceso.py`), de
12:19 a 15:11, con otras sesiones compilando de a ratos en la misma PC:

| | |
|---|---|
| Segundos con la interfaz frenada por el tick | 781 de 10.305 (7,6 %) |
| Tiempo de interfaz frenada en total | 114 s |
| Peor tramo de 10 minutos | 200 de 597 s, frenada típica de 151 ms, 27 con la espera entera |
| Peor tramo de 2 minutos | 79 de 120 s, frenada típica de 141 ms |
| Tramos tranquilos | 1 a 4 segundos por cada 10 minutos |

NKS estuvo en segundo plano casi todo ese rato: el tick corre igual.

**Reproducido fuera de Nuke.** `Monitor_Pasivo/sonda_loopback.py` hace la misma
pregunta —una conexión nueva, un mensaje y esperar la respuesta— contra un
servidor propio, cuatro veces por segundo. Siete minutos con las dos variantes
a la vez, mientras otras sesiones compilaban: contra un servidor de prioridad
baja, 43 de 1.274 conexiones pasaron de 200 ms; contra uno de prioridad normal,
ninguna de 1.677 pasó de 48 ms. Una carga de CPU sintética no lo reproduce; las
compilaciones reales sí.

**Qué se cambió.** `LGA_NKS_StatusBarUnblock` (nuevo; lo carga
`LGA_HieroTools_Startup.py`) le cambia a la barra SU referencia al frame server
(`hiero.ui.mainStatusBar.frameServerInstance`) por un intermediario,
`FrameServerStatusProxy`. Su `isRunning()` contesta al instante con lo último
que se supo y deja pedida una consulta nueva, que corre en un hilo propio
(`_lga_loop()`), de a una por vez y con 1 s de espera. Todo lo demás que la
barra le pide —la cola de renders, `stop()` y `start()` al reiniciarlo— llega
al frame server real. No toca el módulo del host, ni el timer de la barra, ni
el frame server que usan los renders y los exports.

- **Lo último que se supo no vence** (v1.01). El intermediario informa «anda»
  sin haberlo comprobado sólo mientras todavía no hay ninguna respuesta: recién
  instalado, y después de que la barra reinicia el frame server (`stop()` y
  `start()` por el intermediario olvidan el dato, `_lga_forget()`). La v1.00
  descartaba un dato de más de 3 s y contestaba «anda»: con el frame server
  caído, después de cada pausa de la interfaz de más de 3 s —abrir un
  proyecto— la barra mostraba OK y escondía el botón de reiniciar uno o dos
  ticks, y con los ticks espaciados más de 4 s lo mostraba siempre.
- Da un «no se llega» sin haberlo comprobado sólo si un pedido lleva 5 s y 5
  ticks de la barra sin respuesta del hilo propio: con una sola de las dos
  condiciones, una pausa larga del hilo de la interfaz mostraría el botón por
  error.
- **Reiniciar el frame server desde la barra** (v1.01). `stop()` y `start()`
  pasan por `_lga_guard()`: esperan a que termine la consulta en curso (como
  mucho 1,5 s), corren con `_lga_query_lock` tomado para que no arranque otra,
  y lo que conteste una consulta de antes del reinicio se descarta. El frame
  server real nunca ve una consulta del módulo en el medio de un reinicio. Sin
  eso tampoco se cuelga nada: está medido más abajo.
- `restore()` deja la barra como estaba y espera al hilo propio (hasta 1,5 s).
  Corre en `kShutdown`, para que no quede una consulta en curso cuando el host
  cierra el frame server.
- Sin barra de estado después de 30 s, o con una que no tiene la forma
  esperada (otra versión de Nuke), no cambia nada y lo anota en su log
  (`no instalado: ...`). Un proceso sin interfaz no toca ni la barra ni el log.
- `LGA_HIEROTOOLS_STATUSBAR_UNBLOCK=0` en el entorno lo apaga, para comparar.
  Si el módulo se recarga así en una sesión que ya lo tenía, saca el que
  estaba.
- `logs/DebugPy_StatusBarUnblock.log` es uno por pack: cada sesión con ventana
  lo pisa al arrancar y **cada línea lleva el pid**, porque con dos Nuke Studio
  abiertos escriben los dos. Anota la instalación, el primer pedido de la
  barra, cuándo el frame server deja de contestar o vuelve y por qué (agotó la
  espera, volvió sin esperar, o el error), los reinicios, y por minuto cuántas
  respuestas tardaron más de 100 ms: es la forma de saber, desde adentro,
  cuánto habría frenado la barra original. `LGA_HIEROTOOLS_STATUSBAR_LOG` lo
  manda a otro archivo: las instancias aparte lo usan desde
  `devlink_aparte.py v1.09`
  (`DevLink_Aparte/logs/DebugPy_StatusBarUnblock_<destino>.log`) para no pisar
  el de la sesión de trabajo. Con la v1.00 lo pisaban, y como arrancan sin
  frame server dejaban escrito un «no contesta» que no era de nadie.

Medido en una instancia aparte con el frame server inalcanzable (la dirección
cambiada sólo adentro de ese proceso):

| | Barra original | Con el módulo |
|---|---|---|
| NKS 17.0v4: lo que tarda cada tick de la barra | 255 ms | 5 a 7 ms |
| NKS 17.0v4: tirones de la interfaz en 12 s | 12 | 0 |
| NKS 16.0v4: tirones de la interfaz en 6 s | 6 | 0 |

Un NKS que ya estaba abierto cuando se actualizó el pack no tiene el módulo
hasta reiniciarlo.

**Lo que la barra muestra distinto de la original**, sabido y aceptado:

- Uno o dos ticks de atraso en los dos sentidos: el tick devuelve el dato
  anterior y pide el nuevo.
- El primer tick después de instalar o de reiniciar el frame server dice «anda»
  sin saberlo. Si el reinicio falló, el botón vuelve dos o tres ticks después
  de que la barra retoma el monitoreo (medido: 3 s). En una sesión cuyo frame
  server nunca arrancó, ese primer tick deja además el tooltip «Nuke Frame
  Server is reachable»: el host lo pone con el OK y no lo saca nunca. Pedir la
  primera consulta al instalar no sirve: al abrir Nuke Studio el frame server
  todavía está arrancando, y ese «no se llega» mostraría el botón en cada
  arranque.
- Un frame server que contesta en 300 a 900 ms es «no se llega» para la barra
  original, que espera 250 ms, y «anda» con el módulo, que espera 1 s (el
  default del host para `isServerRunning()`).

**Reiniciar con una consulta en vuelo, medido**
(`+Building_Blocks/explore_zmq_term_en_vuelo.py`, NKS 17.0v4, pyzmq 19.0.2,
libzmq 4.3.5). `FrameServer.stop()` termina con `context.term()`, que espera a
que se cierren los sockets del contexto. Con la barra original la consulta ya
terminó; con el módulo puede estar en vuelo en otro hilo.

| Destino de la consulta | `term()` con la barra original | `term()` con una consulta en vuelo |
|---|---|---|
| Escucha y no contesta | 0,0 s | 0,0 s |
| Nadie escucha | 1,0 s | 1,0 s |

Igual con `term()` llamado desde el hilo de la interfaz. La consulta en vuelo
recibe `ContextTerminated` en el acto, `getStatus()` anota un `ERROR ...
getStatus` con traceback en la terminal de Nuke y cierra su socket. El segundo
de espera es el `LINGER` de 1000 ms que `foundry/zmq/__init__.py` le pone a todo
`Context`, no el módulo. Y el logger del frame server
(`foundry/frameserver/log.py`) escribe al stderr original del proceso, no al
redirector de Nuke: no necesita al hilo de la interfaz. O sea: una consulta
propia en vuelo no cuelga ni demora el reinicio, y `_lga_guard()` la espera
para no dejar ese error en la terminal.

Visto en la barra real de NKS 16.0v4 y 17.0v4, con un frame server falso detrás
del intermediario (el de la PC no se toca): `stop()` y `start()` llegaron sin
consulta en vuelo, esperando hasta 0,7 s; con el falso caído y una pausa de 5 s
del hilo de la interfaz, el botón de reiniciar no parpadeó.

**No probado:** un reinicio del frame server REAL con el módulo. Hace falta una
instancia con frame server propio (`--con-frameserver`), que no se lanza con
otro Nuke Studio abierto.

**Las instancias de prueba arrancan sin frame server.** El frame server que
lanza una instancia aparte queda adentro de su Job object de Windows y muere
con ella, aunque otro Nuke Studio lo esté usando. Ese mismo día, el frame
server que usa el NKS de Lega (abierto a las 12:19) resultó ser un proceso hijo
suyo lanzado recién a las 13:20:35, y entre las 13:18:57 y las 13:22:40 hubo 26
segundos con la espera entera, en rachas de hasta 7. No quedó registrado de
quién era el anterior ni por qué dejó de usarse. Desde
`devlink_aparte.py v1.08` la instancia arranca con `NUKE_DISABLE_FRAMESERVER=1`,
una variable del host: ni lanza un frame server ni se engancha al que haya
(comprobado: sin procesos hijos de frame server, y su barra lo muestra caído
sin esperar nada). La prueba que necesite uno lo pide con `--con-frameserver`.

Lo que costó, para no repetirlo:

- **«La barra cuesta 10 a 20 ms por segundo» se midió con el frame server
  contestando enseguida.** No es un costo fijo: es lo que tarde la respuesta,
  hasta 250 ms.
- **El hilo de la interfaz esperando no gasta CPU.** Una traba con el proceso
  en 0 % parece «la PC sin procesadores» y es esto. La firma en el CSV del
  monitor, muestreado cuatro veces por segundo: en un mismo segundo, una
  muestra lenta y las demás rápidas.
- **Un NKS que nunca arrancó su conexión al frame server contesta «no anda» al
  instante**: `getStatus()` (de `foundry/frameserver/nuke/frameserver.py`) sólo
  pregunta si ese proceso llamó antes a `FrameServer.start()`. Por eso una
  instancia con `NUKE_DISABLE_FRAMESERVER=1` no reproduce el tick lento aunque
  no haya ningún frame server. Para probar el módulo hace falta una instancia
  con `--con-frameserver` y cambiarle la dirección sólo adentro de ese proceso
  (`FrameServer.CLIENT_URL`).
- **No se mata ni se frena el frame server real para probar**: es de toda la
  PC, y los renders de quien esté trabajando pasan por ahí.
- **El intermediario no puede tener métodos con nombres comunes.** Un `stop()`
  propio taparía el del frame server, que la barra llama al reiniciarlo. Todo
  lo propio lleva el prefijo `_lga_`. Lo que hace falta interceptar de `stop()`
  y `start()` va por `__getattr__` (`_lga_guard()`).
- **Un dato con vencimiento miente.** «Si es viejo, digo que anda» parecía
  inofensivo y escondía el botón de reiniciar justo con el frame server caído.
  Lo que hacía falta era otra cosa: saber cuándo lo que se sabía dejó de valer
  (un reinicio), no cuánto tiempo pasó.
- **`time.monotonic()` avanza de a unos 16 ms en el Python de Nuke en
  Windows.** Una respuesta de 2 ms salía anotada como 0. La consulta se mide
  con `time.perf_counter()`.
- **`kShutdown` sale después del cartel «Do you really want to quit?» y justo
  antes de `QCoreApplication::exit()`**, en la misma función del host
  (`studio-16.0.4.dll` y `studio-17.0.4.dll`, leído del binario; no visto en
  vivo). Si una sesión siguiera después de un `kShutdown`, el log lo diría:
  queda la línea `kShutdown: la barra vuelve a su frame server original`.
- **Las 23 pruebas de la v1.00 pasaban con el módulo roto**: sin arrancarse al
  importarlo, sin escribir el log y con el resumen por minuto apagado. Las de
  la v1.01 se corrieron contra 22 copias del módulo con un defecto cada una, y
  cada defecto hace fallar alguna.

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
`get_session_info(force_refresh=True)`, porque escribe; desde `LGA_NKS_Flow_Push
v4.34` lo hace en su propio hilo (`PushPreflight`) y no frena la interfaz.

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
  red. Acá se anotó ese mismo día que «con NKS quieto cuesta 10 a 20 ms por
  segundo; no se nota». Eso es lo que cuesta `psutil.net_io_counters()` (que no
  suelta el GIL) y vale mientras el frame server contesta enseguida; cuando
  tarda, la consulta espera hasta 250 ms. **No era para descartar: es la
  tercera causa** (sección de arriba).
- **Después de mover el playhead NKS sigue leyendo cuadros** (su caché de
  reproducción se llena hacia adelante: ~16 hilos, 150 a 300 MB leídos en 7 s).
  En la instancia aparte, mientras dura, repintar la ventana entera con
  `repaint()` tardaba 400 a 650 ms contra 10. Esto se anotó acá como «no se pudo
  confirmar que se sienta en un NKS normal», y **no era para descartar: es la
  segunda causa** (sección de arriba). La lectura de fondo sola no frena la
  interfaz —5,6 ms de repintado en una instancia que todavía no guardó—; la
  frena cuando el heap ya quedó degradado por un guardado. No se anotó si
  aquella instancia ya había guardado, pero llevaba rato abierta con el proyecto
  modificado por los Pull, que es cuando el autoguardado corre. Para verlo en el
  NKS de Lega sin tocarlo: `Monitor_Pasivo/detectar_guardados.py` y
  `Monitor_Pasivo/resumen_latencia.py`.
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
4. **Los guardados**, también sin tocar el NKS de Lega:
   `Monitor_Pasivo/detectar_guardados.py <csv>` dice a qué hora guardó y cuánto
   trabó la interfaz cada vez, y `Monitor_Pasivo/resumen_latencia.py <csv>
   --marca HH:MM:SS` muestra la latencia por tramos y alrededor de cada uno.
5. **El heap**, en una instancia aparte y con una COPIA del proyecto: mandar
   `Heap_Guardado/medir_heap_nks.py` por dev-link con NKS quieto, guardar la
   copia con otro nombre en una carpeta temporal (`project.saveAs()`) y volver a
   medir. Si 300 KB pasa de ~18 a ~200 µs, el heap sigue siendo el NT y sigue
   degradándose. `Heap_Guardado/repro_heap_guardado.py` lo reproduce sin abrir
   Nuke y compara con el segment heap.
6. **Los tirones de la barra de estado**, sin tocar el NKS de Lega:
   `Monitor_Pasivo/detectar_ticks.py <csv>` cuenta por tramo los segundos con la
   firma del tick lento y cuánta interfaz frenada suman. Con el módulo del pack
   cargado no debería quedar ninguno; si quedan, mirar en
   `logs/DebugPy_StatusBarUnblock.log` las líneas con el pid de esa sesión (el
   archivo es de la última sesión con ventana que arrancó). Para saber si la PC hace
   contestar tarde a un servidor de prioridad baja, `Monitor_Pasivo/sonda_loopback.py`
   (las dos variantes a la vez), y para ver qué procesadores estaban ocupados,
   `Monitor_Pasivo/cpu_grupos.py`.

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
| Convert to DWAA | `logs/DebugPy_ConvertToDWAA.log` | `refresh_clips_for_folders()` (inicio y fin, por carpeta) |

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
   - `Pull Status` (`v3.91`): `close_previous_flow_pull_windows()` cierra ventanas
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
3. **`VersionScanner().doScan()` innecesario en `Pull Status` (`v3.91`)**:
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
| `GUI_Table` tras 3x Pull Status + `close()` | Retenida en memoria | `0 / 0 / 0` vivas | `0` vivas |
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
- `LGA_HieroTools/LGA_NKS_StatusBarUnblock.py`: `FrameServerStatusProxy`
  (`isRunning()`, `_lga_guard()`, `_lga_forget()`, `_lga_loop()`, `_lga_note()`,
  `_lga_why()`, `_lga_shutdown()`), `install()`, `restore()`, `_take_out()`,
  `is_enabled()`, `_start_deferred()`, `_gui_app()`, `_main_window()`,
  `_register_shutdown()`, `_on_shutdown()`, `_log_path()`, constantes
  `ENV_SWITCH`, `ENV_LOG` y `GUARDED`.
  Import: `import LGA_NKS_StatusBarUnblock` (nombre pelado: así lo carga el
  arranque). Pruebas: `LGA_HieroTools/tests/test_statusbar_unblock.py`.
- `LGA_HieroTools_Startup.py`: lista `MODULES`, que se recorre con
  `importlib.import_module()` y carga el módulo anterior.
- Del host, sin tocar: `hiero/ui/FnStatusBar.py` (`updateStatusBar()`,
  `restartServer()`, `restartServerAsync()`, `startMonitoring()`,
  `_handleServerUnreachable()`); `hiero/ui/nuke_bridge/initFrameServer.py`
  (`isFrameServerEnabled()`, `startServerIfEnabled()`);
  `hiero/ui/nuke_bridge/FnNsFrameServer.py` (`startServer()`, `stopServer()`,
  `isServerRunning()`); `foundry/frameserver/nuke/frameserver.py`
  (`FrameServer.start()`, `FrameServer.stop()`, `FrameServer.getStatus()`,
  `FrameServer.isRunning()`, `FrameServer.CLIENT_URL`,
  `FrameServerSingleProcessConnection.attachToServer()`);
  `foundry/zmq/__init__.py` (el `LINGER` de 1000 ms de todo `Context`);
  `foundry/frameserver/log.py` (`getLogger()`, el `StreamHandler` a stderr).
- `LGA_HieroTools/+Building_Blocks/explore_zmq_term_en_vuelo.py`: `run()`,
  `run_hilo_de_interfaz()`, `consulta()`.
- `LGA_HieroTools/+Building_Blocks/DevLink_Aparte/devlink_aparte.py`:
  `bloque_entorno()`, constantes `ENV_SIN_FRAMESERVER` y `ENV_LOG_BARRA`.
- `LGA_HieroTools/+Building_Blocks/Monitor_Pasivo/`: `monitor_proceso.py`,
  `monitor_sistema.py`, `analizar_cache_fondo.py`, `detectar_guardados.py`
  (`buscar_guardados()`), `resumen_latencia.py` (`por_tramos()`, `alrededor()`),
  `detectar_ticks.py` (`clasificar()`, `por_tramos()`), `sonda_loopback.py`
  (`medir()`, `resumen()`), `cpu_grupos.py` (`leer()`, `uso()`).
- `LGA_HieroTools/+Building_Blocks/Heap_Guardado/`: `medir_heap_nks.py`
  (`costo_heap()`, `firma_heap()`, `medir()`; se manda por dev-link),
  `repro_heap_guardado.py` (`guardado()`, `costo()`, `correr()`; corre fuera de
  Nuke), `pila_nativa.py` (`caminar()`, `hilos_del_proceso()`),
  `ver_pila_activos.py`, `segment_heap_nuke.ps1` (`estado`, `activar`,
  `desactivar`), `Reporte_Foundry_borrador.md`.
- `LGA_HieroTools/LGA_NKS_RemoteNav.py`: `disabled_by_env()` (constante
  `ENV_SWITCH`): una instancia de prueba no se queda con el puerto de Remote Nav.
  Detalle en `Docu_RemoteNav.md`.
- `LGA_HieroTools/+Building_Blocks/explore_nks_lentitud_ciclos.py`: sonda por
  ciclos (`iniciar()`, `aislar()`, `abrir_proyecto()`, `contexto()`, `switch()`,
  `pull()`, `snap()`, `comparar()`, `regla()`, `lag()`, `procesos()`).
- `LGA_HieroTools/+Building_Blocks/DevLink_Aparte/devlink_aparte.py`:
  `preparar_perfil()` (carpeta de usuario privada y caché al 3 %),
  `bloque_entorno()` (apaga Remote Nav y el frame server en la instancia),
  `borrar_latidos()`, `puertos_escuchando()`.
- Pruebas: `LGA_HieroTools/tests/test_shotsync_core.py`,
  `LGA_HieroTools/tests/test_context_profile.py`,
  `LGA_HieroTools/tests/test_statusbar_unblock.py`.
- La lista de lo que hay que ajustar en una instalación nueva:
  `Docu_NKS_Recien_Instalado.md`.

Lo anterior:

- `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_ProcessStats.py`:
  `process_handle_count()`, `process_stats()`.
  Import: `from LGA_NKS_Shared.LGA_NKS_ProcessStats import process_stats`.
- `LGA_HieroTools/LGA_NKS_Shared/LGA_QtAdapter_HieroTools.py`:
  `QtWidgets`, `QtGui`, `QtCore`, `Qt`, `is_widget_alive()`, `iter_live_widgets()`,
  `live_top_level_widgets()` (en vez de `QApplication.topLevelWidgets()`),
  `without_gc()` (obligatorio para `children()`, `findChildren()` y `findChild()` sobre ventanas de Hiero o de otra tool:
  `without_gc(widget.children)`). Los dos pausan el recolector de Python mientras PySide arma la lista; si corre ahí y
  destruye un widget que falta, Nuke se cierra con 0xC0000005. Reproducido en `tests/test_gc_children.py`.
- `LGA_NKS_Shared\LGA_NKS_GcPause.py` → `pause_gc()`: la misma pausa mientras trabaja un hilo propio (`PushPreflight`
  de Push). Es una sola cuenta: con dos hilos a la vez el recolector vuelve cuando terminan los dos.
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
  `_handles_log_text()`, `refresh_clips_for_folders()`, `_read_header()`.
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
