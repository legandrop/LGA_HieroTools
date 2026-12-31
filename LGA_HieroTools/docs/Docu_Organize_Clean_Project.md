# Organize Project y Clean Project

Estas dos acciones viven en la barra lateral derecha del **Projects Panel** porque operan sobre el proyecto activo completo, no sobre una seleccion ni sobre una edicion puntual del timeline. Separarlas de Refresh, Reload Panel y Settings con un divisor permite conservar la barra compacta sin mezclar controles del panel con operaciones destructivas o estructurales del proyecto.

## Interfaz

- **Organize Project** usa un icono de carpeta con flecha de entrada. Tooltip: `Organiza los clips en bins basándose en su ruta de archivo`.
- **Clean Project** usa el icono de papelera compartido por el pack. Tooltip: `Elimina clips no usados del proyecto`.
- Ambos son botones directos de icono, de 20 x 20 px, con la misma huella y estados normal/hover que la barra existente.
- El rail completo sigue el orden `Refresh`, `Reload Panel`, `Settings`, separador, `Organize Project`, `Clean Project`.
- Los tooltips se declaran en el diccionario `TOOLTIPS` de `LGA_NKS_UIManager.py`; no quedan hardcodeados en cada widget, para facilitar la futura migracion bilingue. Se muestran con el tooltip propio del pack (`set_custom_tooltip()`), no con el nativo de Qt.

`ProjectsPanel._run_project_tool()` carga el script desde `LGA_NKS_Projects_Panel_py`, exige un `main()` invocable, registra el resultado en el log del panel y muestra un aviso si el archivo no existe o la ejecucion falla.

## Organize Project

Reorganiza clips dentro del `clipsBin()` del proyecto de la secuencia activa. Sin secuencia activa usa el único proyecto abierto; si hay varios, avisa y no toca nada (mismo criterio que Reveal NKS Project). La estructura destino se deriva del path del media:

```text
Clips
+-- F <parts[2]>
    +-- <parts[3]>
        +-- clip
```

Reglas y limites:

- Recorre recursivamente los bins existentes y omite cualquier bin llamado exactamente `Published`, junto con todo su contenido.
- Solo mueve `hiero.core.BinItem` cuyo `activeItem()` sea un `hiero.core.Clip`.
- Usa el primer `fileinfo()` y divide el path por `/`; paths con menos de cuatro partes no se organizan.
- Crea o reutiliza `F <parts[2]>/<parts[3]>`, no renombra clips ni cambia media, timeline, versiones, tags o metadata.
- Al final elimina bins vacios, salvo `Published`.
- `find_or_create_bin()` lee los hijos de cada bin de destino una sola vez por corrida. Si hay dos bins hermanos con el mismo nombre, usa el primero.
- Los clips ubicados directamente en la raiz de `clipsBin()` no entran al recorrido inicial.

La accion abre un undo `Reorganize Clips Based on Path` y deja su diagnostico en `logs/DebugPy_OrganizeProject.log`.

## Clean Project

Limpia el proyecto de la secuencia activa. Sin secuencia activa usa el único proyecto abierto; si hay varios, avisa y no borra nada (mismo criterio que Reveal NKS Project, en `get_active_project()`).

Combina dos limpiezas:

- elimina BinItems que considera sin uso en las secuencias;
- elimina versiones offline de clips que tienen multiples versiones.

Las dos van en un único undo, `Clean Project`, abierto en el proyecto que se limpia con el primer cambio (`CleanUndo`). Si no hay nada para borrar, no agrega un paso. No borra los bins que quedan vacíos.

Conserva la proteccion contra items que sean secuencias y presenta al usuario un resumen final. No elimina tags del proyecto, por eso los settings de LGA BurnIn guardados en `tagsBin()` sobreviven a esta accion.

`build_used_names()` lee una sola vez los nombres de las fuentes de todos los tracks de video y audio, y cada BinItem se busca ahí por su nombre, el de sus versiones y el de los clips de esas versiones. Una versión offline que está puesta en un timeline tampoco se borra. Si un solo clip del timeline no se puede leer, se conservan todos. Si no se pueden listar las secuencias, la limpieza se corta. El estado offline de una versión se confirma dos veces antes de borrarla.

El uso se decide comparando nombres, y el del `Clip` es el que vale: es el mismo objeto que usa el timeline. Dos clips distintos con el mismo nombre se conservan los dos. No se llama a `activeItem()` ni a `items()` sobre el BinItem de un clip del timeline, porque en uno huérfano cierran el host (`Docu_Clips_Zombie.md`).

## Referencias tecnicas

- `C:\Users\leg4-pc\.nuke\Python\Startup\LGA_HieroTools\LGA_NKS_Projects_Panel.py`: `ProjectsPanel._run_project_tool()`, `ProjectsPanel.organize_project()`, `ProjectsPanel.clean_project()`.
- `C:\Users\leg4-pc\.nuke\Python\Startup\LGA_HieroTools\LGA_NKS_Projects_Panel_py\LGA_NKS_UIManager.py`: `UIManager.setup_ui()`, `UIManager._add_project_action_button()`, `UIManager.setup_connections()`, `UIManager.eventFilter()`.
- `C:\Users\leg4-pc\.nuke\Python\Startup\LGA_HieroTools\LGA_NKS_Projects_Panel_py\LGA_NKS_OrganizeProject.py`: `OrganizeProject`, `get_active_project()`, `main()`.
- `C:\Users\leg4-pc\.nuke\Python\Startup\LGA_HieroTools\LGA_NKS_Projects_Panel_py\LGA_NKS_CleanProject.py`: `get_active_project()`, `CleanUndo`, `build_used_names()`, `is_bin_item_used_in_sequences()`, `cleanAllUnusedClips()`, `cleanOfflineVersions()`, `main()`.
- `C:\Users\leg4-pc\.nuke\Python\Startup\LGA_HieroTools\LGA_NKS_Shared\icons\trash.svg`: icono normal de Clean Project.
- `C:\Users\leg4-pc\.nuke\Python\Startup\LGA_HieroTools\LGA_NKS_Projects_Panel_py\organize_project.svg`: icono normal de Organize Project, basado en Lucide Folder Input (licencia ISC incluida en el SVG).
