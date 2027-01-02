> **Regla de documentacion**: este archivo recopila aprendizajes sobre soft
> effects custom (gizmos en el timeline) de Hiero/Nuke Studio. No es un
> historial ni changelog; cada seccion describe un problema concreto, las
> opciones probadas y la solucion ganadora. Nacio del desarrollo de
> LGA_BurnIn (ago 2026), la primera herramienta del pack que registra un
> soft effect propio.

# Aprendizajes — Soft Effects custom (gizmos) en Hiero/Nuke Studio

Un "soft effect" del timeline es un nodo de Nuke con render GPU. Un soft
effect custom es un **gizmo** (Group serializado como `.gizmo`) registrado
en el menu Effects. Todo lo de aca abajo se midio en Nuke Studio 17.0v4
sobre Windows; las citas de doc oficial estan verificadas.

---

## Registro de un soft effect custom

Mecanismo oficial (ejemplo en
`<install>\pythonextensions\site-packages\hiero\examples\custom_soft_effect.py`,
y el menu real se arma igual en `hiero\ui\nuke_bridge\add_effect.py`):

```python
from hiero.ui import registerAction
action = QAction(QIcon("icons:Text.png"), "Mi Efecto", None)
action.setObjectName("foundry.timeline.effect.addMiEfecto")  # prefijo obligatorio
action.setData("MiGizmo")   # nombre de CLASE del nodo = nombre del archivo .gizmo
registerAction(action)
```

- El `.gizmo` tiene que estar en un plugin path (`nuke.pluginAddPath(carpeta)`).
- Correr esto en el startup (en este repo: un modulo en `MODULES` de
  `LGA_HieroTools_Startup.py`). Funciona igual que en el ejemplo real de la
  comunidad `mbires/hiero_custom_notes` (MIT, GitHub).

## Regla dura: que puede haber adentro del gizmo

Doc oficial (soft_effects.html): *"Soft effects have equivalent Nuke nodes
with the same name. **Only these nodes can be used in gizmos to create
custom soft effects**"* y *"Valid custom soft effects must have a GPUEngine
implementation"*. En la practica: Text2, Transform, Grade, etc. — la lista
del menu Effects. Un Read, Merge, Constant o Rectangle adentro del gizmo
**rompe el render en tiempo real** del timeline (aunque el export renderiza).
El fondo nativo de Text2 es rectangular y no se puede meter un nodo que
dibuje otra cosa; las esquinas redondeadas salen igual con glifos (ver
"Fondos redondeados sin BlinkScript", abajo).

**Confirmado otra vez, y con trampa (medido 2026-11-14, NKS 17.0v4):** un
gizmo con Crop + Expression + Merge2 (o un Rectangle solo, encima de la
entrada) no dibuja NADA en el visor del timeline, aunque el mismo gizmo en
`Read -> gizmo -> Write` renderiza perfecto. Un banco offline da por buena
una estructura que en el timeline no anda: validar SIEMPRE con
`viewer.image()` del timeline. Ademas, tres o mas Merge2 encadenados en el
gizmo tiran NKS 17 al renderizar en el timeline (crash nativo; con dos no,
con un Merge2 multi-A tampoco), y un `[python]` en un knob `disable`
tambien. Los paneles redondeados de LGA_BurnIn se hicieron con BlinkScript
por eso; la via de glifos de abajo lo vuelve innecesario.

## Fondos redondeados sin BlinkScript: una fuente de formas (medido 2026-11-23)

BlinkScript depende de la GPU y en maquinas sin una buena se vuelve lento,
asi que se busco otra via. Los soft effects que dibujan algo son solo Text2
(y BlinkScript); Rectangle, Constant y Merge no corren en el timeline, y
Blur y FilterErode del menu son Blink por dentro. Pero **Text2 dibuja
cualquier glifo de cualquier fuente**, y un rectangulo redondeado es un
glifo:

- Fuente propia `LGA Shapes` (generador:
  `+Building_Blocks/BurnIn/gen_LGA_Shapes_font.py`): tapa izquierda y derecha
  con radio de 0 a 50 % del alto (`U+E000+i`, `U+E100+i`) y bloques de
  1000/100/10/1 unidades (`U+E200`..`U+E203`). Un panel de w x h es UN Text2
  con `tapa + bloques + tapa` (`rr_message()` de la sonda): ancho exacto a
  0,1 % del alto, radio a 1 %.
- **Un Text2 compone todos sus glifos como una sola forma**: superponerlos
  no suma opacidad (medido con 0,5), y los glifos se solapan 30 unidades
  para que no haya costuras. Bordes con antialiasing limpio.
