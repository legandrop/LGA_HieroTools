"""
____________________________________________________________________

  LGA_NKS_Flow_Pull v4.08 | Lega

  Compara los estados de las task Comp de los shots del timeline de Hiero
  con los estados registrados en un archivo JSON basado en Flow PT
  Tambien aplica tags con los colores de los estados en xyplorer

  v4.08: El click en una fila selecciona una sola vez, no activa NKS si despues el foco
         vuelve al Pull, y con varios clicks seguidos siempre queda el ultimo. En la
         fila de otro timeline el playhead queda en el shot, no en el cuadro guardado.
  v4.07: Sin un timeline de un proyecto abierto avisa y no escribe nada. El undo lo
         abre FPT_Hiero() cuando ya sabe que hay datos para aplicar.
  v4.06: FPT_Hiero() avisa en que etapa esta (stage), y los resultados se muestran
         aparte (show_results), con los cambios ya aplicados.
  v4.05: Cada linea del log se escribe directo al archivo, sin cola ni hilo: cuesta
         menos y no se pierde ninguna si Nuke se cierra de golpe.
  v4.04: El contexto se mira una vez por etapa (fixed_context), no en cada nombre
         que se parsea.
  v4.03: Si al terminar el cambio de timeline ya se paso a otro, no toca la
         seleccion, el In/Out ni el playhead.
  v4.02: Un click en una fila durante un cambio de timeline se ignora.
  v4.01: No repite carpetas en sys.path en cada click.
  v4.00: Cada shot se lee de la base una sola vez por Pull, aunque tenga varios
         clips. Se va una variable sin uso que tomaba projects()[0].
  v3.99: enable_or_disable_clips() le pregunta el track al clip, en vez de buscarlo
         en todos los tracks, y solo escribe los clips que cambian.
  v3.98: live_top_level_widgets() en vez de topLevelWidgets() (LGA_QtAdapter
         v1.02).
  v3.97: Encuentra las versiones con y sin vendor en el nombre del render
         (LGA_NKS_VersionScan).
  v3.96: Cada shot se compara con la base de la app de su proyecto (TimelineData).
         Los que no se pudieron leer o no estan en la base se dicen en la ventana.
  v3.95: La ventana de resultados y los carteles dicen de cuando son los datos si
         la base local no se pudo poner al dia (set_data_note).
  v3.94: En client el Pull corre con la app que tiene el proyecto del
         timeline (LGA_NKS_ProjectBackend); si no se sabe, avisa. Los avisos
         nombran la app de donde salen los datos.
  v3.93: En ShotSync, el login de quien esta sentado sale de
         get_session_snapshot(): el Pull ya no espera al CLI de ShotSync
         (~0,9 s con la interfaz frenada) cuando su cache de 30 s vencio.
         Los hilos del historial de Pulls salen de python_thread_count():
         la cuenta anterior subia sola con hilos ajenos ya terminados.
  v3.92: Click en una fila con la pestaña del timeline cerrada: se reabre antes
         de poner In/Out. activeSequence() sigue devolviendo la secuencia vieja
         y poner In/Out asi cierra NKS.
  v3.91: Pre-chequeo en disco antes de VersionScanner().doScan() (con cache
         por carpeta base): si en disco no hay version mayor a la maxima del
         binItem (o el clip esta offline), salta doScan(). Ademas GUI_Table y
         StatusFilterPopup llevan WA_DeleteOnClose, closeEvent limpia
         row_navigation_data y referencias Hiero, y FPT_Hiero cierra ventanas
         previas de Pull antes de abrir la nueva.
  v3.90: El QueueListener del log de la corrida anterior se detiene y se
         cierra su FileHandler: se guarda en el logger (global del
         proceso), porque el Flow Panel recarga este archivo como modulo
         nuevo en cada Pull y el global quedaba en None. Antes cada Pull
         dejaba un hilo y un archivo abiertos.

  v3.89: Click en una fila de la tabla: si el timeline de destino ya es el
         activo, no se llama al switch del Projects Panel ni a
         processEvents(). Un click llegaba a trabar NKS 2 s (medido
         2026-12-17: dos trabas del BurnIn coinciden con esos clicks).

  v3.88: Historial de Pulls: cada Pull agrega UNA linea de resumen a
         logs/debugPy_FlowPull_History.log, que no se pisa (rota a .1 al
         pasar 512 KB): modo, duracion, clips, doScan y setActiveVersion
         con su tiempo, markers de keyshot, handles e hilos. El log de
         siempre se pisa en cada corrida y de una sesion solo quedaba el
         ultimo Pull.

  v3.87: El log anota los handles del proceso y los hilos de Python al
         empezar y al terminar el Pull ([Handles]), para rastrear la fuga
         de handles de NKS (docs/Docu_Fuga_Handles.md).

  v3.86: El tag rojo "Version Mismatch" ya no se borra y se vuelve a poner
         en cada Pull: se deja si ya esta igual (misma version de Flow y
         assignee) y solo se cambia o se saca si hace falta. Borrar y agregar
         tags costaba ~12 ms por clip atrasado (~1,3 s de los 3,1 s
         congelados en un timeline de 180 shots). setActiveVersion se saltea
         si el escaneo no encontro una version mas alta que la activa.
         Warning amarillo a la izquierda de la celda New Status en los shots
         con ese tag (version de Flow sin bajar al timeline).
  v3.85: NKS quedaba congelado ~11 s al apretar Pull en un timeline de 180
         shots. Los tags de XYplorer (~5 s) se mandaban shot por shot y, en
         NKS 16, el Pull esperaba cada hilo con join(), buscando la ventana de
         XYplorer y releyendo su configuracion en cada shot. Ahora se anotan
         durante el Pull y salen todos juntos al final, en un solo hilo que no
         se espera. Los markers de keyshot pasan a incrementales
         (LGA_NKS_KeyshotMarkers v1.02): ~1,5 s menos.
  v3.84: La tabla lista TODOS los shots procesados, no solo los que
         cambiaron: el filtro de estados no podia mostrar, por ejemplo, los
         Review Dir que ya estaban en Review Dir. Las filas sin cambios llevan
         Previous igual a New y no tocan el timeline (ni changes_made ni Fix
         Colorspaces). La ventana se abre aunque no haya cambios; el cartel
         "No Changes" queda solo para cuando no hay ninguna fila. Se saca el
         resizeColumnsToContents por fila (cuadratico con todo el timeline).
  v3.83: El icono de filtro pasa a ir ultimo, a la derecha de Shot Info y
         Keep on top. La ventana se abre contra el borde derecho de la
         pantalla de NKS, centrada en alto (el Shot Info va a la izquierda):
         el viewer del centro queda libre. Antes se abria centrada.
         Rombo rojo de keyshot (el de PipeSync) a la derecha de la celda New
         Status en los shots keyshot, leidos de pipesync_stats.db con la misma
         consulta que los markers rojos; la columna suma aire a los dos lados
         para que el texto centrado no se encime con el rombo.
  v3.82: Los checkboxes "Only in review" y "Only for me" del header pasan a un
         icono de filtro (el de PipeSync) que abre un popup copiado del filtro
         de Tasks de PipeSync: los estados del contexto (studio o client) con
         su color, separados por grupo y con cuantas filas del Pull hay en
         cada uno; Shift+click deja un estado solo; nada se aplica hasta
         Apply. Arriba quedan los dos atajos: Only in review deja solo los
         reviews por persona y Only for me solo el propio; son excluyentes y
         cada uno se tilda solo si la lista es exactamente la suya. El filtro
         se guarda por contexto en FlowPull.ini (status_filter_<modo>); quien
         no tiene uno arranca con lo que tenian los checkboxes viejos. Antes
         "Only in review" buscaba la palabra "review" en el nombre y dejaba
         pasar Review Hold, Review Dir y Review Prod.

  v3.81: Al terminar, en cada Pull, reconstruye los markers rojos de keyshot
         del timeline entero (LGA_NKS_KeyshotMarkers): borra los rojos y pone
         uno por shot keyshot de PipeSync en el centro de su clip de task.
         Recarga LGA_NKS_KeyshotMarkers en cada Pull: el panel recarga solo
         este modulo y un cambio en el otro no entraba sin reiniciar NKS.
  v3.80: El reemplazo de CG acepta cualquier carpeta `<n>_publish` (no
         solo `4_publish`), con la convencion de carpetas del 2026-12-02.
  v3.79: El Shot Info de la fila ya no recibe keep_on_top: lo decide el
         checkbox Keep on top de la propia ventana del Shot Info.
  v3.78: El tag de XYplorer solo se manda si ese label esta definido en el
         XYplorer abierto (se lee la cabecera de su tag.dat). Sin los labels
         instalados, XYplorer abria un cartel "Label X is not defined." por
         cada shot del Pull.

  v3.77: Al terminar, ademas del Fix Colorspaces managed, pasa los MXF del
         timeline a Video Range y Rec.709 (managed o no): cada bump de version
         trae un Clip nuevo en Full Range.
  v3.76: v_NKS muestra la version con la que queda el clip despues del Pull.
         La fila se agregaba antes del escaneo de versiones, con la version
         vieja: un clip que ya habia subido a la ultima en disco quedaba en
         violeta con la descarga como si faltara bajarlo. Ahora la fila se
         agrega despues del escaneo (o del reemplazo de CG).

  v3.75: El boton "Download Clip" del header pasa a ser una celda-boton por
         fila, en una columna propia despues de v_NKS: la celda entera es el
         boton (el hover la ilumina completa) y baja la ultima version del
         clip de ESA fila sin tener que seleccionarla. Se saca la columna
         v_Status; v_SG pasa a llamarse v_Flow y va antes que v_NKS. Cuando
         v_NKS es menor que v_Flow, la celda de v_NKS y la de descarga van en
         el violeta de accion (antes se pintaba v_SG de vino); al dia, la
         celda queda neutra y sigue bajando la ultima.
  v3.74: Checkbox "Shot Info", primero de los cuatro del header, apagado
         por default y persistido en FlowPull.ini: prendido, el click en
         una fila abre el Shot Info de esa fila. Reemplaza a la lista
         REVIEWERS_WITH_AUTO_SHOT_INFO, que ademas lo limitaba a las filas
         del review propio. El Shot Info se abre sin activarse y el Pull
         recupera el foco. "Keep this window on top" pasa a "Keep on
         top" para que el header entre.
  v3.73: Boton "Download Clip" en el header, a la izquierda de los filtros:
         baja de Wasabi la ultima version del clip de la fila seleccionada,
         lo mismo que el click en Download Clip del panel Flow S3 pero sin
         tener que seleccionar el clip en el timeline. Reusa
         LGA_NKS_FileManagerS3_DownloadClip pasandole el clip. Deshabilitado
         mientras no haya una fila visible seleccionada.

  v3.72: El cartel de shots no encontrados distingue el motivo: si el proyecto
         no esta en la DB pide sincronizar PipeSync; si esta, avisa que los
         nombres no coinciden con Flow y lista los que se buscaron. Antes
         siempre culpaba a la sincronizacion, aun cuando la DB estaba completa
         y el problema era el parseo del nombre.

  v3.71: "Only in review" y "Only for me" persisten igual que "Keep this
         window on top": los tres se guardan en FlowPull.ini al tocarlos y la
         ventana abre como quedo. Antes los dos filtros volvian a su default
         en cada Pull. Si el usuario no es reviewer, "Only for me" se muestra
         apagado sin pisar lo guardado.
  v3.70: Checkbox "Only for me" entre "Only in review" y "Keep this window
         on top", apagado al abrir: deja solo las filas cuyo New Status es el
         review del usuario, comparando el codigo de Flow de la fila.
         Si los filtros no dejan filas, un mensaje reemplaza a la tabla y dice
         que destildar para ver el resto.
         El usuario pasa a leerse como en el ViewerTL (get_normal_login, perfil
         PipeSync normal) y no del contexto activo: en modo client ese perfil
         es el de la editora y el Pull no reconocia los reviews propios, ni
         para este filtro ni para el Shot Info automatico.
         Una tabla de UNA fila quedaba con aire abajo: Qt le daba el
         minimumSizeHint del scroll area. Ahora lleva minimo explicito.
  v3.69: La ventana toma la fuente del pack (apply_ui_font) y la hoja
         Style.FORM. El titulo deja de pedir font-size y font-weight a mano:
         usa la regla lgaTitle del modulo de estilo.
  v3.68: Checkbox "Only in review" en el header de la ventana de resultados,
         a la izquierda de "Keep this window on top", prendido al abrir (no
         persiste). Oculta las filas cuyo New Status no dice "review" (Review
         Lega, Review Hold, Pending Review...). Es solo vista: el Pull colorea
         y actualiza todo igual. Las filas se ocultan con setRowHidden, sin
         sacarlas, asi los indices de navegacion y del Push no cambian. Una
         fila que un Push saca de review queda visible hasta volver a tocar
         el checkbox, para que no desaparezca debajo del cursor.

  v3.67: Click en una fila cuyo estado es el review del usuario actual abre,
         ademas de navegar, el Shot Info de ese shot y task, arriba de la
         ventana del Pull (topmost si el Pull lo es). Solo para los reviewers
         de REVIEWERS_WITH_AUTO_SHOT_INFO (LGA_NKS_ShotInfoOnReview), hoy
         Lega. Cada fila guarda su codigo de estado y un Push lo actualiza,
         asi una fila que dejo de estar en review ya no lo abre.

  v3.66: La fila seleccionada de la tabla de resultados perdia todos los
         colores: fondo gris y texto negro. Con hoja de estilo en la tabla Qt
         ignora la paleta que tocaba el ColorMixDelegate y mandaba la regla
         item:selected. Ahora el delegate pinta la seleccion a mano: el fondo
         de cada celda y su texto claro suben de brillo sobre el original.

  v3.65: Los clips de CG se REEMPLAZAN en vez de subir de version. El
         escaneo de versiones de Hiero busca por patron de nombre
         (`_cg_v001`, `_cg_v002`...) y las entregas de CG se llaman por
         disciplina (`_lighting_v011`), asi que nunca encontraba nada: el
         v000 que crea Create v000 se quedaba para siempre. Ahora se
         resuelve la ultima version por fecha en la DB, se busca su
         carpeta en el 4_publish de la task y, SOLO si existe y tiene
         frames, se reemplaza la media del clip. Si algo no se puede
         resolver no se toca nada: dejar el v000 es mejor que dejar el
         clip apuntando a la nada.
         El DISPARADOR de CG tampoco es el numero, por lo mismo: es que la
         ultima entrega sea una carpeta distinta de la que el clip apunta
         hoy. Con el gate por numero, un animation_v005 subido despues de
         un lighting_v011 no se aplicaba nunca. El destino se resuelve una
         sola vez (resolver_destino_cg) y se reusa.
         El primer frame se elige por PRIORIDAD DE EXTENSION y no por orden
         alfabetico: una carpeta de entrega suele traer un thumb al lado de
         la secuencia, y un `preview_thumb.jpg` le ganaba a un
         `shot_0001.exr`. La comparacion de idempotencia va en minusculas,
         porque en Windows el filesystem no distingue mayusculas y el clip
         volvia a reemplazarse en cada Pull.
  v3.64: La ultima version de la task CG se decide por FECHA de subida y no
         por numero. CG es una sola task que junta entregas de varias
         disciplinas y cada una lleva su propio contador, asi que un
         `lighting_v004` puede ser mas nuevo que un `animation_v013`. El
         criterio vive en LGA_NKS_CG_Versions, compartido con Import Shots.
         Comp, roto y cleanup no cambian: siguen por numero. De paso, el
         aviso de CG sin clip en el timeline pasa de una linea por
         disciplina a una por SHOT: la task es una sola y su ultima version
         tambien.
  v3.63: El fallback de imports dejaba TASK_EXR_TRACKS con solo comp, asi
         que si no se encontraba LGA_NKS_Shared el Pull descartaba en
         silencio los clips de roto, cleanup y cg. La lista va completa.
  v3.62: Al terminar el Pull, y solo si cambio algo, corre Fix Colorspaces si
         el proyecto esta color managed (`fix_colorspaces_si_proyecto_managed`).
         El Pull cambia clips a su version mas alta, y en Hiero cada Version es
         otro Clip con su propio color transform, asi que sin esto cada bump
         deshacia la correccion. Reusa `run_if_color_managed()` del Edit Panel,
         con import diferido y a prueba de fallos: si algo se rompe, el Pull
         sigue igual. No abre grupo de undo propio: ya corre dentro del que abre
         el Flow Rev Panel, y anidarlos rompe el Ctrl+Z.
  v3.61: "Keep this window on top" lleva lgaLabeled: sin la propiedad la
         hoja del pack deja el texto pegado al cuadrito (spacing 0).
  v3.60: La ventana de resultados (GUI_Table) migra al modulo de estilo
         LGA_UI_Style_HieroTools: fondo Style.WINDOW, titulo con tokens
         (INFO / PATH_SEPARATOR / ENTITY) y marco/header/scrollbars de la
         tabla con tokens. Los colores de FILA por estado son data y no se
         tocan; por eso NO se aplica Style.TABLE y se conserva la regla
         item:selected transparente que deja pintar al ColorMixDelegate.
  v3.59: Los carteles de aviso pasan al helper LGA_NKS_MessageBox con el
         estilo del pack.
  v3.58: Soporte de la task CG (contexto client). Los clips del track _cg_ se
         procesan aunque el filename no tenga token de task conocido (ahi el
         filename lleva la disciplina); los demas tracks conservan el filtro
         historico por filename. La version mas
         alta de CG se compara por stream (version_code de la DB), y al final
         se avisa con un dialogo si la DB tiene streams de CG sin clip en
         ningun track _cg_ del timeline.
  v3.57: El lookup prioriza la carpeta de shot de la ruta, validada contra los
         vendor codes de PipeSync, y compara project_name sin distinguir case.
         Asi los sufijos de publish no se buscan como parte del shot.
  v3.56: task_status_dict, los nombres visibles y los colores de review pasan a
         LGA_NKS_Flow_Status_Config. El catalogo NO se filtra por contexto: la DB
         puede tener codigos del otro sitio y filtrarlos los haria desaparecer.

  v3.55: Registra las ventanas abiertas del Pull y permite que un Push exitoso
         actualice la fila existente moviendo New Status a Previous Status y
         escribiendo el nuevo estado pusheado en New Status.
  v3.54: Si hay ventana Task / Track Mismatch, difiere la ventana de resultados
         del Pull hasta que el usuario cierre la advertencia.
  v3.53: Muestra rev_su como "Review Sebas" en la tabla del Pull, manteniendo
         el codigo Flow y el tag interno Rev_Sup.
  v3.52: Normaliza comparaciones de colores hex a minusculas. Evita que Pull
         marque como cambio un clip que ya tenia el mismo color con distinta
         capitalizacion (#7f4b69 vs #7F4B69), como Rev Juano.
  v3.51: Mueve el checkbox "Keep this window on top" al header, en la misma linea
         que el titulo ProjectName / SeqNumber y alineado a la derecha.
  v3.50: La tabla de resultados incluye tambien las tasks que ya estaban en review
         para el usuario actual, aunque no hayan cambiado ni tengan mismatch de version.
         Usa el mismo mapeo de usuario que ViewerTL: Sebas -> rev_su, Lega -> revleg,
         Juano -> revjua, Javi -> revjav, y suma Charly -> revcha.
  v3.49: Al hacer click en una fila de resultados, el In/Out se toma primero del clip
         correspondiente en el track EditRef usando la misma logica de ViewerTL
         Prev/Next Rev. Si no hay match en EditRef, usa el clip de la fila como fallback.
  v3.48: La ventana de resultados suma un titulo arriba a la izquierda (ProjectName /
         SeqNumber, con los mismos colores que el header de Import Shot) y un checkbox
         "Keep this window on top" abajo (arranca prendido por defecto y persiste en
         %APPDATA%/LGA/HieroTools/FlowPull.ini). El "always on top" se togglea con Win32
         SetWindowPos (HWND_TOPMOST/HWND_NOTOPMOST) en vez de setWindowFlags: este ultimo
         destruye y recrea la ventana nativa, y ESE recreate es el parpadeo (ademas
         minimizaba). SetWindowPos solo cambia el z-order, sin recrear -> cero parpadeo.
         GUI_Table pasa a QDialog. El recalculo de tamano contempla titulo, checkbox y
         gaps/margenes.
  v3.47: Fix del calculo del alto de la ventana de resultados del Pull. El alto se
         sobreestimaba (sumaba +4 px por fila) y siempre sobraba espacio vacio abajo.
         Ahora el alto = header + suma real de filas + frame + margenes del layout.
         Se agregaron logs "[WindowSize]" al debugPy_FlowPull.log para diagnosticar.
  v3.46: El Pull distingue "DB vacia/sin sincronizar" de "no hay cambios". Si la DB de
         PipeSync no tiene proyectos (tipico en modo client sin Flow sincronizado) avisa
         claramente con un warning en vez de mostrar "No changes detected". Tambien, si
         ningun shot del timeline aparece en la DB, avisa que puede no estar sincronizada.
         Nuevo ShotGridManager.count_projects() y contadores shots_found_in_db/shots_not_found.
  v3.45: La tabla de resultados del Pull navega primero al proyecto/secuencia
         correctos usando switch_to_sequence_hybrid del Projects Panel. Esto
         evita abrir o seleccionar clips en timelines homonimos de otros proyectos.
  v3.44: Extracción de project_name desde el segmento de ruta "VFX-NOMBRE"
         en lugar del prefijo del filename. Fallback al método anterior si
         no se encuentra el patrón. Ver docs/Docu_ProjectName_Extraction.md.
  v3.43: Normalización de alias de task: "compo" se trata como "comp".
         El filtro de filename ahora acepta _compo_ (y cualquier alias definido
         en TASK_NAME_ALIASES). extract_task_name ya normaliza internamente, así
         que la búsqueda en SG y el check de mismatch también quedan corregidos.
         enable_or_disable_clips incluye los aliases en su regex de versión.
  v3.42: Fix crash al procesar clips offline sin versiones escaneadas. Cuando doScan no encontraba versiones nuevas devolvía un bin item sin número de versión en el nombre, y el split("_v")[-1] + int() reventaba con ValueError cortando el pull completo. Reemplazado por extract_version_number() que ya maneja ese caso devolviendo 0.
  v3.41: Filtro de filename ya no exige "_comp_". Acepta cualquier task de TASK_EXR_TRACKS (comp, roto, cleanup). Antes los clips de roto/cleanup entraban al loop y eran descartados con continue, así que el shift+click sobre clips de roto no detectaba cambios.
  v3.40: Tabla de cambios incluye columna "Task" (al lado del Shot) con la task detectada del filename del clip. Permite distinguir de qué task son la versión y el status reportados.
  v3.39: Comparación de versión SG vs NKS por task. find_highest_version_for_task recorre solo las versiones de la task del clip y devuelve el string como _{task}_v{n}. Antes mezclaba todas las tasks del shot y rotulaba como _comp_, generando falsos Version Mismatch (ej: comp v9 en NKS comparado contra roto v33 en SG).
  v3.38: Muestra ventana al final del pull listando clips cuya task en el filename no coincide con el nombre del track. Solo avisa, no bloquea ni modifica el procesamiento.
  v3.37: Fix crash en pull batch cuando un clip entra en Version Mismatch y la task no tiene assignee.
  v3.36: Soporte multi-task: itera sobre TASK_EXR_TRACKS (comp + roto) en lugar de solo TRACK_comp_EXR
  v3.35: Eliminar spameo en consola con LGA_DEBUG_CONSOLE=0
  v3.34: Simplificación - doScan funciona correctamente en todas las versiones de Hiero, eliminada lógica condicional innecesaria
  v3.32: Debug_print ahora tambien escribe en un archivo de log para debug.
         Arreglos para Hiero 16 (PySide6): omitir doScan problemático, reconexión automática de clips offline y reintento de cambio de color.
  v3.31: Se permite cambiar la versión de un clip offline incluso si no hay media presente.
  v3.30: Centralización del nombre del track usando TRACK_comp_EXR del módulo LGA_NKS_GetClip
  v3.29: Soporta versiones de 2 y 3 dígitos
  v3.28: Actualizado para ser compatible con ambos sistemas de nomenclatura:
         - PROYECTO_SEQ_SHOT_DESC1_DESC2 (5 bloques con descripción)
         - PROYECTO_SEQ_SHOT (3 bloques simplificado)
____________________________________________________________________

"""

import json
import hiero.core
import hiero.ui
import os
import re
import sys
import time
import configparser
import builtins
import nuke
import logging  # Agregar esta importación
# El criterio de "ultima version" de la task CG vive en un modulo compartido,
# para que el Pull e Import Shots no tengan dos implementaciones distintas.
try:
    from LGA_NKS_CG_Versions import orden_por_subida as _cg_orden_por_subida

    _CG_POR_FECHA = True
except ImportError:
    try:
        from LGA_NKS_Shared.LGA_NKS_CG_Versions import (
            orden_por_subida as _cg_orden_por_subida,
        )

        _CG_POR_FECHA = True
    except ImportError:
        # Sin el modulo compartido no hay fecha, y ordenar CG por numero SIN
        # filtrar por disciplina seria peor que el codigo que este cambio
        # reemplaza: volveria a comparar un lighting contra el numero de un
        # animation, que es el falso mismatch que arreglo la v3.58. El flag
        # hace que se conserve ese filtro por disciplina como respaldo.
        _CG_POR_FECHA = False
        _cg_orden_por_subida = None

from pathlib import Path

shared_dir = Path(__file__).parent.parent / "LGA_NKS_Shared"
if str(shared_dir) not in sys.path:
    sys.path.insert(0, str(shared_dir))

# Importar utilidades de naming desde shareds de dominio Flow
flow_shared_dir = shared_dir
from LGA_NKS_Flow_NamingUtils import (
    extract_shot_code,
    extract_project_name,
    extract_project_name_from_path,
    extract_shot_code_from_path,
    extract_task_name,
    clean_base_name,
    TASK_NAME_ALIASES,
    normalize_task_name,
)

# Importar utilidades para obtener clips
utils_path = Path(__file__).parent.parent / "LGA_NKS_Shared"
if utils_path.exists():
    if str(utils_path) not in sys.path:
        sys.path.insert(0, str(utils_path))
    from LGA_NKS_Shared.LGA_NKS_GetClip import (
        TRACK_comp_EXR,
        TRACK_cg_EXR,
        TASK_EXR_TRACKS,
        CG_TASK_NAME,
    )
else:
    # Fallback si no se encuentra el módulo. Este camino se toma cuando NO
    # existe la carpeta LGA_NKS_Shared, asi que tampoco se puede leer la
    # lista de LGA_NKS_TaskScope y hay que repetirla a mano.
    # TASK_EXR_TRACKS va COMPLETA: dejarla con solo comp descartaba en
    # silencio los clips de roto, cleanup y cg, que es peor que no arrancar.
    TRACK_comp_EXR = "_comp_"
    TRACK_cg_EXR = "_cg_"
    TASK_EXR_TRACKS = [TRACK_comp_EXR, "_roto_", "_cleanup_", TRACK_cg_EXR]
    CG_TASK_NAME = "cg"

