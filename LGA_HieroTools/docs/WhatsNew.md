---
product: LGA HieroTools
release_repo: legandrop/LGA_HieroTools
tech_changelog: ChangeLog.md
version_heading: "v{v}:"
roles: [Coordinators, Reviewers]
editions: [studio, client]
platforms: [win, mac]
---
# What's new in LGA HieroTools
<!-- Editable while a version is unpublished. NOT append-only. Published versions are frozen. -->

## Unreleased
- [improved] `LGA BurnIn` ya no traba Nuke Studio: prender su track es casi inmediato y reproducir con él cuesta casi lo mismo que sin él.
- [fixed] El color de texto de `LGA BurnIn` vale para todos los campos. Antes TC, resolución y fps salían siempre blancos.
- [fixed] Exportar desde Nuke Studio un timeline con `LGA BurnIn` ya no falla.
- [improved] Hacer click en una fila de los resultados de `Pull` responde mucho más rápido: el shot y el texto de `Shot Info` aparecen casi al instante, también en shots con muchas versiones. Las imágenes entran después, sin trabar; en un shot con muchas versiones siguen apareciendo de a poco.
- [improved] Si hacés click en varias filas seguidas del `Pull`, siempre queda la última.
- [fixed] Al hacer click en una fila de otro timeline, el playhead podía quedar fuera del shot elegido.
- [fixed] Cerrar `Locate Shots from Thumbnails`, o salir de Nuke Studio, mientras está buscando ya no deja procesos abiertos en la PC.
- [fixed] `Import Shot` ya no muestra una resolución inventada para un EXR ilegible cuando la carpeta tiene una en el nombre, como `2048x858`.
- [improved] `Thumbnail`, `Slate Frame` y `Create Shot` capturan hasta medio segundo más rápido cuando el track `BurnIn` está prendido.
- [fixed] `Thumbnail`, `Slate Frame` y `Create Shot` capturan el cuadro del playhead aunque estés reproduciendo. Antes la imagen podía ser de otro plano.
- [improved] `Create EXR v000` ya no congela Nuke Studio mientras escribe los EXR: el botón muestra `Creating...` y los clips aparecen cuando están todos.
- [fixed] Reemplazar una v000 que estás viendo en `Create EXR v000` ya no puede dejarla con cuadros de menos.
- [fixed] `Create EXR v000` con varias tasks se deshace entero con un solo Ctrl+Z. Antes hacía falta uno por task.
- [improved] En `Locate Shots from Thumbnails`, la imagen del visor aparece mucho antes al cambiar de fila.
- [fixed] `Replace Clip` y `Self ReplaceClip` dejan el clip en el mismo bin que el original. Antes quedaba en una subcarpeta nueva o, en `Self ReplaceClip` con dos proyectos abiertos, en `Conform`.
- [improved] Aplicar `Shot Marks` congela mucho menos Nuke Studio: con 300 marcas, actualizarlas baja de 9 a unos 3 segundos, y si la planilla no cambió es inmediato.
- [fixed] Después de un `Pull Status` que trae versiones nuevas alcanza con un Ctrl+Z. Antes quedaban pasos vacíos en el medio.
- [improved] `Fix Zombies` revisa el timeline sin congelar Nuke Studio medio segundo.
- [improved] Los botones de estado de `Rev Status` ya no congelan Nuke Studio casi un segundo en cada click: el botón muestra `Checking...` mientras consulta la sesión. La ventana de la nota dice la versión en el título.
- [fixed] `Pull Status` ya no cambia clips de un proyecto que acabás de cerrar: avisa que no hay un timeline abierto.
- [improved] El botón `Pull Status` avisa que está trabajando: dice `Reading...` y después `Applying...`.
- [improved] Clean Project se deshace entero con un solo undo. Antes había que deshacer clip por clip.
- [fixed] `Check Frames` ya no da por sano un EXR que Nuke no puede leer: lo revisa en el disco y lo marca.
- [fixed] `TL | Refresh` ya no cierra los otros timelines que tengas abiertos en pestañas.
- [fixed] Si elegís Save al cerrar o actualizar un proyecto y Nuke no lo puede guardar, el proyecto queda abierto. Antes se cerraba y se perdían los cambios. `Upload to Wasabi` tampoco sube el archivo viejo.
- [fixed] El botón `Update` del Projects Panel ya no descarta los cambios sin guardar: pregunta antes de abrir la versión nueva.
- [fixed] `TL | Refresh` ya no puede cerrar otro viewer o timeline que tengas abierto.
- [fixed] `TL | Refresh` conserva el zoom, los canales, el modo de play, el salto de cuadros, el proxy, el aviso de exposición y la comparación A/B del viewer.
- [fixed] Cambiar de timeline, o usar `TL | Refresh`, con otro viewer reproduciendo de fondo ya no tarda 11 segundos.
- [fixed] Cambiar de timeline, `TL | Refresh` y otras tools que buscan ventanas de Nuke Studio podían cerrarlo de golpe, muy de vez en cuando.
- [fixed] `TL | Refresh` ya no puede cerrar el timeline sin reabrirlo: si el viewer activo es el de un clip, o no hay ninguno, avisa y deja todo como está.
- [improved] Un click en otro timeline mientras se está cambiando ya no se mezcla: se abre cuando termina el primero.
- [fixed] Al volver a un timeline desde el Projects Panel, el playhead ya no queda en un cuadro inválido.
- [improved] Nuke Studio abre casi un segundo más rápido: los paneles ya no esperan la respuesta de ShotSync.
- [improved] `TL | Refresh` ya no muestra saltos mientras trabaja: se ve sólo el resultado final.
- [fixed] `TL | Refresh` vuelve a reabrir el timeline, y conserva la saturación y el aspecto de la máscara del viewer.
- [fixed] Al abrir desde el Projects Panel un timeline que nunca habías visitado, el playhead queda en el mismo cuadro que tenías en el anterior.
- [fixed] Con dos proyectos abiertos, deshacer un Pull, un Reconnect o un cambio del Edit Panel vuelve atrás la acción entera.
- [fixed] Cambiar de timeline desde el Projects Panel, o usar `TL | Refresh`, mientras se está reproduciendo ya no congela Nuke Studio unos 20 segundos. La reproducción se frena y el timeline nuevo queda quieto.
- [fixed] `Shot Priority` ya no congela Nuke Studio mientras cambia la prioridad, tampoco con varios shots seleccionados.
- [fixed] `Check Frames` ya no marca como faltantes los cuadros con ceros adelante (`0001`), y revisa también los EXR sueltos, que siempre salían sanos.
- [fixed] `Check Frames` es más rápido, ya no usa los datos del timeline desde otro hilo (podía cerrar Nuke Studio) y el botón `Cancelar` ahora corta la revisión.
- [improved] `ON Clips / OFF v00` se deshace entero con un solo undo y sólo toca los clips que cambian.
- [fixed] Organize Project ordena el proyecto del timeline que tenés activo. Antes, con dos proyectos abiertos, podía ordenar el otro. Si no puede saber cuál es, avisa y no mueve nada.
- [fixed] Clean Project ya no borra las versiones offline que están puestas en un timeline ni los clips que sólo se usan en tracks de audio.
- [fixed] Clean Project limpia el proyecto del timeline que tenés activo. Antes, con dos proyectos abiertos, podía limpiar el otro. Si no puede saber cuál es, avisa y no borra nada.
- [fixed] Después de usar `Reveal in Web`, otras herramientas (Push, Assign, Shot Info, las marcas, el refresco de proyectos) podían quedar más lentas hasta reiniciar Nuke Studio.
- [improved] La ventana de Bulk Import con muchos shots se abre mucho más rápido y ya no congela Nuke Studio al aparecer. Cambiar de un shot a otro y abrir Preview también es más ágil.
- [improved] Import Shot ya no congela Nuke Studio mientras lee las carpetas, y con varios shots tarda menos. Si tarda, muestra una espera con `Cancel`, y abre la ventana de import cuando está todo listo.

