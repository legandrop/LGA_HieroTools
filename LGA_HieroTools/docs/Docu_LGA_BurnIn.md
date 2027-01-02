# LGA_BurnIn — soft effect de burn-in con metadata del clip visible

> **Seis Text2 y cero python al dibujar (2 ene 2027).** Uno dibuja los fondos,
> otro el texto y otro lo que va en rojo; tres para lo de arriba y tres para lo
> de abajo. Reemplaza 26 Text2 y unas 100 expresiones. En un proyecto real,
> prender el track suma 78 ms al piso de Nuke (antes 1.211) y cada cuadro 3 ms
> de hilo principal (antes 15), en NKS 17.
> No usa BlinkScript. Ver «Arquitectura del gizmo» y «Rendimiento».

> Estado (12 nov 2026): **panel Burn-ins con mapa**, el diseno del menu
> Burn-ins de Shot Player (LGA Media Tools). La tabla X / Y / Size por campo
> se reemplazo por un mapa de ocho lugares con seis distribuciones; todo el
> look es global. Once campos (suma Track, Date y Codec), fondo Panels /
> Band / Text, costados girados. Validado en NKS 17.0v4 por dev-link
> (render a archivo y panel real) y con el harness. La version anterior
> (LGA_BurnIn_v0, solo Text2) se borro el 12-11-2026: no se registra mas y su
> gizmo no existe. Un proyecto viejo que la use la muestra como efecto
> desconocido.

## Que es

Un unico soft effect para el timeline de Hiero/Nuke Studio (NKS) que
reemplaza la pila de soft effects Text con metadata. Es un **gizmo**
registrado en el menu Effects que muestra datos del **clip visible**
(respeta tracks prendidos/apagados) sobre **paneles redondeados** dibujados
con Text2 y la fuente LGA BurnIn Back del pack, y pinta en **rojo** lo que no
coincide con el objetivo del proyecto. Todos sus nodos son Text2: no usa
BlinkScript ni depende de la GPU mas que el BurnIn nativo.

## Campos

| Campo | Contenido | Rojo condicional |
|---|---|---|
| Clip | `hiero/clip` | no |
| Colorspace | `sourceMediaColourTransform()` del clip (no viaja en la metadata: sale de la tabla de la secuencia, ver «Tablas del timeline») | no |
| Res | `input/width` x `input/height` | si: no coincide con NINGUNA de las resoluciones validas. **Solo compara plates** (`compare_res_exts`, default `exr`) |
| Frame | `Frame: <input/frame>` | no |
| TC | `TC: <input/timecode>` | si: difiere del TC del clip del track **aPlate** en ese frame del timeline (`timecodeStart` + `sourceIn` + offset, de la tabla de la secuencia). Sin timecode en la metadata (comp sin TC) o sin aPlate en el frame, no compara |
| FPS | `input/frame_rate` | si: difiere del objetivo |
| Track | `Track: <nombre>`: el track del clip visible, de arriba abajo (`hiero/track` llega vacio en el stream, medido); sale de la tabla de la secuencia | no |
| Date | fecha de modificacion del archivo visible (`input/mtime`, `AAAA-MM-DD`), no la del dia: decision de Lega (12-11-2026) | no |
| Codec | EXR: `exr/compressionName` con el nivel si es DWA (`DWAA 60`); otra media: la primera key de metadata que nombre un codec | no |
| Custom 1 / 2 | texto libre (`bi_custom1_text`, `bi_custom2_text`) | no |

Objetivos: `res_target` y `fps_target` — `"timeline"` (formato/fps de la
secuencia) o explicitos (`"3840x2160"`, `24`). `res_target` acepta una
**lista** separada por comas (`"timeline, 3840x2160"`, o una lista JSON): un
proyecto puede tener dos resoluciones correctas (en uno de Lega, el formato
del timeline y 3840x2160) y el rojo se apaga si el plate coincide con
cualquiera (`parse_res_targets` de la config, parseado una vez por config en
`_res_targets` de la logica). **Labels** (`bi_labels`)
prende o apaga el prefijo `Frame:`, `TC:` y `Track:`.

## Default de fabrica

Lo que trae un efecto recien agregado es el default que Lega armo para
distribuir (12-11-2026): **Bottom line** con Clip abajo a la izquierda,
`FPS Res` abajo al centro, Codec y Colorspace abajo a la derecha, y TC y
Frame arriba a la derecha; fondo Panels al 79%, radio 29, Labels apagados,
Inter SemiBold, Size M. Vive en el codigo, no en la maquina de nadie:

- la distribucion, en `_PRESET_SLOTS["bottom"]` y `DEFAULT_PRESET` de
  `LGA_NKS_BurnIn_Layout` (tambien es lo que devuelve Reset);
- los valores del look, en el generador del gizmo
  (`gen_LGA_BurnIn_gizmo.py`, que se regenera) y en `_SLIDERS` del panel
  (el click en el rotulo de un slider vuelve a ese valor).

