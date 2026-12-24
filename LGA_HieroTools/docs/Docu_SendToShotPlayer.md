# Shot Player (Edit Panel): el timeline en Shot Player

## Para qué existe

Para revisar, mostrar o exportar un corte sin depender de Nuke Studio: el botón `Shot Player` del Edit
Panel abre en Shot Player los mismos clips, con los mismos cortes, tracks, velocidades, encuadre y color.
Desde ahí, `File > Export...` lo saca a MOV, MP4, MXF o a una secuencia, con el motor de Media Tools.

| Acción | Qué manda |
|---|---|
| Click, con 2 o más clips seleccionados | esos clips, empezando en el cuadro 1 |
| Click, con 0 o 1 clip seleccionado | la secuencia entera, con su in/out y el playhead |
| Shift+Click | sólo lo seleccionado, aunque sea un clip |

**Por qué un solo clip manda todo:** Nuke Studio selecciona solo el clip que queda bajo el playhead. Esa
selección no es un pedido, y no se la puede distinguir de una hecha a mano.

Un clip o un track deshabilitado se ve igual que en Nuke Studio: el clip no viaja y el track viaja
apagado.

## Requisitos

Shot Player instalado y abierto una vez, en una versión que publique la capacidad `open-timeline-v1`. Se
lo busca en el registro compartido de apps LGA (`LGA Shot Player.json`), igual que el resto del pack. Si
falta o es viejo, el botón lo dice. Para desarrollo, `LGA_SHOT_PLAYER_EXE` apunta a otro ejecutable.

## Qué viaja de cada clip

| En Nuke Studio | En Shot Player |
|---|---|
| Resize del clip (todos los tipos, flip, turn, sin resize) | una matriz |
| `Transform`, `Mirror` | se multiplican en la misma matriz; un `Transform` animado, una por cuadro |
| `OCIOCDLTransform`, `OCIOFileTransform`, `OCIOColorSpace` | la cadena de color del clip, en orden |
| `Grade` | un CDL, que es exactamente la misma cuenta |
| Efecto suelto en un track de arriba, sobre un hueco | se le aplica a los clips que tiene debajo |
| Velocidad, reversa y congelado | igual |
| Blend del track | prende Premult |

El look de un AMF aplicado con `Apply AMF` son `OCIOCDLTransform` y `OCIOFileTransform`: viaja como
cualquier otro.

**Lo que no se puede mandar se avisa** al abrir, clip por clip: efectos que Shot Player no conoce,
máscaras, `mix` distinto de 1, un efecto de color que no cubre el clip entero, color animado (va con un
solo valor), transiciones (van como corte) y clips sin archivo.

## Lo que costó descubrir

Medido en NKS 17.0v4 contra el visor.

- **`ti.sourceIn()` es relativo al inicio de la fuente.** El número de archivo de una secuencia es
  `clip.sourceIn() + ti.sourceIn()`. En un mp4, `clip.sourceIn()` da 1 pero la cuenta es desde 0.
- **Un `Transform` de timeline trabaja en píxeles de la SECUENCIA**, después del resize del clip. Un
  efecto puesto dentro del clip trabaja en los suyos, antes del resize. Lo que cae afuera del formato de
  la secuencia se recorta.
- **Con el resize en `disabled` el clip queda a tamaño original y centrado.** El script que exporta Hiero
  no escribe ningún nodo para eso.
- **`Grade` actúa en el working space del proyecto** (`lutSettingWorkingSpace`). Los efectos OCIO traen el
  suyo.
- **Los roles de OCIO se pasan a su nombre real** (`scene_linear` → `ACES - ACEScg`): un rol significa
  otra cosa en cada config, y el de Shot Player puede no ser el del proyecto.
- **`inTransition()` devuelve un objeto también sin transición.** Se miran las transiciones del track.
- **`sequence.inTime()` y `outTime()` tiran una excepción** si la secuencia no tiene in/out.
- **`removeSubTrackItem()` sobre un efecto linkeado borra también el clip.** El botón no toca el timeline;
  vale para cualquier prueba.
- **En un proyecto en ACEScg, el visor de NKS puede mostrar mal los looks, y Shot Player no lo copia.** El
  working space del proyecto (`compositing_linear`) y el del `Root` de Nuke (`workingSpaceLUT`) son dos
  datos distintos. NKS guarda los píxeles en el del `Root` y los nodos OCIO los leen como si estuvieran en
  el del proyecto. Si no coinciden, un CDL o un LUT se ven corridos en NKS; la imagen sin look sale bien,
  y por eso no se nota. Pasa también con Nuke Studio recién abierto y un solo proyecto. Se manda el color
  bien aplicado, y el log dice si los dos espacios difieren. Con los dos iguales, CDL, LUT, `Grade` y
  `.cdl` dan lo mismo en las dos apps.
- **Para comparar contra el visor:** `currentViewer().image()` devuelve el cuadro pedido la vez
  **anterior**, y uno recién puesto sale un 3 % más oscuro. Hay que pedir otro cuadro, esperar y recién ahí
  capturar, y desconfiar si dos capturas dan el mismo archivo.

## Referencias técnicas

| Módulo | Qué tiene |
|---|---|
| `LGA_HieroTools/LGA_NKS_Edit_Panel.py` | el botón, `send_to_shot_player()`, `TOOLTIP_SHOT_PLAYER` |
| `LGA_HieroTools/LGA_NKS_Edit_Panel_py/LGA_NKS_SendToShotPlayer.py` | todo lo demás: `main`, `send`, `choose_clips`, `build_request`, `describe_clip`, `effects_over_clip`, `spatial_matrices`, `reformat_matrix`, `color_transform`, `grade_to_cdl`, `find_shot_player`, `launch` |
| `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_MessageBox.py` | `show_warning`, el cartel de error |
| `LGA_HieroTools/LGA_NKS_Shared/LGA_NKS_FrameRev.py` | el otro lanzador que lee el registro de apps LGA |
| `LGA_HieroTools/tests/test_send_to_shot_player.py` | matrices, color, rutas, registro y armado del pedido, sin Nuke |
| `LGA_HieroTools/logs/DebugPy_LGA_NKS_SendToShotPlayer.log` | qué se mandó en la última corrida |

El formato del pedido (`open-timeline-v1`) es de Shot Player y está en su
`docs/Doc_Player_Open_Timeline.md`.