- Medido en el visor del timeline de NKS 17.0v4: posicion y tamano exactos
  al pixel con `xjustify left`, `yjustify bottom` y box = (x, y, ancho de
  sobra, y + h). El alto se fija con `global_font_scale = h / 100` y
  `font_size 100`: un `font_size` puesto por codigo no se aplica.
- Box angosto = el Text2 parte la linea y el panel sale en dos renglones:
  el box tiene que sobrar a lo ancho.
- **Text2 del timeline solo usa fuentes que Nuke escaneo al arrancar**
  (`nuke.getFonts()`); una fuente puesta por ruta en el knob `font` no
  dibuja nada. La fuente viaja en `LGA_NKS_Shared/fonts/`, que el startup
  suma a `NUKE_FONT_PATH`. En Windows esa variable se parte por `;`
  (medido): hasta el 23-11 el startup la armaba con `:` y ninguna fuente del
  pack se registraba.

**Un Text2 puede ubicar muchos textos (1-1-2027).** Con una fuente propia que
tenga glifos sin dibujo de avance positivo, y pares con kerning negativo para
retroceder, un solo mensaje pone campos y fondos en cualquier lugar. Es lo que
usa hoy LGA_BurnIn: seis Text2 en vez de 26, y prender el track baja de 1.489 a
356 ms. Medido en el visor:

- La GPU que gasta depende del alto del bloque de renglones, aunque esten
  vacios. Conviene un Text2 para lo de arriba y otro para lo de abajo, no uno
  del alto del cuadro (numeros en `Docu_LGA_BurnIn.md`, «Rendimiento»).
- Nuke redondea cada avance y cada kerning a pixeles enteros del tamano de
  letra: hay que hacer la cuenta con el mismo redondeo.
- Con la linea de base en una fraccion de pixel cada letra se redondea por su
  lado y el renglon ondula: la caja va en pixeles enteros.
- Lo que pesa es la cantidad de Text2 y de expresiones `[python]`. Una rutina
  TCL que arma todo el cuadro una vez y guarda el resultado casi no cuesta.
- El mensaje tiene que nombrar algo que cambie (`bi_rev`): Nuke no ve lo que
  cambia en variables TCL.

Trampas medidas al migrar LGA_BurnIn (23-11-2026), con un rect opaco y la
cobertura pixel a pixel:

- **El glifo queda 2 px mas arriba que la caja** con yjustify bottom, igual
  con 50 y con 200 px de alto: la caja baja 2 px (`_GLYPH_DY`).
- **El solape va SOLO hacia la izquierda.** Si el bloque se pasa a la
  derecha, con radio 0 el ultimo asoma detras de la tapa (3 % del alto de
  mas). Y un rectangulo de radio 0 arranca con un bloque SIN solape
  (`U+E210..E213`), o el primero se mete 3 % del alto hacia afuera. Radios
  menores al 3 % del alto van como 0.
- **Franjas de lado a lado**: el Text2 deja ~1,5 px sin cubrir justo en el
  borde derecho y en el de abajo de la imagen; las franjas pasan 6 px por
  afuera del cuadro (`_BLEED`).
- **Dos Text2 superpuestos si suman opacidad** (solo los glifos de UN Text2
  se componen como una forma): las franjas de los costados van entre la de
  arriba y la de abajo.
- **Expresion python en un knob escalar del .gizmo**: va con doble llave,
  `knob {{"\[python ...]"}}`. Con una sola, la carga tira `Bad curve data`.
- **Cache de fuentes**: Nuke guarda `<temp>/nuke/fontmapping.<version>.fcache`
  con un hash de las carpetas y no re-escanea una carpeta que ya conoce: una
  fuente nueva del pack no aparece hasta borrar ese cache. El startup lo
  borra si le falta alguna fuente del pack (`_refresh_font_cache`).

Sonda y captura: `+Building_Blocks/BurnIn/explore_rounded_glyphs.py` y
`explore_rounded_glyphs_NKS17.png`.

## El gran clasico: campos que no aparecen o aparecen todos apilados

Sintomas que tuvimos en LGA_BurnIn, en orden, con su causa real:

| # | Sintoma | Hipotesis probadas | Causa real |
|---|---------|--------------------|-----------|
| 1 | Solo un campo visible; los demas ni aparecen | ¿metadata? ¿modulo? | Las expresiones TCL del `message` SIN dependencia de `[frame]` se evaluan UNA sola vez al cargar (antes de conectar el input) y quedan vacias para siempre. **Siempre pasar `\[frame\]` en la expresion**, como hace el BurnIn nativo en sus 6 campos. |
| 2 | Colores condicionales muertos (knobs con expresion python en 0) | serializacion propia inventada | La serializacion de una expresion python en un knob numerico NO se escribe a mano: se setea en vivo con `setExpression()` y se captura con `knob.toScript()`. Formato real: `{"\[python \{...\}]"}` (comillas, `\[` y `\{` escapados). |
| 3 | Campos anclados top/right invisibles; bottom-left visibles | ¿justify roto en GPU? (falso) | Ver #4: era el mismo problema de posicionamiento. Con el gizmo bien armado, `xjustify right` / `yjustify top` desde archivo funcionan perfecto. |
| 4 | TODOS los campos apilados abajo a la izquierda, knobs y boxes correctos al dumpearlos por Python | ¿tooltip en knob 84? (no era) ¿aritmetica sin comillas en expresiones de box? (no alcanzo) | Los Text2 escritos a mano SIN los blobs de estado internos del nativo (`transforms`, `animation_layers`, `cursor_initialised`, `group_animations`, `center`, `old_message`) no inicializan su sistema de layout y el GPU los dibuja en el origen. **Copiar los bloques Text2 del `BurnIn.gizmo` nativo VERBATIM** y cambiar solo message/box/color/disable/font. |

### La tecnica que destrabo todo: el control byte a byte

Cuando "mi gizmo no funciona y no se por que", el experimento de control
definitivo es: **copiar el `BurnIn.gizmo` nativo tal cual con otro nombre**
(`LGA_TestBI.gizmo`), registrarlo por la via custom propia, y probarlo.

- Si la copia funciona (fue nuestro caso): el registro custom esta bien y el
  problema es el contenido del archivo propio → converger por diff contra el
  nativo, cambiando una cosa por vez.
- Si la copia fallara: el problema seria del mecanismo de registro o del
  entorno, no del archivo.

El `BurnIn.gizmo` nativo (`C:\Program Files\Nuke<ver>\plugins\BurnIn.gizmo`)
es LA referencia de sintaxis: 6 Text2 con knobs de usuario en el Group,
expresiones a `parent.*`, y todos los anclajes funcionando.

## setValue vs expresiones

Un `knob.setValue()` sobre un knob **con expresion** no pisa la expresion:
el valor mostrado puede cambiar en el dump pero la expresion sigue mandando.
Para mover un campo cuyo box esta expresado contra knobs del padre, se
setean **los knobs del padre**, no el box del Text2.

## Expresiones del timeline y Python propio

- Las expresiones `[python ...]` de un soft effect pueden importar modulos
  del startup (`__import__('MiModulo')`) — probado. Eso permite logica viva
  (comparaciones, config por proyecto) fuera del gizmo.
- Esas funciones corren POR FRAME: cachear todo lo costoso, no tirar nunca
  excepciones (devolver valores neutros y loguear una sola vez).

## Metadata disponible en el stream del timeline

Keys reales medidas con `[metadata keys input/*]` en un Text2 del timeline:
`input/width`, `input/height`, `input/frame`, `input/frame_rate`,
`input/timecode`, `input/filename`, `input/bitsperchannel`, `input/ctime`,
`input/mtime`, `input/filesize`, `input/filereader`. Ademas evaluan
`hiero/clip`, `hiero/project`, `hiero/sequence/frame_rate`.

- **El colorspace NO viaja en el stream**: hay que resolverlo por API
  (`clip.sourceMediaColourTransform()`), ubicando el clip por nombre, con cache.
- Ojo: el nombre de una key en el timeline puede diferir del que se ve en
  Nuke (caso real de foro: `exr/nuke/input/stime`). Ante una expresion que
  "no evalua", inspeccionar con `[metadata values]`.

## Persistencia por proyecto (viaja en el .hrox)

- `hiero.core.Tag` agregado a `project.tagsBin()` con
  `tag.metadata().setValue(...)` se serializa dentro del `.hrox` y sobrevive
  guardar/reabrir (probado). **Las keys DEBEN empezar con `tag.`** (RuntimeError
  si no).
- Clean Project del Projects Panel borra BinItems sin uso pero NO toca tags:
  un "clip fantasma" para transportar settings moriria; un tag no.

## Fondo de texto que "respira"

El fondo nativo de Text2 (`enable_background` etc., el mismo del BurnIn de
Foundry) abraza al texto. Con fuente proporcional, un `1` y un `8` miden
distinto y el fondo cambia de ancho con cada frame. Solucion: **fuente
monoespaciada para campos de digitos** (frame, timecode). No hay fondo de
ancho fijo nativo.