Para cambiarlo: armar el efecto en NKS, guardar el proyecto, leer del
`.hrox` el bloque `LGA_BurnIn { ... }` (knobs `bi_*` y `bi_layout`) y pasar
esos valores a los tres lugares.

## Layout: el mapa

Lo que antes era un ancla X / Y por campo ahora es un **mapa**: ocho
lugares (cuatro esquinas, arriba y abajo al centro, los dos costados) y la
bandeja **Hidden**. Cada lugar es una lista de LINEAS de arriba abajo, y
cada linea una lista de campos de izquierda a derecha. Hay seis
distribuciones (Corners, Top & bottom, Bottom line, Edge, Left list, Classic) y cada
una recuerda como la dejo el usuario. **Classic** reproduce el orden de la pila
de Text2 amarillos que Lega usaba antes en un track BurnIn (leido de sus
.hrox el 23-11): Frame y debajo el clip abajo a la izquierda, TC abajo al
centro, y Res / FPS / Codec abajo a la derecha. Existe porque el ojo ya busca
el frame abajo a la izquierda. En la pila vieja el TC iba en la linea del
Frame; aca va en la linea de abajo (un lugar del centro con una sola linea
se apoya en el borde). La pila tenia ademas la letra de la unidad, el
dataWindow y el displayWindow, que no son campos del efecto. Todo viaja como JSON en el knob
invisible `bi_layout` (modelo en `LGA_NKS_BurnIn_Layout`).

**Por que:** la tabla obligaba a pensar en fracciones del formato y el ancho
de cada texto cambia de clip a clip, asi que dos campos "en la misma linea"
se pisaban o quedaban separados segun el clip. El mapa describe la
intencion (este campo abajo a la derecha, junto a este otro) y el render la
resuelve en pixeles en cada frame.

- **Geometria**: el motor TCL ubica cada campo por cuadro con las mismas
  cuentas que `Layout.compute`, que queda como referencia de la prueba
  (`test_burnin_fast.py` compara las dos en todas las distribuciones).
- **Los paneles abrazan al texto**: el ancho sale de las medidas de la fuente
  (`LGA_NKS_BurnIn_Fast.json`), redondeadas como las redondea Nuke. Los
  digitos son tabulares: el fondo de frame y TC no cambia de ancho entre
  cuadros. Un campo sin texto no ocupa lugar.
- **Interlineado**: con campos en un solo borde (Left list) es exacto. Con
  campos arriba y abajo comparten una grilla (`grilla()`): los bordes caen
  exactos y el paso difiere hasta 0,56 px en los presets de fabrica; con ocho
  lineas apiladas y un costado derecho en uso, hasta 1,1 px por linea.
- **Tamano global**: Size S / M / L es una fraccion del alto del formato
  (`SIZE_FRACTIONS`; M = 50 px en 4K, el tamano historico).
- **Costados girados** (Sides = Rotated, default en Edge): el izquierdo gira
  90 (se lee de abajo arriba) y el derecho 270. El pivote es FIJO por
  costado (`Layout.side_pivot`): sale del formato del timeline, del tamano y
  del padding, no del ancho del texto. Va como literal en `animation_layers`
  de los Text2 de ese costado (`_pon_giro`).
- **Fondo** (`bi_bg_mode`): Panels (uno por campo), Band (una franja de lado
  a lado en cada borde usado, todas en un mensaje: `lga_bi_banda`) o Text (sin
  fondo, con la sombra de los Text2).

## Mascara del viewer

Con una mascara en el viewer (cualquier aspect, elegida desde el menu del
viewer o con el boton del panel Viewer | TL), los burn-ins se corren hacia
adentro para quedar en el area visible. Cuenta tambien la mascara al 50%
(Half): ya los tapa a medias.

- **Deteccion**: `viewer_mask_aspect()` (`LGA_NKS_BurnIn_Effect`) lee `maskOverlayStyle()`,
  `maskOverlayName()` (`"3:2"`, `"2.35:1"`) y `overlaysShown()`. Ojo: el
  nombre queda puesto aunque el estilo sea None (medido en NKS 17), por eso
  manda el estilo.
- **Vigia**: un QTimer de 500 ms en el hilo principal (`_mask_tick` del
  registro). La mascara no tiene evento de hiero y el viewer se recrea al
  cambiar de timeline, asi que no alcanza con conectarse a sus senales. Solo
  cuando cambia el aspect o la secuencia activa recorre los LGA_BurnIn de la
  secuencia y escribe `bi_mask_aspect` (`apply_mask`). Un efecto nuevo toma
  la mascara en su onCreate (`setup`). En v1.13 se corrigieron tres causas de
  invalidaciones falsas del cache de frames: (1) `_seq_stable_key()` usa
  `seq.guid()` en lugar de `id(seq)` porque Hiero devuelve wrappers Python
  efimeros de la misma secuencia; (2) `_seq_project_open()` ignora
  secuencias zombi cuyo proyecto ya no esta en `hiero.core.projects()`; y (3)
  `_viewer_matches_sequence()` junto con `_MASK_ZERO_DEBOUNCE_TICKS` (2 ticks)
  filtran transitorios a `0.0` durante cambios de viewer o `SwitchSequence`
  sin impedir apagar la mascara manualmente. Desde v1.14 no hace nada con la
  ventana principal congelada (`updatesEnabled()`): el cambio de timeline y TL
  Refresh procesan eventos sin viewer, y `currentViewer()` crearia uno vacio. Desde
  v1.15 tampoco lo pide si no hay ningun viewer abierto (`_has_open_viewer()`):
  guarda uno y mira si sigue vivo, sin recorrer las ventanas en cada tick. El
  Contact Sheet no cuenta: existe siempre.
