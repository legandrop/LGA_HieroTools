# Nuke Studio recién instalado: qué ajustar

## Por qué existe este documento

El 2026-12-22 se encontró por qué Nuke Studio se iba poniendo «ultra lento» con
el uso. Eran tres causas y ninguna era del pack: una es un ajuste de Nuke
Studio, otra es de cómo Nuke le pide memoria a Windows y la tercera es de la
barra de estado del host. Dos de ellas vuelven cada vez que se instala una
versión nueva de Nuke, se arma una PC o se arranca con una carpeta `.nuke`
limpia. Esta es la lista de lo que hay que dejar hecho y cómo comprobarlo. Las
mediciones y el porqué de cada punto están en `Docu_Fuga_Handles.md`.

Se midió en Nuke Studio 16.0v4 y 17.0v4 en Windows. En Hiero no se midió: es el
mismo ejecutable con otra opción de arranque (`--hiero`), y qué le toca de cada
punto está en «Quien usa Hiero», que es también lo que hay que decirle a otro
usuario que se queja de lentitud. La columna de macOS dice qué se sabe y qué no.

## La lista

| # | Qué pasa si no se hace | Qué hay que hacer | Windows | macOS | Estado |
|---|---|---|---|---|---|
| 1 | Cada vez que NKS deja de ser la aplicación activa suelta su caché de reproducción entero; al volver, 30 a 40 s con la interfaz 30 a 50 veces más lenta | Dejar destildado «clear cache when the application goes to the background» y comprobarlo en los archivos | Sí | Mismo ajuste y mismos archivos; sin medir | Confirmado |
| 2 | La interfaz da un tirón de hasta un cuarto de segundo, una vez por segundo, cuando la PC está ocupada o el frame server no contesta | Nada a mano: lo arregla el pack desde v4.032 | Sí | El módulo carga igual; sin medir | Confirmado en 16.0v4 y 17.0v4 |
| 3 | Después del primer guardado del proyecto, todo lo que NKS hace de fondo frena la interfaz, hasta reiniciarlo | Un valor del registro de Windows por cada versión de Nuke (el «segment heap») | Sí, con permisos de administrador | No aplica | Confirmado en 17.0v4 |
| 4 | Varias instancias de NKS abiertas dejan a la PC sin memoria | No abrir más de una con el caché grande | Sí | Sí | Regla de uso |

Para saber cuál de las tres es la que se está sintiendo:

| Lo que se nota | Causa | Cómo se confirma |
|---|---|---|
| Lento durante medio minuto justo al volver a NKS desde otra aplicación | 1 | La memoria del proceso cae decenas de GB cada vez que NKS pasa a segundo plano |
| Tirones cortos y parejos, uno por segundo, aunque no se esté haciendo nada pesado | 2 | `Monitor_Pasivo/detectar_ticks.py`, o el log del módulo del pack |
| Lento después de cambiar de timeline o de mover el playhead, peor cuanto más rato lleva abierto; reiniciar NKS lo arregla por un rato | 3 | `Heap_Guardado/medir_heap_nks.py`: un bloque de 300 KB cuesta más de 100 µs |

## Quien usa Hiero: qué decirle

**Lo de todos los días:** actualizar Hiero Tools a la v4.032 o posterior y
reiniciar Hiero. Eso arregla el punto 2 solo. Los puntos 1 y 3 no los puede
arreglar el pack: uno es una preferencia y el otro un valor del registro de
Windows.

**Si igual anda lento**, en este orden, y parando en el primero que lo resuelva:

1. En Preferences, sección Performance (Caching), destildar «clear cache when
   the application goes to the background». Es gratis y no tiene contras. Los
   detalles están en el punto 1.
2. Si se pone lento con el uso y reiniciar lo arregla por un rato: reiniciar
   Hiero es lo que se puede hacer sin permisos.
3. Si eso pasa seguido, poner el segment heap (punto 3). En la PC de esa
   persona, abrir PowerShell o el Símbolo del sistema **como administrador**,
   correr el `reg add` del punto 3 con el ejecutable de su versión
   (`Nuke16.0.exe`, `Nuke17.0.exe`; **no** hay un `Hiero.exe`) y reiniciar Hiero.

No hace falta ponerle el segment heap a quien no tiene el problema: cambia el
administrador de memoria de todo lo que corre con ese ejecutable, también Nuke y
los renders, y todavía no se probó en sesiones largas.

**Qué tan seguro es esto en Hiero** (leído en el código de Nuke 17.0v4, sin medir):