## Rotacion de Text2 (layouts verticales)

El knob `rotate` de Text2 es un proxy de UI sobre el layer seleccionado: el
transform real vive en el blob `animation_layers`
(`{1 11 centerX centerY tx ty sw sh skx sky rotate 0}`). Setear `rotate` por
codigo no rinde; **copiar el blob con `fromScript()`** desde un nodo rotado a
mano si funciona (probado). El center va horneado en pixeles: recalcular por
formato.

## BlinkScript en el timeline (lo aprendido construyendo LGA_BurnIn)

> Historico: LGA_BurnIn ya no usa BlinkScript (23-11-2026, fondos con la
> fuente LGA Shapes). Queda por si otra herramienta lo necesita.

| # | Problema | Causa real / solucion |
|---|---|---|
| 1 | `recompile.execute()` por script no compila NADA en el timeline (el nodo queda con el kernel default Swirlomatic; sin popup) | La unica via que compila por script es `kernelSourceFile` + `reloadKernelSourceFile.execute()` (el boton Load). En GUI, abrir el panel del nodo tambien dispara el compile. |
| 2 | Un BlinkScript del timeline que fallo un compile puede quedar CLAVADO (ni Load lo revive) | No pelearlo: crear un efecto fresco. |
| 3 | Los knobs de los parametros del kernel no existen al cargar el gizmo | Se generan AL COMPILAR, prefijados con el nombre del kernel (`LGARoundedPanels_clip_x`). Por eso no se pueden escribir expresiones para ellos en el archivo del gizmo: se atan por codigo post-compile (onCreate -> setup -> setExpression). Buscarlos por sufijo, no por nombre exacto. |
| 4 | Kernel con FUNCION MIEMBRO no compilaba en el timeline; el mismo codigo inline si | Escribir los kernels del timeline sin funciones auxiliares: todo inline en `process()`, una declaracion por linea (estilo de los ejemplos oficiales). |
| 5 | ¿Un BlinkScript adentro de un gizmo custom corre en el timeline? | SI — medido (gizmo de prueba con kernel embebido + onCreate). La frase de la doc "can't publish kernels to Groups or Gizmos" refiere al boton Publish, no a esto. |
| 6 | ¿Renderiza en el export? | Los soft effects van al export por default ("Include Effects"); confirmado por doc para soft effects en general. El gpuOP viewport-only era la era pre-14.1. |
| 7 | Params del soft effect BlinkScript | Solo `int`, `float`, `bool` (doc). Todo escalar; los toggles llegan como 0.0/1.0 por expresion. |

Dos trampas mas, medidas en NKS 16 con el efecto andando:

- **`hiero/project` llega VACIO en el stream del gizmo en el timeline**,
  aunque el preset del BurnIn nativo lo liste. Para saber el proyecto desde
  la logica: fallback a `hiero.ui.activeSequence().project()` y, si no, al
  unico proyecto abierto.
- **Las expresiones `[python ...]` de knobs de color NO se re-evaluan al
  cambiar datos externos** (config, tag): el timeline cachea hasta que el
  NODO se ensucia. Tras cambiar config por fuera, tocar un knob del efecto
  (nudge: setValue(v-0.001) y setValue(v)) fuerza el refresco.

Serializacion de un kernel embebido en `.gizmo` (patron de los NST_*):
`kernelSource` en UNA linea con `\n`, `\{`, `\}`, `\"`; `KernelDescription`
es un blob que genera Nuke al compilar (no se escribe a mano — por eso el
camino onCreate+Load en vez de embeberlo).

## Datos de version

- El soft effect Burn-In nativo acepta texto arbitrario y TCL en sus campos
  recien desde **17.0v3** (release note ID 224896); en 15.x/16.x solo presets.
- El mecanismo de registro (`registerAction` + `foundry.timeline.effect.*`)
  es identico al menos desde Nuke 13 hasta 17.x.

## Rotacion del texto por campo: RESUELTA (medido y validado, 29-08)

Se quiso rotar cada campo (texto + fondo) por separado —para burn-ins
verticales a los costados—. Estado: **funcionando** (validado en NKS a 90 y
270 con capturas). Los caminos directos NO rotan; el que SI, abajo. Pruebas
en NKS 16, con capturas del viewer:

1. El transform tab del Text2 (`translate`, `rotate`) NO renderiza: mover
   `translate` 400px no movio el texto; `rotate` 90 no lo roto. El Text2 se
   posiciona solo por su `box` + `xjustify`/`yjustify`.