## v4.039
- [fixed] Create v000 pone el código del vendor en el nombre de los EXR en los proyectos donde los renders lo llevan y el shot no, también desde `Import and Create V000`.
- [fixed] Triple Check ya no marca error en los minicuts (los shots con el plano en 0000): entregan un video y no EXR. Si destildás `Only issues`, los ves con el nombre en celeste, como en ShotSync.
- [new] Triple Check tiene el checkbox `Hide Size differs in Delivery Apr`, prendido al abrir: oculta los shots aprobados donde lo único distinto es el peso.

## v4.038
- [fixed] Create NK v000 pone el código del vendor en el nombre del script cuando el template lo lleva, así los renders salen con el nombre correcto. `Open in NukeX` encuentra ese script también desde el clip v000.
- [fixed] El Pull, Match Version y los Compare encuentran la última versión aunque unos renders del shot lleven el código del vendor en el nombre y otros no. Antes el clip se quedaba en la versión vieja.
- [fixed] La ventana de Shot Marks muestra la foto de cada shot al pasar de una marca a otra. Antes se quedaba con la primera que habías abierto.

## v4.037
- [improved][studio] Lo que hacés en Hiero se guarda sólo en ShotSync. Ya no se intenta copiar a PipeSync, así que no vuelve a salir el aviso de cambios que no se copiaron.

## v4.036
- [improved][studio] Si un cambio no se pudo copiar para quien todavía usa PipeSync, el Projects Panel te lo dice en una línea. En ShotSync queda guardado igual.
- [improved] Los paneles y botones ya no se llaman Flow: `Flow Pull` es `Pull Status`, `Flow Review` es `Rev Status`, `Flow | S3` es `Shots | S3` y `Reveal in Flow` es `Reveal in Web`. Hacen lo mismo, están en el mismo lugar y conservan sus atajos.
- [improved][studio] Hiero Tools trabaja siempre con ShotSync: ya no hay que elegir la app en el Projects Panel. Si ShotSync no se puede actualizar, te avisa de cuándo son los datos y no guarda nada hasta que vuelva.
- [improved][client] Cada proyecto usa siempre la app que le corresponde. Si en tu computadora falta, te lo dice en vez de usar la otra.
- [fixed][client] El Pull y Shot Info leen bien un timeline con proyectos de ShotSync y de PipeSync mezclados. Si un shot queda afuera, te dice cuál es el motivo.
- [fixed] `Reveal in Web` abre siempre el shot correcto de ShotSync. Si trabajabas en más de un sitio de ShotSync con el mismo navegador, podía mostrar otro.
- [new] El Edit Panel tiene el botón `Shot Player`: abre en Shot Player los clips seleccionados, o el timeline entero, con los mismos cortes, transforms y AMF de cada clip. Desde ahí lo podés exportar. Necesita la última versión de Shot Player.

