> **Regla de documentacion**: este archivo describe el estado actual del codigo. No es un historial de cambios, changelog ni bitacora temporal.

# Convert to DWAA (Edit Panel)

## Por que existe

Los plates y comps EXR en PIZ o ZIP pesan mucho y, una vez que el plano avanza, no hace falta
conservarlos sin perdida. El boton `Convert to DWAA` del Edit Panel los recomprime a DWAA 45
**en su misma carpeta** y borra los originales, para liberar disco sin salir de NKS ni rearmar
el timeline. En el plano de prueba (3840x2160, 123 cuadros) cada secuencia paso de 3,16 GB a
0,85 GB.

No cambia el espacio de color: solo cambia la compresion. Los atributos del header
(`chromaticities`, los de terceros) se conservan.

## Flujo

1. Se seleccionan uno o varios clips en el timeline y se aprieta el boton.
2. Por cada clip se toma la **carpeta** de su secuencia EXR (sin repetir carpetas).
3. En un hilo aparte se chequea cada carpeta (ver "Que se descarta").
4. No hay cartel de confirmacion: lo que se puede convertir se encola directo. Lo descartado
   de una seleccion mixta queda solo en el log. Si no hay NADA para convertir, un cartel
   lista cada carpeta con su motivo.
5. Cada secuencia entra como un job a la **cola global de transcode** del pack (la misma de
   Import Shot) y se abre la ventana `Transcode Queue`. **Entra en pausa** (flag
   `start_paused`, fila `Paused #n`): no se mueve ningun original a `Originals/`, no se
   convierte ni se hace rescan. Se puede seguir seleccionando y sumando; el boton `Play` de la
   ventana los arranca y la cola convierte de a uno. `Pause` frena antes del siguiente (el que
   corre termina: cortarlo dejaria los originales en `Originals/`). Cuando no queda ningun
   Convert to DWAA, la pausa se rearma sola para el proximo lote. Los jobs de Import Shot no
   llevan el flag y corren como siempre, aunque haya Convert to DWAA en pausa delante.
   **Por que (Lega, 2026-12-17):** «Podemos hacer que la conversión a DWAA arranque pausada
   [...] así yo voy tirando a la cola [...] y en un momento le doy play». Tras un Convert, NKS
   queda lento hasta reiniciarlo (ver `Docu_Fuga_Handles.md`): conviene juntar todo y
   convertir de una, con Studio recien abierto.
   **Cerrar NKS con la cola pausada la pierde** (vive en memoria). Cerrarlo con un job
   corriendo: el convert (proceso aparte) no muere con NKS, pero el borrado verificado de
   originales y el rescan los hace NKS, asi que los originales quedan en `Originals/` y la
   carpeta queda rechazada por el chequeo ("Originals/... already holds EXR") hasta
   revisarla a mano. Ver «Cola que sobreviva al cierre» en `Docu_Fuga_Handles.md`.
6. Al terminar cada job (bien o mal) se le pide a NKS que vuelva a leer esos clips con
   `clip.rescan()`, y nada mas (ver "Nunca `viewer.flushCache()`").
7. Un clip seleccionado que en disco ya es DWAA no se convierte, pero se le corrige el texto
   `compressionName` si quedo viejo (ver abajo) y se rescanea; si son varios, todos en un
   solo recorrido de los proyectos. Si era lo unico seleccionado,
   el cartel lo informa: `already DWAA, old compression name fixed in N frames`.

La conversion la hace `TranscodeWorker` con `move_originals=True` y `delete_originals=True`:
mueve los EXR a `Originals/<carpeta>/`, escribe los convertidos en la carpeta original, valida
la cantidad y recien ahi borra `Originals/<carpeta>/`. Si algo falla, devuelve los originales.
Todas las protecciones estan en `LGA_NKS_Edit_Panel_py/LGA_import_shots_transcode.md`.

## Que se descarta (va al log; al cartel solo si no queda nada para convertir)

- Clips que no son secuencia EXR, o sin media.
- Carpeta inexistente (media offline).
- Carpeta con **mas de una secuencia EXR**: el worker mueve y convierte todo `*.exr` de la
  carpeta, asi que convertiria tambien secuencias que no se eligieron.
- `Originals/<carpeta>` ya con EXR de un transcode anterior.
- Secuencias que ya son DWAA o DWAB: recomprimir seria perder calidad dos veces.
- Carpetas que ya estan en la cola por un click anterior.

## Decisiones que no se deducen del codigo

- **Motor: el del pack, no Media Tools.** La app Media Tools no tiene ninguna entrada externa
  para encolar. Se midio si valia la pena traer su motor nativo (`p1_exr_gpu_pipeline`, modo
  fiel): 123 cuadros 4K PIZ -> DWAA 45 tardaron 12,8 s con el nativo y 15,0 s con
  `LGA_EXR_Convert.py` del pack, mismo tamano de salida y mismo header. La diferencia no
  justifica sumar un ejecutable y 13 DLL al pack.