2. El blob `animation_layers` (que en un comp guarda el transform real del
   texto) con la ranura de rotacion en 90 tampoco roto nada en el timeline.
3. Un nodo **Transform** SI renderiza dentro del gizmo: uno antes del Output
   roto TODA la imagen (footage + burn-in). Pero un Transform sobre la salida
   AISLADA de un Text2 (Text2 dibujado sobre negro) NO rota el texto, ni
   siquiera con un pixel-op (Grade) forzando el raster antes del Transform.
4. Un Transform sobre el composite final SI rota (probado), pero rota todo
   junto (global), no por campo.

**LO QUE SI FUNCIONA (mecanismo encontrado):** rotar el GRUPO "root transform"
del propio Text2. En la UI: tab **Groups** -> seleccionar "root transform" ->
rotar. Eso escribe la rotacion en el blob `animation_layers` y RENDERIZA.
Serializado, el layer es:

    {1 11 <cx> <cy> <tx> <ty> <sx> <sy> <skewX> <skewY> <ROT> <?>}

o sea la **rotacion esta en la posicion [10]** (indice 0), y hay que tener el
grupo **SELECCIONADO** (`group_animations ... selected: 0`). Capturado de un
Text2 rotado a mano (rotate 59 -> `... 0 0 59 0` en [10]).

Trampas medidas al intentar cablearlo:
- La rotacion tiene que ir como **LITERAL**. Una expresion `{parent.bi_x_rot}`
  en el blob NO se evalua (rompe el layer y el texto no renderiza).
- **Setear el blob por API (`fromScript`/`setValue`) NO dispara el re-render**
  del soft effect (queda el frame cacheado). La edicion interactiva de la UI y
  un cambio de frame SI. Para el panel: escribir el literal y refrescar por
  cambio de frame, o encontrar el trigger que usa la UI.
- El **centro** de la rotacion (posiciones [2][3] del layer) hay que ajustarlo
  por campo para que rote SOBRE SI MISMO; con el default queda descentrado.

CABLEADO (v1.03 del Blink): `apply_rotation()` lee `bi_<f>_rot` y escribe el
literal en [10] con el grupo seleccionado; el pivote es el CENTRO del panel
(`panel_geo('cx')` + la formula del alto), el mismo que se bindea a ax/ay del
kernel — texto y fondo giran juntos y el conjunto rota sobre si mismo. Se llama
desde el onCreate (setup), el knobChanged (bi_<f>_rot / x / y / size / scale /
text_pad / weight) y el panel. Dos trampas mas, medidas al cablear:

- `gizmo.width()/height()` por API devuelven el formato DEFAULT (640x480), no
  el del stream: el formato real sale de `hiero.ui.activeSequence().format()`
  (`_timeline_format()`).
- Un efecto creado/mutado por API puede no aparecer en el viewer hasta forzar
  un refresh de verdad: ni el nudge de opacity ni un toggle de enable alcanzan
  siempre; el `LGA_NKS_Timeline_Refresh` del pack (cerrar/reabrir el viewer) lo
  garantiza. En interaccion normal de UI el problema no aparece.
  **Revisado el 17-10:** al menos parte de esto era el viewer con el cacheo
  PAUSADO por nuestro propio `flushCache()` (ver la seccion de refresco mas
  abajo). Sin flush, el `setValue` y la rotacion se ven solos.


## Crear y BORRAR soft effects por codigo (medido con Apply AMF)

### Crear: `subTrackIndex` no es opcional

`VideoTrack.createEffect(effectType=..., trackItem=..., subTrackIndex=...)`.
Pasando `trackItem` el efecto queda LINKEADO al clip y hereda su timing.

La doc dice: *"subTrackIndex - if specified, will be placed on the appropriate
sub-track, otherwise will be placed on a NEW sub-track"*. O sea que **sin
pasarlo, CADA llamada abre un subtrack nuevo**.

Sintoma cuando falta: el primer clip con efectos ocupa los subtracks 0 y 1, y
el segundo clip -que tiene s0 y s1 libres, porque los del primero estan en otro
rango de tiempo- se va igual a s1 y s2. Queda un s0 vacio debajo de sus
efectos, que en pantalla se ve como una franja muerta VERTICAL entre el clip y
su propia cadena, y crece con cada clip. No es un problema de frames: los
rangos coinciden al frame.

### Crear sobre un subtrack ocupado BORRA el efecto que estaba (medido)