## v4.035
- [fixed] Push, Pull y las demás herramientas del Flow Panel encuentran el shot cuando el render lleva el código del vendor y el nombre del shot no. Antes avisaban que el shot no existía.

## v4.034
- [fixed][studio] Las notas que mandás desde el Flow Panel con ShotSync le llegan en Flow al artista del shot. Según tu cuenta, podían quedar dirigidas a otra y el artista no recibía el aviso.

## v4.033
- [fixed] El Refresh del Projects Panel siempre actualiza la lista. Con Nuke Studio ocupado, a veces quedaba la anterior.
- [improved][client] Hiero Tools usa la ShotSync que ya tenés instalada. Ya no busca ni abre una segunda aplicación aparte. Si para un proyecto te hace falta ShotSync 1.12, te lo dice.
- [improved][client] El Projects Panel avisa que falta entrar a ShotSync sólo si algún proyecto de la lista puede necesitarlo, y te dice cuál. Si todos son de PipeSync, no aparece nada.
- [fixed] La barra de estado ya no muestra el Frame Server en OK cuando está caído: después de una pausa larga de Nuke Studio, como abrir un proyecto, escondía por un momento el botón de reiniciarlo.

## v4.032
- [new] Import Shot le sugiere un track a todos los plates, también a los que no llevan letra (crown ball, witness, chart, ref). Si faltan tracks, los muestra como `(new)` y los crea en su lugar recién cuando importás.
- [new] Import Shot junta en un mismo track los plates cortos que entran uno detrás del otro en la duración del aPlate, así el timeline no se llena de tracks.
- [new] Import Shot crea también los tracks de EditRef, comp, roto y cleanup que falten: los muestra como `_comp_ (new)` y los agrega en su lugar cuando importás.
- [new] En Import Shot, lo que no va al timeline (el SeqRef, el MOV de un plate que ya está en EXR, un turntable) sale como `Bin only` en vez de en rojo, y se importa al bin del shot. También lo podés elegir a mano.
- [improved] Al importar varios shots juntos, uno que no tiene nada para el timeline se saltea con un aviso. Antes frenaba el import de todos.
- [new] En el Projects Panel, el clic derecho sobre un timeline suma `Rename Timeline...` y `Duplicate Timeline...`. La copia sale completa, con sus efectos y anotaciones, y los dos se deshacen con Ctrl+Z.
- [new][client] El Flow Panel y el panel Flow | S3 trabajan también con los proyectos que están en ShotSync: Flow Pull, los estados con su nota, Shot Info, Modify Shot, Shot Priority, Thumbnail, Reveal in Flow y Triple Check. Si en tu computadora tenés PipeSync y ShotSync, cada proyecto usa la app que lo tiene.
- [fixed][studio] Flow Pull vuelve a mostrar los publish del equipo si tenés ShotSync instalado pero trabajás con PipeSync. Desde la versión anterior podía comparar contra datos de hacía días.
- [fixed][studio] Usar PipeSync y Nuke Studio en la misma computadora ya no te cierra la sesión de ShotSync.
- [new] El Projects Panel te avisa si está usando datos viejos: de qué app son, de cuándo, y qué hacer para actualizarlos.
- [improved] Con ShotSync 1.11, Flow Pull actualiza los datos antes de comparar, aunque ShotSync esté cerrado. Si no puede, corre igual y te dice de cuándo son.
- [improved] Import Shot te avisa antes de importar si algo que tildaste no va a entrar porque no tiene track o no hay lugar.
- [improved] Flow Pull termina antes: en un timeline de 100 clips, casi 3 segundos menos.
- [improved] Nuke Studio ya no da un tirón por segundo cuando la máquina está ocupada con otra cosa (una compilación, un render): la barra de estado dejó de frenar la interfaz mientras consulta al Frame Server.
- [fixed] Nuke Studio ya no se cierra si cerrás o cambiás el timeline con una ventana abierta y después seguís desde ahí: pasaba en Import Shot, en el preview de In/Out de `Create v000`, en las filas de Flow Pull y en el aviso `Task / Track Mismatch`.
- [fixed] Nuke Studio ya no se cierra si deshacés con Ctrl+Z la creación de un timeline que tenés abierto y después elegís otro en el Projects Panel.
- [fixed] Shot Info muestra la hora correcta en las notas que vienen de ShotSync: antes salían tres horas adelantadas.
- [fixed] Si mandás una nota con el clip en una versión anterior, Shot Info la muestra sólo en esa versión. Antes aparecía también en la última.
- [fixed] Una nota mandada desde el Flow Panel ya no aparece dos veces en ShotSync y en Shot Info después de sincronizar.
- [fixed] Modify Shot ya no crea una segunda task Comp cuando la del shot está escrita en minúsculas.
- [fixed] Modify Shot conserva los reviewers que la ventana no muestra. Antes, al aceptar, los quitaba.
- [fixed] Modify Shot muestra apagado, con el motivo, al reviewer que tu usuario no puede asignar en ese proyecto. Antes lo podías tildar y parecía guardado.
- [fixed] Con dos proyectos abiertos, Import Shot guarda los clips en el bin del proyecto donde estás importando. Antes podían quedar en el otro.
- [fixed] Si abrís un segundo Bulk Import con otro abierto, quedan los dos. Antes se cerraban ambos.
- [fixed] Después de importar dos shots seguidos, Ctrl+Z deshace los dos, uno por vez. Antes, tras deshacer el segundo, había que apretarlo varias veces más para llegar al primero.
- [fixed] Import Shot ya no dice que un shot existe cuando el que está en el timeline sólo empieza con el mismo nombre.
- [fixed] `Create New Track`, `Create v000` y Compare Versions ya no despegan los efectos de sus clips al agregar un track.
- [fixed] El clic derecho del timeline ya no repite `Trim In to Playhead` y `Trim Out to Playhead` cada vez que usás `Trim In` o `Trim Out` del Edit Panel.
- [fixed] `Check Frames` ya no suma un menú `Herramientas` a la barra de menús de Nuke Studio cada vez que lo usás.