- **NKS no deja los EXR tomados.** Medido en NKS 17.0v4 con un chequeo de handles desde otro
  proceso: en reposo, moviendo el playhead por 20 cuadros con el cache vaciado y despues de
  reproducir, cero archivos abiertos. Los abre solo mientras los lee. Por eso alcanza con que
  el worker espere y reintente (hasta 20 s por archivo) en vez de pedirle a NKS que suelte
  nada. La espera cubre tambien una lectura que dure mas de lo medido.
- **El atributo de texto `compressionName`.** Nuke, al renderizar, escribe en el header del EXR
  un atributo de TEXTO `compressionName` (`"PIZ Wavelet (32 scanlines)"`), aparte del atributo
  real `compression`. NKS muestra ese texto (burn-in, `media.exr.compressionName`); si el EXR no
  lo trae, lo deduce de `compression`. Recomprimir cambia `compression` pero copia el texto tal
  cual, asi que un comp de Nuke pasado a DWAA seguia diciendo PIZ para siempre, mientras que un
  plate de camara (que no trae el atributo) se veia bien. Por eso las primeras pruebas, hechas
  con un plate, no lo mostraron.
  - `LGA_NKS_Shared/LGA_EXR_CompressionName.py` deja ese texto con el nombre que usa Nuke para
    la compresion real (`DWAA`, `Zip (16 scanlines)`...). Reescribe **solo el header**: los
    chunks de pixeles se copian byte a byte y la tabla de offsets se corre lo que cambio el
    largo del header. No hay recompresion ni perdida (verificado con `oiiotool --diff` en 124
    cuadros: identicos; 124 cuadros 4K en 1,4 s). Escribe a un temporal al lado y reemplaza de
    forma atomica. No toca EXR multiparte ni archivos que no puede interpretar. Si el EXR no
    trae el atributo, no lo agrega.
  - `LGA_EXR_Convert.py` lo llama sobre cada EXR que termina de escribir
    (`_fix_compression_name`), asi que toda conversion nueva (este boton e Import Shot) sale
    bien. Si el arreglo falla, el cuadro igual cuenta como convertido y queda el aviso en
    `logs/debugPy_EXRConvert.log`.
  - Para una secuencia ya convertida con la etiqueta vieja: seleccionarla y apretar el boton
    (paso 7), o correr el script suelto con el Python del pack:
    `python.exe -I LGA_EXR_CompressionName.py <carpeta>`.
- **El nivel DWA va anotado en `dwaCompressionLevel`.** NKS y el burn-in muestran `DWAA 45`
  solo si el header trae el atributo float `dwaCompressionLevel` (`exr/dwaCompressionLevel`,
  ver `_clip_codec()` en `LGA_NKS_BurnIn_py/LGA_NKS_BurnIn_Logic.py`); sin el, dicen `DWAA` a
  secas. El recompress puro del pack va por `exrmetrics`, que comprime con el nivel pedido
  pero **no lo escribe** en el header. El motor nativo de Media Tools si lo escribe, y por eso
  sus convertidos mostraban el 45 y los de este boton no. `fix_file(..., dwa_level=N)` de
  `LGA_EXR_CompressionName.py` lo agrega (o lo corrige) en la misma reescritura de header, y
  `LGA_EXR_Convert.py` lo pasa en cada cuadro DWAA/DWAB. El atributo es informativo: no cambia
  como se decodifica el archivo (`oiiotool --diff` identico).
  - Una secuencia DWAA **sin** el atributo no se corrige sola al apretar el boton: el nivel
    real no se puede leer del archivo y no se inventa. Si se sabe con que nivel se convirtio,
    se anota con `python.exe -I LGA_EXR_CompressionName.py --dwa-level 45 <carpeta>`.
- **Nunca `viewer.flushCache()` despues de convertir.** La primera version lo llamaba junto
  con el rescan y rompia dos cosas en NKS 17.0v4: el visor quedaba clavado en el ultimo cuadro
  (cambiar de clip o mover el playhead no leia nada; solo volvia al pasar a otra secuencia y
  regresar) y el clip seguia informando `PIZ Wavelet` en `media.exr.compressionName` (se ve en
  el burn-in). Medido con el hash de `viewer.image()` en cuatro variantes sobre copias del mismo
  plate:

  | Refresco al terminar | Visor | Compresion informada |
  |---|---|---|
  | `rescan()` + `flushCache()` | clavado | a veces DWAA, a veces la vieja |
  | solo `flushCache()` | clavado | la vieja |
  | nada | anda, pero muestra cuadros cacheados del original | la vieja |
  | `solo rescan()` | anda y relee los cuadros nuevos | DWAA |

  Confirmado de nuevo en NKS 17 (instancia aparte, sonda `explore_nks_slowdown_debug.py:run_test_e_clean()`): reemplazar un EXR `piz` por `dwaa` y correr solo `hiero.ui.flushAllViewersCache()` + `clip.mediaSource().refresh()` + `viewer.resumeCaching()` deja `exr/compressionName` en el valor viejo (`PIZ Wavelet (32 scanlines)`) y cuadros negros; `clip.rescan()` es necesario para actualizar la metadata del `MediaSource` y relanzar la lectura (`DWAA`, `exr/compression = 8`). Por eso se conserva `clip.rescan()`. En modo `--studio`, `nuke.memory("free")` no existe (`AttributeError`).

  Con dos jobs seguidos, solo `rescan()` deja los dos clips en DWAA. Un `rescan()` tardio
  tambien corrige un clip que quedo con la compresion vieja (por eso el paso 7 del flujo).
  Con el visor ya contaminado por un `flushCache()`, `clip.refresh()`, `MediaSource.refresh()`,
  `reconnectMedia()` y un `MediaSource` nuevo de la misma ruta no arreglan nada.