- **Layout**: `Layout.mask_inset(aspect, W, H)` da lo que tapa cada barra
  (3:2 en 3840x2160: 300 px por costado; 2.35:1: 263 px arriba y abajo) y
  `compute(..., inset=)` ubica todo dentro de lo visible. Las franjas de Band
  suman la barra a su grosor; el pivote de los costados girados tambien.
- El boton viejo (`LGA_NKS_Viewer_Mask`) sigue moviendo los Text del track
  BurnIn con su `box`; a LGA_BurnIn no lo toca (no tiene `box`).

## Arquitectura del gizmo

```
Input -> Dot -> BI_Back -> BI_Text -> BI_Red -> (lo mismo _T, lo de arriba; _L y _R, solo con costados girados) -> Output
```

- **Un mensaje por Text2**, de varios renglones. Glifos propios sin dibujo mueven la pluma
  hacia adelante o hacia atras, asi un mensaje pone varios campos en cualquier
  lugar. Un costado girado necesita sus propios Text2 porque el angulo es de
  todo el nodo; sin costados girados esos seis estan apagados.
- **Lo de arriba y lo de abajo, en Text2 separados.** La GPU que gasta un Text2
  depende del alto de su bloque de renglones, aunque esten vacios: con todo en
  uno, el bloque cubria el cuadro entero. Cada bloque tiene ademas su
  interlineado exacto. Con campos derechos en los costados, o con franjas ahi,
  sigue siendo un solo bloque con una grilla comun (`partido` = 0).
- **`cliptype union` en los doce Text2** (area de la entrada mas formato).
  Medido en NKS 17 y 16 con una entrada mas chica, igual y mas grande que el
  formato: `bbox` borra todos los campos si la entrada es mas chica (un comp
  recortado); `format` recorta la imagen que es mas grande; `none` (gizmo
  anterior y nativo) dibuja bien pero agranda 11 px el area de datos. `union`
  no tiene ninguno de los tres problemas y cuesta lo mismo que `none`.
- **Motor TCL** (`LGA_NKS_BurnIn_Fast.tcl`, para el TCL 8.4 de Nuke): el
  mensaje es `[lga_bi <capa> <config.tabla> <rev>]`. La primera capa que Nuke
  evalua en un cuadro arma las doce; las demas leen el resultado. La clave es
  config, tabla, `bi_rev`, `[frame]`, `input/filename` e `input/frame`: en un
  corte no puede salir el dato del cuadro anterior. Si falta el motor el
  mensaje es un espacio, no un error de TCL sobre la imagen.
- **Un dato ilegible no borra nada mas**: cada campo va aparte. Uno que no se
  puede armar queda vacio; una comparacion que no se puede hacer, sin rojo. Un
  dato ausente no se anota; un error del motor si: `ERROR` en el log y, en el
  render de un script, tambien en su salida.
  Los saltos de linea de un valor salen como espacios.
- **Puente** (`LGA_NKS_BurnIn_Fast.py`): `aplica()` corre cuando cambia un
  knob, el formato, la mascara, la config o la tabla. Registra en TCL la
  configuracion, con un nombre que sale de su contenido, y deja valores
  literales en los Text2. Escribe solo lo que cambia, y para avisar a Nuke
  hace una sola escritura: `bi_pm` («config.tabla») si cambio, y si no `bi_rev`.
- **Fuentes**: `LGA BurnIn Text` (LGA Inter Tab mas los movimientos de pluma,
  tres pesos; deriva de Inter, con licencia OFL) y `LGA BurnIn Back` (tapas,
  rellenos y barras de Band, dibujo propio). El startup antepone `LGA_NKS_Shared/fonts` a
  `NUKE_FONT_PATH` y borra el cache de fuentes si le falta alguna. Sin las
  fuentes, o sin el `.tcl` o el `.json`, queda un `ERROR` en el log.
- **Nuke redondea cada avance a pixeles enteros** del tamano de letra (medido
  en el visor). Por eso el motor trabaja en pixeles enteros, y por eso no
  sirvio la idea de un bloque por letra con el mismo avance: fondo y texto
  tienen tamanos distintos y se desfasaban.
- **Knobs**: los mismos que el gizmo anterior, ninguno nuevo. Un proyecto
  guardado con el anterior abre con este y se redibuja solo.