## v4.031
- [new][win] El Edit Panel suma `Convert to DWAA`: convierte a DWAA las secuencias EXR de los clips que seleccionaste, en su misma carpeta, y borra los originales al terminar, para liberar disco. Los suma en pausa a la `Transcode Queue`, que se abre sola: podés ir juntando clips sin que se toque nada en disco y convertirlos todos juntos con `Play`. Es el botón verde del panel.
- [new] Shot Marks lee la columna Key Shot de la planilla: la marca de cada keyshot va en violeta y la ventana de la marca lo indica.
- [new] La ventana de la marca de Shot Marks muestra la prioridad del shot (el paquete: 1, 2 o 3) y podés cambiarla con un click, como la dificultad.
- [improved] Al convertir un proyecto a Nuke 16 desde el Projects Panel, el diálogo arranca en `Increment version`, que ahora es un version up puro: la copia sale con la versión siguiente, sin agregarle `NKS16` al nombre, y queda como la última del proyecto. `NKS16` queda solo en `Rename`, que sigue a un click.
- [improved] La ventana de la marca de Shot Marks se puede agrandar y achicar desde el borde, y recuerda el tamaño que le diste. Con un brief largo ya no se sale de la pantalla: el contenido se puede scrollear.
- [improved] Mejor estabilidad y menos trabajo repetido tras sesiones largas: cerrar `Flow Pull`, `Shot Marks` o el último proyecto abierto libera memoria sin colgar Nuke Studio, `Flow Pull` evita re-escanear carpetas si no hay versiones nuevas en disco y el `BurnIn` no dispara recálculos falsos al cambiar de timeline.

## v4.030
- [improved] La ventana de Flow Pull se abre a la derecha de la pantalla de Nuke Studio, así no tapa el viewer.
- [new] En la ventana de Flow Pull, los keyshots llevan el rombo rojo de PipeSync a la derecha de su New Status.
- [improved] En la ventana de Flow Pull, Only in review y Only for me pasan a un icono de filtro que abre la lista de estados, como en PipeSync: elegís qué estados ver, con Shift+click dejás uno solo, y Only in review ahora deja solo los reviews de cada persona.
- [improved] Flow Pull deja a Nuke Studio congelado bastante menos tiempo: en un timeline grande, unos pocos segundos en lugar de más de diez.
- [new] En la ventana de Flow Pull, los shots cuya última versión de Flow todavía no está en el timeline llevan un warning amarillo a la izquierda de su New Status.
- [improved] La ventana de Flow Pull lista todos los shots del timeline, hayan cambiado o no, así con el filtro ves por ejemplo todos los que están en Review Dir.
- [improved] Al guardar una copia para Nuke 16, `NKS16` va antes del número de versión, tanto en `Rename` como en `Increment version`, así la versión sigue al final del nombre.
- [new] Flow Pull pone un marker rojo en el centro de cada keyshot del timeline, los mismos shots que llevan el rombo rojo en PipeSync, y los vuelve a ubicar en cada Pull si el corte se movió.

## v4.029
- [improved] Create Shot nombra las carpetas de cada task igual que PipeSync y FileManager S3, y en DMP y en las tasks de 3D crea solo las tres carpetas de trabajo, review y publish; si el shot ya tenía la carpeta escrita en minúscula, la sigue usando.
- [fixed] Apply AMF aplica bien los planos que traen dos correcciones de color: antes repetía la primera. Y si falta un archivo de color del plano, ya no aplica dos veces el LUT del show: te avisa cuál falta.
- [improved] El cartel final de Apply AMF se lee de un vistazo: cada shot con sus problemas debajo, y cada archivo que falta destacado con su nombre y qué hacer.
- [fixed] Apply AMF aplica el grade de los planos que llegan sin su archivo de corrección de color, tomándolo del AMF, y te avisa que lo chequees contra el EditRef.
- [new] En ClipColor, Fix Colors corrige de una vez los colores de plates, referencias de edición y versiones cero de toda la secuencia activa.
- [new] En Viewer | TL, Shift+clic en Prev Rev o Next Rev te lleva al Review Dir anterior o siguiente y abre Shot Info, también con Ctrl+Alt+coma o Ctrl+Alt+punto.
- [improved] Shot Info es siempre una sola ventana, al costado de la pantalla: abrirlo de nuevo (botón, Shift+T, Prev/Next Rev o una fila del Flow Pull) cambia su contenido en el lugar donde la dejaste, y tiene Keep on top prendido por defecto.
- [fixed] Al saltar con Prev/Next Rev, Shot Info ya no se queda con el teclado: podés seguir saltando con los shortcuts.
- [new] El panel de LGA BurnIn tiene la distribución Classic, con el orden de los burn-ins amarillos de siempre: el frame y el nombre del clip abajo a la izquierda, el timecode abajo al centro, y la resolución, los fps y el codec abajo a la derecha.
- [fixed] LGA BurnIn ya no muestra en el primer cuadro de un plano el frame y el timecode del plano anterior, ni pinta el timecode de rojo sin motivo.
- [improved] En Plate res del panel de LGA BurnIn podés poner varias resoluciones válidas separadas por comas, por ejemplo la del timeline y 3840x2160: la resolución se pinta de rojo solo si el plate no coincide con ninguna.
- [fixed] El fondo del frame y del timecode del LGA BurnIn ya no cambia de ancho al reproducir ni queda vacío de un lado: los números ocupan siempre el mismo lugar.
- [improved] LGA BurnIn ya no depende de la placa de video y le pide mucho menos trabajo a Nuke Studio: en computadoras sin una GPU potente el timeline anda fluido con el efecto puesto, con el mismo look de fondos redondeados, y prender o apagar un track ya casi no traba Nuke Studio.
- [improved] En LGA BurnIn el texto queda centrado en su fondo, con el mismo espacio arriba, abajo y a los costados.
- [fixed][win] el LGA BurnIn usa su propia tipografía aunque no la tengas instalada, y el peso Bold ya no sale con otra letra.

