# Project Downgrade: proyectos de 17 para NKS/Hiero 16.0

Existe porque un timeline con clips y efectos compartidos puede quedar inaccesible
para todo el equipo cuando se guarda desde una version nueva del host. Foundry
introdujo el formato hrox 12 en 16.1; NKS/Hiero 16.0 admite hasta el 11 y rechaza
el proyecto antes de cargarlo. El numero del formato es independiente de la version
del programa. Cambiar solamente el atributo `release` no resuelve el problema.

`LGA_NKS_Project_Downgrade.py` v1.05 crea otra copia con formato 11. Conserva
todos los bytes del proyecto salvo el valor de `hieroXML/@version`, sin
reconstruir bins, versiones, cortes, media, efectos, presets ni CDATA. El destino
por defecto de `convert_project()` y del CLI lleva `NKS16_` justo antes del número de versión
(`PROJA_SUP_NKS16_v105.hrox`; sin versión, `<nombre>_NKS16.hrox`), junto al original, para conservar tambien
la base de las rutas relativas. Si se elige otra carpeta, comprobar esas rutas.
Nunca sobrescribe el original ni un destino existente. Tampoco abre el host.

## Uso

### Desde Projects Panel

Arrastrar un único `.hrox` local sobre el panel, o elegir `Convert to Nuke 16...`
en el clic derecho sobre el nombre de un proyecto, abre `Save a Nuke 16 copy`,
el diálogo compacto de `LGA_NKS_ProjectDrop_Dialog.py` v1.04. Muestra el original,
el switch `Naming`, un nombre editable y la carpeta original con `Browse...`
para elegir otra. El switch decide el nombre que aparece en `Save as`:

- `Increment version` (default): **version up puro**. Sube la versión conservando
  prefijo y padding, y **no agrega `NKS16`** (`suggest_project_name()`):
  `PROJA_SUP_v105.hrox` pasa a `PROJA_SUP_v106.hrox`, que en el Projects Panel queda
  como la última versión. Si el nombre ya traía `NKS16`, se conserva tal cual
  (`PROJA_SUP_NKS16_v105` pasa a `PROJA_SUP_NKS16_v106`).
- `Rename`: misma versión con `NKS16` justo antes de ella (`renamed_project_name()`):
  `PROJA_SUP_v105.hrox` pasa a `PROJA_SUP_NKS16_v105.hrox`.

Increment es un version up y no un renombre: la copia para 16 es la próxima
versión del proyecto, no un archivo marcado aparte (Lega, 2026-12-17: «si estoy
haciendo un increment, no estoy haciendo un rename»).

El modo con que abre el diálogo lo fija `DEFAULT_NAMING`. El nombre de cada modo
tuvo idas y vueltas, y por eso queda escrito:

| Fecha | Default | Increment | Rename |
|---|---|---|---|
| 2026-10-12 (v1.00) | Increment (único modo) | `v106`, sin `NKS16` | — |
| 2026-11-03 (v1.01) | Rename | `v106`, sin `NKS16` | `_NKS16` al final |
| 2026-12-03 (v1.02) | Rename | `NKS16_v106` | `NKS16_v105` |
| 2026-12-17 (v1.03 / v1.04) | Increment | `v106`, sin `NKS16` | `NKS16_v105` |

Quien vuelva a cambiar algo de esto, que sume su fila con la fecha.

En Rename, `NKS16` va antes y no después de la versión para que el número siga
siendo el último bloque del nombre: así el panel y las tools que buscan la
versión al final la siguen encontrando. La posición la arma `_tagged_name()`,
que no repite el `NKS16` si el nombre ya lo trae ahí. Sin número de versión no
hay nada que subir, así que los dos modos proponen `<nombre>_NKS16.hrox` para no
repetir el nombre del original. Un nombre ocupado
exige otro nombre o carpeta; no se sobrescribe ni se elige una versión adicional
en silencio.