- **El refresco de cada job no se agrupa con el siguiente.** Buscar los clips de una carpeta
  recorre los bins de todos los proyectos (`refresh_clips_for_folders()`), pero la cola
  convierte de a uno: entre dos finales pasa una conversion entera (15 s con 123 cuadros 4K).
  Juntarlos obligaria a que el clip ya convertido espere al siguiente, y una espera corta no
  juntaria nada. Se agrupa solo lo que esta listo a la vez: los clips que ya eran DWAA.
- **Sin confirmacion antes de encolar.** La primera version preguntaba, porque DWAA es con
  perdida y los originales se borran. Se saco a pedido de Lega: el boton se usa para ir
  seleccionando y sumando a la cola, y el cartel frenaba ese ritmo. No volver a ponerlo.
  Mientras un job corre, `Skip Current` en la cola lo corta y devuelve los originales.
- **El estado vive en el manager de la cola.** El Edit Panel vuelve a ejecutar el archivo del
  script en cada click, asi que las carpetas en curso y la numeracion de filas se guardan en
  `manager._convert_dwaa_state`, y el coordinador se recrea heredandolo.
- **Import Shot no recarga la cola si esta ocupada.** `LGA_import_shots.py` recargaba el
  modulo de la cola cada vez que se abria sin ventanas de Import Shot visibles; con un Convert
  to DWAA en curso eso creaba un segundo manager y dos conversiones a la vez
  (`_transcode_queue_is_busy`).
- **Solo Windows.** El worker usa el Python y los binarios de `LGA_NKS_Shared/OIIO_Win` y
  `OpenEXR_Win`. Sin ellos el job falla antes de mover un solo EXR, nombrando lo que falta.

## Referencias tecnicas

| Archivo | Clases / funciones clave |
|---|---|
| `LGA_HieroTools/LGA_NKS_Edit_Panel.py` | boton `Convert to DWAA`, `convert_to_dwaa()`, `TOOLTIP_CONVERT_TO_DWAA`. Color propio `#266612`, el verde de `Delivery Apr` del Flow Panel, porque es el unico boton del panel que borra originales |
| `LGA_HieroTools/LGA_NKS_Edit_Panel_py/LGA_NKS_ConvertToDWAA.py` | `main()`, `_selected_exr_folders()`, `_check_folder()`, `_read_header()`, `_fix_stale_label()`, `_ScanTask`, `ConvertCoordinator` (`start()`, `_on_scan_done()`, `_enqueue()`, `_on_sequence_done()`), `refresh_clips_for_folders()`, `_coordinator()` |
| `LGA_HieroTools/LGA_NKS_Edit_Panel_py/LGA_import_shots_transcode_queue.py` | `TranscodeQueueManager` (`enqueue_jobs()`, `is_busy()`, `skip_active_job()`), `get_manager()` (`from LGA_NKS_Edit_Panel_py.LGA_import_shots_transcode_queue import get_manager`) |
| `LGA_HieroTools/LGA_NKS_Edit_Panel_py/LGA_import_shots_transcode_queue_ui.py` | `TranscodeQueueWindow`, `show_queue_window()`, estado `⚠ DONE` |
| `LGA_HieroTools/LGA_NKS_Edit_Panel_py/LGA_import_shots_transcode.py` | `TranscodeWorker` (`_transcode_sequence()`, `_move_one_exr_patient()`, `_move_exrs()`, `_restore_exrs()`, `_remove_empty_buffer_dirs()`), `_cleanup_after_success()` |
| `LGA_HieroTools/LGA_NKS_Edit_Panel_py/LGA_import_shots.py` | `_transcode_queue_is_busy()` |
| `LGA_HieroTools/LGA_NKS_Shared/LGA_EXR_Convert.py` | convertidor por cuadro que lanza el worker; `convert_one()`, `_fix_compression_name()` |
| `LGA_HieroTools/LGA_NKS_Shared/LGA_EXR_CompressionName.py` | `inspect()`, `read_dwa_level()`, `fix_file()`, `fix_folder()`, `NUKE_COMPRESSION_NAMES`, `main()` (`from LGA_NKS_Shared import LGA_EXR_CompressionName`; el convertidor lo carga por ruta porque corre aislado) |
| `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_MessageBox.py` | `show_info()` (`from LGA_NKS_Shared.LGA_NKS_MessageBox import show_info`) |
| `LGA_HieroTools/+Building_Blocks/explore_exr_locks.py` | sonda de la medicion de handles (no se publica) |
| `LGA_HieroTools/logs/DebugPy_ConvertToDWAA.log` | log del boton, pisado en cada click |