## v4.028
- [improved] El botón `Check Shots Exist` sale del panel Flow | S3: lo que hacía, avisar los shots del timeline que no están en Flow, ahora lo hace `Triple Check`.
- [new] Botón `Triple Check` en el panel Flow | S3: compara la última versión publicada de cada shot del timeline en Flow, en Wasabi y en tu disco, te avisa lo que no coincide (versiones que faltan, incompletas o en la carpeta de otro shot, shots que no están en Flow, que están repetidos en Flow o que faltan en el timeline) y te deja bajar o subir cada una con un click. Muestra el estado de cada task en Flow, se puede filtrar por estado y ordenar con un click en cada columna, y cada fila tiene un botón para ir a ese shot en el timeline.
- [fixed][for: Coordinators][studio] quitar shots de Wasabi desde el panel de assignees (Ctrl+Shift+Click en un usuario, o la limpieza de shots entregados) encuentra también los shots de las personas que tienen muchos asignados, y ya no falla al sacar uno de una policy casi llena.
- [fixed] Flow Pull ya no cierra Nuke Studio al terminar cuando el timeline tiene clips rotos (los que arregla Fix Zombies).
- [improved] El botón OK for Delivery del Flow Review Panel abre la ventana de nota, para mandar un mensaje y capturas junto con la aprobación; si la dejás vacía, no se crea nota.
- [fixed] Flow Push vuelve a adjuntar a la nota las capturas de ReviewPic cuando la conexión falla en el primer intento; si igual no sube, el aviso dice por qué y la captura no se borra.
- [fixed][win] Flow Pull ya no llena XYplorer de carteles «Label … is not defined» cuando tu XYplorer no tiene las etiquetas de color de los estados de Flow: esas carpetas simplemente no se pintan.

## v4.027
- [improved] Fix Colorspaces, y el arreglo automático después de un Flow Pull, dejan todos los MXF del timeline en Video Range y en `Output - Rec.709`: NKS los abría en Full Range y se veían lavados, y uno puesto en el track de comps podía quedar en ACES.
- [new] En LGA BurnIn, el timecode se pinta de rojo cuando no coincide con el del plate del track `aPlate` en ese frame, así ves enseguida un comp corrido.

## v4.026
- [improved] El panel de LGA BurnIn (botón `Open Burn-in Panel`) ahora funciona como el de Shot Player: elegís una distribución, arrastrás cada campo a su lugar del cuadro o lo escondés en `Hidden`, y el tamaño, el fondo (`Panels`, `Band` o `Text`) y el giro de los costados valen para todos los campos.
- [new] LGA BurnIn suma los campos `Track`, `Date` y `Codec`.
- [improved] LGA BurnIn arranca con un layout nuevo: el nombre del clip, los fps, la resolución, el codec y el colorspace abajo, y el timecode y el frame arriba a la derecha.
- [improved] Se quitó `LGA BurnIn v0` del menú Effects: queda un solo LGA BurnIn.
- [improved] Con una máscara en el viewer, incluso al 50%, los burn-ins de LGA BurnIn se corren hacia adentro y quedan a la vista, con cualquier aspect que elijas.
- [new] Shot Marks pone una marca por clip en un timeline de edit refs (un clip por shot), sin necesitar timecodes en la planilla: cada marca dura lo que su clip, y la vista previa te muestra los shots sin clip y los clips sin fila en la planilla.
- [improved] La ventana de la marca muestra también el grupo del shot (columna Grupo), y con el brief en dos idiomas usa el inglés.

## v4.025
- [new] En el panel Flow | S3, `Download Clip` con Ctrl+Alt+Click te deja elegir la carpeta donde se baja la última versión del clip, y con Ctrl+Alt+Shift+Click baja a la última carpeta que elegiste, sin preguntar (hace falta FileManager S3 actualizado).
- [improved] cuando cambiás un estado con los botones de Flow Push, PipeSync abierto lo muestra al instante en todos sus tabs, sin esperar al próximo sync (hace falta PipeSync actualizado).
- [fixed] Los botones de estado de Flow Push actúan siempre sobre el clip donde está el playhead: antes, con otro clip seleccionado, se cambiaba el estado del shot equivocado. Para enviar varios clips a la vez, seleccionalos y dejá el playhead sobre uno de ellos; si no, un cartel te avisa y no se envía nada.