| Punto | En Hiero |
|---|---|
| 1. Caché al perder el foco | Mismo programa y misma preferencia. Se nota según el tamaño del caché de cada PC |
| 2. Barra de estado | Le toca: `initHiero.py` importa `initFrameServer.py`, y la barra sólo saltea la consulta en Hiero Player. El módulo del pack se pone igual |
| 3. Heap después de guardar | Mismo ejecutable y mismo formato de proyecto: se espera lo mismo, más notorio cuanto más grande es el proyecto. El valor del registro también le vale, porque va por nombre de ejecutable |

## 1. Que NKS no vacíe el caché al perder el foco

**Qué es.** En Preferences, sección Performance (Caching), hay dos tildes
sobre lo que hace NKS cuando pasa a segundo plano. El que importa es «clear
cache when the application goes to the background»: tildado, NKS suelta el
caché de reproducción entero cada vez que se pasa a otra aplicación y lo vuelve
a reservar al volver. Con el caché al 30 % de 192 GB son 58 GB por vuelta.

**Qué hay que hacer.** Dejarlo **destildado**, y después mirar los archivos,
porque lo que manda es el archivo y no lo que muestra el diálogo:

1. `uistate.ini` de la carpeta `.nuke` del usuario (`%USERPROFILE%\.nuke\` en
   Windows, `~/.nuke/` en macOS), sección `[viewer]`:

       playbackCacheClearOnBackground=false

   Ese archivo lo comparten todas las versiones de NKS instaladas.
2. Si en la PC se usa NKS 16: `preferences16.0.nk`, en la misma carpeta, no
   tiene que decir `clear_cache_in_background true`. NKS 16 pisa `uistate.ini`
   al arrancar con lo que tenga guardado ahí, así que corregir sólo
   `uistate.ini` dura hasta el próximo arranque de NKS 16.

Un NKS abierto toma el cambio de `uistate.ini` sin reiniciar.

**Con qué viene de fábrica.** El default del knob es destildado, en 16.0v4 y en
17.0v4. En la PC donde se encontró el problema estaba tildado. Una instalación
nueva en una PC que ya tuvo Nuke hereda la carpeta `.nuke` con lo que haya: no
suponer, mirar los dos archivos.

**Por qué no alcanza con mirar el diálogo.** En NKS 17 el knob de Preferences
y lo que rige pueden no coincidir. Medido el 2026-12-22 en 17.0v4: con
`playbackCachePauseOnBackground=true` en `uistate.ini`, el knob
`pause_caching_in_background` figuraba en `False`. Y cambiar el knob por script
no cambia ni el ajuste ni el comportamiento.

**Cómo se comprueba.** A ojo: con un proyecto abierto, mirar la memoria de
`Nuke17.0.exe` en el Administrador de tareas, pasar a otra aplicación y volver.
Si cae decenas de GB al salir y sube de nuevo al volver, está prendido. Con
herramienta, sin tocar NKS: `Monitor_Pasivo/monitor_proceso.py` deja un CSV y
`Monitor_Pasivo/analizar_cache_fondo.py` dice cuántas salidas de primer plano
soltaron el caché.

**Nuke 17.1 y posteriores.** La documentación de Foundry de 17.1 lista el
ajuste separado en dos, «clear timeline Viewer cache when the application goes
to the background» y «clear comp Viewer cache…», y aclara que sólo se pueden
tildar con su par de «pause…» tildado. No se midió en esa versión: al
instalarla, repetir la comprobación de la memoria.

### El otro tilde: es de gusto

«pause caching when the application goes to the background»
(`playbackCachePauseOnBackground` en `uistate.ini`): con NKS en segundo plano
el visor no cambia de imagen aunque el playhead se mueva —lo mueve Remote Nav
cuando se navega desde otra aplicación—, y al volver queda la imagen vieja
hasta mover el playhead. No frena nada. Se deja como le guste a quien trabaja.

## 2. La barra de estado: no hay nada que hacer a mano

**Qué es.** La barra de estado de Nuke Studio le pregunta al frame server (el
proceso de Nuke que hace los renders de fondo) si está vivo, una vez por
segundo, desde el hilo de la interfaz, y espera la respuesta hasta 250 ms. Con
la PC ocupada el frame server contesta tarde, y la interfaz se frena ese rato.

**Qué hay que hacer.** Tener el pack en v4.032 o posterior. El módulo
`LGA_NKS_StatusBarUnblock` carga solo con el pack y saca esa consulta del hilo
de la interfaz. Un NKS que ya estaba abierto cuando se actualizó el pack no lo
tiene hasta reiniciarlo.

**Cómo se comprueba.** En esa misma sesión, desde el Script Editor:

    import hiero.ui; print(type(hiero.ui.mainStatusBar.frameServerInstance).__name__)

Tiene que decir `FrameServerStatusProxy`. Si dice `FrameServer`, el módulo no
está puesto en esa sesión.

El log (`LGA_HieroTools/logs/DebugPy_StatusBarUnblock.log`) dice por qué. Es uno
solo para todos los Nuke Studio que cargan el pack y cada sesión lo pisa al
arrancar: mirar la fecha de la primera línea y el pid, que va en cada línea. De
esa sesión tiene que haber un `instalado: ...` y, unos segundos después, `la
barra de estado ya pide el estado por el intermediario`. Un `no instalado: ...`
dice que Foundry cambió la barra en esa versión de Nuke y el módulo no tocó
nada: hay que revisarlo. Desde afuera, `Monitor_Pasivo/detectar_ticks.py` sobre
el CSV de `monitor_proceso.py` cuenta los tirones; con el módulo cargado no
debería quedar ninguno.

**Para comparar con y sin.** `LGA_HIEROTOOLS_STATUSBAR_UNBLOCK=0` en el entorno
de ese lanzamiento deja la barra como viene.

**No desactivar el frame server en una instalación de trabajo.** Nuke lo
permite (`NUKE_DISABLE_FRAMESERVER`), pero sin frame server no hay renders de
fondo ni exports por Nuke. Esa variable es sólo para instancias de prueba (ver
más abajo).

## 3. El segment heap (sólo Windows)

**Qué es.** Cada guardado del proyecto —el autoguardado o un Ctrl+S— deja
fragmentado el administrador de memoria del proceso (el «heap» de Windows), y
desde ahí pedir un bloque de 64 a 480 KB cuesta 50 a 200 veces más. Con NKS
quieto no se nota; cuando lee cuadros de fondo, la interfaz espera: cambiar de
timeline pasa de 9 s de trabajo de fondo a 24 s, y repintar el timeline de 6 ms
a 185 ms. No se recupera hasta reiniciar NKS.

**El arreglo.** Windows 10 y 11 traen otro administrador de memoria,
el segment heap, que no se degrada al guardar (medido dentro de NKS), y
dejan elegirlo por ejecutable con un valor del registro. Hay que ponerlo una
vez por cada versión de Nuke instalada, porque va por nombre de ejecutable
(`Nuke16.0.exe`, `Nuke17.0.exe`), con permisos de administrador:

    reg add "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Image File Execution Options\Nuke17.0.exe" /v FrontEndHeapDebugOptions /t REG_DWORD /d 8 /f

Vale para todo proceso con ese nombre que arranque después (Nuke Studio, NukeX,
los workers del frame server); un Nuke ya abierto no cambia hasta reiniciarlo.
Se deshace borrando el valor:

    reg delete "HKLM\SOFTWARE\Microsoft\Windows NT\CurrentVersion\Image File Execution Options\Nuke17.0.exe" /v FrontEndHeapDebugOptions /f

**Estado: confirmado en NKS 17.0v4 (2026-12-22).** Medido en una instancia de
prueba, con una copia de un proyecto grande y dos guardados: un bloque de 300 KB
sigue costando 1 µs (con el heap de siempre pasa a ~260), cambiar de timeline
pide 5 a 8 s de trabajo de fondo (antes, 27 a 35) y repintar el timeline mientras
tanto tarda 3 a 5 ms (antes, 190 a 280). El guardado tarda 4 s en vez de 10 y deja
~0,4 GB más de memoria en el proceso, parecido a antes. La tabla está en `Docu_Fuga_Handles.md`, «Segunda
causa». En 16.0v4 el valor es el mismo, pero no se midió; tampoco una sesión de
varias horas.

Para comprobarlo en una PC: `Heap_Guardado/medir_heap_nks.py` informa la firma
del heap, `0xDDEEDDEE` con el segment heap y `0xFFEEFFEE` con el de siempre.

Sin el valor del registro, lo único que sirve es **reiniciar NKS**: queda como
nuevo hasta el primer guardado. Cambiar el intervalo del autoguardado no sirve,
porque el daño llega con el primero y un Ctrl+S hace lo mismo.

En macOS no aplica: es el administrador de memoria de Windows. No se midió si
Nuke en macOS tiene un problema equivalente.

## 4. Una sola instancia con el caché grande

Nuke Studio reserva al arrancar su caché de reproducción entero, tenga o no un
proyecto abierto: el porcentaje de la RAM que diga `playbackcacheSize` (sección
`[viewer]` de `uistate.ini`; en Preferences, el tamaño del playback cache). Con
el 30 % de 192 GB son ~58 GB por instancia. Esa memoria no está en uso, pero
cuenta contra lo que Windows puede comprometer: con varias instancias abiertas
la PC se queda sin memoria aunque sobre RAM, y todas dejan de responder mientras
Windows agranda el archivo de paginación.

No hay nada que configurar: no abrir dos Nuke Studio de trabajo a la vez en la
misma PC, o bajar ese porcentaje si hace falta.

## Instancias de prueba

Un Nuke Studio que se abre para probar algo mientras otro está en uso tiene
que arrancar con:

- el caché de reproducción chico (3 %), por el punto 4;
- `LGA_HIEROTOOLS_REMOTENAV=0`, para no quedarse con el puerto de Remote Nav
  del NKS de trabajo (`Docu_RemoteNav.md`);
- `NUKE_DISABLE_FRAMESERVER=1`, para no lanzar el frame server de la PC. El
  frame server es uno solo, lo lanza el primer NKS que arranca y los demás se
  enganchan: si lo lanza la instancia de prueba y esa instancia se cierra de
  golpe, los demás se quedan sin frame server hasta que uno lanza otro;
- `LGA_HIEROTOOLS_STATUSBAR_LOG=<otro archivo>`, para no pisar el log del
  módulo de la barra de estado del NKS de trabajo, que es el que se mira para
  saber si el arreglo del punto 2 está puesto.

`+Building_Blocks/DevLink_Aparte/devlink_aparte.py` hace las cuatro cosas.

## Al instalar una versión nueva de Nuke

1. Abrir NKS, mirar el tilde del punto 1 y los dos archivos.
2. Abrir un proyecto, pasar a otra aplicación y volver, mirando la memoria.
3. Comprobar el módulo de la barra de estado como dice el punto 2: la línea
   del Script Editor tiene que decir `FrameServerStatusProxy`.
4. Windows: agregar el valor del registro del punto 3 para el ejecutable nuevo.

## Referencias técnicas

- `LGA_HieroTools/LGA_NKS_StatusBarUnblock.py`: `FrameServerStatusProxy`
  (`isRunning()`), `install()`, `restore()`, `is_enabled()`, constantes
  `ENV_SWITCH` (`LGA_HIEROTOOLS_STATUSBAR_UNBLOCK`) y `ENV_LOG`
  (`LGA_HIEROTOOLS_STATUSBAR_LOG`). Log:
  `LGA_HieroTools/logs/DebugPy_StatusBarUnblock.log`.
  Import: `import LGA_NKS_StatusBarUnblock` (nombre pelado: así lo carga el
  arranque).
- `LGA_HieroTools_Startup.py`: lista `MODULES`, que se recorre con
  `importlib.import_module()` y lo carga.
- `LGA_HieroTools/LGA_NKS_RemoteNav.py`: `disabled_by_env()`
  (`LGA_HIEROTOOLS_REMOTENAV`).
- Del host, sin tocar: `hiero/ui/FnStatusBar.py` (`updateStatusBar()`),
  `hiero/ui/nuke_bridge/initFrameServer.py` (`isFrameServerEnabled()`,
  `startServerIfEnabled()`), `hiero/ui/nuke_bridge/initHiero.py` (lo importa en
  Hiero).
- Ajustes de NKS: `uistate.ini`, sección `[viewer]`, claves
  `playbackCacheClearOnBackground`, `playbackCachePauseOnBackground` y
  `playbackcacheSize`; knobs `clear_cache_in_background` y
  `pause_caching_in_background` del nodo de Preferences.
- `LGA_HieroTools/+Building_Blocks/Monitor_Pasivo/`: `monitor_proceso.py`,
  `analizar_cache_fondo.py`, `detectar_ticks.py`, `detectar_guardados.py`.
- `LGA_HieroTools/+Building_Blocks/Heap_Guardado/`: `medir_heap_nks.py`
  (`firma_heap()`, `costo_heap()`), `segment_heap_nuke.ps1` (`estado`,
  `activar`, `desactivar`: pone y saca el valor del registro en todos los
  `Nuke<versión>.exe` instalados), `repro_heap_guardado.py`.
- `LGA_HieroTools/+Building_Blocks/DevLink_Aparte/devlink_aparte.py`:
  `bloque_entorno()`, `preparar_perfil()`.
- Mediciones: `Docu_Fuga_Handles.md`, secciones «Causa principal», «Segunda
  causa» y «Tercera causa».