`createEffect(..., subTrackIndex=N)` sobre un subtrack que ya ocupa otro efecto
en el mismo rango **elimina ese efecto sin avisar** (queda con `isValid()` en
False y `subTrackIndex()` en -1). Blur en sub 0 + crear un CDL en sub 0 = Blur
perdido. Por eso Apply AMF no usa posiciones fijas: pone la cadena en un bloque
contiguo por ENCIMA del subtrack mas alto ocupado (`subtracks_para_la_cadena`).

**Orden de aplicacion** (medido con `TrackItem.addToNukeScript(script,
includeEffects=True)`): el subtrack mas BAJO se aplica primero, el mas alto
despues, y los huecos no importan. Un efecto en un subtrack mayor que uno ajeno
queda aplicado ENCIMA del ajeno. Y al borrar, Hiero compacta los subtracks
vacios: los indices de lo ajeno pueden cambiar tras un toggle. Detalle en
`Docu_ApplyAMF_NKS.md`.

### Borrar: la opcion que evita borrar el CLIP

Un soft effect vive en `track.subTrackItems()` y se elimina con
`track.removeSubTrackItem(item, opciones)`.

**`removeSubTrackItem` por defecto borra tambien los items LINKEADOS.** Como
los efectos creados con `createEffect(trackItem=...)` estan linkeados al clip,
llamarlo sin opciones **borra el clip del timeline**.

La opcion correcta es:

```python
opciones = hiero.core.TrackBase.RemoveItemOptions.eDontRemoveLinkedItems
track.removeSubTrackItem(effect, opciones)
```

Regla: si esa enum no se puede resolver, **cancelar el borrado**. No hay
fallback a `removeSubTrackItem(effect)` a secas — ese "fallback" es exactamente
el accidente que se quiere evitar.

### Que se puede borrar sin equivocarse

Coincidir la clase del nodo NO alcanza para decidir que un efecto es tuyo. Un
`OCIOCDLTransform` puede haberlo puesto el usuario a mano. Apply AMF usa tres
condiciones juntas:

1. La clase del nodo esta en la lista de las que crea la tool.
2. Esta linkeado al clip, o cubre exactamente su rango. Un solape PARCIAL
   queda afuera: puede ser un grade que abarca varios clips del track.
3. El knob `file` apunta a la carpeta de look del shot.

La 3 es la que distingue lo propio de lo ajeno. Se eligio la ruta en vez de un
tag propio porque los timelines que ya existen tienen efectos creados por
versiones anteriores, sin tag, y una marca nueva los dejaria fuera de alcance.

### Seleccion

La API **no permite seleccionar soft effects por codigo** (`setSelection` solo
acepta `TrackItem`). Por eso se opera directo sobre ellos en vez de
seleccionarlos primero.

### Mover: un efecto LINKEADO no se mueve a mano (medido 04-11, NKS 17.0v4)

Un efecto creado con `createEffect(trackItem=...)` (`linkedItems()` devuelve
su clip) **se mueve solo cuando se mueve el clip**, con `setTimelineIn/Out`
del clip. Moverlo despues a mano tira
`Selected time is wrong. Negative times and overlapping track items are not
supported`, y el efecto queda donde lo dejo el clip, que es el lugar correcto.
Un efecto SUELTO (`linkedItems()` vacio) si se mueve con `setTimelineOut` y
despues `setTimelineIn`. Por eso `push_clips_right` (Import Shot y el drop del
Projects Panel) saltea los linkeados, y a un suelto que cruza el punto de
insercion le estira el out en vez de correrlo: corrido dejaba de cubrir el
tramo anterior. Sonda: `+Building_Blocks/explore_push_effects.py`.

De paso, el `sourceIn` de un TrackItem es **relativo al inicio de la media**:
con una secuencia 1001-1060, `setTimes(300, 358, 1, 59)` da `sourceIn()=1` y
el frame 300 muestra el 1002. Asi se saltea el slate de un render.

### Habilitar / deshabilitar

`EffectTrackItem.setEnabled()` **no figura en la API documentada de Nuke 16**
-ni `SubTrackItem` ni `TrackItemBase` la listan- pero existe y es la via buena:
al llamarla, el knob `disable` del nodo se mueve solo.

## Refrescar el viewer tras un cambio de knobs: NO usar flushCache (medido 17-10)