## v4.024
- [fixed] En la ventana de `Flow Pull`, `v_NKS` muestra la versión con la que quedó el clip después de actualizarlo; antes mostraba la anterior y parecía que faltaba bajar un clip que ya estaba al día.
- [fixed] `Import shot` hace lugar para todo el render de comp cuando es más largo que el plate, como en un plano realentado, y el preview te avisa que es un retime: antes el comp y el EditRef quedaban encima del shot siguiente.
- [fixed] Al importar un shot o soltar media en Projects Panel, un soft effect largo que pasa por el lugar donde entra lo nuevo se estira para cubrirlo, en vez de correrse y dejar sin efecto el principio de lo que tenía antes.
- [fixed] `Import shot` ya no pone el shot nuevo encima del anterior cuando el anterior tiene un render de comp: el anterior quedaba corrido a la derecha y sin plate ni EditRef.
- [improved] `Import shot` deja afuera el slate de los renders de comp que arrancan en el frame 1000, así el 1001 del render coincide con el 1001 del plate.
- [new] Podés arrastrar una o varias carpetas de shot desde el explorador al Edit Panel para importarlas con `Import shot`, sin tener que buscarlas en el selector.
- [improved] Los tooltips del Edit Panel son iguales a los de PipeSync: aparecen debajo del botón, apuntándolo con una flechita.
- [new] Desde la ventanita de cada shot podés cambiar la dificultad con un clic, corregir o agregar Notes y Budget Alternative, y dejar preguntas, sin salir de Nuke Studio: los cambios quedan guardados en tu computadora (nunca en la planilla) y `Export Changes` los baja a un CSV para revisarlos y pasarlos a la planilla.
- [improved] La columna Notes 2 de Shot Marks pasa a llamarse Alternative (Budget Alternative en la ventanita de cada shot), y se reconoce sola aunque en la planilla se llame «Alternativas para reducción de presupuesto».
- [new] Shot Marks lee la columna de dificultad de la planilla (Dificultad o Difficulty) y la ventanita de cada shot la muestra con un color según el nivel, de verde para lo muy fácil a rojo para lo muy difícil.
- [improved] La ventana de Shot Marks se reorganizó: a la izquierda elegís la planilla y las columnas, y a la derecha ves todas las marcas antes de escribirlas, con un filtro para ver solo lo que cambió o lo que tiene problemas. Si la planilla no tiene timecode, muestra las fotos de los shots que va a buscar.
- [improved] Los tooltips de la ventana de `Flow Pull` son iguales a los de PipeSync: aparecen debajo del control, apuntándolo con una flechita.
- [improved] En la ventana de `Flow Pull`, cada fila tiene su propia celda de descarga al lado de `v_NKS`: un clic baja el clip sin tener que seleccionar la fila; cuando el timeline tiene una versión más vieja que Flow, la versión y esa celda se pintan de violeta.
- [new] Con clic derecho sobre el nombre de un proyecto en Projects Panel podés abrir su carpeta (`Reveal in Explorer`) o guardar una copia para Nuke 16 (`Convert to Nuke 16...`), sin tener que arrastrar el archivo.
- [improved] Al guardar una copia para Nuke 16 elegís si mantiene el nombre con `_NKS16` al final (`Rename`) o si sube un número de versión (`Increment version`), y ves cómo va a quedar el nombre antes de guardar.
- [fixed] En Projects Panel, el clic derecho sobre el nombre de un proyecto ya no lo colapsa ni muestra Copy y Select All, y el menú de `Delete Timeline` ya no sale con el color del proyecto.
- [improved] Si abrís desde Projects Panel un proyecto que no tiene ningún timeline, ahora te avisa con un cartel, en vez de abrirlo sin que se vea ningún cambio.
- [improved][win] `Locate from Thumbnails` recuerda lo que revisaste en cada corte por separado: si el proyecto tiene dos armados de la misma película, revisar el nuevo no borra lo que confirmaste en el anterior.
- [improved] Shot Marks numera cada renglón del brief (1., 2., 3.…) en lugar de los guiones, y en la ventanita separa un poco cada pedido del siguiente, así la lista de cada shot se lee de un vistazo.
- [improved][win] Shot Marks guarda los thumbnails de la planilla en una carpeta junto al proyecto, así la ventanita de cada shot los muestra siempre, también si abrís el proyecto desde otra máquina.
- [fixed][win] `Locate from Thumbnails` de Shot Marks ya no deja marcas una encima de otra cuando la planilla repite la misma foto en varios shots, repite una fila o pone dos shots en lo que parecía un solo plano.
- [fixed] Al volver a correr Shot Marks con una planilla que cambió los nombres de los shots, ya no quedan las marcas rojas con el nombre viejo encima de las nuevas.
- [improved][win] En `Locate from Thumbnails`, los shots de tomas largas o de escenas muy oscuras se marcan de corte a corte y no en un solo cuadro.
- [fixed][win] `Locate from Thumbnails` recuerda lo que confirmaste aunque guardes el proyecto con otra versión; antes, al pasar por ejemplo de v04 a v05, había que revisar todo de nuevo.
- [fixed] Shot Marks elige sola la columna de nombres de shot que está completa cuando la planilla trae dos (por ejemplo `SHOT NAME` y `VFX SHOT NAME`); antes podía tomar la de nombres viejos y dejar muchos shots sin marcar o con el nombre anterior.
- [new] La ventanita de cada shot de Shot Marks muestra los comentarios que dejaron en la planilla de Google Sheets o Excel, con quién lo escribió, la fecha, la columna y las respuestas; los resueltos aparecen en gris.
- [new] Shot Marks suma las columnas `Notes` y `Notes 2` (toma solas las columnas Notas y Alternativa de la planilla): la ventanita de cada shot las muestra arriba de todo, resaltadas en dos colores, y solo cuando ese shot tiene algo escrito.
- [improved][win] Al revisar en `Locate from Thumbnails` de Shot Marks, una tira muestra todos los planos que hay entre el shot anterior y el siguiente de la planilla, con los dos vecinos en color; un click lleva el visor a ese plano. Cuando no queda nada por revisar, la ventana avisa que falta apretar `Use Timecodes` para agregar las marcas.
- [fixed][win] `Locate from Thumbnails` de Shot Marks busca cada shot entre sus vecinos de la planilla y ya no lo manda a otra parte de la película por un parecido flojo o por una imagen que se repite; en la revisión, los candidatos ofrecen también la otra opción.
- [fixed][win] `Locate from Thumbnails` de Shot Marks ya no deja las marcas corridas (o fuera del timeline) cuando Nuke Studio muestra el video con un timecode distinto del que trae el archivo.
- [fixed] En Shot Marks, los nombres de columna que en la planilla tienen un salto de línea se ven en una sola línea en los menús.