tools_root = Path(__file__).parent.parent
if str(tools_root) not in sys.path:
    sys.path.insert(0, str(tools_root))

projects_panel_path = tools_root / "LGA_NKS_Projects_Panel_py"
if projects_panel_path.exists() and str(projects_panel_path) not in sys.path:
    sys.path.insert(0, str(projects_panel_path))

try:
    from LGA_Projects_Panel_SwitchSequence import (
        cancel_view_retry,
        switch_to_sequence_hybrid as switch_to_sequence,
    )
except ImportError:
    switch_to_sequence = cancel_view_retry = None

try:
    from LGA_NKS_ViewerTL_Panel_py.LGA_NKS_PrevNext_Rev import (
        find_editref_clip_at_position,
    )
except ImportError:
    find_editref_clip_at_position = None

try:
    from LGA_NKS_Shared.LGA_NKS_ShotInfoOnReview import (
        open_shot_info as open_shot_info_on_review,
    )
except ImportError:
    open_shot_info_on_review = None


def _normalize_flow_login(login):
    if not login:
        return None

    user = str(login).split("@")[0].strip().lower()
    if not user:
        return None

    aliases = {
        "sebasromano_post": "sebas",
        "sebas_romano": "sebas",
        "sebasromano": "sebas",
        "juanolivares": "juano",
        "juano_olivares": "juano",
        "javi_bravo": "javi",
        "javibravo": "javi",
        "lega_pugliese": "lega",
        "legapugliese": "lega",
        "charly_villafane": "charly",
        "charlyvillafane": "charly",
    }
    return aliases.get(user, user)


def _current_flow_user():
    """(login, clave normalizada) del reviewer local, o (None, None).

    Mismo origen que los botones Prev/Next Rev del ViewerTL: el login del perfil
    PipeSync NORMAL (get_normal_login), no el del contexto activo. En modo client
    el perfil activo es el de la editora, y con ese login el Pull no reconocia
    los reviews de quien esta sentado en la maquina. Si el perfil normal no se
    puede leer, cae al login del contexto activo como antes.
    """
    login = None
    try:
        from LGA_NKS_Shared.LGA_NKS_ContextProfile import is_shotsync_backend

        if is_shotsync_backend():
            from LGA_NKS_Shared.LGA_NKS_ShotSyncCli import get_session_snapshot

            # Lo ultimo que se supo de la sesion: no espera al CLI.
            info = get_session_snapshot(context=get_context_mode())
            login = (info.email or info.login or "").strip() or None
    except Exception as e:
        debug_print(f"No se pudo leer el login de ShotSync: {e}")
    if not login:
        try:
            from LGA_NKS_Shared.LGA_NKS_ContextSwitch import get_normal_login

            login = get_normal_login()
        except Exception as e:
            debug_print(f"No se pudo leer el login del perfil normal: {e}")
    if not login:
        try:
            from LGA_NKS_Shared.SecureConfig_Reader import get_flow_credentials

            _url, login, _password = get_flow_credentials()
        except Exception as e:
            debug_print(f"No se pudo obtener usuario actual para filas de review: {e}")
            return None, None
    return login, _normalize_flow_login(login)


def _current_user_review_status_codes(login=None, user=None):
    """Devuelve los codigos Flow de review que corresponden al usuario actual."""
    if user is None:
        login, user = _current_flow_user()
    if not user:
        return set()
    user_to_status = {
        "lega": {"revleg"},
        "sebas": {"rev_su"},
        "juano": {"revjua"},
        "javi": {"revjav"},
        "charly": {"revcha", "review_charly"},
    }
    statuses = user_to_status.get(user, set())
    debug_print(
        f"Usuario actual para filas de review: login='{login}' "
        f"normalizado='{user}' statuses={sorted(statuses)}"
    )
    return statuses


def track_for_task_from_registered_tracks(task_name):
    """Devuelve el track EXR registrado para una task sin hardcodear nombres."""
    if not task_name:
        return None

    normalized_task = normalize_task_name(str(task_name).strip().strip("_").lower())
    for track_name in TASK_EXR_TRACKS:
        track_task = str(track_name).strip("_").lower()
        if normalize_task_name(track_task) == normalized_task:
            return track_name
    return None


def _safe_clip_file_path(clip):
    try:
        fileinfos = clip.source().mediaSource().fileinfos()
        if fileinfos:
            return fileinfos[0].filename()
    except Exception:
        pass
    return None


def _clip_matches_navigation_data(clip, nav_data):
    try:
        file_path = _safe_clip_file_path(clip)
        if file_path and nav_data.get("file_path"):
            if os.path.normcase(os.path.normpath(file_path)) == os.path.normcase(
                os.path.normpath(nav_data["file_path"])
            ):
                return True

        clip_base = ""
        if file_path:
            clip_base = clean_base_name(os.path.basename(file_path))
        elif hasattr(clip, "name"):
            clip_base = clean_base_name(clip.name())

        shot_code = nav_data.get("shot_code")
        task_name = nav_data.get("task_name")
        if shot_code and task_name:
            clip_shot = extract_shot_code(clip_base)
            clip_task = extract_task_name(clip_base)
            if clip_task:
                clip_task = normalize_task_name(clip_task)
            if clip_shot == shot_code and clip_task == normalize_task_name(task_name):
                return True

        if (
            nav_data.get("timeline_in") is not None
            and nav_data.get("timeline_out") is not None
        ):
            return (
                clip.timelineIn() == nav_data["timeline_in"]
                and clip.timelineOut() == nav_data["timeline_out"]
            )
    except Exception as e:
        debug_print(f"Error comparando clip para navegacion: {e}")
    return False


def _find_clip_for_navigation(nav_data):
    seq = nav_data.get("sequence") or hiero.ui.activeSequence()
    if not seq:
        debug_print("No hay secuencia disponible para navegar desde la tabla.")
        return None, None

    target_track_name = nav_data.get("track_name") or track_for_task_from_registered_tracks(
        nav_data.get("task_name")
    )
    tracks = []
    for track in seq.videoTracks():
        if target_track_name:
            if track.name() == target_track_name:
                tracks.append(track)
        elif track.name() in TASK_EXR_TRACKS:
            tracks.append(track)

    # El contexto se mira una vez, no en cada nombre que se parsea.
    with fixed_context():
        for track in tracks:
            for item in track.items():
                if isinstance(item, hiero.core.EffectTrackItem):
                    continue
                if _clip_matches_navigation_data(item, nav_data):
                    return item, seq

    clip = nav_data.get("clip")
    if clip:
        return clip, seq

    return None, seq


def _get_project_from_sequence(seq):
    try:
        return seq.project()
    except Exception:
        return None


def _ensure_pull_result_sequence_active(nav_data):
    seq = nav_data.get("sequence")
    if not seq:
        return True

    if switch_to_sequence is None:
        debug_print("Projects Panel switch no disponible; se cancela la navegacion.")
        return False

    target_project = nav_data.get("project") or _get_project_from_sequence(seq)
    try:
        target_project_name = target_project.name() if target_project else None
    except Exception:
        target_project_name = None

    # Ya es la activa: sin switch ni processEvents. El switch respondia "Ya
    # activa" en 0,15 s, pero el processEvents de abajo vaciaba trabajo
    # pendiente de NKS y un click en una fila llegaba a trabar 2 s.
    try:
        active = hiero.ui.activeSequence()
        if (
            active is not None
            and active.name() == seq.name()
            and (target_project is None or active.project() == target_project)
        ):
            debug_print(f"Secuencia '{seq.name()}' ya activa: sin switch")
            return ensure_sequence_open(seq, log=debug_print)
    except Exception:
        pass

    debug_print(
        f"Navegando primero a secuencia='{seq.name()}' "
        f"project='{target_project_name}' via Projects Panel"
    )
    try:
        switched = bool(switch_to_sequence(seq.name(), target_project=target_project))
        if switched:
            # El playhead va al shot de la fila, no al cuadro guardado del timeline.
            if cancel_view_retry is not None:
                cancel_view_retry()
            try:
                QtCore.QCoreApplication.processEvents(
                    QtCore.QEventLoop.ExcludeUserInputEvents
                )
            except Exception:
                pass
        return switched
    except Exception as e:
        debug_print(f"Error ejecutando switch del Projects Panel: {e}")
        return False


def _mouse_clicks_waiting():
    """True si Windows tiene clicks que Nuke todavia no atendio."""
    if not sys.platform.startswith("win"):
        return False
    QS_MOUSEBUTTON = 0x0004
    return bool((ctypes.windll.user32.GetQueueStatus(QS_MOUSEBUTTON) >> 16) & QS_MOUSEBUTTON)


def _covered_by_other_app(window):
    """True si una ventana comun de otra app esta arriba de esta y la pisa. Ante la duda, True."""
    if not sys.platform.startswith("win"):
        return True
    try:
        # Copia propia de user32: los argtypes de ctypes.windll son de todo el proceso.
        user32 = ctypes.WinDLL("user32")
        HWND, RECT = ctypes.wintypes.HWND, ctypes.wintypes.RECT
        user32.GetWindow.restype = user32.GetAncestor.restype = HWND
        user32.GetWindow.argtypes = [HWND, ctypes.wintypes.UINT]
        user32.GetAncestor.argtypes = [HWND, ctypes.wintypes.UINT]
        user32.IsWindowVisible.argtypes = user32.IsIconic.argtypes = [HWND]
        user32.GetWindowLongW.argtypes = [HWND, ctypes.c_int]
        user32.GetWindowRect.argtypes = [HWND, ctypes.POINTER(RECT)]
        user32.GetWindowThreadProcessId.argtypes = [HWND, ctypes.POINTER(ctypes.wintypes.DWORD)]
        cloaked_of = ctypes.WinDLL("dwmapi").DwmGetWindowAttribute
        cloaked_of.argtypes = [HWND, ctypes.c_uint, ctypes.c_void_p, ctypes.c_uint]
        own, other = RECT(), RECT()
        pid, cloaked = ctypes.wintypes.DWORD(), ctypes.wintypes.DWORD()
        # El window() de un timeline es su panel, no la ventana de NKS: se parte de la raiz.
        hwnd = user32.GetAncestor(int(window.winId()), 2)  # GA_ROOT
        user32.GetWindowRect(hwnd, ctypes.byref(own))
        for _ in range(1000):
            hwnd = user32.GetWindow(hwnd, 3)  # GW_HWNDPREV: la de mas arriba
            if not hwnd:
                return False
            # Una "always on top" queda arriba igual, se active NKS o no.
            if (not user32.IsWindowVisible(hwnd) or user32.IsIconic(hwnd)
                    or user32.GetWindowLongW(hwnd, -20) & 0x8):  # GWL_EXSTYLE, WS_EX_TOPMOST
                continue
            user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
            if pid.value == os.getpid():
                continue
            # "Visible" para Windows pero sin dibujar: otro escritorio virtual, app suspendida.
            cloaked.value = 0
            cloaked_of(hwnd, 14, ctypes.byref(cloaked), 4)  # DWMWA_CLOAKED
            if cloaked.value:
                continue
            user32.GetWindowRect(hwnd, ctypes.byref(other))
            if (max(own.left, other.left) < min(own.right, other.right)
                    and max(own.top, other.top) < min(own.bottom, other.bottom)):
                return True
    except Exception as e:
        debug_print(f"No se pudo mirar si NKS esta tapado: {e}")
    return True


def _zoom_timeline_to_fit(window):
    """
    Zoom to Fit sobre la seleccion del timeline de esa ventana.

    La accion del menu esta apagada si NKS no es la ventana activa, y activarla
    cuesta unos 50 ms de repintado. El slot de la vista hace lo mismo sin foco.
    """
    try:
        view = without_gc(window.findChild, QWidget, "timelineView")
        if view is not None and QtCore.QMetaObject.invokeMethod(
            view, "zoomToFit", Qt.DirectConnection
        ):
            return
    except Exception as e:
        debug_print(f"zoomToFit directo no disponible: {e}")
    window.activateWindow()
    QtCore.QTimer.singleShot(
        0, lambda: hiero.ui.findMenuAction("Zoom to Fit").trigger()
    )


def navigate_to_pull_result(nav_data, keep_focus=False):
    """Abre/enfoca el timeline y ubica el playhead en el clip de la fila.

    keep_focus: no activa la ventana de NKS si ya esta a la vista (el timeline igual
    queda con el foco adentro de ella).
    """
    from LGA_NKS_Shared.LGA_NKS_TimelineChange import in_progress, same_sequence

    if in_progress():
        debug_print("Hay un cambio de timeline en curso: se ignora el click")
        return False
    if not _ensure_pull_result_sequence_active(nav_data):
        show_warning(
            None,
            "Timeline switch failed",
            "No se pudo cambiar al proyecto/secuencia correspondiente.",
        )
        return False

    # Un pedido que esperaba corre en el processEvents() de arriba: ya es otro timeline.
    wanted = nav_data.get("sequence")
    if wanted and not same_sequence(hiero.ui.activeSequence(), wanted):
        debug_print("El timeline activo ya no es el de la fila: no se navega")
        return False

    target_clip, seq = _find_clip_for_navigation(nav_data)
    if not target_clip or not seq:
        show_warning(
            None,
            "Clip not found",
            "No se encontro el clip correspondiente en el timeline.",
        )
        return False

    try:
        timeline_editor = hiero.ui.getTimelineEditor(seq)
        if not timeline_editor:
            timeline_editor = hiero.ui.getTimelineEditor(seq)

        window = timeline_editor.window() if timeline_editor else None
        if window:
            # Tapada por otra app se activa igual, para traerla adelante.
            if not keep_focus or _covered_by_other_app(window):
                window.activateWindow()
            window.setFocus()

        reference_clip = target_clip
        clip_position = target_clip.timelineIn()
        has_editref_track = any(track.name() == "EditRef" for track in seq.videoTracks())
        if has_editref_track and find_editref_clip_at_position:
            editref_clip = find_editref_clip_at_position(clip_position)
            if editref_clip:
                reference_clip = editref_clip
                debug_print(
                    "Navegacion desde tabla: usando EditRef para In/Out: "
                    f"'{reference_clip.name()}' "
                    f"[{reference_clip.timelineIn()}-{reference_clip.timelineOut()}]"
                )
            else:
                debug_print(
                    "Navegacion desde tabla: no se encontro clip EditRef; "
                    "se usa el clip de la fila como fallback."
                )
        elif has_editref_track:
            debug_print(
                "Navegacion desde tabla: helper Prev/Next Rev no disponible; "
                "se usa el clip de la fila como fallback."
            )
        else:
            debug_print(
                "Navegacion desde tabla: no existe track EditRef; "
                "se usa el clip de la fila como fallback."
            )

        if timeline_editor:
            timeline_editor.setSelection([reference_clip])

        in_point = reference_clip.timelineIn()
        out_point = reference_clip.timelineOut()
        try:
            seq.setInTime(in_point)
            seq.setOutTime(out_point)
        except Exception as e:
            debug_print(f"No se pudieron establecer In/Out: {e}")

        viewer = hiero.ui.currentViewer()
        if viewer:
            viewer.setTime(in_point)

        if window:
            _zoom_timeline_to_fit(window)
        debug_print(
            f"Navegacion desde tabla: clip='{reference_clip.name()}' "
            f"track='{reference_clip.parentTrack().name() if reference_clip.parentTrack() else ''}' "
            f"range=[{in_point}-{out_point}]"
        )
        return True
    except Exception as e:
        debug_print(f"Error navegando al resultado del Pull: {e}")
        show_warning(None, "Navigation error", f"No se pudo navegar al clip:\n{e}")
        return False
from LGA_NKS_Shared.LGA_NKS_TaskMismatchDialog import (
    collect_task_mismatches,
    show_task_mismatch_warning,
)
from LGA_NKS_Shared.LGA_NKS_PipeSyncPreflight import validate_pull_preflight
from LGA_NKS_Shared.LGA_NKS_PipeSyncPaths import get_pipesync_db_path
from LGA_NKS_Shared.LGA_NKS_ContextProfile import (
    fixed_context,
    get_backend_label,
    get_context_mode,
)
from LGA_NKS_Shared.LGA_NKS_LocalSync import data_note
from LGA_NKS_Shared.LGA_NKS_ProjectBackend import (
    project_key,
    project_scope,
    resolve_project_backend,
    resolve_timeline_targets,
)
from LGA_NKS_Shared.LGA_NKS_Flow_Status_Config import (
    PERSONAL_REVIEW_CODES,
    get_personal_review_colors,
    get_status_info,
    get_task_status_codes,
    get_task_status_dict,
)
from LGA_NKS_Shared.LGA_NKS_MessageBox import show_info, show_warning
from LGA_NKS_Shared.LGA_NKS_SequenceTab import ensure_sequence_open
from LGA_NKS_Shared.LGA_NKS_VersionScan import scan_versions
from LGA_NKS_Shared.LGA_UI_Style_HieroTools import (
    Style,
    Color as UIColor,
    Metric,
    apply_ui_font,
    semibold_css,
)
from LGA_NKS_Shared.LGA_UI_CustomTooltip_HieroTools import (
    refresh_custom_tooltip,
    set_custom_tooltip,
)
from LGA_NKS_Shared import LGA_QtAdapter_HieroTools as _qt_adapter
from LGA_NKS_Shared.LGA_QtAdapter_HieroTools import QtWidgets, QtGui, QtCore, Qt, without_gc

_is_widget_alive = getattr(
    _qt_adapter, "is_widget_alive", lambda widget: widget is not None
)
QApplication = QtWidgets.QApplication
QWidget = QtWidgets.QWidget
QVBoxLayout = QtWidgets.QVBoxLayout
QTableWidget = QtWidgets.QTableWidget
QTableWidgetItem = QtWidgets.QTableWidgetItem
QHeaderView = QtWidgets.QHeaderView
QColorDialog = QtWidgets.QColorDialog
QMessageBox = QtWidgets.QMessageBox
QStyledItemDelegate = QtWidgets.QStyledItemDelegate
QStyle = QtWidgets.QStyle
QColor = QtGui.QColor
QBrush = QtGui.QBrush
QScreen = QtGui.QScreen
QFont = QtGui.QFont
QPalette = QtGui.QPalette
import sys
import ctypes
import ctypes.wintypes
import platform
import sqlite3
import threading

# Variable global para almacenar el tiempo de inicio del script
script_start_time = None

# Variable global para trackear threads activos de XYplorer
active_xyplorer_threads = []

# Evitar spamear el log con el mismo mensaje en macOS
logged_xyplorer_mac_notice = False