**`Viewer.flushCache()` congela el viewer.** Medido en NKS 17.0v4 por
dev-link: la pausa del cacheo que trae flushCache (documentada: "flush the
cache on the viewer and pause caching") aterriza ASINCRONICA, unos 140 ms
despues. `isCachingPaused()` da False justo despues del flush y True al rato;
un `resumeCaching()` inmediato, o en un `QTimer.singleShot(0)`, llega antes de
la pausa y no la deshace. Con el cacheo pausado el viewer **no dibuja ningun
frame nuevo**: `setTime()` no dispara `frameDisplayed` y mover el playhead no
cambia la imagen. Cambiar de timeline resetea el viewer y vuelve a andar.

Sintoma real (v1.04 de `LGA_NKS_BurnIn`, que flusheaba en cada knobChanged de
un `bi_*`): agregar el efecto colgaba el viewer, porque el onCreate escribe
`bi_font` y los pivotes. Contraprueba: con el flush, re-agregar el efecto deja
`isCachingPaused() == True`; sin el flush, False.

**Tampoco hace falta.** Un `setValue` en un knob del gizmo cambia el hash del
nodo y el viewer re-renderiza el frame actual solo: medido con
`frameDisplayed` y con `viewer.image()` (opacidad y rotacion nuevas visibles).
El unico write que no ensucia el nodo es el blob `animation_layers`: para eso
esta el nudge de opacidad. La medicion vieja del 01-09 ("un setValue deja el
frame cacheado") probablemente estaba contaminada por esta misma pausa.

Herramientas de diagnostico utiles: `viewer.isCachingPaused()`,
`viewer.frameDisplayed` (signal), `viewer.image()` (QImage del frame mostrado,
sirve para capturar sin control de pantalla). `hiero.ui.updateViewer()` pide
dos argumentos: no se usa.

`LGA_NKS_Flow_Thumbs` tenia un `force_viewer_refresh_conservative()` con el
mismo `flushCache()` sin reanudar, pero no lo llamaba nadie: se borro en v1.04
para que nadie lo reactive. La captura real (apagar el track BurnIn, zoom to
fill, 0,5 s con eventos, `viewer.image()`, restaurar) se midio el 17-10 en NKS
17.0v4: `isCachingPaused()` False a 0, 0,8 y 1,6 s, y al mover el playhead el
viewer dibuja el frame nuevo. Apagar el track alcanza para que el viewer
re-renderice: no hace falta ningun flush.

Desde `LGA_NKS_ThumbnailCapture v1.02` no se esperan siempre los 0,5 s: se lee
cuando llega `frameDisplayed` con el cuadro del playhead. El aviso trae el cuadro
(un int) y puede llegar uno viejo, todavia con el BurnIn: Nuke rearma el viewer
con un evento `MetaCall` encolado, asi que se despacha ese evento, se descartan
los avisos anteriores y se cuentan los que siguen.

## BlinkScript y un bbox distinto del formato: paneles estirados (medido 17-10)

Sintoma, en NKS 17.0v4: secuencia 4094x2160 con un clip 1920x1080 (reformat
"to format", resize "width", centrado). El texto de los Text2 quedaba donde
debia, pero los paneles del BlinkScript salian corridos hacia los bordes:
arriba pegados al borde superior, abajo mas abajo que el texto, y una sonda
en y=0,50 coincidia mientras otra en y=0,25 quedaba ~31 px corrida. O sea,
los paneles salian estirados en vertical (x1,07) alrededor del centro.

Medido en render con una expresion `[python ...]` en un param del kernel:
el BlinkScript ve formato 4094x2160 (`width`/`height` correctos), pero el
bbox de su input va de -74 a 2234 (2308 de alto): es el clip escalado al
ancho de la secuencia, SIN recortar. El kernel reparte sus coordenadas sobre
ese bbox, no sobre el formato, y 2308/2160 = 1,07 es justo el estiramiento.
El Text2 no tiene el problema porque ubica su box en el formato.

Arreglo: un **Crop** al formato antes del BlinkScript (`box 0 0 {width}
{height}`, `intersect` apagado). Con `intersect` apagado el bbox queda
EXACTAMENTE en la caja: lo recorta si el clip desborda y lo agranda (con
negro) si el clip es mas chico que el cuadro. Medido despues del Crop: bbox
del Blink de -2 a 2164 (los 2 px de margen los pone el Blink) y paneles
centrados con su texto en una secuencia igual al clip (1920x1080), en la
4094x2160 con resize "width" y con resize "height" (bandas a los costados).
Costo: lo que el clip tenia fuera del cuadro se pierde desde ese efecto en
adelante, que en el timeline no se ve.

Regla general: un BlinkScript dentro de un soft effect necesita bbox ==
formato si sus params estan en pixeles del formato.

**Capturar por dev-link:** antes de `viewer.image()` conviene llamar a
`viewer.resumeCaching()`. Medido el 17-10: el viewer no dibujaba frames
nuevos (`frameDisplayed` no llegaba, `cachedFrames()` vacio) con
`isCachingPaused()` en False, y despues de abrir otra secuencia y cerrar un
proyecto de prueba quedo en True; en los dos casos `resumeCaching()` lo
destrabo. Ninguno de los dos casos pasaba por `flushCache()`.

## Medir texto por API vs en render (medido 01-09)

Por API el Input del gizmo no tiene stream: los campos de metadata miden texto
vacio (ancho 0) y `parent.width()` da 640x480. Por eso `panel_geo('w')`
recuerda el ultimo ancho medido EN RENDER por campo y lo devuelve cuando la
llaman el panel o `apply_rotation`. Trampa medida: cambiar la medicion a
`QRawFont` (advances de diseno) da los mismos numeros por API que
`QFontMetricsF`, pero el render dibuja paneles ~1.3x mas anchos y corridos:
la medicion queda con `QFontMetricsF` sobre el TTF del repo.

## El `working_space` de los nodos OCIO no es "donde esta la entrada" (medido 03-09)

El knob es un SANDWICH, no una declaracion: la doc de Foundry para
OCIOFileTransform dice que la entrada se convierte de scene linear al espacio
elegido, se aplica el archivo, y el resultado vuelve a scene linear. O sea que
el nodo hace las dos conversiones solo. **Consecuencia practica: pedir un
espacio absoluto es correcto sea cual sea el working space del proyecto, y la
tool NO tiene que consultar ni el espacio del proyecto ni el del clip** (el
clip ya fue convertido al working space del timeline antes de que el efecto lo
vea).

**El default del nodo es una trampa.** Viene en `scene_linear`, que no es un
espacio sino un ROL del config OCIO. En el `aces_1.2` que traen los proyectos,
`scene_linear` y `compositing_linear` apuntan los dos a `ACES - ACEScg` (AP1).
Un `.clf` de LMT entra y sale en ACES2065-1 (AP0) -lo declara en su
`InputDescriptor` y arranca con una matriz "AP0 to AP1"-, asi que con el
default recibia AP1 y corria la LUT sobre el gamut equivocado. El error es
sutil a la vista y sistematico.

**Que dice el `.amf` y que no.** La cadena de un AMF corre en ACES2065-1. El
unico que declara otro espacio es el CDL, con `<cdlWorkingSpace>`, y eso es la
EXCEPCION para sacarlo a ACEScct. Un `lookTransform` que no declara nada NO es
"da igual": es ACES2065-1. Confirmado contra la spec S-2019-001 y la guia de
implementacion de ACES.

**Al matchear contra el enum del knob, los roles quedan afuera.** Nuke los
lista con formato `scene_linear (ACES - ACEScg)`. Pidiendo `ACES2065-1` en un
config ACES matchean DOS opciones, `ACES - ACES2065-1` y
`default (ACES - ACES2065-1)`, y cual gana depende del orden del enum. Hoy dan
lo mismo, pero elegir el rol es volver a atarse a la indireccion que causo el
bug. `LGA_NKS_ApplyAMF.match_colorspace_option` busca en TRES pasadas: primero
contra las opciones sin parentesis y sin alias, despues contra todas las que no
son alias, y al final contra la lista entera. La segunda pasada hace falta
porque hay colorspaces directos con parentesis en su nombre (34 en
`aces_1.2`, del tipo `Input - ARRI - V3 LogC (EI160) - Wide Gamut`): descartarlos
de una dejaria sin resolver a quien pida uno de esos. Los alias (la familia
`Utility/Aliases` de `aces_1.2`: `acescct`, `acescg`...) quedan para la ultima
porque en minuscula ganarian por igualdad exacta.

**Las opciones del enum traen campos separados por TAB; solo el primero es el
nombre.** `'ACES - ACEScct<TAB>Colorspaces/ACES/ACES - ACEScct'` en `aces_1.2`
y `'ACEScct<TAB>Colorspaces/ACES/ACEScct<TAB><TAB>ACES - ACEScct,acescct_ap1'`
en los configs v2 de Foundry. Devolver la cadena entera deja el nodo en error
con los v2 y sin ningun aviso; la funcion matchea y devuelve el nombre corto.
Ver `Docu_ApplyAMF_NKS.md`.

**Si el espacio pedido no esta en el config, eso es un ERROR, no un WARN.**
El nodo se queda en el default y el look sale mal igual, asi que informar el
efecto como creado es el peor final posible. `configure_effect_node` devuelve
`(ok, motivo)` y el motivo sube al cartel unico del final, el mismo que ya
avisa los shots sin `Look_Files`.