## v4.023
- [new] La ventana de `Flow Pull` suma el checkbox `Shot Info`: prendido, al hacer click en una fila se abre el Shot Info de ese shot sin sacarle el foco a la ventana del Pull; se recuerda entre sesiones. `Keep this window on top` pasa a llamarse `Keep on top`.
- [new] La ventana de `Flow Pull` tiene un botón `Download Clip`: baja la última versión del clip de la fila que seleccionaste, igual que el del panel Flow S3, sin tener que buscar el clip en el timeline.
- [improved] En el panel Review, los botones de navegación pasan a ser `Previous Mark` y `Next Mark`: el clic salta de un shot de Shot Marks al otro, y con Shift+Click navegan las anotaciones del clip, como hacían antes.
- [new] Shift+Click en `Shot Marks` abre `Find Shot Mark`, una ventanita que queda siempre arriba: escribís un nombre de shot o cualquier texto de la planilla (descripción, brief, vendor, status) y `Find` salta a esa marca; `Next` sigue con la próxima que coincide.
- [new] En el Projects Panel podés borrar un timeline con clic derecho sobre su nombre y `Delete Timeline`; pide confirmación y se deshace con Ctrl+Z.
- [improved] Al volver a correr Shot Marks sobre un timeline que ya tenía marcas, te avisa antes de reemplazarlas y las pinta según lo que cambió en la planilla: verdes las que siguen igual, amarillas las que cambiaron de descripción, brief u otro dato, naranjas los shots nuevos y rojas los que ya no están; la ventanita de cada shot muestra qué cambió y cómo era antes.
- [fixed] Shot Marks trae el brief completo cuando la planilla es un csv: los briefs de varias líneas que empezaban con comillas quedaban cortados en la primera línea.
- [fixed][win] Snapshot (con Shift+Click) y Review Pic abren FrameRev adelante y listo para anotar, en vez de dejarlo escondido detrás de Nuke Studio.
- [fixed] La ventanita de Shot Marks vuelve a cambiar sola al arrastrar el playhead en los timelines donde la planilla no trae REC TC OUT (o lo trae igual al IN): antes solo cambiaba si el playhead caía justo en el primer cuadro del shot.

## v4.022
- [fixed] En los proyectos con color management, Fix Colorspaces deja en Rec.709 los mp4 y mov de los tracks de plates y de EditRef, en vez de pasarlos a ACEScg o dejarlos como venían.
- [new] Shot Marks, en el panel Review, lee la planilla de breakdown y marca cada shot en el timeline en su timecode; con Shift+Click en Previous Annotation y Next Annotation saltás de un shot al otro y se abre una ventanita con la descripción, el brief y los datos de ese shot en la planilla, con el vendor en su color; mientras está abierta, cambia sola cuando el playhead entra en otro shot.
- [new][win] Shot Marks también funciona con planillas sin timecode que solo traen una foto por shot: `Locate from Thumbnails...` encuentra cada foto en el video del timeline, marca el plano entero y te deja revisar los dudosos paso a paso sobre el visor, al lado de la foto; al navegar las marcas, la ventanita muestra la foto de la planilla y resalta los shots omitidos o posiblemente omitidos.
- [new][win] Si además le das el EDL del armado, Shot Marks marca cada shot exactamente de corte a corte y la ventanita muestra el clip de cámara y el SRC TC de cada uno.

## v4.021
- [improved] La descarga de LGA HieroTools pasa de 435 MB a unos 35 MB: el pack ya no trae programas de terceros que ninguna herramienta usa.
- [fixed][win] Create V000, Import Shots y el transcode de EXR ya no fallan en una máquina que no tiene instalado el runtime de Visual C++ de Microsoft.