# Configurar logging para escribir en tiempo real a un archivo
def setup_debug_logging():
    """Empieza de cero el log del Pull y lo deja abierto para _write_log_line().

    El Flow Panel vuelve a ejecutar este archivo en cada click como un modulo
    NUEVO: el archivo abierto se guarda en el logger, que es global del proceso.
    Asi se cierra el anterior, y una ventana de un Pull previo que todavia vive
    sigue escribiendo en el log actual.
    """
    log_file_path = os.path.join(
        os.path.dirname(__file__), '..', 'logs', 'debugPy_FlowPull.log'
    )
    logger = logging.getLogger('debug_logger')
    # Lo que haya dejado abierto una version anterior de este archivo.
    logger.handlers.clear()
    _stop_previous_listener(logger)
    previous = getattr(logger, "_lga_pull_file", None)
    if previous is not None:
        previous.close()
    logger._lga_pull_file = None
    try:
        os.makedirs(os.path.dirname(log_file_path), exist_ok=True)
        with open(log_file_path, 'w', encoding='utf-8', newline='\n') as f:
            f.write(f"Fecha: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
        # Sin buffer: cada linea queda en Windows aunque el proceso muera.
        logger._lga_pull_file = open(log_file_path, 'ab', buffering=0)
    except OSError as e:
        print(f"Warning: No se pudo abrir el archivo de log: {e}")
    return logger


def _write_log_line(line):
    """Una sola escritura por linea, para que dos hilos no las mezclen. Nunca falla."""
    try:
        text = line.replace("\n", os.linesep) + os.linesep
        debug_logger._lga_pull_file.write(text.encode("utf-8", "backslashreplace"))
    except (AttributeError, OSError, ValueError):
        pass  # sin log (no se pudo abrir, o ya se cerro) el Pull sigue


def _stop_previous_listener(logger):
    """Detiene el QueueListener anterior de este logger y cierra sus handlers."""
    listener = getattr(logger, "_lga_queue_listener", None)
    if listener is not None:
        try:
            listener.stop()
        except Exception:
            pass
        for handler in getattr(listener, "handlers", ()) or ():
            try:
                handler.close()
            except Exception:
                pass
    try:
        logger._lga_queue_listener = None
    except Exception:
        pass


# Inicializar el logger de debug
debug_logger = setup_debug_logging()


# Incluir la funcion delete_tags_from_clip aqui
def delete_tags_from_clip(clip):
    tags = clip.tags()
    if tags:
        for tag in list(
            tags
        ):  # Usa list(tags) para evitar modificar la lista mientras se itera
            clip.removeTag(tag)
        # print(f"All tags removed from clip: {clip.name()}")


# Variable global para activar o desactivar los prints
DEBUG = True
XYPlorer_Tags = True
# Controla si se imprime en consola (mantiene log en archivo siempre)
DEBUG_PRINT_CONSOLE = os.getenv("LGA_DEBUG_CONSOLE", "0") == "1"


def debug_print(*message):
    global script_start_time
    if DEBUG:
        # Inicializar tiempo de inicio si no está establecido
        if script_start_time is None:
            script_start_time = time.time()

        # Crear el mensaje uniendo todos los argumentos
        msg = ' '.join(str(arg) for arg in message)

        # Calcular tiempo relativo para el print en consola
        relative_time = time.time() - script_start_time
        timestamped_msg = f"[{relative_time:.3f}s] {msg}"

        if DEBUG_PRINT_CONSOLE:
            print(timestamped_msg)  # Print con timestamp
        _write_log_line(timestamped_msg)


_FLOW_PULL_WINDOW_REGISTRY_ATTR = "_LGA_HIEROTOOLS_FLOW_PULL_WINDOWS"
_FLOW_PULL_WINDOW_UPDATER_ATTR = "_LGA_HIEROTOOLS_UPDATE_FLOW_PULL_WINDOWS_AFTER_PUSH"


def _handles_log_text():
    """Handles e hilos del proceso para el log (rastreo de la fuga). Nunca falla."""
    try:
        from LGA_NKS_Shared.LGA_NKS_ProcessStats import process_stats

        return process_stats()
    except Exception:
        return "handles=?"


# -- Historial de Pulls (log que NO se pisa) ------------------------------------
#
# debugPy_FlowPull.log se pisa en cada corrida: de una sesion con varios Pulls
# solo queda el ultimo. Cada Pull deja ademas UNA linea de resumen en
# debugPy_FlowPull_History.log (append). Al pasar de _PULL_HISTORY_MAX_BYTES el
# archivo rota a .1 (se pisa el .1 anterior), asi nunca crece sin fin.

_PULL_HISTORY_PATH = os.path.join(
    os.path.dirname(__file__), "..", "logs", "debugPy_FlowPull_History.log"
)
_PULL_HISTORY_MAX_BYTES = 512 * 1024
_pull_stats = {}


def _process_counts():
    """(handles, hilos de Python), con None si no se pudo leer."""
    try:
        from LGA_NKS_Shared.LGA_NKS_ProcessStats import (
            process_handle_count,
            python_thread_count,
        )

        # python_thread_count() y no threading.active_count(): esa suma los
        # hilos ajenos que alguna vez corrieron Python, aunque ya no existan.
        return process_handle_count(), python_thread_count()
    except Exception:
        return None, None


def _pull_stats_reset(force_all_clips):
    handles, threads = _process_counts()
    _pull_stats.clear()
    _pull_stats.update({
        "t0": time.perf_counter(),
        "mode": "todo" if force_all_clips else "seleccion",
        "clips": 0,
        "doscan_n": 0, "doscan_s": 0.0,
        "setactive_n": 0, "setactive_s": 0.0,
        "keyshot_s": 0.0,
        "handles0": handles, "threads0": threads,
    })


def _pull_stats_add(key, seconds):
    """Suma una llamada y su tiempo (key = doscan / setactive). Nunca falla."""
    try:
        _pull_stats[key + "_n"] = _pull_stats.get(key + "_n", 0) + 1
        _pull_stats[key + "_s"] = _pull_stats.get(key + "_s", 0.0) + float(seconds)
    except Exception:
        pass


def _write_pull_history():
    """Escribe la linea de resumen del Pull en el historial. Nunca levanta."""
    try:
        if "t0" not in _pull_stats:
            return
        handles1, threads1 = _process_counts()
        s = _pull_stats
        line = (
            "%s | modo=%s | total=%.1fs | clips=%d | doScan=%d (%.1fs) | "
            "setActiveVersion=%d (%.1fs) | keyshot=%.1fs | handles %s->%s | hilos %s->%s\n"
            % (
                time.strftime("%Y-%m-%d %H:%M:%S"), s["mode"],
                time.perf_counter() - s["t0"], s["clips"],
                s["doscan_n"], s["doscan_s"], s["setactive_n"], s["setactive_s"],
                s["keyshot_s"], s["handles0"], handles1, s["threads0"], threads1,
            )
        )
        path = os.path.abspath(_PULL_HISTORY_PATH)
        os.makedirs(os.path.dirname(path), exist_ok=True)
        try:
            if os.path.getsize(path) > _PULL_HISTORY_MAX_BYTES:
                os.replace(path, path + ".1")
        except OSError:
            pass
        with open(path, "a", encoding="utf-8", newline="\n") as handle:
            handle.write(line)
        debug_print("[Historial] " + line.strip())
    except Exception as exc:
        try:
            debug_print(f"[Historial] No se pudo escribir el resumen: {exc}")
        except Exception:
            pass


def _flow_pull_window_registry():
    registry = getattr(builtins, _FLOW_PULL_WINDOW_REGISTRY_ATTR, None)
    if registry is None:
        registry = []
        setattr(builtins, _FLOW_PULL_WINDOW_REGISTRY_ATTR, registry)
    return registry


def register_flow_pull_window(window):
    registry = _flow_pull_window_registry()
    registry[:] = [w for w in registry if w is not None]
    if window not in registry:
        registry.append(window)


def unregister_flow_pull_window(window):
    registry = _flow_pull_window_registry()
    registry[:] = [w for w in registry if w is not None and w is not window]


def get_open_flow_pull_windows():
    windows = []
    registry = _flow_pull_window_registry()
    for window in list(registry):
        try:
            if window and _is_widget_alive(window) and window.isVisible():
                windows.append(window)
        except RuntimeError:
            if window in registry:
                registry.remove(window)
    return windows


def close_previous_flow_pull_windows():
    """Cierra y agenda destruccion de cualquier GUI_Table previa viva."""
    seen = set()
    candidates = []
    registry = _flow_pull_window_registry()
    for win in list(registry):
        if win is not None and id(win) not in seen:
            seen.add(id(win))
            candidates.append(win)
    app = QApplication.instance()
    if app is not None:
        try:
            for win in _qt_adapter.live_top_level_widgets():
                if not _is_widget_alive(win):
                    continue
                if type(win).__name__ == "GUI_Table" and id(win) not in seen:
                    seen.add(id(win))
                    candidates.append(win)
        except Exception:
            pass
    for win in candidates:
        if not _is_widget_alive(win):
            continue
        try:
            win.close()
        except Exception:
            pass
        if _is_widget_alive(win):
            try:
                win.deleteLater()
            except Exception:
                pass
    registry[:] = []


def _normalize_path_for_match(path):
    if not path:
        return None
    return os.path.normcase(os.path.normpath(str(path)))


def _color_name(color):
    if isinstance(color, QColor):
        return color.name()
    if color:
        qcolor = QColor(str(color))
        if qcolor.isValid():
            return qcolor.name()
    return None


# Codigos que no son de Flow y por eso no estan en el catalogo compartido: son
# de sistemas viejos y siguen apareciendo en data historica.
_LEGACY_STATUS_DISPLAY = {
    "ip": "In Progress",
    "rts": "Ready To Start",
    "n_rdy": "Not Ready To Start",
}


def _status_display_from_code(status_code, fallback_name):
    info = get_status_info(status_code)
    if info:
        return info[0]
    if status_code in _LEGACY_STATUS_DISPLAY:
        return _LEGACY_STATUS_DISPLAY[status_code]
    return fallback_name or status_code or ""


def update_open_pull_windows_after_push(
    clip=None,
    file_path=None,
    shot_code=None,
    task_name=None,
    base_name=None,
    exr_name=None,
    status_code=None,
    status_name=None,
    status_color=None,
):
    status_name = _status_display_from_code(status_code, status_name)
    status_color = _color_name(status_color)
    if not status_name or not status_color:
        debug_print("No se pudo actualizar Pull abierto: faltan status_name/status_color")
        return 0

    if not file_path:
        file_path = _safe_clip_file_path(clip)

    source_name = base_name or clean_base_name(os.path.basename(file_path or exr_name or ""))
    if not shot_code and source_name:
        shot_code = extract_shot_code(source_name)
    if not task_name and source_name:
        task_name = extract_task_name(source_name)
    if task_name:
        task_name = normalize_task_name(task_name)

    updated = 0
    for window in get_open_flow_pull_windows():
        try:
            if window.update_row_after_push(
                clip=clip,
                file_path=file_path,
                shot_code=shot_code,
                task_name=task_name,
                status_name=status_name,
                status_color=status_color,
                status_code=status_code,
            ):
                updated += 1
        except Exception as e:
            debug_print(f"Error actualizando ventana Pull abierta tras Push: {e}")

    if updated:
        debug_print(f"Ventanas Pull actualizadas tras Push: {updated}")
    return updated


setattr(
    builtins,
    _FLOW_PULL_WINDOW_UPDATER_ATTR,
    update_open_pull_windows_after_push,
)


def extract_version_number(version_str):
    """Extrae el numero de version numerico de un string de version."""
    debug_print(f"Intentando extraer version de: {version_str}")
    match = re.search(r"_v(\d+)(?:[-\(][^)]+)?", version_str)

    if match:
        try:
            version_num = int(match.group(1))
            debug_print(f"Version extraida: {version_num}")
            return version_num
        except ValueError:
            debug_print(f"No se pudo convertir a entero: {match.group(1)}")
    debug_print(f"No se encontro numero de version en: {version_str}")
    return 0


_STREAM_TOKEN_RE = re.compile(r"_([^_]+)_v\d+", re.IGNORECASE)


def _stream_token_from_code(version_code):
    """Token de stream (disciplina) de un codigo de version: el bloque antes de _vNNN.

    Ej: "SHOT_layout_v003" → "layout". Devuelve None si el codigo no tiene el
    patron (filas legacy sin version_code, naming no estandar).
    """
    if not version_code:
        return None
    match = _STREAM_TOKEN_RE.search(str(version_code))
    return match.group(1).lower() if match else None


class ShotGridManager:
    """Clase para manejar operaciones con datos de la base de datos SQLite en lugar de JSON."""

    def __init__(self, db_path):
        self.db_path = db_path
        # La app de donde salen los datos, para los avisos.
        self.app_label = get_backend_label()
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        # Catalogo de estados desde la fuente unica compartida con Push y con el
        # panel. NO se filtra por contexto: la DB puede tener codigos del otro
        # sitio de Flow y filtrarlos los mostraria crudos o los haria desaparecer.
        # Los colores tienen que compararse en minusculas (ver v3.52).
        self.task_status_dict = get_task_status_dict()

    def find_project(self, project_name):
        """Busca un proyecto por nombre en la base de datos."""
        cur = self.conn.cursor()
        cur.execute("SELECT * FROM projects WHERE project_name = ?", (project_name,))
        return cur.fetchone()

    def find_shot(self, project_name, shot_code):
        """Busca un shot por nombre y codigo en la base de datos."""
        cur = self.conn.cursor()
        cur.execute(
            """
            SELECT s.* FROM shots s
            JOIN projects p ON s.project_id = p.id
            WHERE p.project_name COLLATE NOCASE = ? AND s.shot_name = ?
        """,
            (project_name, shot_code),
        )
        shot = cur.fetchone()
        if not shot:
            return None
        # Obtener las tasks asociadas a este shot
        cur.execute("SELECT * FROM tasks WHERE shot_id = ?", (shot["id"],))
        tasks = cur.fetchall()
        shot_dict = dict(shot)
        shot_dict["tasks"] = []
        for task in tasks:
            task_dict = dict(task)
            # Obtener asignado
            cur.execute(
                "SELECT assigned_to FROM task_assignments WHERE task_id = ?",
                (task["id"],),
            )
            assign = cur.fetchone()
            if assign:
                task_dict["task_assigned_to"] = assign["assigned_to"]
            else:
                task_dict["task_assigned_to"] = None
            # Obtener versiones
            cur.execute(
                "SELECT * FROM versions WHERE task_id = ? ORDER BY version_number DESC",
                (task["id"],),
            )
            versions = cur.fetchall()
            task_dict["versions"] = [dict(v) for v in versions]
            shot_dict["tasks"].append(task_dict)
        return shot_dict

    def find_task(self, shot, task_name):
        """Busca una tarea especifica por nombre en un shot (dict)."""
        for t in shot["tasks"]:
            if t["task_type"].lower() == task_name.lower():
                return t
        return None

    def find_highest_version_for_task(self, shot, task, task_name, stream_token=None):
        """Encuentra la ultima version de una task especifica del shot.

        Solo recorre las versiones de esa task: no mezcla comp/roto/cleanup.
        El string devuelto usa el task_name real (no hardcoded a comp).

        El criterio depende de la task:

        - comp / roto / cleanup: la de NUMERO mas alto, como siempre. Cada una
          es su propia task en Flow, con su propio contador.
        - CG: la ULTIMA SUBIDA, por fecha. Una sola task de Flow junta las
          entregas de varias disciplinas y cada disciplina lleva su propio
          contador, asi que el numero no ordena: un `lighting_v004` puede ser
          mas nuevo que un `animation_v013`. El nombre de la version tampoco
          decide nada; cualquier nombre dentro de la task CG es valido.

        `stream_token` quedo sin uso al pasar CG a fecha, y se conserva solo
        para no romper a los callers.
        """
        task_versions = task.get("versions", []) if task else []
        if not task_versions:
            return None

        es_cg = (task_name or "").strip().lower() == CG_TASK_NAME
        if es_cg and _CG_POR_FECHA:
            highest_version = max(task_versions, key=_cg_orden_por_subida)
        elif es_cg:
            # Respaldo sin el modulo compartido: se conserva el filtro por
            # disciplina de la v3.58 para no comparar un lighting contra el
            # numero de un animation.
            if stream_token:
                filtradas = [
                    v for v in task_versions
                    if _stream_token_from_code(v.get("version_code"))
                    == stream_token.lower()
                ]
                if filtradas:
                    task_versions = filtradas
            highest_version = max(
                task_versions,
                key=lambda v: (
                    v["version_number"] if v["version_number"] is not None else 0
                ),
            )
        else:
            highest_version = max(
                task_versions,
                key=lambda v: (
                    v["version_number"] if v["version_number"] is not None else 0
                ),
            )
        display_code = highest_version.get("version_code") or (
            f"{shot['shot_name']}_{task_name}_v{highest_version['version_number']:03d}"
        )
        return {
            "version_number": display_code,
            "version_status": highest_version.get("status", ""),
            "version_description": highest_version.get("description", ""),
        }

    def count_projects(self):
        """Cuenta los proyectos en la DB. Sirve para detectar DB vacia/sin sincronizar.

        Devuelve el numero de proyectos, o -1 si no se pudo determinar.
        """
        try:
            cur = self.conn.cursor()
            cur.execute("SELECT COUNT(*) FROM projects")
            row = cur.fetchone()
            return int(row[0]) if row else 0
        except Exception as e:
            debug_print(f"Error contando proyectos en DB: {e}")
            return -1

    def project_exists(self, project_name):
        """True si el proyecto esta en la DB. None si no se pudo consultar.

        Separa los dos motivos del cartel de shots no encontrados: sin proyecto
        es la DB sin sincronizar; con proyecto, el nombre buscado no coincide.
        """
        try:
            cur = self.conn.cursor()
            cur.execute(
                "SELECT 1 FROM projects WHERE project_name COLLATE NOCASE = ? LIMIT 1",
                (project_name,),
            )
            return cur.fetchone() is not None
        except Exception as e:
            debug_print(f"Error buscando el proyecto '{project_name}' en DB: {e}")
            return None

    def close(self):
        if hasattr(self, "conn") and self.conn:
            self.conn.close()


class TimelineData:
    """La base de cada proyecto del timeline, con la forma de un ShotGridManager.

    En client conviven proyectos de ShotSync y de PipeSync Client. Cada shot se busca
    en la base de la app de SU proyecto, y lo que no se pudo leer queda anotado en
    `unread` para decirlo en los resultados.
    """

    def __init__(self, targets):
        self._managers = {}  # backend -> ShotGridManager, o el motivo si no se pudo abrir
        self._targets = {}  # proyecto -> eleccion: es la misma durante todo el Pull
        self.unread = {}  # motivo -> shots que quedaron afuera
        self.main = None  # la eleccion del proyecto con mas clips que se pudo leer
        self.reasons = []  # por que no se pudo leer cada uno de los otros
        for target in targets:
            self._targets[target.project] = target
            reason = self._open(target)
            if not reason and self.main is None:
                self.main = target
            elif reason and reason not in self.reasons:
                self.reasons.append(reason)
        first = self._first()
        self.task_status_dict = first.task_status_dict if first else {}
        self.app_label = " / ".join(m.app_label for m in self._open_managers())

    def _open_managers(self):
        return [m for m in self._managers.values() if not isinstance(m, str)]

    def _first(self):
        managers = self._open_managers()
        return managers[0] if managers else None

    def _open(self, target):
        """Abre la base de esa app si hace falta. Devuelve el motivo si no se puede."""
        if not target.certain:
            return target.reason
        if target.backend not in self._managers:
            with project_scope(target):
                self._managers[target.backend] = _open_local_data()
        found = self._managers[target.backend]
        return found if isinstance(found, str) else ""

    def _target_of(self, project_name):
        if self.main is not None and self.main.mode != "client":
            return self.main
        key = project_key(project_name)
        if key not in self._targets:
            self._targets[key] = resolve_project_backend(key)
        return self._targets[key]

    def find_shot(self, project_name, shot_code):
        target = self._target_of(project_name)
        reason = self._open(target)
        if reason:
            shots = self.unread.setdefault(reason, [])
            if shot_code not in shots:
                shots.append(shot_code)
            return None
        return self._managers[target.backend].find_shot(project_name, shot_code)

    def is_unread(self, project_name):
        """True si la base de ese proyecto no se pudo leer."""
        return bool(self._open(self._target_of(project_name)))

    def find_task(self, shot, task_name):
        return self._first().find_task(shot, task_name)

    def find_highest_version_for_task(self, *args, **kwargs):
        return self._first().find_highest_version_for_task(*args, **kwargs)

    def project_exists(self, project_name):
        target = self._target_of(project_name)
        if self._open(target):
            return None
        return self._managers[target.backend].project_exists(project_name)

    def app_label_of(self, project_name):
        """La app que hay que abrir para ese proyecto."""
        return get_backend_label(self._target_of(project_name).backend)

    def stats_db_paths(self):
        """Las pipesync_stats.db de las apps que se estan leyendo."""
        return [
            os.path.join(os.path.dirname(m.db_path), "pipesync_stats.db")
            for m in self._open_managers()
        ]

    def data_note(self):
        """Si alguna de las bases que se leen no esta al dia, de cuando es y por que."""
        notes = []
        for backend, manager in self._managers.items():
            if isinstance(manager, str):
                continue
            target = next(t for t in self._targets.values() if t.backend == backend and t.certain)
            note = data_note(target)
            if note:
                notes.append(note)
        return " ".join(notes)

    def unread_note(self):
        """Los shots que quedaron afuera porque no se pudo leer su proyecto, o ""."""
        return "\n".join(
            "%d shot%s not read: %s" % (len(shots), "" if len(shots) == 1 else "s", reason)
            for reason, shots in self.unread.items()
        )

    def missing_note(self, not_found, max_names=8):
        """Los shots que no estan en la base de su app, o "". Solo en client.

        Con un timeline de varios proyectos, los que si estan tapaban a los que no.
        """
        if self.main is None or self.main.mode != "client" or not not_found:
            return ""
        names = list(dict.fromkeys(shot for _project, shot in not_found))
        listed = ", ".join(names[:max_names])
        if len(names) > max_names:
            listed += " and %d more" % (len(names) - max_names)
        return "Not found in %s: %s." % (self.app_label, listed)

    def close(self):
        for manager in self._open_managers():
            manager.close()


def _open_local_data():
    """El ShotGridManager de la app del alcance, o el texto de por que no se puede leer."""
    is_valid, error_text, _state = validate_pull_preflight()
    if not is_valid:
        debug_print(f"Preflight Pull falló:\n{error_text}")
        return error_text
    app_label = get_backend_label()
    db_path = get_pipesync_db_path("pipesync.db")
    if not os.path.exists(db_path):
        debug_print(f"DB file not found at path: {db_path}")
        return f"{app_label} has no data on this computer yet. Open {app_label} and sync."
    manager = ShotGridManager(db_path)
    # La DB puede existir pero estar vacia (sin sincronizar). Avisar claramente en
    # vez de mostrar "No changes detected" mas adelante.
    if manager.count_projects() == 0:
        debug_print(f"DB de {app_label} vacia (0 proyectos) en: {db_path}")
        manager.close()
        return f"{app_label} has no projects on this computer yet. Open {app_label} and sync."
    return manager


# ── Persistencia de los checkboxes de la ventana ──────────────────────────────
# Mismo enfoque que la Transcode Queue del Import Shot: se guarda el estado de
# cada checkbox en un INI bajo %APPDATA%/LGA/HieroTools, para que persista entre
# ejecuciones. Seccion propia para no pisar settings de otros tools.
_FLOWPULL_CONFIG_DIR_NAME = "LGA"
_FLOWPULL_CONFIG_SUBDIR_NAME = "HieroTools"
_FLOWPULL_CONFIG_FILE_NAME = "FlowPull.ini"
_FLOWPULL_SECTION = "FlowPullWindow"
# Los checkboxes del header persisten igual: clave del INI -> valor con el
# que arranca quien todavia no lo toco nunca. only_in_review y only_for_me ya no
# son checkboxes (v3.82, pasaron al popup del filtro): se leen solo una vez, para
# armar el filtro de estados de quien todavia no tiene uno guardado.
_FLOWPULL_DEFAULTS = {
    "keep_on_top": True,
    "only_in_review": True,
    "only_for_me": False,
    "shot_info": False,
}

# Colores del titulo, ahora tokens del modulo de estilo: el proyecto va en el
# celeste informativo (INFO), la barra en el gris de separador de paths
# (PATH_SEPARATOR) y la secuencia en el lavanda de entidad (ENTITY). Antes eran
# el cyan/magenta del header de Import Shot (#6AB5CA / #888888 / #B56AB5).
_TITLE_PROJECT_COLOR = UIColor.INFO
_TITLE_SEP_COLOR = UIColor.PATH_SEPARATOR
_TITLE_SEQ_COLOR = UIColor.ENTITY

# ── Filtro de estados (popup del icono de filtro) ─────────────────────────────
# La lista de estados del popup es la del sitio de Flow del contexto activo
# (studio o client), en el orden de Flow y de PipeSync. Lo elegido se guarda
# por contexto en FlowPull.ini: cada sitio tiene sus propios estados.
_STATUS_FILTER_KEY = "status_filter_{mode}"
# Codigos que la DB puede traer con otro nombre para el mismo estado.
_STATUS_FILTER_ALIASES = {"review_charly": "revcha", "pbshed": "check"}
# Grupos del popup, separados por una linea, como en PipeSync
# (StatusContextPolicy::statusGroup): sin empezar / en el estudio / afuera.
_STATUS_GROUP_NOT_STARTED = ("noread", "omit")
_STATUS_GROUP_IN_STUDIO = (
    "ready", "progre", "corr", "rev_su", "revcha", "revjua", "revjav",
    "revleg", "revhld",
)
# Iconos del boton de filtro: los mismos de PipeSync. El activo (degradado)
# avisa que hay estados ocultos.
_ICONS_DIR = os.path.join(
    os.path.dirname(os.path.abspath(__file__)), "..", "LGA_NKS_Shared", "icons"
)
_FILTER_ICON = os.path.join(_ICONS_DIR, "filter.svg")
_FILTER_ICON_ACTIVE = os.path.join(_ICONS_DIR, "filter_active.svg")
_FILTER_ICON_SIZE = 14


def _host_screen_geometry():
    """Area util (sin la barra de tareas) del monitor donde esta NKS.

    Mismo criterio que el Shot Info (LGA_NKS_Flow_Shot_info): la pantalla de
    la ventana principal del host, no la primaria.
    """
    screen = None
    try:
        main_window = hiero.ui.mainWindow()
        handle = main_window.windowHandle() if main_window is not None else None
        screen = handle.screen() if handle is not None else None
    except Exception:
        screen = None
    if screen is None:
        screen = QtWidgets.QApplication.primaryScreen()
    return screen.availableGeometry()


def _normalize_status_code(code):
    code = str(code or "").strip().lower()
    return _STATUS_FILTER_ALIASES.get(code, code)


def _status_group(code):
    if code in _STATUS_GROUP_NOT_STARTED:
        return 0
    return 1 if code in _STATUS_GROUP_IN_STUDIO else 2


def _status_filter_codes(mode):
    """Estados del popup para el contexto, en el orden del sitio de Flow."""
    return list(get_task_status_codes(mode))


def _status_filter_review_codes(mode):
    """Lo que deja "Only in review": los reviews por persona del contexto."""
    return [c for c in _status_filter_codes(mode) if c in PERSONAL_REVIEW_CODES]


# Tooltips de la ventana, fuera del widget para que pasar a bilingue sea un
# cambio de datos. Se muestran con el tooltip propio de los packs
# (set_custom_tooltip), nunca con el nativo. Formato de las apps LGA: una
# oracion por renglon (<br>), y sin rotulo "Click:" cuando hay una sola accion.
_TOOLTIPS = {
    # {current}: resumen de lo que se ve.
    "status_filter": {
        "es": (
            "Filtra los shots por su New Status.<br>"
            "Ahora: {current}."
        ),
    },
    "status_filter_row": {
        "es": (
            "Click: suma o saca este estado.<br>"
            "Shift+click: deja solo este estado."
        ),
    },
    "only_in_review": {
        "es": (
            "Deja solo los reviews por persona<br>"
            "(Review Lega, Review Javi, Review Juano, etc.).<br>"
            "Es solo la vista: el Pull actualiza todos los clips igual."
        ),
    },
    "only_for_me": {
        "es": (
            "Deja solo tu review<br>"
            "(Lega ve Review Lega, Javi ve Review Javi).<br>"
            "El usuario es el de tu login."
        ),
    },
    "only_for_me_off": {
        "es": (
            "Tu usuario no figura como reviewer,<br>"
            "así que no hay un review tuyo para filtrar."
        ),
    },
    "shot_info": {
        "es": (
            "Al hacer click en una fila se abre el Shot Info de ese shot y task,<br>"
            "sin sacarle el foco a esta ventana."
        ),
    },
    # {flow}/{nks}: numeros de version de la fila.
    "download_outdated": {
        "es": (
            "Descarga de Wasabi la v{flow} (en el timeline está la v{nks}).<br>"
            "Al terminar, el clip se reconecta solo."
        ),
    },
    "download_current": {
        "es": (
            "El timeline ya tiene la última versión (v{flow}).<br>"
            "Descarga de nuevo la v{flow} de Wasabi y reconecta el clip."
        ),
    },
}

# Columnas de la tabla de resultados. La 4 no tiene texto: lleva el boton de
# descarga de la fila como cell widget.
_COL_V_FLOW = 2
_COL_V_NKS = 3
_COL_DOWNLOAD = 4
_COL_NEW_STATUS = 6

# Rombo de keyshot en la celda New Status: el mismo de la tabla del Prod tab
# de PipeSync (ShotMarks::paintKeyshotDiamond): rojo #FF4444, cuadrado de 9 px.
# Es DATA (marca de keyshot), no color de control.
_KEYSHOT_COLOR = "#FF4444"
_KEYSHOT_DIAMOND_SIZE = 9
_KEYSHOT_RIGHT_PAD = 8  # aire entre el rombo y el borde derecho de la celda
_KEYSHOT_CELL_ROOM = _KEYSHOT_DIAMOND_SIZE + _KEYSHOT_RIGHT_PAD
# Warning de version sin bajar (el mismo caso que el tag rojo "Version
# Mismatch"): triangulo amarillo a la IZQUIERDA de la celda New Status, espejo
# del rombo de keyshot. Borde oscuro para que se lea sobre estados claros.
_MISMATCH_TAG_NAME = "Version Mismatch"
_WARNING_FILL = "#F5C518"
_WARNING_EDGE = "#3A2E00"
_WARNING_SIZE = 12
_WARNING_LEFT_PAD = 8
_WARNING_CELL_ROOM = _WARNING_SIZE + _WARNING_LEFT_PAD

# Flecha de descarga, el mismo glifo que el boton de EXR Publish de PipeSync
# (download.svg, viewBox 358). Se dibuja con QPainter para no viajar un SVG
# mas: barra de abajo + flecha, como poligonos.
_DOWNLOAD_GLYPH_VIEWBOX = 358.0
_DOWNLOAD_GLYPH_BAR = (50.5, 306.5, 257.0, 36.7)  # x, y, ancho, alto
_DOWNLOAD_GLYPH_ARROW = (
    (307.5, 141.3), (234.1, 141.3), (234.1, 12.8), (124.0, 12.8),
    (124.0, 141.3), (50.5, 141.3), (179.0, 269.8),
)
_DOWNLOAD_GLYPH_SIZE = 12
# Ancho minimo de la celda-boton: la columna sin titulo se mide por esto.
_DOWNLOAD_CELL_MIN_WIDTH = 36


def _download_icon(color_hex, size=_DOWNLOAD_GLYPH_SIZE):
    """QIcon con la flecha de descarga en el color pedido, nitido en HiDPI."""
    screen = QtWidgets.QApplication.primaryScreen()
    dpr = screen.devicePixelRatio() if screen else 1.0
    pixmap = QtGui.QPixmap(int(round(size * dpr)), int(round(size * dpr)))
    pixmap.setDevicePixelRatio(dpr)
    pixmap.fill(Qt.transparent)
    path = QtGui.QPainterPath()
    path.addRect(QtCore.QRectF(*_DOWNLOAD_GLYPH_BAR))
    path.addPolygon(
        QtGui.QPolygonF([QtCore.QPointF(x, y) for x, y in _DOWNLOAD_GLYPH_ARROW])
    )
    path.closeSubpath()
    painter = QtGui.QPainter(pixmap)
    painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
    scale = size / _DOWNLOAD_GLYPH_VIEWBOX
    painter.scale(scale, scale)
    painter.fillPath(path, QtGui.QColor(color_hex))
    painter.end()
    return QtGui.QIcon(pixmap)

# Script que baja el clip; es el mismo que usa Download Clip del panel Flow S3.
_DOWNLOAD_CLIP_SCRIPT = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "..",
    "LGA_NKS_Flow_S3_Panel_py",
    "LGA_NKS_FileManagerS3_DownloadClip.py",
)

# Mensaje que reemplaza a la tabla cuando el filtro no deja ninguna fila.
# (titulo, detalle). {n}: filas que estan ocultas; {s}: plural de {n}.
# El detalle dice donde se cambia: desde ese mensaje es lo unico que queda.
_EMPTY_STATE_TEXTS = {
    # El filtro es exactamente "Only for me".
    "me": (
        "Nothing waiting for your review",
        "Open the filter to see the other {n} change{s}.",
    ),
    # El filtro es exactamente "Only in review".
    "review": (
        "Nothing waiting for review",
        "Open the filter to see the other {n} change{s}.",
    ),
    # Cualquier otra combinacion de estados.
    "custom": (
        "No shots in the selected statuses",
        "Open the filter to see the other {n} change{s}.",
    ),
}


def _tooltip(key, lang="es"):
    return _TOOLTIPS.get(key, {}).get(lang, "")