- No editar el `.gizmo`, las fuentes ni el `.json` a mano: salen de
  generadores que no dependen de fontTools. En la oficina estan en
  `E:\LGA_work\HieroTools\burnin_rapido_20270101\final`; falta pasarlos a
  `+Building_Blocks/BurnIn/`, que no existe en esa PC.

## Tablas del timeline

Colorspace, track y TC de aPlate no viajan en la metadata del cuadro. Se leen
de la secuencia a una tabla TCL (`Fast.tablas`, 7 ms con 340 clips) y el
dibujo solo consulta.

- **Una edicion redibuja solo si cambia algo que se ve.** El motor anota que le
  contesto la tabla a cada cuadro que dibujo (`lga_br_*`). Despues de una
  edicion, `lga_bi_revisa` hace las mismas preguntas a la tabla nueva y solo si
  alguna respuesta es otra se escribe `bi_rev`. Mover, agregar o borrar clips,
  cambiar versiones (un Pull) o tocar plates en otra parte no escribe nada.
  Volver a un look anterior (mostrar un campo, sacar la mascara) hace la misma
  revision: NKS puede tener guardados cuadros de antes de una edicion.
  Cuando algo si cambia se escribe un solo knob y NKS vuelve a dibujar los
  cuadros guardados: renombrar el track a la vista traba 59 ms en NKS 17.
- **Costo**, con 340 clips y 340 plates, fuera de Nuke: 2 ms si la edicion no
  cambia la tabla; con los 6.800 cuadros ya dibujados, 11 ms un cambio de
  version y 28 agregar un plate.
- **El nombre de la tabla es fijo** y cada efecto lleva el de la suya en
  `bi_pm`. Cambiar de timeline o guardar con otro nombre no escribe nada. Con
  dos versiones de un proyecto abiertas (comparten los guid y el `bi_pm`
  guardado), la segunda toma un nombre nuevo.
- **Cuando se lee**: al activar una secuencia por primera vez y despues de una
  edicion, un cambio de version, una carga, un guardado, agregar o pegar un
  efecto, o deshacer un cambio del efecto. Los eventos seguidos se juntan en una
  lectura 300 ms despues del ultimo; reproduciendo se espera a que pare.
- **Deshacer**: la actualizacion por tablas y por la mascara corre con el undo de
  Nuke apagado: no es algo que hizo el usuario. El setup de un efecto nuevo no:
  es parte de agregarlo, y apagarlo ahi podria cortar ese paso.
- **Al cerrar un proyecto** se borran sus tablas de la memoria.
- **Lo que Nuke no avisa**: renombrar un track y cambiar el colorspace. Cada 3 s,
  sin reproducir, se miran los nombres de los tracks y los clips bajo el playhead:
  0,05 ms por vez con 338 clips y 20 tracks (medido).
- **Respaldo**: el vigia de 500 ms de la mascara toma lo que haya quedado
  pendiente.
- **Proyecto recien abierto**: lo que se dibujo antes de tener su
  configuracion o su tabla se dibuja de nuevo.

## Fuera de Hiero (export, NukeX)

Nuke Studio exporta un script con el efecto y lo renderiza en otro proceso, que
no carga el pack. Hereda el entorno: `_share_class` le pasa la clase por
`NUKE_PATH` y el arranque del pack, las fuentes por `NUKE_FONT_PATH`. Sin la
clase el render falla entero (`LGA_BurnIn: Unknown command`), con el track
prendido: uno apagado no viaja. Probado en NKS 17 y 16 con los dos caminos del
exportador, proceso local y frame server, en UHD y HD.

- **Formato**: el de la imagen de entrada. Se aplica al cargar el script, al
  conectar la entrada y antes de cada render. Si despues cambia el formato de
  lo que ya estaba conectado, se corrige recien al renderizar.
- **Objetivos por proyecto** (`projects` del BurnIn.json): por `hiero/project`,
  que el export escribe en la metadata. El tag del .hrox no viaja.
- **Track**: por `hiero/track`, tambien del export.
- **Colorspace** vacio y TC sin comparar: no estan en el script. El efecto
  anterior tampoco los tenia (los pedia a `hiero.core` y `hiero.ui`).

## Archivos