## v4.020
- [improved] Apply AMF uses the shot's .csp LUT before any other look file: when there is one, it applies only that LUT, with linear interpolation in ACEScg.
- [improved] Create NK v000 loads the shot's .csp LUT into the template's look nodes (linear, ACEScg) and turns off the CDL nodes when there is one.
- [fixed] LGA BurnIn's background panels stay lined up with their text when the sequence format differs from the clip's.
- [fixed] Adding the LGA BurnIn soft effect no longer freezes the timeline viewer; moving the playhead updates the image right away.
- [new] Hover an open project in the Projects panel to save it as the next version with one click; if a newer version already exists on disk, it asks before using the next free number.
- [new] Hover an open project in the Projects panel to upload it to Wasabi through FileManager S3; the icon shows when the upload is running, finished or failed.

## v4.01
- [fixed] Flow Pull, Push, Shot Info and the other Flow tools find shots whose name has a single description block or a description that starts with a number, instead of reporting that they aren't in PipeSync.
- [improved] When Flow Pull finds none of the timeline shots, the warning tells you whether the project is missing from PipeSync or the shot names don't match Flow, and lists the names it searched for.

## v4.00
- [improved] Flow Shot Info separates the responsible artists from Viewers who retain task access, while preserving version and assignment history.
- [new] Drop a Nuke Studio or Hiero 17 project onto the Projects panel to save a separate Nuke 16.0 copy, with an editable next-version name, a folder chooser and an explicit choice to discard incompatible annotations.
- [fixed] Switching timelines in the Projects panel keeps one Media Spreadsheet tab instead of accumulating duplicates.
- [improved] TL | Refresh and timeline switches apply the preferred Media Spreadsheet column order, widths and visibility, with rows sorted by Clip.
- [new] In projects framed for 3:2, the Projects panel now turns the 3:2 viewer mask on at half opacity every time you switch to one of their timelines.
- [improved] Download AMF downloads the look files of every selected shot at once when two or more clips are selected, instead of one shot at a time.
- [fixed] Apply AMF applies the shot's .cdl and .clf again instead of reporting that valid look files could not be loaded.
- [improved] Shot Info opens as tall as its content instead of at a fixed size, so a shot with little to show no longer opens a mostly empty window.

## v3.99
- [improved] Apply AMF now applies the shot's .cube LUT, together with the .cdl grade when there is one.
- [fixed] Apply AMF no longer deletes effects you had added to the clip: the look goes on top of them.
- [fixed] Apply AMF works with the OCIO v2 configs that ship with Nuke 17, and warns when a look file is missing or corrupt instead of leaving the clip black.
- [fixed] Compare Versions now loads the previous version in the same color space as the comp in color-managed projects, so the difference compares like with like.
- [improved] Fix Colorspaces, and the automatic fix after a Flow Pull, now also fix the other loaded versions of each clip, so switching versions keeps the right color space.
- [fixed] Fix Colorspaces no longer skips plates and comps it used to report as having no color transform available.
- [fixed] Contact Sheet connects the clips in timeline order: the first clip on the left is input 0, even when the selection includes effects.
- [fixed] Create NK v000 now trims the review range (without handles) on every movie output of the template, whatever the Write node is named.
- [improved] Create NK v000 points LUT look nodes that use a .cube file to the shot's .cube in Look_Files.

## v3.98
- [fixed] Create NK v000 no longer rejects shots whose name has no vendor code at the end.
- [improved] Create NK v000 works with a template that only has the plates the project uses: aPlate is the only one it needs, and the plate Reads can be empty with just their label.
- [improved] The Flow Pull results window remembers its Only in review and Only for me checkboxes, the same way it already remembers Keep this window on top.
- [fixed] Nuke Studio no longer prints a "Can't restore panel" message for every HieroTools panel at startup: the installer now sets this up on its own.

## v3.97
- [new] TL | Solo EditRef in the Viewer | TL panel (Alt+Shift+D) turns off every video track except EditRef and BurnIn to watch the edit on its own; press it again to turn them all back on.
- [new] The Import Shots transcode queue has a Skip Current button: a plate that hangs can be skipped, its originals go back in place and the queue moves on to the next one; failed plates show the reason when you hover over Error.
- [improved] Review Pic and Viewer | Snapshot trim only the black around the image, so zoomed or panned shots are no longer cut.
- [improved] Review Pic and the Shift+Click of Viewer | Snapshot open the picture in FrameRev to annotate it, replacing the ShareX image editor that came inside HieroTools, which is no longer included. FrameRev 0.265 or later has to be installed and opened once; otherwise a message says so.
- [new][mac] Review Pic and the Shift+Click of Viewer | Snapshot now work on macOS too, opening the picture in FrameRev to annotate it.
- [new][studio] Ctrl+Alt+Click on Rev Dir in the Flow Review panel opens the delivery slate's Submission Note with Submitting For and Media Color; it never overwrites a newer note and asks before saving an empty one.
- [new][studio] The Slate Frame button in the Flow | S3 panel saves the viewer image as the shot's slate frame for the delivery slate.
- [improved] Every status button in the Flow Review panel now has a tooltip listing its click gestures.
- [new][client] The Flow Review panel has Rev Netflix and SL Approved status buttons.
- [new] The Flow Pull results window can show only the shots in review (Only in review).
- [new][for: Reviewers][studio] the Flow Pull results window can also show only your own reviews (Only for me).
- [new] HieroTools now answers PipeSync's Show shot in NukeStudio: it opens the project if needed, switches to the sequence, marks the shot and brings NukeStudio to the front.
- [improved] Create Shot now creates the task folders in lowercase, the same as PipeSync, so a task no longer ends up with two folders that differ only in capitalization.
- [fixed] Shot Info, Push, Assign and Clear Assignees now find the shot when the clip's path has the project name in lowercase.