Inspección y escritura corren en un worker; Save se habilita sólo al reconocer
formato 12 de 16.1/17. Formato 11 informa que ya es compatible, y formatos
desconocidos o XML inválido no permiten convertir. Si hay annotations nuevas,
exige marcar `Discard annotations in the copy` antes de guardar. Cancelar no
escribe nada. Durante el guardado se deshabilitan controles y cierre.

Guardar refresca la lista de proyectos sin abrir la copia ni tocar el timeline
activo. No pasa por el importador de media. El diálogo se abre después de salir
del evento de drop, para no retener el loop nativo de Windows. Reload Panel
recarga el conversor y el diálogo. Su log es
`LGA_NKS_Projects_Panel_py/logs/DebugPy_ProjectDrop_Dialog.log`.

### CLI y API

En Windows, desde cmd, con el runtime que ya trae este pack:

```bat
"%USERPROFILE%\.nuke\Python\Startup\LGA_HieroTools\LGA_NKS_Shared\OIIO_Win\bin\python\python.exe" "%USERPROFILE%\.nuke\Python\Startup\LGA_HieroTools\LGA_NKS_Project_Downgrade.py" "T:\VFX-PROJA\PROJA_SUP_v001.hrox"
```

Tambien puede importarse desde el Script Editor de NKS/Hiero 16 o 17. Para no
bloquear la UI durante IO, ejecutar la conversion en un hilo sin acceder a Qt/Hiero:

```python
import threading
from LGA_HieroTools.LGA_NKS_Project_Downgrade import convert_project
threading.Thread(
    target=convert_project,
    args=(r"T:\VFX-PROJA\PROJA_SUP_v001.hrox",),
    daemon=True,
).start()
```

Abrir `PROJA_SUP_NKS16_v001.hrox` desde NKS/Hiero 16.0. El CLI usa el mismo
nombre que `Rename` del diálogo.
El CLI sale con codigo 1 si falla y avisa la causa. Cada corrida escribe
`logs/DebugPy_LGA_NKS_Project_Downgrade.log`; consola de debug apagada por defecto.

## Annotations y limites

Las annotations nuevas de 16.1/17 no equivalen a las annotations de 16.0. Una
sonda con texto y comentario demostro que 16 abre un XML con ellas, pero las
elimina al guardar. Por eso la conversion **se detiene por defecto si encuentra
objetos XML `Annotation`**, incluso si solo contienen un comentario.

Si se acepta perderlas en la copia, agregar `--drop-annotations` al CLI, o
`drop_annotations=True` a la funcion. El descarte elimina solamente esos nodos
por offsets de bytes; no reserializa el resto del XML. El original sigue
conservando las annotations. No hay traduccion de dibujos/comentarios a objetos
de la API antigua. Las menciones a annotations dentro de presets o CDATA no
activan el bloqueo, y las annotations antiguas como efectos no se eliminan.

Se aceptan proyectos completos de formato 12, guardados con 16.1 o 17.0.
La comprobacion en el host se hizo con 17.0v4; 16.1 se admite por compartir
el formato 12, pero no se probo en una instalacion 16.1.
Formatos anteriores, posteriores, XML incompleto y releases desconocidos se
rechazan. Esto no convierte nodos, plugins, codecs o funciones exclusivas de
17: deben existir tambien en 16. Comprobar el resultado antes de continuar
trabajando; conservar el original permite recuperar cualquier funcion nueva.

## Verificacion medida

Prueba en NKS 17.0v4 y 16.0v4, mediante dev-links con puertos separados:

- Proyecto real de formato 12: apertura directa en 16 rechazada.
- Copia con formato 11: apertura, guardado y reapertura correctos en 16.
- Inventarios identicos: 3 secuencias, 26 pistas (24 video y 2 audio), 155
  items, 15 efectos del timeline, 333 entradas de bins y 346 versiones.