```
LGA_HieroTools/
  LGA_NKS_BurnIn.py                registro de LGA_BurnIn + eventos + vigia de mascara
  LGA_NKS_BurnIn_py/
    LGA_BurnIn.gizmo               el efecto (generado)
    LGA_NKS_BurnIn_Fast.py         lo que dibuja: configuracion y tablas hacia TCL
    LGA_NKS_BurnIn_Fast.tcl        motor: arma los mensajes de cada cuadro
    LGA_NKS_BurnIn_Fast.json       medidas de la fuente (generado)
    LGA_NKS_BurnIn_Effect.py       onCreate, formato y actualizacion agrupada
    LGA_NKS_BurnIn_Logic.py        config, comparaciones del panel y log
    LGA_NKS_BurnIn_Layout.py       modelo del mapa (Python puro, sin Nuke ni Qt)
    LGA_NKS_BurnIn_Config.py       capa pura de config (testeable sin Nuke)
    LGA_NKS_BurnIn_ProjectTag.py   override que viaja en el .hrox (tag)
    LGA_NKS_BurnIn_Panel.py        ventana Burn-ins (mapa + look)
    logs/DebugPy_LGA_NKS_BurnIn.log
  LGA_NKS_Shared/fonts/LGA_BurnIn_Back.ttf          fuente de los fondos (generada)
  LGA_NKS_Shared/fonts/LGA_BurnIn_Text-*.ttf        fuente del texto (generada)
  LGA_NKS_Shared/fonts/LGA_Inter_Tab-*.ttf          base de la anterior
  LGA_NKS_Shared/fonts/LGA_Shapes.ttf               sin uso desde el 1-1-2027
  tests/test_burnin_fast.py, test_burnin_tables.py  sin Nuke (usan su tcl84.dll)
  +Building_Blocks/BurnIn/design/BurnIn_Panel_Mapa.html  mockup aprobado
  +Building_Blocks/UI_Capture/fixtures/h3_burnin_panel.py  fixture del harness
```

## Panel Burn-ins (Open Burn-in Panel)

El properties del gizmo quedo **pelado a un solo boton**, **Open Burn-in
Panel**; todo se edita en la ventana **Burn-ins** (`LGA_NKS_BurnIn_Panel`,
`Style.FORM`, captura en `UI_Captures/BurnIn_Panel.png`). Mockup aprobado
en `+Building_Blocks/BurnIn/design/BurnIn_Panel_Mapa.html`.

- **Presets**: las seis distribuciones en un segmentado, y **Reset** vuelve
  la activa a la de fabrica (deshabilitado si ya lo esta).
- **Mapa** (`BurnInMap`, pintado con QPainter y tokens del modulo de
  estilo): se arrastra un campo a un lugar, o click en el campo y despues en
  el lugar. Soltarlo al costado de otro lo pone en la misma linea; arriba o
  abajo, en una linea nueva (el lado sale de la posicion relativa al centro
  del chip, normalizada por su medio ancho y medio alto, como Shot Player).
  En **Hidden** se oculta. Res, FPS y TC llevan un punto rojo si no coinciden.
- **Custom 1 / 2**: una fila de texto fija cada uno. Escribir en un Custom
  oculto lo muestra abajo al centro.
- **Look** (global, para todos los campos): Background Panels / Band / Text,
  Bg opacity, Text opacity, Size S / M / L, Labels, Weight (Inter Regular /
  SemiBold / Bold), Stack Row / Column, Sides Upright / Rotated, colores,
  Radius y Padding. Los sliders son de marcas (`TickSlider`, el de Shot
  Player): solo pintan al cambiar el valor o el hover, no consumen nada en
  reposo. Click en el rotulo vuelve al default.
- **Saved presets**: guardan mapa, look y textos con nombre en el
  BurnIn.json de AppData (formato `v: 3`). Un preset de la version con
  tabla (v2) aplica su estilo; sus x / y por campo se ignoran.
- **Project targets**: Plate res acepta varias resoluciones separadas por
  comas; al guardar se normaliza (`format_res_targets`: `timeline,
  3840x2160`) y si hay un valor que no se entiende avisa y no guarda. Save to
  Project escribe el tag `LGA_BurnIn_Settings`
  en el `tagsBin()` (key `tag.lga_burnin_config`), que viaja dentro del
  `.hrox` (Clean Project no toca tags; hay que guardar el proyecto). Save as
  Defaults escribe `%APPDATA%\LGA\HieroTools\BurnIn.json` (**no se
  versiona**: mapea nombres reales de proyectos; ejemplos siempre con
  `PROJA`). Despues de guardar, la ventana NUDGEA el efecto: el timeline no
  re-evalua las expresiones de color hasta que el nodo se ensucia (medido).
- **Keep on top** (default ON) abajo a la izquierda.

Lo que se saco a pedido de Lega: el switch de prender / apagar (en NKS el
efecto se apaga desde el timeline), la seleccion multiple y los ajustes por
campo (tamano, fondo, giro y offset son globales).

Si el boton no dispara en el panel del timeline, la ventana se abre desde
el Script Editor con `__import__('LGA_NKS_BurnIn_Panel').show_panel()`.

## Config en dos capas

1. Usuario — `BurnIn.json` en AppData: `{"default": {...}, "projects":
   {"PROJA": {...}}}`; las keys de `projects` son PREFIJOS del nombre de
   proyecto (gana el mas largo).
2. Proyecto — el tag de arriba; pisa a la capa de usuario.

Cache por proyecto en la logica; se invalida en load/save/close de proyecto
y al cambiar el mtime del JSON.

## Rendimiento (2-1-2027)

Copia de un proyecto real de 105 clips, EXR 4K, visor del timeline, variantes
alternadas, medianas en ms. «Prender» es la traba hasta que NKS contesta.