def _escape_html(text):
    return (
        str(text or "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


def _flowpull_user_config_root():
    if sys.platform.startswith("win"):
        v = os.getenv("APPDATA")
        if v:
            return v
    if sys.platform == "darwin":
        return os.path.expanduser("~/Library/Application Support")
    return os.path.expanduser("~/.config")


def _flowpull_settings_path():
    return Path(_flowpull_user_config_root()) / _FLOWPULL_CONFIG_DIR_NAME \
        / _FLOWPULL_CONFIG_SUBDIR_NAME / _FLOWPULL_CONFIG_FILE_NAME


def _load_window_setting(key):
    """Lee un checkbox persistido de la ventana; si falta o falla, su default."""
    default = _FLOWPULL_DEFAULTS[key]
    try:
        cfg = configparser.ConfigParser()
        p = _flowpull_settings_path()
        if p.exists():
            cfg.read(str(p), encoding="utf-8")
        return cfg.getboolean(_FLOWPULL_SECTION, key, fallback=default)
    except Exception as e:
        debug_print(f"[Settings] No se pudo leer {key}: {e}")
        return default


def _save_window_setting(key, value):
    """Guarda un checkbox de la ventana sin pisar las otras claves del INI."""
    _save_window_text(key, "true" if value else "false")


def _load_window_text(key):
    """Lee un valor de texto de la ventana; None si nunca se guardo."""
    try:
        cfg = configparser.ConfigParser()
        p = _flowpull_settings_path()
        if p.exists():
            cfg.read(str(p), encoding="utf-8")
        return cfg.get(_FLOWPULL_SECTION, key, fallback=None)
    except Exception as e:
        debug_print(f"[Settings] No se pudo leer {key}: {e}")
        return None


def _save_window_text(key, value):
    """Guarda un valor de la ventana sin pisar las otras claves del INI."""
    try:
        p = _flowpull_settings_path()
        cfg = configparser.ConfigParser()
        if p.exists():
            cfg.read(str(p), encoding="utf-8")
        if not cfg.has_section(_FLOWPULL_SECTION):
            cfg.add_section(_FLOWPULL_SECTION)
        cfg.set(_FLOWPULL_SECTION, key, str(value))
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(str(p), "w", encoding="utf-8") as fh:
            cfg.write(fh)
        debug_print(f"[Settings] {key}={value} guardado en {p}")
    except Exception as e:
        debug_print(f"[Settings] No se pudo guardar {key}: {e}")


def _load_keep_on_top():
    return _load_window_setting("keep_on_top")


def _save_keep_on_top(value):
    _save_window_setting("keep_on_top", value)


def fix_colorspaces_si_proyecto_managed():
    """Corre Fix Colorspaces al terminar el Pull, solo si el proyecto esta color managed.

    POR QUE ACA: el Pull cambia clips a su version mas alta
    (`HieroOperations.change_to_highest_version`), y en Hiero una `Version` distinta es
    OTRO Clip, con su propio color transform. O sea que cada bump de version devuelve al
    clip al espacio que traiga el archivo y deshace lo que ya se habia corregido.
    Dispararlo al final del Pull es lo que mantiene el timeline consistente sin que haya
    que acordarse de apretar el boton despues de cada pull.

    Es la MISMA funcion que usa el boton del Edit Panel (`run_if_color_managed`), no una
    copia: si el proyecto no esta color managed no hace nada, y en particular NO cae al
    barrido viejo de rec709, que como efecto secundario de un pull seria una sorpresa fea.
    La pasada de MXF (`pasar_mxf_a_video_range`) si corre siempre: solo toca MXF.

    🔴 NO abre grupo de undo, a proposito. Este camino YA corre dentro del
    `project.beginUndo("Run External Script")` que abre `FPT_Hiero()`.
    Abrir otro lo anidaria, que es justo lo que el repo evita ("El undo lo maneja el
    propio script, para no anidar bloques", LGA_NKS_Edit_Panel.py). Asi el Ctrl+Z deshace
    el Pull entero -versiones y colorspaces- como una sola operacion, que es lo que el
    usuario hizo.

    Corre en el hilo principal, que es donde ya corre `update_table()`: toca la API de
    Hiero y no puede salir de ahi.

    Nada de esto puede voltear el Pull: el import es diferido -el modulo vive en la
    carpeta hermana del Edit Panel- y cualquier fallo se loguea y se sigue.
    """
    fixcs = None
    try:
        edit_panel_dir = Path(__file__).parent.parent / "LGA_NKS_Edit_Panel_py"
        if edit_panel_dir.exists() and str(edit_panel_dir) not in sys.path:
            sys.path.insert(0, str(edit_panel_dir))
        import LGA_NKS_FixColorspaces as fixcs

        corrio = fixcs.run_if_color_managed()
        debug_print(f"Fix Colorspaces post-pull: proyecto managed={corrio}")
        # Los MXF (Video Range y Rec.709) van managed o no: un bump de version trae
        # un Clip nuevo en Full Range, que se ve lavado.
        fixcs.pasar_mxf_a_video_range()
    except Exception as e:
        debug_print(f"Fix Colorspaces post-pull fallo (el pull sigue igual): {e}")
    finally:
        # En el finally y no al final del try: si algo tira ANTES de terminar, las lineas
        # que ya se acumularon tienen que llegar igual al log, que es de donde sale el
        # diagnostico.
        if fixcs is not None:
            try:
                fixcs.volcar_log()
            except Exception:
                pass


def _resolve_shot_for_keyshot(file_path):
    """(proyecto, shot_code) de un clip, con el mismo parseo que usa el Pull."""
    base_name = clean_base_name(os.path.basename(file_path))
    project_name = extract_project_name_from_path(file_path) or extract_project_name(
        base_name
    )
    shot_code = extract_shot_code(base_name)
    if not project_name or not shot_code:
        return None
    return project_name, shot_code


@fixed_context()
def pintar_markers_keyshot(stats_db_paths):
    """Reconstruye los markers rojos de keyshot del timeline activo.

    Corre en CADA Pull, haya cambios o no, sobre el timeline entero (no solo
    la seleccion): borra los markers rojos y los vuelve a poner donde estan hoy
    los clips de cada shot keyshot de PipeSync. Detalle en
    LGA_NKS_Shared/LGA_NKS_KeyshotMarkers.py y docs/Docu_Keyshot_Markers.md.

    Sin undo propio por lo mismo que fix_colorspaces_si_proyecto_managed: el
    Pull ya corre dentro del beginUndo de FPT_Hiero(). Nada de esto puede
    voltear el Pull: cualquier fallo se loguea y se sigue.
    """
    try:
        import importlib
        import LGA_NKS_Shared.LGA_NKS_KeyshotMarkers as keyshot_markers

        # El panel recarga este modulo en cada Pull, pero no los que importa:
        # sin el reload, un cambio en KeyshotMarkers no entra hasta reiniciar
        # NKS, y un Pull nuevo contra el modulo viejo falla por la firma
        # (paso el 2026-12-03 con task_tracks). Recargarlo cuesta nada.
        importlib.reload(keyshot_markers)

        keyshot_markers.rebuild_keyshot_markers(
            hiero.ui.activeSequence(),
            stats_db_paths,
            _resolve_shot_for_keyshot,
            log=debug_print,
            undo=False,
            # Tracks EXR de task y sus Rev ("_comp_" -> "_compRev_"): el lugar
            # del shot sale de ahi; los plates se reusan bajo otros shots.
            task_tracks=list(TASK_EXR_TRACKS)
            + [t[:-1] + "Rev_" for t in TASK_EXR_TRACKS],
        )
    except Exception as e:
        debug_print(f"[Keyshot] Markers post-pull fallaron (el pull sigue igual): {e}")


def _shots_not_found_message(not_found, sg_manager, max_names=8):
    """Texto del cartel cuando ningun shot del timeline esta en la DB.

    Distingue los dos motivos, porque se arreglan distinto: si el proyecto no
    esta en la DB falta sincronizar su app; si esta, el nombre que se leyo del
    archivo no coincide, y sincronizar no cambia nada. Por eso muestra
    los nombres que se buscaron.
    """
    projects = sorted({project for project, _shot in not_found if project})
    missing = []
    for project in projects:
        exists = sg_manager.project_exists(project)
        if exists is None:
            missing = None
            break
        if not exists:
            missing.append(project)

    text = (
        f"None of the {len(not_found)} timeline shot(s) were found in "
        f"{sg_manager.app_label}.\n\n"
    )
    if missing:
        apps = " and ".join(sorted({sg_manager.app_label_of(name) for name in missing}))
        return text + (
            f"Project {', '.join(missing)} is not on this computer yet. "
            f"Open {apps} and sync."
        )
    if missing is None:
        return text + (
            "The local data may not be synced, or the project/shot names may not match."
        )

    names = [shot for _project, shot in not_found]
    listed = "\n".join(f"  •  {name}" for name in names[:max_names])
    if len(names) > max_names:
        listed += f"\n  …and {len(names) - max_names} more"
    return text + (
        "The project is there, so this is not a sync problem: the shot names "
        "read from the files don't match.\n\n"
        f"Searched for:\n{listed}"
    )


class _ShiftSoloFilter(QtCore.QObject):
    """Shift+click en el checkbox de un estado lo deja SOLO (apaga el resto).

    Copia del CheckboxEventFilter del filtro de Tasks de PipeSync, sin la otra
    mitad (Shift+click sobre el unico prendido volvia a prender todos): Lega no
    quiere nunca "todos" desde el Shift. Se consume el press, asi que el
    release no llega a togglear el checkbox.
    """

    def __init__(self, popup):
        super(_ShiftSoloFilter, self).__init__(popup)
        self._popup = popup

    def eventFilter(self, obj, event):
        if event.type() in (
            QtCore.QEvent.MouseButtonPress,
            QtCore.QEvent.MouseButtonDblClick,
        ) and (event.modifiers() & Qt.ShiftModifier):
            code = obj.property("lgaStatusCode")
            if code:
                self._popup.solo_status(str(code))
                return True
        return super(_ShiftSoloFilter, self).eventFilter(obj, event)


class _RowCheckBox(QtWidgets.QCheckBox):
    """Checkbox del popup que se toglea con un click en todo su ancho.

    El de Qt solo acepta el click sobre el cuadrito y el texto; en el popup el
    checkbox se estira hasta la cantidad y un click en ese hueco no hacia nada.
    """

    def hitButton(self, pos):
        return self.rect().contains(pos)


class StatusFilterPopup(QtWidgets.QFrame):
    """Popup del icono de filtro: la ventanita de Tasks de PipeSync.

    Arriba los dos atajos (Only in review, Only for me), que pisan la lista;
    abajo los estados del contexto con su color y cuantas filas del Pull hay en
    cada uno. Como en PipeSync, nada se aplica hasta Apply: cerrar el popup sin
    Apply descarta lo tocado.

    Es una ventana Qt.Popup hija del Pull: se cierra sola al hacer click afuera,
    y al ser ventana "owned" queda arriba del Pull aunque este sea topmost.
    """

    def __init__(self, owner, codes, checked, counts, review_codes, my_codes, on_apply):
        super(StatusFilterPopup, self).__init__(owner, Qt.Popup)
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        self.setObjectName("pullStatusFilter")
        self._codes = list(codes)
        self._review_set = set(review_codes)
        self._my_set = set(my_codes)
        self._on_apply = on_apply
        self._checks = {}

        # Style.FORM pinta todo en WINDOW; las filas y sus hijos van
        # transparentes para que el hover de la fila se vea entero.
        self.setStyleSheet(
            Style.FORM
            + "QFrame#pullStatusFilter { border: 1px solid %(border)s; }"
            " QWidget#pullFilterRow { background: transparent;"
            " border-radius: %(radius)dpx; }"
            " QWidget#pullFilterRow:hover { background-color: %(hover)s; }"
            " QWidget#pullFilterRow QCheckBox, QWidget#pullFilterRow QLabel"
            " { background: transparent; }"
            " QLabel#pullFilterCount { color: %(count)s; }"
            " QFrame#pullFilterCountBar { background-color: %(bar)s; }"
            " QFrame#pullFilterLine { background-color: %(bar)s; }"
            % {
                "border": UIColor.BORDER_STRONG,
                "radius": Metric.RADIUS_SMALL,
                "hover": UIColor.SURFACE_HOVER,
                "count": UIColor.TEXT_DIM,
                "bar": UIColor.BORDER_STRONG,
            }
        )
        layout = QVBoxLayout(self)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(0)

        self.only_review_chk = self._add_row(layout, "Only in review", None, None)
        set_custom_tooltip(self.only_review_chk, _tooltip("only_in_review"))
        self.only_review_chk.setEnabled(bool(self._review_set))
        self.only_review_chk.clicked.connect(self._on_only_review_clicked)
        self.only_me_chk = self._add_row(layout, "Only for me", None, None)
        if self._my_set:
            set_custom_tooltip(self.only_me_chk, _tooltip("only_for_me"))
        else:
            self.only_me_chk.setEnabled(False)
            set_custom_tooltip(self.only_me_chk, _tooltip("only_for_me_off"))
        self.only_me_chk.clicked.connect(self._on_only_me_clicked)

        layout.addWidget(self._make_line())
        title = QtWidgets.QLabel("New Status")
        title.setStyleSheet(
            "QLabel { color: %s; padding: 2px 8px 4px 8px; %s }"
            % (UIColor.TEXT_STRONG, semibold_css())
        )
        layout.addWidget(title)

        shift_filter = _ShiftSoloFilter(self)
        group = None
        for code in self._codes:
            g = _status_group(code)
            if group is not None and g != group:
                layout.addWidget(self._make_line())
            group = g
            info = get_status_info(code)
            name = info[0] if info else code
            color = info[1] if info else UIColor.TEXT_DIM
            chk = self._add_row(layout, name, color, counts.get(code, 0))
            chk.setProperty("lgaStatusCode", code)
            # El valor va antes de conectar: _sync_presets usa apply_btn, que
            # se crea despues.
            chk.setChecked(code in checked)
            chk.installEventFilter(shift_filter)
            set_custom_tooltip(chk, _tooltip("status_filter_row"))
            self._checks[code] = chk

        layout.addSpacing(8)
        self.apply_btn = QtWidgets.QPushButton("Apply")
        self.apply_btn.setStyleSheet(Style.BTN_PRIMARY)
        self.apply_btn.clicked.connect(self._apply)
        layout.addWidget(self.apply_btn)

        for chk in self._checks.values():
            chk.toggled.connect(self._on_status_check_toggled)
        self._sync_presets()
        self.setMinimumWidth(235)
        apply_ui_font(self)

    # -- armado ---------------------------------------------------------------
    def _make_line(self):
        holder = QtWidgets.QWidget()
        # Sin hoja propia: una regla "background" aca le ganaria a la del
        # popup y dejaria la linea transparente. El fondo ya es el del popup.
        h = QVBoxLayout(holder)
        h.setContentsMargins(8, 5, 8, 5)
        line = QtWidgets.QFrame()
        line.setObjectName("pullFilterLine")
        line.setFixedHeight(1)
        h.addWidget(line)
        return holder

    def _add_row(self, layout, text, color, count):
        """Fila del popup: [punto de color] checkbox [| cantidad]."""
        row = QtWidgets.QWidget()
        row.setObjectName("pullFilterRow")
        row.setAttribute(Qt.WA_StyledBackground, True)
        row.setAttribute(Qt.WA_Hover, True)
        h = QtWidgets.QHBoxLayout(row)
        h.setContentsMargins(8, 4, 8, 4)
        h.setSpacing(6)
        if color:
            dot = QtWidgets.QFrame()
            dot.setFixedSize(14, 14)
            # El color del estado es DATA (el mismo de la celda New Status).
            # El borde fino hace visible el negro de Not ready sobre el fondo.
            dot.setStyleSheet(
                "QFrame { background-color: %s; border: 1px solid %s;"
                " border-radius: 7px; }" % (color, UIColor.BORDER_HOVER)
            )
            h.addWidget(dot)
        chk = _RowCheckBox(text)
        chk.setProperty("lgaLabeled", True)
        h.addWidget(chk, 1)
        if count is not None:
            bar = QtWidgets.QFrame()
            bar.setObjectName("pullFilterCountBar")
            bar.setFixedSize(1, 11)
            h.addWidget(bar)
            label = QtWidgets.QLabel(str(count))
            label.setObjectName("pullFilterCount")
            label.setMinimumWidth(22)
            h.addWidget(label)
        layout.addWidget(row)
        return chk

    # -- logica ---------------------------------------------------------------
    def checked_codes(self):
        return {code for code, chk in self._checks.items() if chk.isChecked()}

    def _set_checked(self, codes):
        for code, chk in self._checks.items():
            chk.blockSignals(True)
            chk.setChecked(code in codes)
            chk.blockSignals(False)
        self._sync_presets()

    def solo_status(self, code):
        """Shift+click: solo ese estado."""
        debug_print(f"[StatusFilter] Shift+click: solo '{code}'")
        self._set_checked({code})

    def _on_only_review_clicked(self, on):
        self._apply_preset(self._review_set, on)

    def _on_only_me_clicked(self, on):
        self._apply_preset(self._my_set, on)

    def _on_status_check_toggled(self, _on=False):
        self._sync_presets()

    def closeEvent(self, event):
        self._on_apply = None
        self._checks.clear()
        super(StatusFilterPopup, self).closeEvent(event)

    def _apply_preset(self, preset, on):
        """Only in review / Only for me: pisan la lista. Apagarlos muestra todo."""
        self._set_checked(set(preset) if on else set(self._codes))

    def _sync_presets(self):
        """Cada atajo queda tildado solo si la lista es exactamente la suya.

        Asi los dos nunca estan prendidos juntos, y tocar un estado a mano
        apaga el atajo que ya no describe lo que se ve.
        """
        current = self.checked_codes()
        for chk, preset in (
            (self.only_review_chk, self._review_set),
            (self.only_me_chk, self._my_set),
        ):
            chk.blockSignals(True)
            chk.setChecked(bool(preset) and current == preset)
            chk.blockSignals(False)
        # Sin ningun estado no hay nada que ver: Apply no tiene sentido.
        self.apply_btn.setEnabled(bool(current))

    def _apply(self):
        codes = self.checked_codes()
        callback = self._on_apply
        self.close()
        if callback:
            callback(codes)

    def popup_under(self, button):
        """Abre el popup bajo el boton, alineado a su borde derecho y adentro
        de la pantalla."""
        self.adjustSize()
        anchor = button.mapToGlobal(QtCore.QPoint(button.width(), button.height() + 2))
        x = anchor.x() - self.width()
        y = anchor.y()
        screen = QtGui.QGuiApplication.screenAt(anchor) or QApplication.primaryScreen()
        area = screen.availableGeometry()
        x = max(area.left(), min(x, area.right() - self.width()))
        if y + self.height() > area.bottom():
            y = max(area.top(), button.mapToGlobal(QtCore.QPoint(0, 0)).y() - self.height() - 2)
        self.move(x, y)
        self.show()


class GUI_Table(QtWidgets.QDialog):
    def __init__(self, sg_manager, parent=None):
        super(GUI_Table, self).__init__(parent)
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        # Igual que la Transcode Queue del Import Shot: QDialog no modal. Esto evita
        # el parpadeo/minimizado al re-aplicar window flags que sufre un QWidget pelado.
        self.setModal(False)
        self.sg_manager = sg_manager
        self._closing = False
        self._filter_popup = None
        self.row_background_colors = (
            []
        )  # Lista para almacenar listas de colores de fondo por fila
        self.row_navigation_data = []
        self.hiero_ops = None
        # Datos para el titulo (ProjectName / SeqNumber). Se completan al procesar.
        self.detected_project_name = ""
        self.detected_seq_name = ""
        # Estado del "Keep this window on top" (persistido en INI)
        self._keep_on_top = _load_keep_on_top()
        # Codigos de review del usuario, para "Only for me". Mismo usuario que
        # usa HieroOperations para marcar las filas de review propias.
        self._my_review_codes = _current_user_review_status_codes()
        # Filtro de estados (popup del icono): estados del contexto activo y
        # los que se ven, persistidos por contexto.
        self._filter_mode = get_context_mode()
        self._filter_codes = _status_filter_codes(self._filter_mode)
        self._filter_review = set(_status_filter_review_codes(self._filter_mode))
        self._filter_mine = {
            c for c in self._filter_codes if c in self._my_review_codes
        }
        self._status_filter = self._load_status_filter()
        # Keyshots, leidos al agregar la primera fila. La base se elige aca: la
        # ventana sigue abierta despues del Pull.
        self._keyshot_set = None
        self._stats_db_paths = sg_manager.stats_db_paths()
        self.initUI()
        register_flow_pull_window(self)
        self.last_selected_index = (
            None  # Guardar el indice de la ultima fila seleccionada
        )

    def set_data_note(self, note):
        """Lo que hay que saber de los datos contra los que se comparo, o ""."""
        self._data_note = note
        self.data_note_label.setText(note)
        self.data_note_label.setVisible(bool(note))

    def _with_data_note(self, text):
        return f"{text}\n\n{self._data_note}" if self._data_note else text

    def set_hiero_ops(self, hiero_ops):
        self.hiero_ops = hiero_ops  # Assign instance of HieroOperations
        self.update_table()  # Now you can check for changes and display the table

    def update_table(self):
        if self.hiero_ops:
            self.table.setRowCount(0)
            self.row_background_colors = []
            self.row_navigation_data = []
            delegate = ColorMixDelegate(
                self.table,
                self.row_background_colors,
                self._row_is_keyshot,
                is_mismatch_row=self._row_is_version_mismatch,
            )
            self.table.setItemDelegate(delegate)
            changes_exist = self.hiero_ops.process_selected_clips(
                self.table, self.sg_manager
            )
            # Los shots de un proyecto que no se pudo leer nunca faltan en silencio.
            unread = self.sg_manager.unread_note()
            missing = ""
            if self.hiero_ops.shots_found_in_db:
                missing = self.sg_manager.missing_note(self.hiero_ops.shots_not_found_names)
            if unread or missing:
                debug_print(f"Shots sin leer:\n{unread}\n{missing}")
                self.set_data_note(
                    "\n".join(filter(None, (unread, missing, self._data_note)))
                )

            # El Pull acaba de cambiar clips de version, y cada version nueva es otro
            # Clip con su propio color transform. Ver fix_colorspaces_si_proyecto_managed.
            # Solo si el Pull efectivamente cambio algo: `changes_made` se prende
            # cuando encuentra una diferencia con Flow, que es la condicion previa a un
            # bump de version. Sin cambios no hay version nueva, y sin version nueva no
            # hay colorspace que reparar: barrer el timeline entero en cada pull que no
            # toca nada es costo puro.
            if changes_exist:
                fix_colorspaces_si_proyecto_managed()

            # Markers rojos de keyshot: siempre, haya cambios o no. Un shot que
            # se movio en el timeline o cambio su flag en PipeSync no es un
            # "cambio" para el Pull, y el marker igual tiene que quedar bien.
            _t_keyshot = time.perf_counter()
            if unread:
                # Rehacerlos sin saber de esos shots les sacaria los que ya tienen.
                debug_print("[Keyshot] Hay shots sin leer: no se tocan los markers")
            else:
                pintar_markers_keyshot(self.sg_manager.stats_db_paths())
            _pull_stats["keyshot_s"] = time.perf_counter() - _t_keyshot
            debug_print(f"[Handles] fin Pull: {_handles_log_text()}")
            _write_pull_history()
            self._changes_exist = changes_exist

    def show_results(self):
        """Muestra la ventana, o el cartel que corresponda, de un Pull ya aplicado."""
        if self.hiero_ops:
            changes_exist = self._changes_exist

            def show_pull_results():
                self.update_title()
                self.apply_review_filter()
                self.adjust_window_size()
                self.show()
                self.snap_to_right()
                # Estado inicial de "always on top" via Win32. Se difiere con
                # singleShot(0) para que corra DESPUES de que Qt termine de procesar
                # el show (si no, Qt reposiciona la ventana y pisa el topmost).
                if sys.platform.startswith("win"):
                    QtCore.QTimer.singleShot(0, self._apply_initial_topmost)

            def show_shots_not_found_warning():
                try:
                    show_warning(
                        self,
                        f"Shots not found in {self.sg_manager.app_label}",
                        self._with_data_note(
                            _shots_not_found_message(
                                self.hiero_ops.shots_not_found_names, self.sg_manager
                            )
                        ),
                    )
                finally:
                    self._dismiss_hidden_window()

            def show_no_changes_info():
                try:
                    show_info(
                        self,
                        "No Changes",
                        self._with_data_note(
                            "No changes were detected in the selected shots."
                        ),
                    )
                finally:
                    self._dismiss_hidden_window()

            next_action = None
            # Con filas la ventana se abre aunque no haya cambios: lista todos
            # los shots y su filtro es la forma de ver los de un estado.
            if changes_exist or self.table.rowCount() > 0:
                next_action = show_pull_results
            elif (
                self.hiero_ops.shots_found_in_db == 0
                and self.hiero_ops.shots_not_found > 0
            ):
                next_action = show_shots_not_found_warning
            else:
                next_action = show_no_changes_info

            # Aviso de streams CG en la DB sin clip en el timeline. Va antes de
            # la ventana de mismatches: es un aviso puntual y modal, y el resto
            # del flujo sigue igual al cerrarlo.
            missing_cg = getattr(self.hiero_ops, "missing_cg_streams", [])
            if missing_cg:
                lines = "\n".join(
                    f"  •  {shot_code}   (latest: {code})"
                    for shot_code, code in missing_cg
                )
                show_warning(
                    self,
                    "CG Shots Without a Clip",
                    (
                        "These shots have published CG versions but no clip in a "
                        f"{TRACK_cg_EXR} track of the timeline:\n\n"
                        f"{lines}\n\n"
                        f"Import the latest version to a {TRACK_cg_EXR} track to see it "
                        "and pull it."
                    ),
                )

            def run_next_action():
                if not _is_widget_alive(self) or getattr(self, "_closing", False):
                    return
                if next_action:
                    next_action()

            task_mismatches = getattr(self.hiero_ops, "task_mismatches", [])
            if task_mismatches:
                try:
                    dialog = show_task_mismatch_warning(task_mismatches)
                    if dialog and next_action:
                        dialog.closed.connect(run_next_action)
                    elif next_action:
                        run_next_action()
                except Exception as e:
                    debug_print(f"Error mostrando ventana de task mismatch: {e}")
                    if next_action:
                        run_next_action()
            elif next_action:
                run_next_action()

    def add_color_to_background_list(self, row_colors):
        """Agrega una lista de colores de fondo para una nueva fila."""
        self.row_background_colors.append(row_colors)

    def add_navigation_data(self, nav_data):
        """Guarda los datos necesarios para navegar al clip de una fila."""
        self.row_navigation_data.append(nav_data or {})

    def _text_color_for_background(self, color_hex):
        color = QColor(color_hex)
        luminance = 0.299 * color.red() + 0.587 * color.green() + 0.114 * color.blue()
        return "#ffffff" if luminance < 128 else "#000000"

    def _item_background_name(self, item, fallback="#8a8a8a"):
        if not item:
            return fallback
        color = item.background().color()
        if color.isValid():
            return color.name()
        return fallback

    def _row_matches_push(self, row, clip, file_path, shot_code, task_name):
        nav_data = self.row_navigation_data[row] if row < len(self.row_navigation_data) else {}

        if clip and nav_data.get("clip") is clip:
            return True

        normalized_file_path = _normalize_path_for_match(file_path)
        normalized_nav_path = _normalize_path_for_match(nav_data.get("file_path"))
        if normalized_file_path and normalized_nav_path:
            return normalized_file_path == normalized_nav_path

        if clip and _clip_matches_navigation_data(clip, nav_data):
            return True

        nav_shot = nav_data.get("shot_code")
        nav_task = normalize_task_name(nav_data.get("task_name")) if nav_data.get("task_name") else None
        if shot_code and task_name and nav_shot and nav_task:
            return nav_shot == shot_code and nav_task == normalize_task_name(task_name)

        return False

    def _apply_status_item(self, item, text, color_hex):
        item.setText(f" {text.strip()} ")
        item.setBackground(QBrush(QColor(color_hex)))
        item.setForeground(QBrush(QColor(self._text_color_for_background(color_hex))))
        item.setTextAlignment(Qt.AlignCenter)

    def update_row_after_push(
        self,
        clip=None,
        file_path=None,
        shot_code=None,
        task_name=None,
        status_name=None,
        status_color=None,
        status_code=None,
    ):
        if not status_name or not status_color:
            return False

        for row in range(self.table.rowCount()):
            if not self._row_matches_push(row, clip, file_path, shot_code, task_name):
                continue

            prev_status_item = self.table.item(row, 5)
            new_status_item = self.table.item(row, 6)
            if not prev_status_item or not new_status_item:
                return False

            old_new_status = new_status_item.text().strip()
            old_new_color = self._item_background_name(
                new_status_item,
                self.row_background_colors[row][6]
                if row < len(self.row_background_colors)
                and len(self.row_background_colors[row]) > 6
                else "#8a8a8a",
            )

            self._apply_status_item(prev_status_item, old_new_status, old_new_color)
            self._apply_status_item(new_status_item, status_name, status_color)

            if row < len(self.row_navigation_data):
                self.row_navigation_data[row]["status_code"] = status_code

            if row < len(self.row_background_colors):
                while len(self.row_background_colors[row]) <= 6:
                    self.row_background_colors[row].append("#8a8a8a")
                self.row_background_colors[row][5] = old_new_color
                self.row_background_colors[row][6] = status_color

            self.table.viewport().update()
            debug_print(
                f"Fila Pull actualizada tras Push: row={row} "
                f"previous='{old_new_status}' new='{status_name}'"
            )
            return True

        return False

    # Fila cliqueada que todavia no se atendio, y task (en una tupla) del Shot
    # Info que falta abrir.
    _clicked_row = None
    _pending_shot_info = None
    _navigating = False

    def navigate_to_table_row(self, row, column=None):
        """Anota la fila. Con varios clicks seguidos siempre queda la ultima."""
        scheduled = self._clicked_row is not None
        self._clicked_row = row
        if not scheduled:
            QtCore.QTimer.singleShot(0, self._navigate_to_clicked_row)

    def _navigate_to_clicked_row(self):
        if not _is_widget_alive(self) or getattr(self, "_closing", False):
            return
        if _mouse_clicks_waiting():
            # Los clicks hechos mientras Nuke estaba ocupado entran primero.
            QtCore.QTimer.singleShot(0, self._navigate_to_clicked_row)
            return
        from LGA_NKS_Shared.LGA_NKS_TimelineChange import in_progress

        if in_progress() or self._navigating:
            # Click hecho durante un cambio de timeline. Espera tambien a que termine la
            # navegacion que lo pidio: si entrara en el medio, esa la pisaria al seguir.
            QtCore.QTimer.singleShot(50, self._navigate_to_clicked_row)
            return
        row, self._clicked_row = self._clicked_row, None
        if row < 0 or row >= len(self.row_navigation_data):
            debug_print(f"Fila sin datos de navegacion: {row}")
            return
        nav_data = self.row_navigation_data[row]
        opens = self._row_opens_shot_info(nav_data)
        # Con Shot Info el foco termina en el Pull: no hace falta pasarlo por NKS.
        self._navigating = True
        try:
            navigated = navigate_to_pull_result(nav_data, keep_focus=opens)
        finally:
            self._navigating = False
        if navigated:
            self._pending_shot_info = (nav_data.get("task_name"),) if opens else None
        if self._pending_shot_info is not None:
            # En el ciclo siguiente: el cuadro nuevo se ve antes que el texto, y son
            # dos pausas cortas en vez de una larga.
            QtCore.QTimer.singleShot(0, self._open_pending_shot_info)

    def _row_opens_shot_info(self, nav_data):
        """True si el checkbox Shot Info esta prendido (vale para cualquier fila)."""
        if open_shot_info_on_review is None:
            return False
        opens = self.shot_info_chk.isChecked()
        debug_print(
            f"Click en fila: status_code='{nav_data.get('status_code')}' abre Shot Info={opens}"
        )
        return opens

    def _open_pending_shot_info(self):
        if not _is_widget_alive(self) or getattr(self, "_closing", False):
            return
        if self._clicked_row is not None:
            return  # hay otra fila esperando: esa navegacion lo vuelve a pedir
        if _mouse_clicks_waiting():
            QtCore.QTimer.singleShot(0, self._open_pending_shot_info)
            return
        pending, self._pending_shot_info = self._pending_shot_info, None
        if pending is not None:
            self._open_shot_info(pending[0])

    def _dismiss_hidden_window(self):
        if getattr(self, "_closing", False):
            return
        if _is_widget_alive(self):
            try:
                self.close()
            except Exception:
                pass
            if not getattr(self, "_closing", False):
                self._cleanup_on_close()
            if _is_widget_alive(self):
                try:
                    self.deleteLater()
                except Exception:
                    pass

    def _apply_initial_topmost(self):
        if _is_widget_alive(self):
            self._set_topmost_native(self._keep_on_top)

    def _on_shot_info_toggled(self, checked):
        _save_window_setting("shot_info", checked)

    def _on_keep_on_top_state_changed(self, _state=0):
        self._set_keep_on_top(self.keep_on_top_chk.isChecked())

    def _on_download_button_clicked(self, _checked=False):
        btn = self.sender()
        if btn is None:
            return
        row = btn.property("lgaRow")
        if row is not None:
            self.download_row_clip(int(row))

    def _open_shot_info(self, task_name):
        """Abre el Shot Info de la fila sin sacarle el foco al Pull.

        La ventana se muestra sin activarse; ademas el Pull se reactiva por si
        la navegacion de la fila (cambio de secuencia, zoom) movio el foco.
        """
        open_shot_info_on_review("Pull", task_name=task_name)
        self.activateWindow()

    def set_download_cell(self, row, flow_version, nks_version):
        """Convierte la celda de descarga de la fila en un boton.

        La celda entera es el boton: no hay caja adentro, el hover ilumina la
        celda completa. El fondo lo pinta el ITEM de la celda (violeta de
        accion si el timeline esta atrasado respecto de Flow, como v_NKS) y el
        boton es transparente salvo en el hover: asi la fila seleccionada
        aclara esta celda igual que a v_NKS, porque las dos pasan por el
        ColorMixDelegate. En los dos casos baja la ultima. El boton se come el
        click, asi que no selecciona la fila ni navega al clip: es la unica
        celda que hace algo distinto de eso.
        """
        outdated = flow_version > nks_version
        item = QTableWidgetItem("")
        item.setFlags(Qt.ItemIsEnabled | Qt.ItemIsSelectable)
        if outdated:
            item.setBackground(QBrush(QColor(UIColor.ACCENT)))
        self.table.setItem(row, _COL_DOWNLOAD, item)

        button = QtWidgets.QPushButton()
        button.setMinimumWidth(_DOWNLOAD_CELL_MIN_WIDTH)
        button.setCursor(Qt.PointingHandCursor)
        button.setAutoDefault(False)
        button.setFocusPolicy(Qt.NoFocus)
        # BTN_ICON sin la caja: transparente en reposo para dejar ver el fondo
        # de la celda, y su propio hover (SURFACE_HOVER) en el neutro. En el
        # violeta el hover es el de BTN_PRIMARY.
        sheet = (
            Style.BTN_ICON
            + "QPushButton { background-color: transparent; border: none;"
            " border-radius: 0px; padding: 0px; }"
        )
        if outdated:
            sheet += " QPushButton:hover { background-color: %s; }" % UIColor.ACCENT_HOVER
        button.setStyleSheet(sheet)
        if outdated:
            button.setIcon(_download_icon(UIColor.TEXT_ON_ACCENT))
            tip = _tooltip("download_outdated")
        else:
            button.setIcon(_download_icon(UIColor.TEXT))
            tip = _tooltip("download_current")
        button.setIconSize(QtCore.QSize(_DOWNLOAD_GLYPH_SIZE, _DOWNLOAD_GLYPH_SIZE))
        set_custom_tooltip(button, tip.format(flow=flow_version, nks=nks_version))
        # La fila se captura por indice: las filas nunca se borran, solo se
        # ocultan con los filtros, asi que el indice sigue valiendo.
        button.setProperty("lgaRow", row)
        button.clicked.connect(self._on_download_button_clicked)
        self.table.setCellWidget(row, _COL_DOWNLOAD, button)

    def download_row_clip(self, row):
        """Baja la ultima version del clip de una fila.

        Hace lo mismo que el click en Download Clip del panel Flow S3, pero el
        clip sale de la fila y no de la seleccion del timeline. El clip se
        vuelve a buscar en la secuencia (como al navegar) porque el Pull puede
        haberlo cambiado de version despues de armar la fila.
        """
        if row is None or row < 0 or row >= len(self.row_navigation_data):
            debug_print(f"Download Clip: fila sin datos de navegacion: {row}")
            return
        nav_data = self.row_navigation_data[row]
        try:
            clip, _seq = _find_clip_for_navigation(nav_data)
        except Exception as e:
            debug_print(f"Download Clip: error buscando el clip de la fila {row}: {e}")
            clip = nav_data.get("clip")
        if clip is None:
            show_warning(
                self,
                "Clip not found",
                f"Couldn't find the clip for {nav_data.get('shot_code') or 'this row'} "
                "in the timeline.",
            )
            return
        debug_print(
            f"Download Clip: fila {row} shot='{nav_data.get('shot_code')}' "
            f"task='{nav_data.get('task_name')}' ruta='{_safe_clip_file_path(clip)}'"
        )
        if not os.path.exists(_DOWNLOAD_CLIP_SCRIPT):
            show_warning(
                self, "Script not found", f"Missing script:\n{_DOWNLOAD_CLIP_SCRIPT}"
            )
            return
        try:
            import importlib.util

            spec = importlib.util.spec_from_file_location(
                "LGA_NKS_FileManagerS3_DownloadClip", _DOWNLOAD_CLIP_SCRIPT
            )
            if spec is None or spec.loader is None:
                raise ImportError("No se pudo cargar LGA_NKS_FileManagerS3_DownloadClip.py")
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            module.main(download_latest=True, clips=[clip])
        except Exception as e:
            debug_print(f"Download Clip: error al lanzar la descarga: {e}")
            show_warning(self, "Download Clip failed", str(e))

    def initUI(self):
        self.setWindowTitle("Read Nodes EXR Info")
        # Hoja de ventana del pack: fondo, checkboxes y la regla lgaTitle del
        # titulo. La tabla lleva su propia hoja (ver abajo).
        self.setStyleSheet(Style.FORM)
        layout = QVBoxLayout(self)

        # Header: titulo a la izquierda y checkbox "Keep this window on top" a la derecha.
        header_row = QtWidgets.QHBoxLayout()
        header_row.setContentsMargins(0, 0, 0, 0)
        self.title_label = QtWidgets.QLabel("")
        self.title_label.setTextFormat(Qt.RichText)
        self.title_label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        # Tamano y peso los pone la regla QLabel[lgaTitle] de Style.FORM; los
        # colores de proyecto y secuencia van en el rich text de update_title.
        self.title_label.setProperty("lgaTitle", True)
        self.title_label.setStyleSheet("QLabel { padding: 0 4px 4px 4px; }")
        header_row.addWidget(self.title_label, 0, Qt.AlignLeft | Qt.AlignVCenter)
        header_row.addStretch(1)
        # Primero de los checkboxes: Shot Info al hacer click en una fila. Persiste como los filtros, pero
        # no refiltra: solo se guarda.
        self.shot_info_chk = QtWidgets.QCheckBox("Shot Info")
        self.shot_info_chk.setProperty("lgaLabeled", True)
        set_custom_tooltip(self.shot_info_chk, _tooltip("shot_info"))
        self.shot_info_chk.setChecked(_load_window_setting("shot_info"))
        self.shot_info_chk.toggled.connect(self._on_shot_info_toggled)
        header_row.addWidget(self.shot_info_chk, 0, Qt.AlignRight | Qt.AlignVCenter)
        # Aire entre los dos checkboxes.
        header_row.addSpacing(Metric.SPACING * 2)
        self.keep_on_top_chk = QtWidgets.QCheckBox("Keep on top")
        # Checkbox con texto: lgaLabeled le da aire entre el cuadrito y la
        # etiqueta (el default de la hoja del pack es spacing 0)
        self.keep_on_top_chk.setProperty("lgaLabeled", True)
        self.keep_on_top_chk.setChecked(bool(self._keep_on_top))
        self.keep_on_top_chk.stateChanged.connect(self._on_keep_on_top_state_changed)
        header_row.addWidget(self.keep_on_top_chk, 0, Qt.AlignRight | Qt.AlignVCenter)
        # El filtro va ultimo, a la derecha de los checkboxes. Es un icono que
        # abre el popup de estados (el de Tasks de PipeSync) y reemplaza a los
        # checkboxes "Only in review" y "Only for me", que viven en el popup.
        header_row.addSpacing(Metric.SPACING * 2)
        self.filter_btn = QtWidgets.QPushButton()
        self.filter_btn.setStyleSheet(Style.BTN_ICON)
        self.filter_btn.setIconSize(QtCore.QSize(_FILTER_ICON_SIZE, _FILTER_ICON_SIZE))
        self.filter_btn.setFixedSize(28, 24)
        self.filter_btn.setCursor(Qt.PointingHandCursor)
        self.filter_btn.clicked.connect(self.open_status_filter)
        header_row.addWidget(self.filter_btn, 0, Qt.AlignRight | Qt.AlignVCenter)
        self._update_filter_button()
        layout.addLayout(header_row)

        self.table = QTableWidget(0, 7, self)
        self.table.setHorizontalHeaderLabels(
            [
                "Shot",
                " Task ",
                " v_Pub ",
                " v_NKS ",
                "",
                " Previous Status ",
                " New Status ",
            ]
        )
        self.table.horizontalHeader().setSectionResizeMode(QHeaderView.ResizeToContents)
        self.table.setSelectionBehavior(QTableWidget.SelectRows)
        self.table.setSelectionMode(QTableWidget.SingleSelection)
        self.table.verticalHeader().setVisible(False)
        self.table.setFocusPolicy(Qt.NoFocus)
        self.table.cellClicked.connect(self.navigate_to_table_row)
        # NO se aplica Style.TABLE: los fondos de las celdas son DATA (colores
        # de estado de Flow) y los pinta el ColorMixDelegate; una regla
        # item:selected con fondo del tema los pisaria justo al seleccionar.
        # Se estila solo el marco, la cabecera y las scrollbars con tokens, y
        # se conserva la seleccion transparente (misma tecnica que el CopyCat
        # Cleaner del ToolPack).
        self.table.setStyleSheet(
            "QTableWidget { background-color: %(surface)s;"
            " border: 1px solid %(border)s;"
            " gridline-color: %(border)s;"
            " color: %(text)s; }"
            " QHeaderView::section { background-color: %(header_bg)s;"
            " color: %(header_fg)s; padding: 4px 8px; border: 0px;"
            " border-bottom: 1px solid %(border_strong)s; font-weight: bold; }"
            " QTableView::item:selected { background-color: transparent; }"
            % {
                "surface": UIColor.SURFACE,
                "border": UIColor.BORDER,
                "border_strong": UIColor.BORDER_STRONG,
                "text": UIColor.TEXT,
                "header_bg": UIColor.SURFACE_HEADER,
                "header_fg": UIColor.TEXT_HEADER,
            }
            + Style.SCROLLBAR
        )
        # Asigna el delegado personalizado
        delegate = ColorMixDelegate(
            self.table,
            self.row_background_colors,
            self._row_is_keyshot,
            is_mismatch_row=self._row_is_version_mismatch,
        )
        self.table.setItemDelegate(delegate)
        # Minimo explicito de 1 px: sin minimo propio Qt usa el minimumSizeHint
        # del scroll area, mas alto que una fila, y una tabla de UNA fila
        # quedaba con aire abajo aunque adjust_window_size calcule justo.
        self.table.setMinimumHeight(1)

        # La tabla y el mensaje de "no hay filas" comparten lugar: un stack y no
        # dos widgets con hide/show, para que el layout tenga siempre los mismos
        # items y el calculo de alto de adjust_window_size no cambie.
        self.results_stack = QtWidgets.QStackedWidget(self)
        self.results_stack.addWidget(self.table)
        self.results_stack.addWidget(self._build_empty_state())
        layout.addWidget(self.results_stack)

        # Con que datos se comparo, si no estan al dia (ver set_data_note).
        self._data_note = ""
        self.data_note_label = QtWidgets.QLabel("")
        self.data_note_label.setWordWrap(True)
        self.data_note_label.setStyleSheet("QLabel { color: %s; }" % UIColor.WARNING_TEXT)
        self.data_note_label.setVisible(False)
        layout.addWidget(self.data_note_label)

        self.setLayout(layout)
        font = QFont()
        font.setBold(True)
        self.table.horizontalHeader().setFont(font)

        # Aplicar flags iniciales segun el estado persistido (sin re-mostrar todavia).
        self._apply_window_flags(initial=True)
        # Fuente del pack en toda la ventana: sin esto se dibuja con la del host.
        apply_ui_font(self)

    def _build_empty_state(self):
        """Caja que reemplaza a la tabla cuando los filtros no dejan filas.

        Mismo fondo y borde que la tabla, para que la ventana no cambie de
        caracter al pasar de una a otra.
        """
        box = QtWidgets.QFrame()
        box.setObjectName("pullEmptyState")
        box.setStyleSheet(
            "QFrame#pullEmptyState { background-color: %s; border: 1px solid %s; }"
            % (UIColor.SURFACE, UIColor.BORDER)
        )
        box_layout = QVBoxLayout(box)
        box_layout.setContentsMargins(
            Metric.WINDOW_MARGIN, Metric.WINDOW_MARGIN,
            Metric.WINDOW_MARGIN, Metric.WINDOW_MARGIN,
        )
        box_layout.setSpacing(4)
        box_layout.addStretch(1)
        self.empty_title = QtWidgets.QLabel("")
        self.empty_title.setAlignment(Qt.AlignCenter)
        self.empty_title.setStyleSheet(
            "QLabel { color: %s; %s }" % (UIColor.TEXT_STRONG, semibold_css())
        )
        self.empty_detail = QtWidgets.QLabel("")
        self.empty_detail.setAlignment(Qt.AlignCenter)
        self.empty_detail.setStyleSheet("QLabel { color: %s; }" % UIColor.TEXT_DIM)
        box_layout.addWidget(self.empty_title)
        box_layout.addWidget(self.empty_detail)
        box_layout.addStretch(1)
        self.empty_state = box
        return box

    # -- filtro de estados ---------------------------------------------------
    def _load_status_filter(self):
        """Estados visibles guardados para este contexto.

        Quien nunca uso el popup arranca como lo tenia con los checkboxes
        viejos: "Only for me" si estaba prendido y hay review propio, si no
        "Only in review" (el default de siempre), y si no, todos.
        """
        codes = set(self._filter_codes)
        raw = _load_window_text(_STATUS_FILTER_KEY.format(mode=self._filter_mode))
        if raw is not None:
            saved = {c.strip() for c in raw.split(",") if c.strip()} & codes
            if saved:
                return saved
        if _load_window_setting("only_for_me") and self._filter_mine:
            return set(self._filter_mine)
        if _load_window_setting("only_in_review") and self._filter_review:
            return set(self._filter_review)
        return codes

    # -- keyshot -------------------------------------------------------------
    def _keyshot_shots(self):
        """(proyecto, shot) en minusculas de los keyshots de PipeSync.

        Se lee una vez por ventana, de la misma DB y con la misma consulta que
        los markers rojos (LGA_NKS_KeyshotMarkers.load_keyshot_shots). Sin DB
        legible queda vacio: la tabla se ve igual, sin rombos.
        """
        if self._keyshot_set is None:
            self._keyshot_set = set()
            try:
                import LGA_NKS_Shared.LGA_NKS_KeyshotMarkers as keyshot_markers

                found = keyshot_markers.load_keyshot_shots(self._stats_db_paths)
                self._keyshot_set = found or set()
                debug_print(f"[Keyshot] {len(self._keyshot_set)} shots keyshot en la DB")
            except Exception as e:
                debug_print(f"[Keyshot] No se pudo leer los keyshots: {e}")
        return self._keyshot_set

    def is_keyshot_file(self, file_path):
        if not file_path:
            return False
        try:
            resolved = _resolve_shot_for_keyshot(file_path)
        except Exception as e:
            debug_print(f"[Keyshot] No se pudo resolver el shot de {file_path}: {e}")
            return False
        if not resolved:
            return False
        key = tuple(str(part).strip().lower() for part in resolved)
        return key in self._keyshot_shots()

    def _row_is_keyshot(self, row):
        if row >= len(self.row_navigation_data):
            return False
        return bool(self.row_navigation_data[row].get("keyshot"))

    def _row_is_version_mismatch(self, row):
        if row >= len(self.row_navigation_data):
            return False
        return bool(self.row_navigation_data[row].get("version_mismatch"))

    def _filter_is_active(self):
        return self._status_filter != set(self._filter_codes)

    def _row_status_code(self, row):
        if row >= len(self.row_navigation_data):
            return ""
        return _normalize_status_code(self.row_navigation_data[row].get("status_code"))

    def _row_passes_filter(self, row):
        """La fila se ve si su New Status esta tildado en el popup.

        Un codigo que el contexto no lista (data vieja o del otro sitio) solo se
        ve con el filtro sin restricciones: no hay casilla que lo prenda.
        """
        code = self._row_status_code(row)
        if code in self._filter_codes:
            return code in self._status_filter
        return not self._filter_is_active()

    def _filter_summary(self):
        if not self._filter_is_active():
            return "all statuses"
        if self._filter_mine and self._status_filter == self._filter_mine:
            return "Only for me"
        if self._filter_review and self._status_filter == self._filter_review:
            return "Only in review"
        names = []
        for code in self._filter_codes:
            if code in self._status_filter:
                info = get_status_info(code)
                names.append(info[0] if info else code)
        return ", ".join(names)

    def _update_filter_button(self):
        active = self._filter_is_active()
        self.filter_btn.setIcon(
            QtGui.QIcon(_FILTER_ICON_ACTIVE if active else _FILTER_ICON)
        )
        refresh_custom_tooltip(
            self.filter_btn,
            _tooltip("status_filter").format(current=_escape_html(self._filter_summary())),
        )

    def open_status_filter(self):
        prev_popup = getattr(self, "_filter_popup", None)
        if prev_popup is not None and _is_widget_alive(prev_popup):
            try:
                prev_popup.close()
                prev_popup.deleteLater()
            except Exception:
                pass
        self._filter_popup = None
        counts = {}
        for row in range(self.table.rowCount()):
            code = self._row_status_code(row)
            counts[code] = counts.get(code, 0) + 1
        self._filter_popup = StatusFilterPopup(
            self,
            self._filter_codes,
            self._status_filter,
            counts,
            self._filter_review,
            self._filter_mine,
            self._on_status_filter_applied,
        )
        self._filter_popup.popup_under(self.filter_btn)

    def _on_status_filter_applied(self, codes):
        """Apply del popup: se guarda (por contexto) y se refiltra."""
        self._status_filter = set(codes) & set(self._filter_codes)
        _save_window_text(
            _STATUS_FILTER_KEY.format(mode=self._filter_mode),
            ",".join(c for c in self._filter_codes if c in self._status_filter),
        )
        self._update_filter_button()
        self.apply_review_filter()
        if self.isVisible():
            # Se ajusta el tamano sin recentrar, para no mover la ventana.
            self.adjust_window_size(recenter=False)

    def apply_review_filter(self):
        """Oculta o muestra filas segun el filtro de estados. Solo vista.

        Se ocultan con setRowHidden y no se sacan: row_navigation_data y
        row_background_colors van por indice de fila, y el Push busca la fila
        a actualizar recorriendo todas.
        Si no queda ninguna fila visible, el stack muestra el mensaje vacio.
        """
        total = self.table.rowCount()
        visibles = 0
        for row in range(total):
            hidden = not self._row_passes_filter(row)
            self.table.setRowHidden(row, hidden)
            if not hidden:
                visibles += 1

        if total and not visibles:
            if self._filter_mine and self._status_filter == self._filter_mine:
                clave = "me"
            elif self._filter_review and self._status_filter == self._filter_review:
                clave = "review"
            else:
                clave = "custom"
            titulo, detalle = _EMPTY_STATE_TEXTS[clave]
            self.empty_title.setText(titulo)
            self.empty_detail.setText(
                detalle.format(n=total, s="" if total == 1 else "s")
            )
            self._show_results_page(self.empty_state)
        else:
            self._show_results_page(self.table)
        debug_print(
            f"Filtro de estados ({self._filter_mode}) = {self._filter_summary()}: "
            f"{visibles}/{total} filas visibles"
        )

    def _show_results_page(self, page):
        """Muestra una pagina del stack y deja que solo ella imponga tamano.

        QStackedWidget toma como minimo el de su pagina MAS grande aunque no se
        vea: con el mensaje vacio de fondo, una tabla de una fila quedaba con
        aire abajo. Las paginas ocultas pasan a Ignored, y el alto minimo del
        mensaje se pone solo mientras se ve, porque un minimo explicito cuenta
        aunque la politica sea Ignored.
        """
        self.empty_state.setMinimumHeight(
            Metric.ROW_HEIGHT * 4 if page is self.empty_state else 0
        )
        Policy = QtWidgets.QSizePolicy
        for i in range(self.results_stack.count()):
            widget = self.results_stack.widget(i)
            if widget is page:
                widget.setSizePolicy(Policy.Expanding, Policy.Expanding)
            else:
                widget.setSizePolicy(Policy.Ignored, Policy.Ignored)
        self.results_stack.setCurrentWidget(page)

    def update_title(self):
        """Setea el titulo ProjectName / SeqNumber con los colores del Import Shot."""
        project = _escape_html(self.detected_project_name) or "?"
        seq = _escape_html(self.detected_seq_name) or "?"
        self.title_label.setText(
            "<span style='color:%s;'>%s</span>"
            " <span style='color:%s;'>/</span> "
            "<span style='color:%s;'>%s</span>"
            % (_TITLE_PROJECT_COLOR, project, _TITLE_SEP_COLOR, _TITLE_SEQ_COLOR, seq)
        )

    def _apply_window_flags(self, initial=False):
        """Define los window flags. Solo se usa para el estado INICIAL (antes del
        primer show), donde setear WindowStaysOnTopHint no produce parpadeo porque
        la ventana todavia no es visible. El TOGGLE en caliente NO pasa por aca:
        usa _set_topmost_native (SetWindowPos) que no recrea la ventana."""
        flags = Qt.Window
        flags |= Qt.WindowMinimizeButtonHint
        flags |= Qt.WindowCloseButtonHint
        # En Windows el "always on top" lo maneja SetWindowPos (sin parpadeo), por eso
        # NO se hornea en los flags. En otras plataformas si, como fallback.
        if self._keep_on_top and not sys.platform.startswith("win"):
            flags |= Qt.WindowStaysOnTopHint
        self.setWindowFlags(flags)
        if not initial:
            self.show()
            self.raise_()

    def _set_topmost_native(self, on):
        """Activa/desactiva 'always on top' via Win32 SetWindowPos.

        setWindowFlags(WindowStaysOnTopHint) destruye y recrea la ventana nativa
        (ese recreate ES el parpadeo). SetWindowPos con HWND_TOPMOST/HWND_NOTOPMOST
        cambia solo el z-order, sin recrear nada -> cero parpadeo, no minimiza ni
        salta de posicion. Solo Windows.

        IMPORTANTE: hay que declarar argtypes. Sin eso, ctypes asume int de 32 bits
        y TRUNCA el HWND de 64 bits (winId), por lo que SetWindowPos apunta a un
        handle invalido y la ventana no se queda on top.
        """
        try:
            user32 = ctypes.windll.user32
            SetWindowPos = user32.SetWindowPos
            SetWindowPos.restype = ctypes.wintypes.BOOL
            SetWindowPos.argtypes = [
                ctypes.wintypes.HWND,  # hWnd
                ctypes.wintypes.HWND,  # hWndInsertAfter
                ctypes.c_int,          # X
                ctypes.c_int,          # Y
                ctypes.c_int,          # cx
                ctypes.c_int,          # cy
                ctypes.wintypes.UINT,  # uFlags
            ]
            HWND_TOPMOST = ctypes.wintypes.HWND(-1)
            HWND_NOTOPMOST = ctypes.wintypes.HWND(-2)
            SWP_NOMOVE = 0x0002
            SWP_NOSIZE = 0x0001
            SWP_NOACTIVATE = 0x0010
            hwnd = int(self.winId())
            ok = SetWindowPos(
                hwnd,
                HWND_TOPMOST if on else HWND_NOTOPMOST,
                0, 0, 0, 0,
                SWP_NOMOVE | SWP_NOSIZE | SWP_NOACTIVATE,
            )
            err = 0 if ok else ctypes.get_last_error()
            debug_print(
                f"[WindowSize] SetWindowPos topmost={on} hwnd={hwnd} ok={bool(ok)} err={err}"
            )
            return bool(ok)
        except Exception as e:
            debug_print(f"[WindowSize] SetWindowPos fallo: {e}")
            return False

    def _set_keep_on_top(self, value, save=True):
        value = bool(value)
        if self._keep_on_top == value:
            if save:
                _save_keep_on_top(value)
            return
        self._keep_on_top = value
        if self.keep_on_top_chk.isChecked() != value:
            self.keep_on_top_chk.blockSignals(True)
            self.keep_on_top_chk.setChecked(value)
            self.keep_on_top_chk.blockSignals(False)
        if save:
            _save_keep_on_top(value)
        # Toggle en caliente: usar SetWindowPos (sin recrear la ventana -> sin
        # parpadeo). Fallback a setWindowFlags solo si no es Windows o falla.
        applied = False
        if sys.platform.startswith("win"):
            applied = self._set_topmost_native(value)
        if not applied:
            geom = self.geometry()
            self._apply_window_flags(initial=False)
            self.setGeometry(geom)
        debug_print(f"[WindowSize] keep_on_top={self._keep_on_top} (native={applied})")

    def mix_colors(self, original_color, mix_color=(88, 88, 88)):
        """Mezcla dos colores RGB."""
        r1, g1, b1 = original_color
        r2, g2, b2 = mix_color
        mixed_color = ((r1 + r2) // 2, (g1 + g2) // 2, (b1 + b2) // 2)
        return mixed_color

    def adjust_window_size(self, recenter=True):
        # Ajustes para cambiar el tamano y posicion de la ventana de acuerdo a la pantalla.
        # recenter=False (Apply del filtro de estados) conserva la posicion y solo
        # corrige si la ventana nueva se sale de la pantalla.
        self.table.horizontalHeader().setStretchLastSection(False)
        self.table.resizeColumnsToContents()
        rows = range(self.table.rowCount())
        room = 0
        if any(self._row_is_keyshot(r) for r in rows):
            room = max(room, _KEYSHOT_CELL_ROOM)
        if any(self._row_is_version_mismatch(r) for r in rows):
            room = max(room, _WARNING_CELL_ROOM)
        if room:
            # Aire para el rombo (derecha) y el warning (izquierda) a los DOS
            # lados: el texto va centrado y sin el aire se les encima.
            self.table.setColumnWidth(
                _COL_NEW_STATUS,
                self.table.columnWidth(_COL_NEW_STATUS) + 2 * room,
            )
        width = self.table.verticalHeader().width() - 30
        for i in range(self.table.columnCount()):
            width += self.table.columnWidth(i) + 20

        layout = self.layout()
        margins = layout.getContentsMargins()  # (left, top, right, bottom)
        layout_hmargins = margins[0] + margins[2]
        layout_vmargins = margins[1] + margins[3]
        spacing = layout.spacing() if layout.spacing() > 0 else 0
        # Gaps entre los items del layout: header, tabla y la linea de datos viejos.
        has_note = bool(self._data_note)
        gaps = (2 if has_note else 1) * spacing

        # El header puede ser mas ancho que la tabla: el ancho final debe
        # contemplarlo para que titulo y checkboxes no queden recortados.
        title_w = self.title_label.sizeHint().width()
        checkbox_w = (
            self.shot_info_chk.sizeHint().width()
            + Metric.SPACING * 2
            + self.keep_on_top_chk.sizeHint().width()
            + Metric.SPACING * 2
            + self.filter_btn.width()
        )
        header_spacing = 12
        min_content_w = title_w + checkbox_w + header_spacing + layout_hmargins
        width = max(width, min_content_w)

        screen_rect = _host_screen_geometry()
        max_width = screen_rect.width() * 0.8
        final_width = min(width, max_width)

        # --- Calculo del alto ---
        # El alto exacto del contenido de la tabla es:
        #   header + suma de las filas + el borde (frame) de la tabla.
        # A eso se le suman: el header (titulo + checkbox), el gap del layout y
        # los margenes verticales del layout que contiene todo.
        # Antes se sumaba un +20 fijo y +4 por fila: ese +4 por fila se acumulaba y
        # sobreestimaba el alto (mas notorio cuantas mas filas), dejando espacio
        # vacio abajo. Buscar "[WindowSize]" en el .log para diagnosticar el calculo.
        header_height = self.table.horizontalHeader().height()
        frame = self.table.frameWidth() * 2
        rows_height = 0
        for i in range(self.table.rowCount()):
            # Las filas que oculta el filtro de estados no ocupan alto.
            if not self.table.isRowHidden(i):
                rows_height += self.table.rowHeight(i)
        header_h = max(
            self.title_label.sizeHint().height(),
            self.keep_on_top_chk.sizeHint().height(),
        )
        content_height = header_height + rows_height + frame
        if self.results_stack.currentWidget() is self.empty_state:
            # Sin filas visibles se ve el mensaje en lugar de la tabla.
            content_height = max(
                self.empty_state.minimumHeight(), self.empty_state.sizeHint().height()
            )
        note_h = 0
        if has_note:
            note_h = self.data_note_label.heightForWidth(int(final_width) - layout_hmargins)
        height = content_height + header_h + gaps + layout_vmargins + note_h
        max_height = screen_rect.height() * 0.8
        final_height = min(height, max_height)

        debug_print(
            f"[WindowSize] rows={self.table.rowCount()} header_h={header_height} "
            f"rows_h={rows_height} frame={frame} top_header_h={header_h} "
            f"gaps={gaps} layout_vmargins={layout_vmargins} "
            f"content_h={content_height} height_calc={height} "
            f"max_height={int(max_height)} final_height={int(final_height)}"
        )

        self.table.horizontalHeader().setStretchLastSection(True)
        self.resize(int(final_width), int(final_height))
        debug_print(
            f"[WindowSize] resize solicitado=({int(final_width)}, {int(final_height)}) "
            f"-> ventana_real={self.width()}x{self.height()} "
            f"tabla_real={self.table.height()} viewport={self.table.viewport().height()}"
        )
        if recenter:
            # Contra el borde derecho de la pantalla de NKS, centrada en alto:
            # el viewer, al centro, queda libre (el Shot Info va a la izquierda).
            # El marco todavia no existe antes del primer show: snap_to_right()
            # vuelve a calcularlo con el marco real despues del show.
            self.move(
                screen_rect.left() + screen_rect.width() - int(final_width),
                screen_rect.top() + (screen_rect.height() - int(final_height)) // 2,
            )
            return
        # Sin recentrar: si al crecer se sale por abajo o por la derecha, se sube
        # o se corre lo justo para que entre en la pantalla.
        frame = self.frameGeometry()
        x = min(frame.x(), screen_rect.right() - frame.width())
        y = min(frame.y(), screen_rect.bottom() - frame.height())
        x = max(x, screen_rect.left())
        y = max(y, screen_rect.top())
        if (x, y) != (frame.x(), frame.y()):
            self.move(x, y)

    def snap_to_right(self):
        """Pega el MARCO de la ventana al borde derecho de la pantalla de NKS.

        Se llama despues del show: recien ahi frameGeometry incluye la barra
        de titulo y los bordes, y el x calculado antes con el ancho del
        contenido dejaba el marco asomando del borde.
        """
        area = _host_screen_geometry()
        frame = self.frameGeometry()
        x = area.left() + area.width() - frame.width()
        y = area.top() + max(0, (area.height() - frame.height()) // 2)
        if (x, y) != (frame.x(), frame.y()):
            self.move(x, y)
        debug_print(
            f"[WindowSize] snap_to_right: area={area.x()},{area.y()} "
            f"{area.width()}x{area.height()} marco={frame.width()}x{frame.height()} "
            f"-> ({x}, {y})"
        )

    def keyPressEvent(self, event):
        """Cierra la ventana cuando se presiona la tecla ESC."""
        if event.key() == Qt.Key_Escape:
            self.close()
        else:
            super(GUI_Table, self).keyPressEvent(event)

    def _cleanup_on_close(self):
        if getattr(self, "_closing", False):
            return
        self._closing = True
        unregister_flow_pull_window(self)
        popup = getattr(self, "_filter_popup", None)
        self._filter_popup = None
        if popup is not None and _is_widget_alive(popup):
            try:
                popup.close()
            except Exception:
                pass
            if _is_widget_alive(popup):
                try:
                    popup.deleteLater()
                except Exception:
                    pass
        self.row_navigation_data.clear()
        self.row_background_colors.clear()
        if hasattr(self, "table") and _is_widget_alive(self.table):
            try:
                self.table.setRowCount(0)
            except Exception:
                pass
        ops = getattr(self, "hiero_ops", None)
        self.hiero_ops = None
        if ops is not None:
            try:
                if hasattr(ops, "_mismatch_tags"):
                    ops._mismatch_tags = {}
                if hasattr(ops, "task_mismatches"):
                    ops.task_mismatches = []
                if hasattr(ops, "_disk_max_version_cache"):
                    ops._disk_max_version_cache.clear()
                ops.gui_table = None
                ops.sg_manager = None
            except Exception:
                pass
        if self.sg_manager:
            self.sg_manager.close()
            self.sg_manager = None
        if globals().get("window") is self:
            globals()["window"] = None
            globals()["hiero_ops"] = None

    def closeEvent(self, event):
        self._cleanup_on_close()
        super(GUI_Table, self).closeEvent(event)


class ColorMixDelegate(QStyledItemDelegate):
    def __init__(
        self,
        table_widget,
        background_colors,
        is_keyshot_row=None,
        mix_color=(88, 88, 88),
        parent=None,
        is_mismatch_row=None,
    ):
        super(ColorMixDelegate, self).__init__(parent)
        self.table_widget = table_widget
        self.background_colors = background_colors
        self.is_keyshot_row = is_keyshot_row
        self.is_mismatch_row = is_mismatch_row
        self.mix_color = mix_color

    def paint(self, painter, option, index):
        self._paint_cell(painter, option, index)
        if (
            index.column() == _COL_NEW_STATUS
            and self.is_keyshot_row
            and self.is_keyshot_row(index.row())
        ):
            self.paint_keyshot_diamond(painter, option.rect)
        if (
            index.column() == _COL_NEW_STATUS
            and self.is_mismatch_row
            and self.is_mismatch_row(index.row())
        ):
            self.paint_warning(painter, option.rect)

    @staticmethod
    def paint_warning(painter, cell_rect):
        """Triangulo de warning a la izquierda de la celda, centrado en alto."""
        size = float(_WARNING_SIZE)
        height = size * 0.9
        left = cell_rect.left() + _WARNING_LEFT_PAD
        cy = cell_rect.top() + cell_rect.height() / 2.0
        top = cy - height / 2.0
        path = QtGui.QPainterPath()
        path.moveTo(left + size / 2.0, top)
        path.lineTo(left + size, top + height)
        path.lineTo(left, top + height)
        path.closeSubpath()
        painter.save()
        painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
        pen = QtGui.QPen(QColor(_WARNING_EDGE))
        pen.setWidthF(1.0)
        pen.setJoinStyle(Qt.RoundJoin)
        painter.setPen(pen)
        painter.setBrush(QColor(_WARNING_FILL))
        painter.drawPath(path)
        # Signo de exclamacion: palito y punto, en el color del borde.
        cx = left + size / 2.0
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(_WARNING_EDGE))
        painter.drawRect(QtCore.QRectF(cx - 0.75, top + height * 0.36, 1.5, height * 0.32))
        painter.drawRect(QtCore.QRectF(cx - 0.75, top + height * 0.76, 1.5, 1.5))
        painter.restore()

    @staticmethod
    def paint_keyshot_diamond(painter, cell_rect):
        """Rombo rojo de keyshot, a la derecha de la celda y centrado en alto."""
        size = float(_KEYSHOT_DIAMOND_SIZE)
        half = size / 2.0
        cx = cell_rect.right() + 1 - _KEYSHOT_RIGHT_PAD - half
        cy = cell_rect.top() + cell_rect.height() / 2.0
        path = QtGui.QPainterPath()
        path.moveTo(cx, cy - half)
        path.lineTo(cx + half, cy)
        path.lineTo(cx, cy + half)
        path.lineTo(cx - half, cy)
        path.closeSubpath()
        painter.save()
        painter.setRenderHint(QtGui.QPainter.Antialiasing, True)
        painter.setPen(Qt.NoPen)
        painter.setBrush(QColor(_KEYSHOT_COLOR))
        painter.drawPath(path)
        painter.restore()

    def _paint_cell(self, painter, option, index):
        if not (option.state & QStyle.State_Selected):
            super(ColorMixDelegate, self).paint(painter, option, index)
            return

        # La fila seleccionada se pinta a mano. Con una hoja de estilo en la
        # tabla, Qt ignora la paleta (Highlight/Base) que se le pase al estilo,
        # y la regla item:selected ganaba: fondo transparente y texto negro.
        opt = QtWidgets.QStyleOptionViewItem(option)
        self.initStyleOption(opt, index)
        widget = opt.widget
        style = widget.style() if widget else QtWidgets.QApplication.style()

        painter.save()
        fondo = self._brush_color(index.data(Qt.BackgroundRole), UIColor.SURFACE)
        painter.fillRect(opt.rect, self.aclarar(fondo))

        texto = self._brush_color(index.data(Qt.ForegroundRole), UIColor.TEXT)
        # El texto claro sube de brillo; el oscuro (sobre estados claros) se
        # conserva, porque aclararlo le quitaria contraste al fondo ya aclarado.
        # Sobre el violeta de accion (v_NKS atrasada) tampoco: aclarado llega a
        # blanco, y blanco sobre violeta no va.
        sobre_violeta = fondo.name().lower() == QColor(UIColor.ACCENT).name().lower()
        if texto.valueF() >= 0.5 and not sobre_violeta:
            texto = self.aclarar(texto)
        # Mismo margen horizontal que usa el estilo al dibujar la celda sin
        # seleccionar, para que el texto no salte al hacer clic.
        margen = style.pixelMetric(QStyle.PM_FocusFrameHMargin, None, widget) + 1
        rect_texto = style.subElementRect(
            QStyle.SE_ItemViewItemText, opt, widget
        ).adjusted(margen, 0, -margen, 0)
        painter.setFont(opt.font)
        painter.setPen(texto)
        painter.drawText(rect_texto, int(opt.displayAlignment), opt.text)
        painter.restore()

    @staticmethod
    def _brush_color(data, fallback_hex):
        """Color de un BackgroundRole/ForegroundRole, o el fallback si no hay."""
        if isinstance(data, QBrush) and data.style() != Qt.NoBrush:
            return data.color()
        if isinstance(data, QColor) and data.isValid():
            return data
        return QColor(fallback_hex)

    @staticmethod
    def aclarar(color):
        """Sube el brillo manteniendo el tono y la saturacion del color."""
        h, s, v, a = color.getHsv()
        v = min(255, int(v * 1.3) + 30)
        return QColor.fromHsv(max(h, 0), s, v, a)


class HieroOperations:
    """Clase para manejar operaciones en Hiero."""

    def __init__(self, shotgrid_manager, gui_table):
        self.sg_manager = shotgrid_manager
        self.gui_table = gui_table  # Almacenar la referencia a GUI_Table
        # Colores de clip que NO salen de un status de Flow. "Rev Dir Den" era un
        # boton del panel que ya no existe, pero los clips que pinto siguen en
        # timelines viejos: sin esta entrada el Pull los mostraria como "Unknown".
        self.hiero_status_dict = {
            "v_00": "#8a8a8a",
            "Rev Dir Den": "#4d21a8",
        }
        # Contadores para distinguir "sin cambios" de "shots no encontrados en la DB"
        self.shots_found_in_db = 0
        self.shots_not_found = 0
        # (proyecto, shot buscado) de cada shot no encontrado, para el cartel
        self.shots_not_found_names = []
        login, self.current_user_key = _current_flow_user()
        self.current_user_review_status_codes = _current_user_review_status_codes(
            login, self.current_user_key
        )
        self.task_mismatches = []
        # Shots con task CG en la DB y sin ningun clip en un track de CG en el
        # timeline: [(shot_code, version_code_de_la_ultima_subida), ...]
        self.missing_cg_streams = []
        # Cache por carpeta base para pre-chequeo en disco antes de doScan().
        self._disk_max_version_cache = {}

    def parse_exr_name(self, file_name):
        """Extrae el nombre base del archivo y el numero de version con prefijo."""
        debug_print(f"Parseando nombre de archivo: {file_name}")

        # Usar función compartida para limpiar el nombre base
        base_name = clean_base_name(file_name)
        debug_print(f"Base name limpio: {base_name}")

        # Buscar versión en el nombre original (antes de limpiar)
        version_match = re.search(r"(_v\d+)", file_name)
        version_str = version_match.group(1) if version_match else "_vUnknown"
        debug_print(f"Version string extraida: {version_str}")

        return base_name, version_str

    def get_current_clip_color(self, item):
        """Obtiene el color actual del clip."""
        try:
            # Verificar si el clip tiene media presente antes de intentar acceder a propiedades
            if not item.source().mediaSource().isMediaPresent():
                debug_print(f"Clip offline detectado: {item.name()}")
                return None

            bin_item = item.source().binItem()
            if bin_item:
                active_version = bin_item.activeVersion()
                if active_version:
                    current_color = bin_item.color()
                    return current_color.name()  # Retorna el color en formato hexadecimal
        except Exception as e:
            debug_print(f"Error obteniendo color del clip {item.name()}: {e}")
            return None
        return None

    def add_row_to_table(
        self,
        table,
        gui_table,
        shot_code,
        task_name,
        version_number,
        prev_status,
        prev_color,
        new_status,
        new_color,
        sg_version_number,
        sg_status,
        clip=None,
        sequence=None,
        file_path=None,
        status_code=None,
        version_mismatch=False,
    ):
        row_count = table.rowCount()
        table.insertRow(row_count)
        # Extraer numeros de version de forma segura
        version_num = extract_version_number(version_number)
        sg_version_num = extract_version_number(sg_version_number)
        # Anadir un espacio al final de cada texto para mejorar la visualizacion
        shot_item = QTableWidgetItem(shot_code + "   ")
        task_item = QTableWidgetItem(" " + str(task_name) + " ")
        version_item = QTableWidgetItem(str(version_num))
        sg_version_item = QTableWidgetItem(str(sg_version_num))
        # sg_status (el status de la version en Flow) ya no tiene columna desde
        # v3.75; se sigue recibiendo para no cambiar la firma.
        prev_status_item = QTableWidgetItem(" " + prev_status + " ")
        new_status_item = QTableWidgetItem(new_status)
        # Centrado de algunas columnas
        task_item.setTextAlignment(Qt.AlignCenter)
        version_item.setTextAlignment(Qt.AlignCenter)
        sg_version_item.setTextAlignment(Qt.AlignCenter)
        # Timeline atrasado respecto de Flow: v_NKS va en el violeta de accion,
        # el mismo del boton de descarga de al lado, que es lo que lo resuelve.
        # Texto en el gris claro de sobre-violeta: blanco sobre el violeta no.
        outdated = sg_version_num > version_num
        if outdated:
            version_item.setBackground(QBrush(QColor(UIColor.ACCENT)))
            version_item.setForeground(QBrush(QColor(UIColor.TEXT_ON_ACCENT)))
        # Configuracion de colores para columna de estado previo y nuevo
        prev_status_bg_color = QColor(prev_color)
        prev_status_text_color = self.color_for_background(prev_color)
        prev_status_item.setBackground(QBrush(prev_status_bg_color))
        prev_status_item.setForeground(QBrush(prev_status_text_color))
        prev_status_item.setTextAlignment(Qt.AlignCenter)
        new_status_bg_color = QColor(new_color)
        new_status_text_color = self.color_for_background(new_color)
        new_status_item.setBackground(QBrush(new_status_bg_color))
        new_status_item.setForeground(QBrush(new_status_text_color))
        new_status_item.setTextAlignment(Qt.AlignCenter)
        # Anadir los items a la fila
        table.setItem(row_count, 0, shot_item)
        table.setItem(row_count, 1, task_item)
        table.setItem(row_count, _COL_V_FLOW, sg_version_item)
        table.setItem(row_count, _COL_V_NKS, version_item)
        table.setItem(row_count, 5, prev_status_item)
        table.setItem(row_count, 6, new_status_item)
        # La columna de descarga es un item (el fondo) mas un boton encima.
        gui_table.set_download_cell(row_count, sg_version_num, version_num)
        # Configuracion de colores que se agregan a la lista para la linea de seleccion
        row_colors = ["#8a8a8a"] * 7  # Color por defecto para todas las columnas
        if outdated:
            row_colors[_COL_V_NKS] = UIColor.ACCENT
            row_colors[_COL_DOWNLOAD] = UIColor.ACCENT
        row_colors[5] = prev_color  # Color para la columna de estado previo
        row_colors[6] = new_color  # Color para la columna de nuevo estado
        gui_table.add_color_to_background_list(
            row_colors
        )  # Anadir la lista de colores al final del metodo
        track_name = None
        timeline_in = None
        timeline_out = None
        try:
            if clip:
                track_name = clip.parentTrack().name() if clip.parentTrack() else None
                timeline_in = clip.timelineIn()
                timeline_out = clip.timelineOut()
        except Exception as e:
            debug_print(f"No se pudieron obtener metadatos de navegacion: {e}")
        project = _get_project_from_sequence(sequence) if sequence else None
        gui_table.add_navigation_data(
            {
                "clip": clip,
                "sequence": sequence,
                "project": project,
                "file_path": file_path,
                "shot_code": shot_code,
                "task_name": task_name,
                "track_name": track_name
                or track_for_task_from_registered_tracks(task_name),
                "timeline_in": timeline_in,
                "timeline_out": timeline_out,
                # Codigo de Flow del New Status; decide si el click abre Shot Info.
                "status_code": status_code,
                # Shot keyshot de PipeSync: rombo rojo en la celda New Status.
                "keyshot": gui_table.is_keyshot_file(file_path),
                # Version de Flow sin bajar (tag rojo en el clip): warning a la
                # izquierda de la celda New Status.
                "version_mismatch": bool(version_mismatch),
            }
        )
        # Sin resizeColumnsToContents por fila: desde v3.84 entran todos los
        # shots del timeline y medir la tabla entera en cada fila es cuadratico.
        # adjust_window_size la mide una vez al final.

    def luminance(self, color):
        """Calcula la luminancia de un color para determinar si es claro u oscuro."""
        red = color.red()
        green = color.green()
        blue = color.blue()
        return 0.299 * red + 0.587 * green + 0.114 * blue

    def color_for_background(self, hex_color):
        """Determina el color del texto basado en el color de fondo."""
        color = QColor(hex_color)
        return "#ffffff" if self.luminance(color) < 128 else "#000000"

    def change_clip_color(self, item, new_color_hex, task_status, task_name, shot_code):
        try:
            current_color_hex = self.get_current_clip_color(item)
            current_status = self.get_status_name_by_color(current_color_hex)

            # Si no se puede obtener el color actual (clip offline), asumir estado desconocido
            if current_color_hex is None:
                debug_print(f"No se puede obtener color actual del clip {item.name()}, asumiendo estado desconocido")
                current_status = "Unknown"

            # No cambiar el color si las condiciones especificas se cumplen
            if (
                current_color_hex
                and new_color_hex
                and str(current_color_hex).lower() == str(new_color_hex).lower()
            ):
                return ""
            if current_status == "v_00" and (
                task_status == "Not Ready To Start" or task_status == "Ready To Start"
            ):
                return ""
            if task_status == "In Progress" and current_status != "v_00":
                return ""

            # Verificar si el clip tiene media presente antes de intentar cambiar el color
            if not item.source().mediaSource().isMediaPresent():
                debug_print(f"No se puede cambiar color del clip offline: {item.name()}")
                return ""

            # Cambia el color del clip si no se cumplen las condiciones anteriores
            new_color = QColor(new_color_hex)
            bin_item = item.source().binItem()
            if not bin_item:
                debug_print(f"No se puede obtener binItem para el clip: {item.name()}")
                return ""

            previous_color_hex = current_color_hex if current_color_hex else "None"
            bin_item.setColor(new_color)
            # Formatea los nombres y colores de los estados para el mensaje
            text_color = self.color_for_background(new_color_hex)
            status_format = f"<span style='background-color: {new_color_hex}; color: {text_color};'>{task_status}</span>"
            previous_status_format = f"<span style='background-color: {previous_color_hex}; color: {self.color_for_background(previous_color_hex)};'>{current_status}</span>"
            return f"{shot_code} | {task_name} | {previous_status_format} -> {status_format}<br>"
        except Exception as e:
            debug_print(f"Error cambiando color del clip {item.name()}: {e}")
            return ""

    def get_status_name_by_color(self, color_hex):
        """Devuelve el nombre del estado basado en el color."""
        normalized_color = str(color_hex).lower() if color_hex else None
        # Verificar primero en el diccionario de Hiero
        for status, color in self.hiero_status_dict.items():
            if normalized_color and str(color).lower() == normalized_color:
                return status
        # Si no se encuentra en Hiero, buscar en el diccionario de ShotGrid
# El orden de los valores es:
        # (nombre en Flow/ShotGrid, color_hex[, tag XYplorer])
        for status, (name, color, tag) in self.sg_manager.task_status_dict.items():
            if normalized_color and str(color).lower() == normalized_color:
                return name
        return "Unknown"

    def add_custom_tag_to_clip(
        self, clip, tag_name, tag_description, tag_icon, assignee
    ):
        """Anade un tag personalizado a un clip con una descripcion dinamica y un assignee separado."""
        new_tag = hiero.core.Tag(tag_name)
        new_tag.setIcon(tag_icon)
        # Anadir la nota
        safe_description = str(tag_description) if tag_description is not None else "-"
        new_tag.setNote(safe_description)
        # Anadir el assignee en los metadatos con la clave "Assignee" y espacio adicional
        safe_assignee = str(assignee).strip() if assignee is not None else ""
        formatted_assignee = (safe_assignee + " ") if safe_assignee else ""
        new_tag.metadata().setValue("tag.Assignee", formatted_assignee)
        clip.addTag(new_tag)
        debug_print(
            f"Added tag '{tag_name}' with note '{safe_description}' and assignee '{formatted_assignee}' to clip: {clip.name()}"
        )

    @staticmethod
    def _tag_assignee(tag):
        try:
            return str(tag.metadata().value("tag.Assignee") or "")
        except Exception:
            return ""

    def _sync_mismatch_tags(self, clips):
        """Deja cada clip con el tag rojo de mismatch o sin tags.

        Es el mismo estado final que daba borrar todos los tags al empezar y
        agregar el de mismatch al final, pero sin tocar los clips que ya
        estan bien: removeTag/addTag cuestan ~5-7 ms cada uno en el hilo de
        la UI. Un clip con el tag correcto (nombre, nota y assignee) y sin
        otros tags no se toca.
        """
        kept = changed = cleared = 0
        for clip in clips:
            try:
                if isinstance(clip, hiero.core.EffectTrackItem):
                    continue
                tags = list(clip.tags() or [])
                wanted = self._mismatch_tags.get(id(clip))
                if wanted is None:
                    if tags:
                        for tag in tags:
                            clip.removeTag(tag)
                        cleared += 1
                    continue
                _clip, note, assignee = wanted
                safe_assignee = str(assignee).strip() if assignee is not None else ""
                formatted_assignee = (safe_assignee + " ") if safe_assignee else ""
                if (
                    len(tags) == 1
                    and tags[0].name() == _MISMATCH_TAG_NAME
                    and tags[0].note() == note
                    and self._tag_assignee(tags[0]) == formatted_assignee
                ):
                    kept += 1
                    continue
                for tag in tags:
                    clip.removeTag(tag)
                self.add_custom_tag_to_clip(
                    clip, _MISMATCH_TAG_NAME, note, "icons:TagRed.png", assignee
                )
                changed += 1
            except Exception as e:
                debug_print(f"Error sincronizando tags de {clip}: {e}")
        debug_print(
            f"Tags Version Mismatch: {kept} ya estaban, {changed} puestos, "
            f"{cleared} clips limpiados"
        )

    @fixed_context()
    def process_selected_clips(self, table, sg_manager):
        seq = hiero.ui.activeSequence()
        changes_made = False
        if seq:
            # Guardar el nombre de la secuencia (SeqNumber) para el titulo de la ventana.
            try:
                self.gui_table.detected_seq_name = seq.name() or ""
            except Exception:
                self.gui_table.detected_seq_name = ""
            te = hiero.ui.getTimelineEditor(seq)
            selected_clips = te.selection()

            # Si force_all_clips es True, obtener solo los clips del track TRACK_comp_EXR
            if (
                hasattr(self.gui_table, "force_all_clips")
                and self.gui_table.force_all_clips
            ):
                # Si force_all_clips es True, obtener todos los clips directamente
                all_tracks = seq.videoTracks()
                selected_clips = []
                for track in all_tracks:
                    # Procesar clips de todos los task tracks registrados
                    if track.name() in TASK_EXR_TRACKS:
                        selected_clips.extend(track.items())
                        debug_print(f"Procesando clips del track: {track.name()}")
            elif not selected_clips:
                # Comportamiento original cuando no hay selección
                _pull_stats["mode"] = "todo (sin seleccion)"
                all_tracks = seq.videoTracks()
                selected_clips = []
                for track in all_tracks:
                    selected_clips.extend(track.items())

            # Pre-pass: detectar clips cuya task en el filename no coincide con el track
            try:
                debug_print(
                    f"[MismatchCheck] Pre-pass iniciado. clips={len(selected_clips)} "
                    f"TASK_EXR_TRACKS={TASK_EXR_TRACKS}"
                )
                try:
                    track_names_dump = [t.name() for t in seq.videoTracks()]
                    debug_print(f"[MismatchCheck] Tracks en sequence: {track_names_dump}")
                except Exception as _e_tracks:
                    debug_print(f"[MismatchCheck] No se pudieron listar tracks: {_e_tracks}")
                def _extract_task_normalized(base_name):
                    """Wrapper local: extrae task del filename y aplica aliases (compo→comp)."""
                    raw = extract_task_name(base_name)
                    return normalize_task_name(raw) if raw else raw

                task_mismatches = collect_task_mismatches(
                    selected_clips, seq, TASK_EXR_TRACKS, _extract_task_normalized, clean_base_name,
                    debug_log=debug_print,
                )
                debug_print(
                    f"[MismatchCheck] Pre-pass finalizado. mismatches={len(task_mismatches)}"
                )
                if task_mismatches:
                    for _m in task_mismatches:
                        debug_print(
                            f"[MismatchCheck] clip='{_m.get('clip')}' "
                            f"task='{_m.get('task')}' track='{_m.get('track')}'"
                        )
            except Exception as _e_pre:
                debug_print(f"[MismatchCheck] Error en pre-pass: {_e_pre}")
                task_mismatches = []

            # Rastreo de la task CG: que shots aparecen en el timeline y que
            # streams (disciplinas) tiene cada uno, para avisar al final si en
            # la DB hay streams de CG sin clip en ningun track _cg_.
            self.missing_cg_streams = []
            cg_shots_seen = {}          # shot_code -> shot dict (de la DB)
            cg_streams_in_timeline = {} # shot_code -> set de stream tokens

            # id(clip) -> (clip, nota, assignee) de los clips que terminan el
            # Pull con la version de Flow sin bajar.
            self._mismatch_tags = {}
            _pull_stats["clips"] = len(selected_clips)
            if selected_clips:
                # (proyecto, shot) -> lo leido de la base. Dura lo que este Pull.
                shots_read = {}
                for clip in selected_clips:
                    try:
                        debug_print(f"Procesando clip: {clip.name()}")
                        if isinstance(clip, hiero.core.EffectTrackItem):
                            debug_print(f"Ignore effect item: {clip.name()}")
                            continue
                        # Los tags ya NO se borran aca (v3.86): borrar y
                        # volver a poner el tag rojo en cada Pull costaba
                        # ~12 ms por clip. Se reconcilian al final del loop
                        # (_sync_mismatch_tags): el clip termina igual que
                        # antes, con el tag de mismatch o sin ningun tag.
                        file_path = (
                            clip.source().mediaSource().fileinfos()[0].filename()
                            if clip.source().mediaSource().fileinfos()
                            else None
                        )
                        debug_print(f"File path obtenido: {file_path}")
                        if not file_path:
                            debug_print(
                                f"No se pudo obtener file_path para el clip: {clip.name()}"
                            )
                            continue

                        file_basename = os.path.basename(file_path).lower()
                        debug_print(f"Basename del archivo: {file_basename}")

                        # Un clip que vive en un track _cg_ se procesa siempre: ahi los
                        # filenames llevan la DISCIPLINA (layout, lighting, ...), no un
                        # token de task conocido. SOLO el track CG: en el resto de los
                        # tracks el filtro por filename se conserva igual que siempre
                        # (comportamiento studio intacto).
                        _parent_track = clip.parentTrack()
                        _on_cg_track = bool(
                            _parent_track
                            and _parent_track.name().upper() == TRACK_cg_EXR.upper()
                        )
                        _alias_patterns = {f"_{k}_" for k in TASK_NAME_ALIASES}
                        _all_task_patterns = set(TASK_EXR_TRACKS) | _alias_patterns
                        if not _on_cg_track and not any(
                            t in file_basename for t in _all_task_patterns
                        ):
                            debug_print(
                                f"El archivo no contiene ninguna task conocida ({sorted(_all_task_patterns)}) en el nombre: {file_basename}"
                            )
                            continue
                        exr_name = os.path.basename(file_path)
                        debug_print(f"Nombre del archivo extraido: {exr_name}")

                        base_name, version_str = self.parse_exr_name(exr_name)
                        debug_print(
                            f"Base name: {base_name}, Version string: {version_str}"
                        )

                        version_number = extract_version_number(
                            version_str
                        )  # Use extracted version number
                        debug_print(f"Version extraida: {version_number} de {version_str}")

                        # Extraer project_name desde el segmento "VFX-NOMBRE" de la ruta.
                        # Fallback: primer bloque del filename (comportamiento anterior).
                        project_name = extract_project_name_from_path(file_path)
                        if project_name:
                            debug_print(f"Project name (from path): {project_name}")
                        else:
                            project_name = extract_project_name(base_name)
                            debug_print(f"Project name (from filename fallback): {project_name}")

                        # Guardar el primer project_name detectado para el titulo de la ventana.
                        if project_name and not self.gui_table.detected_project_name:
                            self.gui_table.detected_project_name = project_name

                        shot_code = extract_shot_code(base_name)
                        debug_print(f"Shot code: {shot_code}")

                        # Extraer task_name usando función compartida.
                        # normalize_task_name resuelve aliases del filename ("compo" → "comp")
                        # para que la búsqueda en la DB use siempre el nombre canonical.
                        task_name_extracted = extract_task_name(base_name)
                        if task_name_extracted:
                            task_name = normalize_task_name(task_name_extracted)
                        else:
                            # Fallback: buscar task antes de la versión en el nombre original
                            parts_original = exr_name.split("_")
                            version_index = None
                            # Buscar índice de versión en el nombre original
                            version_match = re.search(r"_v(\d+)", exr_name)
                            if version_match:
                                version_str_clean = version_match.group(1)
                                try:
                                    version_index = parts_original.index(f"v{version_str_clean}")
                                except ValueError:
                                    try:
                                        version_index = parts_original.index(version_str_clean)
                                    except ValueError:
                                        pass
                            
                            if version_index and version_index > 0:
                                # normalize aplica aliases y la familia CG en client
                                task_name = normalize_task_name(
                                    parts_original[version_index - 1]
                                )
                            else:
                                # Último recurso: buscar 'comp' en el nombre
                                if "comp" in base_name.lower():
                                    task_name = "comp"
                                else:
                                    task_name = "unknown"
                        
                        debug_print(f"Task name: {task_name}")
                    except Exception as e:
                        debug_print(f"Error procesando clip {clip.name()}: {e}")
                        import traceback
                        debug_print(f"Traceback completo: {traceback.format_exc()}")
                        continue

                    # Obtener la ruta base del shot (subimos un nivel adicional)
                    # Solo calcular si file_path es una ruta completa
                    # Usar os.path.normpath para normalizar separadores y luego dividir
                    normalized_path = os.path.normpath(file_path)
                    path_parts = normalized_path.split(os.sep)
                    debug_print(f"Ruta normalizada: {normalized_path}")
                    debug_print(f"Partes de la ruta: {len(path_parts)} - {path_parts}")

                    if os.path.isabs(file_path) and len(path_parts) >= 5:
                        shot_base_path = os.path.dirname(
                            os.path.dirname(os.path.dirname(os.path.dirname(file_path)))
                        )
                        debug_print(f"Ruta base del shot calculada: {shot_base_path}")
                    else:
                        shot_base_path = ""  # Ruta inválida
                        debug_print(f"Ruta base del shot: VACIA (no se puede calcular)")
                    debug_print(f"Ruta base del shot final: {shot_base_path}")

                    path_shot_code = extract_shot_code_from_path(
                        file_path, project_name
                    )
                    if path_shot_code:
                        if path_shot_code != shot_code:
                            debug_print(
                                "Shot code desde carpeta validada: "
                                f"{path_shot_code} (parser de filename: {shot_code})"
                            )
                        shot_code = path_shot_code
                    else:
                        debug_print(
                            "No se reconocio una carpeta de shot en la ruta; "
                            "se conserva el parser de filename."
                        )
                    # Obtener el estado y el tag correspondiente
                    debug_print(
                        f"Buscando shot en SG: project='{project_name}', shot='{shot_code}'"
                    )
                    shot_key = (project_name, shot_code)
                    if shot_key not in shots_read:
                        shots_read[shot_key] = sg_manager.find_shot(project_name, shot_code)
                    shot = shots_read[shot_key]
                    if shot:
                        self.shots_found_in_db += 1
                        debug_print(f"Shot encontrado: {shot_code}")
                        debug_print(f"Buscando task '{task_name}' en el shot")

                        # Task CG: registrar shot y stream del clip para el
                        # chequeo final de streams sin clip en el timeline.
                        cg_stream_token = None
                        if task_name == CG_TASK_NAME:
                            cg_shots_seen.setdefault(shot_code, shot)
                            if task_name_extracted:
                                cg_stream_token = task_name_extracted.lower()
                                cg_streams_in_timeline.setdefault(shot_code, set()).add(
                                    cg_stream_token
                                )

                        task = sg_manager.find_task(shot, task_name)
                        if task:
                            debug_print(f"Task encontrada: {task_name}")
                            task_status_code = task["task_status"]
                            debug_print(f"task_status_code: '{task_status_code}'")
                            task_status_name, new_color_hex, xyplorer_tag = (
# El orden de los valores es:
                                # (nombre en Flow/ShotGrid, color_hex[, tag XYplorer])
                                sg_manager.task_status_dict.get(
                                    task_status_code,
                                    ("Estado desconocido", "#000000", None),
                                )
                            )
                            debug_print(f"task_status_name: '{task_status_name}', new_color_hex: '{new_color_hex}', xyplorer_tag: '{xyplorer_tag}'")
                            # Aplicar el tag correspondiente en XYplorer solo si XYPlorer_Tags es True y tenemos una ruta válida
                            debug_print(f"XYPlorer_Tags: {XYPlorer_Tags}, shot_base_path: '{shot_base_path}', xyplorer_tag: '{xyplorer_tag}'")
                            if XYPlorer_Tags and shot_base_path and xyplorer_tag:
                                debug_print(f"Llamando a tag_shot_folder con path='{shot_base_path}', tag='{xyplorer_tag}'")
                                tag_shot_folder(shot_base_path, xyplorer_tag)
                            else:
                                debug_print(f"No se aplicará tag XYplorer - XYPlorer_Tags: {XYPlorer_Tags}, shot_base_path vacío: {shot_base_path == ''}, xyplorer_tag: {xyplorer_tag}")
                            current_color_hex = self.get_current_clip_color(clip)
                            current_status = self.get_status_name_by_color(
                                current_color_hex
                            )
                            highest_version = sg_manager.find_highest_version_for_task(
                                shot, task, task_name, stream_token=cg_stream_token
                            )
                            if highest_version:
                                debug_print(
                                    f"Version mas alta en SG: {highest_version['version_number']}"
                                )
                            else:
                                debug_print("No se encontro version en SG")
                            sg_version_str = (
                                highest_version["version_number"]
                                if highest_version
                                else "No info"
                            )
                            sg_version_number = extract_version_number(
                                sg_version_str
                            )  # Use extracted SG version number
                            sg_status = (
                                highest_version["version_status"]
                                if highest_version
                                else "No info"
                            )
                            sg_description = (
                                highest_version["version_description"]
                                if highest_version
                                and "version_description" in highest_version
                                else "No description available"
                            )
                            # Obtener el nombre del asignado si existe
                            assignee = task.get("task_assigned_to", "No assignee")
                            debug_print(f"Assignee: {assignee}")
                            # Mantener sg_description sin el assignee
                            change = self.change_clip_color(
                                clip,
                                new_color_hex,
                                task_status_name,
                                task_name,
                                shot_code,
                            )
                            is_current_user_review = (
                                str(task_status_code).lower()
                                in self.current_user_review_status_codes
                            )
                            # En CG el disparador NO puede ser el numero: cada
                            # disciplina lleva su propio contador, asi que una
                            # entrega nueva puede tener un numero MENOR que la
                            # que el clip ya muestra (un animation_v005 subido
                            # despues de un lighting_v011). Lo que decide es si
                            # la ultima entrega es una carpeta distinta de la
                            # que el clip apunta hoy. Se resuelve una sola vez
                            # y se reusa mas abajo para no pagar dos veces la
                            # consulta a la DB y el listado del publish.
                            destino_cg, frame_cg = (
                                self.resolver_destino_cg(file_path)
                                if task_name == CG_TASK_NAME
                                else (None, None)
                            )

                            row_reason = []
                            if change:
                                row_reason.append("status_change")
                            if task_name == CG_TASK_NAME:
                                if destino_cg:
                                    row_reason.append("cg_replace")
                            elif sg_version_number > version_number:
                                row_reason.append("version_mismatch")
                            if is_current_user_review:
                                row_reason.append("current_user_review")

                            if row_reason:
                                debug_print(
                                    f"Agregando fila Pull para {shot_code} | {task_name}: "
                                    f"reason={','.join(row_reason)} "
                                    f"task_status_code='{task_status_code}'"
                                )
                                prev_color_hex = (
                                    current_color_hex
                                    if current_color_hex
                                    else "#000000"
                                )
                                changes_made = True
                                # Si no hay cambio de version, v_NKS es la de hoy.
                                new_version_number = version_number
                                # Recordar si el clip estaba offline antes del cambio de versión
                                was_offline_before_version_change = not clip.source().mediaSource().isMediaPresent()

                                # CG va por REEMPLAZO y no por escaneo de versiones:
                                # el escaneo busca por patron de nombre y las
                                # entregas de CG se llaman por disciplina, asi que
                                # nunca encuentra nada. Ademas se intenta siempre,
                                # sin comparar numeros: en CG el numero no ordena
                                # (cada disciplina lleva su contador) y el v000 que
                                # crea Create v000 no es comparable con un v011 de
                                # lighting.
                                if task_name == CG_TASK_NAME:
                                    nueva_ruta = self.replace_cg_clip(clip, frame_cg)
                                    highest_version = None
                                    new_version_number = (
                                        extract_version_number(os.path.basename(nueva_ruta))
                                        if nueva_ruta
                                        else version_number
                                    )
                                elif sg_version_number > version_number:
                                    # comente esta linea para que no agregue tags amarillos
                                    # self.add_custom_tag_to_clip(clip, "Updated Version", sg_description, "icons:TagYellow.png", assignee)
                                    highest_version = self.change_to_highest_version(
                                        clip
                                    )
                                    # Extraer el nuevo numero de version del clip actualizado
                                    if highest_version:
                                        new_version_number = extract_version_number(highest_version.name())
                                    else:
                                        new_version_number = version_number

                                    # Si el clip estaba offline antes del cambio de versión, intentar cambiar el color nuevamente
                                    if was_offline_before_version_change and highest_version:
                                        debug_print(f"Clip estaba offline antes del cambio de versión, intentando cambiar color nuevamente: {clip.name()}")
                                        # Reintentar cambio de color ahora que el clip debería estar online
                                        retry_color_change = self.change_clip_color(
                                            clip,
                                            new_color_hex,
                                            task_status_name,
                                            task_name,
                                            shot_code,
                                        )
                                        if retry_color_change:
                                            debug_print(f"Color cambiado exitosamente después del cambio de versión: {clip.name()}")
                                            change = retry_color_change  # Actualizar el mensaje de cambio
                                        else:
                                            debug_print(f"No se pudo cambiar color incluso después del cambio de versión: {clip.name()}")

                                    # Volver a comparar con la version de SG
                                    if sg_version_number > new_version_number:
                                        self._mismatch_tags[id(clip)] = (
                                            clip,
                                            f"SG Version: {sg_version_str}",
                                            assignee,
                                        )

                                # La fila va DESPUES del cambio de version: v_NKS
                                # muestra la version que el timeline tiene al
                                # terminar el Pull. Antes se agregaba con la de
                                # antes del escaneo, y un clip que ya habia subido
                                # a la ultima quedaba en violeta con el boton de
                                # descarga como si faltara bajarla.
                                version_mostrada = (
                                    version_str
                                    if new_version_number == version_number
                                    else f"_v{new_version_number:03d}"
                                )
                                self.add_row_to_table(
                                    table,
                                    self.gui_table,
                                    shot_code,
                                    task_name,
                                    version_mostrada,
                                    current_status,
                                    prev_color_hex,
                                    task_status_name,
                                    new_color_hex,
                                    sg_version_str,
                                    sg_status,
                                    clip=clip,
                                    sequence=seq,
                                    file_path=file_path,
                                    status_code=task_status_code,
                                    version_mismatch=id(clip) in self._mismatch_tags,
                                )
                            else:
                                # Sin cambios la fila igual entra (v3.84): el
                                # filtro de estados lista TODOS los shots de un
                                # estado (todos los Review Dir, todos los
                                # Delivered), no solo los que cambiaron en este
                                # Pull. Previous y New quedan iguales; nada se
                                # toca en el timeline y changes_made no se prende.
                                self.add_row_to_table(
                                    table,
                                    self.gui_table,
                                    shot_code,
                                    task_name,
                                    version_str,
                                    current_status,
                                    current_color_hex or new_color_hex,
                                    task_status_name,
                                    new_color_hex,
                                    sg_version_str,
                                    sg_status,
                                    clip=clip,
                                    sequence=seq,
                                    file_path=file_path,
                                    status_code=task_status_code,
                                )
                        else:
                            debug_print(
                                f"No se encontro task '{task_name}' para el shot '{shot_code}'"
                            )
                            debug_print(
                                f"Tasks disponibles en el shot: {[t['task_type'] for t in shot['tasks']]}"
                            )
                            pass
                    elif sg_manager.is_unread(project_name):
                        debug_print(f"Shot '{shot_code}' sin leer: '{project_name}'")
                    else:
                        self.shots_not_found += 1
                        self.shots_not_found_names.append((project_name, shot_code))
                        debug_print(
                            f"No se encontro shot '{shot_code}' en el proyecto '{project_name}'"
                        )
                        pass
                self._sync_mismatch_tags(selected_clips)
                # Llamar a enable_or_disable_clips al final del proceso
                self.enable_or_disable_clips(selected_clips)
            else:
                debug_print("No clips found in the timeline.")
                pass
        else:
            debug_print("No active sequence found in Hiero.")
            pass

        self.task_mismatches = task_mismatches if 'task_mismatches' in locals() else []
        # Los tags de XYplorer del Pull salen todos juntos, en un hilo aparte.
        flush_xyplorer_tags()

        # Task CG: detectar streams (disciplinas) presentes en la DB pero sin
        # clip en ningun track _cg_ del timeline, para avisar al usuario.
        try:
            for shot_code, shot in cg_shots_seen.items():
                cg_task = sg_manager.find_task(shot, CG_TASK_NAME)
                if not cg_task:
                    continue
                versiones = cg_task.get("versions", []) or []
                if not versiones:
                    continue
                # Un aviso por SHOT, no uno por nombre de version: la task CG
                # es una sola y su ultima version es la ultima subida. Lo que
                # importa es si el shot tiene o no un clip de CG en el
                # timeline, no cuantas disciplinas distintas hay en la DB.
                if cg_streams_in_timeline.get(shot_code):
                    continue
                # Sin el modulo compartido no hay fecha: el aviso cae al numero
                # mas alto, que para nombrar una version en un cartel alcanza.
                if _CG_POR_FECHA:
                    ultima = max(versiones, key=_cg_orden_por_subida)
                else:
                    ultima = max(
                        versiones, key=lambda v: v.get("version_number") or 0
                    )
                self.missing_cg_streams.append(
                    (shot_code, ultima.get("version_code") or "")
                )
            if self.missing_cg_streams:
                debug_print(
                    f"Shots con task CG y sin clip en un track {TRACK_cg_EXR}: "
                    f"{self.missing_cg_streams}"
                )
        except Exception as e:
            debug_print(f"Error detectando shots CG sin clip: {e}")

        return changes_made

    def get_highest_version(self, binItem):
        """Obtiene la version mas alta de un binItem."""
        versions = binItem.items()
        debug_print(f"Versiones disponibles para {binItem.name()}:")
        for v in versions:
            debug_print(f"  - {v.name()}")
        try:
            highest_version = max(
                versions, key=lambda v: extract_version_number(v.name())
            )
            debug_print(f"Version mas alta seleccionada: {highest_version.name()}")
            return highest_version
        except Exception as e:
            debug_print(f"Error al obtener la version mas alta: {e}")
            return None

    # Extensiones que cuentan como frame de una entrega. La carpeta de publish
    # suele traer ademas thumbs, notas o un .db del explorador, y `sorted()[0]`
    # se quedaba con cualquiera de esos.
    _EXTENSIONES_DE_FRAME = (".exr", ".dpx", ".tif", ".tiff", ".png", ".jpg", ".jpeg")

    def resolver_destino_cg(self, file_path):
        """Adonde deberia apuntar un clip de CG, si hay que moverlo.

        Devuelve (carpeta_destino, primer_frame) o (None, None). Es de SOLO
        LECTURA: no toca el clip. Se usa dos veces por clip -una para decidir
        si hay algo que hacer y otra para hacerlo-, asi que el resultado se
        pasa de una a la otra en vez de resolverlo dos veces.

        Devuelve (None, None) tambien cuando el clip YA apunta a la ultima
        entrega: en ese caso no hay nada que reemplazar.
        """
        if not file_path:
            return None, None

        try:
            from LGA_NKS_CG_Versions import (
                carpeta_de_version_cg,
                ultima_version_cg_de_shot,
            )
        except ImportError:
            try:
                from LGA_NKS_Shared.LGA_NKS_CG_Versions import (
                    carpeta_de_version_cg,
                    ultima_version_cg_de_shot,
                )
            except ImportError as exc:
                debug_print(f"CG: sin LGA_NKS_CG_Versions no se reemplaza: {exc}")
                return None, None

        try:
            media = os.path.normpath(str(file_path))
            version_dir = os.path.dirname(media)
            publish_dir = os.path.dirname(version_dir)
            # Se exige la estructura conocida: .../<task>/<n>_publish/<version>/
            # (`4_publish` en CG; por sufijo, como todo el pipeline). Si el
            # clip de CG apunta a otro lado, no se adivina.
            prefijo, sep, resto = os.path.basename(publish_dir).lower().partition("_")
            if not (sep and prefijo.isdigit() and resto == "publish"):
                debug_print(
                    f"CG: el clip no cuelga de un *_publish ({publish_dir}), "
                    "no se reemplaza"
                )
                return None, None
            task_dir = os.path.dirname(publish_dir)
            shot_root = os.path.dirname(task_dir)
            shot_name = os.path.basename(shot_root)

            # El shot se busca por nombre y sin acotar por proyecto: el nombre
            # ya trae el prefijo del proyecto y en la DB no hay homonimos
            # (verificado sobre los 162 shots del contexto client).
            version_code = ultima_version_cg_de_shot(shot_name)
            if not version_code:
                debug_print(
                    f"CG: la DB no tiene versiones de CG para '{shot_name}'"
                )
                return None, None

            destino = carpeta_de_version_cg(publish_dir, version_code)
            if not destino:
                debug_print(
                    f"CG: la ultima version de la DB ('{version_code}') no tiene "
                    f"carpeta en {publish_dir}"
                )
                return None, None

            # Comparacion en minusculas: en Windows el filesystem no distingue
            # mayusculas, y el path guardado en el clip puede venir con otro
            # caso que el que devuelve os.listdir. Sin esto se reemplazaba
            # contra la misma carpeta en cada Pull.
            if os.path.normpath(destino).lower() == os.path.normpath(version_dir).lower():
                debug_print(f"CG: el clip ya apunta a la ultima version ({destino})")
                return None, None

            archivos = sorted(
                f
                for f in os.listdir(destino)
                if os.path.isfile(os.path.join(destino, f))
            )
            # Se recorren las extensiones POR PRIORIDAD y no alfabeticamente:
            # una carpeta de entrega suele traer un thumb o un preview al lado
            # de la secuencia, y un `preview_thumb.jpg` le gana por nombre a un
            # `shot_0001.exr`. La secuencia manda sobre el material auxiliar.
            frames = []
            for extension in self._EXTENSIONES_DE_FRAME:
                frames = [f for f in archivos if f.lower().endswith(extension)]
                if frames:
                    break
            if not frames:
                debug_print(f"CG: la carpeta {destino} no tiene frames")
                return None, None

            return destino, os.path.join(destino, frames[0])
        except Exception as exc:
            debug_print(f"CG: error resolviendo el destino: {exc}")
            return None, None

    def replace_cg_clip(self, clip, primer_frame):
        """Reemplaza la media de un clip de CG por la entrega ya resuelta.

        En CG el mecanismo de versiones de Hiero NO sirve: escanea por patron
        de nombre (`_cg_v001`, `_cg_v002`, ...) y las entregas se llaman por
        disciplina (`_lighting_v011`, `_animation_v013`). Nunca va a existir
        un archivo que se llame `_cg_`, asi que el v000 que crea Create v000
        no puede "subir de version": hay que REEMPLAZARLO.

        `primer_frame` lo resuelve resolver_destino_cg(). Si viene vacio no se
        toca nada: dejar el clip como esta es mejor que dejarlo apuntando a la
        nada.

        Devuelve la ruta nueva si reemplazo, o None.
        """
        if not primer_frame:
            return None
        try:
            debug_print(f"CG: reemplazando la media por {primer_frame}")
            clip.replaceClips(primer_frame)
            return primer_frame
        except Exception as exc:
            debug_print(f"CG: error reemplazando el clip: {exc}")
            return None

    # Token de version al estilo extract_version_number: admite _v004, v004,
    # _v004-wip, _v004_DWAA, _v004 (1) tomando el ultimo bloque de version.
    _RE_DISK_VERSION = re.compile(r"(?:_v|^v)(\d+)(?=$|[-_\s\(])", re.IGNORECASE)
    _IMAGE_SEQ_EXTS = {
        ".exr",
        ".dpx",
        ".tif",
        ".tiff",
        ".png",
        ".jpg",
        ".jpeg",
        ".tga",
        ".cin",
    }

    @classmethod
    def _extract_disk_version(cls, name):
        if not name:
            return None
        matches = cls._RE_DISK_VERSION.findall(name)
        if not matches:
            return None
        try:
            return int(matches[-1])
        except ValueError:
            return None

    def _disk_max_version_for_clip(self, clip):
        """Devuelve el maximo de version en disco si se pudo verificar, o None como fallback seguro."""
        try:
            media_source = clip.source().mediaSource()
            fileinfos = media_source.fileinfos() if media_source else None
            fp = fileinfos[0].filename() if fileinfos else None
        except Exception:
            return None
        if not fp:
            return None

        norm = os.path.normpath(str(fp))
        ver_dir = os.path.dirname(norm)
        ver_dir_name = os.path.basename(ver_dir)
        base_name = os.path.basename(norm)
        stem, ext = os.path.splitext(base_name)
        ext_lower = ext.lower()

        is_single = None
        try:
            if hasattr(media_source, "singleFile"):
                is_single = bool(media_source.singleFile())
        except Exception:
            is_single = None

        is_image_sequence = (
            "%" in base_name
            or "#" in base_name
            or ext_lower in self._IMAGE_SEQ_EXTS
            or (is_single is False)
        )

        dir_v = self._extract_disk_version(ver_dir_name)

        if is_image_sequence:
            # Estructura estandar de secuencia: .../<shot_ver_dir>/<frames>.<ext>.
            # Si vive en una subcarpeta intermedia (ej. .../comp_v003/exr/...),
            # devolver None para no saltear doScan().
            if dir_v is None:
                return None
            scan_dir = os.path.dirname(ver_dir)
            if not scan_dir or not os.path.isdir(scan_dir):
                return None
            cache_key = ("dir", os.path.normcase(os.path.normpath(scan_dir)))
            if cache_key in self._disk_max_version_cache:
                return self._disk_max_version_cache[cache_key]
            max_v = None
            try:
                with os.scandir(scan_dir) as it:
                    for entry in it:
                        if not entry.is_dir():
                            continue
                        v = self._extract_disk_version(entry.name)
                        if v is not None and (max_v is None or v > max_v):
                            max_v = v
            except OSError:
                return None
            if max_v is not None:
                self._disk_max_version_cache[cache_key] = max_v
            return max_v

        # Archivo suelto (ej. .mov / .mxf / .mp4): mirar primero el nombre del archivo
        # para no confundir seq_v02/shot_v001.mov con una carpeta de version.
        file_v = self._extract_disk_version(stem)
        if file_v is None:
            return None

        if dir_v is not None and dir_v == file_v:
            # Archivo dentro de su propia carpeta de version (ej. .../comp_v003/shot_v003.mov)
            scan_dir = os.path.dirname(ver_dir)
            if not scan_dir or not os.path.isdir(scan_dir):
                return None
            cache_key = ("dir", os.path.normcase(os.path.normpath(scan_dir)))
            if cache_key in self._disk_max_version_cache:
                return self._disk_max_version_cache[cache_key]
            max_v = None
            try:
                with os.scandir(scan_dir) as it:
                    for entry in it:
                        if not entry.is_dir():
                            continue
                        v = self._extract_disk_version(entry.name)
                        if v is not None and (max_v is None or v > max_v):
                            max_v = v
            except OSError:
                return None
            if max_v is not None:
                self._disk_max_version_cache[cache_key] = max_v
            return max_v

        if not os.path.isdir(ver_dir):
            return None
        cache_key = ("file", os.path.normcase(os.path.normpath(ver_dir)), ext_lower)
        if cache_key in self._disk_max_version_cache:
            return self._disk_max_version_cache[cache_key]
        max_v = None
        try:
            with os.scandir(ver_dir) as it:
                for entry in it:
                    if not entry.is_file():
                        continue
                    e_stem, e_ext = os.path.splitext(entry.name)
                    if ext_lower and e_ext.lower() != ext_lower:
                        continue
                    v = self._extract_disk_version(e_stem)
                    if v is not None and (max_v is None or v > max_v):
                        max_v = v
        except OSError:
            return None
        if max_v is not None:
            self._disk_max_version_cache[cache_key] = max_v
        return max_v

    def change_to_highest_version(self, clip):
        """Cambia el clip a la versión mas alta disponible incluso si está offline."""
        debug_print(f"Cambiando a la version mas alta para el clip: {clip.name()}")
        try:
            # Si el clip está offline seguimos adelante igual: Hiero permite cambiar la
            # versión aunque no haya media presente, por lo que solo lo registramos.
            if not clip.source().mediaSource().isMediaPresent():
                debug_print(f"Clip offline, intentando igual cambiar version: {clip.name()}")

            debug_print(f"Obteniendo binItem para clip: {clip.name()}")
            binItem = clip.source().binItem()
            if not binItem:
                debug_print(f"No se puede obtener binItem para el clip: {clip.name()}")
                return None
            debug_print(f"binItem obtenido exitosamente: {binItem.name()}")

            debug_print(f"Obteniendo version activa para clip: {clip.name()}")
            activeVersion = binItem.activeVersion()
            if not activeVersion:
                debug_print(f"No hay version activa para el clip: {clip.name()}")
                return None
            debug_print(f"Version activa obtenida: {activeVersion.name()}")

            bin_items = list(binItem.items())
            bin_max = max(
                (extract_version_number(v.name()) for v in bin_items),
                default=0,
            )
            disk_max = self._disk_max_version_for_clip(clip)
            if disk_max is not None and bin_max > 0 and disk_max <= bin_max:
                debug_print(
                    f"doScan saltado para {clip.name()}: "
                    f"disk_max={disk_max} <= bin_max={bin_max}"
                )
            else:
                debug_print(
                    f"Pre-chequeo disco para {clip.name()}: "
                    f"disk_max={disk_max}, bin_max={bin_max}, ejecutando doScan..."
                )
                _t_scan = time.perf_counter()
                scan_versions(activeVersion)
                _pull_stats_add("doscan", time.perf_counter() - _t_scan)
                debug_print(f"doScan completado para clip: {clip.name()}")

            debug_print(f"Obteniendo version mas alta para binItem: {binItem.name()}")
            highest_version = self.get_highest_version(binItem)
            if highest_version:
                debug_print(f"Version mas alta encontrada: {highest_version.name()}")
                if highest_version.name() == activeVersion.name():
                    # El escaneo no encontro nada nuevo en disco: activarla de
                    # nuevo no cambia nada y cuesta tiempo en el hilo de la UI.
                    debug_print(f"Ya estaba activa, sin setActiveVersion: {clip.name()}")
                    return highest_version
                debug_print(f"Ejecutando setActiveVersion para clip: {clip.name()}")
                _t_set = time.perf_counter()
                binItem.setActiveVersion(highest_version)
                _pull_stats_add("setactive", time.perf_counter() - _t_set)
                debug_print(f"setActiveVersion completado exitosamente para clip: {clip.name()}")

                # Si el clip estaba offline, intentar ponerlo online después del cambio de versión
                was_offline = not clip.source().mediaSource().isMediaPresent()
                if was_offline:
                    debug_print(f"Clip estaba offline, intentando reconectar media después del cambio de versión")
                    try:
                        # Intentar reconnectMedia primero (más específico para clips offline)
                        clip.source().reconnectMedia()
                        debug_print(f"reconnectMedia ejecutado para clip: {clip.name()}")
                    except Exception as reconnect_error:
                        debug_print(f"Error en reconnectMedia, intentando refresh: {reconnect_error}")
                        try:
                            # Fallback: usar refresh
                            clip.source().mediaSource().refresh()
                            debug_print(f"Media refresh ejecutado como fallback para clip: {clip.name()}")
                        except Exception as refresh_error:
                            debug_print(f"Error en media refresh fallback: {refresh_error}")

                    # Verificar si ahora está online
                    if clip.source().mediaSource().isMediaPresent():
                        debug_print(f"Clip ahora está online después del cambio de versión: {clip.name()}")
                    else:
                        debug_print(f"Clip sigue offline después del cambio de versión: {clip.name()}")
            else:
                debug_print("No se pudo determinar la version mas alta")
            return highest_version
        except Exception as e:
            debug_print(f"Error cambiando version del clip {clip.name()}: {e}")
            import traceback
            debug_print(f"Traceback completo: {traceback.format_exc()}")
            return None

    def enable_or_disable_clips(self, selected_clips):
        try:
            seq = hiero.ui.activeSequence()
            if not seq:
                debug_print("No active sequence found for enable/disable operation")
                return
            
            # Estados de review por persona que deben habilitarse. Sale del
            # catalogo compartido para no volver a quedar desfasado de los
            # colores reales de los clips.
            review_status_colors = get_personal_review_colors()

            def set_enabled(item, enabled):
                # Cada setEnabled() modifica el proyecto aunque no cambie nada.
                if item.isEnabled() != enabled:
                    item.setEnabled(enabled)

            for item in selected_clips:
                if not isinstance(item, hiero.core.EffectTrackItem):
                    # Encontrar el track del clip
                    clip_track = None
                    if isinstance(item, hiero.core.TrackItem):
                        parent = item.parentTrack()
                        # Un clip de audio no se saltea por el nombre del track.
                        if isinstance(parent, hiero.core.VideoTrack):
                            clip_track = parent

                    # Solo procesar clips de los task tracks registrados (comp, roto, etc.)
                    if clip_track and clip_track.name() not in TASK_EXR_TRACKS:
                        debug_print(f"Clip '{item.name()}' no está en ningún task track, saltando")
                        continue
                    
                    file_path = (
                        item.source().mediaSource().fileinfos()[0].filename()
                        if item.source().mediaSource().fileinfos()
                        else None
                    )
                    
                    if file_path:
                        filename = os.path.basename(file_path)
                        # Obtener el color actual del clip para verificar si está en review
                        current_color_hex = self.get_current_clip_color(item)

                        # Patrón regex para detectar versiones de 2 o 3 dígitos en cualquier task track.
                        # Incluye aliases (ej: _compo_v007) además de los tracks canónicos.
                        _task_names = [t.strip("_") for t in TASK_EXR_TRACKS] + ["cmp"] + list(TASK_NAME_ALIASES.keys())
                        task_pattern = "|".join(_task_names)
                        version_pattern = re.compile(rf'_(?:{task_pattern})_v(\d{{2,3}})', re.IGNORECASE)
                        version_match = version_pattern.search(filename.lower())
                        
                        # Si el clip está en un estado de review, habilitarlo
                        if current_color_hex and current_color_hex.lower() in [c.lower() for c in review_status_colors]:
                            set_enabled(item, True)
                            version_info = f" (versión v{version_match.group(1)})" if version_match else " (sin versión detectada)"
                            debug_print(f"Clip '{item.name()}' habilitado por estar en estado de review (color: {current_color_hex}){version_info}")
                        # Si es v00 o v000 (versión cero), deshabilitarlo
                        elif version_match:
                            version_number = version_match.group(1)
                            if version_number == '00' or version_number == '000':
                                set_enabled(item, False)
                                debug_print(f"Clip '{item.name()}' deshabilitado (versión v{version_number})")
                            else:
                                set_enabled(item, True)
                                debug_print(f"Clip '{item.name()}' habilitado (versión v{version_number})")
                        else:
                            set_enabled(item, True)
                            debug_print(f"Clip '{item.name()}' habilitado (sin versión detectada)")
                    else:
                        set_enabled(item, True)
        except Exception as e:
            debug_print(f"Error during enable/disable operation: {e}")


##### Aca empieza la joda del XYplorer


def get_xy_hwnd(xy_class="ThunderRT6FormDC"):
    user32 = ctypes.windll.user32
    EnumWindows = user32.EnumWindows
    EnumWindowsProc = ctypes.WINFUNCTYPE(
        ctypes.wintypes.BOOL, ctypes.wintypes.HWND, ctypes.wintypes.LPARAM
    )
    GetClassName = user32.GetClassNameW
    EnumChildWindows = user32.EnumChildWindows
    GetWindowTextLength = user32.GetWindowTextLengthW
    GetWindowText = user32.GetWindowTextW
    found_hwnd = None

    def enum_windows_callback(hwnd, lParam):
        nonlocal found_hwnd
        class_name = ctypes.create_unicode_buffer(256)
        GetClassName(hwnd, class_name, 256)
        if class_name.value == xy_class:
            child_count = [0]

            def enum_child_windows_callback(hwnd_child, lParam_child):
                child_count[0] += 1
                return True

            EnumChildWindows(hwnd, EnumWindowsProc(enum_child_windows_callback), 0)
            if child_count[0] >= 10:
                found_hwnd = hwnd
                return False
        return True

    EnumWindows(EnumWindowsProc(enum_windows_callback), 0)
    return found_hwnd


# Determina la arquitectura del sistema
if platform.architecture()[0] == "32bit":
    ULONG_PTR = ctypes.wintypes.ULONG
else:
    ULONG_PTR = ctypes.c_uint64


# Define la estructura COPYDATASTRUCT
class COPYDATASTRUCT(ctypes.Structure):
    _fields_ = [
        ("dwData", ULONG_PTR),
        ("cbData", ctypes.wintypes.DWORD),
        ("lpData", ctypes.c_void_p),
    ]


def Send_WM_COPYDATA(xyHwnd, message):
    if not xyHwnd:
        return None
    cds = COPYDATASTRUCT()
    cds.dwData = 4194305
    cds.cbData = len(message.encode("utf-16-le"))
    cds_data = ctypes.create_unicode_buffer(message)
    cds.lpData = ctypes.cast(ctypes.addressof(cds_data), ctypes.c_void_p)
    user32 = ctypes.WinDLL("user32", use_last_error=True)
    result = user32.SendMessageW(xyHwnd, 74, 0, ctypes.byref(cds))
    return result


def _xy_exe_dir(hwnd):
    """Carpeta del XYplorer.exe dueño de la ventana, o "" si no se puede leer."""
    try:
        user32 = ctypes.windll.user32
        kernel32 = ctypes.windll.kernel32
        pid = ctypes.wintypes.DWORD()
        user32.GetWindowThreadProcessId(hwnd, ctypes.byref(pid))
        # PROCESS_QUERY_LIMITED_INFORMATION
        handle = kernel32.OpenProcess(0x1000, False, pid.value)
        if not handle:
            return ""
        try:
            buf = ctypes.create_unicode_buffer(1024)
            size = ctypes.wintypes.DWORD(1024)
            if kernel32.QueryFullProcessImageNameW(handle, 0, buf, ctypes.byref(size)):
                return os.path.dirname(buf.value)
        finally:
            kernel32.CloseHandle(handle)
    except Exception as e:
        debug_print(f"No se pudo leer la ruta de XYplorer.exe: {e}")
    return ""


def _xy_read_ini_value(ini_path, key):
    """Lee `key=valor` de un ini de XYplorer sin parsear secciones (UTF-16 o ANSI)."""
    try:
        with open(ini_path, "rb") as f:
            raw = f.read()
        text = raw.decode("utf-16") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("mbcs", "replace")
        prefix = key.lower() + "="
        for line in text.splitlines():
            if line.strip().lower().startswith(prefix):
                return line.strip()[len(prefix):].strip()
    except Exception:
        pass
    return ""


def _xy_tag_dat_path(hwnd):
    """
    Ubica el tag.dat que usa el XYplorer abierto. Orden: carpeta de datos que
    fija Startup.ini junto al exe, la carpeta del exe (instalacion portable) y
    las default de %APPDATA%. Si el ini de esa carpeta trae TagDatCustom, manda.
    """
    candidates = []
    exe_dir = _xy_exe_dir(hwnd)
    if exe_dir:
        startup_ini = os.path.join(exe_dir, "Startup.ini")
        if os.path.isfile(startup_ini):
            data_path = _xy_read_ini_value(startup_ini, "Path")
            if data_path:
                data_path = os.path.expandvars(data_path)
                if not os.path.isabs(data_path):
                    data_path = os.path.join(exe_dir, data_path)
                candidates.append(data_path)
        candidates.append(exe_dir)
    appdata = os.environ.get("APPDATA", "")
    if appdata:
        candidates.append(os.path.join(appdata, "XYplorer64"))
        candidates.append(os.path.join(appdata, "XYplorer"))

    for data_dir in candidates:
        ini = os.path.join(data_dir, "XYplorer.ini")
        if not os.path.isfile(ini):
            continue
        custom = _xy_read_ini_value(ini, "TagDatCustom")
        if custom:
            custom = os.path.expandvars(custom.replace("<xydata>", data_dir))
            if not os.path.isabs(custom):
                custom = os.path.join(data_dir, custom)
            return custom
        return os.path.join(data_dir, "tag.dat")
    return ""


# Cache de labels por (ruta, mtime) para no releer tag.dat en cada shot del Pull
_xy_labels_cache = {"key": None, "labels": None}


def _xy_defined_labels(hwnd):
    """
    Nombres (en minuscula) de los labels definidos en el XYplorer abierto, leidos
    de la cabecera de su tag.dat (linea siguiente a "Labels:", formato
    nombre|texto|fondo;...). None si no se encontro el tag.dat.
    """
    path = _xy_tag_dat_path(hwnd)
    if not path or not os.path.isfile(path):
        debug_print(f"XYplorer: no se encontro tag.dat (ruta probada: '{path}')")
        return None
    key = (path, os.path.getmtime(path))
    if _xy_labels_cache["key"] == key:
        return _xy_labels_cache["labels"]
    labels = set()
    try:
        with open(path, "rb") as f:
            raw = f.read(65536)  # La cabecera esta al principio
        text = raw.decode("utf-16", "replace") if raw[:2] in (b"\xff\xfe", b"\xfe\xff") else raw.decode("mbcs", "replace")
        lines = text.splitlines()
        for i, line in enumerate(lines):
            if line.strip() == "Labels:" and i + 1 < len(lines):
                for entry in lines[i + 1].split(";"):
                    name = entry.split("|")[0].strip()
                    if name:
                        labels.add(name.lower())
                break
    except Exception as e:
        debug_print(f"XYplorer: error leyendo labels de {path}: {e}")
        return None
    debug_print(f"XYplorer: labels definidos en {path}: {sorted(labels)}")
    _xy_labels_cache["key"] = key
    _xy_labels_cache["labels"] = labels
    return labels


# Tags de XYplorer pendientes del Pull en curso: (ruta del shot, label).
_xy_pending_tags = []


def _send_xyplorer_tags(pending):
    """Manda los tags de un Pull a XYplorer. Corre en un hilo aparte.

    Busca la ventana de XYplorer y sus labels UNA vez para todo el lote. Solo
    usa ctypes y archivos: nada de Qt ni de la API de Hiero, que no se tocan
    fuera del hilo principal.
    """
    try:
        hwnd = get_xy_hwnd()
        debug_print(f"XYplorer hwnd: {hwnd} ({len(pending)} tags pendientes)")
        if not hwnd:
            debug_print("XYplorer window not found.")
            return
        # Un label que el XYplorer de esta maquina no tiene definido hace que
        # XYplorer abra un cartel "Label X is not defined." por cada shot.
        # Sin los labels de Lega instalados (o sin poder leerlos) no se etiqueta.
        labels = _xy_defined_labels(hwnd)
        sent = skipped = failed = 0
        for shot_base_path, tag in pending:
            if labels is None or tag.lower() not in labels:
                skipped += 1
                continue
            result = Send_WM_COPYDATA(hwnd, f"::tag '{tag}', '{shot_base_path}';")
            if result:
                sent += 1
            else:
                failed += 1
                debug_print(f"Failed to apply tag '{tag}' to {shot_base_path}")
        debug_print(
            f"XYplorer: {sent} tags aplicados, {skipped} sin label definido, "
            f"{failed} fallidos"
        )
    except Exception as e:
        debug_print(f"Error applying tags in XYplorer: {e}")


def tag_shot_folder(shot_base_path, tag):
    """Anota el tag de XYplorer del shot; se manda al terminar el Pull.

    Hasta v3.84 cada shot lanzaba su propio hilo y, en NKS 16, el Pull lo
    esperaba con join(): en la practica corria en el hilo principal, buscando
    la ventana de XYplorer y releyendo su configuracion en cada shot. Eran ~5 s
    de NKS congelado en un timeline de 180 shots (medido en el log del Pull).
    """
    global logged_xyplorer_mac_notice
    if tag is None:
        return
    # En macOS XYplorer no existe.
    if platform.system() == "Darwin":
        if not logged_xyplorer_mac_notice:
            debug_print("macOS detectado - XYplorer desactivado (no compatible)")
            logged_xyplorer_mac_notice = True
        return
    _xy_pending_tags.append((shot_base_path, tag))


def flush_xyplorer_tags():
    """Manda en UN hilo aparte, sin esperarlo, los tags anotados en el Pull."""
    global _xy_pending_tags
    pending, _xy_pending_tags = _xy_pending_tags, []
    if not pending:
        return
    cleanup_finished_threads()
    thread = threading.Thread(
        target=_send_xyplorer_tags, args=(pending,), daemon=True
    )
    thread.start()
    active_xyplorer_threads.append(thread)
    debug_print(f"XYplorer: {len(pending)} tags enviados a un hilo aparte")


def cleanup_finished_threads():
    """Limpia threads de XYplorer que ya terminaron para evitar acumulación."""
    global active_xyplorer_threads

    # Filtrar threads que aún están vivos
    active_xyplorer_threads[:] = [t for t in active_xyplorer_threads if t.is_alive()]

    # Log opcional para debugging
    if len(active_xyplorer_threads) > 5:
        debug_print(f"Advertencia: {len(active_xyplorer_threads)} threads XYplorer activos (posible acumulación)")


##### Aca termina

app = None
window = None


def _timeline_project():
    """El proyecto del timeline activo, o None si no hay timeline o ese proyecto ya se cerro."""
    seq = hiero.ui.activeSequence()
    project = seq.project() if seq else None
    # Tras cerrar un proyecto, activeSequence() puede seguir dando su secuencia.
    return project if project in list(hiero.core.projects()) else None


def FPT_Hiero(force_all_clips=False, stage=lambda text: None, undo=False):
    """
    Procesa los clips del timeline.

    Args:
        force_all_clips (bool): Si es True, procesa todos los clips independientemente
                               de la selección actual.
        stage: recibe el texto de cada etapa, y "" antes de mostrar los resultados.
        undo: True abre el undo del Pull, y recien cuando hay datos para aplicar.
              False si el llamador ya abrio uno: no se anidan.

    Cada shot se compara contra la app de su proyecto (TimelineData). Lo demas, como
    el filtro de estados, corre con la del proyecto que mas clips tiene.
    """
    project = _timeline_project()
    if project is None:
        stage("")
        show_warning(None, "Pull Status", "There is no open timeline.\n\nNothing was changed.")
        return
    data = TimelineData(resolve_timeline_targets())
    if data.main is None:
        data.close()
        stage("")
        show_warning(None, "Pull Status", "\n\n".join(data.reasons))
        return
    with project_scope(data.main):
        stage("Applying...")
        if undo:
            project.beginUndo("Run External Script")
        try:
            show_results = _run_pull(force_all_clips, data)
        finally:
            if undo:
                project.endUndo()
        stage("")
        show_results()


def _run_pull(force_all_clips, data):
    """Aplica el Pull al timeline. Devuelve la funcion que muestra los resultados."""
    global app, window, hiero_ops, script_start_time
    # Reiniciar el tiempo de inicio para cada ejecución del pull
    script_start_time = time.time()
    debug_print("Iniciando ejecución del pull...")
    debug_print(f"[Handles] inicio Pull: {_handles_log_text()}")
    _pull_stats_reset(force_all_clips)

    app = QApplication.instance() if QApplication.instance() else QApplication(sys.argv)
    close_previous_flow_pull_windows()
    window = GUI_Table(data)
    window.set_data_note(data.data_note())
    hiero_ops = HieroOperations(data, window)
    window.force_all_clips = force_all_clips
    window.set_hiero_ops(hiero_ops)
    return window.show_results