- Se compararon GUIDs, nombres, archivos fuente, rangos source/timeline,
  velocidad, estados enabled, tags, enlaces, clases y knobs de efectos,
  versiones de bins y versiones activas. El JSON ordenado tuvo SHA-256
  identico antes de convertir, despues de abrir y despues de guardar/reabrir.
- El archivo del conversor tambien se abrio en 16 con el mismo inventario.
- Fixture nuevo con annotation de texto/comentario: rechazo por defecto;
  copia con descarte explicito abre en 16. Seis tests automatizados cubren
  conservacion de bytes, originales/destinos, formato invalido, annotations,
  CDATA y errores de escritura. No se comprobo cada efecto exclusivo de 17.

La sonda reutilizable es `+Building_Blocks/explore_hrox_downgrade.py`; su
inventario es de solo lectura. Las muestras de clientes y resultados completos
son privados y no se publican. El launcher local de 16 usa el puerto 54329;
17 conserva 54326. Los dev-links solo se habilitan por lanzamiento.

La integración del panel tiene 27 tests focales del conversor y Drop media/project,
7 pruebas del diálogo productivo y 8 comprobaciones del recorrido integrado con Qt
real: drop diferido, padre/señales, Browse, nombre editado, guardado con reescaneo,
cancelación, media y original intacto. Los bancos usan XML ficticio y el harness,
sin abrir el host. Se inspeccionaron los estados normal, annotations, destino
ocupado y versión desconocida contra el diseño compacto. Esto verifica la UI y
el enrutado Qt; el arrastre físico dentro del host no se repitió en esta etapa.

## Referencias técnicas

- `LGA_HieroTools/LGA_NKS_Project_Downgrade.py`
  (`from LGA_NKS_Project_Downgrade import ...`, como lo importa el diálogo):
  `convert_project()` y `inspect_project()` para la conversión y la lectura;
  `suggest_project_name()` (Increment, version up sin `NKS16`),
  `renamed_project_name()` (Rename y el destino del CLI), `_version_match()` y `_tagged_name()` para el nombre;
  `main()` para el CLI.
- `LGA_HieroTools/LGA_NKS_Projects_Panel_py/LGA_NKS_ProjectDrop_Dialog.py`
  (`from LGA_NKS_Projects_Panel_py.LGA_NKS_ProjectDrop_Dialog import ProjectConversionDialog`):
  `ProjectConversionDialog`, `_ProjectTask` (el worker de inspección y guardado),
  `NAMING_MODES`, `DEFAULT_NAMING`, `_build_naming_switch()` y `_set_naming()`.
- `LGA_HieroTools/LGA_NKS_Projects_Panel.py`: `_handle_dropped_file()` (el drop)
  y `open_project_conversion()`, que abre el diálogo.
- `LGA_HieroTools/LGA_NKS_Projects_Panel_py/LGA_NKS_ProjectItem.py`:
  `build_project_menu()` y `_show_project_menu()`, el clic derecho con
  `Convert to Nuke 16...`.
- `LGA_HieroTools/LGA_NKS_Projects_Panel_py/LGA_NKS_Projects_Panel_Smart_Reload.py`:
  recarga el diálogo con Reload Panel.
- Tests: `tests/test_project_downgrade.py` y `tests/test_projects_panel_media_drop.py`.
  La captura de los dos modos sale de
  `+Building_Blocks/UI_Capture/fixtures/h10c_projects_panel_context_menus.py`.

## Fuentes

- [Foundry: Saving and Loading Projects](https://learn.foundry.com/nuke/content/timeline_environment/conforming/saving_loading.html), incompatibilidad de 16.1/17 con 16.0.
- [Foundry: Nuke 17.0v1 Release Notes](https://learn.foundry.com/nuke/17.0/content/release_notes/17.0/nuke_17.0v1_releasenotes.html), nuevas annotations y cambio de API.
- `hiero/core/hrox_convert.py` instalado con el host: version de formato
  independiente del release. Su conversor antiguo no hace este downgrade.