| Caso | Sin efecto | Este | El anterior (26 Text2) | BurnIn nativo |
|---|---|---|---|---|
| Prender el track, NKS 17 | 278 | 356 | 1.489 | 487 |
| Idem, NKS 16 | 300 | 350 | 917 | 396 |
| Reproducir, hilo principal por cuadro, NKS 17 | 10,1 | 13,4 | 24,9 | 13,5 |
| Idem, NKS 16 | 9,6 | 12,5 | 20,4 | 12,7 |
| Reproducir, GPU por cuadro, NKS 17 | 3,1 | 3,2 | 3,2 | 3,1 |
| Idem, NKS 16 | 3,0 | 3,1 | 3,2 | 3,1 |
| Editar otro clip, material sintetico, NKS 17 (medido con un solo bloque) | 124 | 132 | 152 | |

Medido antes con el prototipo, que tenia un solo bloque (3 Text2), NKS 17:

| Caso | Sin efecto | Este | El anterior | BurnIn nativo |
|---|---|---|---|---|
| Prender, 2 procesadores logicos | 313 | 337 | 1.516 | 487 |
| Prender, GPU al 100 % | 279 | 331 | 1.404 | 457 |
| Agregar el efecto | 365 | 414 | 9.269 | 719 |
| Llamadas a python al prender | 0 | 0 | 12.644 | 0 |

- **Que pesaba**: la cantidad de nodos y de expresiones, no el cuerpo de las
  funciones. Con respuestas guardadas en vez de nuestras funciones el gizmo
  anterior solo bajaba de 1.254 a 1.170 ms.
- **GPU**: con cuatro efectos apilados, para que la diferencia supere al ruido,
  cada uno suma 0,18 ms por cuadro en NKS 17 y 16; el anterior, 0,27 y 0,22. Con
  un solo bloque gastaba mas que el anterior (en el proyecto real, 3,6 ms por
  cuadro contra 3,1, seis vueltas): por eso lo de arriba va aparte. El costo de
  separarlo son tres Text2 mas: prender suma 78 ms al piso en NKS 17 (antes 45) y
  51 en NKS 16 (antes 24), y cada cuadro ~1 ms mas de hilo. No se probo en una
  placa mala de verdad (poca memoria, drivers viejos, integrada).
- **Opciones**: ninguna sale cara. Hilo por cuadro, material sintetico: fabrica
  7,3; once campos 7,6; Edge girado 9,5; sin efecto 5,3.

**Lo que NO funciona, medido:** dibujar los fondos con nodos nativos
(Crop + Expression + Merge, o Rectangle). En un render offline da bien, pero
en el timeline no dibujan nada y tres o mas Merge2 encadenados tiran NKS 17.
El banco offline no sirve para decidir: todo cambio de estructura se valida
en el visor del timeline. Detalle en `Docu_SoftEffects_Aprendizajes.md`.

**Escrituras de knobs**: cada una hace que NKS vuelva a dibujar los cuadros
guardados (~130-170 ms, igual que el nativo). Las del mismo ciclo de eventos
se juntan; por eso `aplica()` compara antes de escribir.

**El clip de un cuadro no se busca en el bin**: recorrerlo con
`findItemsInProject` deja en memoria un envoltorio de Python por item que NKS
no libera (`Docu_Fuga_Handles.md`). Las tablas leen los track items.

Agregar CUALQUIER efecto por API con la reproduccion andando (tambien un
Text2 comun) traba NKS 10 s exactos; parado tarda 5-20 ms: es de NKS.

## Diagnostico en otra maquina: log de tiempos [Perf]

Existe porque a un usuario con una RTX 3080 el efecto le andaba lentisimo
en su maquina (en la de Lega anda bien): lento al agregarlo, al prender o
apagar cosas, y NKS se trababa al apretar Open Burn-in Panel. En la maquina
de Lega abrir el panel tarda ~16 ms y no escribe ningun knob (medido el
23-11), asi que la causa hay que medirla en la maquina que falla. Con v4.029
(sin BlinkScript) se le pide al usuario que repita lo que le andaba lento y
que mande el log.

- **Donde:** `LGA_HieroTools/LGA_NKS_BurnIn_py/logs/DebugPy_LGA_NKS_BurnIn.log`,
  dentro del pack instalado. Se pisa en cada sesion de NKS: hay que mandarlo
  ANTES de volver a abrir NKS. Con dos NKS abiertos a la vez escriben el
  mismo archivo (la linea `sesion` lleva el pid para separarlos).
- **Siempre prendido y barato:** el render solo suma contadores; nada se
  escribe por frame.

Lineas, todas con el prefijo `[Perf]`:

| Linea | Que dice | Quien la escribe |
|---|---|---|
| `sesion: NKS ..., HieroTools ..., Windows ..., N nucleos, pid ...` | con que se corre | `perf_header` (al registrar el efecto) |
| `setup <efecto>: X ms` | agregar el efecto o cargar un proyecto que lo tiene | `LGA_NKS_BurnIn_Effect.update_now` |
| `actualizacion`, `mascara` o `tablas <efecto>: X ms` | cada cambio de knob o del panel (agrupado por ciclo de eventos) | `LGA_NKS_BurnIn_Effect.update_now` |
| `abrir panel: X ms (buscar efecto, armar, fuente, mostrar)` | el costo del panel en si | `LGA_NKS_BurnIn_Panel._perf_open` |
| `panel visible y NKS libre a los X ms del click` | cuando NKS vuelve a atender eventos con la ventana mostrada; si aca hay segundos y la linea anterior es chica, lo lento es lo que NKS hace al mostrarla, no el panel | idem (QTimer de 0 ms) |
| `render X s: N cuadros armados` | cuantos cuadros armo el motor; cada ~2 s y solo si hubo render. Ahi se anotan tambien los errores del motor | `perf_flush`, desde el vigia |
| `NKS trabado ~X ms (ultima actividad del efecto: ...)` | el hilo principal estuvo trabado mas de 0,7 s; nombra lo ultimo que hizo el efecto (knob, actualizacion, abrir el panel, setup) | `_perf_tick` del vigia de la mascara (`LGA_NKS_BurnIn.py`) |

Como leerlo: si los `NKS trabado` son largos y los `render` y
`actualizacion` chicos, el tiempo no se va en el Python del efecto sino en
el render del propio NKS (los Text2, la lectura del media, la GPU). Si
`ultima actividad` dice `ninguna`, el efecto no hizo nada antes del trabado
(por ejemplo al arrancar NKS).

## Limitaciones conocidas

- Un burn-in por vez en la ventana: edita el primer efecto LGA_BurnIn que
  encuentra en la secuencia activa (boton Refresh para re-buscar).
- Un cambio de colorspace o del nombre de un track tarda hasta 3 s en verse, y no
  se ve mientras reproduce.
- Comparacion de resolucion solo para plates (EXR por default).
- **Fuentes del pack**: sin `LGA BurnIn Back` los fondos no se dibujan y sin
  `LGA BurnIn Text` los campos salen corridos. Nuke las lee al arrancar: tras
  actualizar el pack hay que reabrirlo. Si faltan queda un `ERROR` en el log.
- **Costados girados**: el pivote sale del formato de la secuencia que
  contiene el efecto (`_timeline_format`: la activa si lo contiene, si no la
  primera que lo contenga). Una secuencia sin formato da 0x0 (medido en una
  secuencia vacia) y se descarta: con 0x0 el pivote quedaba en (9.6, 9.6) y
  los campos girados fuera del cuadro. Mecanismo del giro en
  `Docu_SoftEffects_Aprendizajes.md`.
- **Leer knobs de texto con `getText()`**: `value()` de un String_Knob
  evalua los corchetes como TCL; con el JSON del mapa devuelve
  `missing close-bracket` (medido).
- **Refresco del viewer**: el efecto no fuerza ningun refresh; el cambio de un
  knob ya re-renderiza el frame. Nunca usar `Viewer.flushCache()`: pausa el
  cacheo en diferido y el viewer deja de dibujar frames al mover el playhead
  (era el cuelgue al agregar el efecto, hasta v1.04 de `LGA_NKS_BurnIn`).

- **Agregar un efecto reproduciendo** (por API, cualquier efecto) traba NKS
  10 s; parar antes (medido el 23-11).

## Pendientes

- **Usuario con RTX 3080 al que todo le anda lento** (ver «Diagnostico en
  otra maquina»): pasarle esta version y pedirle el log.
- Aplicar defaults de config a instancias nuevas (hoy los defaults viven en
  el gizmo generado).

## Como probarlo sin el visor

El visor de una instancia aparte SI dibuja si el cacheo no esta pausado:
`viewer.resumeCaching()`, esperar ~1 s, `setTime()` a un frame NUEVO y
`viewer.image()` (medido 2026-11-14). Es la unica forma de validar lo que se
ve en el timeline (ver "Rendimiento"). Lo de abajo sirve solo para el
render offline. Para validar el
render se arma dentro de NKS, por dev-link, un `Read -> LGA_BurnIn ->
Write` con `nuke.execute` a un PNG: el gizmo es un nodo comun y el render es
deterministico. Ahi no hay metadata `hiero/*` (Clip vacio) ni secuencia
duena (el pivote se fuerza con el formato del Read).

## Referencias tecnicas

| Modulo | Import | Funciones clave |
|---|---|---|
| `LGA_HieroTools/LGA_NKS_BurnIn.py` | registro (startup) | `_register`, `_on_knob_changed`, `_es_derivado`, `_start_mask_watcher`, `_mask_tick`, `_has_open_viewer`, `_seq_project_open`, `_seq_stable_key`, `_viewer_matches_sequence`, `_burnins_of`, `_perf_tick`, `_sync_tables`, `_tables_tick`, `_on_edit_event`, `_on_view_event`, `_on_project_closed` |
| `LGA_HieroTools/LGA_NKS_BurnIn_py/LGA_NKS_BurnIn_Layout.py` | `import LGA_NKS_BurnIn_Layout` | `line_height` (`CAP_HEIGHT_FS`, `TEXT_DY_FS`), `parse`, `dump`, `active`, `default_state`, `fresh_arrangement`, `move_to`, `move_next_to`, `slot_of`, `visible_fields`, `stack_state`, `set_stack`, `is_default`, `compute`, `mask_inset`, `side_pivot`, `line_height` |
| `LGA_HieroTools/LGA_NKS_BurnIn_py/LGA_NKS_BurnIn_Fast.py` | `import LGA_NKS_BurnIn_Fast` | `aplica`, `config`, `grilla`, `registra`, `look_de`, `tablas`, `tabla_de`, `clave`, `lee_tablas`, `cambio_sin_aviso`, `suelta_cerrados`, `novedades`, `error_del_motor`, `asegura_tcl` |
| `LGA_HieroTools/LGA_NKS_BurnIn_py/LGA_NKS_BurnIn_Fast.tcl` | lo registra `asegura_tcl` | `lga_bi`, `lga_bi_calc`, `lga_bi_texto`, `lga_bi_campo`, `lga_bi_tabla`, `lga_bi_revisa`, `lga_bi_ok`, `lga_bi_med`, `lga_bi_mv`, `lga_bi_fill`, `lga_bi_banda` |
| `LGA_HieroTools/LGA_NKS_BurnIn_py/LGA_NKS_BurnIn_Logic.py` | `import LGA_NKS_BurnIn_Logic` | `bi_ok` (puntos rojos del panel), `get_config`, `invalidate_cache`, `_res_targets` / `_res_matches`, `_plate_tc_frames`, `layout_text`, `viewer_frame`, `perf_log`, `perf_mark`, `perf_last`, `perf_flush`, `perf_header` |
| `LGA_HieroTools/LGA_NKS_BurnIn_py/LGA_NKS_BurnIn_Effect.py` | `import LGA_NKS_BurnIn_Effect` | `setup`, `schedule_update`, `update_now`, `is_busy`, `apply`, `viewer_mask_aspect`, `apply_mask`, `_timeline_format`, `_input_format`, `_apply_script`, `_on_input_change`, `_report_errors`, `on_setup` |
| `LGA_HieroTools/LGA_NKS_ViewerTL_Panel_py/LGA_NKS_Viewer_Mask.py` | `from LGA_NKS_ViewerTL_Panel_py import LGA_NKS_Viewer_Mask` | `set_mask`, `apply_mask` (el boton 3:2; solo pone la mascara para LGA_BurnIn) |
| `LGA_HieroTools/LGA_NKS_BurnIn_py/LGA_NKS_BurnIn_Panel.py` | `import LGA_NKS_BurnIn_Panel` | `show_panel`, `_perf_open`, `BurnInPanel`, `BurnInMap`, `TickSlider`, `Segmented`, `HieroController` |
| `LGA_HieroTools/LGA_NKS_BurnIn_py/LGA_NKS_BurnIn_Config.py` | `import LGA_NKS_BurnIn_Config` | `resolve`, `parse_res`, `parse_res_targets`, `format_res_targets`, `parse_fps`, `load_user_file`, `save_user_file`, `list_presets`, `load_preset`, `save_preset` |
| `LGA_HieroTools/LGA_NKS_BurnIn_py/LGA_NKS_BurnIn_ProjectTag.py` | `import LGA_NKS_BurnIn_ProjectTag` | `find_project`, `read_config_json`, `write_config` |
| `Python/Startup/LGA_HieroTools_Startup.py` (fuera del paquete) | startup | `NUKE_FONT_PATH`, `_refresh_font_cache`, `_font_cache_dirs` |
| `LGA_HieroTools/LGA_NKS_Shared/fonts/LGA_BurnIn_Text-400/600/700.ttf` | fuente (`gen_burnin_fonts.py`, desde `LGA_Inter_Tab-*.ttf`) | familia `LGA BurnIn Text`; avances `U+E000+i`, retrocesos `U+E030+i` seguido de `U+E020` |
| `LGA_HieroTools/LGA_NKS_Shared/fonts/LGA_BurnIn_Back.ttf` | fuente (mismo generador) | familia `LGA BurnIn Back`; rellenos `U+E010+i`, tapas `U+E100+i` / `U+E200+i`, barras de Band `U+E400..EDxx` |
| `LGA_HieroTools/LGA_NKS_Shared/LGA_UI_Style_HieroTools.py` | `from LGA_NKS_Shared.LGA_UI_Style_HieroTools import Style, Color, Metric` | `apply_ui_font`, `semibold_css`, `emphasis` |
| `LGA_HieroTools/LGA_NKS_Shared/LGA_UI_CustomTooltip_HieroTools.py` | `from LGA_NKS_Shared.LGA_UI_CustomTooltip_HieroTools import set_custom_tooltip` | tooltips del panel |

## Deuda de diagnostico

Todo lo aprendido (y sufrido) esta en `Docu_SoftEffects_Aprendizajes.md`.
