"""
____________________________________________________________________

  LGA_import_shots v1.60 | Lega

  Importa shots al proyecto de Nuke Studio.
  Analiza la carpeta _input del shot, detecta plates/editrefs/seqrefs
  y versiones en publish, y los coloca en el timeline en la posicion
  alfabeticamente correcta.

  v1.60: El pool del escaneo se busca con el recolector de Python en pausa
         (without_gc): si corria en el medio podia cerrar Nuke Studio.
  v1.59: Preview de Bulk Import: una celda sin clips ya no lleva widget (con
         SeqRef y 60 shots eran unos 4000, vacios) y la tabla no se rearma si nada
         cambio desde la ultima vez (_preview_key).
  v1.58: Bulk Import arma la tabla de cada shot recien al abrir su pestana
         (_BulkShotPanel.ensure_built): con 60 shots, abrir la ventana congelaba
         Nuke Studio. Para eso lo tildado y el track de cada fila viven en datos
         (_checked y _track_keys) y no en el checkbox y el combo: Import,
         Preview y los botones leen eso, este o no abierta la pestana.
         Si un shot falla a mitad del import, un cartel dice cual y que quedo
         importado. El combo de Track ocupa siempre su celda (_TrackComboBox).
  v1.57: El escaneo de las carpetas ya no congela Nuke Studio: lee la media en
         otro hilo (_ScanTask, LGA_import_shots_scan) y la ventana de import se
         abre completa al terminar. Si tarda, sale una ventana de espera que
         se puede cancelar. Los EXR se leen juntos en pocas llamadas a oiiotool. Un
         segundo Import Shot durante el escaneo trae esa espera al frente, que
         dice que shots no se sumaron. Al terminar se saltea lo que otra ventana
         haya importado mientras tanto.
  v1.56: La ultima version de CG sale de la base de la app que tiene el
         proyecto (LGA_NKS_ProjectBackend).
  v1.55: Destino Bin only: el SeqRef, el MOV de un plate en EXR y los MOV
         desconocidos van al bin y dejan de salir en rojo. Un EditRef o un publish
         cuyo track no existe (_comp_, _roto_...) lo propone como nuevo y se crea
         al importar. En el bulk, un shot sin nada para el timeline se saltea con
         aviso en vez de frenar a los demas. Abrir un segundo Bulk Import ya no
         cierra los dos (_keep_open).
  v1.54: El SeqRef tildado se importa a su bin, como dice su tooltip: antes se
         salteaba sin avisar. Un shot cuyo nombre es el comienzo de otro
         (PROJA_0010 y PROJA_0010_SUP) ya no se da por existente.
  v1.53: Todo plate sale con track sugerido (LGA_import_shots_tracks): los que
         no tienen letra van al siguiente track libre, los cortos comparten
         track dentro del largo del aPlate y los tracks que faltan se crean en
         su lugar al importar. Preview e import usan la misma seleccion
         (_split_checked_rows) y se avisa lo tildado que no va a entrar. Los dos
         imports aseguran la secuencia abierta: poner In/Out asi cerraba NKS.
         Tooltips propios.
  v1.52: _stop_previous_listener() en setup_debug_logging() guardando el
         QueueListener en logger._lga_queue_listener.
  v1.51: TASK_FOLDERS toma el nombre de carpeta de task_folder_name()
         (`Comp`, `DMP`), la convencion del 2026-12-02. El publish de cada
         task se busca por sufijo con resolve_stage_folder(): DMP publica en
         `3_publish` y los shots viejos con `4_publish` se siguen leyendo.
  v1.50: Planos realentados: el largo del shot (lo que se empuja y lo que
         dibuja el preview del bulk) sale de _shot_frames(), el plate o el
         item a importar mas largo si lo supera. Antes era solo el plate, y
         un comp retimeado (plate 74, comp 92) y su EditRef quedaban encima
         del shot siguiente. El pie del preview avisa el retime.

  v1.49: Dos correcciones de colocacion. (1) Un render publicado que
         arranca antes que el plate (1000 contra 1001) trae el slate en ese
         frame: _trim_render_slates() lo saltea (source_in) y el 1001 del
         render queda alineado con el 1001 del plate; el rango recortado
         vale para la tabla, el preview y los handles del EditRef. (2) El
         nuevo shot se coloca en insert_frame y el empuje ya no mueve los
         clips del shot anterior que cruzan el punto de insercion
         (keep_names). Antes, un comp anterior con el slate entero cruzaba
         ese punto, se movia y el nuevo shot caia encima del anterior. Si el
         anterior desborda sobre el siguiente, el nuevo arranca despues de
         su ultimo frame.

  v1.48: main(shot_roots=None) acepta las carpetas ya elegidas, para el drop
         de carpetas sobre el Edit Panel: con shot_roots no abre el selector
         ni pisa la ultima carpeta que recuerda el browser. Sin argumento
         funciona igual que antes.

  v1.47: La tabla de Transcode Plates muestra Skipped en el plate salteado
         desde la cola y el resumen final cuenta salteadas aparte de errores.
         Un error fatal del worker ya no cierra la ventana con plates suyos
         todavia en fila: solo se loguea y la cola la cierra al terminar.
         "Cancelado" pasa a "Cancelled".
  v1.46: TASK_FOLDERS lleva el nombre de carpeta en minuscula (`comp`,
         `dmp`), la convencion unica para crear. La lectura no cambia: cada
         carpeta se resuelve contra el disco con resolve_task_folder().
  v1.45: El aviso de un overwrite rechazado en el log del panel pasa a
         ingles ("Overwrite aborted"), igual que el mensaje que lo sigue.
  v1.44: La ultima version de CG sale de la DB de PipeSync, por fecha de
         subida, y no del numero mas alto de la carpeta: cada disciplina
         lleva su propio contador. La correspondencia entre la carpeta de
         publish y la version de Flow se compara por (disciplina, numero) y
         no por nombre completo, porque el version_code de Flow trae
         sufijos que la carpeta no tiene. Sin DB no se marca ninguna como
         ultima, que es preferible a marcar la equivocada.
  v1.43: Corrige la INSERCION de tracks, que era el bug de fondo, y con eso
         revierte el movimiento de `_cg_` que hizo la v1.42. El track nuevo
         queda siempre justo DEBAJO de video_tracks[insert_at], asi que
         insert_at tiene que ser el vecino de ARRIBA (upper_idx); el codigo
         usaba lower_idx, o sea el de abajo, y la rama de fallback usaba la
         convencion opuesta. Todo track creado desde el combo caia mal, no
         solo el de CG. La lista _IMPORT_TRACK_ORDER va de abajo hacia
         arriba y `_cg_` vuelve a su lugar original, antes de `_comp_`.
         OJO: la nota de la v1.42 describe la mecanica al reves; se deja
         como esta -las entradas viejas no se reescriben- y la buena es
         esta. Verificado con 5040 permutaciones de creacion desde una
         secuencia vacia, chequeando el orden despues de cada insercion.
  v1.42: Dos correcciones sobre el soporte de CG. `_cg_` estaba ANTES de
         `_comp_` en _IMPORT_TRACK_ORDER, y en esa lista antes es MAS
         ARRIBA -lo demuestra la mecanica de _create_plate_track, donde
         insert_at es siempre el indice del vecino que queda arriba-, asi
         que el track de CG caia encima del de comp. Y el nombre de la
         carpeta de task se resuelve contra el disco: los shots creados
         con la convencion vieja la tienen en minuscula y en macOS esa no
         es la misma carpeta que la capitalizada.
  v1.41: Reconoce la task/track CG (contexto client) como una task de
         primera clase: nuevo _CLR_CG (naranja familia 3D, via
         get_task_color(CG_TASK_NAME)), _cg_ sumado a _IMPORT_TRACK_ORDER
         justo debajo de _comp_ (stack client: BurnIn > _comp_ > _cg_ >
         plates) y a los dicts/tuplas de color y v000 que ya cubrian
         comp/roto/cleanup/dmp. TASK_FOLDERS historico (comp/roto/cleanup/
         dmp) no se toca; se agrega _task_folders_for_context(), que suma
         CG solo si LGA_NKS_TaskScope.is_track_task_active() dice que el
         contexto activo es client, para que _scan_publish_folders() la
         detecte por CARPETA de publish (nunca por filename: una entrega
         CG no lleva el token "cg", lleva el stream). En CG la ultima
         version se calcula POR STREAM (nuevo _stream_token()): una carpeta
         CG junta layout, lighting, anim... cada uno con su propia
         numeracion, y el maximo global dejaba a todos menos uno sin marcar
         como ultimo. El token saca TODOS los sufijos _vNNN y no solo el
         ultimo: con un nombre de doble version (`..._layout_v001_v002`) el
         stream quedaba partido en dos grupos y las dos carpetas salian
         marcadas como ultima. Las demas tasks conservan el maximo por
         carpeta y sus dicts de resultado no cambian de claves. Sin cambios
         de comportamiento en contexto studio.
  v1.40: Los colores por task (_CLR_COMP/_ROTO/_CLEANUP/_DMP) dejan de estar
         escritos a mano y salen de get_task_color() del catalogo compartido.
         Ya habian derivado: dmp figuraba "#e08033" contra el "#CACA3B" del
         catalogo. De paso se consolidan los cuatro sitios que tenian los hex
         inline sin pasar por las variables (los dos gradientes de PUBLISH).
         "#e08033" queda libre para su otro rol en este archivo: el aviso de
         handle asimetrico.
  v1.39: Las pestanas usan Style.TABS del modulo en vez de la hoja
         propia: la pestana activa deja de salir en SURFACE_HEADER, dos
         tonos mas clara que su panel, y pasa a WINDOW. Los QColor del
         separador y del gap se repuntan a BORDER_STRONG y WINDOW para
         no quedar desalineados del QSS. ImportShotDialog y
         BulkImportDialog llaman apply_ui_font.
  v1.38: Fin de la migracion de estilo: el QSS suelto que quedaba
         (spinboxes, combos con flecha propia, QSS de rename/transcode,
         labels, log, barra de progreso y header de preview) pasa a
         tokens del modulo; el header seq/shot usa INFO/ENTITY como sus
         ventanas hermanas. Quedan como data los colores por tipo/estado,
         la banda #313131 de secciones, el hover/pressed del link de
         shot, el ambar del footer de omitidos y la maquinaria de tabs
         (paridad con CreateV000).
  v1.37: La columna de checkbox de las tablas media/rename/convert pasa
         de 28 a 34 px: el padding horizontal de item de Style.TABLE
         (6px por lado) achicaba el rect del cell widget y el checkbox
         del pack salia recortado a la derecha.
  v1.36: Migracion al modulo de estilo LGA_UI_Style_HieroTools: los
         bloques QSS locales (_DIALOG_STYLE, _TABLE_STYLE, _BTN_*) pasan
         a las hojas del modulo, la hoja de tabs se arma con tokens de
         la paleta, y _show_tool_message/_show_shot_exists_confirm usan
         el helper LGA_NKS_MessageBox. Los colores por tipo/estado de la
         preview quedan: son data de la tool, no estilo.
  v1.35: Los carteles de aviso pasan al helper LGA_NKS_MessageBox con el
         estilo del pack.
  v1.34: Los tres barridos de ventanas ajenas dejan de usar
         QApplication.topLevelWidgets() a pelo y pasan por
         iter_live_widgets(only_top_level=True) + safe_widget_call.
  v1.33: Los tabs suman margen horizontal configurable mediante
         ANCHO_TAB_EXRA, aplicado a izquierda y derecha.
  v1.32: Las versiones V000 importadas se colocan deshabilitadas en el
         timeline, tanto en single como en bulk.
  v1.31: Bulk footer: se elimina botón Cancel y se agrega
         "Import All (N shots) and Create V000". En single y bulk,
         la apertura post-import de CreateV000 ahora pasa contextos
         explícitos por shot (shot_root/shot_code/rango) para soportar
         tabs multi-shot en CreateV000 sin depender del playhead.
  v1.30: Las opciones del dropdown Track usan los colores del Preview,
         incluyendo variante greyed para filas de versiones viejas.
  v1.29: La columna Track usa los mismos colores que los nombres de track del
         Preview; versiones viejas conservan el tono pero quedan desaturadas.
  v1.28: Preview V000 conserva fondo/texto V000 pero usa el borde de la
         task correspondiente (comp, roto, cleanup, dmp, etc.).
  v1.27: Bulk Import con seleccion multiple de carpetas, tabs editables por
         shot, preview grafico combinado con chips proporcionales y colores,
         tabs de ancho natural, resumen compacto de omitidos y ejecucion en
         un unico undo. Rename/Transcode quedan controlados por flag global.
         Fix UI Bulk: reutiliza _ImportShotTabBar + _HeaderSeparator para
         respetar el ancho real del shot name y mantener el gap visual bajo
         el tab activo. Agrega logs de diagnostico de tabs Bulk.
         Fix follow-up: evita refresh del header en _BulkShotPanel (no tiene
         _tab_bar propio), corrige ancho visible del tab bar del Bulk y guarda
         la ultima carpeta navegada del browser (no el shot seleccionado).
         Fix altura tabs: tabSizeHint impone minimo de 48px y el log Bulk
         registra alturas reales/sugeridas del tab bar, header y cada tab.
         Fix layout header Bulk: deja 2px sobre los tabs y permite que el
         tab bar use todo el ancho libre antes de mostrar flechas de scroll.
         Ajuste Track: el valor "sin track" se muestra en rojo y bold.
         Ajuste visual: elimina el borde QDialog extra de cada panel Bulk y
         separa con linea oscura los tabs no seleccionados adyacentes.
         Los separadores inactivos cubren todo el alto y el ultimo tab suma
         borde derecho cuando no esta seleccionado.
         Import individual: Preview Timeline pasa de boton/sub-vista a tab
         principal PREVIEW, a la derecha de IMPORT.
         Fix preview/import tracks: dropdown de Track usa orden visual real del
         timeline (igual al preview), soporta tracks duplicados por nombre con
         clave unica name||bt_index, fuerza 1 clip por track desasignando el
         anterior al reusar track, y respeta esa seleccion exacta en preview e
         import real (single + bulk). Bulk agrega seccion "SIN TRACK ASIGNADO".
         Agrega variables editables para chips greyed out y color verde de
         header "Shot Nuevo" (tambien aplicado al bulk).
         Fix color header preview: QSS pisaba ForegroundRole; nuevo
         _PreviewHeaderView pinta por seccion y aplica el verde realmente.
         Centraliza fondo/borde/texto de chips Preview para plate, editref,
         comp, roto, cleanup, dmp, other y v000. Elimina Go Back de Preview.
  v1.26: El browser de seleccion de shot abre en la ultima carpeta elegida,
         guardada persistentemente en ImportShots.ini.
  v1.25: Fix tabs avanzados: no forzar ancho de QTabBar (evita header
         recortado al reabrir), checkbox vuelve a indicador nativo y
         separador del header se repinta al mostrar/ocultar tabs.
  v1.24: Fix visual del checkbox de tabs avanzados y recalculo de ancho
         del QTabBar al mostrar/ocultar Rename y Transcode Plates.
  v1.23: La ventana abre siempre en IMPORT. Agrega checkbox persistente
         "Shot Rename and Transcode tabs" para mostrar/ocultar Rename,
         Transcode Plates y Open Queue; default apagado.
  v1.22: Aumenta padding derecho interno en Prefix/Suffix y agrega
         padding derecho a Delimiter/Frame Number Digit.
  v1.21: Agrega padding derecho interno a la columna Prefix/Suffix.
  v1.20: Ajuste de anchos en Rename: Search & Replace pierde espacio,
         Prefix/Suffix gana ese ancho mas padding liberado del preset.
  v1.19: Rename igualado a MediaTools: labels sin numero de step,
         nueva columna Prefix/Suffix persistente y en presets, boton
         "Reset Values", pipeline de preview de 6 stages.
  v1.18: Fix apertura Import Shot: Rename ahora tolera items sin path valido
         usando fallbacks y no bloquea la creacion de la ventana.
  v1.17: Si existe el shot en el timeline, permite igualmente continuar
  v1.16: Transcode Plates: Forzar dimensiones pares (recomendado) ahora visible
         en el tab Transcode. Y arreglo de UI
  v1.15: Transcode Plates: DWAA usa compression fija 45 sin slider/spinbox.
         Upscale bloqueado siempre; se elimina el checkbox "Aplicar solo si
         la resolucion origen es mayor".
  v1.14: Tab cycle del tab Rename limitado a los 4 line edits de SR1/SR2
         (excluye swap, case sensitive, combos y botones via NoFocus).
         NoFocus tambien en los botones Save preset, Clear/defaults y
         Run Rename para que no muestren el rectangulo de foco amarillo
         tras navegar con teclado.
  v1.13: Reintroducido el match automatico entre los 4 steps y los presets
         guardados (ahora barato gracias a las mejoras de v1.12). El combo
         muestra el nombre del preset que coincide o "----" si no hay
         match. Removidos todos los logs de timing [RenameLag] y la
         infraestructura de debug en LGA_import_shots_rename.py.
  v1.12: Performance del preview de Rename: nueva funcion
         build_row_ops_for_ui (liviana, sin iterdir) usada por
         _mark_collisions; build_row_ops original sigue usandose en
         execute_ops para enumerar archivo por archivo. Debounce de
         100ms del refresh para que el typing en search/replace sea
         instantaneo. Flush del timer al apretar Run Rename.
  v1.11: Step 1 del rename ahora usa color verde (antes amarillo, chocaba
         con el step 4).
  v1.10: Combo de presets de rename simplificado: ya no se chequea el match
         contra los settings actuales en cada cambio. El combo muestra el
         nombre del preset al cargarlo y pasa a "----" apenas el usuario
         edita cualquier campo. Mas espaciado entre los widgets de col 3.
  v1.09: Dropdown de presets de rename con guardar/borrar (mismo patron
         que el combo de Destino del tab Transcode).
  v1.08: Seccion presets en tab rename
  v1.07: Navegación por tabs (Rename / Transcode Plates / Import).
         Tablas independientes, refresh inteligente con _needs_refresh.
         Import Now directo sin preview obligatorio.
  v1.06: Recalcula insert_frame en el momento exacto de presionar "Import Now"
         para evitar posicion incorrecta cuando multiples ventanas estan abiertas
         y otra termina de importar antes (el frame calculado al abrir la ventana
         quedaba stale tras el push de clips del import previo).
  v1.05: Cola global de transcode (TranscodeQueueManager) con UI Open Queue.
         Dropdown de track con boton "Crear track" integrado en la tabla.
         Boton "Go Back" bloqueado y renombrado a "Transcoding, wait..." durante
         transcode activo o en cola; restaurado al terminar.
  v1.04: Evita abrir dos ventanas de Import Shot para el mismo shot.
         Los avisos de duplicado usan dialogos propios sin iconos, con estilo de la tool.
  v1.03: Boton "Import and Create V000" en la pagina de Import Preview.
         Dialogo no bloqueante (show en lugar de exec_).
  v1.02: In/Out del timeline dentro del bloque de undo; el undo del
         import revierte tambien el cambio de In/Out. Elimina la
         seleccion de clips post-import (reemplazada por la vista).
  v1.01: Ajusta la vista del timeline al shot importado.

____________________________________________________________________
"""

import functools
import os
import re
import sys
import importlib
import logging
import platform
import queue
import subprocess
import threading
import time
import traceback
from pathlib import Path
from logging.handlers import QueueHandler, QueueListener

import hiero.core
import hiero.ui

CURRENT_DIR = Path(__file__).resolve().parent
STARTUP_DIR = CURRENT_DIR.parent
SHARED_DIR = STARTUP_DIR / "LGA_NKS_Shared"
if str(SHARED_DIR) not in sys.path:
    sys.path.insert(0, str(SHARED_DIR))
if str(STARTUP_DIR) not in sys.path:
    sys.path.insert(0, str(STARTUP_DIR))

# ── herramientas externas (rutas relativas a SHARED_DIR) ──────────
# Windows: OIIO_Win/oiiotool.exe y FFmpeg_Win/bin/ffprobe.exe
# macOS/Linux: pendiente de implementar rutas para esas plataformas
_OS = platform.system()
if _OS == "Windows":
    _OIIOTOOL = SHARED_DIR / "OIIO_Win" / "oiiotool.exe"
    _FFPROBE   = SHARED_DIR / "FFmpeg_Win" / "bin" / "ffprobe.exe"
    _SUBPROCESS_EXTRA = {"creationflags": subprocess.CREATE_NO_WINDOW}
else:
    _OIIOTOOL = None
    _FFPROBE   = None
    _SUBPROCESS_EXTRA = {}

from LGA_NKS_Shared.LGA_QtAdapter_HieroTools import (
    QtWidgets,
    QtGui,
    QtCore,
    is_widget_alive,
    iter_live_widgets,
    safe_widget_call,
    without_gc,
    widget_property,
)
from LGA_NKS_Shared.LGA_NKS_MessageBox import (
    show_info,
    show_warning,
    show_error,
    ask_question,
    styled_message_box,
)
from LGA_NKS_Shared.LGA_NKS_TrackStack import insert_video_tracks, lost_links_text
from LGA_NKS_Shared.LGA_UI_CustomTooltip_HieroTools import (
    set_custom_tooltip,
    tooltip_label,
)
from LGA_NKS_Shared.LGA_UI_Style_HieroTools import (
    Style,
    Color,
    Metric,
    apply_ui_font,
    emphasis,
)
from LGA_NKS_Flow_Task_Config import get_task_color
from LGA_NKS_Flow_NamingUtils import clean_base_name, extract_shot_code
from LGA_NKS_TaskScope import (
    CG_TASK_NAME,
    exr_track_for_task,
    is_track_task_active,
    resolve_stage_folder,
    resolve_task_folder,
    task_folder_name,
)
from LGA_NKS_Edit_Panel_py.LGA_tab_width_config import ANCHO_TAB_EXRA


# Flag temporal de feature: con False, Rename/Transcode y Open Queue no se
# construyen como opciones habilitables para el usuario.
RENAME_TRANSCODE_TABS = False

def _has_visible_top_level_by_name(object_name):
    """
    True si hay una ventana top level viva con ese objectName y visible.

    Se barre con iter_live_widgets(only_top_level=True) y no con
    topLevelWidgets() a pelo: esa lista trae wrappers de widgets que Qt ya
    destruyo del lado C++. No se los barre con topLevelWidgets() a pelo por
    consistencia con el fix de allWidgets(), y para saltearlos de una sin
    depender del try/except de cada lectura.
    """
    for widget in iter_live_widgets(only_top_level=True):
        if safe_widget_call(widget, "objectName") != object_name:
            continue
        if safe_widget_call(widget, "isVisible", False):
            return True
    return False


def _has_visible_import_shot_dialogs():
    return _has_visible_top_level_by_name("LGA_ImportShotDialog")


_SCAN_WINDOW_NAME = "LGA_ImportShotScanWindow"
# Una lectura mas corta que esto no muestra la espera: seria un parpadeo.
_SCAN_WINDOW_DELAY_MS = 400
_SCAN_POOL_NAME = "LGA_ImportShotScanPool"


def _running_scan_window():
    """
    La ventana del escaneo en curso, este a la vista o no; None si no hay.

    Se busca entre los widgets de Qt y no en una variable global: cada click
    ejecuta el script de nuevo, con globales nuevas.
    """
    for widget in iter_live_widgets(only_top_level=True):
        if (safe_widget_call(widget, "objectName") == _SCAN_WINDOW_NAME
                and widget_property(widget, "scan_running") == "1"):
            return widget
    return None


def _has_visible_transcode_queue_window():
    return _has_visible_top_level_by_name("LGA_TranscodeQueueWindow")


# During tool development, force the helper to reload on every panel execution.
_TRANSCODE_HELPER = "LGA_NKS_Edit_Panel_py.LGA_import_shots_transcode"
if _TRANSCODE_HELPER in sys.modules:
    del sys.modules[_TRANSCODE_HELPER]
_transcode_mod = importlib.import_module(_TRANSCODE_HELPER)
TranscodeWorker         = _transcode_mod.TranscodeWorker
check_existing_outputs  = _transcode_mod.check_existing_outputs
delete_existing_outputs = _transcode_mod.delete_existing_outputs
show_overwrite_warning  = _transcode_mod.show_overwrite_warning

_TRANSCODE_QUEUE_HELPER = "LGA_NKS_Edit_Panel_py.LGA_import_shots_transcode_queue"
_queue_helper_had_visible_dialogs = _has_visible_import_shot_dialogs()
_queue_helper_reloaded = False

def _transcode_queue_is_busy():
    """True si el manager ya cargado tiene jobs en curso o en fila.

    La cola tambien recibe los Convert to DWAA del Edit Panel, que no tienen
    ventana de Import Shot abierta. Recargar el modulo en ese momento crearia un
    segundo manager: dos conversiones a la vez y una ventana de cola que no ve
    los jobs del primero.
    """
    try:
        manager = getattr(sys.modules[_TRANSCODE_QUEUE_HELPER], "_manager_instance", None)
        return bool(manager is not None and manager.is_busy())
    except Exception:
        return False


if (
    _TRANSCODE_QUEUE_HELPER in sys.modules
    and not _queue_helper_had_visible_dialogs
    and not _transcode_queue_is_busy()
):
    del sys.modules[_TRANSCODE_QUEUE_HELPER]
    _queue_helper_reloaded = True
transcode_queue_mod = importlib.import_module(_TRANSCODE_QUEUE_HELPER)
get_transcode_queue_manager = transcode_queue_mod.get_manager
try:
    transcode_queue_mod.debug_print(
        "queue helper import mode: %s (visible_dialogs=%s)" % (
            "reloaded" if _queue_helper_reloaded else "reused/imported",
            _queue_helper_had_visible_dialogs,
        )
    )
except Exception:
    pass

_SETTINGS_HELPER = "LGA_NKS_Edit_Panel_py.LGA_import_shots_settings"
if _SETTINGS_HELPER in sys.modules:
    del sys.modules[_SETTINGS_HELPER]
settings_mod = importlib.import_module(_SETTINGS_HELPER)

_TRANSCODE_QUEUE_UI_HELPER = "LGA_NKS_Edit_Panel_py.LGA_import_shots_transcode_queue_ui"
_queue_ui_had_visible_windows = (
    _has_visible_import_shot_dialogs() or _has_visible_transcode_queue_window()
)
_queue_ui_reloaded = False
if _TRANSCODE_QUEUE_UI_HELPER in sys.modules and not _queue_ui_had_visible_windows:
    del sys.modules[_TRANSCODE_QUEUE_UI_HELPER]
    _queue_ui_reloaded = True
transcode_queue_ui_mod = importlib.import_module(_TRANSCODE_QUEUE_UI_HELPER)
show_transcode_queue_window = transcode_queue_ui_mod.show_queue_window
try:
    transcode_queue_mod.debug_print(
        "queue UI helper import mode: %s (visible_windows=%s)" % (
            "reloaded" if _queue_ui_reloaded else "reused/imported",
            _queue_ui_had_visible_windows,
        )
    )
except Exception:
    pass

_RENAME_SETTINGS_HELPER = "LGA_NKS_Edit_Panel_py.LGA_import_shots_rename_settings"
if _RENAME_SETTINGS_HELPER in sys.modules:
    del sys.modules[_RENAME_SETTINGS_HELPER]
rename_settings_mod = importlib.import_module(_RENAME_SETTINGS_HELPER)

_RENAME_HELPER = "LGA_NKS_Edit_Panel_py.LGA_import_shots_rename"
if _RENAME_HELPER in sys.modules:
    del sys.modules[_RENAME_HELPER]
rename_mod = importlib.import_module(_RENAME_HELPER)

_TRACKS_HELPER = "LGA_NKS_Edit_Panel_py.LGA_import_shots_tracks"
if _TRACKS_HELPER in sys.modules:
    del sys.modules[_TRACKS_HELPER]
tracks_mod = importlib.import_module(_TRACKS_HELPER)

_SCAN_HELPER = "LGA_NKS_Edit_Panel_py.LGA_import_shots_scan"
if _SCAN_HELPER in sys.modules:
    del sys.modules[_SCAN_HELPER]
scan_mod = importlib.import_module(_SCAN_HELPER)

_PREVIEW_HELPER = "LGA_NKS_Edit_Panel_py.LGA_import_shots_preview"
if _PREVIEW_HELPER in sys.modules:
    del sys.modules[_PREVIEW_HELPER]
preview_mod = importlib.import_module(_PREVIEW_HELPER)
build_import_preview_data = preview_mod.build_import_preview_data
mix_colors                = preview_mod.mix_colors
classify_track_type       = preview_mod.classify_track_type

_TIMELINE_HELPER = "LGA_NKS_Edit_Panel_py.LGA_import_shots_timeline"
if _TIMELINE_HELPER in sys.modules:
    del sys.modules[_TIMELINE_HELPER]
timeline_mod = importlib.import_module(_TIMELINE_HELPER)

_BIN_HELPER = "LGA_NKS_Edit_Panel_py.LGA_import_shots_bin"
if _BIN_HELPER in sys.modules:
    del sys.modules[_BIN_HELPER]
bin_mod = importlib.import_module(_BIN_HELPER)

_BULK_HELPER = "LGA_NKS_Edit_Panel_py.LGA_import_shots_bulk"
if _BULK_HELPER in sys.modules:
    del sys.modules[_BULK_HELPER]
bulk_mod = importlib.import_module(_BULK_HELPER)

# La inyección de debug_print se hace después de que setup_debug_logging() corra
# (ver final del bloque de logging más abajo → _inject_preview_logger())

# ── flags ──────────────────────────────────────────────────────────
# Si True, el transcode escribe a {seq_path}/test_transcode/ y los
# checkboxes "Mover originales" / "Borrar /Originals" quedan inertes.
Transcode_TEST_Mode = False
# Si True, Rename trabaja sobre copia en carpeta "renamned" y no toca originales.
Rename_Test_mode = False

# Debounce del refresh del preview de Rename (ms tras la última edición).
# Evita correr compute_preview en cada keystroke; el preview se actualiza
# cuando el user pausa de tipear.
_RENAME_REFRESH_DEBOUNCE_MS = 100

# ── logging ────────────────────────────────────────────────────────
DEBUG = True
DEBUG_CONSOLE = False
DEBUG_LOG = True
script_start_time = None
debug_log_listener = None
debug_log_context = ""


class RelativeTimeFormatter(logging.Formatter):
    def format(self, record):
        global script_start_time
        if script_start_time is None:
            script_start_time = record.created
        record.relative_time = "%.3fs" % (record.created - script_start_time)
        return super().format(record)


def setup_debug_logging(script_name="ImportShots"):
    global debug_log_listener
    log_path = STARTUP_DIR / "logs" / ("debugPy_%s.log" % script_name)
    log_path.parent.mkdir(exist_ok=True)
    try:
        if log_path.exists() and (
                _has_visible_import_shot_dialogs()
                or _running_scan_window() is not None):
            with log_path.open("a", encoding="utf-8") as fh:
                fh.write("\n--- Nueva ventana: %s ---\n" % time.strftime("%Y-%m-%d %H:%M:%S"))
        else:
            log_path.write_text("Fecha: %s\n" % time.strftime("%Y-%m-%d %H:%M:%S"), encoding="utf-8")
    except Exception:
        pass
    logger = logging.getLogger("%s_logger" % script_name.lower())
    logger.setLevel(logging.DEBUG)
    logger.propagate = False
    if logger.handlers:
        logger.handlers.clear()
    fh = logging.FileHandler(str(log_path), encoding="utf-8")
    fh.setLevel(logging.DEBUG)
    fh.setFormatter(RelativeTimeFormatter("[%(relative_time)s] %(message)s"))
    lq = queue.Queue()
    qh = QueueHandler(lq)
    qh.setLevel(logging.DEBUG)
    logger.addHandler(qh)
    _stop_previous_listener(logger, debug_log_listener)
    debug_log_listener = QueueListener(lq, fh, respect_handler_level=True)
    debug_log_listener.daemon = True
    debug_log_listener.start()
    logger._lga_queue_listener = debug_log_listener
    return logger


def _stop_previous_listener(logger, local_listener=None):
    """Detiene el QueueListener anterior de este logger y cierra sus handlers."""
    for listener in (getattr(logger, "_lga_queue_listener", None), local_listener):
        if listener is None:
            continue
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


debug_logger = setup_debug_logging(script_name="ImportShots")


def set_debug_context(context):
    global debug_log_context
    debug_log_context = str(context or "").strip()


def debug_print(*message, level="info"):
    global script_start_time
    if not (DEBUG and DEBUG_LOG):
        return
    msg = " ".join(str(a) for a in message)
    if debug_log_context:
        msg = "[%s] %s" % (debug_log_context, msg)
    if script_start_time is None:
        script_start_time = time.time()
    getattr(debug_logger, level)(msg)
    if DEBUG and DEBUG_CONSOLE:
        print("[%.3fs] %s" % (time.time() - script_start_time, msg))


def cleanup_logging():
    global debug_log_listener
    if debug_log_listener:
        try:
            debug_log_listener.stop()
        except Exception:
            pass


def _inject_preview_logger():
    """Inyecta debug_print en los módulos auxiliares para que usen el mismo logger."""
    for mod in (preview_mod, timeline_mod, bin_mod, bulk_mod):
        try:
            mod.set_debug_print(debug_print)
        except Exception:
            pass


_inject_preview_logger()


import atexit
atexit.register(cleanup_logging)


# ── color del shotname en columnas Nombre de las tres tablas ─────
SHOTNAME_COLOR = "#B56AB5"  # ✅✅ cambiar aquí para ajustar el magenta en todas las tablas

# ── colores (igual que CreateV000) ────────────────────────────────
PATH_SHOT_COLOR = "#c56cf0"
PATH_SEP_COLOR  = "#bbbbbb"
PATH_LEVEL_COLORS = {
    0: "#ffff66", 1: "#28b5b5", 2: "#ff9a8a", 3: "#0088ff",
    4: "#ffd369", 5: "#28b5b5", 6: "#ff9a8a", 7: "#6bc9ff",
    8: "#ffd369", 9: "#28b5b5", 10: "#ff9a8a", 11: "#6bc9ff",
}

# ── colores de tabla de media (borde izquierdo por tipo de fila) ──
# Los colores por TASK salen del catalogo compartido (LGA_NKS_Flow_Task_Config), que es
# la copia canonica del mundo Python. Antes estaban escritos a mano aca y ya habian
# derivado: dmp figuraba "#e08033" contra el "#CACA3B" del catalogo.
#
# Ojo con "#e08033": en este mismo archivo sigue siendo el color de aviso de handle
# asimetrico. Tenia doble rol, y sacarlo de aca es justamente lo que lo deja libre.
#
# Las variables locales se conservan porque hay 20+ usos y sirven de alias corto.
_CLR_COMP    = get_task_color("comp")      # comp publish
_CLR_ROTO    = get_task_color("roto")      # roto publish
_CLR_CLEANUP = get_task_color("cleanup")   # cleanup publish
_CLR_DMP     = get_task_color("dmp")       # dmp publish
_CLR_CG      = get_task_color(CG_TASK_NAME)  # CG publish (solo client) - naranja familia 3D
_CLR_PLATES  = "#42616d"   # plates input (EXR seq) - NO es una task
_CLR_REFS    = "#aa9e54"   # references (editref / seqref) - NO es una task

_TASK_ROW_COLORS = {
    "comp":    _CLR_COMP,
    "roto":    _CLR_ROTO,
    "cleanup": _CLR_CLEANUP,
    "dmp":     _CLR_DMP,
    CG_TASK_NAME: _CLR_CG,
}
# CG solo existe en contexto client (ver LGA_NKS_TaskScope); en studio esta
# entrada nunca se usa porque _task_folders_for_context() no la agrega ahi.
_TASK_ORDER = {"comp": 0, "roto": 1, "cleanup": 2, "dmp": 3, CG_TASK_NAME: 4}

# ── colores para anotaciones en tabla / dropdowns ─────────────────
# Derivados de la paleta PATH_LEVEL_COLORS pero desaturados ~40 %
# para no competir con el texto base #a7a7a7.
_CLR_AR            = "#a89060"   # aspect ratio          — dorado suave
_CLR_PAR           = "#c4787a"   # pixel aspect ratio    — rosa muted
_CLR_FRAMES        = "#b09040"   # cantidad de frames    — ámbar cálido
_CLR_COMP_ZIP      = "#a06060"   # compresión zip/piz    — rojo suave
_CLR_COMP_DWAA     = "#6a9960"   # compresión dwaa/dwab  — verde suave
_CLR_STATUS_PENDING  = "#5a9ab5" # estado Pendiente      — cian suave
_CLR_STATUS_DONE     = "#6a9960" # estado DONE           — verde suave
_CLR_STATUS_ERROR    = "#a06060" # estado Error          — rojo suave
_CLR_STATUS_UPSCALE  = "#a06060" # estado Upscale (bloq) — rojo suave
_CLR_STATUS_SKIPPED  = Color.WARNING  # salteado desde la cola: no es un error del transcode

# ── colores de botones especiales ──────────────────────────────────
# Botón "Open Queue" — variables para que el usuario las cambies
# fácilmente por el color que quiera (ej. verde) manteniendo patrón.
_QUEUE_BTN_BG_NORMAL = "#3a7b91"  # violeta oscuro normal
_QUEUE_BTN_BG_HOVER  = "#4db4cb"  # violeta claro hover

# ✅✅💾💾 Color de texto para clips de contexto (greyed out) en previews.
_PREVIEW_GREY_TEXT_COLOR = "#565656"
# ✅✅💾💾 Color de borde para clips de contexto (greyed out) en previews.
_PREVIEW_GREY_BORDER_COLOR = "#191919"
# ✅✅💾💾 Color de fondo para clips de contexto (greyed out) en previews.
_PREVIEW_GREY_BG_COLOR = "#191919"

# ✅✅💾💾 Paletas de chips nuevos/no-greyed en Preview.
# Cada tipo expone sus 3 colores: fondo, borde y texto.
# Los valores reproducen exactamente el cálculo histórico:
#   fondo = 35% color base + 65% #1a1a1a
#   borde = color base
#   texto = 75% color base + 25% blanco
_PREVIEW_PLATE_BG_COLOR = "#283237"
_PREVIEW_PLATE_BORDER_COLOR = "#283237"
_PREVIEW_PLATE_TEXT_COLOR = "#718891"

_PREVIEW_EDITREF_BG_COLOR = "#4c482e"
_PREVIEW_EDITREF_BORDER_COLOR = "#4c482e"
_PREVIEW_EDITREF_TEXT_COLOR = "#bfb67e"

_PREVIEW_COMP_BG_COLOR = "#223e5f"
_PREVIEW_COMP_BORDER_COLOR = "#223e5f"
_PREVIEW_COMP_TEXT_COLOR = "#66a0e7"

_PREVIEW_ROTO_BG_COLOR = "#1f533d"
_PREVIEW_ROTO_BORDER_COLOR = "#1f533d"
_PREVIEW_ROTO_TEXT_COLOR = "#5fcf9e"

_PREVIEW_CLEANUP_BG_COLOR = "#1e5655"
_PREVIEW_CLEANUP_BORDER_COLOR = "#1e5655"
_PREVIEW_CLEANUP_TEXT_COLOR = "#5dd5d2"

_PREVIEW_DMP_BG_COLOR = "#5f3d22"
_PREVIEW_DMP_BORDER_COLOR = "#5f3d22"
_PREVIEW_DMP_TEXT_COLOR = "#e79f66"

# CG (solo client): mismo calculo que las demas tasks pero partiendo de
# _CLR_CG (#CA7A3B, naranja familia 3D de LGA_NKS_Flow_Task_Config).
_PREVIEW_CG_BG_COLOR = "#573b25"
_PREVIEW_CG_BORDER_COLOR = "#573b25"
_PREVIEW_CG_TEXT_COLOR = "#d79b6c"

_PREVIEW_OTHER_BG_COLOR = "#2e2e2e"
_PREVIEW_OTHER_BORDER_COLOR = "#2e2e2e"
_PREVIEW_OTHER_TEXT_COLOR = "#7f7f7f"

_PREVIEW_V000_BG_COLOR = "#363636"
_PREVIEW_V000_BORDER_COLOR = "#363636"
_PREVIEW_V000_TEXT_COLOR = "#8E8E8E"

# ✅✅💾💾 BurnIn no usa chip: son tres tiras del mismo color.
_PREVIEW_BURNIN_COLOR = "#c0c0c0"

# ✅✅💾💾 Color del título "Shot Nuevo" (single + bulk preview).
_PREVIEW_NEW_SHOT_HEADER_COLOR = "#6fa96f"
# ✅✅💾💾 Color del título de shots existentes en el bulk preview.
_PREVIEW_EXISTING_SHOT_HEADER_COLOR = "#686868"

_TRACK_KEY_SEP = "||"

# ── constantes de track ────────────────────────────────────────────
BURNIN_TRACK_NAMES = {"burnin", "burn in", "burn_in"}
_DWAA_COMPRESSION_LEVEL = 45

# Token de track de CG ("_cg_"), resuelto desde LGA_NKS_TaskScope en vez de
# hardcodearlo: CG existe solo en contexto client y ahi es una task mas.
_CG_EXR_TRACK = exr_track_for_task(CG_TASK_NAME)

# Items de _input que no son plates. Los plates los clasifica tracks_mod.
REF_KEYWORDS = [
    ("seqref",       None),           # None = solo bin
    ("editrefclean", "EditRefClean"),
    ("editref",      "EditRef"),
]

# Color de un track que todavia no existe y se crea al importar.
_NEW_TRACK_COLOR = "#7aba7a"
# Y el de un item que se queda afuera porque no tiene track.
_NO_TRACK_COLOR = "#e05b5b"
_NEW_TRACK_TOOLTIP = "El track todavía no existe.<br>Se crea al importar, en su lugar."
_BIN_ONLY_TOOLTIP = "Se importa al bin del shot.<br>No se coloca en el timeline."

# Carpeta con la que se crea cada task (`Comp`, `DMP`), de TaskScope. Leer
# no depende del caso: _scan_publish_folders() resuelve contra el disco.
TASK_FOLDERS = {
    "comp":    (task_folder_name("comp"),    "_comp_"),
    "roto":    (task_folder_name("roto"),    "_roto_"),
    "cleanup": (task_folder_name("cleanup"), "_cleanup_"),
    "dmp":     (task_folder_name("dmp"),     "_dmp_"),
}


def _task_folders_for_context(mode=None):
    """TASK_FOLDERS del contexto activo: en client suma la task CG.

    TASK_FOLDERS (comp/roto/cleanup/dmp) queda intacto: es la lista historica
    (dmp no tiene track registrado en GetClip.py; su carpeta si sale de
    TASK_FOLDERS de TaskScope). CG si esta en TaskScope y existe
    SOLO en client (is_track_task_active) -- se agrega aca por CARPETA/TRACK
    de publish, nunca por filename: el filename de una entrega CG lleva el
    stream (layout, lighting, anim...), nunca el token "cg" (ver
    Docu_MultiTask.md, seccion "El concepto de stream en CG"). En modo
    studio esta funcion devuelve exactamente TASK_FOLDERS, sin cambios.
    """
    folders = dict(TASK_FOLDERS)
    if is_track_task_active(CG_TASK_NAME, mode):
        folders[CG_TASK_NAME] = (task_folder_name(CG_TASK_NAME), _CG_EXR_TRACK)
    return folders


EXR_EXTENSIONS  = {".exr"}
MOV_EXTENSIONS  = {".mov", ".mxf", ".mp4"}
IMAGE_EXTENSIONS = {".jpg", ".jpeg", ".png", ".tif", ".tiff", ".dpx"}


# ══════════════════════════════════════════════════════════════════
#  Helpers de carpeta / media
# ══════════════════════════════════════════════════════════════════

def _detect_track_from_name(name):
    """Track de un EditRef; None (solo bin) para un SeqRef o lo desconocido."""
    lower = name.lower()
    for kw, track in REF_KEYWORDS:
        if kw in lower:
            return track   # puede ser None (seqref)
    return None


def _is_plate_track(track_name):
    """True si el nombre de track corresponde a un plate."""
    if not track_name:
        return False
    return str(track_name).strip().lower().endswith("plate")


def _version_number(name):
    """Extrae numero de version de un nombre (v01, v001, v002). Retorna -1 si no hay."""
    m = re.search(r"[_\-]v(\d+)", name, re.IGNORECASE)
    return int(m.group(1)) if m else -1


def _ultima_version_cg_del_shot(shot_root):
    """`version_code` de la ultima version subida de la task CG de este shot.

    Sale de la base local de la app que tiene el proyecto, que es donde esta la
    fecha de subida. El nombre del shot es el de su carpeta, igual que en el
    resto del pipeline.

    Devuelve None si no se puede resolver: sin DB, sin task CG o sin versiones.
    Con None ninguna version de CG queda marcada como ultima, que es mejor que
    marcar la equivocada.
    """
    try:
        try:
            from LGA_NKS_CG_Versions import ultima_version_cg_de_shot
        except ImportError:
            from LGA_NKS_Shared.LGA_NKS_CG_Versions import ultima_version_cg_de_shot
        from LGA_NKS_Shared.LGA_NKS_ProjectBackend import (
            project_scope,
            resolve_clip_backend,
        )

        with project_scope(resolve_clip_backend(str(shot_root))):
            return ultima_version_cg_de_shot(Path(shot_root).name)
    except Exception as exc:
        debug_print("No se pudo resolver la ultima version de CG: %s" % exc)
        return None


def _mismo_codigo(nombre_carpeta, version_code):
    """True si la carpeta de version corresponde a ese `version_code` de Flow.

    Delega en `misma_entrega()` del modulo compartido, que compara por
    (disciplina, numero) y no por nombre completo: el version_code de Flow
    trae sufijos que la carpeta no tiene y una igualdad exacta no matchea
    nunca.
    """
    try:
        try:
            from LGA_NKS_CG_Versions import misma_entrega
        except ImportError:
            from LGA_NKS_Shared.LGA_NKS_CG_Versions import misma_entrega

        return misma_entrega(nombre_carpeta, version_code)
    except Exception as exc:
        debug_print("No se pudo comparar la version de CG: %s" % exc)
        return False


def _is_v000_item(item):
    """True si el item representa una version cero ya existente en disco."""
    for key in ("name", "version_name"):
        value = str(item.get(key) or "")
        if re.search(r'(?:^|[._])v0{2,}(?=$|[._])', value, re.IGNORECASE):
            return True
    return False


def _folder_size_bytes(folder_path):
    """Suma el tamaño en bytes de los archivos directos de una carpeta (no recursivo)."""
    total = 0
    try:
        for f in os.listdir(folder_path):
            p = os.path.join(folder_path, f)
            if os.path.isfile(p):
                try:
                    total += os.path.getsize(p)
                except Exception:
                    pass
    except Exception:
        return 0
    return total


def _format_bytes(n):
    """Formatea bytes a string legible (KB/MB/GB)."""
    if not n:
        return "—"
    for unit in ("B", "KB", "MB", "GB", "TB"):
        if n < 1024.0:
            return ("%.0f %s" % (n, unit)) if unit in ("B", "KB") else ("%.2f %s" % (n, unit))
        n /= 1024.0
    return "%.2f PB" % n


def _scan_exr_sequence(folder_path):
    """Escanea una carpeta y retorna (first_frame, last_frame, count, first_file_path)."""
    try:
        files = sorted(
            f for f in os.listdir(folder_path)
            if os.path.splitext(f)[1].lower() in EXR_EXTENSIONS
        )
    except Exception:
        return None, None, 0, None
    if not files:
        return None, None, 0, None

    def _frame_num(fname):
        m = re.search(r"(\d+)\.exr$", fname, re.IGNORECASE)
        return int(m.group(1)) if m else 0

    frames = [_frame_num(f) for f in files]
    frames = [f for f in frames if f > 0]
    if not frames:
        return None, None, len(files), os.path.join(folder_path, files[0])
    return min(frames), max(frames), len(files), os.path.join(folder_path, files[0])


def _media_reader():
    return scan_mod.MediaReader(
        _OIIOTOOL, _FFPROBE, log=debug_print, popen_kwargs=_SUBPROCESS_EXTRA)


def _scan_input_folder(shot_root, media=None):
    """
    Escanea {shot_root}/_input/ y retorna lista de dicts con info de cada item.
    `media` lee la metadata (read_exr / read_mov); sin el, archivo por archivo.
    Cada dict: {name, path, kind, track, first_frame, last_frame, frame_count,
                first_file, width, height, fps, compression, is_latest, version_num}
    kind: 'exr_seq' | 'mov' | 'other'
    """
    input_dir = Path(shot_root) / "_input"
    if not input_dir.exists():
        return []
    media = media or _media_reader()

    items = []

    # 1. Subcarpetas ➜ secuencias EXR
    try:
        subdirs = sorted(d for d in input_dir.iterdir() if d.is_dir())
    except Exception:
        subdirs = []

    # Agrupar por nombre base (sin version) para detectar la mas alta
    plate_groups = {}  # base_key ➜ [subdir, ...]
    for sd in subdirs:
        first_f, last_f, count, first_file = _scan_exr_sequence(str(sd))
        if count == 0:
            continue
        track = _detect_track_from_name(sd.name)
        # Agrupar: quitamos la parte _vNN al final para la clave de grupo
        base_key = re.sub(r"[_\-]v\d+$", "", sd.name, flags=re.IGNORECASE).lower()
        plate_groups.setdefault(base_key, []).append({
            "name": sd.name,
            "path": str(sd),
            "kind": "exr_seq",
            "track": track,
            "first_frame": first_f,
            "last_frame": last_f,
            "frame_count": count,
            "first_file": first_file,
            "version_num": _version_number(sd.name),
        })

    for base_key, group in plate_groups.items():
        group.sort(key=lambda x: x["version_num"])
        max_ver = max(x["version_num"] for x in group)
        has_multiple_versions = len(group) > 1
        for entry in group:
            entry["is_latest"] = (entry["version_num"] == max_ver)
            entry["has_multiple_versions"] = has_multiple_versions
            # Leer metadata solo del primer archivo
            w, h, fps, comp, bd, ch, par = (None,) * 7
            if entry["first_file"]:
                w, h, fps, comp, bd, ch, par = media.read_exr(entry["first_file"])
            entry.update({"width": w, "height": h, "fps": fps, "compression": comp,
                          "bitdepth": bd, "channels": ch, "pixel_aspect_ratio": par})
            items.append(entry)

    # 2. Archivos sueltos en _input/
    try:
        loose = sorted(f for f in input_dir.iterdir() if f.is_file())
    except Exception:
        loose = []

    # Agrupar MOVs por "clave de track" para detectar versiones, igual que EXR seqs.
    # Regla de agrupación:
    #   - Track nombrado (EditRef, EditRefClean, aPlate, …) → clave = "track:<track>"
    #     Todas las versiones de un EditRef van al mismo grupo.
    #   - Track None (seqref) o desconocido ("?") → clave = "name:<base_sin_version>"
    #     Se agrupan por nombre base; archivos sin relación no se mezclan.
    mov_groups = {}  # clave → [entry_dict, ...]

    for f in loose:
        ext = f.suffix.lower()
        if ext in MOV_EXTENSIONS:
            # Un MOV plate se clasifica abajo con mark_plates(), igual que un EXR.
            stem_lower = f.stem.lower()
            if "seqref" in stem_lower:
                track = None          # bin only
            elif "editrefclean" in stem_lower:
                track = "EditRefClean"
            elif "editref" in stem_lower:
                track = "EditRef"
            else:
                track = "?"           # desconocido, usuario decide
            mw, mh, mfps, mcodec, mnb = media.read_mov(str(f))
            entry = {
                "name": f.stem,
                "path": str(f),
                "kind": "mov",
                "ext": f.suffix.lstrip(".").upper(),  # "MOV", "MXF", "MP4"
                "track": track,
                "first_frame": 1 if mnb else None,
                "last_frame": mnb,
                "frame_count": mnb,
                "first_file": str(f),
                "width": mw, "height": mh, "fps": mfps, "compression": mcodec,
                "bitdepth": None, "channels": None,
                "is_latest": True,           # se actualiza en el paso de versioning
                "has_multiple_versions": False,
                "version_num": _version_number(f.stem),
            }
            if track and track != "?":
                group_key = "track:" + track
            else:
                base = re.sub(r"[_\-]v\d+$", "", f.stem, flags=re.IGNORECASE).lower()
                group_key = "name:" + base
            mov_groups.setdefault(group_key, []).append(entry)

        elif ext in IMAGE_EXTENSIONS:
            items.append({
                "name": f.name,
                "path": str(f),
                "kind": "other",
                "track": None,
                "first_frame": None, "last_frame": None, "frame_count": None,
                "first_file": str(f),
                "width": None, "height": None, "fps": None, "compression": None,
                "bitdepth": None, "channels": None,
                "is_latest": True,
                "version_num": -1,
            })

    # Aplicar versioning a cada grupo de MOVs (mismo patrón que EXR seqs)
    for group_key, group in mov_groups.items():
        group.sort(key=lambda x: x["version_num"])
        max_ver = max(x["version_num"] for x in group)
        has_multiple = len(group) > 1
        for entry in group:
            # Si ningún archivo tiene número de versión (max_ver == -1), todos son "latest"
            entry["is_latest"] = (entry["version_num"] == max_ver or max_ver == -1)
            entry["has_multiple_versions"] = has_multiple
        items.extend(group)

    tracks_mod.mark_plates(items)

    # Ordenar: plates por track-name luego version, movs, otros
    def _sort_key(x):
        order = {"exr_seq": 0, "mov": 1, "other": 2}
        return (order.get(x["kind"], 9), x.get("track") or "zzz", x["version_num"])

    items.sort(key=_sort_key)
    return items


def _scan_publish_folders(shot_root, media=None, task_folders=None):
    """
    Con `task_folders` (el escaneo en otro hilo) toca solo el disco, y quien
    llama marca despues la ultima version de CG con _mark_latest_cg().

    Escanea las carpetas de task en shot_root y retorna una lista de dicts,
    una entrada por cada version encontrada (no solo la mas alta).
    Cada dict incluye is_latest=True solo para la version mas alta de cada task.
    Orden: por task (insertion order de _task_folders_for_context()), luego
    version descendente. En client suma la task CG (ver esa funcion); en
    studio es exactamente TASK_FOLDERS.
    """
    results = []
    shot_path = Path(shot_root)
    media = media or _media_reader()
    folders = _task_folders_for_context() if task_folders is None else task_folders
    for task, (folder_name, track) in folders.items():
        # El nombre de la carpeta se resuelve contra el disco: un shot puede
        # tenerla con otro caso (`comp/`) y en macOS esa no es la misma
        # carpeta que `Comp/`.
        task_dir = shot_path / resolve_task_folder(shot_root, task, default=folder_name)
        if not task_dir.exists():
            continue
        # Por sufijo: Comp publica en `4_publish`, DMP en `3_publish`.
        publish_dir = task_dir / resolve_stage_folder(str(task_dir), "publish", task)
        if not publish_dir.exists():
            continue

        # Buscar TODAS las subcarpetas de version
        try:
            version_dirs = [
                d for d in publish_dir.iterdir()
                if d.is_dir() and re.search(r"_v\d+$", d.name, re.IGNORECASE)
            ]
        except Exception:
            version_dirs = []

        if not version_dirs:
            continue

        # Ordenar descendente (mayor version primero)
        version_dirs.sort(key=lambda d: _version_number(d.name), reverse=True)
        max_ver = _version_number(version_dirs[0].name)

        # En CG el numero no decide cual es la ultima: ver _mark_latest_cg().
        # Las demas tasks conservan el maximo por numero, como siempre.
        es_cg = task == CG_TASK_NAME

        for vd in version_dirs:
            first_f, last_f, count, first_file = _scan_exr_sequence(str(vd))
            w, h, fps, comp, bd, ch, par = (None,) * 7
            if first_file:
                w, h, fps, comp, bd, ch, par = media.read_exr(first_file)
            ver_num = _version_number(vd.name)
            item = {
                "task": task, "folder_name": folder_name, "track": track,
                "publish_exists": True, "has_versions": True,
                "version_dir": str(vd), "version_name": vd.name,
                "version_num": ver_num,
                "is_latest": not es_cg and ver_num == max_ver,
                "first_file": first_file,
                "first_frame": first_f, "last_frame": last_f, "frame_count": count,
                "width": w, "height": h, "fps": fps, "compression": comp,
                "bitdepth": bd, "channels": ch, "pixel_aspect_ratio": par,
                "path": str(vd),
                # Campos normalizados para compatibilidad con import_item_to_bin:
                "kind": "exr_seq",   # publish items son siempre EXR sequences
                "name": vd.name,     # nombre de la versión (ej. TEST_013_020_comp_v02)
            }
            results.append(item)

    if task_folders is None:
        _mark_latest_cg(shot_root, results)
    return results


def _mark_latest_cg(shot_root, publish_items):
    """
    Marca la ultima version de CG de un shot.

    La task junta entregas de varias disciplinas y cada una lleva su propio
    contador, asi que un `lighting_v004` puede ser mas nuevo que un
    `animation_v013`. La ultima es la ULTIMA SUBIDA, y esa fecha solo esta en
    la DB de la app: el disco no la tiene (la mtime de la carpeta cambia por
    cualquier motivo). Si no se puede consultar la DB, ninguna version de CG
    queda marcada como ultima, que es preferible a marcar la equivocada.
    """
    cg_items = [it for it in publish_items if it["task"] == CG_TASK_NAME]
    if not cg_items:
        return
    ultima_cg = _ultima_version_cg_del_shot(shot_root)
    for it in cg_items:
        it["is_latest"] = _mismo_codigo(it["version_name"], ultima_cg)


def _scan_shots(shot_roots, task_folders, reader):
    """
    Escanea varios shots leyendo toda la media junta. Corre en otro hilo: solo
    disco y procesos. Retorna [(input_items, publish_items), ...] en el orden de
    `shot_roots`, sin la ultima version de CG marcada.
    """
    def scan(media):
        found = []
        for root in shot_roots:
            reader.check_cancelled()
            found.append((
                _scan_input_folder(root, media),
                _scan_publish_folders(root, media, task_folders),
            ))
        return found

    # Primera pasada: que archivos hay que leer. La segunda arma los items con
    # la metadata ya leida.
    paths = scan_mod.MediaPaths()
    scan(paths)
    reader.preload(paths.exrs, paths.movs)
    return scan(reader)


def _trim_render_slates(input_items, publish_items):
    """
    Saca de los renders publicados los frames que van antes del primer frame
    del plate. Un render que arranca en 1000 contra un plate que arranca en
    1001 trae el slate en el 1000: ese frame no se ve, y el 1001 del render
    queda alineado con el 1001 del plate.

    Modifica cada item en el lugar, para que la tabla, el preview, los
    handles del EditRef y la colocacion usen el rango ya recortado:
      slate_frames  frames salteados de cabeza (el source_in de la colocacion)
      first_frame   pasa a ser el del plate
      frame_count   baja en slate_frames
    Se puede llamar mas de una vez: un item ya recortado no se toca.
    Retorna la cantidad de items recortados.
    """
    plate_firsts = [
        it.get("first_frame") for it in _latest_plates(input_items)
        if it.get("first_frame") is not None
    ]
    if not plate_firsts:
        return 0
    plate_first = min(plate_firsts)

    trimmed = 0
    for it in publish_items:
        if it.get("kind") != "exr_seq" or it.get("slate_frames"):
            continue
        first = it.get("first_frame")
        count = it.get("frame_count") or 0
        if first is None or first >= plate_first:
            continue
        slate = plate_first - first
        if slate >= count:
            continue  # el render entero quedaria afuera: no es un slate
        it["slate_frames"] = slate
        it["first_frame"] = plate_first
        it["frame_count"] = count - slate
        trimmed += 1
        debug_print(
            "_trim_render_slates: '%s' arranca en %d y el plate en %d → se saltean"
            " %d frame(s) de slate (%df quedan en el timeline)"
            % (it.get("name"), first, plate_first, slate, it["frame_count"])
        )
    return trimmed


def _latest_plates(input_items):
    """Ultima version de los plates con letra (o de todo EXR si no hay).

    Los extras (chrome balls, charts, witness) no cuentan: el largo del shot y
    el primer frame los define el aPlate, no una referencia.
    """
    latest = [it for it in input_items
              if it.get("kind") == "exr_seq" and it.get("is_latest")]
    return [it for it in latest if tracks_mod.is_main_plate(it)] or latest


def _plate_frames(input_items):
    """
    Frames del plate mas largo (ver _latest_plates). Nunca menos que el largo en
    el que se agrupan los cortos: con el aPlate solo en MOV, _latest_plates no lo
    ve y el grupo caia encima del shot siguiente.
    """
    return max([it.get("frame_count") or 0 for it in _latest_plates(input_items)]
               + [tracks_mod.plate_capacity(input_items)])


def _shot_frames(input_items, items):
    """
    Largo del shot en el timeline: el plate, o el item a importar mas largo si
    lo supera. Un render de comp de un plano realentado (retime) tiene mas
    frames que su plate -medido: plate 74, comp 92 sin el slate, EditRef 76
    centrado con 8 de handle sobre el comp-, y si el shot reservaba solo el
    plate, el comp y el EditRef quedaban encima del shot siguiente.
    `items` son los dicts que se van a importar (frame_count ya sin slate).
    """
    longest = max((tracks_mod.timeline_frames(it) for it in items), default=0)
    return max(_plate_frames(input_items), longest)


def _default_import_items(input_items, publish_items):
    """Los items que el dialogo propone de entrada: ultima version de cada EXR."""
    return [
        it for it in list(input_items) + list(publish_items)
        if it.get("kind") == "exr_seq" and it.get("is_latest")
    ]


# ══════════════════════════════════════════════════════════════════
#  Helpers de timeline
# ══════════════════════════════════════════════════════════════════

def _is_burnin_track(track_name):
    return track_name.lower().strip() in BURNIN_TRACK_NAMES


def _make_track_key(track_name, bt_index):
    """Clave estable para diferenciar tracks con el mismo nombre."""
    return "%s%s%d" % (str(track_name), _TRACK_KEY_SEP, int(bt_index))


def _parse_track_key(track_ref):
    """
    track_ref puede ser:
      - "TrackName||<bt_index>" (clave única)
      - "TrackName" (legado)
    Retorna (track_name, bt_index|None).
    """
    text = str(track_ref or "")
    if _TRACK_KEY_SEP in text:
        name, idx_txt = text.rsplit(_TRACK_KEY_SEP, 1)
        try:
            return name, int(idx_txt)
        except Exception:
            return name, None
    return text, None


def _collect_sequence_track_entries(seq):
    """
    Lista de tracks en orden visual top→bottom, excluyendo BurnIn.
    Incluye:
      - key:      track_name||bt_index (único aunque haya duplicados)
      - name:     nombre real del track en Hiero
      - display:  label para UI (si hay duplicados, agrega sufijo (1), (2), ...)
      - bt_index: índice bt-order en seq.videoTracks()
    """
    if not seq:
        return []
    try:
        tracks_bt = list(seq.videoTracks())  # bt-order
    except Exception:
        return []

    total_by_name = {}
    for track in tracks_bt:
        tname = track.name()
        if _is_burnin_track(tname):
            continue
        total_by_name[tname] = total_by_name.get(tname, 0) + 1

    seen_by_name = {}
    entries = []
    for bt_index in range(len(tracks_bt) - 1, -1, -1):  # top→bottom
        track = tracks_bt[bt_index]
        tname = track.name()
        if _is_burnin_track(tname):
            continue
        seen_by_name[tname] = seen_by_name.get(tname, 0) + 1
        occ = seen_by_name[tname]
        display = tname if total_by_name.get(tname, 0) <= 1 else "%s (%d)" % (tname, occ)
        entries.append({
            "key": _make_track_key(tname, bt_index),
            "name": tname,
            "display": display,
            "bt_index": bt_index,
        })
    return entries


def _stack_entries_with_new(seq, new_track_names):
    """_collect_sequence_track_entries() con los tracks a crear en su lugar."""
    by_index = {e["bt_index"]: e for e in _collect_sequence_track_entries(seq)}
    stack = tracks_mod.merged_stack([t.name() for t in seq.videoTracks()], new_track_names)
    entries = []
    for name, bt_index in reversed(stack):
        if bt_index is None:
            entries.append({"key": tracks_mod.new_track_key(name), "name": name,
                            "display": "%s (new)" % name, "bt_index": -1, "is_new": True})
        elif bt_index in by_index:  # BurnIn no figura
            entries.append(by_index[bt_index])
    return entries


def _missing_track_names(seq, track_keys):
    """Tracks que hay que crear para poder usar esas claves de track."""
    wanted = [_parse_track_key(key)[0] for key in track_keys
              if tracks_mod.is_new_track_key(key)]
    return tracks_mod.tracks_to_create([t.name() for t in seq.videoTracks()], wanted)


_SEQUENCE_GONE_TEXT = (
    "The sequence this window was opened for is no longer available.\n"
    "Open it in the timeline and run Import again."
)


def _create_missing_tracks(seq, track_keys, errors):
    """
    Crea los tracks sugeridos que todavia no existen, cada uno en su lugar.
    Se llama dentro del undo del import. Retorna {clave vieja: clave nueva}:
    al intercalar un track cambian los indices de los que quedan arriba. Los
    links que no se pudieron reponer van a `errors`, para el cartel final.
    """
    new_names = _missing_track_names(seq, track_keys)
    if not new_names:
        return {}
    stack = tracks_mod.merged_stack([t.name() for t in seq.videoTracks()], new_names)
    lost = insert_video_tracks(
        seq,
        [hiero.core.VideoTrack(name) if old is None else old for name, old in stack],
        log=debug_print,
    )
    if lost:
        errors.append(lost_links_text(lost))
    debug_print("_create_missing_tracks: creados %s → stack %s"
                % (new_names, [name for name, _old in stack]))
    return tracks_mod.remap_keys(stack)


def _confirm_skipped(parent, title, lines, shots=()):
    """
    Pregunta antes de importar si hay items tildados que no van a entrar o, en el
    bulk, shots sin nada para el timeline. Sin esto el import cerraba como si
    estuviera completo. True para seguir.
    """
    parts = []
    if shots:
        parts.append("These shots have nothing for the timeline and will be "
                     "skipped:\n\n%s" % "\n".join(shots))
    if lines:
        parts.append("These checked items will not be imported, because they have no "
                     "track or another clip already takes it:\n\n%s" % "\n".join(lines))
    if not parts:
        return True
    return ask_question(
        parent, title, "\n\n".join(parts + ["Import the rest?"]),
        yes_text="Import", no_text="Cancel",
    )


def _master_frames(items):
    """Largo sobre el que se centra el EditRef: los extras no cuentan."""
    main = [it for it in items if not it.get("extra_plate")]
    return max((tracks_mod.timeline_frames(it) for it in main or items), default=0)


def _timeline_offsets(track_name, items, master):
    """Offset de cada item de un track respecto del inicio del shot."""
    track_type = classify_track_type(track_name)
    if track_type == "plate":
        return tracks_mod.pack_offsets(items)
    if track_type == "editref":
        frames = [tracks_mod.timeline_frames(it) for it in items]
        return [max(0, master - f) // 2 if f else 0 for f in frames]
    return [0] * len(items)


def _placed_span(groups, master):
    """Frames desde el inicio del shot hasta el final de lo ultimo que se coloca.
    groups: [(nombre de track, items)]."""
    return max((offset + tracks_mod.timeline_frames(item)
                for name, items in groups
                for offset, item in zip(_timeline_offsets(name, items, master), items)),
               default=0)


def _get_shot_name_from_folder(folder_path):
    return Path(folder_path).name


def _collect_timeline_shots(seq):
    """
    Escanea todos los tracks de video no-BurnIn para construir lista de shots
    existentes.

    Agrupa por item.name() y toma el rango completo del shot:
      timeline_in  = min(timelineIn)  entre todos los clips de ese shot
      timeline_out = max(timelineOut) entre todos los clips de ese shot

    Esto evita que un plate corto/offseteado en un track secundario defina
    por error el final del shot cuando existe un comp, plate o editref mas largo
    en otro track.

    Retorna list de {shot_name, timeline_in, timeline_out, track_name, track_names}.
    """
    shots_by_name = {}
    for track in seq.videoTracks():
        tname = track.name()
        if _is_burnin_track(tname):
            continue
        for item in track.items():
            if isinstance(item, hiero.core.EffectTrackItem):
                continue
            try:
                name = item.name()
                tl_in = int(item.timelineIn())
                tl_out = int(item.timelineOut())
            except Exception:
                continue
            if not name:
                continue

            shot_data = shots_by_name.get(name)
            if shot_data is None:
                shots_by_name[name] = {
                    "shot_name": name,
                    "timeline_in": tl_in,
                    "timeline_out": tl_out,
                    "track_name": tname,
                    "track_names": [tname],
                }
                continue

            if tl_in < shot_data["timeline_in"]:
                shot_data["timeline_in"] = tl_in
            if tl_out > shot_data["timeline_out"]:
                shot_data["timeline_out"] = tl_out
                # track_name conserva el track que define el final master.
                shot_data["track_name"] = tname
            if tname not in shot_data["track_names"]:
                shot_data["track_names"].append(tname)

    shots = list(shots_by_name.values())
    shots.sort(key=lambda x: x["timeline_in"])
    return shots


def _is_seqref(item):
    """SeqRef de _input: sin track. Un render publicado puede llevar _SeqRef y no lo es."""
    return item.get("track") is None and "seqref" in (item.get("name") or "").lower()


def _import_bin_only(entries, target_bin, errors):
    """Suma al bin del shot lo que no va al timeline. entries: [(item, color)]."""
    for item, color in entries:
        clip, error = bin_mod.import_item_to_bin(item, target_bin)
        if error:
            errors.append("Bin: %s — %s" % (item.get("name") or "?", error))
            continue
        bin_item = clip.binItem()
        if bin_item is not None:
            bin_item.setColor(QtGui.QColor(color))


def _timeline_check(seq):
    """
    Devuelve in_timeline(nombre, carpeta) para lo que hay ahora en el timeline.
    Doble criterio: nombre del TrackItem O media dentro de la carpeta del shot.
    Lo recorre una sola vez, aunque se pregunte por muchos shots.
    """
    names, media = set(), set()
    for track in seq.videoTracks():
        for item in track.items():
            if isinstance(item, hiero.core.EffectTrackItem):
                continue
            try:
                names.add(item.name().lower())
                fi = item.source().mediaSource().fileinfos()
                if fi:
                    media.add(fi[0].filename().replace("\\", "/").lower())
            except Exception:
                continue

    def in_timeline(shot_name, shot_root):
        # Con la barra final: sin ella PROJA_0010 tambien coincidia con PROJA_0010_SUP.
        folder = shot_root.replace("\\", "/").rstrip("/").lower() + "/"
        return shot_name.lower() in names or any(folder in path for path in media)
    return in_timeline


def _shot_exists_in_timeline(seq, shot_name, shot_root):
    return _timeline_check(seq)(shot_name, shot_root)


def _find_insert_frame(seq, shot_name, duration):
    """
    Determina el frame donde insertar el shot nuevo basandose en orden alfabetico.
    Retorna (insert_frame, frames_to_push, prev_shot_name, next_shot_name).
    prev_shot_name y next_shot_name son los nombres exactos de los shots vecinos
    en el timeline (o None si no existen), para que el preview los busque por nombre.
    """
    shots = _collect_timeline_shots(seq)
    if not shots:
        return 0, 0, None, None

    # Ordenar los shots existentes alfabeticamente por nombre
    shots_alpha = sorted(shots, key=lambda x: x["shot_name"].lower())

    # Encontrar donde encaja el nuevo shot
    insert_before = None
    insert_before_idx = None
    for i, s in enumerate(shots_alpha):
        if shot_name.lower() < s["shot_name"].lower():
            insert_before = s
            insert_before_idx = i
            break

    if insert_before is None:
        # El nuevo shot va al final
        last = max(shots, key=lambda x: x["timeline_out"])
        insert_frame = last["timeline_out"] + 1
        prev_shot_name = shots_alpha[-1]["shot_name"] if shots_alpha else None
        return insert_frame, 0, prev_shot_name, None

    # Insertar antes de insert_before: usamos su timeline_in actual
    insert_frame = insert_before["timeline_in"]
    frames_to_push = duration
    next_shot_name = insert_before["shot_name"]
    prev = shots_alpha[insert_before_idx - 1] if insert_before_idx > 0 else None
    prev_shot_name = prev["shot_name"] if prev else None

    # Si el shot anterior desborda sobre el inicio del siguiente (un comp con
    # el slate del frame 1000 importado entero termina un frame despues que su
    # plate), el nuevo shot arranca despues de ese ultimo frame y el siguiente
    # se empuja lo que falte. Solo si el anterior esta de verdad antes en el
    # timeline: en un timeline desordenado no se corre nada.
    if (prev is not None
            and prev["timeline_in"] < insert_frame <= prev["timeline_out"]):
        overlap = prev["timeline_out"] + 1 - insert_frame
        debug_print(
            "_find_insert_frame: '%s' termina en %d, %d frame(s) despues del inicio de '%s'"
            " (%d) → el nuevo shot arranca en %d"
            % (prev_shot_name, prev["timeline_out"], overlap, next_shot_name,
               insert_frame, prev["timeline_out"] + 1),
            level="warning",
        )
        insert_frame = prev["timeline_out"] + 1
        frames_to_push = duration + overlap
    return insert_frame, frames_to_push, prev_shot_name, next_shot_name


def _shot_names_before(seq, shot_name):
    """Nombres (minuscula) de los shots del timeline que van antes del nuevo."""
    key = shot_name.lower()
    return {
        s["shot_name"].lower()
        for s in _collect_timeline_shots(seq)
        if s["shot_name"].lower() < key
    }


# ══════════════════════════════════════════════════════════════════
#  Helpers UI
# ══════════════════════════════════════════════════════════════════

# Hojas del modulo de estilo del pack. Los nombres locales se conservan
# porque los usan decenas de callsites de este archivo; el contenido ya no
# define ningun hex propio.
_DIALOG_STYLE = Style.FORM
_TABLE_STYLE = Style.TABLE
_BTN_CANCEL = Style.BTN_SECONDARY
_BTN_PRIMARY = Style.BTN_PRIMARY
_BTN_SECONDARY = Style.BTN_SECONDARY
_BTN_SMALL = Style.BTN_SMALL

# Boton "Open Queue": conserva su identidad teal (los dos hex de arriba son
# data de la tool, distinguen la cola del boton de accion violeta y no tienen
# token equivalente en la paleta). La caja copia la del BTN_PRIMARY del pack.
_BTN_QUEUE_OPEN = """
QPushButton {{
    background-color: {normal_bg};
    border: none;
    color: {text};
    padding: 7px 18px;
    border-radius: 5px;
    font-weight: bold;
}}
QPushButton:hover {{ background-color: {hover_bg}; color: {text_on}; }}
QPushButton:disabled {{ background-color: {dis_bg}; color: {dis_text}; border: none; }}
""".format(
    normal_bg=_QUEUE_BTN_BG_NORMAL,
    hover_bg=_QUEUE_BTN_BG_HOVER,
    text=Color.TEXT,
    text_on=Color.TEXT_ON_COLOR,
    dis_bg=Color.ACCENT_DISABLED,
    dis_text=Color.TEXT_DIM,
)

# Sin uso actual. Se conserva por compatibilidad, ya armado con tokens.
_CHECKBOX_STYLE = """
QCheckBox {{
    color: {text};
    spacing: 8px;
    padding: 0px 4px;
}}
QCheckBox:hover {{ color: {text_strong}; }}
""".format(text=Color.TEXT, text_strong=Color.TEXT_STRONG)

# ✅✅ Espacio (px) entre el separador horizontal y la fila de botones de acción.
# Se aplica en todas las páginas (media y convert) para mantener equilibrio visual.
_BTN_ROW_TOP_SPACING = 15


def _show_tool_message(parent, title, message):
    # Cartel estandar del pack (LGA_NKS_MessageBox); reemplaza al QDialog a
    # medida que dibujaba el titulo adentro del cuerpo.
    box = styled_message_box(parent, title, message)
    box.setStandardButtons(QtWidgets.QMessageBox.Ok)
    return box.exec_()


def _show_shot_exists_confirm(shot_name):
    """Muestra aviso de shot duplicado con opcion de continuar. Retorna True si el usuario elige continuar."""
    return ask_question(
        None,
        "Import Shot",
        "El shot '%s' ya existe en el timeline.\n\n"
        "Podés continuar de todas formas si querés importarlo como duplicado."
        % shot_name,
        yes_text="Continue anyway",
        no_text="Cancel",
    )


def _section_label(text):
    lbl = QtWidgets.QLabel(text)
    lbl.setStyleSheet("color: %s; font-weight: bold; padding-top: 4px;" % Color.TEXT_STRONG)
    return lbl


def _rn_escape(text):
    """Minimal HTML escape para nombres de archivo."""
    return text.replace("&", "&amp;").replace("<", "&lt;").replace(">", "&gt;")


def _cell_html_label(html, bg=Color.SURFACE):
    """QLabel con HTML coloreado para usar como cellWidget en tablas.
    Transparente a eventos de mouse para que el cellClicked de la tabla
    siga funcionando correctamente."""
    lbl = QtWidgets.QLabel()
    lbl.setTextFormat(QtCore.Qt.RichText)
    lbl.setText(html)
    lbl.setStyleSheet("background:%s; padding:2px 6px;" % bg)
    lbl.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents, True)
    return lbl


def _set_cell_tooltip(lbl, text):
    """
    Tooltip para un _cell_html_label. Transparente al mouse nunca recibe el
    Enter que lo dispara; sin interaccion de texto, el click sigue de largo
    hasta la tabla igual que antes.
    """
    if text:
        lbl.setAttribute(QtCore.Qt.WA_TransparentForMouseEvents, False)
        lbl.setTextInteractionFlags(QtCore.Qt.NoTextInteraction)
        set_custom_tooltip(lbl, text)


def _comp_color(comp, greyed=False):
    """Devuelve el color HTML para una compresión EXR dada."""
    cl = (comp or "").lower()
    if cl in ("dwaa", "dwab"):
        return "#4a6e4a" if greyed else _CLR_COMP_DWAA
    if cl in ("zip", "zips", "piz"):
        return "#6e4a4a" if greyed else _CLR_COMP_ZIP
    return "#666666" if greyed else "#888888"


def _separator(orientation="h"):
    sep = QtWidgets.QFrame()
    sep.setFrameShape(
        QtWidgets.QFrame.HLine if orientation == "h" else QtWidgets.QFrame.VLine
    )
    sep.setFrameShadow(QtWidgets.QFrame.Sunken)
    sep.setStyleSheet("color: %s; margin: 0px;" % Color.BORDER_STRONG)
    return sep


class GradientTextLabel(QtWidgets.QLabel):
    """QLabel que pinta su texto con un gradiente lineal limitado al ancho del texto."""

    def __init__(self, text, colors, bg_color="#313131", parent=None):
        super().__init__(text, parent)
        self._colors = colors
        self._bg_color = bg_color

    def paintEvent(self, event):
        painter = QtGui.QPainter(self)
        painter.setRenderHint(QtGui.QPainter.TextAntialiasing)
        painter.setFont(self.font())
        # Fondo
        painter.fillRect(self.rect(), QtGui.QColor(self._bg_color))

        # Calcular el bounding rect real del texto
        fm = QtGui.QFontMetrics(self.font())
        text = self.text()
        text_w = fm.horizontalAdvance(text) if hasattr(fm, "horizontalAdvance") else fm.width(text)
        text_h = fm.height()
        margins = self.contentsMargins()
        # Posicion del texto: alineado a la izquierda con padding-left
        x0 = margins.left()
        y0 = (self.height() - text_h) // 2
        text_rect = QtCore.QRect(x0, y0, text_w, text_h)

        # Gradiente horizontal limitado al ancho del texto
        gradient = QtGui.QLinearGradient(x0, 0, x0 + text_w, 0)
        n = len(self._colors)
        for i, c in enumerate(self._colors):
            pos = i / (n - 1) if n > 1 else 0
            gradient.setColorAt(pos, QtGui.QColor(c))
        pen = QtGui.QPen(QtGui.QBrush(gradient), 1)
        painter.setPen(pen)
        painter.drawText(text_rect, QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter, text)
        painter.end()


# ══════════════════════════════════════════════════════════════════
#  ComboBox custom — pinta la flecha con QPainter
# ══════════════════════════════════════════════════════════════════

class _ArrowComboBox(QtWidgets.QComboBox):
    """QComboBox que pinta su propia flecha ▼ via paintEvent.
    Requiere que el stylesheet oculte la flecha nativa con
    `QComboBox::down-arrow { image: none; width:0; height:0; }`."""

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        rect = self.rect()
        cx = rect.right() - 10
        cy = rect.center().y() + 1
        path = QtGui.QPainterPath()
        path.moveTo(cx - 4, cy - 2)
        path.lineTo(cx + 4, cy - 2)
        path.lineTo(cx, cy + 3)
        path.closeSubpath()
        p.fillPath(path, QtGui.QColor(Color.TEXT))
        p.end()


class _TrackComboBox(_ArrowComboBox):
    """
    Combo de la columna Track: su ancho incluye la flecha pintada encima.

    El tamano se lo da la tabla. No ponerle AdjustToContents: con un timer de
    20 ms se encoge a su sizeHint, y el texto y la flecha quedan corridos.
    """

    def sizeHint(self):
        hint = super().sizeHint()
        return QtCore.QSize(hint.width() + 24, hint.height())


# ══════════════════════════════════════════════════════════════════
#  SpinBox custom — dibuja las flechas ▲▼ con QPainter (igual patrón que
#  _ArrowComboBox). La stylesheet oculta las flechas nativas; los botones
#  nativos del SO siguen siendo clickeables (solo se reemplaza la imagen).
# ══════════════════════════════════════════════════════════════════

class _ArrowSpinBox(QtWidgets.QSpinBox):
    """QSpinBox que dibuja sus propias flechas ▲▼ via paintEvent.
    Solución análoga a _ArrowComboBox: los botones nativos funcionan,
    solo se pinta encima. Selección de texto: los colores de selección
    del pack (mismos que Style.LINE_EDIT)."""

    _STYLE = (
        "QSpinBox { background:%(surface)s; border:1px solid %(border)s; color:%(text)s;"
        " padding:2px 20px 2px 4px;"
        " selection-background-color:%(accent)s; selection-color:%(text_strong)s; }"
        "QSpinBox::up-button, QSpinBox::down-button"
        " { background:transparent; border:none; width:18px; }"
        "QSpinBox::up-arrow, QSpinBox::down-arrow"
        " { image:none; width:0; height:0; }"
    ) % {
        "surface": Color.SURFACE,
        "border": Color.BORDER_STRONG,
        "text": Color.TEXT,
        "accent": Color.ACCENT,
        "text_strong": Color.TEXT_STRONG,
    }

    def paintEvent(self, event):
        super().paintEvent(event)
        p = QtGui.QPainter(self)
        p.setRenderHint(QtGui.QPainter.Antialiasing)
        r = self.rect()
        cx = r.right() - 9
        # Flecha ▲ (cuarto superior derecho)
        cy_up = r.height() // 4
        path_up = QtGui.QPainterPath()
        path_up.moveTo(cx - 4, cy_up + 2)
        path_up.lineTo(cx + 4, cy_up + 2)
        path_up.lineTo(cx,     cy_up - 2)
        path_up.closeSubpath()
        p.fillPath(path_up, QtGui.QColor(Color.TEXT))
        # Flecha ▼ (cuarto inferior derecho)
        cy_dn = r.height() * 3 // 4
        path_dn = QtGui.QPainterPath()
        path_dn.moveTo(cx - 4, cy_dn - 2)
        path_dn.lineTo(cx + 4, cy_dn - 2)
        path_dn.lineTo(cx,     cy_dn + 2)
        path_dn.closeSubpath()
        p.fillPath(path_dn, QtGui.QColor(Color.TEXT))
        p.end()


# ══════════════════════════════════════════════════════════════════
#  Stylesheet base para _ArrowComboBox
#  Uso: combo.setStyleSheet(_COMBO_ARROW_STYLE) + combo.setView(QListView())
# ══════════════════════════════════════════════════════════════════

# El popup usa SURFACE_HEADER: es el mismo #2B2B2B que ya usaba el hex, y el
# que pintan tambien los delegates de estos combos.
_COMBO_BASE = (
    "QComboBox { background-color:%(surface)s; border:1px solid %(border)s; "
    "color:%(text)s; padding:3px 6px; }"
    "QComboBox::drop-down { border:0px; width:18px; }"
    "QComboBox::down-arrow { image:none; width:0px; height:0px; }"
    "QComboBox QAbstractItemView { background-color:%(popup)s; color:%(text)s; "
    "selection-background-color:%(surface)s; selection-color:%(text)s; outline:0; }"
) % {
    "surface": Color.SURFACE,
    "border": Color.BORDER_STRONG,
    "text": Color.TEXT,
    "popup": Color.SURFACE_HEADER,
}


def _ar_str(w, h):
    """Devuelve el aspect ratio como '16:9', '2.39:1', etc."""
    if not w or not h:
        return ""
    try:
        from math import gcd
        g = gcd(int(w), int(h))
        rw, rh = int(w) // g, int(h) // g
        if rw <= 32 and rh <= 32:
            return "%d:%d" % (rw, rh)
        return "%.2f:1" % (w / float(h))
    except Exception:
        return ""


# ══════════════════════════════════════════════════════════════════
#  Delegate para combo de resolución (AR en dorado)
# ══════════════════════════════════════════════════════════════════

# Ancho del área de click del ícono de papelera en el dropdown de presets
_PRESET_TRASH_W = 26


class _ResPresetListView(QtWidgets.QListView):
    """QListView usado como popup del combo de resoluciones.

    El QComboBoxPrivateContainer instala un eventFilter en el listview mismo, lo que
    intercepta los MouseButtonRelease antes de que lleguen a nuestro override de
    mouseReleaseEvent. Por eso instalamos nuestro filtro en el viewport(), que NO
    está filtrado por el container.
    """

    def __init__(self, on_delete_cb, parent=None):
        super(_ResPresetListView, self).__init__(parent)
        self._on_delete = on_delete_cb
        self._hovered_trash_row = -1
        self.setMouseTracking(True)

    def showEvent(self, event):
        """Instalamos el filtro en el viewport cuando el popup se muestra."""
        super(_ResPresetListView, self).showEvent(event)
        vp = self.viewport()
        if vp:
            vp.setMouseTracking(True)
            vp.installEventFilter(self)

    def hideEvent(self, event):
        """Limpiamos el hover al cerrar el popup."""
        super(_ResPresetListView, self).hideEvent(event)
        self._hovered_trash_row = -1

    @staticmethod
    def _is_deletable(text):
        t = text.strip()
        return (not t.startswith("Original")
                and t != "Custom..."
                and not t.startswith("Timeline"))

    def _in_trash_zone(self, row, pos):
        m = self.model()
        if not m:
            return False
        vrect = self.visualRect(m.index(row, 0))
        return pos.x() >= vrect.right() - _PRESET_TRASH_W

    def _update_hover(self, pos):
        m = self.model()
        if not m:
            return
        idx = self.indexAt(pos)
        row = idx.row() if idx.isValid() else -1
        new_hover = -1
        if row >= 0:
            text = m.data(m.index(row, 0)) or ""
            if self._is_deletable(text) and self._in_trash_zone(row, pos):
                new_hover = row
        if new_hover != self._hovered_trash_row:
            old = self._hovered_trash_row
            self._hovered_trash_row = new_hover
            vp = self.viewport()
            for r in (old, new_hover):
                if r >= 0:
                    vp.update(self.visualRect(m.index(r, 0)))

    def eventFilter(self, obj, event):
        vp = self.viewport()
        if obj is vp:
            etype = event.type()
            if etype == QtCore.QEvent.MouseMove:
                self._update_hover(event.pos())
            elif etype == QtCore.QEvent.Leave:
                old = self._hovered_trash_row
                self._hovered_trash_row = -1
                m = self.model()
                if m and old >= 0:
                    self.viewport().update(self.visualRect(m.index(old, 0)))
            elif etype == QtCore.QEvent.MouseButtonRelease:
                m = self.model()
                if m:
                    idx = self.indexAt(event.pos())
                    row = idx.row() if idx.isValid() else -1
                    if row >= 0:
                        text = m.data(m.index(row, 0)) or ""
                        if self._is_deletable(text) and self._in_trash_zone(row, event.pos()):
                            self._on_delete(row)
                            return True  # consumir ➜ no seleccionar ni cerrar popup
        return super(_ResPresetListView, self).eventFilter(obj, event)


class _ResPresetDelegate(QtWidgets.QStyledItemDelegate):
    """Pinta items del combo de resoluciones con [AR] en dorado y trash icon a la derecha."""

    _CLR_TEXT = Color.TEXT
    _CLR_AR   = "#a89060"  # data: dorado de aspect ratio, sin token en la paleta

    def __init__(self, list_view, pix_trash, pix_hover, parent=None):
        super(_ResPresetDelegate, self).__init__(parent)
        self._view      = list_view
        self._pix_trash = pix_trash
        self._pix_hover = pix_hover

    @staticmethod
    def _is_deletable(text):
        t = text.strip()
        return (not t.startswith("Original")
                and t != "Custom..."
                and not t.startswith("Timeline"))

    def paint(self, painter, option, index):
        painter.save()
        bg = (QtGui.QColor(Color.SURFACE_SELECTED)
              if (option.state & QtWidgets.QStyle.State_Selected)
              else QtGui.QColor(Color.SURFACE_HEADER))
        painter.fillRect(option.rect, bg)

        text = index.data() or ""
        deletable = self._is_deletable(text)

        # Área de texto: si deletable reservar espacio para el trash
        text_rect = option.rect.adjusted(6, 0, -(_PRESET_TRASH_W + 4) if deletable else -4, 0)

        segments = re.split(r'(\[[^\]]*\])', text)
        fm = painter.fontMetrics()
        x  = text_rect.x()

        for seg in segments:
            if not seg:
                continue
            is_ar = seg.startswith("[")
            painter.setPen(QtGui.QColor(self._CLR_AR if is_ar else self._CLR_TEXT))
            sw = fm.horizontalAdvance(seg)
            painter.drawText(x, text_rect.top(), sw, text_rect.height(),
                             QtCore.Qt.AlignVCenter | QtCore.Qt.AlignLeft, seg)
            x += sw

        if deletable:
            hovered = (self._view._hovered_trash_row == index.row())
            pix = (self._pix_hover if (hovered and self._pix_hover and not self._pix_hover.isNull())
                   else self._pix_trash)
            if pix and not pix.isNull():
                icon_sz = 14
                tx = option.rect.right() - _PRESET_TRASH_W + (_PRESET_TRASH_W - icon_sz) // 2
                ty = option.rect.top() + (option.rect.height() - icon_sz) // 2
                scaled = pix.scaled(icon_sz, icon_sz,
                                    QtCore.Qt.KeepAspectRatio,
                                    QtCore.Qt.SmoothTransformation)
                painter.drawPixmap(tx, ty, scaled)

        painter.restore()

    def sizeHint(self, option, index):
        sh = super(_ResPresetDelegate, self).sizeHint(option, index)
        return sh.expandedTo(QtCore.QSize(0, 24))


# ══════════════════════════════════════════════════════════════════
#  Variantes para el combo de presets del tab Rename.
#  Misma UX (trash icon, hover, click en zona de papelera) que el de
#  resoluciones; sólo cambia la regla de "qué item es deletable":
#  todos lo son excepto los items virtuales "----" y "(sin presets)".
# ══════════════════════════════════════════════════════════════════

_RENAME_PRESET_PLACEHOLDER_NOMATCH = "----"
_RENAME_PRESET_PLACEHOLDER_EMPTY   = "(sin presets)"


def _rename_preset_is_deletable(text):
    t = (text or "").strip()
    if not t:
        return False
    if t == _RENAME_PRESET_PLACEHOLDER_NOMATCH:
        return False
    if t == _RENAME_PRESET_PLACEHOLDER_EMPTY:
        return False
    return True


class _RenamePresetListView(_ResPresetListView):
    @staticmethod
    def _is_deletable(text):
        return _rename_preset_is_deletable(text)


class _RenamePresetDelegate(_ResPresetDelegate):
    @staticmethod
    def _is_deletable(text):
        return _rename_preset_is_deletable(text)


# ══════════════════════════════════════════════════════════════════
#  Delegate para el combo de track
# ══════════════════════════════════════════════════════════════════

class _TrackComboDelegate(QtWidgets.QStyledItemDelegate):
    """Pinta las opciones del combo de track con el color de cada track.

    Un track que todavia no existe va en verde: se crea al importar.
    """

    def __init__(self, color_resolver, greyed=False, parent=None):
        super(_TrackComboDelegate, self).__init__(parent)
        self._color_resolver = color_resolver
        self._greyed = bool(greyed)

    def paint(self, painter, option, index):
        painter.save()
        track_key = index.data(QtCore.Qt.UserRole)
        selected = option.state & QtWidgets.QStyle.State_Selected
        painter.fillRect(option.rect, QtGui.QColor(
            Color.SURFACE_SELECTED if selected else Color.SURFACE_HEADER
        ))
        if track_key is None:
            clr = _NO_TRACK_COLOR
        elif track_key == tracks_mod.BIN_ONLY_KEY:
            clr = Color.TEXT_DIM
        elif tracks_mod.is_new_track_key(track_key):
            clr = _NEW_TRACK_COLOR
        else:
            clr = self._color_resolver(_parse_track_key(track_key)[0], self._greyed)
        painter.setPen(QtGui.QColor(clr))
        painter.drawText(option.rect.adjusted(6, 0, -4, 0),
                         QtCore.Qt.AlignVCenter | QtCore.Qt.AlignLeft,
                         index.data() or "")
        painter.restore()

    def sizeHint(self, option, index):
        sh = super(_TrackComboDelegate, self).sizeHint(option, index)
        return sh.expandedTo(QtCore.QSize(0, 24))


# ══════════════════════════════════════════════════════════════════
#  Dialogo principal
# ══════════════════════════════════════════════════════════════════

class _HeaderSeparator(QtWidgets.QWidget):
    """Línea de 1px debajo del tab header.

    Pinta la línea en `LINE_COLOR` excepto en el rect horizontal del tab
    activo, donde pinta `GAP_COLOR` (= bg del tab activo = bg del body) para
    que el tab seleccionado parezca "abrir" el separador y conectarse
    visualmente con la página debajo.
    """

    # Replican a mano lo que pinta Style.TABS y tienen que seguirlo:
    # LINE_COLOR es el borde del tab activo (BORDER_STRONG) y GAP_COLOR es su
    # fondo, que en Style.TABS es WINDOW -el mismo del panel de abajo-. Si el
    # QSS cambia y estas no, el hueco queda desalineado del tab.
    LINE_COLOR = QtGui.QColor(Color.BORDER_STRONG)
    GAP_COLOR = QtGui.QColor(Color.WINDOW)  # = QTabBar::tab:selected background

    def __init__(self, tab_bar, parent=None):
        super(_HeaderSeparator, self).__init__(parent)
        self._tab_bar = tab_bar
        self.setFixedHeight(1)
        tab_bar.currentChanged.connect(self.update)
        tab_bar.installEventFilter(self)

    def eventFilter(self, obj, event):
        if obj is self._tab_bar:
            etype = event.type()
            if etype in (
                QtCore.QEvent.Resize,
                QtCore.QEvent.Move,
                QtCore.QEvent.LayoutRequest,
                QtCore.QEvent.Show,
                QtCore.QEvent.Hide,
                QtCore.QEvent.StyleChange,
            ):
                self.update()
        return super(_HeaderSeparator, self).eventFilter(obj, event)

    def paintEvent(self, event):
        p = QtGui.QPainter(self)
        p.fillRect(self.rect(), self.LINE_COLOR)
        idx = self._tab_bar.currentIndex()
        if idx < 0:
            return
        rect = self._tab_bar.tabRect(idx)
        if rect.isEmpty():
            return
        # tabRect viene en coords del QTabBar; lo traemos a coords del separador
        top_left_global = self._tab_bar.mapToGlobal(rect.topLeft())
        x = self.mapFromGlobal(top_left_global).x()
        p.fillRect(x, 0, rect.width(), self.height(), self.GAP_COLOR)


class _PreviewHeaderView(QtWidgets.QHeaderView):
    """Header de preview con color configurable por columna.

    QHeaderView::section del stylesheet fuerza un único color y en Hiero pisa
    el ForegroundRole de cada QTableWidgetItem. Este header pinta las secciones
    directamente para que los shots nuevos sean realmente verdes.
    """

    DEFAULT_TEXT_COLOR = Color.TEXT_HEADER
    BACKGROUND_COLOR = Color.SURFACE_HEADER
    BOTTOM_BORDER_COLOR = Color.BORDER_STRONG

    def __init__(self, orientation, parent=None):
        super(_PreviewHeaderView, self).__init__(orientation, parent)
        self._section_text_colors = {}

    def setSectionTextColor(self, logical_index, color):
        self._section_text_colors[int(logical_index)] = QtGui.QColor(color)
        self.updateSection(int(logical_index))

    def clearSectionTextColors(self):
        self._section_text_colors.clear()
        self.viewport().update()

    def paintSection(self, painter, rect, logical_index):
        if not rect.isValid():
            return
        painter.save()
        painter.fillRect(rect, QtGui.QColor(self.BACKGROUND_COLOR))
        painter.setPen(QtGui.QColor(self.BOTTOM_BORDER_COLOR))
        painter.drawLine(rect.left(), rect.bottom(), rect.right(), rect.bottom())

        text = self.model().headerData(
            logical_index, self.orientation(), QtCore.Qt.DisplayRole
        )
        color = self._section_text_colors.get(
            logical_index, QtGui.QColor(self.DEFAULT_TEXT_COLOR)
        )
        painter.setPen(color)
        font = painter.font()
        font.setBold(True)
        painter.setFont(font)
        text_rect = rect.adjusted(8, 0, -8, -1)
        elided = painter.fontMetrics().elidedText(
            str(text or ""), QtCore.Qt.ElideRight, max(0, text_rect.width())
        )
        painter.drawText(text_rect, QtCore.Qt.AlignCenter, elided)
        painter.restore()


class _ImportShotTabBar(QtWidgets.QTabBar):
    """QTabBar con tabSizeHint ampliado en ancho y altura minima.

    Qt calcula el ancho de cada tab usando QFontMetrics sobre el texto crudo,
    sin contemplar `letter-spacing` del QSS. Como aquí el CSS aplica
    letter-spacing 1px, el texto pintado termina siendo más ancho que la
    celda y se cropea en los extremos. Compensamos sumando un margen extra.

    En algunos contextos Qt devuelve un alto insuficiente para el padding
    vertical del QSS. El minimo explicito evita que el layout comprima los
    labels en Y.
    """
    EXTRA_WIDTH = 24  # px adicionales por tab — cubre letter-spacing + aire
    MIN_HEIGHT = 48   # 12px fuente + 16px arriba/abajo + bordes
    # Separador vertical entre dos tabs INACTIVOS: cumple el rol de borde, asi
    # que sale del mismo token que el borde del tab activo en Style.TABS.
    INACTIVE_SEPARATOR_COLOR = QtGui.QColor(Color.BORDER_STRONG)

    def tabSizeHint(self, index):
        s = super(_ImportShotTabBar, self).tabSizeHint(index)
        s.setWidth(s.width() + self.EXTRA_WIDTH + (ANCHO_TAB_EXRA * 2))
        s.setHeight(max(s.height(), self.MIN_HEIGHT))
        return s

    def paintEvent(self, event):
        super(_ImportShotTabBar, self).paintEvent(event)

        # QSS no permite expresar "separar solamente dos tabs inactivos".
        # Dibujamos cada limite solo cuando ninguno de sus lados es el activo.
        current = self.currentIndex()
        painter = QtGui.QPainter(self)
        painter.setPen(self.INACTIVE_SEPARATOR_COLOR)
        for right_index in range(1, self.count()):
            left_index = right_index - 1
            if current in (left_index, right_index):
                continue
            left_rect = self.tabRect(left_index)
            right_rect = self.tabRect(right_index)
            if left_rect.isEmpty() or right_rect.isEmpty():
                continue
            x = right_rect.left()
            top = max(left_rect.top(), right_rect.top())
            bottom = min(left_rect.bottom(), right_rect.bottom())
            if bottom >= top:
                painter.drawLine(x, top, x, bottom)

        # Cerrar visualmente el extremo derecho del último tab cuando está
        # inactivo. Esto incluye PREVIEW, que normalmente ocupa esa posición.
        last_index = self.count() - 1
        if last_index >= 0 and current != last_index:
            last_rect = self.tabRect(last_index)
            if not last_rect.isEmpty():
                painter.drawLine(
                    last_rect.right(),
                    last_rect.top(),
                    last_rect.right(),
                    last_rect.bottom(),
                )


class ImportShotDialog(QtWidgets.QDialog):

    TAB_RENAME    = 0
    TAB_TRANSCODE = 1
    TAB_IMPORT    = 2
    TAB_PREVIEW   = 3

    # Las pestanas salen de Style.TABS (modulo de estilo). Antes esta hoja se
    # armaba aca a mano y la pestana ACTIVA usaba SURFACE_HEADER, dos tonos mas
    # clara que el panel que abre: se leia como una caja apoyada encima en vez
    # de como su continuacion. En Style.TABS la activa es WINDOW, igual que el
    # body. Lo unico que queda local es el fondo del contenedor del header, que
    # es un QWidget propio de esta ventana y no un control con hoja.
    _TAB_STYLE = Style.TABS + (
        """
QWidget#LGA_ImportShotHeader { background: %(field)s; }
"""
        % {"field": Color.FIELD_BG}
    )

    def __init__(self, shot_root, shot_name, seq, insert_frame, frames_to_push,
                 prev_shot_name, next_shot_name,
                 input_items, publish_items, parent=None):
        super(ImportShotDialog, self).__init__(parent)
        self.shot_root       = shot_root
        self.shot_name       = shot_name
        self.seq             = seq
        self.insert_frame    = insert_frame
        self.frames_to_push  = frames_to_push
        self.prev_shot_name  = prev_shot_name
        self.next_shot_name  = next_shot_name
        self.input_items     = input_items
        self.publish_items   = publish_items

        self._create_v000_tasks = set()
        self._needs_refresh = set()

        # Custom resolution + Preserve AR
        self._custom_ar_updating = False   # evita recursión al actualizar spinboxes

        # FPS del timeline (para tooltips de duración en segundos)
        try:
            self._fps = float(self.seq.framerate().toFloat())
        except Exception:
            self._fps = 24.0

        # Resolución del timeline (para el preset "Timeline" hardcoded)
        try:
            fmt = self.seq.format()
            self._tl_w, self._tl_h = int(fmt.width()), int(fmt.height())
        except Exception:
            self._tl_w, self._tl_h = None, None

        # Cargar settings persistentes ANTES de construir la UI.
        # _res_presets_raw = solo los presets del INI (sin Original/Timeline/Custom...).
        # _res_presets     = lista completa con hardcoded head+tail añadidos.
        self._imp_settings    = settings_mod.load_all_settings()
        self._res_presets_raw = settings_mod.load_res_presets()
        self._res_presets     = self._build_full_presets()
        self._window_id       = "%s-%x" % (
            re.sub(r"[^A-Za-z0-9_.-]+", "_", shot_name or "shot"),
            id(self),
        )
        self._transcode_active = False
        self._transcode_manager = get_transcode_queue_manager()

        self.setWindowTitle("Import Shot — %s" % shot_name)
        self.setObjectName("LGA_ImportShotDialog")
        self.setProperty("shot_name", shot_name)
        self.setProperty("shot_root", shot_root)
        self.setProperty("window_id", self._window_id)
        self.setModal(False)
        flags = self.windowFlags()
        flags &= ~QtCore.Qt.WindowContextHelpButtonHint
        flags |= QtCore.Qt.WindowMinimizeButtonHint
        self.setWindowFlags(flags)
        self.setAttribute(QtCore.Qt.WA_DeleteOnClose, True)
        self.finished.connect(self._on_dialog_finished)
        self.destroyed.connect(
            lambda *_args, window_id=self._window_id, shot=self.shot_name:
                self._log_dialog_destroyed(window_id, shot)
        )
        self.setMinimumWidth(1300)
        self.setMinimumHeight(650)
        self.setStyleSheet(_DIALOG_STYLE + self._TAB_STYLE)

        self._root_layout = QtWidgets.QVBoxLayout(self)
        # Margins=0 en el root: el fondo dark del header y la línea separadora
        # llegan hasta los bordes izq/der/sup de la ventana. El padding lateral
        # de 9px se aplica adentro del header (en `_hdr_lay`) y en el wrapper
        # del stack, de forma que tabs y shotname queden en su posición visual
        # original sin franjas grises a los costados.
        self._root_layout.setContentsMargins(0, 0, 0, 0)
        self._root_layout.setSpacing(0)

        self._status_labels = []
        self._open_queue_buttons = []

        # ── Tab Header ────────────────────────────────────────────
        # Wrapper QWidget que contiene tabs + stretch + shotname como
        # hermanos del mismo QHBoxLayout. Reemplaza el viejo
        # QTabWidget.setCornerWidget(), que no respetaba SizePolicy y
        # dejaba el shotname más bajo que los tabs.
        self._header = QtWidgets.QWidget()
        self._header.setObjectName("LGA_ImportShotHeader")
        self._header.setAttribute(QtCore.Qt.WA_StyledBackground, True)
        _hdr_lay = QtWidgets.QHBoxLayout(self._header)
        # left=0 (prueba): el primer tab queda flush con el borde izquierdo.
        # right=9 mantiene el shotname en su posición visual original.
        _hdr_lay.setContentsMargins(0, 0, 9, 0)
        _hdr_lay.setSpacing(0)

        self._tab_bar = _ImportShotTabBar()
        self._tab_bar.setExpanding(False)
        self._tab_bar.setDrawBase(False)
        self._tab_bar.addTab("RENAME")
        self._tab_bar.addTab("TRANSCODE PLATES")
        self._tab_bar.addTab("IMPORT")
        self._tab_bar.addTab("PREVIEW")
        _hdr_lay.addWidget(self._tab_bar, 0, QtCore.Qt.AlignBottom)
        _hdr_lay.addStretch(1)

        # Secuencia en INFO y shot en ENTITY: mismo criterio de header que
        # CreateV000 y la ventana de Transcode Queue.
        _shot_lbl = QtWidgets.QLabel(
            "<span style='color:%s;'>%s</span>"
            " <span style='color:%s;'>/</span> "
            "<span style='color:%s;'>%s</span>"
            % (Color.INFO, self._seq_name(), Color.TEXT_DIM, Color.ENTITY, self.shot_name)
        )
        _shot_lbl.setTextFormat(QtCore.Qt.RichText)
        _shot_lbl.setStyleSheet(
            "QLabel { background: transparent; font-size:14px; font-weight:bold; "
            "padding:0 12px 0 8px; }"
        )
        _hdr_lay.addWidget(_shot_lbl, 0, QtCore.Qt.AlignVCenter)

        self._root_layout.addWidget(self._header)

        # Línea separadora con "hueco" bajo el tab activo para conectar
        # visualmente el tab seleccionado con la página debajo.
        self._header_sep = _HeaderSeparator(self._tab_bar)
        self._root_layout.addWidget(self._header_sep)

        # ── Stack de páginas ─────────────────────────────────────
        # Mantenemos el nombre `_tab_widget` como atributo de
        # compatibilidad: ahora apunta al QStackedWidget.
        # Se envuelve en un container con margins (9, 0, 9, 9) para
        # que el contenido de las páginas conserve el padding original
        # respecto a los bordes del diálogo, mientras el header dark
        # y la línea separadora siguen llegando edge-to-edge.
        self._tab_widget = QtWidgets.QStackedWidget()
        _body = QtWidgets.QWidget()
        _body_lay = QtWidgets.QVBoxLayout(_body)
        _body_lay.setContentsMargins(9, 10, 9, 9)
        _body_lay.setSpacing(0)
        _body_lay.addWidget(self._tab_widget)
        self._root_layout.addWidget(_body, 1)

        self._page_rename  = self._build_page_rename()
        self._page_convert = self._build_page_convert()
        self._page_import  = self._build_tab_import()
        self._page_import_preview = self._build_import_preview()

        self._tab_widget.addWidget(self._page_rename)
        self._tab_widget.addWidget(self._page_convert)
        self._tab_widget.addWidget(self._page_import)
        self._tab_widget.addWidget(self._page_import_preview)

        self._tab_bar.currentChanged.connect(self._tab_widget.setCurrentIndex)
        self._tab_bar.currentChanged.connect(self._on_tab_changed)

        self._connect_transcode_manager()

        debug_print("ImportShotDialog init: applying advanced tab visibility")
        self._apply_advanced_tabs_visibility(save=False)
        debug_print("ImportShotDialog init: set current tab Import")
        self._tab_bar.setCurrentIndex(self.TAB_IMPORT)
        self._tab_widget.setCurrentIndex(self.TAB_IMPORT)

        # Fuente del pack: sin esto la ventana se dibuja con la del host.
        apply_ui_font(self)
        debug_print("ImportShotDialog init complete window_id=%s" % self._window_id)

    # ── header ───────────────────────────────────────────────────

    def _connect_transcode_manager(self):
        """Conecta esta ventana al manager global de transcode."""
        mgr = self._transcode_manager
        mgr.queue_changed.connect(self._on_global_transcode_queue_changed)
        mgr.log_message.connect(self._on_manager_transcode_log)
        mgr.sequence_started.connect(self._on_manager_sequence_started)
        mgr.sequence_done.connect(self._on_manager_sequence_done)
        mgr.job_cancelled.connect(self._on_manager_job_cancelled)
        mgr.batch_done.connect(self._on_manager_batch_done)
        mgr.fatal_error.connect(self._on_manager_transcode_error)
        try:
            mgr.note_window_opened(self._window_id, self.shot_name)
        except Exception as exc:
            debug_print("TranscodeQueueManager open log error: %s" % exc, level="warning")
        debug_print("TranscodeQueueManager conectado window_id=%s" % self._window_id)
        debug_print("TranscodeQueueManager snapshot request window_id=%s" % self._window_id)
        self._update_global_status_label(mgr.snapshot())
        debug_print("TranscodeQueueManager snapshot applied window_id=%s" % self._window_id)

    def _make_footer_pair(self):
        """Crea (footer buttons, status widget) para integrar en la fila inferior."""
        buttons = QtWidgets.QWidget()
        buttons.setStyleSheet("QWidget { background: transparent; }")
        buttons_row = QtWidgets.QHBoxLayout(buttons)
        buttons_row.setContentsMargins(0, 0, 0, 0)
        buttons_row.setSpacing(6)

        open_queue_btn = QtWidgets.QPushButton("Open Queue")
        open_queue_btn.setStyleSheet(_BTN_QUEUE_OPEN)
        open_queue_btn.clicked.connect(self._show_transcode_queue_window)
        self._open_queue_buttons.append(open_queue_btn)

        buttons_row.addWidget(open_queue_btn)
        box = QtWidgets.QWidget()
        box.setStyleSheet("QWidget { background: transparent; }")
        row = QtWidgets.QHBoxLayout(box)
        row.setContentsMargins(0, 0, 0, 0)
        row.setSpacing(0)

        pre_lbl = QtWidgets.QLabel("")
        pre_lbl.setStyleSheet("color:%s; padding:0px;" % Color.TEXT)

        shot_btn = QtWidgets.QPushButton("")
        shot_btn.setFlat(True)
        shot_btn.setCursor(QtGui.QCursor(QtCore.Qt.PointingHandCursor))
        # Hover/pressed del link: variantes clara y oscura del magenta de
        # entidad; la paleta no tiene tokens para esos dos matices (mismo
        # criterio que la ventana de Transcode Queue).
        shot_btn.setStyleSheet(
            "QPushButton { background: transparent; border:0px; padding:0px;"
            " margin:0px; color:%s; text-align:left; }"
            "QPushButton:hover { color:#e2a2e2; text-decoration: none; }"
            "QPushButton:pressed { color:#9f529f; }" % SHOTNAME_COLOR
        )
        shot_btn.clicked.connect(
            lambda _checked=False, b=shot_btn: self._focus_import_shot_window(
                str(b.property("window_id") or ""),
                str(b.property("shot_name") or b.text() or ""),
            )
        )

        post_lbl = QtWidgets.QLabel("")
        post_lbl.setStyleSheet("color:%s; padding:0px;" % Color.TEXT)

        row.addWidget(pre_lbl)
        row.addWidget(shot_btn)
        row.addWidget(post_lbl)
        row.addStretch(1)

        shot_btn.setVisible(False)
        self._status_labels.append({
            "box": box,
            "pre": pre_lbl,
            "shot": shot_btn,
            "post": post_lbl,
        })
        self._refresh_footer_controls()
        return buttons, box

    def _advanced_tabs_enabled(self):
        return bool(RENAME_TRANSCODE_TABS)

    def _apply_advanced_tabs_visibility(self, save=False):
        enabled = self._advanced_tabs_enabled()

        for idx in (self.TAB_RENAME, self.TAB_TRANSCODE):
            try:
                self._tab_bar.setTabVisible(idx, enabled)
            except AttributeError:
                self._tab_bar.setTabEnabled(idx, enabled)
            else:
                self._tab_bar.setTabEnabled(idx, enabled)

        if not enabled and self._tab_bar.currentIndex() != self.TAB_IMPORT:
            self._tab_bar.setCurrentIndex(self.TAB_IMPORT)
            self._tab_widget.setCurrentIndex(self.TAB_IMPORT)

        self._refresh_header_layout()
        self._refresh_footer_controls()

    def _refresh_header_layout(self):
        if not hasattr(self, "_tab_bar") or not hasattr(self, "_header"):
            return
        # Si una versión previa forzó min/max width del tabbar, lo reseteamos.
        # Dejamos que Qt calcule el ancho natural para evitar header recortado.
        self._tab_bar.setMinimumWidth(0)
        self._tab_bar.setMaximumWidth(16777215)
        self._tab_bar.updateGeometry()
        self._header.layout().invalidate()
        self._header.updateGeometry()
        self._header.update()
        if hasattr(self, "_header_sep"):
            self._header_sep.update()
        QtCore.QTimer.singleShot(0, self._refresh_header_separator)

    def _refresh_header_separator(self):
        if hasattr(self, "_header_sep"):
            self._header_sep.update()

    def _refresh_footer_controls(self):
        enabled = self._advanced_tabs_enabled()
        for btn in getattr(self, "_open_queue_buttons", []):
            btn.setVisible(enabled)

    def _save_ui_settings(self):
        settings_mod.save_all_settings({
            "ui": {
                "advanced_tabs": self._imp_settings.get("ui", {}).get(
                    "advanced_tabs", "false"
                )
            }
        })

    def _show_transcode_queue_window(self):
        try:
            show_transcode_queue_window(
                self._transcode_manager,
                parent=None,
                focus_window_callback=self._focus_import_shot_window,
            )
        except Exception as exc:
            debug_print("show transcode queue window error: %s" % exc, level="warning")

    def _focus_import_shot_window(self, window_id, shot_name):
        target = None
        shot_key = (shot_name or "").strip().lower()
        for widget in iter_live_widgets(only_top_level=True):
            if safe_widget_call(widget, "objectName") != "LGA_ImportShotDialog":
                continue
            if not safe_widget_call(widget, "isVisible", False):
                continue
            if window_id and widget_property(widget, "window_id") == window_id:
                target = widget
                break
            if shot_key and widget_property(widget, "shot_name").strip().lower() == shot_key:
                target = widget
                break
        if not target:
            debug_print(
                "focus import shot window failed window_id=%s shot=%s" % (window_id, shot_name),
                level="warning",
            )
            return
        try:
            target.show()
            if hasattr(target, "showNormal") and target.isMinimized():
                target.showNormal()
            target.raise_()
            target.activateWindow()
            debug_print("focus import shot window window_id=%s shot=%s" % (window_id, shot_name))
        except Exception as exc:
            debug_print("focus import shot window error: %s" % exc, level="warning")

    def showEvent(self, event):
        super(ImportShotDialog, self).showEvent(event)
        if hasattr(self, "_tab_bar") and hasattr(self, "_header"):
            QtCore.QTimer.singleShot(0, self._refresh_header_layout)

    def closeEvent(self, event):
        debug_print(
            "ImportShotDialog closeEvent window_id=%s shot=%s"
            % (getattr(self, "_window_id", ""), self.shot_name)
        )
        try:
            self._transcode_manager.note_window_closed(self._window_id, self.shot_name)
        except Exception as exc:
            debug_print("TranscodeQueueManager close log error: %s" % exc, level="warning")
        super(ImportShotDialog, self).closeEvent(event)

    def _on_dialog_finished(self, result):
        debug_print(
            "ImportShotDialog finished window_id=%s shot=%s result=%s"
            % (getattr(self, "_window_id", ""), self.shot_name, result)
        )
        try:
            self._transcode_manager.note_window_closed(
                self._window_id, self.shot_name, source="finished"
            )
        except Exception as exc:
            debug_print("TranscodeQueueManager finished log error: %s" % exc, level="warning")

    def _log_dialog_destroyed(self, window_id, shot_name):
        debug_print("ImportShotDialog destroyed window_id=%s shot=%s" % (window_id, shot_name))
        try:
            self._transcode_manager.note_window_closed(window_id, shot_name, source="destroyed")
        except Exception as exc:
            debug_print("TranscodeQueueManager destroyed log error: %s" % exc, level="warning")

    def _seq_name(self):
        try:
            return self.seq.name()
        except Exception:
            return ""

    # ── navegación entre páginas ─────────────────────────────────

    # ══════════════════════════════════════════════════════════
    #  TAB IMPORT
    # ══════════════════════════════════════════════════════════

    def _build_tab_import(self):
        """Contenedor del tab Import."""
        container = QtWidgets.QWidget()
        vbox = QtWidgets.QVBoxLayout(container)
        vbox.setContentsMargins(0, 0, 0, 0)
        vbox.setSpacing(0)

        self._import_main_page = self._build_import_main()
        vbox.addWidget(self._import_main_page)
        return container

    def _build_import_main(self):
        """Vista principal del tab Import: tabla de media + botones de acción."""
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)
        layout.setSpacing(6)

        self._init_rows_state()
        self._media_table = self._build_media_table()
        layout.addWidget(self._media_table, 1)

        # Fila de selección rápida
        sel_row = QtWidgets.QHBoxLayout()
        sel_row.setSpacing(4)
        for label, slot in [
            ("Select All",    self._select_all),
            ("Clear",         self._clear_selection),
            ("Plates",        lambda: self._select_section("plates")),
            ("References",    lambda: self._select_section("refs")),
            ("Publish",       lambda: self._select_section("publish")),
        ]:
            btn = QtWidgets.QPushButton(label)
            btn.setStyleSheet(_BTN_SMALL)
            btn.clicked.connect(slot)
            sel_row.addWidget(btn)
        sel_row.addStretch()
        layout.addLayout(sel_row)

        layout.addWidget(_separator())
        layout.addSpacing(_BTN_ROW_TOP_SPACING)

        # Botones de acción
        btn_row = QtWidgets.QHBoxLayout()
        _oq_btn, _status_lbl = self._make_footer_pair()
        btn_row.addWidget(_oq_btn)
        btn_row.addSpacing(8)
        btn_row.addWidget(_status_lbl, 1)

        self._import_now_btn = QtWidgets.QPushButton("Import Now")
        self._import_now_btn.setStyleSheet(_BTN_PRIMARY)
        set_custom_tooltip(self._import_now_btn, "Importar al bin y colocar en el timeline")
        self._import_now_btn.clicked.connect(self._do_import)
        btn_row.addWidget(self._import_now_btn)

        btn_row.addSpacing(6)

        self._import_v000_btn = QtWidgets.QPushButton("Import and Create V000")
        self._import_v000_btn.setStyleSheet(_BTN_PRIMARY)
        set_custom_tooltip(self._import_v000_btn, "Importar al timeline y abrir Create V000 al terminar")
        self._import_v000_btn.clicked.connect(self._do_import_and_v000)
        btn_row.addWidget(self._import_v000_btn)

        layout.addLayout(btn_row)

        self._update_action_btns()
        return page

    def _init_rows_state(self):
        """
        Estado de las filas, sin widgets. Es lo que leen el import, el preview y
        los botones; el checkbox y el combo lo muestran y lo modifican.
          _checked     {fila: bool}, todas las filas de datos
          _track_keys  {fila: clave de track o None}, las filas que llevan combo
        Las dos en el orden de la tabla: los empates se resuelven por ese orden.
        """
        self._table_rows = self._build_table_rows()
        # Tildada por defecto solo la version mas reciente.
        self._checked = {
            i: bool(row["item"].get("is_latest", True))
            for i, row in enumerate(self._table_rows) if row["type"] == "data"}
        self._checkboxes = {}
        self._track_combos = {}
        self._publish_track_labels = {}
        self._plan_input_tracks()

    def _build_media_table(self):
        # col 0: barra de color (4 px)  col 1: checkbox (34 px)
        # col 2: Nombre  3: Tipo  4: Resolución  5: FPS  6: Compresión  7: Frames/Duration  8: Track
        headers = ["", "", "Nombre", "Tipo", "Resolución", "FPS", "Compresión", "Frames/Duration", "Track"]
        table = QtWidgets.QTableWidget()
        table.setColumnCount(len(headers))
        table.setHorizontalHeaderLabels(headers)
        table.verticalHeader().setVisible(False)
        table.setSelectionMode(QtWidgets.QAbstractItemView.NoSelection)
        table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        table.setFocusPolicy(QtCore.Qt.NoFocus)
        table.setShowGrid(False)
        table.setAlternatingRowColors(False)
        table.setStyleSheet(_TABLE_STYLE)
        table.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarAsNeeded)

        rows = self._table_rows
        table.setRowCount(len(rows))

        for i, row_data in enumerate(rows):
            if row_data["type"] == "section_header":
                self._populate_section_header_row(table, i, row_data)
            else:
                self._populate_data_row(table, i, row_data)

        header = table.horizontalHeader()
        header.setMinimumSectionSize(1)
        header.setSectionResizeMode(0, QtWidgets.QHeaderView.Fixed)
        table.setColumnWidth(0, 5)
        header.setSectionResizeMode(1, QtWidgets.QHeaderView.Fixed)
        # 34px y no 28: el padding horizontal de item de Style.TABLE (6px por
        # lado) achica el rect del cell widget y el checkbox salia recortado.
        table.setColumnWidth(1, 34)
        header.setSectionResizeMode(2, QtWidgets.QHeaderView.Stretch)
        # Tipo, FPS, Compresión — ajustan al contenido
        for col in (3, 5, 6):
            header.setSectionResizeMode(col, QtWidgets.QHeaderView.ResizeToContents)
        # Resolución (col 4) — mínimo 165px para "2048×1152 (2.39:1)"
        header.setSectionResizeMode(4, QtWidgets.QHeaderView.Interactive)
        table.setColumnWidth(4, 165)
        # Frames/Duration (col 7) — mínimo 210px para "1001–1480  (480f - 20.0s)";
        # 300 si algun render trae la marca "· slate 1000 cut", que no entra en 210.
        has_slate = any(
            (row.get("item") or {}).get("slate_frames")
            or (row.get("item") or {}).get("timeline_limit")
            for row in rows if row.get("type") != "section_header"
        )
        header.setSectionResizeMode(7, QtWidgets.QHeaderView.Interactive)
        table.setColumnWidth(7, 300 if has_slate else 210)
        # Track — ajusta al contenido
        header.setSectionResizeMode(8, QtWidgets.QHeaderView.ResizeToContents)

        table.cellClicked.connect(self._on_media_row_clicked)
        return table

    def _on_media_row_clicked(self, row, col):
        if row in self._checkboxes and self._shift_click_active():
            self._exclusive_check_row(self._checkboxes, row)
            self._update_action_btns()
            return
        if col <= 1:
            return  # barra de color y checkbox manejan sus propios eventos
        if row in self._checkboxes:
            chk = self._checkboxes[row]
            chk.setChecked(not chk.isChecked())

    def _shift_click_active(self):
        return bool(QtWidgets.QApplication.keyboardModifiers() & QtCore.Qt.ShiftModifier)

    def _exclusive_check_row(self, checkbox_map, target_row):
        target = checkbox_map.get(target_row)
        if target is None or not target.isEnabled():
            return False
        for row_i, chk in checkbox_map.items():
            if not chk.isEnabled():
                continue
            desired = (row_i == target_row)
            if chk.isChecked() != desired:
                chk.setChecked(desired)
        return True

    def _on_media_chk_clicked(self, row):
        if self._shift_click_active() and self._exclusive_check_row(self._checkboxes, row):
            self._update_action_btns()

    def _on_convert_row_clicked(self, row, col):
        if row in self._convert_checkboxes and self._shift_click_active():
            self._exclusive_check_row(self._convert_checkboxes, row)
            self._update_transcode_btn_state()
            self._refresh_convert_destinos()
            return
        if col <= 1:
            return  # barra de color y checkbox manejan sus propios eventos
        if row in self._convert_checkboxes:
            chk = self._convert_checkboxes[row]
            if chk.isEnabled():
                chk.setChecked(not chk.isChecked())
        self._update_transcode_btn_state()

    def _on_convert_chk_clicked(self, row):
        if self._shift_click_active() and self._exclusive_check_row(self._convert_checkboxes, row):
            self._update_transcode_btn_state()
            self._refresh_convert_destinos()

    def _on_convert_row_double_clicked(self, row, col):
        """Doble click en la tabla de transcode: restaura checkbox (cancela el toggle del
        primer click) y abre la carpeta del item en el explorador del sistema."""
        import os, subprocess
        # El primer click ya hizo toggle del checkbox; lo invertimos para dejarlo como estaba.
        if col > 1 and row in self._convert_checkboxes:
            chk = self._convert_checkboxes[row]
            if chk.isEnabled():
                chk.setChecked(not chk.isChecked())
            self._update_transcode_btn_state()
        # Abrir carpeta en el explorador
        if not hasattr(self, "_convert_rows") or row >= len(self._convert_rows):
            return
        item = self._convert_rows[row]
        path = item.get("path", "")
        if not path:
            return
        if os.name == "nt":
            os.startfile(path)
        elif os.name == "posix":
            subprocess.Popen(["open", path])

    @staticmethod
    def _is_plate_item(item):
        """True si el item de _input es un plate, con o sin letra."""
        return bool(item.get("extra_plate")) or _is_plate_track(item.get("track"))

    def _build_table_rows(self):
        """
        Construye la lista de filas con secciones intercaladas.
        Tipos: 'section_header' | 'data'
        También puebla self._section_data_rows: {section -> [row_indices]}.
        """
        rows = []
        self._section_data_rows = {"publish": [], "plates": [], "refs": []}

        # PUBLISH — todas las versiones, ordenadas por task y luego version desc
        pub_sorted = sorted(
            (p for p in self.publish_items if p.get("has_versions")),
            key=lambda p: (_TASK_ORDER.get(p["task"], 9), -p["version_num"])
        )
        if pub_sorted:
            rows.append({"type": "section_header", "label": "PUBLISH", "color": "#777777"})
            for p in pub_sorted:
                idx = len(rows)
                self._section_data_rows["publish"].append(idx)
                rows.append({"type": "data", "source": "publish", "item": p,
                             "section": "publish"})

        # PLATES — EXR sequences + MOVs detectados como plates
        plates = [i for i in self.input_items
                  if i["kind"] == "exr_seq"
                  or (i["kind"] == "mov" and self._is_plate_item(i))]
        if plates:
            rows.append({"type": "section_header", "label": "PLATES", "color": _CLR_PLATES, "text_color": "#6fc9d9"})
            for item in plates:
                idx = len(rows)
                self._section_data_rows["plates"].append(idx)
                rows.append({"type": "data", "source": "input", "item": item,
                             "section": "plates"})

        # REFERENCES — MOVs de _input (editref primero, seqref despues)
        def _ref_sort_key(x):
            n = x.get("name", "").lower()
            if "editrefclean" in n: return 0
            if "editref" in n:      return 1
            if "seqref" in n:       return 2
            return 3

        refs = sorted(
            [i for i in self.input_items
             if i["kind"] == "mov" and not self._is_plate_item(i)],
            key=_ref_sort_key
        )
        if refs:
            rows.append({"type": "section_header", "label": "REFERENCES",
                         "color": _CLR_REFS})
            for item in refs:
                idx = len(rows)
                self._section_data_rows["refs"].append(idx)
                rows.append({"type": "data", "source": "input", "item": item,
                             "section": "refs"})

        return rows

    def _populate_section_header_row(self, table, row_i, row_data):
        ncols = table.columnCount()
        color = row_data["color"]
        text_color = row_data.get("text_color", color)
        label = row_data["label"]

        # Para PUBLISH, usar gradiente de colores (cleanup ➜ roto ➜ comp)
        if label == "PUBLISH":
            gradient = QtGui.QLinearGradient(0, 0, 0, 1)
            gradient.setCoordinateMode(QtGui.QGradient.ObjectBoundingMode)
            gradient.setColorAt(0.0, QtGui.QColor(_CLR_CLEANUP))
            gradient.setColorAt(0.5, QtGui.QColor(_CLR_ROTO))
            gradient.setColorAt(1.0, QtGui.QColor(_CLR_COMP))
            bar = QtWidgets.QTableWidgetItem()
            bar.setBackground(QtGui.QBrush(gradient))
            bar.setFlags(QtCore.Qt.NoItemFlags)
            table.setItem(row_i, 0, bar)
        else:
            # Para otras secciones, color sólido
            bar = QtWidgets.QTableWidgetItem()
            bar.setBackground(QtGui.QColor(color))
            bar.setFlags(QtCore.Qt.NoItemFlags)
            table.setItem(row_i, 0, bar)

        table.setSpan(row_i, 1, 1, ncols - 1)
        if label == "PUBLISH":
            lbl = GradientTextLabel(
                "  " + label, [_CLR_COMP, _CLR_ROTO, _CLR_CLEANUP]
            )
            lbl.setContentsMargins(8, 3, 8, 3)
            font = lbl.font()
            font.setBold(True)
            font.setPointSize(8)
            lbl.setFont(font)
        else:
            lbl = QtWidgets.QLabel("  " + label)
            lbl.setStyleSheet(
                "color: %s; font-weight: bold; font-size: 11px; "
                "padding: 3px 8px; background: #313131; letter-spacing: 1px;" % text_color
            )
        table.setCellWidget(row_i, 1, lbl)
        table.setRowHeight(row_i, 24)

    def _populate_data_row(self, table, row_i, row_data):
        source  = row_data["source"]
        item    = row_data["item"]
        section = row_data.get("section", "")

        is_input_exr = (source == "input" and item.get("kind") == "exr_seq")
        is_latest    = item.get("is_latest", True)
        is_seqref    = source == "input" and _is_seqref(item)

        # Col 0: barra de color (indica tipo/task de la fila)
        if section == "publish":
            bar_color = _TASK_ROW_COLORS.get(item.get("task", ""), "#555555")
        elif section == "plates":
            bar_color = _CLR_PLATES
        else:
            bar_color = _CLR_REFS
        bar_item = QtWidgets.QTableWidgetItem()
        bar_item.setBackground(QtGui.QColor(bar_color))
        bar_item.setFlags(QtCore.Qt.NoItemFlags)
        table.setItem(row_i, 0, bar_item)

        # Col 1: checkbox. _on_row_check_changed va primero: pasa el tilde a
        # _checked, que es lo que leen los demas.
        chk = QtWidgets.QCheckBox()
        chk.setChecked(self._checked[row_i])
        chk.stateChanged.connect(lambda _state, ri=row_i: self._on_row_check_changed(ri))
        chk.stateChanged.connect(self._update_action_btns)
        chk.clicked.connect(lambda _checked=False, ri=row_i: self._on_media_chk_clicked(ri))
        self._checkboxes[row_i] = chk
        container = QtWidgets.QWidget()
        cl = QtWidgets.QHBoxLayout(container)
        cl.setContentsMargins(0, 0, 0, 0)
        cl.setAlignment(QtCore.Qt.AlignCenter)
        cl.addWidget(chk)
        table.setCellWidget(row_i, 1, container)

        # Col 2: Nombre
        name = item.get("name") or item.get("version_name") or ""
        if is_seqref:
            name_color = _CLR_REFS
        elif section == "publish":
            name_color = "#CCCCCC" if is_latest else "#777777"
        else:
            name_color = "#CCCCCC" if is_latest else "#888888"
        shot_pfx_len = len(self.shot_name) if name.startswith(self.shot_name) else 0
        if shot_pfx_len:
            shot_clr = SHOTNAME_COLOR if is_latest else mix_colors(SHOTNAME_COLOR, "#272727", 0.55)
            rest_esc = _rn_escape(name[shot_pfx_len:])
            name_html = (
                "<span style='color:%s;'>%s</span>"
                "<span style='color:%s;'>%s</span>"
                % (shot_clr, _rn_escape(name[:shot_pfx_len]), name_color, rest_esc)
            )
            table.setCellWidget(row_i, 2, _cell_html_label(name_html))
        else:
            table.setCellWidget(row_i, 2, _cell_html_label(
                "<span style='color:%s;'>%s</span>" % (name_color, _rn_escape(name))))

        # Col 3: Tipo
        if source == "publish" or item.get("kind") == "exr_seq":
            kind_str = "EXR seq"
        elif item.get("kind") == "mov":
            kind_str = (item.get("ext") or
                        Path(item.get("path", "")).suffix.lstrip(".").upper() or "MOV")
        else:
            kind_str = "Archivo"
        tipo_item = QtWidgets.QTableWidgetItem(kind_str)
        tipo_item.setForeground(QtGui.QColor("#888888"))
        table.setItem(row_i, 3, tipo_item)

        # Color base para esta fila (más apagado si no es la versión latest)
        _dim = "#888888" if is_latest else "#666666"

        # Col 4: Res — dimensiones en dim, AR en dorado suave
        w, h = item.get("width"), item.get("height")
        if w and h:
            ar = _ar_str(w, h)
            if ar:
                ar_clr = _CLR_AR if is_latest else "#786840"
                res_html = ("<span style='color:%s;'>%d×%d</span>"
                            " <span style='color:%s;'>(%s)</span>" % (_dim, w, h, ar_clr, ar))
                table.setCellWidget(row_i, 4, _cell_html_label(res_html))
            else:
                ri = QtWidgets.QTableWidgetItem("%d×%d" % (w, h))
                ri.setForeground(QtGui.QColor(_dim))
                table.setItem(row_i, 4, ri)
        else:
            ri = QtWidgets.QTableWidgetItem("—")
            ri.setForeground(QtGui.QColor(_dim))
            table.setItem(row_i, 4, ri)

        # Col 5: FPS
        fps = item.get("fps")
        fps_str = ("%.5g" % fps) if fps else "—"
        fps_item = QtWidgets.QTableWidgetItem(fps_str)
        fps_item.setForeground(QtGui.QColor(_dim))
        table.setItem(row_i, 5, fps_item)

        # Col 6: Compresión — coloreada según tipo (dwaa=verde, zip/piz=rojo)
        comp = item.get("compression") or "—"
        cc = _comp_color(comp, greyed=not is_latest)
        if cc != _dim:
            comp_html = "<span style='color:%s;'>%s</span>" % (cc, comp)
            table.setCellWidget(row_i, 6, _cell_html_label(comp_html))
        else:
            ci = QtWidgets.QTableWidgetItem(comp)
            ci.setForeground(QtGui.QColor(cc))
            table.setItem(row_i, 6, ci)

        # Col 7: Frames  "1001–1480  (480f - 20.0s)"
        ff = item.get("first_frame")
        lf = item.get("last_frame")
        fc = item.get("frame_count")
        limit = item.get("timeline_limit") or 0
        cut_tooltip = (
            "El aPlate define el largo del shot.<br>"
            "Este plate se coloca recortado; el clip conserva todos sus frames."
        )
        if ff is not None and lf is not None:
            fc_val = fc if fc is not None else (lf - ff + 1)
            fps_val = item.get("fps")
            secs_txt = (" - %.1fs" % (fc_val / float(fps_val))) if fps_val else ""
            fc_clr = _CLR_FRAMES if is_latest else "#786830"
            frames_html = (
                "<span style='color:%s;'>%d–%d</span>"
                "  (<span style='color:%s;'>%df%s</span>)" % (
                    _dim, ff, lf, fc_clr, fc_val, secs_txt))
            slate = item.get("slate_frames") or 0
            if slate:
                # El rango ya viene recortado (_trim_render_slates): se avisa
                # que el render trae slate y que no entra al timeline.
                frames_html += "  <span style='color:%s;'>· slate %d cut</span>" % (
                    _dim, ff - slate)
            if 0 < limit < fc_val:
                # El aPlate manda: el extra se coloca recortado a su largo.
                frames_html += "  <span style='color:%s;'>· cut to %df</span>" % (
                    _dim, limit)
            frames_lbl = _cell_html_label(frames_html)
            if 0 < limit < fc_val:
                _set_cell_tooltip(frames_lbl, cut_tooltip)
            table.setCellWidget(row_i, 7, frames_lbl)
        elif limit and not fc:
            # Largo desconocido (MOV sin ffprobe): se avisa el tope.
            frames_lbl = _cell_html_label(
                "<span style='color:%s;'>—  · up to %df</span>" % (_dim, limit))
            _set_cell_tooltip(frames_lbl, cut_tooltip)
            table.setCellWidget(row_i, 7, frames_lbl)
        else:
            fi = QtWidgets.QTableWidgetItem("—")
            fi.setForeground(QtGui.QColor(_dim))
            table.setItem(row_i, 7, fi)

        # Col 8: Track (dropdown editable para inputs, label para publish)
        if source == "input" and item.get("kind") in ("exr_seq", "mov"):
            combo = self._build_track_combo(item, row_i)
            table.setCellWidget(row_i, 8, combo)
            self._track_combos[row_i] = combo
        else:
            lbl = QtWidgets.QLabel()
            self._publish_track_labels[row_i] = lbl
            self._update_publish_track_label(row_i)
            table.setCellWidget(row_i, 8, lbl)

    def _update_publish_track_label(self, row):
        """Track de una fila de publish; en verde si el import lo va a crear."""
        item = self._table_rows[row]["item"]
        name, key = item.get("track") or "—", self._get_track_for_row(row)
        is_new = tracks_mod.is_new_track_key(key)
        if is_new:
            color = _NEW_TRACK_COLOR
        elif key is None:
            color = _NO_TRACK_COLOR
        else:
            color = self._preview_track_label_color(
                name, greyed=not item.get("is_latest", True))
        label = self._publish_track_labels[row]
        label.setText("%s (new)" % name if is_new else name)
        label.setStyleSheet("color:%s; padding:2px 6px;" % color)
        set_custom_tooltip(label, _NEW_TRACK_TOOLTIP if is_new else "")

    # ── helpers de tracks del timeline ───────────────────────────────────────

    def _get_seq_track_entries(self):
        """Tracks del timeline en orden visual (top→bottom), con claves únicas."""
        return _collect_sequence_track_entries(self.seq)

    def _track_key_for_name(self, track_name, entries=None):
        """Key del track de mas arriba con ese nombre; el exacto antes que uno que
        solo difiere en mayusculas (hay timelines con EditRef y editRef)."""
        if not track_name:
            return None
        entries = entries if entries is not None else self._get_seq_track_entries()
        same = [e for e in entries
                if e["name"].strip().lower() == track_name.strip().lower()]
        same.sort(key=lambda e: e["name"] != track_name)
        return same[0]["key"] if same else None

    @staticmethod
    def _track_name_from_key(track_key):
        """Nombre real de track a partir de key ('name||bt_index') o nombre legado."""
        track_name, _bt_idx = _parse_track_key(track_key)
        return track_name

    def _track_display_from_key(self, track_key, entries=None):
        """Label UI a partir de key; útil para tracks duplicados por nombre."""
        if not track_key:
            return ""
        entries = entries if entries is not None else self._get_seq_track_entries()
        for entry in entries:
            if entry["key"] == track_key:
                return entry["display"]
        return self._track_name_from_key(track_key)

    def _plan_input_tracks(self):
        """
        Calcula el track sugerido de cada fila de _input (tracks_mod.assign_tracks).

        Deja en self._track_keys {fila: clave de track o None}. Un track que
        no existe lleva la clave 'dPlate||new': se crea recien al importar. Lo que
        no va al timeline lleva BIN_ONLY_KEY.
        """
        rows = [i for i, row in enumerate(self._table_rows)
                if row.get("source") == "input"
                and row["item"].get("kind") in ("exr_seq", "mov")]
        items = [self._table_rows[i]["item"] for i in rows]
        entries = self._get_seq_track_entries()
        # Los tracks a los que se refieren las claves de los combos.
        self._stack_names = [t.name() for t in self.seq.videoTracks()]
        names = tracks_mod.assign_tracks(items, [e["name"] for e in entries])
        planned = {
            row: (self._track_key_for_name(name, entries)
                  or tracks_mod.new_track_key(name)) if name
            else tracks_mod.BIN_ONLY_KEY if tracks_mod.goes_to_bin(item, items) else None
            for row, item, name in zip(rows, items, names)
        }
        for item, row in zip(items, rows):
            debug_print("_plan_input_tracks: '%s' → %s" % (
                item.get("name"), planned[row]))
        self._set_track_keys(planned)

    def _set_track_keys(self, keys):
        """
        Fija el track de cada fila y las opciones de los combos. Una clave que no
        esta entre las opciones queda en None, que es "No track".
        """
        self._track_choices = self._track_options([k for k in keys.values() if k])
        offered = {key for _text, key in self._track_choices}
        self._track_keys = {
            row: key if key in offered else None for row, key in keys.items()}

    def _track_options(self, used_keys):
        """[(texto, clave)] para los combos: sin track, solo al bin, los tracks del
        timeline, los nuevos que ya estan sugeridos y uno mas por si hace falta."""
        entries = self._get_seq_track_entries()
        existing = [e["name"] for e in entries]
        wanted = {self._track_name_from_key(k) for k in used_keys
                  if tracks_mod.is_new_track_key(k)}
        new = tracks_mod.tracks_to_create(existing, wanted)
        extra = tracks_mod.next_free_track(existing, new)
        options = [("No track", None), ("Bin only", tracks_mod.BIN_ONLY_KEY)]
        options += [(e["display"], e["key"]) for e in entries]
        options += [("%s (new)" % name, tracks_mod.new_track_key(name))
                    for name in new + ([extra] if extra else [])]
        return options

    def _fill_track_combo(self, combo, options, selected_key):
        """Carga las opciones y selecciona selected_key sin emitir señales."""
        combo.blockSignals(True)
        combo.clear()
        for text, key in options:
            combo.addItem(text, key)
        index = next((i for i, (_t, key) in enumerate(options)
                      if key == selected_key), 0)
        combo.setCurrentIndex(index)
        combo.blockSignals(False)
        self._update_track_combo_warning(combo)

    def _refresh_track_combo_options(self):
        """
        Reconstruye las opciones de todos los combos conservando lo elegido.
        """
        if not is_widget_alive(self):
            return
        self._refresh_track_keys()
        self._show_track_keys()

    def _refresh_track_keys(self):
        """
        Pone al dia los tracks elegidos, sin widgets. Si el timeline cambio desde
        afuera (otra ventana importo, un undo), cada clave se pasa a los tracks
        de ahora con tracks_mod.rekey().
        """
        names = [t.name() for t in self.seq.videoTracks()]
        chosen = {
            row: tracks_mod.rekey(key, self._stack_names, names) if key else None
            for row, key in self._track_keys.items()}
        self._stack_names = names
        self._set_track_keys(chosen)

    def _show_track_keys(self):
        """Muestra en los combos y en la columna Track lo que dice el estado."""
        for row, combo in self._track_combos.items():
            self._fill_track_combo(combo, self._track_choices, self._track_keys[row])
        for row in self._publish_track_labels:
            self._update_publish_track_label(row)
        # Las opciones cambiaron: la columna toma el ancho del nombre mas largo.
        self._media_table.resizeColumnToContents(8)

    # ── construcción de combo de track ───────────────────────────────────────

    def _build_track_combo(self, item: dict, row_id: int):
        """Combo de track de una fila de _input, con el track sugerido elegido."""
        combo = _TrackComboBox()
        view = QtWidgets.QListView()
        view.setItemDelegate(_TrackComboDelegate(
            self._preview_track_label_color,
            greyed=not item.get("is_latest", True), parent=view,
        ))
        combo.setView(view)
        combo.setProperty("media_row", row_id)
        self._fill_track_combo(combo, self._track_choices, self._track_keys[row_id])
        combo.currentIndexChanged.connect(
            lambda _idx, rid=row_id, cmb=combo: self._on_track_combo_changed(
                rid, cmb.currentData(QtCore.Qt.UserRole)
            )
        )
        return combo

    def _update_track_combo_warning(self, combo):
        """Colorea el valor visible según track, versión o falta de asignación."""
        if combo is None:
            return
        track_key = self._track_keys[combo.property("media_row")]
        unassigned = track_key is None
        combo.setProperty("unassigned", "true" if unassigned else "false")
        tooltip = ""
        if unassigned:
            text_color = _NO_TRACK_COLOR
        elif track_key == tracks_mod.BIN_ONLY_KEY:
            text_color, tooltip = Color.TEXT_DIM, _BIN_ONLY_TOOLTIP
        elif tracks_mod.is_new_track_key(track_key):
            text_color, tooltip = _NEW_TRACK_COLOR, _NEW_TRACK_TOOLTIP
        else:
            item = self._table_rows[combo.property("media_row")]["item"]
            text_color = self._preview_track_label_color(
                self._track_name_from_key(track_key),
                greyed=not item.get("is_latest", True))
        font_weight = "bold" if unassigned else "normal"
        set_custom_tooltip(combo, tooltip)

        combo.setStyleSheet(
            (
                "QComboBox { background-color:%(surface)s; border:0px; "
                "color:%(fg)s; font-weight:%(fw)s; padding:1px 4px; }"
                "QComboBox::drop-down { border:0px; width:14px; }"
                "QComboBox::down-arrow { image:none; width:0px; height:0px; }"
                "QComboBox QAbstractItemView { background-color:%(popup)s; "
                "border:1px solid %(border)s; color:%(text)s; font-weight:normal; "
                "selection-background-color:%(surface)s; selection-color:%(text)s; "
                "outline:none; }"
            )
            % {
                "surface": Color.SURFACE,
                "popup": Color.SURFACE_HEADER,
                "border": Color.BORDER_STRONG,
                "text": Color.TEXT,
                "fg": text_color,
                "fw": font_weight,
            }
        )

    def _track_conflicts(self, row):
        """
        Otras filas TILDADAS del mismo track que no entran junto con `row`. Las
        destildadas no ocupan lugar, y solo un track de plates admite varios.
        """
        key = self._get_track_for_row(row)
        if not key or not self._checked[row]:
            return []
        others = [r for r in self._track_keys
                  if r != row and self._checked[r]
                  and self._get_track_for_row(r) == key]
        sharing = [self._table_rows[r]["item"] for r in others + [row]]
        if (classify_track_type(self._track_name_from_key(key)) == "plate"
                and tracks_mod.can_share(sharing, self._plate_capacity())):
            return []
        return others

    def _clear_row_track(self, row):
        """Deja la fila sin track (en rojo) porque no entra en el que tenia."""
        combo = self._track_combos[row]
        debug_print("_clear_row_track: '%s' cede el track %s" % (
            self._table_rows[row]["item"].get("name"), self._get_track_for_row(row)))
        self._track_keys[row] = None
        combo.blockSignals(True)
        combo.setCurrentIndex(0)  # "No track"
        combo.blockSignals(False)
        self._update_track_combo_warning(combo)

    def _on_track_combo_changed(self, changed_row: int, new_track_key):
        """
        Aplica el track elegido a mano. Los otros plates tildados que ya estaban
        ahi se quedan si entran todos en el largo del aPlate; si no, lo ceden.
        """
        self._track_keys[changed_row] = new_track_key
        self._update_track_combo_warning(self._track_combos.get(changed_row))
        for row in self._track_conflicts(changed_row):
            self._clear_row_track(row)

        self._update_action_btns()
        # Fuera de la señal del combo: ofrece el siguiente track nuevo.
        QtCore.QTimer.singleShot(0, self._refresh_track_combo_options)

    def _on_row_check_changed(self, row):
        """
        Pasa el tilde al estado. Una fila que se tilda puede no entrar mas en su
        track: se mira recien cuando termino el click, porque Select All y
        Shift+click cambian muchas juntas.
        """
        self._checked[row] = self._checkboxes[row].isChecked()
        if row in self._track_keys and self._checked[row]:
            QtCore.QTimer.singleShot(0, lambda: self._yield_track_if_full(row))

    def _yield_track_if_full(self, row):
        if is_widget_alive(self) and self._track_conflicts(row):
            self._clear_row_track(row)
            self._update_action_btns()

    def _split_checked_rows(self):
        """
        Filas tildadas: ([(fila, clave de track)], [las que van solo al bin],
        [las que no se importan]).

        Lo usan el preview y los dos imports, para que muestren y hagan lo mismo.
        Un track que no es de plates lleva un solo clip: la version mas alta.
        """
        by_track, bin_only, skipped = {}, [], []
        for row, checked in self._checked.items():
            row_data = self._table_rows[row]
            if (not checked or row_data.get("type") == "section_header"
                    or not row_data.get("item")):
                continue
            key = self._get_track_for_row(row)
            if key:
                by_track.setdefault(key, []).append(row)
            elif self._is_bin_only(row):
                bin_only.append(row)
            else:
                skipped.append(row)
        placed = []
        for key, rows in by_track.items():
            if classify_track_type(self._track_name_from_key(key)) != "plate":
                best = max(rows, key=lambda r: self._table_rows[r]["item"].get(
                    "version_num", -1))
                skipped += [r for r in rows if r != best]
                rows = [best]
            placed += [(row, key) for row in rows]
        return sorted(placed), sorted(bin_only), sorted(skipped)

    def bin_only_items(self):
        """[(item, color)] de lo tildado que va al bin y no al timeline."""
        return [(self._table_rows[row]["item"],
                 self._item_hiero_color(self._table_rows[row]))
                for row in self._split_checked_rows()[1]]

    def items_off_timeline(self):
        """
        Secciones que el preview dibuja debajo de los tracks: [(titulo, items)],
        cada item con su color en "_color". Sin las vacias.
        """
        _placed, bin_only, skipped = self._split_checked_rows()
        return [
            (title, [dict(self._table_rows[row]["item"],
                          _color=self._item_section_color(self._table_rows[row]))
                     for row in rows])
            for title, rows in (("BIN ONLY", bin_only), ("NO TRACK", skipped)) if rows
        ]

    def skipped_lines(self):
        """Items tildados que el import va a dejar afuera, para avisar."""
        lines = []
        for row in self._split_checked_rows()[2]:
            item = self._table_rows[row]["item"]
            name = item.get("name") or item.get("version_name") or "?"
            track = item.get("track")
            lines.append("%s  →  %s" % (name, track) if track and track != "?" else name)
        return lines

    def _plate_capacity(self):
        return tracks_mod.plate_capacity(self.input_items)

    def _get_track_for_row(self, row):
        """Clave del track de la fila; None si no va al timeline."""
        if row in self._track_keys:
            key = self._track_keys[row]
            return None if key == tracks_mod.BIN_ONLY_KEY else key or None
        row_data = self._table_rows[row]
        if row_data.get("type") == "section_header":
            return None
        track = row_data["item"].get("track")
        if not track or track == "?":
            return None
        return (self._track_key_for_name(track)
                or (tracks_mod.new_track_key(track) if tracks_mod.can_create(track)
                    else None))

    def _is_bin_only(self, row):
        return self._track_keys.get(row) == tracks_mod.BIN_ONLY_KEY

    def has_timeline_items(self):
        """True si hay algo tildado que va al timeline."""
        return any(checked and self._get_track_for_row(row) is not None
                   for row, checked in self._checked.items())

    def _update_action_btns(self):
        if not hasattr(self, "_checked"):
            return
        any_checked = any(self._checked.values())
        has_track_assigned = self.has_timeline_items()

        if hasattr(self, "_tab_bar") and self._tab_bar.count() > self.TAB_PREVIEW:
            self._tab_bar.setTabEnabled(self.TAB_PREVIEW, any_checked)
        if hasattr(self, "_import_now_btn"):
            self._import_now_btn.setEnabled(has_track_assigned)
        if hasattr(self, "_import_v000_btn"):
            self._import_v000_btn.setEnabled(has_track_assigned)
        if hasattr(self, "_preview_import_now_btn"):
            self._preview_import_now_btn.setEnabled(has_track_assigned)
        if hasattr(self, "_preview_import_v000_btn"):
            self._preview_import_v000_btn.setEnabled(has_track_assigned)

    def _on_tab_changed(self, index):
        """Manejador de cambio de tab. Ejecuta refresh si el tab necesita uno."""
        tab_map = {
            self.TAB_RENAME:    "rename",
            self.TAB_TRANSCODE: "transcode",
            self.TAB_IMPORT:    "import",
            self.TAB_PREVIEW:   "preview",
        }
        tab_name = tab_map.get(index)
        if tab_name and tab_name in self._needs_refresh:
            self._needs_refresh.discard(tab_name)
            self.input_items   = _scan_input_folder(self.shot_root)
            self.publish_items = _scan_publish_folders(self.shot_root)
            _trim_render_slates(self.input_items, self.publish_items)

        if index == self.TAB_RENAME:
            self._update_rename_page()
        elif index == self.TAB_TRANSCODE:
            saved_chk = {}
            if hasattr(self, "_convert_rows") and hasattr(self, "_convert_checkboxes"):
                for i, chk in self._convert_checkboxes.items():
                    if i < len(self._convert_rows):
                        path = self._convert_rows[i].get("path", "")
                        if path:
                            saved_chk[path] = chk.isChecked()
            self._update_convert_page(saved_chk=saved_chk)
        elif index == self.TAB_IMPORT:
            pass
        elif index == self.TAB_PREVIEW:
            self._update_import_page()

    # ── selección rápida ─────────────────────────────────────────

    def _select_all(self):
        for chk in self._checkboxes.values():
            chk.setChecked(True)

    def _clear_selection(self):
        for chk in self._checkboxes.values():
            chk.setChecked(False)

    def _select_section(self, section):
        for row_i in self._section_data_rows.get(section, []):
            if row_i in self._checkboxes:
                self._checkboxes[row_i].setChecked(True)

    # ══════════════════════════════════════════════════════════
    #  PAGINA: Rename
    # ══════════════════════════════════════════════════════════

    def _on_rename_row_clicked(self, row, col):
        display_rows = getattr(self, "_rename_display_rows", [])
        if row < len(display_rows) and display_rows[row].get("type") == "section_header":
            return
        if row in self._rename_checkboxes and self._shift_click_active():
            self._exclusive_check_row(self._rename_checkboxes, row)
            self._update_rename_btn_state()
            self._update_rename_summary()
            return
        if col <= 1:
            return
        if row in self._rename_checkboxes:
            chk = self._rename_checkboxes[row]
            if chk.isEnabled():
                chk.setChecked(not chk.isChecked())
        self._update_rename_btn_state()

    def _on_rename_chk_clicked(self, row):
        if self._shift_click_active() and self._exclusive_check_row(self._rename_checkboxes, row):
            self._update_rename_btn_state()
            self._update_rename_summary()

    def _on_rename_row_double_clicked(self, row, col):
        import os
        import subprocess
        display_rows = getattr(self, "_rename_display_rows", [])
        if row < len(display_rows) and display_rows[row].get("type") == "section_header":
            return
        if col > 1 and row in self._rename_checkboxes:
            chk = self._rename_checkboxes[row]
            if chk.isEnabled():
                chk.setChecked(not chk.isChecked())
            self._update_rename_btn_state()
        if row >= len(display_rows):
            return
        dr = display_rows[row]
        if dr.get("type") != "data":
            return
        it = dr["preview_row"]
        p = it.get("folder_path") if it.get("is_sequence") else it.get("item_path")
        if not p:
            return
        if os.name == "nt":
            os.startfile(p)
        elif os.name == "posix":
            subprocess.Popen(["open", p])

    def _populate_rename_section_header(self, row_i, row_data):
        ncols = self._rename_table.columnCount()
        color = row_data["color"]
        text_color = row_data.get("text_color", color)
        label = row_data["label"]

        if label == "PUBLISH":
            gradient = QtGui.QLinearGradient(0, 0, 0, 1)
            gradient.setCoordinateMode(QtGui.QGradient.ObjectBoundingMode)
            gradient.setColorAt(0.0, QtGui.QColor(_CLR_CLEANUP))
            gradient.setColorAt(0.5, QtGui.QColor(_CLR_ROTO))
            gradient.setColorAt(1.0, QtGui.QColor(_CLR_COMP))
            bar = QtWidgets.QTableWidgetItem()
            bar.setBackground(QtGui.QBrush(gradient))
            bar.setFlags(QtCore.Qt.NoItemFlags)
            self._rename_table.setItem(row_i, 0, bar)
        else:
            bar = QtWidgets.QTableWidgetItem()
            bar.setBackground(QtGui.QColor(color))
            bar.setFlags(QtCore.Qt.NoItemFlags)
            self._rename_table.setItem(row_i, 0, bar)

        self._rename_table.setSpan(row_i, 1, 1, ncols - 1)
        if label == "PUBLISH":
            lbl = GradientTextLabel("  " + label, [_CLR_COMP, _CLR_ROTO, _CLR_CLEANUP])
            lbl.setContentsMargins(8, 3, 8, 3)
            font = lbl.font()
            font.setBold(True)
            font.setPointSize(8)
            lbl.setFont(font)
        else:
            lbl = QtWidgets.QLabel("  " + label)
            lbl.setStyleSheet(
                "color: %s; font-weight: bold; font-size: 11px; "
                "padding: 3px 8px; background: #313131; letter-spacing: 1px;" % text_color
            )
        self._rename_table.setCellWidget(row_i, 1, lbl)
        self._rename_table.setRowHeight(row_i, 24)

    def _on_rename_chk_changed(self, row_i):
        display_rows = getattr(self, "_rename_display_rows", [])
        if row_i >= len(display_rows):
            return
        dr = display_rows[row_i]
        if dr.get("type") != "data":
            return
        it = dr["preview_row"]
        chk = self._rename_checkboxes.get(row_i)
        if chk is None:
            return
        is_checked = chk.isChecked()
        _dash = "<span style='color:#444444;'>—</span>"
        _plain = "<span style='color:%s;'>%%s</span>" % Color.TEXT
        # Cols 2 y 5 (original): colores solo si checkbox activado
        orig_disp = it.get("original_html", "") if is_checked else (_plain % _rn_escape(it.get("original_name", "")))
        fold_orig_disp = it.get("folder_original_html", "") if is_checked else (_plain % _rn_escape(it.get("folder_name", "")))
        self._rename_table.setCellWidget(row_i, 2, _cell_html_label(orig_disp))
        self._rename_table.setCellWidget(row_i, 5, _cell_html_label(fold_orig_disp))
        self._rename_table.setCellWidget(
            row_i, 4,
            _cell_html_label(it.get("renamed_html", "") if is_checked else _dash)
        )
        self._rename_table.setCellWidget(
            row_i, 6,
            _cell_html_label(it.get("folder_renamed_html", "") if is_checked else _dash)
        )
        if is_checked:
            st_color = _CLR_STATUS_PENDING
            st = it.get("status", "Pendiente")
            if not it.get("has_changes"):
                st_color = "#888888"
            st_html = "<span style='color:%s;'>%s</span>" % (st_color, st)
        else:
            st_html = _dash
        self._rename_table.setCellWidget(row_i, 7, _cell_html_label(st_html))
        self._update_rename_btn_state()
        self._update_rename_summary()

    def _build_page_rename(self):
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)
        layout.setSpacing(8)

        if Rename_Test_mode:
            _tm_row = QtWidgets.QHBoxLayout()
            _tm_lbl = QtWidgets.QLabel("  ⚠  TEST MODE")
            _tm_lbl.setStyleSheet(
                "color:%s; font-weight:bold; padding:2px 6px;" % Color.WARNING_TEXT
            )
            _tm_row.addWidget(_tm_lbl)
            _tm_row.addStretch()
            layout.addLayout(_tm_row)

        self._rename_table = QtWidgets.QTableWidget()
        self._rename_table.setColumnCount(8)
        self._rename_table.setHorizontalHeaderLabels(
            ["", "", "Original", "➜", "Renamed", "Folder Original", "Folder Renamed", "Estado"]
        )
        _estado_hdr = self._rename_table.horizontalHeaderItem(7)
        if _estado_hdr:
            _estado_hdr.setTextAlignment(QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter)
        self._rename_table.verticalHeader().setVisible(False)
        self._rename_table.setSelectionMode(QtWidgets.QAbstractItemView.NoSelection)
        self._rename_table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self._rename_table.setFocusPolicy(QtCore.Qt.NoFocus)
        self._rename_table.setShowGrid(False)
        self._rename_table.setStyleSheet(_TABLE_STYLE)
        self._rename_table.setMinimumHeight(120)
        self._rename_table.setSizePolicy(QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Expanding)
        hdr = self._rename_table.horizontalHeader()
        hdr.setMinimumSectionSize(1)
        hdr.setSectionResizeMode(0, QtWidgets.QHeaderView.Fixed)
        self._rename_table.setColumnWidth(0, 5)
        hdr.setSectionResizeMode(1, QtWidgets.QHeaderView.Fixed)
        # 34px: compensa el padding de item de Style.TABLE (6px por lado)
        self._rename_table.setColumnWidth(1, 34)
        hdr.setSectionResizeMode(2, QtWidgets.QHeaderView.Interactive)
        self._rename_table.setColumnWidth(2, 300)
        hdr.setSectionResizeMode(3, QtWidgets.QHeaderView.Fixed)
        self._rename_table.setColumnWidth(3, 24)
        hdr.setSectionResizeMode(4, QtWidgets.QHeaderView.Interactive)
        self._rename_table.setColumnWidth(4, 300)
        hdr.setSectionResizeMode(5, QtWidgets.QHeaderView.Interactive)
        self._rename_table.setColumnWidth(5, 210)
        hdr.setSectionResizeMode(6, QtWidgets.QHeaderView.Interactive)
        self._rename_table.setColumnWidth(6, 210)
        hdr.setSectionResizeMode(7, QtWidgets.QHeaderView.Interactive)
        self._rename_table.setColumnWidth(7, 175)
        hdr.setStretchLastSection(False)
        self._rename_table.cellClicked.connect(self._on_rename_row_clicked)
        self._rename_table.cellDoubleClicked.connect(self._on_rename_row_double_clicked)
        layout.addWidget(self._rename_table, 1)

        self._rename_summary_lbl = QtWidgets.QLabel("")
        self._rename_summary_lbl.setStyleSheet(
            "color:%s; padding:2px 6px;" % Color.TEXT_DIM
        )
        layout.addWidget(self._rename_summary_lbl)

        layout.addWidget(_separator())

        # Campos de texto del rename con la hoja de campos del pack.
        line_style = Style.LINE_EDIT

        # Opciones en 2 columnas — igual que transcode
        opts_row = QtWidgets.QHBoxLayout()
        opts_row.setSpacing(20)

        # Columna izquierda - Search & Replace 1 + 2
        col_left = QtWidgets.QVBoxLayout()
        col_left.setSpacing(6)

        col_left.addWidget(_section_label("Search & Replace 1"))
        sr1_row = QtWidgets.QHBoxLayout()
        self._rename_sr1_search = QtWidgets.QLineEdit()
        self._rename_sr1_search.setPlaceholderText("Search")
        self._rename_sr1_search.setStyleSheet(line_style)
        self._rename_sr1_replace = QtWidgets.QLineEdit()
        self._rename_sr1_replace.setPlaceholderText("Replace")
        self._rename_sr1_replace.setStyleSheet(line_style)
        self._rename_sr1_case = QtWidgets.QCheckBox("Case Sensitive")
        # Checkbox con texto: el del pack usa spacing 0 salvo esta propiedad.
        self._rename_sr1_case.setProperty("lgaLabeled", True)
        self._rename_sr1_case.setFocusPolicy(QtCore.Qt.NoFocus)
        _sr1_swap = QtWidgets.QPushButton("⇄")
        _sr1_swap.setStyleSheet(_BTN_SMALL)
        _sr1_swap.setFixedWidth(28)
        set_custom_tooltip(_sr1_swap, "Intercambiar Search y Replace")
        _sr1_swap.setFocusPolicy(QtCore.Qt.NoFocus)
        _sr1_swap.clicked.connect(lambda: self._swap_sr(self._rename_sr1_search, self._rename_sr1_replace))
        sr1_row.addWidget(self._rename_sr1_search, 1)
        sr1_row.addWidget(_sr1_swap, 0)
        sr1_row.addWidget(self._rename_sr1_replace, 1)
        sr1_row.addWidget(self._rename_sr1_case, 0)
        col_left.addLayout(sr1_row)

        col_left.addSpacing(8)

        col_left.addWidget(_section_label("Search & Replace 2"))
        sr2_row = QtWidgets.QHBoxLayout()
        self._rename_sr2_search = QtWidgets.QLineEdit()
        self._rename_sr2_search.setPlaceholderText("Search")
        self._rename_sr2_search.setStyleSheet(line_style)
        self._rename_sr2_replace = QtWidgets.QLineEdit()
        self._rename_sr2_replace.setPlaceholderText("Replace")
        self._rename_sr2_replace.setStyleSheet(line_style)
        self._rename_sr2_case = QtWidgets.QCheckBox("Case Sensitive")
        # Checkbox con texto: el del pack usa spacing 0 salvo esta propiedad.
        self._rename_sr2_case.setProperty("lgaLabeled", True)
        self._rename_sr2_case.setFocusPolicy(QtCore.Qt.NoFocus)
        _sr2_swap = QtWidgets.QPushButton("⇄")
        _sr2_swap.setStyleSheet(_BTN_SMALL)
        _sr2_swap.setFixedWidth(28)
        set_custom_tooltip(_sr2_swap, "Intercambiar Search y Replace")
        _sr2_swap.setFocusPolicy(QtCore.Qt.NoFocus)
        _sr2_swap.clicked.connect(lambda: self._swap_sr(self._rename_sr2_search, self._rename_sr2_replace))
        sr2_row.addWidget(self._rename_sr2_search, 1)
        sr2_row.addWidget(_sr2_swap, 0)
        sr2_row.addWidget(self._rename_sr2_replace, 1)
        sr2_row.addWidget(self._rename_sr2_case, 0)
        col_left.addLayout(sr2_row)

        col_left.addStretch()
        opts_row.addLayout(col_left, 3)

        # Wrapper para todo lo que va a la derecha de col_left.
        # Tiene stretch=1 igual que col_left, asi col_left mantiene su ancho (~50%).
        right_wrap = QtWidgets.QHBoxLayout()
        right_wrap.setSpacing(0)

        # Espacio entre col_left y el separador vertical
        right_wrap.addSpacing(10)

        # Separador vertical entre col_left y col_right
        right_wrap.addWidget(_separator("v"))

        # Espacio entre el separador y el contenido de col_right
        right_wrap.addSpacing(30)

        # Columna Prefix / Suffix + Delimiter / Digits
        col_pref_suf = QtWidgets.QVBoxLayout()
        col_pref_suf.setSpacing(6)

        col_pref_suf.addWidget(_section_label("Prefix"))
        prefix_row = QtWidgets.QHBoxLayout()
        self._rename_prefix_input = QtWidgets.QLineEdit()
        self._rename_prefix_input.setPlaceholderText("Prefix")
        self._rename_prefix_input.setStyleSheet(line_style)
        prefix_row.addWidget(self._rename_prefix_input, 1)
        prefix_row.addSpacing(20)
        col_pref_suf.addLayout(prefix_row)

        col_pref_suf.addSpacing(8)

        col_pref_suf.addWidget(_section_label("Suffix"))
        suffix_row = QtWidgets.QHBoxLayout()
        self._rename_suffix_input = QtWidgets.QLineEdit()
        self._rename_suffix_input.setPlaceholderText("Suffix")
        self._rename_suffix_input.setStyleSheet(line_style)
        suffix_row.addWidget(self._rename_suffix_input, 1)
        suffix_row.addSpacing(20)
        col_pref_suf.addLayout(suffix_row)

        col_pref_suf.addStretch()
        right_wrap.addLayout(col_pref_suf, 2)

        right_wrap.addSpacing(10)
        right_wrap.addWidget(_separator("v"))
        right_wrap.addSpacing(30)

        col_right = QtWidgets.QVBoxLayout()
        col_right.setSpacing(6)

        col_right.addWidget(_section_label("Delimiter"))
        delim_inner = QtWidgets.QHBoxLayout()
        delim_lbl = QtWidgets.QLabel("Before frame:")
        delim_lbl.setStyleSheet("color:%s;" % Color.TEXT)
        delim_inner.addWidget(delim_lbl)
        self._rename_delim_combo = _ArrowComboBox()
        self._rename_delim_combo.setStyleSheet(self._COMBO_STYLE)
        self._rename_delim_combo.setView(QtWidgets.QListView())
        self._rename_delim_combo.addItems(["_", "."])
        self._rename_delim_combo.setFixedWidth(80)
        self._rename_delim_combo.setFocusPolicy(QtCore.Qt.NoFocus)
        delim_inner.addWidget(self._rename_delim_combo)
        delim_inner.addStretch()
        delim_inner.addSpacing(20)
        col_right.addLayout(delim_inner)

        col_right.addSpacing(8)

        col_right.addWidget(_section_label("Frame Number Digit"))
        pad_inner = QtWidgets.QHBoxLayout()
        pad_lbl = QtWidgets.QLabel("Digits:")
        pad_lbl.setStyleSheet("color:%s;" % Color.TEXT)
        pad_inner.addWidget(pad_lbl)
        self._rename_digits_spin = _ArrowSpinBox()
        self._rename_digits_spin.setRange(1, 12)
        self._rename_digits_spin.setValue(4)
        self._rename_digits_spin.setStyleSheet(_ArrowSpinBox._STYLE)
        self._rename_digits_spin.setFixedWidth(88)
        self._rename_digits_spin.setFocusPolicy(QtCore.Qt.NoFocus)
        pad_inner.addWidget(self._rename_digits_spin)
        pad_inner.addStretch()
        pad_inner.addSpacing(20)
        col_right.addLayout(pad_inner)

        col_right.addStretch()
        right_wrap.addLayout(col_right, 1)

        # Espacio para correr la columna 3 hacia la derecha
        right_wrap.addSpacing(10)

        # Separador vertical
        right_wrap.addWidget(_separator("v"))

        # Espacio entre el separador y el contenido de col_extra
        right_wrap.addSpacing(30)

        # Columna Preset
        col_extra = QtWidgets.QVBoxLayout()
        col_extra.setSpacing(12)

        # Fila Preset: label + dropdown
        preset_row = QtWidgets.QHBoxLayout()
        preset_row.setSpacing(6)
        preset_lbl = QtWidgets.QLabel("Preset:")
        preset_lbl.setStyleSheet("color:%s;" % Color.TEXT)
        preset_row.addWidget(preset_lbl)
        self._rename_preset_combo = _ArrowComboBox()
        self._rename_preset_combo.setStyleSheet(self._COMBO_STYLE)
        _pix_trash_r = QtGui.QPixmap(str(SHARED_DIR / "icons" / "trash.svg"))
        _pix_hover_r = QtGui.QPixmap(str(SHARED_DIR / "icons" / "trash_hover.svg"))
        _r_list = _RenamePresetListView(self._on_rename_preset_delete)
        self._rename_preset_combo.setView(_r_list)
        _r_list.setItemDelegate(_RenamePresetDelegate(_r_list, _pix_trash_r, _pix_hover_r))
        self._rename_preset_combo.setMinimumWidth(180)
        self._rename_preset_combo.setFocusPolicy(QtCore.Qt.NoFocus)
        preset_row.addWidget(self._rename_preset_combo, 1)
        col_extra.addLayout(preset_row)

        self._rename_save_preset_btn = QtWidgets.QPushButton("Save Preset")
        self._rename_save_preset_btn.setStyleSheet(_BTN_SMALL)
        self._rename_save_preset_btn.setFocusPolicy(QtCore.Qt.NoFocus)
        self._rename_save_preset_btn.clicked.connect(self._on_rename_save_preset_clicked)
        col_extra.addWidget(self._rename_save_preset_btn)

        self._rename_clear_defaults_btn = QtWidgets.QPushButton("Reset Values")
        self._rename_clear_defaults_btn.setStyleSheet(_BTN_SMALL)
        self._rename_clear_defaults_btn.setFocusPolicy(QtCore.Qt.NoFocus)
        self._rename_clear_defaults_btn.clicked.connect(self._reset_rename_to_defaults)
        col_extra.addWidget(self._rename_clear_defaults_btn)
        col_extra.addStretch()
        right_wrap.addLayout(col_extra, 0)

        # Espacio libre a la derecha de la columna Preset
        _RENAME_COL3_RIGHT_PADDING = 20
        right_wrap.addSpacing(_RENAME_COL3_RIGHT_PADDING)

        opts_row.addLayout(right_wrap, 5)

        layout.addLayout(opts_row)
        layout.addWidget(_separator())

        btn_row = QtWidgets.QHBoxLayout()
        _oq_btn, _status_lbl = self._make_footer_pair()
        btn_row.addWidget(_oq_btn)
        btn_row.addSpacing(8)
        btn_row.addWidget(_status_lbl, 1)
        self._apply_rename_btn = QtWidgets.QPushButton("Run Rename")
        self._apply_rename_btn.setStyleSheet(_BTN_PRIMARY)
        self._apply_rename_btn.setEnabled(False)
        self._apply_rename_btn.setFocusPolicy(QtCore.Qt.NoFocus)
        self._apply_rename_btn.clicked.connect(self._run_rename)
        btn_row.addWidget(self._apply_rename_btn)
        layout.addSpacing(_BTN_ROW_TOP_SPACING)
        layout.addLayout(btn_row)

        self._rename_checkboxes = {}
        self._rename_selected_rows = []
        self._rename_preview_rows = []
        self._rename_display_rows = []
        self._rename_applying_preset = False
        # Debounce del refresh de preview: evita correr compute_preview en cada
        # keystroke. Se reinicia en cada _on_rename_settings_changed y dispara
        # el refresh tras `_RENAME_REFRESH_DEBOUNCE_MS` ms de inactividad.
        self._rename_refresh_timer = QtCore.QTimer(self)
        self._rename_refresh_timer.setSingleShot(True)
        self._rename_refresh_timer.setInterval(_RENAME_REFRESH_DEBOUNCE_MS)
        self._rename_refresh_timer.timeout.connect(self._refresh_rename_preview)
        self._rename_presets = rename_settings_mod.load_rename_presets()
        self._rename_settings = rename_settings_mod.load_settings()
        self._load_rename_settings_to_ui()
        self._connect_rename_autosave()
        self._rebuild_rename_preset_combo()
        self._rename_preset_combo.currentIndexChanged.connect(
            self._on_rename_preset_combo_changed
        )
        # Tab cycle: sólo entre los 4 line edits de SR1/SR2 (excluye swap, case
        # sensitive, combos y botones, que ya tienen FocusPolicy = NoFocus).
        QtWidgets.QWidget.setTabOrder(self._rename_sr1_search,  self._rename_sr1_replace)
        QtWidgets.QWidget.setTabOrder(self._rename_sr1_replace, self._rename_sr2_search)
        QtWidgets.QWidget.setTabOrder(self._rename_sr2_search,  self._rename_sr2_replace)
        QtWidgets.QWidget.setTabOrder(self._rename_sr2_replace, self._rename_prefix_input)
        QtWidgets.QWidget.setTabOrder(self._rename_prefix_input, self._rename_suffix_input)
        QtWidgets.QWidget.setTabOrder(self._rename_suffix_input, self._rename_sr1_search)
        self._refresh_rename_preview()
        return page

    def _connect_rename_autosave(self):
        for _w, _sig in [
            (self._rename_sr1_search, "textChanged"),
            (self._rename_sr1_replace, "textChanged"),
            (self._rename_sr1_case, "stateChanged"),
            (self._rename_sr2_search, "textChanged"),
            (self._rename_sr2_replace, "textChanged"),
            (self._rename_sr2_case, "stateChanged"),
            (self._rename_prefix_input, "textChanged"),
            (self._rename_suffix_input, "textChanged"),
            (self._rename_delim_combo, "currentIndexChanged"),
            (self._rename_digits_spin, "valueChanged"),
        ]:
            getattr(_w, _sig).connect(self._on_rename_settings_changed)

    def _load_rename_settings_to_ui(self):
        s = self._rename_settings
        sr1 = s.get("sr1", {})
        sr2 = s.get("sr2", {})
        prefix = s.get("prefix", {})
        suffix = s.get("suffix", {})
        dm = s.get("delimiter", {})
        pd = s.get("padding", {})
        self._rename_sr1_search.setText(sr1.get("search", ""))
        self._rename_sr1_replace.setText(sr1.get("replace", ""))
        self._rename_sr1_case.setChecked(sr1.get("case_sensitive", "false").lower() == "true")
        self._rename_sr2_search.setText(sr2.get("search", ""))
        self._rename_sr2_replace.setText(sr2.get("replace", ""))
        self._rename_sr2_case.setChecked(sr2.get("case_sensitive", "false").lower() == "true")
        self._rename_prefix_input.setText(prefix.get("text", ""))
        self._rename_suffix_input.setText(suffix.get("text", ""))
        d = dm.get("char", "_")
        self._rename_delim_combo.setCurrentIndex(1 if d == "." else 0)
        try:
            self._rename_digits_spin.setValue(int(pd.get("digits", "4")))
        except Exception:
            self._rename_digits_spin.setValue(4)

    def _collect_rename_settings_from_ui(self):
        return {
            "sr1": {
                "search": self._rename_sr1_search.text(),
                "replace": self._rename_sr1_replace.text(),
                "case_sensitive": str(self._rename_sr1_case.isChecked()).lower(),
            },
            "sr2": {
                "search": self._rename_sr2_search.text(),
                "replace": self._rename_sr2_replace.text(),
                "case_sensitive": str(self._rename_sr2_case.isChecked()).lower(),
            },
            "prefix": {
                "text": self._rename_prefix_input.text(),
            },
            "suffix": {
                "text": self._rename_suffix_input.text(),
            },
            "delimiter": {
                "char": self._rename_delim_combo.currentText(),
            },
            "padding": {
                "digits": str(self._rename_digits_spin.value()),
            },
        }

    def _swap_sr(self, search_edit, replace_edit):
        a, b = search_edit.text(), replace_edit.text()
        search_edit.setText(b)
        replace_edit.setText(a)

    def _on_rename_settings_changed(self, *_):
        self._rename_settings = self._collect_rename_settings_from_ui()
        rename_settings_mod.save_settings(self._rename_settings)
        # Debounce: en vez de refrescar el preview en cada keystroke, reiniciamos
        # el timer single-shot. Si llega otra edición antes de que dispare, se
        # cancela y vuelve a empezar la cuenta. El refresh corre cuando el user
        # pausa de tipear `_RENAME_REFRESH_DEBOUNCE_MS` ms.
        self._rename_refresh_timer.start()
        if not self._rename_applying_preset:
            self._update_rename_preset_combo_selection()

    def _reset_rename_to_defaults(self):
        self._rename_sr1_search.setText("")
        self._rename_sr1_replace.setText("")
        self._rename_sr1_case.setChecked(False)
        self._rename_sr2_search.setText("")
        self._rename_sr2_replace.setText("")
        self._rename_sr2_case.setChecked(False)
        self._rename_prefix_input.setText("")
        self._rename_suffix_input.setText("")
        self._rename_delim_combo.setCurrentIndex(0)  # "_"
        self._rename_digits_spin.setValue(4)

    # ── Presets de rename ──────────────────────────────────────────────────────

    def _current_rename_preset_dict(self):
        """Snapshot de los 6 steps en formato preset (sin nombre)."""
        return {
            "sr1_search":  self._rename_sr1_search.text(),
            "sr1_replace": self._rename_sr1_replace.text(),
            "sr1_case":    "true" if self._rename_sr1_case.isChecked() else "false",
            "sr2_search":  self._rename_sr2_search.text(),
            "sr2_replace": self._rename_sr2_replace.text(),
            "sr2_case":    "true" if self._rename_sr2_case.isChecked() else "false",
            "prefix":      self._rename_prefix_input.text(),
            "suffix":      self._rename_suffix_input.text(),
            "delim":       self._rename_delim_combo.currentText(),
            "digits":      str(self._rename_digits_spin.value()),
        }

    def _rebuild_rename_preset_combo(self, force_select=None):
        """Reconstruye items del combo basado en self._rename_presets.

        - Sin presets: un único item "(sin presets)" y combo deshabilitado.
        - Con presets: lista los presets precedidos del placeholder virtual "----".
          Si force_select es un índice válido (0-based en self._rename_presets),
          selecciona ese preset; si no, selecciona "----".
        """
        combo = self._rename_preset_combo
        combo.blockSignals(True)
        combo.clear()
        if not self._rename_presets:
            combo.addItem(_RENAME_PRESET_PLACEHOLDER_EMPTY)
            combo.setEnabled(False)
            combo.setCurrentIndex(0)
            combo.blockSignals(False)
            return

        combo.setEnabled(True)
        combo.addItem(_RENAME_PRESET_PLACEHOLDER_NOMATCH)
        for p in self._rename_presets:
            combo.addItem(p.get("name", ""))

        if force_select is not None and 0 <= force_select < len(self._rename_presets):
            combo.setCurrentIndex(force_select + 1)  # +1 por el "----" en pos 0
        else:
            combo.setCurrentIndex(0)  # "----"
        combo.blockSignals(False)

    def _preset_matches_current(self, preset):
        cur = self._current_rename_preset_dict()
        for k in rename_settings_mod.PRESET_FIELDS:
            if str(preset.get(k, "")) != cur[k]:
                return False
        return True

    def _find_matching_rename_preset_index(self):
        """Devuelve el índice en self._rename_presets que matchea, o -1."""
        for i, p in enumerate(self._rename_presets):
            if self._preset_matches_current(p):
                return i
        return -1

    def _update_rename_preset_combo_selection(self):
        """Selecciona en el combo el preset que matchea con el estado actual de
        los 6 steps, o '----' si ninguno matchea. No hace nada si no hay
        presets cargados (combo en '(sin presets)' deshabilitado)."""
        if not self._rename_presets:
            return
        combo = self._rename_preset_combo
        match_idx = self._find_matching_rename_preset_index()
        target = (match_idx + 1) if match_idx >= 0 else 0  # +1 por '----' en pos 0
        if combo.currentIndex() == target:
            return
        combo.blockSignals(True)
        combo.setCurrentIndex(target)
        combo.blockSignals(False)

    def _on_rename_preset_combo_changed(self, idx):
        # idx 0 es el placeholder "----" (con presets) o "(sin presets)" (sin presets)
        if idx <= 0 or not self._rename_presets:
            return
        preset_idx = idx - 1  # los presets reales empiezan en 1
        if preset_idx >= len(self._rename_presets):
            return
        self._apply_rename_preset(self._rename_presets[preset_idx])

    def _apply_rename_preset(self, preset):
        """Setea los widgets desde el preset. Dispara autosave + refresh, pero el
        flag _rename_applying_preset evita que el combo se mueva a '----'."""
        self._rename_applying_preset = True
        try:
            self._rename_sr1_search.setText(preset.get("sr1_search", ""))
            self._rename_sr1_replace.setText(preset.get("sr1_replace", ""))
            self._rename_sr1_case.setChecked(
                str(preset.get("sr1_case", "false")).lower() == "true"
            )
            self._rename_sr2_search.setText(preset.get("sr2_search", ""))
            self._rename_sr2_replace.setText(preset.get("sr2_replace", ""))
            self._rename_sr2_case.setChecked(
                str(preset.get("sr2_case", "false")).lower() == "true"
            )
            self._rename_prefix_input.setText(preset.get("prefix", ""))
            self._rename_suffix_input.setText(preset.get("suffix", ""))
            d = preset.get("delim", "_")
            self._rename_delim_combo.setCurrentIndex(1 if d == "." else 0)
            try:
                self._rename_digits_spin.setValue(int(preset.get("digits", "4")))
            except Exception:
                self._rename_digits_spin.setValue(4)
        finally:
            self._rename_applying_preset = False

    def _on_rename_save_preset_clicked(self):
        name = rename_settings_mod.show_save_rename_preset_dialog(parent=self)
        if not name:
            return
        new_preset = {"name": name}
        new_preset.update(self._current_rename_preset_dict())
        self._rename_presets.append(new_preset)
        rename_settings_mod.save_rename_presets(self._rename_presets)
        # Reconstruir combo y seleccionar el preset recien agregado.
        self._rebuild_rename_preset_combo(
            force_select=len(self._rename_presets) - 1
        )

    def _on_rename_preset_delete(self, row):
        """Callback del trash icon del listview (row es el row del combo).

        Con presets cargados el row 0 es '----' (no deletable) y los presets
        reales empiezan en row 1. Tras borrar, el combo queda en '----'.
        """
        if not self._rename_presets:
            return
        preset_idx = row - 1
        if not 0 <= preset_idx < len(self._rename_presets):
            return
        del self._rename_presets[preset_idx]
        rename_settings_mod.save_rename_presets(self._rename_presets)
        self._rename_preset_combo.hidePopup()
        self._rebuild_rename_preset_combo()
        # Si el estado actual matchea otro preset que quedó, lo selecciona;
        # si no, queda el "----" que dejó _rebuild_rename_preset_combo.
        self._update_rename_preset_combo_selection()

    def _update_rename_page(self):
        debug_print(
            "_update_rename_page start publish=%d input=%d" % (
                len(getattr(self, "publish_items", []) or []),
                len(getattr(self, "input_items", []) or []),
            )
        )
        all_items = []
        for p in getattr(self, "publish_items", []):
            if p.get("has_versions"):
                item = dict(p)
                item["source"] = "publish"
                all_items.append(item)
        for inp in getattr(self, "input_items", []):
            if inp["kind"] == "exr_seq":
                item = dict(inp)
                item["source"] = "plates"
                all_items.append(item)
        for inp in getattr(self, "input_items", []):
            if inp["kind"] == "mov":
                item = dict(inp)
                item["source"] = "refs"
                all_items.append(item)
        self._rename_selected_rows = rename_mod.build_selected_rows(all_items)
        debug_print("_update_rename_page selected rows=%d" % len(self._rename_selected_rows))
        self._refresh_rename_preview()
        debug_print("_update_rename_page done")

    def _refresh_rename_preview(self):
        if not hasattr(self, "_rename_table"):
            debug_print("_refresh_rename_preview skipped: no _rename_table", level="warning")
            return
        debug_print("_refresh_rename_preview start")

        # Guardar estados de checkboxes actuales por item_path para preservarlos
        saved_chk_states = {}
        _old_display = getattr(self, "_rename_display_rows", [])
        _old_chk = getattr(self, "_rename_checkboxes", {})
        for _i, _chk in _old_chk.items():
            if _i < len(_old_display) and _old_display[_i].get("type") == "data":
                _pr = _old_display[_i]["preview_row"]
                saved_chk_states[_pr.get("item_path", "")] = _chk.isChecked()

        colors = {
            1: _CLR_COMP_DWAA,  # verde suave (antes amarillo, choca con step 4)
            2: _CLR_PAR,
            3: "#c678dd",
            4: "#e5c07b",
            5: _CLR_COMP,
            6: _CLR_FRAMES,
        }
        self._rename_preview_rows = rename_mod.compute_preview(
            getattr(self, "_rename_selected_rows", []),
            self._collect_rename_settings_from_ui() if hasattr(self, "_rename_sr1_search") else getattr(self, "_rename_settings", {}),
            colors,
            shot_name=self.shot_name,
            shotname_color=SHOTNAME_COLOR,
        )
        debug_print("_refresh_rename_preview computed rows=%d" % len(self._rename_preview_rows))

        # Construir display_rows: secciones intercaladas igual que la tabla principal
        _SECTION_META = {
            "publish": ("PUBLISH",    "#777777",  "#777777"),
            "plates":  ("PLATES",     _CLR_PLATES, "#6fc9d9"),
            "refs":    ("REFERENCES", _CLR_REFS,   _CLR_REFS),
        }
        _TASK_BAR_CLR = {
            "comp":    _CLR_COMP,
            "roto":    _CLR_ROTO,
            "cleanup": _CLR_CLEANUP,
            "dmp":     _CLR_DMP,
            CG_TASK_NAME: _CLR_CG,
        }
        seen_sections = []
        display_rows = []
        for pr in self._rename_preview_rows:
            src = pr.get("source", "")
            if src not in seen_sections:
                seen_sections.append(src)
                label, color, text_color = _SECTION_META.get(src, (src.upper(), "#777777", "#777777"))
                display_rows.append({
                    "type": "section_header",
                    "label": label,
                    "color": color,
                    "text_color": text_color,
                    "source": src,
                })
            display_rows.append({"type": "data", "preview_row": pr})
        self._rename_display_rows = display_rows
        debug_print("_refresh_rename_preview display rows=%d" % len(display_rows))

        self._rename_table.clearSpans()
        self._rename_table.setRowCount(len(display_rows))
        self._rename_checkboxes = {}

        for i, dr in enumerate(display_rows):
            if dr["type"] == "section_header":
                self._populate_rename_section_header(i, dr)
                continue

            it = dr["preview_row"]
            blocked = it.get("blocked", False)

            # Barra de color según sección/tarea (nunca gris por blocked)
            src = it.get("source", "")
            if src == "publish":
                task = (it.get("item") or {}).get("task", "")
                bar_color = _TASK_BAR_CLR.get(task, _CLR_COMP)
            elif src == "refs":
                bar_color = _CLR_REFS
            else:
                bar_color = _CLR_PLATES
            bar = QtWidgets.QTableWidgetItem()
            bar.setBackground(QtGui.QColor(bar_color))
            bar.setFlags(QtCore.Qt.NoItemFlags)
            self._rename_table.setItem(i, 0, bar)

            # Estado inicial del checkbox: preservar si hay estado guardado, sino default
            item_path = it.get("item_path", "")
            if blocked:
                initial_checked = False
            elif item_path in saved_chk_states:
                initial_checked = saved_chk_states[item_path]
            else:
                initial_checked = True

            chk = QtWidgets.QCheckBox()
            chk.setChecked(initial_checked)  # antes de conectar la señal
            chk.setEnabled(not blocked)
            chk.stateChanged.connect(lambda _state, ri=i: self._on_rename_chk_changed(ri))
            chk.clicked.connect(lambda _checked=False, ri=i: self._on_rename_chk_clicked(ri))
            self._rename_checkboxes[i] = chk
            cbox = QtWidgets.QWidget()
            cl = QtWidgets.QHBoxLayout(cbox)
            cl.setContentsMargins(0, 0, 0, 0)
            cl.setAlignment(QtCore.Qt.AlignCenter)
            cl.addWidget(chk)
            self._rename_table.setCellWidget(i, 1, cbox)

            _dash = "<span style='color:#444444;'>—</span>"
            _plain = "<span style='color:%s;'>%%s</span>" % Color.TEXT
            # Col 2 (original): colores solo si checkbox activo; plano si no
            if blocked:
                orig_disp = _plain % _rn_escape(it.get("original_name", ""))
            elif initial_checked:
                orig_disp = it.get("original_html", "")
            else:
                orig_disp = _plain % _rn_escape(it.get("original_name", ""))
            self._rename_table.setCellWidget(i, 2, _cell_html_label(orig_disp))
            arrow = QtWidgets.QTableWidgetItem("➜")
            arrow.setForeground(QtGui.QColor("#444444" if blocked else "#666666"))
            arrow.setTextAlignment(QtCore.Qt.AlignCenter)
            self._rename_table.setItem(i, 3, arrow)

            if blocked:
                self._rename_table.setCellWidget(i, 4, _cell_html_label(_dash))
                self._rename_table.setCellWidget(i, 5, _cell_html_label(
                    _plain % _rn_escape(it.get("folder_name", ""))))
                self._rename_table.setCellWidget(i, 6, _cell_html_label(_dash))
                st_html = "<span style='color:%s;'>%s</span>" % (
                    _CLR_STATUS_UPSCALE, it.get("status", "Bloqueado"))
            elif initial_checked:
                self._rename_table.setCellWidget(
                    i, 4, _cell_html_label(it.get("renamed_html", "")))
                self._rename_table.setCellWidget(i, 5, _cell_html_label(it.get("folder_original_html", "")))
                self._rename_table.setCellWidget(
                    i, 6, _cell_html_label(it.get("folder_renamed_html", "")))
                st_color = _CLR_STATUS_PENDING
                st = it.get("status", "Pendiente")
                if not it.get("has_changes"):
                    st_color = "#888888"
                st_html = "<span style='color:%s;'>%s</span>" % (st_color, st)
            else:
                # Unchecked (estado guardado)
                self._rename_table.setCellWidget(i, 4, _cell_html_label(_dash))
                self._rename_table.setCellWidget(i, 5, _cell_html_label(
                    _plain % _rn_escape(it.get("folder_name", ""))))
                self._rename_table.setCellWidget(i, 6, _cell_html_label(_dash))
                st_html = _dash
            self._rename_table.setCellWidget(i, 7, _cell_html_label(st_html))

        self._update_rename_summary()
        self._update_rename_btn_state()
        debug_print("_refresh_rename_preview done")

    def _update_import_handle_label(self):
        """Actualiza el label de handle auto-calculado debajo de la tabla de import preview."""
        if not hasattr(self, "_import_handle_lbl"):
            return
        info = getattr(self, "_handle_info", {})
        retime = getattr(self, "_retime_info", None)
        if not info and not retime:
            self._import_handle_lbl.setText("")
            self._import_handle_lbl.setVisible(False)
            return

        parts = []
        if retime:
            parts.append(
                '<span style="color:#e08033">⚠ retime</span>'
                '<span style="color:#888888"> &nbsp;%s: </span>'
                '<span style="color:#aa9e54">%d f</span>'
                '<span style="color:#888888"> &nbsp;vs plate %d f — the shot takes %d f</span>'
                % (retime["name"], retime["frames"], retime["plate_frames"],
                   retime["frames"])
            )
        for tkey in sorted(info.keys()):
            h = info[tkey]
            tname = self._track_name_from_key(tkey)
            h_in  = h["handle_in"]
            h_out = h["handle_out"]
            if h["half_frame"]:
                text = (
                    '<span style="color:#888888">%s handle: </span>'
                    '<span style="color:#aa9e54">%d f</span>'
                    '<span style="color:#888888"> &nbsp;(in <b>%d</b> / out <b>%d</b>) &nbsp;</span>'
                    '<span style="color:#e08033">⚠ diferencia impar — handle asimétrico</span>'
                    % (tname, h_in, h_in, h_out)
                )
            else:
                text = (
                    '<span style="color:#888888">%s handle: </span>'
                    '<span style="color:#aa9e54">%d f</span>'
                    % (tname, h_in)
                )
            parts.append(text)

        separator = '<span style="color:#555555"> &nbsp;&nbsp;|&nbsp;&nbsp; </span>'
        self._import_handle_lbl.setText(
            "<html><body>" + separator.join(parts) + "</body></html>"
        )
        self._import_handle_lbl.setVisible(True)

    def _update_rename_summary(self):
        """Recalcula y actualiza el label de resumen de la tabla de rename."""
        blocked_n = 0
        checked_ok = 0
        display_rows = getattr(self, "_rename_display_rows", [])
        for i, dr in enumerate(display_rows):
            if dr.get("type") != "data":
                continue
            it = dr["preview_row"]
            if it.get("blocked"):
                blocked_n += 1
            else:
                chk = self._rename_checkboxes.get(i)
                if chk and chk.isChecked() and it.get("has_changes"):
                    checked_ok += 1
        if hasattr(self, "_rename_summary_lbl"):
            self._rename_summary_lbl.setText(
                "%d items · %d listos para rename · %d bloqueados" % (
                    len(getattr(self, "_rename_preview_rows", [])), checked_ok, blocked_n
                )
            )

    def _update_rename_btn_state(self):
        ready = False
        display_rows = getattr(self, "_rename_display_rows", [])
        for i, chk in self._rename_checkboxes.items():
            if not chk.isEnabled() or not chk.isChecked():
                continue
            if i < len(display_rows):
                dr = display_rows[i]
                if dr.get("type") == "data" and dr["preview_row"].get("has_changes"):
                    ready = True
                    break
        self._apply_rename_btn.setEnabled(ready)
        set_custom_tooltip(self._apply_rename_btn, "" if ready else "No hay filas válidas con cambios")

    def _run_rename(self):
        # Si hay un refresh debounceado pendiente, flushearlo ahora para que la
        # tabla esté sincronizada con los settings actuales antes de ejecutar.
        if (hasattr(self, "_rename_refresh_timer")
                and self._rename_refresh_timer.isActive()):
            self._rename_refresh_timer.stop()
            self._refresh_rename_preview()

        to_apply = []
        display_rows = getattr(self, "_rename_display_rows", [])
        for i, chk in self._rename_checkboxes.items():
            if not chk.isEnabled() or not chk.isChecked():
                continue
            if i < len(display_rows):
                dr = display_rows[i]
                if dr.get("type") != "data":
                    continue
                row = dr["preview_row"]
                if row.get("blocked") or not row.get("has_changes"):
                    continue
                to_apply.append(row)

        # Guardar estado de checkboxes ANTES de ejecutar para restaurarlos después
        saved_chk = {
            idx: chk.isChecked()
            for idx, chk in self._rename_checkboxes.items()
        }

        # Construir mapping old_path → new_path para actualizar self._table_rows tras éxito
        old_to_new = {}
        for pr in to_apply:
            old_path = pr.get("item_path") or pr.get("folder_path", "")
            if pr.get("is_sequence"):
                new_folder = str(Path(pr["folder_path"]).parent / pr["target_folder_name"])
                old_to_new[os.path.normcase(os.path.normpath(old_path))] = {
                    "new_path": new_folder,
                    "new_name": pr["target_folder_name"],
                    "is_sequence": True,
                }
            else:
                new_file = str(Path(pr["item_path"]).with_name(pr["renamed_name"]))
                old_to_new[os.path.normcase(os.path.normpath(old_path))] = {
                    "new_path": new_file,
                    "new_name": pr["renamed_name"],
                    "is_sequence": False,
                }

        if Rename_Test_mode:
            show_info(
                self,
                "Rename Test Mode",
                "Rename_Test_mode está activo.\n"
                "Se creará la carpeta 'renamned' en paralelo y se renombrará SOLO sobre la copia.",
            )
        result = rename_mod.execute_ops(
            to_apply,
            test_mode=Rename_Test_mode,
            test_folder_name="renamned",
            log_fn=debug_print,
        )
        if result.get("errors"):
            show_warning(
                self,
                "Rename",
                "Se produjo un error durante el rename:\n%s" % "\n".join(result["errors"]),
            )
            return
        applied = int(result.get("applied", 0))
        if applied > 0:
            self._needs_refresh.update({"transcode", "import"})

            # Actualizar rutas en self._table_rows para reflejar los items renombrados
            for row_data in self._table_rows:
                if row_data.get("type") != "data":
                    continue
                item = row_data["item"]
                item_path_norm = os.path.normcase(os.path.normpath(str(item.get("path", ""))))
                if item_path_norm in old_to_new:
                    mapping = old_to_new[item_path_norm]
                    item["path"] = mapping["new_path"]
                    item["name"] = mapping["new_name"]
                    if mapping["is_sequence"]:
                        try:
                            new_folder_p = Path(mapping["new_path"])
                            if new_folder_p.exists():
                                exr_files = sorted(
                                    f for f in new_folder_p.iterdir()
                                    if f.is_file() and f.suffix.lower() == ".exr"
                                )
                                if exr_files:
                                    item["first_file"] = str(exr_files[0])
                        except Exception:
                            pass
                    else:
                        item["first_file"] = mapping["new_path"]

            self._update_rename_page()

        self._refresh_rename_preview()

        # Marcar con estado de éxito los items renombrados
        if applied > 0:
            renamed_new_paths = {
                os.path.normcase(os.path.normpath(v["new_path"]))
                for v in old_to_new.values()
            }
            for i, dr in enumerate(self._rename_display_rows):
                if dr.get("type") != "data":
                    continue
                pr = dr["preview_row"]
                item_path_norm = os.path.normcase(os.path.normpath(pr.get("item_path", "")))
                if item_path_norm in renamed_new_paths:
                    st_html = "<span style='color:%s;'>✓ Renombrado</span>" % _CLR_STATUS_DONE
                    self._rename_table.setCellWidget(i, 7, _cell_html_label(st_html))

        # Restaurar estados de checkboxes tal como estaban antes del rename
        for idx, was_checked in saved_chk.items():
            if idx in self._rename_checkboxes:
                chk = self._rename_checkboxes[idx]
                if chk.isEnabled() and chk.isChecked() != was_checked:
                    chk.setChecked(was_checked)

    # ══════════════════════════════════════════════════════════
    #  PAGINA: Transcode Plates
    # ══════════════════════════════════════════════════════════

    # Presets de resolución: label ➜ (W, H) o None (original)
    # Era una copia literal de _COMBO_BASE; ahora comparte la misma hoja.
    _COMBO_STYLE = _COMBO_BASE

    # Spinbox con flechas propias dibujadas por CSS (triangulos de borde):
    # redefine ::up-arrow/::down-arrow a proposito, que es lo que exige la
    # trampa documentada del QSpinBox para no quedarse sin flechas.
    _SPIN_STYLE = """
        QSpinBox, QDoubleSpinBox {
            background-color: %(surface)s; border: 1px solid %(border)s;
            color: %(text)s; padding: 2px 20px 2px 4px;
        }
        QSpinBox::up-button, QDoubleSpinBox::up-button {
            subcontrol-origin: border; subcontrol-position: top right;
            width: 18px; border-left: 1px solid %(border)s;
            background-color: %(raised)s;
        }
        QSpinBox::up-button:hover, QDoubleSpinBox::up-button:hover {
            background-color: %(hover)s;
        }
        QSpinBox::up-arrow, QDoubleSpinBox::up-arrow {
            image: none;
            border-left: 4px solid transparent;
            border-right: 4px solid transparent;
            border-bottom: 4px solid %(arrow)s;
            width: 0px; height: 0px;
        }
        QSpinBox::down-button, QDoubleSpinBox::down-button {
            subcontrol-origin: border; subcontrol-position: bottom right;
            width: 18px; border-left: 1px solid %(border)s;
            background-color: %(raised)s;
        }
        QSpinBox::down-button:hover, QDoubleSpinBox::down-button:hover {
            background-color: %(hover)s;
        }
        QSpinBox::down-arrow, QDoubleSpinBox::down-arrow {
            image: none;
            border-left: 4px solid transparent;
            border-right: 4px solid transparent;
            border-top: 4px solid %(arrow)s;
            width: 0px; height: 0px;
        }
    """ % {
        "surface": Color.SURFACE,
        "border": Color.BORDER_STRONG,
        "text": Color.TEXT,
        "raised": Color.SURFACE_RAISED,
        "hover": Color.SURFACE_HOVER,
        "arrow": Color.TEXT,
    }

    def _build_page_convert(self):
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)
        layout.setSpacing(8)

        # Tabla de plates a transcodear
        # col 0: barra color (10px)  col 1: checkbox (28px)
        # col 2: Nombre  col 3: Origen  col 4: ➜  col 5: Destino  col 6: Tamaño  col 7: Estado
        self._convert_table = QtWidgets.QTableWidget()
        self._convert_table.setColumnCount(8)
        self._convert_table.setHorizontalHeaderLabels(
            ["", "", "Nombre", "Origen", "➜", "Destino", "Tamaño", "Estado"]
        )
        self._convert_table.verticalHeader().setVisible(False)
        self._convert_table.setSelectionMode(QtWidgets.QAbstractItemView.NoSelection)
        self._convert_table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self._convert_table.setFocusPolicy(QtCore.Qt.NoFocus)
        self._convert_table.setShowGrid(False)
        self._convert_table.setStyleSheet(_TABLE_STYLE)
        self._convert_table.setMinimumHeight(120)
        self._convert_table.setMaximumHeight(220)
        hdr = self._convert_table.horizontalHeader()
        hdr.setMinimumSectionSize(1)
        hdr.setSectionResizeMode(0, QtWidgets.QHeaderView.Fixed)
        self._convert_table.setColumnWidth(0, 5)
        hdr.setSectionResizeMode(1, QtWidgets.QHeaderView.Fixed)
        # 34px: compensa el padding de item de Style.TABLE (6px por lado)
        self._convert_table.setColumnWidth(1, 34)
        hdr.setSectionResizeMode(2, QtWidgets.QHeaderView.Stretch)
        # Origen (col 3) — 400px para "4096×2160 (2.39:1) (2) · 16b · RGB · dwaa · 480f - 20.0s"
        hdr.setSectionResizeMode(3, QtWidgets.QHeaderView.Interactive)
        self._convert_table.setColumnWidth(3, 400)
        # Flecha (col 4)
        hdr.setSectionResizeMode(4, QtWidgets.QHeaderView.ResizeToContents)
        # Destino (col 5) — mínimo 320px para "2048×858 (2.39:1) · half · RGB · dwaa"
        hdr.setSectionResizeMode(5, QtWidgets.QHeaderView.Interactive)
        self._convert_table.setColumnWidth(5, 320)
        # Tamaño — ajusta al contenido; Estado — ancho fijo para caber barra de progreso
        hdr.setSectionResizeMode(6, QtWidgets.QHeaderView.ResizeToContents)
        hdr.setSectionResizeMode(7, QtWidgets.QHeaderView.Interactive)
        self._convert_table.setColumnWidth(7, 130)
        self._convert_checkboxes = {}
        self._convert_table.cellClicked.connect(self._on_convert_row_clicked)
        self._convert_table.cellDoubleClicked.connect(self._on_convert_row_double_clicked)
        layout.addWidget(self._convert_table)

        layout.addWidget(_separator())

        # ── Opciones en 2 columnas ─────────────────────────────────
        opts_row = QtWidgets.QHBoxLayout()
        opts_row.setSpacing(20)

        # Columna izquierda — Codec / Calidad
        col_codec = QtWidgets.QVBoxLayout()
        col_codec.setSpacing(6)
        col_codec.addWidget(_section_label("Codec / Calidad"))

        dwaa_option_row = QtWidgets.QHBoxLayout()
        dwaa_option_row.setSpacing(8)
        self._convert_dwaa_chk = QtWidgets.QCheckBox("Convertir a DWAA")
        self._convert_dwaa_chk.setChecked(True)
        # Checkbox con texto: el del pack usa spacing 0 salvo esta propiedad.
        self._convert_dwaa_chk.setProperty("lgaLabeled", True)
        self._convert_dwaa_chk.stateChanged.connect(self._on_dwaa_chk_changed)
        dwaa_option_row.addWidget(self._convert_dwaa_chk)
        self._convert_dwaa_level_lbl = QtWidgets.QLabel(
            "compression %d" % _DWAA_COMPRESSION_LEVEL
        )
        self._convert_dwaa_level_lbl.setStyleSheet(
            "color:%s; padding:2px;" % Color.TEXT_DIM
        )
        dwaa_option_row.addWidget(self._convert_dwaa_level_lbl)
        dwaa_option_row.addStretch()
        col_codec.addLayout(dwaa_option_row)

        ch_row = QtWidgets.QHBoxLayout()
        ch_lbl = QtWidgets.QLabel("Channels:")
        ch_lbl.setStyleSheet("color:%s;" % Color.TEXT)
        ch_row.addWidget(ch_lbl)
        self._convert_channels = _ArrowComboBox()
        self._convert_channels.setStyleSheet(self._COMBO_STYLE)
        self._convert_channels.setView(QtWidgets.QListView())
        for opt in ("Mantener", "Reducir a RGB"):
            self._convert_channels.addItem(opt)
        self._convert_channels.setFixedWidth(170)
        self._convert_channels.currentIndexChanged.connect(
            lambda *_: self._refresh_convert_destinos()
        )
        ch_row.addWidget(self._convert_channels)
        ch_row.addStretch()
        col_codec.addLayout(ch_row)

        col_codec.addStretch()
        opts_row.addLayout(col_codec, 1)

        # Separador vertical
        opts_row.addWidget(_separator("v"))

        # Columna derecha — Resolución
        col_res = QtWidgets.QVBoxLayout()
        col_res.setSpacing(6)
        col_res.addWidget(_section_label("Resolución"))

        res_row = QtWidgets.QHBoxLayout()
        res_lbl = QtWidgets.QLabel("Destino:")
        res_lbl.setStyleSheet("color:%s;" % Color.TEXT)
        res_row.addWidget(res_lbl)
        self._res_combo = _ArrowComboBox()
        self._res_combo.setStyleSheet(self._COMBO_STYLE)
        _pix_trash = QtGui.QPixmap(str(SHARED_DIR / "icons" / "trash.svg"))
        _pix_hover = QtGui.QPixmap(str(SHARED_DIR / "icons" / "trash_hover.svg"))
        _res_list = _ResPresetListView(self._on_delete_preset)
        self._res_combo.setView(_res_list)
        _res_list.setItemDelegate(_ResPresetDelegate(_res_list, _pix_trash, _pix_hover))
        for label, preset in self._res_presets:
            if preset and preset not in ("custom", "timeline"):
                tw, th = preset
                ar = _ar_str(tw, th)
                display = ("%s  [%s]" % (label, ar)) if ar else label
            else:
                display = label
            self._res_combo.addItem(display)
        self._res_combo.currentIndexChanged.connect(self._on_res_preset_changed)
        self._res_combo.setMinimumWidth(260)
        res_row.addWidget(self._res_combo)
        res_row.addStretch()
        col_res.addLayout(res_row)

        # Custom W × H (oculto salvo Custom) — usa _ArrowSpinBox (solución ganadora)
        self._custom_res_widget = QtWidgets.QWidget()
        cr_row = QtWidgets.QHBoxLayout(self._custom_res_widget)
        cr_row.setContentsMargins(0, 0, 0, 0)
        self._convert_custom_w = _ArrowSpinBox()
        self._convert_custom_w.setRange(1, 16384)
        self._convert_custom_w.setValue(2048)
        self._convert_custom_w.setStyleSheet(_ArrowSpinBox._STYLE)
        self._convert_custom_w.setFixedWidth(88)
        self._convert_custom_h = _ArrowSpinBox()
        self._convert_custom_h.setRange(1, 16384)
        self._convert_custom_h.setValue(1152)
        self._convert_custom_h.setStyleSheet(_ArrowSpinBox._STYLE)
        self._convert_custom_h.setFixedWidth(88)
        x_lbl = QtWidgets.QLabel("×")
        x_lbl.setStyleSheet("color:%s;" % Color.TEXT)
        self._save_preset_btn = QtWidgets.QPushButton("Save preset")
        self._save_preset_btn.setStyleSheet(_BTN_SMALL)
        self._save_preset_btn.setFixedHeight(24)
        set_custom_tooltip(self._save_preset_btn, "Guardar esta resolución como preset")
        self._save_preset_btn.clicked.connect(self._on_save_preset_clicked)
        cr_row.addWidget(self._convert_custom_w)
        cr_row.addWidget(x_lbl)
        cr_row.addWidget(self._convert_custom_h)
        cr_row.addSpacing(8)
        cr_row.addWidget(self._save_preset_btn)
        cr_row.addStretch()
        self._custom_res_widget.hide()
        col_res.addWidget(self._custom_res_widget)
        self._convert_custom_w.valueChanged.connect(self._on_custom_w_changed)
        self._convert_custom_h.valueChanged.connect(self._on_custom_h_changed)

        # Preserve aspect ratio + Dimensión que manda (misma fila)
        keep_ar_row_widget = QtWidgets.QWidget()
        keep_ar_row = QtWidgets.QHBoxLayout(keep_ar_row_widget)
        keep_ar_row.setContentsMargins(0, 0, 0, 0)
        keep_ar_row.setSpacing(8)
        self._convert_keep_ar = QtWidgets.QCheckBox("Preserve aspect ratio")
        self._convert_keep_ar.setChecked(True)
        # Checkbox con texto: el del pack usa spacing 0 salvo esta propiedad.
        self._convert_keep_ar.setProperty("lgaLabeled", True)
        self._convert_keep_ar.stateChanged.connect(self._on_keep_ar_changed)
        keep_ar_row.addWidget(self._convert_keep_ar)

        self._match_dim_widget = QtWidgets.QWidget()
        md_row = QtWidgets.QHBoxLayout(self._match_dim_widget)
        md_row.setContentsMargins(0, 0, 0, 0)
        md_row.setSpacing(6)
        md_lbl = QtWidgets.QLabel("|  Dimensión que manda:")
        md_lbl.setStyleSheet("color:%s;" % Color.TEXT)
        md_row.addWidget(md_lbl)
        self._convert_match_dim = _ArrowComboBox()
        self._convert_match_dim.setStyleSheet(self._COMBO_STYLE)
        self._convert_match_dim.setView(QtWidgets.QListView())
        for opt in ("Match target width", "Match target height"):
            self._convert_match_dim.addItem(opt)
        self._convert_match_dim.setFixedWidth(180)
        self._convert_match_dim.currentIndexChanged.connect(self._on_match_dim_changed)
        md_row.addWidget(self._convert_match_dim)
        keep_ar_row.addWidget(self._match_dim_widget)
        keep_ar_row.addStretch()
        col_res.addWidget(keep_ar_row_widget)
        self._keep_ar_prev_state = self._convert_keep_ar.isChecked()

        # Desanamorfizar (PAR fuente inline, a la derecha del checkbox)
        deana_main_row = QtWidgets.QHBoxLayout()
        deana_main_row.setContentsMargins(0, 0, 0, 0)
        deana_main_row.setSpacing(8)
        self._convert_deana_chk = QtWidgets.QCheckBox("Desanamorfizar (Pixel Aspect Ratio)")
        self._convert_deana_chk.setChecked(False)
        # Checkbox con texto: el del pack usa spacing 0 salvo esta propiedad.
        self._convert_deana_chk.setProperty("lgaLabeled", True)
        self._convert_deana_chk.stateChanged.connect(self._on_deana_chk_changed)
        deana_main_row.addWidget(self._convert_deana_chk)
        self._deana_par_widget = QtWidgets.QWidget()
        deana_row = QtWidgets.QHBoxLayout(self._deana_par_widget)
        deana_row.setContentsMargins(0, 0, 0, 0)
        deana_row.setSpacing(6)
        deana_lbl = QtWidgets.QLabel("|  PAR fuente:")
        deana_lbl.setStyleSheet("color:%s;" % Color.TEXT)
        deana_row.addWidget(deana_lbl)
        self._convert_deana_par = _ArrowComboBox()
        self._convert_deana_par.setStyleSheet(self._COMBO_STYLE)
        self._convert_deana_par.setView(QtWidgets.QListView())
        for opt in ("1.3", "1.5", "1.8", "2.0"):
            self._convert_deana_par.addItem(opt)
        self._convert_deana_par.setFixedWidth(80)
        self._convert_deana_par.currentIndexChanged.connect(
            lambda *_: self._refresh_convert_destinos()
        )
        deana_row.addWidget(self._convert_deana_par)
        self._deana_par_widget.hide()
        deana_main_row.addWidget(self._deana_par_widget)
        deana_main_row.addStretch()
        col_res.addLayout(deana_main_row)

        # Dimensiones pares (opción recomendada para evitar incompatibilidades)
        self._convert_even_dims_chk = QtWidgets.QCheckBox("Forzar dimensiones pares (recomendado)")
        self._convert_even_dims_chk.setChecked(True)
        # Checkbox con texto: el del pack usa spacing 0 salvo esta propiedad.
        self._convert_even_dims_chk.setProperty("lgaLabeled", True)
        set_custom_tooltip(
            self._convert_even_dims_chk,
            "Si el resultado queda con ancho o alto impar, resta 1 px en esa dimensión."
        )
        self._convert_even_dims_chk.stateChanged.connect(
            lambda *_: self._refresh_convert_destinos()
        )
        col_res.addWidget(self._convert_even_dims_chk)

        flt_row = QtWidgets.QHBoxLayout()
        flt_lbl = QtWidgets.QLabel("Filtro resampling:")
        flt_lbl.setStyleSheet("color:%s;" % Color.TEXT)
        flt_row.addWidget(flt_lbl)
        self._convert_filter = _ArrowComboBox()
        self._convert_filter.setStyleSheet(self._COMBO_STYLE)
        self._convert_filter.setView(QtWidgets.QListView())
        for opt in ("lanczos3", "cubic", "box"):
            self._convert_filter.addItem(opt)
        self._convert_filter.setFixedWidth(150)
        flt_row.addWidget(self._convert_filter)
        flt_row.addStretch()
        col_res.addLayout(flt_row)

        col_res.addStretch()
        opts_row.addLayout(col_res, 1)

        layout.addLayout(opts_row)

        layout.addWidget(_separator())

        # Manejo de originales
        orig_lbl = _section_label("Manejo de originales")
        layout.addWidget(orig_lbl)

        # Aviso de test mode
        if Transcode_TEST_Mode:
            test_warn = QtWidgets.QLabel(
                "🧪  TEST MODE — el output va a {seq}/test_transcode/. "
                "Los originales no se mueven."
            )
            test_warn.setStyleSheet(
                "color:%s; font-style:italic; padding:4px 0px;" % Color.WARNING_TEXT
            )
            test_warn.setWordWrap(True)
            layout.addWidget(test_warn)

        self._delete_originals_chk = QtWidgets.QCheckBox("Borrar /Originals al terminar")
        self._delete_originals_chk.setChecked(False)
        self._delete_originals_chk.setEnabled(not Transcode_TEST_Mode)
        # Checkbox con texto: el del pack usa spacing 0 salvo esta propiedad.
        self._delete_originals_chk.setProperty("lgaLabeled", True)
        set_custom_tooltip(
            self._delete_originals_chk,
            "Los originales siempre se mueven a _input/Originals/<plate>/ antes del transcode.<br>"
            "Activa para borrarlos automáticamente al terminar."
        )
        layout.addWidget(self._delete_originals_chk)

        # Resumen (totales sin estimaciones)
        layout.addWidget(_separator())
        self._convert_summary_lbl = QtWidgets.QLabel("")
        self._convert_summary_lbl.setStyleSheet(
            "color:%s; padding:4px 0px; font-weight:bold;" % Color.TEXT_STRONG
        )
        layout.addWidget(self._convert_summary_lbl)

        layout.addStretch()

        # Log panel (3 líneas, expandible)
        layout.addWidget(_separator())
        log_row = QtWidgets.QHBoxLayout()
        self._convert_log = QtWidgets.QPlainTextEdit()
        self._convert_log.setReadOnly(True)
        self._convert_log.setMaximumHeight(60)
        # Bloque hundido de detalle tecnico: fondo SUNKEN y texto de metadatos.
        self._convert_log.setStyleSheet(
            "background:%s; border:1px solid %s; color:%s; padding:3px;"
            % (Color.SURFACE_SUNKEN, Color.BORDER, Color.TEXT_DIM)
        )
        log_row.addWidget(self._convert_log, 1)
        self._log_expand_btn = QtWidgets.QPushButton("▲")
        self._log_expand_btn.setFixedSize(24, 24)
        self._log_expand_btn.setStyleSheet(Style.BTN_ICON)
        set_custom_tooltip(self._log_expand_btn, "Expandir log")
        self._log_expand_btn.clicked.connect(self._toggle_convert_log)
        self._log_expanded = False
        log_row.addWidget(self._log_expand_btn, 0, QtCore.Qt.AlignBottom)
        layout.addLayout(log_row)

        # Botones
        btn_row = QtWidgets.QHBoxLayout()
        _oq_btn, _status_lbl = self._make_footer_pair()
        btn_row.addWidget(_oq_btn)
        btn_row.addSpacing(8)
        btn_row.addWidget(_status_lbl, 1)
        self._start_transcode_btn = QtWidgets.QPushButton("Start Transcode")
        self._start_transcode_btn.setStyleSheet(_BTN_PRIMARY)
        self._start_transcode_btn.setEnabled(False)
        set_custom_tooltip(self._start_transcode_btn, "Selecciona al menos un EXR")
        self._start_transcode_btn.clicked.connect(self._run_transcode)
        btn_row.addWidget(self._start_transcode_btn)
        layout.addSpacing(_BTN_ROW_TOP_SPACING)
        layout.addLayout(btn_row)

        # Aplicar settings guardados (después de que todos los widgets existen)
        self._load_settings_to_ui()

        # Conectar auto-guardado DESPUÉS de cargar (para no disparar saves innecesarios)
        for _w, _sig in [
            (self._convert_dwaa_chk,     "stateChanged"),
            (self._convert_channels,     "currentIndexChanged"),
            (self._convert_filter,       "currentIndexChanged"),
            (self._res_combo,            "currentIndexChanged"),
            (self._convert_custom_w,     "valueChanged"),
            (self._convert_custom_h,     "valueChanged"),
            (self._convert_keep_ar,      "stateChanged"),
            (self._convert_match_dim,    "currentIndexChanged"),
            (self._convert_deana_chk,    "stateChanged"),
            (self._convert_deana_par,    "currentIndexChanged"),
            (self._convert_even_dims_chk, "stateChanged"),
            (self._delete_originals_chk, "stateChanged"),
        ]:
            getattr(_w, _sig).connect(self._save_all_settings)

        return page

    # ══════════════════════════════════════════════════════════════
    #  TAB PREVIEW
    # ══════════════════════════════════════════════════════════════

    def _build_import_preview(self):
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)
        layout.setSpacing(8)

        # Tabla timeline
        # col 0: barra de color (10 px fijo)
        # col 1: track name   (130 px fijo)
        # col 2: Shot Anterior  — eje temporal del shot previo (stretch igual)
        # col 3: Shot Nuevo     — eje temporal del shot importado (stretch igual)
        # col 4: Shot Posterior — eje temporal del shot siguiente (stretch igual)
        self._import_table = QtWidgets.QTableWidget()
        self._import_table.setHorizontalHeader(
            _PreviewHeaderView(QtCore.Qt.Horizontal, self._import_table)
        )
        self._import_table.setColumnCount(5)
        self._import_table.setHorizontalHeaderLabels(
            ["", "Track", "Shot Anterior", "Shot Nuevo", "Shot Posterior"]
        )
        self._import_table.verticalHeader().setVisible(False)
        self._import_table.setSelectionMode(QtWidgets.QAbstractItemView.NoSelection)
        self._import_table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self._import_table.setFocusPolicy(QtCore.Qt.NoFocus)
        self._import_table.setShowGrid(False)
        self._import_table.setAlternatingRowColors(False)
        self._import_table.setStyleSheet(_TABLE_STYLE)
        self._import_table.setSizePolicy(
            QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Expanding
        )

        hdr = self._import_table.horizontalHeader()
        hdr.setMinimumSectionSize(1)
        hdr.setSectionResizeMode(0, QtWidgets.QHeaderView.Fixed)
        self._import_table.setColumnWidth(0, 5)
        hdr.setSectionResizeMode(1, QtWidgets.QHeaderView.Fixed)
        self._import_table.setColumnWidth(1, 130)
        hdr.setSectionResizeMode(2, QtWidgets.QHeaderView.Stretch)
        hdr.setSectionResizeMode(3, QtWidgets.QHeaderView.Stretch)
        hdr.setSectionResizeMode(4, QtWidgets.QHeaderView.Stretch)
        hdr.setSectionTextColor(3, _PREVIEW_NEW_SHOT_HEADER_COLOR)
        debug_print(
            "Single preview header: section=3 text='Shot Nuevo' color=%s"
            % _PREVIEW_NEW_SHOT_HEADER_COLOR
        )

        layout.addWidget(self._import_table, 1)

        self._import_handle_lbl = QtWidgets.QLabel("")
        self._import_handle_lbl.setTextFormat(QtCore.Qt.RichText)
        self._import_handle_lbl.setWordWrap(True)
        self._import_handle_lbl.setStyleSheet("padding:3px 6px; background: transparent;")
        self._import_handle_lbl.setVisible(False)
        layout.addWidget(self._import_handle_lbl)

        layout.addWidget(_separator())
        layout.addSpacing(_BTN_ROW_TOP_SPACING)

        # Fila de botones
        btn_row = QtWidgets.QHBoxLayout()
        _oq_btn, _status_lbl = self._make_footer_pair()
        btn_row.addWidget(_oq_btn)
        btn_row.addSpacing(8)
        btn_row.addWidget(_status_lbl, 1)

        self._preview_import_now_btn = QtWidgets.QPushButton("Import Now")
        self._preview_import_now_btn.setStyleSheet(_BTN_PRIMARY)
        set_custom_tooltip(self._preview_import_now_btn, "Importar al bin y colocar en el timeline")
        self._preview_import_now_btn.clicked.connect(self._do_import)
        btn_row.addWidget(self._preview_import_now_btn)

        btn_row.addSpacing(6)

        self._preview_import_v000_btn = QtWidgets.QPushButton("Import and Create V000")
        self._preview_import_v000_btn.setStyleSheet(_BTN_PRIMARY)
        set_custom_tooltip(
            self._preview_import_v000_btn,
            "Importar al timeline y abrir Create V000 al terminar"
        )
        self._preview_import_v000_btn.clicked.connect(self._do_import_and_v000)
        btn_row.addWidget(self._preview_import_v000_btn)

        layout.addLayout(btn_row)

        return page

    def _track_bar_color(self, track_type: str) -> str:
        """Devuelve el color de la barra izquierda según el tipo de track."""
        return {
            "plate":   _CLR_PLATES,
            "editref": _CLR_REFS,
            "comp":    _CLR_COMP,
            "roto":    _CLR_ROTO,
            "cleanup": _CLR_CLEANUP,
            "dmp":     _CLR_DMP,
            CG_TASK_NAME: _CLR_CG,
        }.get(track_type, "#555555")

    def _preview_track_label_color(self, track_name: str, greyed: bool = False):
        """Color compartido por nombres de track en Preview y columna Track."""
        track_type = classify_track_type(track_name)
        if track_type == "other":
            return "#888888" if not greyed else "#5f5f5f"
        color = mix_colors(
            self._track_bar_color(track_type), "#ffffff", 0.55
        )
        if greyed:
            color = mix_colors(color, "#272727", 0.55)
        return color

    def _item_section_color(self, row_data: dict) -> str:
        """Devuelve el color de barra correspondiente al ítem según su sección."""
        section = row_data.get("section", "")
        if section == "plates":
            return _CLR_PLATES
        if section == "refs":
            return _CLR_REFS
        if section == "publish":
            task = row_data.get("item", {}).get("task", "")
            return _TASK_ROW_COLORS.get(task, "#777777")
        return "#555555"

    @staticmethod
    def _fmt_duration(frame_count) -> str:
        """Formatea frame_count como '480f' o '' si es None/0."""
        try:
            fc = int(frame_count)
            return "%df" % fc if fc > 0 else ""
        except (TypeError, ValueError):
            return ""

    @staticmethod
    def _is_burnin_track(name: str) -> bool:
        """True si el nombre del track es 'burnin' (normalizado, sin importar mayúsculas)."""
        return name.strip().lower().replace(" ", "").replace("_", "") == "burnin"

    @staticmethod
    def _chip_color(clip_name: str, bar_color: str, track_type: str) -> str:
        """
        Devuelve el color del chip.

        Regla v000: si el clip pertenece a un track comp/roto/cleanup y su nombre
        contiene una versión v000, v00, v0000, etc., el color es #8a8a8a (gris oscuro).
        Esto indica que es una versión cero/base, aún no trabajada.
        """
        if track_type in ("comp", "roto", "cleanup", "dmp", CG_TASK_NAME):
            if re.search(r'[._]v0{2,}(?:\b|_|$)', clip_name, re.IGNORECASE):
                return "#8a8a8a"
        return bar_color

    @staticmethod
    def _preview_chip_palette(border_color: str):
        """Retorna (background, border, text) centralizado para un chip."""
        palettes = {
            _CLR_PLATES.lower(): (
                _PREVIEW_PLATE_BG_COLOR,
                _PREVIEW_PLATE_BORDER_COLOR,
                _PREVIEW_PLATE_TEXT_COLOR,
            ),
            _CLR_REFS.lower(): (
                _PREVIEW_EDITREF_BG_COLOR,
                _PREVIEW_EDITREF_BORDER_COLOR,
                _PREVIEW_EDITREF_TEXT_COLOR,
            ),
            _CLR_COMP.lower(): (
                _PREVIEW_COMP_BG_COLOR,
                _PREVIEW_COMP_BORDER_COLOR,
                _PREVIEW_COMP_TEXT_COLOR,
            ),
            _CLR_ROTO.lower(): (
                _PREVIEW_ROTO_BG_COLOR,
                _PREVIEW_ROTO_BORDER_COLOR,
                _PREVIEW_ROTO_TEXT_COLOR,
            ),
            _CLR_CLEANUP.lower(): (
                _PREVIEW_CLEANUP_BG_COLOR,
                _PREVIEW_CLEANUP_BORDER_COLOR,
                _PREVIEW_CLEANUP_TEXT_COLOR,
            ),
            _CLR_DMP.lower(): (
                _PREVIEW_DMP_BG_COLOR,
                _PREVIEW_DMP_BORDER_COLOR,
                _PREVIEW_DMP_TEXT_COLOR,
            ),
            _CLR_CG.lower(): (
                _PREVIEW_CG_BG_COLOR,
                _PREVIEW_CG_BORDER_COLOR,
                _PREVIEW_CG_TEXT_COLOR,
            ),
            "#555555": (
                _PREVIEW_OTHER_BG_COLOR,
                _PREVIEW_OTHER_BORDER_COLOR,
                _PREVIEW_OTHER_TEXT_COLOR,
            ),
            "#474747": (
                _PREVIEW_V000_BG_COLOR,
                _PREVIEW_V000_BORDER_COLOR,
                _PREVIEW_V000_TEXT_COLOR,
            ),
        }
        key = str(border_color or "#555555").lower()
        if key in palettes:
            return palettes[key]

        # Fallback para colores externos/custom: conserva el cálculo histórico.
        return (
            mix_colors(key, "#1a1a1a", 0.35),
            key,
            mix_colors(key, "#ffffff", 0.75),
        )

    def _build_burnin_row(self) -> QtWidgets.QWidget:
        """
        Widget que ocupa las 3 columnas del track BurnIn.

        Muestra 3 tiras horizontales delgadas (#c0c0c0) con mini-padding entre ellas,
        que en total suman la misma altura que una fila normal de clips.
        Representa gráficamente el burn-in gráfico que cubre todo el timeline.
        Sin tooltips ni interacción.
        """
        w  = QtWidgets.QWidget()
        lo = QtWidgets.QVBoxLayout(w)
        lo.setContentsMargins(4, 4, 4, 4)
        lo.setSpacing(3)
        w.setStyleSheet("background: transparent;")
        for _ in range(3):
            bar = QtWidgets.QWidget()
            bar.setStyleSheet(
                "background: %s; border-radius: 2px;" % _PREVIEW_BURNIN_COLOR
            )
            bar.setSizePolicy(
                QtWidgets.QSizePolicy.Expanding,
                QtWidgets.QSizePolicy.Expanding,
            )
            lo.addWidget(bar)
        return w

    def _make_chip_label(
        self,
        text: str,
        color: str = "#555555",
        task_border_color: str = None,
        is_new: bool = False,
        greyed: bool = False,
        duration_text: str = "",
        frames: int = 0,
        fps: float = 24.0,
        full_name: str = "",
    ) -> QtWidgets.QLabel:
        """
        Devuelve un QLabel estilizado como bloque de clip de timeline.

        - El texto del chip es SOLO el nombre (sin duración).
        - La duración y segundos se muestran en el tooltip.
        - El chip puede shrinkear por debajo de su sizeHint: el texto se cropea.
        - Los clips "new" (a importar) llevan texto en bold.
        - Si greyed=True, el chip usa la paleta fija de contexto (gris configurable).

        Args:
            text:          Nombre del clip (puede cropearse si el chip es muy angosto).
            color:         Color del track (hex).
            task_border_color: Color base de la task/track. En V000 se usa
                               como borde aunque fondo/texto sean V000.
            is_new:        True para clips a importar (bold), False para contexto.
            greyed:        True para forzar estilo gris de contexto (ignora color track).
            duration_text: Ignorado — se usa "frames" para el tooltip.
            frames:        Duración en frames (para tooltip).
            fps:           FPS del proyecto (para convertir a segundos en tooltip).
            full_name:     Nombre para el tooltip si text va abreviado. Un chip
                           abreviado comparte track y va con menos padding.
        """
        is_v000 = bool(re.search(
            r'[._]v0{2,}(?:\b|_|$)', str(text or ""), re.IGNORECASE
        ))
        # El contexto greyed tiene prioridad absoluta, incluso si el clip es
        # V000. La mezcla V000 + borde de task aplica solo a clips no-greyed.
        if greyed:
            bg = _PREVIEW_GREY_BG_COLOR
            border = _PREVIEW_GREY_BORDER_COLOR
            clr = _PREVIEW_GREY_TEXT_COLOR
            weight = "normal"
        elif is_v000:
            bg = _PREVIEW_V000_BG_COLOR
            border = task_border_color or color or _PREVIEW_V000_BORDER_COLOR
            clr = _PREVIEW_V000_TEXT_COLOR
            weight = "bold" if is_new else "normal"
        else:
            bg, border, clr = self._preview_chip_palette(color)
            weight = "bold" if is_new else "normal"

        lbl = QtWidgets.QLabel(text)
        lbl.setTextFormat(QtCore.Qt.PlainText)
        lbl.setStyleSheet(
            "background: %s; border: 1px solid %s; color: %s; "
            "font-weight: %s; padding: 4px %dpx; border-radius: 3px;"
            % (bg, border, clr, weight, 2 if full_name else 6)
        )
        # Permitir que el chip shrinkee por debajo de su sizeHint:
        # el texto se cropea naturalmente (Qt alinea a la izquierda y corta).
        lbl.setMinimumWidth(1)
        lbl.setSizePolicy(
            QtWidgets.QSizePolicy.Ignored,   # ignora sizeHint horizontal
            QtWidgets.QSizePolicy.Preferred,
        )
        # Tooltip con nombre completo, frames y segundos
        if frames > 0:
            set_custom_tooltip(lbl, "%s<sbr/>%df · %.2f s" % (
                tooltip_label(_rn_escape(full_name or text)), frames,
                frames / float(fps or 24.0)))
        return lbl

    def _build_clips_cell(self, clips, total_frames, bar_color,
                          track_type="other", is_new=False,
                          margins=(2, 2, 2, 2), border_color=None, shot_name=""):
        """
        Celda del preview: los clips de un track dentro de un shot, cada uno con
        ancho y posicion proporcionales a `total_frames`.

        clips: [(offset, frames, nombre)] en orden de timeline. A un chip angosto
        se le saca shot_name, para que se lea que plate es.
        """
        grouped = len(clips) > 1
        scale = 1000.0 / max(1, total_frames)
        widget = QtWidgets.QWidget()
        widget.setStyleSheet("background: transparent;")
        layout = QtWidgets.QHBoxLayout(widget)
        layout.setContentsMargins(*margins)
        layout.setSpacing(2 if grouped else 0)
        cursor = 0
        for offset, frames, name in clips:
            start = min(1000, int(offset * scale))
            if start > cursor:
                layout.addStretch(start - cursor)
                cursor = start
            end = min(1000, int((offset + frames) * scale))
            weight = max(1, end - cursor)
            short = name
            narrow = weight < 500
            if narrow and shot_name and name.startswith(shot_name):
                short = name[len(shot_name):].lstrip("_") or name
            layout.addWidget(self._make_chip_label(
                short, self._chip_color(name, bar_color, track_type),
                task_border_color=self._preview_chip_palette(border_color or bar_color)[1],
                is_new=is_new, greyed=not is_new,
                frames=frames, fps=self._fps,
                full_name=name if narrow else "",
            ), weight)
            cursor += weight
        if clips and cursor < 1000:
            layout.addStretch(1000 - cursor)
        return widget

    def _update_import_page(self):
        """Recopila ítems chequeados, llama a build_import_preview_data y puebla la tabla."""
        # 1. Recopilar ítems chequeados agrupados por track, igual que el import.
        self._refresh_track_combo_options()  # otra ventana pudo cambiar los tracks
        placed = self._split_checked_rows()[0]
        items_by_track: dict[str, list[dict]] = {}
        for row, track in placed:
            items_by_track.setdefault(track, []).append(self._table_rows[row]["item"])

        # ── Calcular handle automático por track editref ──────────────────────
        # master_dur = clip más largo de los tracks asignados, sin los extras.
        # Para cada track editref: handle = (master_dur - editref_dur) / 2
        # Si la diferencia es impar: handle_in = diff//2, handle_out = diff - handle_in
        all_items = [item for items in items_by_track.values() for item in items]
        master_dur = _master_frames(all_items)
        # Retime: un item a importar mas largo que el plate (un comp de un plano
        # realentado). El shot reserva ese largo (_shot_frames) y el EditRef se
        # centra sobre el; aca solo se guarda para avisarlo en el pie.
        plate_dur = _plate_frames(self.input_items)
        self._retime_info = None
        if master_dur > plate_dur > 0:
            longest = max(
                [it for it in all_items if not it.get("extra_plate")] or all_items,
                key=tracks_mod.timeline_frames,
            )
            self._retime_info = {
                "name": longest.get("name") or longest.get("version_name") or "?",
                "frames": master_dur,
                "plate_frames": plate_dur,
            }
            debug_print(
                "_update_import_page: retime → '%s' %df contra plate %df"
                % (self._retime_info["name"], master_dur, plate_dur)
            )
        self._handle_info = {}   # {track_key: {handle_in, handle_out, half_frame, ...}}
        for tkey, items in items_by_track.items():
            tname = self._track_name_from_key(tkey)
            if classify_track_type(tname) == "editref" and items:
                editref_dur = items[0].get("frame_count") or 0
                if master_dur > 0 and editref_dur > 0 and editref_dur < master_dur:
                    diff       = master_dur - editref_dur
                    handle_in  = diff // 2
                    handle_out = diff - handle_in
                    self._handle_info[tkey] = {
                        "handle_in":   handle_in,
                        "handle_out":  handle_out,
                        "half_frame":  (diff % 2 != 0),
                        "editref_dur": editref_dur,
                        "master_dur":  master_dur,
                    }
                    debug_print(
                        "_update_import_page: handle '%s' master=%d editref=%d "
                        "→ in=%d out=%d%s"
                        % (self._track_display_from_key(tkey), master_dur, editref_dur, handle_in, handle_out,
                           " (impar)" if diff % 2 != 0 else "")
                    )
        self._update_import_handle_label()

        # 2. Construir datos del preview
        data = build_import_preview_data(
            self.seq,
            self.shot_name,
            self.insert_frame,
            self.prev_shot_name,
            self.next_shot_name,
            items_by_track,
            new_track_names=_missing_track_names(self.seq, items_by_track),
        )

        # 3. Poblar la tabla
        self._populate_import_table(data, self.items_off_timeline())

        # Habilitar ambos botones de import solo si hay ítems asignados a tracks
        has_assigned = bool(items_by_track)
        _import_tip = (
            "Importar al bin y colocar en el timeline"
            if has_assigned else
            "No hay ítems con track asignado para importar"
        )
        _v000_tip = (
            "Importar al timeline y abrir Create V000 al terminar"
            if has_assigned else
            "No hay ítems con track asignado para importar"
        )
        if hasattr(self, "_preview_import_now_btn"):
            self._preview_import_now_btn.setEnabled(has_assigned)
            set_custom_tooltip(self._preview_import_now_btn, _import_tip)
        if hasattr(self, "_preview_import_v000_btn"):
            self._preview_import_v000_btn.setEnabled(has_assigned)
            set_custom_tooltip(self._preview_import_v000_btn, _v000_tip)

    def _populate_import_table(self, data: dict, off_timeline: list):
        """
        Puebla self._import_table con los datos del preview. Debajo de los tracks
        va una sección por cada grupo de off_timeline (ver items_off_timeline).

        Columnas: barra(0) · track name(1) · Shot Anterior(2) · Shot Nuevo(3) · Shot Posterior(4)

        Cada columna tiene su propio eje temporal (shot_dur) calculado globalmente:
          - Anterior: ventana temporal del shot previo (min tl_in → max tl_out de todos los before clips)
          - Nuevo:    max frame_count de todos los clips nuevos
          - Posterior: ventana temporal del shot siguiente (min tl_in → max tl_out de todos los after clips)

        Dentro de cada columna el clip más largo = 100 %.
        Clips más cortos o desplazados se posicionan con offset y ancho proporcionales.
        """
        table = self._import_table
        table.clearContents()

        tracks = data.get("tracks", [])

        # ── Métricas globales de cada shot ────────────────────────────────────
        # Shot Anterior
        all_before = [clip for tdata in tracks for clip in tdata["before_clips"]]
        if all_before:
            before_shot_start = min(c["tl_in"] for c in all_before)
            before_shot_end   = max(c["tl_out"] for c in all_before)
            before_shot_dur   = max(before_shot_end - before_shot_start + 1, 1)
        else:
            before_shot_start = 0
            before_shot_dur   = 1

        # Shot Nuevo
        master = _master_frames([it for tdata in tracks for it in tdata["new_items"]])
        new_clips = {}
        for tdata in tracks:
            items = tdata["new_items"]
            offsets = _timeline_offsets(tdata["track_name"], items, master)
            new_clips[tdata["track_key"]] = [
                (offset, tracks_mod.timeline_frames(it),
                 it.get("name") or it.get("version_name") or "")
                for offset, it in zip(offsets, items)
            ]
        new_shot_dur = max(1, _placed_span(
            [(tdata["track_name"], tdata["new_items"]) for tdata in tracks], master))

        # Shot Posterior
        all_after = [clip for tdata in tracks for clip in tdata["after_clips"]]
        if all_after:
            after_shot_start = min(c["tl_in"] for c in all_after)
            after_shot_end   = max(c["tl_out"] for c in all_after)
            after_shot_dur   = max(after_shot_end - after_shot_start + 1, 1)
        else:
            after_shot_start = 0
            after_shot_dur   = 1

        debug_print(
            "[populate_import_table] tracks=%d off_timeline=%s "
            "before_shot_dur=%d new_shot_dur=%d after_shot_dur=%d"
            % (len(tracks), [(title, len(items)) for title, items in off_timeline],
               before_shot_dur, new_shot_dur, after_shot_dur)
        )

        # ── Filas ─────────────────────────────────────────────────────────────
        table.setRowCount(
            len(tracks) + sum(1 + len(items) for _title, items in off_timeline))
        row_h = 36

        row_i = 0
        for tdata in tracks:
            tkey      = tdata.get("track_key") or tdata.get("track_name")
            tname     = tdata["track_name"]
            tlabel    = tdata.get("track_label") or tname
            ttype     = tdata["track_type"]
            before    = tdata["before_clips"]
            new_items = tdata["new_items"]
            after     = tdata["after_clips"]
            bar_color = self._track_bar_color(ttype)

            debug_print(
                "[populate_import_table] row=%d track='%s' "
                "before=%d new=%d after=%d"
                % (row_i, tlabel, len(before), len(new_items), len(after))
            )

            # Col 0: barra de color
            bar = QtWidgets.QTableWidgetItem()
            bar.setBackground(QtGui.QColor(bar_color))
            bar.setFlags(QtCore.Qt.NoItemFlags)
            table.setItem(row_i, 0, bar)

            # Col 1: track name
            name_lbl = QtWidgets.QLabel("  " + tlabel)
            name_lbl.setAlignment(QtCore.Qt.AlignVCenter | QtCore.Qt.AlignLeft)
            name_lbl.setStyleSheet(
                "color: %s; font-size: 11px; padding: 0px 4px; background: transparent;"
                % (_NEW_TRACK_COLOR if tdata["is_new"]
                   else self._preview_track_label_color(tname))
            )
            table.setCellWidget(row_i, 1, name_lbl)

            # ── BurnIn: representación gráfica especial ────────────────────
            if self._is_burnin_track(tname):
                table.setSpan(row_i, 2, 1, 3)
                table.setCellWidget(row_i, 2, self._build_burnin_row())
                table.setRowHeight(row_i, row_h)
                row_i += 1
                continue

            # Cols 2, 3 y 4: Shot Anterior, Shot Nuevo y Shot Posterior
            for col, clips, total, margins, shot in (
                (2, [(c["tl_in"] - before_shot_start, c["duration"], c["name"])
                     for c in before], before_shot_dur, (2, 2, 0, 2),
                 self.prev_shot_name),
                (3, new_clips[tkey], new_shot_dur, (0, 2, 0, 2), self.shot_name),
                (4, [(c["tl_in"] - after_shot_start, c["duration"], c["name"])
                     for c in after], after_shot_dur, (0, 2, 2, 2),
                 self.next_shot_name),
            ):
                table.setCellWidget(row_i, col, self._build_clips_cell(
                    clips, total, bar_color, track_type=ttype,
                    is_new=(col == 3), margins=margins, shot_name=shot,
                ))

            table.setRowHeight(row_i, row_h)
            row_i += 1

        # ── Lo que no va al timeline: Bin only y sin track ────────────────────
        for title, items in off_timeline:
            # Encabezado de sección — span cols 1-4 completo
            bar_item = QtWidgets.QTableWidgetItem()
            bar_item.setBackground(QtGui.QColor("#555555"))
            bar_item.setFlags(QtCore.Qt.NoItemFlags)
            table.setItem(row_i, 0, bar_item)

            table.setSpan(row_i, 1, 1, 4)
            hdr_lbl = QtWidgets.QLabel("  " + title)
            hdr_lbl.setStyleSheet(
                "color: #888888; font-weight: bold; font-size: 11px; "
                "padding: 3px 8px; background: #313131; letter-spacing: 1px;"
            )
            table.setCellWidget(row_i, 1, hdr_lbl)
            table.setRowHeight(row_i, 24)
            row_i += 1

            # Cada ítem: chip proporcional en columna "Shot Nuevo" (col 3)
            # Cols 2 y 4 permanecen vacías (sin span).
            for item in items:
                icolor  = item.get("_color", "#555555")
                iname   = item.get("name") or item.get("version_name") or "—"
                dur_v   = tracks_mod.timeline_frames(item)

                bar2 = QtWidgets.QTableWidgetItem()
                bar2.setBackground(QtGui.QColor(icolor))
                bar2.setFlags(QtCore.Qt.NoItemFlags)
                table.setItem(row_i, 0, bar2)

                # Cols 1, 2 y 4: vacías (fondo transparente)
                for empty_col in (1, 2, 4):
                    empty_w = QtWidgets.QWidget()
                    empty_w.setStyleSheet("background: transparent;")
                    table.setCellWidget(row_i, empty_col, empty_w)

                # Col 3: chip en Shot Nuevo — proporcional a new_shot_dur
                K       = 1000
                chip_K  = max(1, int(min(1.0, dur_v / new_shot_dur) * K)) if dur_v > 0 else K
                trail_K = max(0, K - chip_K)

                chip_container = QtWidgets.QWidget()
                chip_layout    = QtWidgets.QHBoxLayout(chip_container)
                chip_layout.setContentsMargins(0, 2, 0, 2)
                chip_layout.setSpacing(0)
                chip_container.setStyleSheet("background: transparent;")

                lbl = self._make_chip_label(
                    iname, color=icolor,
                    task_border_color=self._preview_chip_palette(icolor)[1],
                    is_new=False,
                    frames=dur_v, fps=self._fps,
                )
                chip_layout.addWidget(lbl, chip_K)
                if trail_K > 0:
                    chip_layout.addStretch(trail_K)

                table.setCellWidget(row_i, 3, chip_container)
                table.setRowHeight(row_i, row_h)
                row_i += 1

        # Las celdas se arman despues de abrir la ventana: sin esto salen con la
        # fuente del host.
        apply_ui_font(table)

    # ── Importación real ─────────────────────────────────────────

    def _item_hiero_color(self, row_data: dict) -> str:
        """
        Devuelve el color hex para el BinItem/TrackItem en Hiero.

        Misma lógica que _chip_color en el preview:
        - Plates  → _CLR_PLATES
        - Refs    → _CLR_REFS
        - Publish → color de tarea; gris oscuro (#474747) si es v000
        """
        bar_color = self._item_section_color(row_data)
        section = row_data.get("section", "")
        if section == "publish":
            task = row_data.get("item", {}).get("task", "")
            clip_name = (row_data.get("item", {}).get("name", "")
                         or row_data.get("item", {}).get("version_name", ""))
            track_type = task if task in ("comp", "roto", "cleanup", CG_TASK_NAME) else "other"
            return self._chip_color(clip_name, bar_color, track_type)
        return bar_color

    def _do_import(self):
        """
        Ejecuta la importación de los ítems chequeados al bin y al timeline.

        Flujo:
          1. Recolectar ítems marcados con track asignado (junto con su color).
          2. Abrir bloque de undo (with project.beginUndo).
          3. Hacer espacio: empujar clips cuyo tl_out >= insert_frame.
          4. Importar al bin, colorear BinItem y colocar en el timeline.
          5. Post-import: seleccionar los nuevos clips en el Timeline Editor.
        """
        if not timeline_mod.ensure_sequence_open(self.seq):
            show_warning(self, "Import Shot", _SEQUENCE_GONE_TEXT)
            return
        self._refresh_track_combo_options()  # otra ventana pudo cambiar los tracks

        # ── Recolección de ítems ──────────────────────────────────────────────
        # items_by_track: {track_key: [(item_dict, hex_color), ...]}
        items_by_track = {}
        for row, track in self._split_checked_rows()[0]:
            row_data = self._table_rows[row]
            items_by_track.setdefault(track, []).append(
                (row_data["item"], self._item_hiero_color(row_data)))

        if not items_by_track:
            show_warning(self, "Import Shot", "None of the checked items has a track.")
            return
        if not _confirm_skipped(self, "Import Shot", self.skipped_lines()):
            return

        # ── Obtener proyecto desde la secuencia (no projects()[0]) ──────────────
        # Con múltiples proyectos abiertos, projects()[0] puede ser el proyecto
        # equivocado. El beginUndo debe abrirse en el que contiene self.seq.
        project = None
        try:
            project = self.seq.project()
        except Exception:
            pass

        errors = []
        placed = 0
        placed_items = []  # TrackItems colocados exitosamente
        _view_tc_in  = None  # tc_in calculado dentro del undo → leído en PASO 5
        _view_tc_out = None

        def _run_import():
            nonlocal placed, _view_tc_in, _view_tc_out

            # ── Recalcular posición justo antes del import ────────────────────
            # Cuando varias ventanas están abiertas simultáneamente, el timeline
            # puede haber cambiado desde que se calculó insert_frame al abrir
            # esta ventana. Recalcular aquí garantiza la posición correcta.
            # El largo sale de lo que se importa, no solo del plate: un comp
            # retimeado es mas largo que su plate (ver _shot_frames).
            _items_to_import = [
                item for entries in items_by_track.values() for item, _c in entries
            ]
            _shot_dur = _shot_frames(self.input_items, _items_to_import)
            _plate_dur = _plate_frames(self.input_items)
            if _shot_dur > _plate_dur > 0:
                debug_print(
                    "_do_import: un item a importar dura %df y el plate %df"
                    " (retime) → el shot reserva %df"
                    % (_shot_dur, _plate_dur, _shot_dur),
                    level="warning",
                )
            if _shot_dur == 0:
                _shot_dur = max(
                    (it["frame_count"] for it in self.input_items
                     if it["kind"] == "exr_seq"),
                    default=100,
                )
            _new_insert, _new_push, _new_prev, _new_next = _find_insert_frame(
                self.seq, self.shot_name, _shot_dur
            )
            if _new_insert != self.insert_frame or _new_push != self.frames_to_push:
                debug_print(
                    "_do_import: posición recalculada → insert_frame %d→%d,"
                    " frames_to_push %d→%d"
                    % (self.insert_frame, _new_insert,
                       self.frames_to_push, _new_push)
                )
            self.insert_frame   = _new_insert
            self.frames_to_push = _new_push

            # ── PASO 0: Crear los tracks sugeridos que todavía no existen ─────
            key_map = _create_missing_tracks(self.seq, items_by_track, errors)

            # ── PASO 1: Hacer espacio ─────────────────────────────────────────
            # El nuevo shot va en insert_frame, que ya sale del rango completo
            # de los shots vecinos (_find_insert_frame). El min(tl_in) de los
            # clips empujados solo se loguea: si un clip del shot anterior
            # cruzaba el punto de insercion, ese minimo caia en el inicio del
            # shot anterior y el nuevo shot quedaba encima de el.
            effective_insert_frame = self.insert_frame

            if self.frames_to_push > 0:
                debug_print(
                    "_do_import → PASO 1: push tl_out>=%d por %d frames"
                    % (self.insert_frame, self.frames_to_push)
                )
                moved, pushed_min_in = timeline_mod.push_clips_right(
                    self.seq, self.insert_frame, self.frames_to_push,
                    keep_names=_shot_names_before(self.seq, self.shot_name),
                )
                debug_print("_do_import: %d clips movidos %d frames"
                            " | min tl_in empujado=%d | insert_frame=%d"
                            % (moved, self.frames_to_push, pushed_min_in,
                               effective_insert_frame))
                if pushed_min_in != effective_insert_frame:
                    debug_print(
                        "_do_import: el clip empujado mas temprano empezaba en %d,"
                        " no en insert_frame=%d; el shot se coloca en insert_frame"
                        % (pushed_min_in, effective_insert_frame),
                        level="warning",
                    )
            else:
                debug_print(
                    "_do_import: frames_to_push=0, sin necesidad de hacer espacio"
                    " | effective_insert_frame=%d" % effective_insert_frame)

            # ── PASO 2: Import al bin + colorear + colocación en timeline ─────
            debug_print("_do_import → PASO 2: import al bin y colocación en timeline")

            target_bin = bin_mod.find_or_create_shot_bin(self.seq, self.shot_name)
            _import_bin_only(self.bin_only_items(), target_bin, errors)

            master = _master_frames(_items_to_import)
            for old_key, entries in items_by_track.items():
                track_key = key_map.get(old_key, old_key)
                track_name = self._track_name_from_key(track_key)
                track_label = self._track_display_from_key(track_key)
                offsets = _timeline_offsets(
                    track_name, [item for item, _c in entries], master)
                for offset, (item, clip_color) in zip(offsets, entries):
                    clip_name   = item.get("name", "") or item.get("version_name", "?")
                    frame_count = tracks_mod.timeline_frames(item)

                    clip, err = bin_mod.import_item_to_bin(item, target_bin)
                    if err:
                        errors.append("Bin: %s — %s" % (clip_name, err))
                        debug_print("_do_import: error bin '%s' → %s"
                                    % (clip_name, err), level="warning")
                        continue

                    # Colorear BinItem con el mismo color del chip del preview
                    try:
                        bin_item = clip.binItem()
                        if bin_item is not None:
                            bin_item.setColor(QtGui.QColor(clip_color))
                            debug_print("_do_import: color BinItem '%s' → %s"
                                        % (clip_name, clip_color))
                    except Exception as exc:
                        debug_print("_do_import: color BinItem fallo (no critico) → %s"
                                    % exc, level="warning")

                    # Preferir frame_count del item; fallback: duration que detectó Hiero
                    if frame_count == 0 and clip is not None:
                        try:
                            frame_count = tracks_mod.timeline_frames(
                                item, clip.mediaSource().duration())
                            debug_print("_do_import: frame_count desde Hiero = %d"
                                        % frame_count)
                        except Exception:
                            pass

                    # EditRef centrado sobre el master; plates cortos en fila.
                    clip_tl_in = effective_insert_frame + offset

                    slate_frames = int(item.get("slate_frames") or 0)
                    debug_print("_do_import: colocando '%s' en track '%s' tl=%d dur=%d%s"
                                % (clip_name, track_label, clip_tl_in, frame_count,
                                   (" (sin %d frame(s) de slate)" % slate_frames)
                                   if slate_frames else ""))

                    ti, err2 = timeline_mod.place_clip_in_timeline(
                        self.seq, clip, track_key,
                        clip_tl_in, frame_count, self.shot_name,
                        source_in=slate_frames,
                    )
                    if err2:
                        errors.append("Timeline: %s — %s" % (clip_name, err2))
                        debug_print("_do_import: error timeline '%s' → %s"
                                    % (clip_name, err2), level="warning")
                    else:
                        if _is_v000_item(item):
                            ti.setEnabled(False)
                            debug_print("_do_import: V000 deshabilitado en timeline — '%s'"
                                        % clip_name)
                        placed += 1
                        placed_items.append(ti)
                        debug_print("_do_import: OK — '%s' en track '%s' tl=%d-%d"
                                    % (clip_name, track_label,
                                       clip_tl_in,
                                       clip_tl_in + frame_count - 1))

            # ── PASO 3: Estirar BurnIn hasta el final del timeline ────────────
            if placed > 0:
                debug_print("_do_import → PASO 3: stretch BurnIn")
                timeline_mod.stretch_burnin(self.seq)

            # ── PASO 4: In/Out del timeline al rango del shot ─────────────────
            # Dentro del bloque de undo para que Ctrl+Z revierta también este
            # cambio junto con el import.
            if placed_items:
                valid_items = [ti for ti in placed_items
                               if ti.parentTrack() is not None]
                if valid_items:
                    try:
                        tc_in  = min(int(ti.timelineIn())  for ti in valid_items)
                        tc_out = max(int(ti.timelineOut()) for ti in valid_items)
                        self.seq.setInTime(tc_in)
                        self.seq.setOutTime(tc_out)
                        _view_tc_in  = tc_in
                        _view_tc_out = tc_out
                        debug_print("_do_import PASO 4: in=%d out=%d" % (tc_in, tc_out))
                    except Exception as exc:
                        debug_print("_do_import PASO 4: error → %s" % exc,
                                    level="warning")

        # ── Ejecutar todo dentro de un único bloque de undo ───────────────────
        if project:
            debug_print("_do_import: beginUndo abierto")
            with project.beginUndo("Import Shot: %s" % self.shot_name):
                _run_import()
            debug_print("_do_import: endUndo cerrado")
        else:
            _run_import()

        # ── PASO 5: Playhead al TC IN + zoom (operaciones de UI pura) ────────
        # Fuera del bloque de undo: no tienen semántica de modelo, no se revierten.
        # El In/Out ya fue establecido en PASO 4 dentro del undo.
        # El QTimer interno dispara el zoom después de que self.accept() cierre
        # el diálogo y la ventana del timeline recupere el foco.
        if _view_tc_in is not None and _view_tc_out is not None:
            try:
                debug_print(
                    "_do_import PASO 5: set_viewer_to_shot tc_in=%d tc_out=%d"
                    % (_view_tc_in, _view_tc_out)
                )
                timeline_mod.set_viewer_to_shot(self.seq, _view_tc_in, _view_tc_out)
            except Exception as exc:
                debug_print("_do_import PASO 5: error → %s" % exc, level="warning")

        if errors:
            show_warning(
                self,
                "Import — errores parciales",
                "Se completó con %d ítem(s) colocados.\n\nErrores:\n%s"
                % (placed, "\n".join(errors)),
            )
        else:
            debug_print("_do_import: %d ítems importados correctamente" % placed)

        self.accept()

        # ── Lanzar Create V000 si fue pedido ──────────────────────────────────
        # Se ejecuta con QTimer(0) para que el diálogo esté completamente cerrado
        # antes de que CreateV000 abra su propia ventana.
        if getattr(self, "_pending_create_v000", False):
            debug_print("_do_import: lanzando CreateV000 post-import")
            shot_target = {
                "sequence": self.seq,
                "shot_root_path": self.shot_root,
                "shot_code": self.shot_name,
            }
            if _view_tc_in is not None and _view_tc_out is not None:
                shot_target["timeline_in"] = int(_view_tc_in)
                shot_target["timeline_out"] = int(_view_tc_out)
            QtCore.QTimer.singleShot(
                0,
                lambda payload=[shot_target]: _launch_create_v000(payload),
            )

    def _do_import_and_v000(self):
        """Marca que CreateV000 debe lanzarse al terminar y ejecuta el import normal."""
        self._pending_create_v000 = True
        self._do_import()
        # Si el import se corto, el proximo Import Now no tiene que lanzarlo.
        self._pending_create_v000 = False

    def _on_res_preset_changed(self, idx):
        preset = self._res_presets[idx][1] if 0 <= idx < len(self._res_presets) else None
        self._custom_res_widget.setVisible(preset == "custom")
        self._save_preset_btn.setVisible(preset == "custom")
        if preset == "custom" and self._convert_keep_ar.isChecked():
            self._sync_custom_res_to_source_ar()
        self._update_match_dim_visibility()
        self._refresh_convert_destinos()

    def _on_keep_ar_changed(self, _state=None):
        now_enabled = self._convert_keep_ar.isChecked()
        was_enabled = getattr(self, "_keep_ar_prev_state", now_enabled)
        if now_enabled and not was_enabled:
            # Si veníamos de custom libre (W/H arbitrarios), al activar preserve
            # normalizamos usando "Dimensión que manda".
            self._sync_custom_res_to_source_ar()
        self._keep_ar_prev_state = now_enabled
        self._update_match_dim_visibility()
        self._refresh_convert_destinos()

    def _update_match_dim_visibility(self):
        """Muestra 'Dimensión que manda' cuando Preserve aspect ratio está activo."""
        self._match_dim_widget.setVisible(self._convert_keep_ar.isChecked())

    def _get_representative_res(self):
        """Devuelve (src_w, src_h) del primer EXR disponible, o (None, None)."""
        if hasattr(self, "_convert_rows"):
            for it in self._convert_rows:
                if it.get("kind") != "mov" and it.get("width") and it.get("height"):
                    return it["width"], it["height"]
        return None, None

    def _is_custom_res_selected(self):
        idx = self._res_combo.currentIndex()
        return (
            0 <= idx < len(self._res_presets)
            and self._res_presets[idx][1] == "custom"
        )

    def _match_target_is_width(self):
        return self._convert_match_dim.currentIndex() == 0

    def _sync_custom_res_to_source_ar(self):
        """En preset Custom + Preserve AR, ajusta la dimensión derivada según match_dim."""
        if not self._is_custom_res_selected() or not self._convert_keep_ar.isChecked():
            return
        src_w, src_h = self._get_representative_res()
        if not (src_w and src_h):
            return

        self._custom_ar_updating = True
        try:
            if self._match_target_is_width():
                tw = self._convert_custom_w.value()
                new_h = max(1, int(round(tw * src_h / float(src_w))))
                self._convert_custom_h.setValue(new_h)
            else:
                th = self._convert_custom_h.value()
                new_w = max(1, int(round(th * src_w / float(src_h))))
                self._convert_custom_w.setValue(new_w)
        finally:
            self._custom_ar_updating = False

    def _on_custom_w_changed(self):
        """Sincroniza resolución Custom con AR cuando Preserve está activo."""
        if self._custom_ar_updating:
            return
        if self._is_custom_res_selected() and self._convert_keep_ar.isChecked():
            self._sync_custom_res_to_source_ar()
        self._refresh_convert_destinos()

    def _on_custom_h_changed(self):
        """Sincroniza resolución Custom con AR cuando Preserve está activo."""
        if self._custom_ar_updating:
            return
        if self._is_custom_res_selected() and self._convert_keep_ar.isChecked():
            self._sync_custom_res_to_source_ar()
        self._refresh_convert_destinos()

    def _on_match_dim_changed(self, *_):
        if self._convert_keep_ar.isChecked():
            self._sync_custom_res_to_source_ar()
        self._refresh_convert_destinos()

    def _current_target_res(self, src_w, src_h):
        """Devuelve (tw, th) destino segun preset y opciones de aspect ratio.

        - Original:  devuelve dimensiones del origen (sin cambio).
        - Preset fijo: si PAR activo, ajusta la dimensión secundaria.
        - Custom:    si PAR activo, "Dimensión que manda" define qué eje
                     se respeta y el otro se recalcula por ítem según AR source;
                     si PAR desactivado, usa los spinboxes tal cual.
        """
        idx = self._res_combo.currentIndex()
        preset = self._res_presets[idx][1] if 0 <= idx < len(self._res_presets) else None
        if preset is None:
            return src_w, src_h          # Original
        if preset == "timeline":
            tw = self._tl_w or src_w
            th = self._tl_h or src_h
            if self._convert_keep_ar.isChecked() and src_w and src_h:
                match_width = self._convert_match_dim.currentText().startswith("Match target width")
                if match_width:
                    th = int(round(tw * src_h / float(src_w)))
                else:
                    tw = int(round(th * src_w / float(src_h)))
            return tw, th
        if preset == "custom":
            if self._convert_keep_ar.isChecked() and src_w and src_h:
                if self._match_target_is_width():
                    tw = self._convert_custom_w.value()
                    th = int(round(tw * src_h / float(src_w)))
                else:
                    th = self._convert_custom_h.value()
                    tw = int(round(th * src_w / float(src_h)))
                return tw, th
            return self._convert_custom_w.value(), self._convert_custom_h.value()
        # preset fijo (w, h)
        tw, th = preset
        if self._convert_keep_ar.isChecked() and src_w and src_h:
            match_width = self._convert_match_dim.currentText().startswith("Match target width")
            if match_width:
                th = int(round(tw * src_h / float(src_w)))
            else:
                tw = int(round(th * src_w / float(src_h)))
        return tw, th

    def _update_res_combo_labels(self):
        """Actualiza los items del combo con la resolución final real y AR."""
        src_w, src_h = self._get_representative_res()
        for i, (label, preset) in enumerate(self._res_presets):
            if preset is None:
                # "Original": mostrar AR del source si está disponible
                if src_w and src_h:
                    ar = _ar_str(src_w, src_h)
                    self._res_combo.setItemText(
                        i, ("%s  [%s]" % (label, ar)) if ar else label)
                else:
                    self._res_combo.setItemText(i, label)
                continue
            if preset == "custom":
                self._res_combo.setItemText(i, label)
                continue
            if preset == "timeline":
                tl_w = self._tl_w or src_w
                tl_h = self._tl_h or src_h
                if tl_w and tl_h:
                    base_ar = _ar_str(tl_w, tl_h)
                    base_res = "Timeline  %d×%d" % (tl_w, tl_h)
                    base = ("%s  [%s]" % (base_res, base_ar)) if base_ar else base_res
                    if src_w and src_h:
                        tw, th = tl_w, tl_h
                        if self._convert_keep_ar.isChecked():
                            match_width = self._convert_match_dim.currentText().startswith("Match target width")
                            if match_width:
                                th = int(round(tw * src_h / float(src_w)))
                            else:
                                tw = int(round(th * src_w / float(src_h)))
                        tw, th = self._apply_deana_if_active(tw, th)
                        tw, th = self._apply_even_dims_if_active(tw, th)
                        comp_ar = _ar_str(tw, th)
                        ar_part = ("  [%s]" % comp_ar) if comp_ar else ""
                        self._res_combo.setItemText(
                            i, "%s  ➜  %d×%d%s" % (base, tw, th, ar_part))
                    else:
                        self._res_combo.setItemText(i, base)
                else:
                    self._res_combo.setItemText(i, "Timeline")
                continue
            tw, th = preset
            preset_ar = _ar_str(tw, th)
            if not src_w or not src_h:
                base = ("%s  [%s]" % (label, preset_ar)) if preset_ar else label
                self._res_combo.setItemText(i, base)
                continue
            # Con source: calculamos resolución real según PAR y match_dim
            if self._convert_keep_ar.isChecked():
                match_width = self._convert_match_dim.currentText().startswith("Match target width")
                if match_width:
                    th = int(round(tw * src_h / float(src_w)))
                else:
                    tw = int(round(th * src_w / float(src_h)))
            tw, th = self._apply_deana_if_active(tw, th)
            tw, th = self._apply_even_dims_if_active(tw, th)
            computed_ar = _ar_str(tw, th)
            base = ("%s  [%s]" % (label, preset_ar)) if preset_ar else label
            ar_part = ("  [%s]" % computed_ar) if computed_ar else ""
            self._res_combo.setItemText(
                i, "%s  ➜  %d×%d%s" % (base, tw, th, ar_part))

    def _on_dwaa_chk_changed(self, state):
        """Actualiza destinos cuando cambia el uso de compresion DWAA."""
        self._convert_dwaa_level_lbl.setVisible(state == QtCore.Qt.Checked)
        self._refresh_convert_destinos()

    def _on_deana_chk_changed(self, state):
        """Muestra u oculta el selector de PAR de desanamorfizado."""
        self._deana_par_widget.setVisible(state == QtCore.Qt.Checked)
        self._refresh_convert_destinos()

    # ── Presets helpers ────────────────────────────────────────────────────────

    _N_HEAD = 2   # entradas hardcoded al inicio: Original + Timeline
    _N_TAIL = 1   # entradas hardcoded al final:  Custom...

    def _build_full_presets(self):
        """Construye la lista completa de presets (head hardcoded + INI + tail hardcoded)."""
        tl_lbl = "Timeline"
        if self._tl_w and self._tl_h:
            ar = _ar_str(self._tl_w, self._tl_h)
            res_part = "%d\u00d7%d" % (self._tl_w, self._tl_h)
            tl_lbl = ("Timeline  %s  [%s]" % (res_part, ar)) if ar else ("Timeline  %s" % res_part)
        head = [
            ("Original", None),
            (tl_lbl, "timeline"),
        ]
        mid  = [settings_mod.preset_to_tuple(p) for p in self._res_presets_raw]
        tail = [("Custom...", "custom")]
        return head + mid + tail

    # ── Settings persistentes ──────────────────────────────────────────────────

    def _load_settings_to_ui(self):
        """Aplica los settings cargados desde el INI a los widgets."""
        s   = self._imp_settings
        cod = s.get("codec", {})
        res = s.get("res", {})
        org = s.get("originals", {})

        # Codec
        self._convert_dwaa_chk.setChecked(cod.get("dwaa", "true").lower() == "true")
        ch_val = cod.get("channels", "all")
        self._convert_channels.setCurrentIndex(1 if ch_val == "rgb" else 0)
        flt_idx = self._convert_filter.findText(cod.get("filter", "lanczos3"))
        self._convert_filter.setCurrentIndex(max(0, flt_idx))

        # Resolution
        try:
            pi = int(res.get("preset_index", "0"))
            pi = max(0, min(pi, self._res_combo.count() - 1))
            self._res_combo.setCurrentIndex(pi)
        except ValueError:
            pass
        try:
            self._convert_custom_w.setValue(int(res.get("custom_w", "2048")))
        except ValueError:
            pass
        try:
            self._convert_custom_h.setValue(int(res.get("custom_h", "1152")))
        except ValueError:
            pass
        self._convert_keep_ar.setChecked(res.get("keep_ar", "true").lower() == "true")
        try:
            md_idx = int(res.get("match_dim", "0"))
            self._convert_match_dim.setCurrentIndex(max(0, min(md_idx, 1)))
        except ValueError:
            pass
        self._convert_deana_chk.setChecked(res.get("deana", "false").lower() == "true")
        dp_idx = self._convert_deana_par.findText(res.get("deana_par", "2.0"))
        self._convert_deana_par.setCurrentIndex(max(0, dp_idx))
        self._convert_even_dims_chk.setChecked(
            res.get("even_dims", "true").lower() == "true"
        )

        # Originals (solo si no estamos en test mode)
        if not Transcode_TEST_Mode:
            self._delete_originals_chk.setChecked(org.get("delete", "false").lower() == "true")

    def _save_all_settings(self, *_):
        """Guarda todos los settings al INI."""
        settings_mod.save_all_settings({
            "codec": {
                "dwaa":       str(self._convert_dwaa_chk.isChecked()).lower(),
                "channels":   ("rgb" if self._convert_channels.currentText() == "Reducir a RGB"
                               else "all"),
                "filter":     self._convert_filter.currentText(),
            },
            "res": {
                "preset_index": str(self._res_combo.currentIndex()),
                "custom_w":     str(self._convert_custom_w.value()),
                "custom_h":     str(self._convert_custom_h.value()),
                "keep_ar":      str(self._convert_keep_ar.isChecked()).lower(),
                "match_dim":    str(self._convert_match_dim.currentIndex()),
                "deana":        str(self._convert_deana_chk.isChecked()).lower(),
                "deana_par":    self._convert_deana_par.currentText(),
                "even_dims":    str(self._convert_even_dims_chk.isChecked()).lower(),
            },
            "originals": {
                "delete": str(self._delete_originals_chk.isChecked()).lower(),
            },
        })

    # ── Presets de resolución dinámicos ────────────────────────────────────────

    def _rebuild_res_combo(self, select_idx=None):
        """Reconstruye el combo desde _res_presets_raw (INI) + hardcoded head/tail."""
        self._res_presets = self._build_full_presets()

        prev_idx = self._res_combo.currentIndex() if select_idx is None else select_idx

        self._res_combo.blockSignals(True)
        self._res_combo.clear()
        for label, preset in self._res_presets:
            if preset and preset not in ("custom", "timeline"):
                tw, th = preset
                ar = _ar_str(tw, th)
                display = ("%s  [%s]" % (label, ar)) if ar else label
            else:
                display = label
            self._res_combo.addItem(display)

        valid_idx = max(0, min(prev_idx, self._res_combo.count() - 1))
        self._res_combo.setCurrentIndex(valid_idx)
        self._res_combo.blockSignals(False)

        self._on_res_preset_changed(valid_idx)
        self._update_res_combo_labels()

    def _on_delete_preset(self, row):
        """Elimina el preset en la posición row del combo (y del INI)."""
        n_head = self._N_HEAD
        n_tail = self._N_TAIL
        n_total = len(self._res_presets)

        # Proteger hardcoded head (Original, Timeline) y tail (Custom...)
        if row < n_head or row >= n_total - n_tail:
            return

        ini_row = row - n_head  # índice en _res_presets_raw

        cur_idx = self._res_combo.currentIndex()
        if cur_idx == row:
            new_idx = max(0, row - 1)  # seleccionar el de arriba
        elif cur_idx > row:
            new_idx = cur_idx - 1
        else:
            new_idx = cur_idx

        del self._res_presets_raw[ini_row]
        settings_mod.save_res_presets(self._res_presets_raw)
        # Cerrar popup para que Qt recalcule el alto del desplegable sin filas vacías.
        self._res_combo.hidePopup()
        self._rebuild_res_combo(select_idx=new_idx)
        self._save_all_settings()

    def _on_save_preset_clicked(self):
        """Abre el diálogo de guardar preset y añade el nuevo a la lista."""
        w = self._convert_custom_w.value()
        h = self._convert_custom_h.value()
        name = settings_mod.show_save_preset_dialog(w, h, parent=self)
        if not name:
            return

        # Insertar al final de los presets INI (antes de Custom... hardcoded)
        ini_insert = len(self._res_presets_raw)
        self._res_presets_raw.append({"name": name, "w": w, "h": h})
        settings_mod.save_res_presets(self._res_presets_raw)
        # El índice en el combo = offset head + posición INI
        combo_idx = self._N_HEAD + ini_insert
        self._rebuild_res_combo(select_idx=combo_idx)
        self._save_all_settings()

    def _apply_deana_if_active(self, tw, th):
        """Multiplica el ancho por el PAR elegido si desanamorfizar está activo."""
        if (hasattr(self, "_convert_deana_chk")
                and self._convert_deana_chk.isChecked()
                and tw):
            par = float(self._convert_deana_par.currentText())
            tw  = int(round(tw * par))
        return tw, th

    def _apply_even_dims_if_active(self, tw, th):
        """Si está activo, corrige dimensiones impares restando 1 px (mínimo 1)."""
        if not (hasattr(self, "_convert_even_dims_chk")
                and self._convert_even_dims_chk.isChecked()):
            return tw, th
        if tw and (tw % 2) and tw > 1:
            tw -= 1
        if th and (th % 2) and th > 1:
            th -= 1
        return tw, th

    def _target_compression(self, src_comp):
        return "dwaa" if self._convert_dwaa_chk.isChecked() else (src_comp or "—")

    def _target_bitdepth(self, src_bd):
        return src_bd or "—"

    def _target_channels(self, src_ch):
        sel = self._convert_channels.currentText()
        if sel == "Reducir a RGB":
            return 3
        return src_ch  # Mantener

    @staticmethod
    def _ch_str(ch):
        if isinstance(ch, int):
            if ch == 1:  return "Y"
            if ch == 3:  return "RGB"
            if ch == 4:  return "RGBA"
            return "%dch" % ch
        return "—"

    @staticmethod
    def _fmt_bd(bd):
        """Convierte 'half'➜'16b', 'float'➜'32b'. Resto se muestra tal cual."""
        if bd == "half":   return "16b"
        if bd == "float":  return "32b"
        return bd or "—"

    @staticmethod
    def _fmt_par(par):
        """Formatea PAR numérico para display: 1.0➜'1', 2.0➜'2', 1.33➜'1.33'."""
        if par is None:
            return None
        v = float(par)
        return ("%d" % int(v)) if v == int(v) else ("%.4g" % v)

    def _refresh_convert_destinos(self):
        """Recalcula columnas 'Destino' y 'Estado' y las labels del combo (EXR solamente).

        Detecta automáticamente los casos de upscale bloqueado:
        - Destino: muestra la resolución final (griseado si upscale bloqueado o desactivado)
        - Estado:  'Pendiente' (cian) | '⚠ Upscale' (rojo) | '—' (gris, fila desactivada)
        """
        if not hasattr(self, "_convert_table") or not hasattr(self, "_convert_rows"):
            return
        self._update_res_combo_labels()
        for row_i, item in enumerate(self._convert_rows):
            if item.get("kind") == "mov":
                continue

            # ── Fila desactivada (checkbox off) ──────────────────────────
            chk = self._convert_checkboxes.get(row_i) if hasattr(self, "_convert_checkboxes") else None
            if chk is not None and not chk.isChecked():
                self._convert_table.setCellWidget(
                    row_i, 5, _cell_html_label("<span style='color:#444444;'>—</span>")
                )
                self._convert_table.setCellWidget(
                    row_i, 7, _cell_html_label("<span style='color:#444444;'>—</span>")
                )
                continue

            sw, sh = item.get("width"), item.get("height")
            tw, th = self._current_target_res(sw, sh)

            # ¿El resize resultaría en upscale y está bloqueado?
            is_upscale_blocked = (
                sw and sh and tw and th
                and (tw > sw or th > sh)
            )
            if is_upscale_blocked:
                tw, th = sw, sh  # se mantiene el original

            # Aplicar desanamorfizado DESPUÉS del check de upscale
            tw, th = self._apply_deana_if_active(tw, th)
            tw, th = self._apply_even_dims_if_active(tw, th)

            # ── Columna 5: Destino ────────────────────────────────────────
            dest_fg = "#555555" if is_upscale_blocked else Color.TEXT
            comp = self._target_compression(item.get("compression"))
            bd   = self._fmt_bd(self._target_bitdepth(item.get("bitdepth")))
            ch   = self._target_channels(item.get("channels"))
            if tw and th:
                ar = _ar_str(tw, th)
                ar_clr = "#5a4a30" if is_upscale_blocked else _CLR_AR
                if ar:
                    res_h = ("<span style='color:%s;'>%d×%d</span>"
                             " <span style='color:%s;'>(%s)</span>" % (
                                 dest_fg, tw, th, ar_clr, ar))
                else:
                    res_h = "<span style='color:%s;'>%d×%d</span>" % (dest_fg, tw, th)
            else:
                res_h = "<span style='color:%s;'>—</span>" % dest_fg
            # PAR destino: 1 si desanamorfizando, PAR fuente si no
            if hasattr(self, "_convert_deana_chk") and self._convert_deana_chk.isChecked():
                tpar_fmt = "1"
            else:
                tpar_fmt = self._fmt_par(item.get("pixel_aspect_ratio"))
            par_clr = "#5a3a3a" if is_upscale_blocked else _CLR_PAR
            tpar_h = (" <span style='color:%s;'>(%s)</span>" % (par_clr, tpar_fmt)) if tpar_fmt else ""
            comp_clr = dest_fg if is_upscale_blocked else _comp_color(comp)
            bd_h   = "<span style='color:%s;'>%s</span>" % (dest_fg, bd or "—")
            ch_h   = "<span style='color:%s;'>%s</span>" % (dest_fg, self._ch_str(ch))
            comp_h = "<span style='color:%s;'>%s</span>" % (comp_clr, comp)
            dest_html = "%s%s · %s · %s · %s" % (res_h, tpar_h, bd_h, ch_h, comp_h)
            self._convert_table.setCellWidget(row_i, 5, _cell_html_label(dest_html))

            # ── Columna 7: Estado ─────────────────────────────────────────
            if is_upscale_blocked:
                st_html = ("<span style='color:%s;'>⚠ Upscale</span>"
                           % _CLR_STATUS_UPSCALE)
            else:
                st_html = ("<span style='color:%s;'>Pendiente</span>"
                           % _CLR_STATUS_PENDING)
            self._convert_table.setCellWidget(row_i, 7, _cell_html_label(st_html))

    def _update_convert_page(self, saved_chk=None):
        if saved_chk is None:
            saved_chk = {}
        # Todos los plates de input (EXR + MOVs de plates); MOVs entran deshabilitados
        plate_items = [
            it for it in getattr(self, "input_items", [])
            if it["kind"] in ("exr_seq", "mov")
        ]

        # Poblar tabla
        self._convert_rows = plate_items
        self._convert_table.setRowCount(len(plate_items))

        self._convert_checkboxes = {}
        total_size = 0
        total_frames = 0
        for i, it in enumerate(plate_items):
            is_mov = it.get("kind") == "mov"
            dim_color = "#555555" if is_mov else "#888888"
            name_color = "#666666" if is_mov else "#cccccc"

            # Col 0: barra de color (plates)
            bar = QtWidgets.QTableWidgetItem()
            bar.setBackground(QtGui.QColor(_CLR_PLATES if not is_mov else "#444444"))
            bar.setFlags(QtCore.Qt.NoItemFlags)
            self._convert_table.setItem(i, 0, bar)

            # Col 1: checkbox (deshabilitado para MOVs)
            chk = QtWidgets.QCheckBox()
            if is_mov:
                chk.setChecked(False)
                chk.setEnabled(False)
                set_custom_tooltip(chk, "Transcode de MOV pendiente de implementación")
            else:
                item_path = it.get("path", "")
                chk.setChecked(saved_chk.get(item_path, True))
            chk.stateChanged.connect(lambda *_: self._update_transcode_btn_state())
            chk.stateChanged.connect(lambda *_: self._refresh_convert_destinos())
            chk.clicked.connect(lambda _checked=False, ri=i: self._on_convert_chk_clicked(ri))
            self._convert_checkboxes[i] = chk
            chk_container = QtWidgets.QWidget()
            cl = QtWidgets.QHBoxLayout(chk_container)
            cl.setContentsMargins(0, 0, 0, 0)
            cl.setAlignment(QtCore.Qt.AlignCenter)
            cl.addWidget(chk)
            self._convert_table.setCellWidget(i, 1, chk_container)

            # Col 2: Nombre
            tc_name = it.get("name", "")
            tc_pfx_len = len(self.shot_name) if (not is_mov and tc_name.startswith(self.shot_name)) else 0
            if tc_pfx_len:
                tc_name_html = (
                    "<span style='color:%s;'>%s</span>"
                    "<span style='color:%s;'>%s</span>"
                    % (SHOTNAME_COLOR, _rn_escape(tc_name[:tc_pfx_len]),
                       name_color, _rn_escape(tc_name[tc_pfx_len:]))
                )
                tc_name_lbl = _cell_html_label(tc_name_html)
                if is_mov:
                    set_custom_tooltip(tc_name_lbl, "Transcode de MOV pendiente de implementación")
                self._convert_table.setCellWidget(i, 2, tc_name_lbl)
            else:
                tc_name_lbl = _cell_html_label(
                    "<span style='color:%s;'>%s</span>" % (name_color, _rn_escape(tc_name)))
                if is_mov:
                    set_custom_tooltip(tc_name_lbl, "Transcode de MOV pendiente de implementación")
                self._convert_table.setCellWidget(i, 2, tc_name_lbl)

            # Col 3: Origen "WxH [AR] · bd · Nch · comp · #f - Xs"
            sw, sh = it.get("width"), it.get("height")
            sc = it.get("compression") or "—"
            sbd = self._fmt_bd(it.get("bitdepth"))
            sch = it.get("channels")
            fc = it.get("frame_count") or 0
            fps_val = it.get("fps")
            if not is_mov:
                total_frames += fc
            # resolución con AR coloreado
            if sw and sh:
                ar = _ar_str(sw, sh)
                ar_clr = "#555555" if is_mov else _CLR_AR
                if ar:
                    res_h = ("<span style='color:%s;'>%d×%d</span>"
                             " <span style='color:%s;'>(%s)</span>" % (
                                 dim_color, sw, sh, ar_clr, ar))
                else:
                    res_h = "<span style='color:%s;'>%d×%d</span>" % (dim_color, sw, sh)
            else:
                res_h = "<span style='color:%s;'>—</span>" % dim_color
            # PAR en rosa (solo si está disponible)
            spar = self._fmt_par(it.get("pixel_aspect_ratio"))
            par_clr = "#555555" if is_mov else _CLR_PAR
            par_h = (" <span style='color:%s;'>(%s)</span>" % (par_clr, spar)) if spar else ""
            # compresión coloreada
            sc_clr = _comp_color(sc, greyed=is_mov)
            sc_h = "<span style='color:%s;'>%s</span>" % (sc_clr, sc)
            # frames con segundos coloreados
            fc_clr = "#555555" if is_mov else _CLR_FRAMES
            secs_txt = (" - %.1fs" % (fc / float(fps_val))) if fps_val and fc else ""
            fc_h = "<span style='color:%s;'>%df%s</span>" % (fc_clr, fc, secs_txt)
            bd_h = "<span style='color:%s;'>%s</span>" % (dim_color, sbd)
            ch_h = "<span style='color:%s;'>%s</span>" % (dim_color, self._ch_str(sch))
            origen_html = "%s%s · %s · %s · %s · %s" % (res_h, par_h, bd_h, ch_h, sc_h, fc_h)
            self._convert_table.setCellWidget(i, 3, _cell_html_label(origen_html))

            # Col 4: flecha
            arrow = QtWidgets.QTableWidgetItem("➜")
            arrow.setForeground(QtGui.QColor("#444444" if is_mov else "#666666"))
            arrow.setTextAlignment(QtCore.Qt.AlignCenter)
            self._convert_table.setItem(i, 4, arrow)

            # Col 5: Destino — placeholder; se completa en _refresh_convert_destinos
            if is_mov:
                self._convert_table.setCellWidget(
                    i, 5, _cell_html_label("<span style='color:#555555;'>—</span>"))
            else:
                self._convert_table.setItem(i, 5, QtWidgets.QTableWidgetItem(""))

            # Col 6: Tamaño actual
            size_b = _folder_size_bytes(it.get("path", ""))
            if not is_mov:
                total_size += size_b
            s_item = QtWidgets.QTableWidgetItem(_format_bytes(size_b))
            s_item.setForeground(QtGui.QColor(dim_color))
            s_item.setTextAlignment(QtCore.Qt.AlignLeft | QtCore.Qt.AlignVCenter)
            self._convert_table.setItem(i, 6, s_item)

            # Col 7: Estado inicial (se reescribe en _refresh_convert_destinos para EXR)
            if is_mov:
                st_html = "<span style='color:#555555;'>No soportado</span>"
            else:
                st_html = "<span style='color:%s;'>Pendiente</span>" % _CLR_STATUS_PENDING
            self._convert_table.setCellWidget(i, 7, _cell_html_label(st_html))

        self._refresh_convert_destinos()

        # Resumen
        if plate_items:
            self._convert_summary_lbl.setText(
                "%d plate%s · %d frames · %s en disco" % (
                    len(plate_items), "" if len(plate_items) == 1 else "s",
                    total_frames, _format_bytes(total_size),
                )
            )
        else:
            self._convert_summary_lbl.setText("No hay plates seleccionados.")

        self._update_transcode_btn_state()

    def _toggle_convert_log(self):
        self._log_expanded = not self._log_expanded
        if self._log_expanded:
            self._convert_log.setMaximumHeight(16777215)
            self._log_expand_btn.setText("▼")
            set_custom_tooltip(self._log_expand_btn, "Colapsar log")
        else:
            self._convert_log.setMaximumHeight(60)
            self._log_expand_btn.setText("▲")
            set_custom_tooltip(self._log_expand_btn, "Expandir log")

    # ══════════════════════════════════════════════════════════
    #  Transcode — estado del botón y ejecución
    # ══════════════════════════════════════════════════════════

    def _update_transcode_btn_state(self):
        """Habilita Start Transcode si hay al menos un EXR habilitado y chequeado."""
        if not hasattr(self, "_convert_checkboxes") or not hasattr(self, "_start_transcode_btn"):
            return
        if getattr(self, "_transcode_active", False):
            self._start_transcode_btn.setEnabled(False)
            set_custom_tooltip(self._start_transcode_btn, "Transcode en curso")
            return
        has_exr = any(
            chk.isChecked() and chk.isEnabled()
            for chk in self._convert_checkboxes.values()
        )
        self._start_transcode_btn.setEnabled(has_exr)
        set_custom_tooltip(
            self._start_transcode_btn,
            "" if has_exr else "Selecciona al menos un EXR"
        )

    def _run_transcode(self):
        """Handler del botón Start Transcode.

        Inicializa la cola de secuencias y arranca la primera.
        Las siguientes se procesan una a una en _start_next_sequence(),
        que se llama al finalizar cada worker.
        """
        if not hasattr(self, "_convert_checkboxes") or not hasattr(self, "_convert_rows"):
            return

        # Recolectar secuencias EXR con checkbox activo
        job_sequences = []
        for row_i, chk in self._convert_checkboxes.items():
            if not chk.isChecked() or not chk.isEnabled():
                continue
            item = self._convert_rows[row_i]
            tw, th = self._current_target_res(item.get("width"), item.get("height"))
            sw, sh = item.get("width"), item.get("height")
            if sw and sh and tw and th:
                if tw > sw or th > sh:
                    tw, th = sw, sh
            # Aplicar desanamorfizado DESPUÉS del check de upscale
            tw, th = self._apply_deana_if_active(tw, th)
            tw, th = self._apply_even_dims_if_active(tw, th)
            job_sequences.append((row_i, item, tw, th))

        if not job_sequences:
            return

        # Guardar estado compartido para toda la cola
        self._sequence_queue       = list(job_sequences)
        self._transcode_results_all = []
        self._transcode_flags = {
            "test_mode":        Transcode_TEST_Mode,
            "move_originals":   not Transcode_TEST_Mode,  # siempre True en modo normal
            "delete_originals": self._delete_originals_chk.isChecked(),
        }
        _deana_active = (hasattr(self, "_convert_deana_chk")
                         and self._convert_deana_chk.isChecked())
        self._transcode_global_opts = {
            "compression":        self._target_compression(None),
            "dwa_level":          _DWAA_COMPRESSION_LEVEL,
            "resize_filter":      self._convert_filter.currentText(),
            "workers":            6,
            "channels":           ("rgb" if self._convert_channels.currentText() == "Reducir a RGB"
                                   else "all"),
            "pixel_aspect_ratio": 1.0 if _deana_active else None,
        }

        # Deshabilitar tabs mientras hay trabajo en curso (solo esta ventana)
        self._transcode_active = True
        self._start_transcode_btn.setEnabled(False)
        self._tab_bar.setTabEnabled(self.TAB_RENAME, False)
        self._tab_bar.setTabEnabled(self.TAB_IMPORT, False)
        self._tab_bar.setTabEnabled(self.TAB_PREVIEW, False)
        self._convert_log.clear()

        self._transcode_results_all = []
        self._transcode_manager.enqueue_jobs(
            self._window_id,
            self.shot_name,
            job_sequences,
            self._transcode_global_opts,
            self._transcode_flags,
            str(SHARED_DIR),
            ui_parent=self,
        )

    def _start_next_sequence(self):
        """Saca la siguiente secuencia de la cola, la verifica y lanza su worker.

        - Si hay conflicto de archivos: muestra el diálogo de warning.
          Si el usuario cancela esa secuencia, pasa a la siguiente.
          Si confirma, borra los EXR existentes antes de empezar.
        - Cuando la cola se vacía, llama a _finalize_transcode().
        """
        flags = self._transcode_flags
        while self._sequence_queue:
            row_i, item, tw, th = self._sequence_queue.pop(0)
            has_conflict, conflict_desc = check_existing_outputs(
                item, flags["test_mode"], flags["move_originals"]
            )
            if has_conflict:
                seq_name = item.get("name") or Path(item["path"]).name
                proceed  = show_overwrite_warning(seq_name, conflict_desc, parent=self)
                if not proceed:
                    continue  # saltar esta secuencia, probar la siguiente
                try:
                    delete_existing_outputs(
                        item,
                        flags["test_mode"],
                        flags["move_originals"],
                        log_fn=lambda msg: debug_print("transcode cleanup %s" % msg),
                    )
                except Exception as exc:
                    self._set_convert_status(row_i, "✗ Error", _CLR_STATUS_ERROR)
                    self._append_log("Overwrite aborted: %s" % exc)
                    debug_print("transcode cleanup failed: %s" % exc)
                    continue

            # Lanzar worker para esta única secuencia
            worker = TranscodeWorker(
                [(row_i, item, tw, th)],
                self._transcode_global_opts,
                test_mode        = flags["test_mode"],
                move_originals   = flags["move_originals"],
                delete_originals = flags["delete_originals"],
                shared_dir       = str(SHARED_DIR),
            )
            worker.signals.log_message.connect(self._on_transcode_log)
            worker.signals.sequence_started.connect(self._on_sequence_started)
            worker.signals.sequence_done.connect(self._on_sequence_done)
            worker.signals.all_done.connect(self._on_worker_batch_done)
            worker.signals.error.connect(self._on_transcode_error)
            QtCore.QThreadPool.globalInstance().start(worker)
            debug_print("TranscodeWorker iniciado — secuencia %d" % row_i)
            return  # esperar a que termine antes de continuar con la cola

        # Cola vacía: todas las secuencias se procesaron (o se cancelaron)
        self._finalize_transcode()

    # ── Handlers de señales del worker ─────────────────────────

    def _on_transcode_log(self, msg):
        """Agrega una línea al panel de log de transcode."""
        self._convert_log.appendPlainText(msg)

    def _on_manager_transcode_log(self, window_id, msg):
        if window_id != self._window_id:
            return
        self._on_transcode_log(msg)

    def _on_manager_sequence_started(self, window_id, row_i, dst_dir_str, total_frames):
        if window_id != self._window_id:
            return
        self._on_sequence_started(row_i, dst_dir_str, total_frames)

    def _on_manager_sequence_done(self, window_id, row_i, ok, stats):
        if window_id != self._window_id:
            return
        self._on_sequence_done(row_i, ok, stats)

    def _on_manager_job_cancelled(self, window_id, row_i, result):
        if window_id != self._window_id:
            return
        if not hasattr(self, "_transcode_results_all"):
            self._transcode_results_all = []
        self._transcode_results_all.append(result)
        self._set_convert_status(row_i, "Cancelled", _CLR_STATUS_UPSCALE)

    def _on_manager_batch_done(self, window_id, results):
        if window_id != self._window_id:
            return
        self._transcode_results_all = list(results or [])
        self._finalize_transcode()

    def _on_manager_transcode_error(self, window_id, msg):
        # Solo el log: el manager ya marco la fila como Error (sequence_done) y manda
        # batch_done cuando a esta ventana no le quedan jobs. Cerrar aca con
        # _on_transcode_error re-habilitaba la ventana con plates suyos todavia en fila.
        if window_id != self._window_id:
            return
        self._on_transcode_log("ERROR FATAL: " + msg)

    def _on_global_transcode_queue_changed(self, snapshot):
        """Actualiza etiquetas de fila y footer global segun la cola global."""
        if hasattr(self, "_convert_table"):
            for job in snapshot:
                if job.get("window_id") != self._window_id:
                    continue
                row_i = job.get("row_i")
                if row_i is None or row_i >= self._convert_table.rowCount():
                    continue
                status = job.get("status")
                if status == "queued":
                    pos = job.get("position") or 0
                    self._set_convert_status(row_i, "Queued #%d" % pos, _CLR_STATUS_PENDING)
                elif status in ("running", "starting"):
                    if not (hasattr(self, "_transcode_pbars") and row_i in self._transcode_pbars):
                        self._set_convert_status(row_i, "Procesando", _CLR_STATUS_PENDING)

        self._update_global_status_label(snapshot)

    def _update_global_status_label(self, snapshot):
        if not hasattr(self, "_status_labels"):
            return
        active = next((j for j in snapshot if j.get("status") in ("running", "starting")), None)
        pending = [j for j in snapshot if j.get("status") == "queued"]

        pre_text = ""
        shot_text = ""
        post_text = ""
        window_id = ""
        if not active and not pending:
            pass
        elif active:
            shot_text = active.get("shot_name", "")
            window_id = active.get("window_id", "")
            pending_count = len(pending)
            pre_text = "Convirtiendo plates del shot " if shot_text else "Convirtiendo plates"
            if pending_count:
                post_text = ". Plates restantes: %d" % pending_count if shot_text else " restantes: %d" % pending_count
        else:
            pre_text = "%d plates en fila" % len(pending)

        for parts in self._status_labels:
            try:
                if isinstance(parts, dict):
                    parts["pre"].setText(pre_text)
                    parts["shot"].setText(shot_text)
                    parts["shot"].setProperty("window_id", window_id)
                    parts["shot"].setProperty("shot_name", shot_text)
                    parts["shot"].setVisible(bool(shot_text))
                    parts["post"].setText(post_text)
                else:
                    # Compatibilidad con labels creados por una version anterior del dialogo.
                    text = pre_text + shot_text + post_text
                    parts.setText(text)
            except Exception:
                pass

    def _set_convert_status(self, row_i, text, color):
        if not hasattr(self, "_convert_table") or row_i >= self._convert_table.rowCount():
            return
        html = "<span style='color:%s;'>%s</span>" % (color, text)
        self._convert_table.setCellWidget(row_i, 7, _cell_html_label(html))

    # Estilo de la barra de progreso de transcode
    # Version compacta (para celda de tabla) de Style.PROGRESS: mismos
    # tokens de riel/relleno, metricas propias por el alto de fila.
    _PBAR_STYLE = """
        QProgressBar {
            background-color: %(track)s;
            border: none;
            border-radius: 5px;
            text-align: center;
            color: %(text)s;
            font-size: 9px;
            min-height: 16px;
            max-height: 22px;
        }
        QProgressBar::chunk {
            background-color: %(accent)s;
            border-radius: 5px;
        }
    """ % {
        "track": Color.ACCENT_TRACK,
        "accent": Color.ACCENT,
        "text": Color.TEXT_STRONG,
    }

    def _on_sequence_started(self, row_i, dst_dir_str, total_frames):
        """Crea barra de progreso en la columna Estado e inicia polling QTimer."""
        if row_i >= self._convert_table.rowCount():
            return

        pbar = QtWidgets.QProgressBar()
        pbar.setRange(0, max(total_frames, 1))
        pbar.setValue(0)
        pbar.setFormat("%v/%m")
        pbar.setStyleSheet(self._PBAR_STYLE)
        self._convert_table.setCellWidget(row_i, 7, pbar)

        # Inicializar dicts de timers/pbars si no existen
        if not hasattr(self, "_transcode_timers"):
            self._transcode_timers = {}
        if not hasattr(self, "_transcode_pbars"):
            self._transcode_pbars = {}

        dst_dir = Path(dst_dir_str)
        self._transcode_pbars[row_i] = pbar

        timer = QtCore.QTimer()
        timer.setInterval(300)
        timer.timeout.connect(
            lambda: self._poll_transcode_progress(row_i, dst_dir, total_frames, pbar)
        )
        self._transcode_timers[row_i] = timer
        timer.start()

    def _poll_transcode_progress(self, row_i, dst_dir, total_frames, pbar):
        """Cuenta archivos .exr en dst_dir y actualiza la barra de progreso."""
        if not dst_dir.exists():
            return
        try:
            done = sum(1 for _ in dst_dir.glob("*.exr"))
            pbar.setValue(min(done, total_frames))
        except Exception:
            pass

    def _on_sequence_done(self, row_i, ok, stats):
        """Detiene el timer de progreso y actualiza el Estado a DONE o Error."""
        # Detener y eliminar timer
        if hasattr(self, "_transcode_timers") and row_i in self._transcode_timers:
            self._transcode_timers[row_i].stop()
            del self._transcode_timers[row_i]
        if hasattr(self, "_transcode_pbars"):
            self._transcode_pbars.pop(row_i, None)

        if row_i < self._convert_table.rowCount():
            if ok:
                elapsed = ""
                try:
                    elapsed_v = float((stats or {}).get("elapsed_seconds") or 0.0)
                except Exception:
                    elapsed_v = 0.0
                if elapsed_v > 0.0:
                    elapsed = " (%.1fs)" % elapsed_v
                html = "<span style='color:%s;'>DONE%s</span>" % (_CLR_STATUS_DONE, elapsed)
            elif (stats or {}).get("skipped"):
                html = "<span style='color:%s;'>Skipped</span>" % _CLR_STATUS_SKIPPED
            else:
                html = "<span style='color:%s;'>✗ Error</span>" % _CLR_STATUS_ERROR
            self._convert_table.setCellWidget(row_i, 7, _cell_html_label(html))

    def _on_worker_batch_done(self, results):
        """El worker de una secuencia terminó. Acumula resultados y arranca la siguiente."""
        self._transcode_results_all.extend(results)
        self._start_next_sequence()

    def _finalize_transcode(self):
        """Se llama cuando la cola queda vacía. Muestra resumen y re-habilita botones."""
        results  = self._transcode_results_all
        total    = len(results)
        ok_count = sum(1 for r in results if r.get("ok"))
        cancelled_count = sum(1 for r in results if r.get("cancelled"))
        skipped_count = sum(1 for r in results if r.get("skipped"))
        error_count = total - ok_count - cancelled_count - skipped_count
        if total == 0:
            summary = "⚠ Todas las secuencias fueron canceladas"
        elif ok_count == total:
            summary = "✓ Transcode completo: %d/%d OK" % (ok_count, total)
        else:
            parts = []
            if cancelled_count:
                parts.append("%d canceladas" % cancelled_count)
            if skipped_count:
                parts.append("%d salteadas" % skipped_count)
            if error_count:
                parts.append("%d con errores" % error_count)
            summary = "⚠ Transcode: %d/%d OK, %s" % (ok_count, total, ", ".join(parts))
        self._on_transcode_log(summary)
        self._transcode_active = False
        self._start_transcode_btn.setEnabled(True)
        self._tab_bar.setTabEnabled(self.TAB_RENAME, True)
        self._tab_bar.setTabEnabled(self.TAB_IMPORT, True)
        self._update_action_btns()
        self._needs_refresh.update({"rename", "import"})
        self._update_transcode_btn_state()
        debug_print("Transcode all_done — %d/%d OK" % (ok_count, total))

    def _on_transcode_error(self, msg):
        """Error fatal en el worker: vacía la cola, re-habilita botones."""
        self._on_transcode_log("ERROR FATAL: " + msg)
        debug_print("Transcode error fatal: %s" % msg, level="error")
        if hasattr(self, "_sequence_queue"):
            self._sequence_queue.clear()
        if not hasattr(self, "_transcode_results_all"):
            self._transcode_results_all = []
        if not self._transcode_results_all:
            self._transcode_results_all.append({"ok": False, "error": msg})
        self._finalize_transcode()

    # ══════════════════════════════════════════════════════════
    #  Helpers
    # ══════════════════════════════════════════════════════════

    def _show_error(self, msg):
        show_error(self, "Import Shot — Error", msg)

    def _run_set_shot_name(self):
        try:
            from LGA_NKS_Edit_Panel_py import LGA_NKS_SetShotName  # noqa: F401
        except Exception:
            pass

    def _run_create_v000(self):
        try:
            from LGA_NKS_Edit_Panel_py import LGA_NKS_CreateV000  # noqa: F401
        except Exception:
            pass


# ══════════════════════════════════════════════════════════════════
#  Singleton del diálogo (patrón no-bloqueante, igual que CreateV000)
# ══════════════════════════════════════════════════════════════════

class _BulkShotPanel(ImportShotDialog):
    """
    Editor liviano que reutiliza exactamente la tabla del import individual.

    Nace vacio, con el estado de sus filas y sin widgets: cada tabla cuesta unos
    40 ms y la mayoria de las pestanas no se abre nunca. ensure_built() la arma.
    """

    selection_changed = QtCore.Signal()

    def __init__(self, entry, seq, parent=None):
        QtWidgets.QDialog.__init__(self, parent)
        self.setWindowFlags(QtCore.Qt.Widget)
        self.shot_root = entry["shot_root"]
        self.shot_name = entry["shot_name"]
        self.seq = seq
        self.insert_frame = entry["insert_frame"]
        self.frames_to_push = entry.get("max_frames", 100)
        self.prev_shot_name = entry.get("prev_shot_name")
        self.next_shot_name = entry.get("next_shot_name")
        self.input_items = entry["input_items"]
        self.publish_items = entry["publish_items"]
        self._create_v000_tasks = set()
        try:
            self._fps = float(seq.framerate().toFloat())
        except Exception:
            self._fps = 24.0

        self._built = False
        self._init_rows_state()

    def ensure_built(self):
        """Arma la tabla y los botones, una sola vez, con el estado de ahora."""
        if self._built:
            return
        try:
            self._build_content()
        except Exception:
            # Sin lo que llego a armar: con un layout puesto, Qt ignora el del
            # proximo intento y la pagina queda vacia.
            if self.layout() is not None:
                QtWidgets.QWidget().setLayout(self.layout())
            self._checkboxes, self._track_combos = {}, {}
            self._publish_track_labels = {}
            raise
        self._built = True

    def _build_content(self):
        # Este objeto es una pagina embebida, equivalente al QWidget de
        # _build_import_main(), no una ventana: se anula cualquier borde
        # heredado y se fija el fondo de ventana del pack.
        self.setStyleSheet(
            "QDialog { border: 0px; background-color: %s; }" % Color.WINDOW
        )
        layout = QtWidgets.QVBoxLayout(self)
        layout.setContentsMargins(9, 9, 9, 9)
        self._media_table = self._build_media_table()
        layout.addWidget(self._media_table, 1)
        buttons = QtWidgets.QHBoxLayout()
        for label, slot in [
            ("Select All", self._select_all),
            ("Clear", self._clear_selection),
            ("Plates", lambda: self._select_section("plates")),
            ("References", lambda: self._select_section("refs")),
            ("Publish", lambda: self._select_section("publish")),
        ]:
            button = QtWidgets.QPushButton(label)
            button.setStyleSheet(_BTN_SMALL)
            button.clicked.connect(slot)
            buttons.addWidget(button)
        buttons.addStretch()
        layout.addLayout(buttons)
        # El de la ventana solo alcanza a los widgets que existian al abrirla.
        apply_ui_font(self)

    def showEvent(self, event):
        """No ejecutar lógica de header del diálogo principal en panel embebido."""
        QtWidgets.QDialog.showEvent(self, event)

    def selected_items(self):
        """Retorna track, item, color Hiero y color base de task para Preview."""
        return [
            (track, self._table_rows[row]["item"],
             self._item_hiero_color(self._table_rows[row]),
             self._item_section_color(self._table_rows[row]))
            for row, track in self._split_checked_rows()[0]
        ]

    def _update_action_btns(self):
        """Avisa a la ventana del bulk: puede haber cambiado si el shot se importa."""
        super(_BulkShotPanel, self)._update_action_btns()
        self.selection_changed.emit()

    def master_duration(self):
        """Largo del shot: el plate o lo seleccionado si es mas largo (retime)."""
        items = [item for _track, item, _c, _pc in self.selected_items()]
        return _shot_frames(self.input_items, items) or 100


class BulkImportDialog(QtWidgets.QDialog):
    """Tabs editables por shot, preview combinado y ejecucion atomica del batch."""

    def __init__(self, seq, entries, skipped=None, parent=None):
        super(BulkImportDialog, self).__init__(parent)
        self.seq = seq
        self.entries = entries
        self.skipped = skipped or []
        self.panels = []
        self.setObjectName("LGA_BulkImportDialog")
        self.setWindowTitle("Bulk Import Shots — %d shots" % len(entries))
        self.setAttribute(QtCore.Qt.WA_DeleteOnClose, True)
        self.setMinimumSize(1300, 700)
        self.setStyleSheet(_DIALOG_STYLE + ImportShotDialog._TAB_STYLE)

        root = QtWidgets.QVBoxLayout(self)
        root.setContentsMargins(0, 0, 0, 0)
        root.setSpacing(0)

        self._header = QtWidgets.QWidget()
        self._header.setObjectName("LGA_ImportShotHeader")
        self._header.setAttribute(QtCore.Qt.WA_StyledBackground, True)
        _hdr_lay = QtWidgets.QHBoxLayout(self._header)
        # 2px arriba dejan visible el borde superior del tab seleccionado.
        _hdr_lay.setContentsMargins(0, 2, 9, 0)
        _hdr_lay.setSpacing(0)

        self._tab_bar = _ImportShotTabBar()
        self._tab_bar.setExpanding(False)
        self._tab_bar.setDrawBase(False)
        self._tab_bar.setElideMode(QtCore.Qt.ElideNone)
        self._tab_bar.setUsesScrollButtons(True)
        # El bar debe ocupar todo el ancho libre del header. setExpanding(False)
        # sigue controlando los tabs individuales: conservan su ancho natural.
        self._tab_bar.setSizePolicy(
            QtWidgets.QSizePolicy.Expanding,
            QtWidgets.QSizePolicy.Preferred,
        )
        _hdr_lay.addWidget(self._tab_bar, 1, QtCore.Qt.AlignBottom)

        root.addWidget(self._header)
        self._header_sep = _HeaderSeparator(self._tab_bar)
        root.addWidget(self._header_sep)

        _body = QtWidgets.QWidget()
        _body_lay = QtWidgets.QVBoxLayout(_body)
        _body_lay.setContentsMargins(9, 10, 9, 9)
        _body_lay.setSpacing(6)

        self._tab_widget = QtWidgets.QStackedWidget()
        self.tabs = self._tab_widget  # compatibilidad con código anterior
        _body_lay.addWidget(self._tab_widget, 1)

        for entry in entries:
            panel = _BulkShotPanel(entry, seq, self)
            panel.selection_changed.connect(self._update_import_buttons)
            self.panels.append(panel)
            self._tab_widget.addWidget(panel)
            self._tab_bar.addTab(entry["shot_name"])
        self.preview_page = self._build_preview_page()
        self._tab_widget.addWidget(self.preview_page)
        self._tab_bar.addTab("PREVIEW")
        # Un solo slot: el shot se arma antes de mostrar su pagina.
        self._tab_bar.currentChanged.connect(self._on_tab_changed)
        root.addWidget(_body, 1)

        footer = QtWidgets.QHBoxLayout()
        if self.skipped:
            skipped_tooltip = "Shots omitidos:<br>%s" % "<br>".join(self.skipped)
            label = QtWidgets.QLabel("%d Shots omitidos" % len(self.skipped))
            label.setStyleSheet("color:#c69a58;")
            set_custom_tooltip(label, skipped_tooltip)
            footer.addWidget(label, 1)
        else:
            footer.addStretch(1)
        self.import_button = QtWidgets.QPushButton()
        self.import_button.setStyleSheet(_BTN_PRIMARY)
        self.import_button.clicked.connect(self._do_bulk_import)
        footer.addWidget(self.import_button)
        self.import_v000_button = QtWidgets.QPushButton()
        self.import_v000_button.setStyleSheet(_BTN_PRIMARY)
        self.import_v000_button.clicked.connect(self._do_bulk_import_and_v000)
        footer.addWidget(self.import_v000_button)
        self._update_import_buttons()
        _body_lay.addLayout(footer)

        if self._tab_bar.count() > 0:
            self._tab_bar.setCurrentIndex(0)
            self._open_panel(0)
            self._tab_widget.setCurrentIndex(0)

        # Fuente del pack: sin esto la ventana se dibuja con la del host.
        apply_ui_font(self)
        self._log_bulk_tab_metrics("init")

    def showEvent(self, event):
        super(BulkImportDialog, self).showEvent(event)
        self._log_bulk_tab_metrics("showEvent")

    def _log_bulk_tab_metrics(self, reason):
        """Loggea geometría y textos de tabs para diagnosticar recortes visuales."""
        bar = getattr(self, "_tab_bar", None)
        if bar is None:
            return
        try:
            metrics = []
            for idx in range(bar.count()):
                rect = bar.tabRect(idx)
                hint = bar.tabSizeHint(idx)
                metrics.append(
                    "%d:%s(x=%d,w=%d,h=%d hint=%dx%d)" % (
                        idx,
                        bar.tabText(idx),
                        int(rect.x()),
                        int(rect.width()),
                        int(rect.height()),
                        int(hint.width()),
                        int(hint.height()),
                    )
                )
            header = getattr(self, "_header", None)
            header_h = int(header.height()) if header is not None else -1
            header_w = int(header.width()) if header is not None else -1
            header_hint_h = int(header.sizeHint().height()) if header is not None else -1
            bar_hint = bar.sizeHint()
            tabs_total_w = sum(int(bar.tabRect(idx).width()) for idx in range(bar.count()))
            scroll_buttons = []
            for button in bar.findChildren(QtWidgets.QToolButton):
                geometry = button.geometry()
                scroll_buttons.append(
                    "visible=%s enabled=%s geo=%d,%d,%dx%d"
                    % (
                        bool(button.isVisible()),
                        bool(button.isEnabled()),
                        int(geometry.x()),
                        int(geometry.y()),
                        int(geometry.width()),
                        int(geometry.height()),
                    )
                )
            debug_print(
                "Bulk tabs [%s] bar=%dx%d bar_hint=%dx%d header_h=%d "
                "header_w=%d header_hint_h=%d tabs_total_w=%d free_w=%d "
                "count=%d current=%d usesScrollButtons=%s scrollButtons=[%s] :: %s"
                % (
                    reason,
                    int(bar.width()),
                    int(bar.height()),
                    int(bar_hint.width()),
                    int(bar_hint.height()),
                    header_h,
                    header_w,
                    header_hint_h,
                    tabs_total_w,
                    int(bar.width()) - tabs_total_w,
                    int(bar.count()),
                    int(bar.currentIndex()),
                    bool(bar.usesScrollButtons()),
                    " | ".join(scroll_buttons),
                    " | ".join(metrics),
                )
            )
        except Exception as exc:
            debug_print("Bulk tabs metrics error [%s]: %s" % (reason, exc), level="warning")

    def _active_panels(self):
        """Shots con algo tildado para el timeline; los demas se saltean."""
        return [panel for panel in self.panels if panel.has_timeline_items()]

    def _update_import_buttons(self):
        count = len(self._active_panels())
        label = "Import All (%d shot%s)" % (count, "" if count == 1 else "s")
        self.import_button.setText(label)
        self.import_v000_button.setText(label + " and Create V000")
        self.import_button.setEnabled(count > 0)
        self.import_v000_button.setEnabled(count > 0)

    def _build_preview_page(self):
        page = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(page)
        note = QtWidgets.QLabel(
            "Resultado combinado: desde el vecino anterior al primer shot nuevo "
            "hasta el vecino siguiente al ultimo. Nuevos en color; existentes en gris."
        )
        note.setStyleSheet("color:%s; padding:3px;" % Color.TEXT_DIM)
        layout.addWidget(note)
        self.preview_skipped = QtWidgets.QLabel()
        self.preview_skipped.setWordWrap(True)
        self.preview_skipped.setStyleSheet("color:#c69a58; padding:3px;")
        layout.addWidget(self.preview_skipped)
        self._preview_key = None  # lo que muestra la tabla; None: hay que armarla
        self.preview_table = QtWidgets.QTableWidget()
        self.preview_table.setHorizontalHeader(
            _PreviewHeaderView(QtCore.Qt.Horizontal, self.preview_table)
        )
        self.preview_table.setSelectionMode(QtWidgets.QAbstractItemView.NoSelection)
        self.preview_table.setEditTriggers(QtWidgets.QAbstractItemView.NoEditTriggers)
        self.preview_table.setFocusPolicy(QtCore.Qt.NoFocus)
        self.preview_table.verticalHeader().setVisible(False)
        self.preview_table.setShowGrid(False)
        self.preview_table.setStyleSheet(_TABLE_STYLE)
        layout.addWidget(self.preview_table, 1)
        return page

    def _on_tab_changed(self, index):
        self._log_bulk_tab_metrics("tabChanged:%d" % index)
        if index == self._tab_widget.currentIndex():
            return  # la barra volvio, abajo, a la pagina que se ve
        try:
            self._refresh_tracks()
            self._open_panel(index)
        except Exception as exc:
            # La pestana vuelve a la pagina que se sigue viendo.
            debug_print(traceback.format_exc(), level="error")
            self._tab_bar.setCurrentIndex(self._tab_widget.currentIndex())
            show_error(self, "Bulk Import", "This shot could not be shown.\n\n%s" % exc)
            return
        self._tab_widget.setCurrentIndex(index)
        self._update_import_buttons()
        if index == self._tab_bar.count() - 1:
            self._refresh_preview()

    def _refresh_tracks(self):
        """
        Pasa los tracks elegidos en todos los shots, armados o no, al timeline de
        ahora: otra ventana pudo importar, o hubo un undo.
        """
        for panel in self.panels:
            panel._refresh_track_keys()

    def _open_panel(self, index):
        """Deja la tabla de ese shot armada y al dia. PREVIEW no tiene."""
        if index >= len(self.panels):
            return
        panel = self.panels[index]
        if panel._built:
            panel._show_track_keys()
        else:
            panel.ensure_built()

    def _preview_shots(self, layout_data):
        alpha = sorted(layout_data["final_shots"], key=lambda s: s["shot_name"].lower())
        new_indices = [i for i, shot in enumerate(alpha) if shot.get("is_new")]
        if not new_indices:
            return []
        first = max(0, min(new_indices) - 1)
        last = min(len(alpha) - 1, max(new_indices) + 1)
        return alpha[first:last + 1]

    def _existing_preview_data(self):
        """Clips existentes con geometria relativa para dibujarlos greyed out."""
        result = {}
        shot_ranges = {}
        for bt_index, track in enumerate(self.seq.videoTracks()):
            try:
                track_name = track.name()
                track_key = _make_track_key(track_name, bt_index)
            except Exception:
                continue
            for item in track.items():
                if isinstance(item, hiero.core.EffectTrackItem):
                    continue
                try:
                    shot_name = item.name()
                    clip_name = item.source().name()
                    tl_in = int(item.timelineIn())
                    tl_out = int(item.timelineOut())
                except Exception:
                    continue
                result.setdefault((shot_name, track_key), []).append({
                    "name": clip_name,
                    "tl_in": tl_in,
                    "tl_out": tl_out,
                    "duration": max(1, tl_out - tl_in + 1),
                })
                bounds = shot_ranges.setdefault(shot_name, [tl_in, tl_out])
                bounds[0] = min(bounds[0], tl_in)
                bounds[1] = max(bounds[1], tl_out)
        return result, shot_ranges

    def _refresh_preview(self):
        panels = self._active_panels()
        skipped = [p.shot_name for p in self.panels if p not in panels]
        self.preview_skipped.setText(
            "Skipped, nothing for the timeline: %s" % ", ".join(skipped))
        self.preview_skipped.setVisible(bool(skipped))
        new_data = [{"shot_name": p.shot_name, "max_frames": p.master_duration()}
                    for p in panels]
        layout_data = bulk_mod.simulate_bulk_layout(
            _collect_timeline_shots(self.seq), new_data
        )
        shots = self._preview_shots(layout_data)
        selected = {}
        off_timeline = {}  # titulo de seccion -> [(shot, item)]
        used_keys = {
            track_key for panel in panels
            for track_key, _item, _hc, _pc in panel.selected_items()
        }
        track_entries = _stack_entries_with_new(
            self.seq, _missing_track_names(self.seq, used_keys))
        entries_by_key = {entry["key"]: entry for entry in track_entries}

        for panel in panels:
            for track_key, item, hiero_color, preview_task_color in panel.selected_items():
                selected.setdefault((panel.shot_name, track_key), []).append(
                    (item, hiero_color, preview_task_color)
                )
                if track_key not in entries_by_key:
                    track_name, _bt_idx = _parse_track_key(track_key)
                    extra_entry = {
                        "key": track_key,
                        "name": track_name,
                        "display": track_name,
                        "bt_index": -1,
                    }
                    track_entries.append(extra_entry)
                    entries_by_key[track_key] = extra_entry
            for title, items in panel.items_off_timeline():
                off_timeline.setdefault(title, []).extend(
                    (panel.shot_name, item) for item in items)

        existing, existing_ranges = self._existing_preview_data()
        # Todo lo que se dibuja sale de aca. Como texto: los items son dicts que
        # pueden cambiar despues. Si algo falla a la mitad, queda en None.
        key = repr((new_data, shots, track_entries, selected, off_timeline,
                    existing, existing_ranges))
        if key == self._preview_key:
            return
        self._preview_key = None
        table = self.preview_table
        table.clearSpans()
        table.clear()
        table.setRowCount(
            len(track_entries) + sum(1 + len(items) for items in off_timeline.values()))
        table.setColumnCount(len(shots) + 2)
        table.setHorizontalHeaderLabels(["", "Track"] + [s["shot_name"] for s in shots])
        shot_col_by_name = {shot["shot_name"]: col for col, shot in enumerate(shots, 2)}
        helper = self.panels[0]
        row_h = 42
        row = 0
        for entry in track_entries:
            track_key = entry["key"]
            track_name = entry["name"]
            track_label = entry["display"]
            track_type = classify_track_type(track_name)
            bar_color = helper._track_bar_color(track_type)
            bar = QtWidgets.QTableWidgetItem()
            bar.setBackground(QtGui.QColor(bar_color))
            bar.setFlags(QtCore.Qt.NoItemFlags)
            table.setItem(row, 0, bar)
            track_item = QtWidgets.QTableWidgetItem(track_label)
            track_item.setForeground(QtGui.QColor(
                _NEW_TRACK_COLOR if entry.get("is_new")
                else helper._preview_track_label_color(track_name)
            ))
            table.setItem(row, 1, track_item)

            if helper._is_burnin_track(track_name):
                if shots:
                    table.setSpan(row, 2, 1, len(shots))
                    table.setCellWidget(row, 2, helper._build_burnin_row())
                table.setRowHeight(row, row_h)
                row += 1
                continue

            for col, shot in enumerate(shots, 2):
                cell = (shot["shot_name"], track_key)
                if not (selected if shot.get("is_new") else existing).get(cell):
                    continue  # sin clips: sin widget, que con muchos shots pesa
                if shot.get("is_new"):
                    entries = selected[cell]
                    items = [item for item, _hc, _pc in entries]
                    groups = [
                        (_parse_track_key(tk)[0], [item for item, _hc, _pc in values])
                        for (shot_key, tk), values in selected.items()
                        if shot_key == shot["shot_name"]
                    ]
                    master = _master_frames([it for _n, its in groups for it in its])
                    offsets = _timeline_offsets(track_name, items, master)
                    cell_widget = helper._build_clips_cell(
                        [(offset, tracks_mod.timeline_frames(item),
                          item.get("name") or item.get("version_name") or "?")
                         for offset, item in zip(offsets, items)],
                        _placed_span(groups, master)
                        or shot["tl_out"] - shot["tl_in"] + 1,
                        entries[0][1],
                        track_type=track_type, is_new=True, margins=(2, 3, 2, 3),
                        shot_name=shot["shot_name"],
                        border_color=entries[0][2],
                    )
                else:
                    bounds = existing_ranges.get(shot["shot_name"], [0, 0])
                    cell_widget = helper._build_clips_cell(
                        [(c["tl_in"] - bounds[0], c["duration"], c["name"])
                         for c in existing[cell]],
                        bounds[1] - bounds[0] + 1, bar_color,
                        track_type=track_type, margins=(2, 3, 2, 3),
                        shot_name=shot["shot_name"],
                    )
                table.setCellWidget(row, col, cell_widget)
            table.setRowHeight(row, row_h)
            row += 1

        # ── Lo que no va al timeline: Bin only y sin track ───────────────
        shot_dur_by_name = {
            panel.shot_name: max(1, int(panel.master_duration() or 1)) for panel in panels
        }
        for title, shot_items in sorted(off_timeline.items()):
            # Header de sección
            bar_item = QtWidgets.QTableWidgetItem()
            bar_item.setBackground(QtGui.QColor("#555555"))
            bar_item.setFlags(QtCore.Qt.NoItemFlags)
            table.setItem(row, 0, bar_item)

            table.setSpan(row, 1, 1, max(1, len(shots) + 1))
            hdr_lbl = QtWidgets.QLabel("  " + title)
            hdr_lbl.setStyleSheet(
                "color: #888888; font-weight: bold; font-size: 11px; "
                "padding: 3px 8px; background: #313131; letter-spacing: 1px;"
            )
            table.setCellWidget(row, 1, hdr_lbl)
            table.setRowHeight(row, 24)
            row += 1

            for shot_name, item in shot_items:
                item_color = item["_color"]
                name = item.get("name") or item.get("version_name") or "—"
                duration = tracks_mod.timeline_frames(item)

                bar2 = QtWidgets.QTableWidgetItem()
                bar2.setBackground(QtGui.QColor(item_color))
                bar2.setFlags(QtCore.Qt.NoItemFlags)
                table.setItem(row, 0, bar2)

                target_col = shot_col_by_name.get(shot_name)
                if target_col is not None:
                    K = 1000
                    shot_dur = max(1, shot_dur_by_name.get(shot_name, 1))
                    chip_K = max(1, int(min(1.0, duration / float(shot_dur)) * K)) if duration > 0 else K
                    trail_K = max(0, K - chip_K)

                    chip_container = QtWidgets.QWidget()
                    chip_layout = QtWidgets.QHBoxLayout(chip_container)
                    chip_layout.setContentsMargins(0, 2, 0, 2)
                    chip_layout.setSpacing(0)
                    chip_container.setStyleSheet("background: transparent;")

                    lbl = helper._make_chip_label(
                        name, color=item_color,
                        task_border_color=helper._preview_chip_palette(item_color)[1],
                        is_new=False, greyed=False,
                        frames=duration, fps=helper._fps,
                    )
                    chip_layout.addWidget(lbl, chip_K)
                    if trail_K > 0:
                        chip_layout.addStretch(trail_K)

                    table.setCellWidget(row, target_col, chip_container)

                table.setRowHeight(row, row_h)
                row += 1

        apply_ui_font(table)
        header = table.horizontalHeader()
        header.clearSectionTextColors()
        header.setMinimumSectionSize(1)
        header.setSectionResizeMode(0, QtWidgets.QHeaderView.Fixed)
        table.setColumnWidth(0, 5)
        header.setSectionResizeMode(1, QtWidgets.QHeaderView.Fixed)
        table.setColumnWidth(1, 130)
        for col, shot in enumerate(shots, 2):
            header.setSectionResizeMode(col, QtWidgets.QHeaderView.Interactive)
            table.setColumnWidth(col, 220)
            header.setSectionTextColor(
                col,
                _PREVIEW_NEW_SHOT_HEADER_COLOR
                if shot.get("is_new")
                else _PREVIEW_EXISTING_SHOT_HEADER_COLOR,
            )
            debug_print(
                "Bulk preview header: col=%d shot='%s' is_new=%s color=%s"
                % (
                    col,
                    shot.get("shot_name", ""),
                    bool(shot.get("is_new")),
                    _PREVIEW_NEW_SHOT_HEADER_COLOR
                    if shot.get("is_new")
                    else _PREVIEW_EXISTING_SHOT_HEADER_COLOR,
                )
            )
        self._preview_key = key

    def _do_bulk_import_and_v000(self):
        self._do_bulk_import(launch_create_v000=True)

    def _do_bulk_import(self, launch_create_v000=False):
        if not timeline_mod.ensure_sequence_open(self.seq):
            show_warning(self, "Bulk Import", _SEQUENCE_GONE_TEXT)
            return
        self._refresh_tracks()
        self._open_panel(self._tab_widget.currentIndex())
        # Antes de crear los tracks: las claves son las del timeline de ahora.
        selection = [(p, p.selected_items()) for p in sorted(
            self._active_panels(), key=lambda p: p.shot_name.lower())]
        if not selection:
            show_warning(self, "Bulk Import",
                         "None of the shots has anything for the timeline.")
            return
        active = [panel for panel, _items in selection]
        if not _confirm_skipped(
                self, "Bulk Import",
                [line for panel in active for line in panel.skipped_lines()],
                shots=[p.shot_name for p in self.panels if p not in active]):
            return

        project = None
        try:
            project = self.seq.project()
        except Exception:
            pass
        errors, placed_items = [], []
        placed_items_by_shot = {}
        done, failure = [], []  # shots completos; el que fallo y su error

        def run():
            key_map = _create_missing_tracks(self.seq, {
                track_key for _panel, items in selection
                for track_key, _item, _hc, _pc in items
            }, errors)

            def import_shot(panel, selected_items):
                shot_placed_items = placed_items_by_shot.setdefault(panel.shot_name, [])
                duration = panel.master_duration()
                items_by_track = {}
                for track_key, item, color, _preview_task_color in selected_items:
                    items_by_track.setdefault(track_key, []).append((item, color))
                master = _master_frames([item for _tk, item, _hc, _pc in selected_items])
                insert_frame, frames_to_push, _prev, _next = _find_insert_frame(
                    self.seq, panel.shot_name, duration
                )
                # Se coloca en insert_frame y no en el min(tl_in) empujado: ver
                # PASO 1 de ImportShotDialog._do_import.
                effective_frame = insert_frame
                if frames_to_push > 0:
                    timeline_mod.push_clips_right(
                        self.seq, insert_frame, frames_to_push,
                        keep_names=_shot_names_before(self.seq, panel.shot_name),
                    )
                target_bin = bin_mod.find_or_create_shot_bin(self.seq, panel.shot_name)
                _import_bin_only(panel.bin_only_items(), target_bin, errors)
                placements = []
                for old_key, entries in items_by_track.items():
                    offsets = _timeline_offsets(
                        _parse_track_key(old_key)[0], [item for item, _c in entries], master)
                    placements += [(key_map.get(old_key, old_key), offset, item, color)
                                   for offset, (item, color) in zip(offsets, entries)]
                for track_key, offset, item, color in placements:
                    track_label = panel._track_display_from_key(track_key)
                    clip_name = item.get("name") or item.get("version_name") or "?"
                    clip, error = bin_mod.import_item_to_bin(item, target_bin)
                    if error:
                        errors.append("%s / %s (bin): %s" %
                                      (panel.shot_name, clip_name, error))
                        continue
                    try:
                        clip.binItem().setColor(QtGui.QColor(color))
                    except Exception:
                        pass
                    frame_count = tracks_mod.timeline_frames(item)
                    if not frame_count:
                        try:
                            frame_count = tracks_mod.timeline_frames(
                                item, clip.mediaSource().duration())
                        except Exception:
                            frame_count = 0
                    clip_in = effective_frame + offset
                    timeline_item, error = timeline_mod.place_clip_in_timeline(
                        self.seq, clip, track_key, clip_in, frame_count, panel.shot_name,
                        source_in=int(item.get("slate_frames") or 0),
                    )
                    if error:
                        errors.append("%s / %s (%s): %s" %
                                      (panel.shot_name, clip_name, track_label, error))
                    elif timeline_item is not None:
                        if _is_v000_item(item):
                            timeline_item.setEnabled(False)
                            debug_print(
                                "_do_bulk_import: V000 deshabilitado en timeline — %s / %s"
                                % (panel.shot_name, clip_name)
                            )
                        placed_items.append(timeline_item)
                        shot_placed_items.append(timeline_item)

            for panel, selected_items in selection:
                try:
                    import_shot(panel, selected_items)
                except Exception as exc:
                    debug_print(traceback.format_exc(), level="error")
                    failure[:] = [panel.shot_name, exc]
                    break
                done.append(panel.shot_name)
            if placed_items:
                timeline_mod.stretch_burnin(self.seq)
                valid = [item for item in placed_items if item.parentTrack() is not None]
                if valid:
                    self.seq.setInTime(min(int(item.timelineIn()) for item in valid))
                    self.seq.setOutTime(max(int(item.timelineOut()) for item in valid))

        self.import_button.setEnabled(False)
        if hasattr(self, "import_v000_button"):
            self.import_v000_button.setEnabled(False)
        try:
            if project:
                with project.beginUndo("Bulk Import: %d shots" % len(selection)):
                    run()
            else:
                run()
        except Exception as exc:
            debug_print(traceback.format_exc(), level="error")
            failure[:] = failure or [None, exc]
        finally:
            self.import_button.setEnabled(True)
            if hasattr(self, "import_v000_button"):
                self.import_v000_button.setEnabled(True)

        if placed_items:
            tc_in = min(int(item.timelineIn()) for item in placed_items
                        if item.parentTrack() is not None)
            tc_out = max(int(item.timelineOut()) for item in placed_items
                         if item.parentTrack() is not None)
            timeline_mod.set_viewer_to_shot(self.seq, tc_in, tc_out)
        if failure:
            shot, exc = failure
            show_error(self, "Bulk Import", "\n\n".join(_bulk_failure_lines(
                shot, exc, len(placed_items_by_shot.get(shot, [])), done,
                [p.shot_name for p in active if p.shot_name not in done + [shot]]) + errors))
        elif errors:
            show_warning(
                self, "Bulk Import — errores parciales",
                "%d items colocados.\n\n%s" % (len(placed_items), "\n".join(errors)),
            )
        create_targets = []
        if launch_create_v000:
            for panel in active:
                if panel.shot_name not in done:
                    continue
                valid_items = [
                    item
                    for item in placed_items_by_shot.get(panel.shot_name, [])
                    if item.parentTrack() is not None
                ]
                if not valid_items:
                    continue
                shot_tc_in = min(int(item.timelineIn()) for item in valid_items)
                shot_tc_out = max(int(item.timelineOut()) for item in valid_items)
                create_targets.append(
                    {
                        "sequence": self.seq,
                        "shot_root_path": panel.shot_root,
                        "shot_code": panel.shot_name,
                        "timeline_in": shot_tc_in,
                        "timeline_out": shot_tc_out,
                    }
                )

        self.accept()
        if launch_create_v000:
            if create_targets:
                QtCore.QTimer.singleShot(
                    0,
                    lambda payload=create_targets: _launch_create_v000(payload),
                )
            elif not failure:
                _show_tool_message(
                    None,
                    "Bulk Import",
                    "No se importaron shots elegibles para abrir Create v000.",
                )


def _bulk_failure_lines(shot, exc, placed, done, pending):
    """El import se corto en `shot` (None: fuera de los shots). Que quedo hecho."""
    reason = str(exc) or type(exc).__name__
    lines = ["%s could not be imported: %s" % (shot, reason) if shot
             else "The import did not finish: %s" % reason]
    if placed:
        lines.append("Clips of %s already placed on the timeline: %d" % (shot, placed))
    lines.append("Imported: %s" % (", ".join(done) or "none"))
    if pending:
        lines.append("Not imported: %s" % ", ".join(pending))
    return lines


_open_dialogs = []


def _keep_open(dlg):
    """
    Guarda la ventana hasta que se cierra: no tiene padre, y sin una referencia
    PySide la destruye. Es una por ventana: con una sola compartida, abrir un
    segundo Bulk Import hacia desaparecer los dos.
    """
    _open_dialogs.append(dlg)

    def _release(*_args):
        if dlg in _open_dialogs:
            _open_dialogs.remove(dlg)

    dlg.finished.connect(_release)


def _visible_import_dialog_for_shot(shot_name):
    shot_key = (shot_name or "").strip().lower()
    for widget in iter_live_widgets(only_top_level=True):
        if safe_widget_call(widget, "objectName") != "LGA_ImportShotDialog":
            continue
        if not safe_widget_call(widget, "isVisible", False):
            continue
        if widget_property(widget, "shot_name").strip().lower() == shot_key:
            return widget
    return None


def _scan_pool():
    """
    Hilos propios del escaneo. El pool global lo comparten las demas tools, y
    alguna lo deja en dos hilos para toda la sesion: la lectura quedaria en cola.

    Cuelga de la aplicacion y se busca por nombre: cada click ejecuta el script de
    nuevo, y destruir un QThreadPool espera a que terminen sus hilos.
    """
    app = QtCore.QCoreApplication.instance()
    pool = without_gc(app.findChild, QtCore.QThreadPool, _SCAN_POOL_NAME)
    if pool is None:
        pool = QtCore.QThreadPool(app)
        pool.setObjectName(_SCAN_POOL_NAME)
        # Hay un escaneo a la vez; el resto es para los cancelados que aun salen.
        pool.setMaxThreadCount(4)
    return pool


class _ScanSignals(QtCore.QObject):
    # lista de _scan_shots() o None, texto del error o ""
    done = QtCore.Signal(object, str)


class _ScanTask(QtCore.QRunnable):
    def __init__(self, shot_roots, task_folders, reader):
        super(_ScanTask, self).__init__()
        self.shot_roots = shot_roots
        self.task_folders = task_folders
        self.reader = reader
        self.signals = _ScanSignals()
        self.started = threading.Event()
        self.finished = threading.Event()

    def run(self):
        self.started.set()
        found, error = None, ""
        try:
            self.reader.check_cancelled()
            found = _scan_shots(self.shot_roots, self.task_folders, self.reader)
        except scan_mod.ScanCancelled:
            pass
        except Exception as exc:
            error = str(exc) or type(exc).__name__
            debug_print(traceback.format_exc(), level="error")
        try:
            self.signals.done.emit(found, error)
        except RuntimeError:
            pass  # Nuke Studio se esta cerrando y Qt ya destruyo las señales
        finally:
            self.finished.set()


class _ScanWindow(QtWidgets.QDialog):
    """
    Espera del escaneo. Se muestra solo si tarda, y cerrarla cancela.
    on_ready(resultado, hide) corre en el hilo principal, y nunca despues de
    cancelar. hide() saca la espera: va antes de mostrar un cartel.
    """

    def __init__(self, shot_roots, label, on_ready, requested=None):
        super(_ScanWindow, self).__init__(None)
        self.setObjectName(_SCAN_WINDOW_NAME)
        self.setWindowTitle("Import Shot")
        # Que esta ventana sola no mantenga abierto a Nuke Studio.
        self.setAttribute(QtCore.Qt.WA_QuitOnClose, False)
        self.setStyleSheet(Style.FORM)
        self.setMinimumWidth(Metric.DIALOG_MIN_WIDTH)
        self._on_ready = on_ready
        self._closed = False
        # Todas las carpetas del pedido, tambien las que se saltearon.
        self._requested = {_root_key(root) for root in requested or shot_roots}
        self._not_added = []
        self._task = _ScanTask(shot_roots, _task_folders_for_context(), _media_reader())
        self._task.signals.done.connect(self._on_done)
        # Hijo de la ventana: si ella se destruye, el timer tambien.
        self._show_timer = QtCore.QTimer(self)
        self._show_timer.setSingleShot(True)
        self._show_timer.timeout.connect(self._show_if_running)

        layout = QtWidgets.QVBoxLayout(self)
        margin = Metric.WINDOW_MARGIN
        layout.setContentsMargins(margin, margin, margin, margin)
        layout.setSpacing(Metric.SPACING)
        text = QtWidgets.QLabel("Reading the media of %s..." % emphasis(label))
        text.setWordWrap(True)
        layout.addWidget(text)
        progress = QtWidgets.QProgressBar()
        progress.setStyleSheet(Style.PROGRESS)
        progress.setTextVisible(False)
        progress.setRange(0, 0)
        layout.addWidget(progress)
        self._note = QtWidgets.QLabel()
        self._note.setWordWrap(True)
        self._note.setStyleSheet("color: %s;" % Color.WARNING_TEXT)
        self._note.hide()
        layout.addWidget(self._note)
        buttons = QtWidgets.QHBoxLayout()
        buttons.addStretch()
        cancel = QtWidgets.QPushButton("Cancel")
        cancel.setStyleSheet(Style.BTN_SECONDARY)
        cancel.clicked.connect(self.reject)
        buttons.addWidget(cancel)
        layout.addLayout(buttons)
        apply_ui_font(self)

    def start(self):
        # La referencia dura hasta que el worker avisa, aunque se cancele antes.
        _open_dialogs.append(self)
        QtCore.QCoreApplication.instance().aboutToQuit.connect(self._on_quit)
        self.setProperty("scan_running", "1")
        self._show_timer.start(_SCAN_WINDOW_DELAY_MS)
        _scan_pool().start(self._task)

    def note_request(self, shot_roots):
        """
        Otro pedido durante la lectura: no se suma a este, y se dice aca. El mismo
        pedido repetido (un doble click, un drop doble) no necesita texto.
        """
        if shot_roots:
            names = [_get_shot_name_from_folder(root) for root in shot_roots
                     if _root_key(root) not in self._requested]
            if not names:
                return
            self._not_added += [name for name in names if name not in self._not_added]
        count = len(self._not_added)
        if not count:
            text = "You can start another import when this one finishes."
        elif count <= 3:
            text = "Not added to this import: %s. Import again when this one finishes." % (
                ", ".join(self._not_added))
        else:
            text = "%d more shots were not added to this import. " \
                   "Import again when this one finishes." % count
        self._note.setText(text)
        self._note.show()
        self.adjustSize()

    def _show_if_running(self):
        if self._closed:
            return
        self.show()
        self.raise_()
        self.activateWindow()

    def _close_scan(self):
        """El escaneo termino o se cancelo: ya no se muestra ni frena a otro."""
        self._closed = True
        self._show_timer.stop()
        self.setProperty("scan_running", "")

    def reject(self):
        """Cancel, Escape o la X."""
        if not self._closed:
            self._close_scan()
            debug_print("Escaneo cancelado")
            self._task.reader.cancel()
        super(_ScanWindow, self).reject()

    def _on_quit(self):
        self._close_scan()
        self._task.reader.cancel()
        # Los procesos ya estan muertos: el worker sale enseguida. Se lo espera
        # para que no corra Python mientras el interprete se cierra. Si no llego
        # a empezar no hay nada que esperar: al arrancar ve que esta cancelado.
        if self._task.started.is_set():
            self._task.finished.wait(3)

    def _on_done(self, found, error):
        try:
            QtCore.QCoreApplication.instance().aboutToQuit.disconnect(self._on_quit)
        except Exception:
            pass
        try:
            if not self._closed:
                self._close_scan()
                failed = "The shot folders could not be read."
                if not error:
                    failed = "The import window could not be opened."
                    try:
                        # Si ya se veia, sigue a la vista mientras se arma la ventana de import.
                        self._on_ready(found, self.hide)
                    except Exception as exc:
                        error = str(exc) or type(exc).__name__
                        debug_print(traceback.format_exc(), level="error")
                self.accept()
                if error:
                    show_error(None, "Import Shot", "%s\n\n%s" % (failed, error))
        finally:
            # Se suelta en otro evento: destruirla adentro de su propio slot
            # puede cerrar NKS.
            QtCore.QTimer.singleShot(0, lambda: _release_scan_window(self))


def _release_scan_window(window):
    if window in _open_dialogs:
        _open_dialogs.remove(window)


def _root_key(root):
    return root.replace("\\", "/").rstrip("/").lower()


def _scan_in_progress(shot_roots=None):
    """
    Muestra ya la espera del escaneo en curso y la trae al frente. True si habia
    uno. Sin cartel: si el escaneo termina con un modal puesto, la ventana de
    import se abre encima y bloqueada.
    """
    window = _running_scan_window()
    if window is None:
        return False
    for method in ("show", "raise_", "activateWindow"):
        safe_widget_call(window, method)
    window.note_request(shot_roots)
    debug_print("Ya hay un escaneo en curso: no se arranca otro")
    return True


def _sequence_still_open(seq):
    """False si el proyecto de la secuencia se cerro durante el escaneo."""
    try:
        guid = seq.project().guid()
        return any(p.guid() == guid for p in hiero.core.projects())
    except Exception as exc:
        debug_print("_sequence_still_open: %s" % exc, level="warning")
        return False


def _scan_then(seq, shot_roots, label, on_ready, requested=None):
    """
    Escanea en otro hilo y llama on_ready([(input_items, publish_items), ...], hide).
    requested: las carpetas que se pidieron, si se salteo alguna.
    """
    def ready(found, hide):
        if not _sequence_still_open(seq):
            debug_print("Aborted — the project was closed during the scan", level="warning")
            hide()
            show_warning(None, "Import Shot",
                         "The project was closed while the shots were being read.")
            return
        for root, (input_items, publish_items) in zip(shot_roots, found):
            _mark_latest_cg(root, publish_items)
            _trim_render_slates(input_items, publish_items)
        on_ready(found, hide)

    _ScanWindow(shot_roots, label, ready, requested).start()


def _launch_create_v000(shot_targets=None):
    """
    Llama a LGA_NKS_CreateV000.main() tal como lo hace el Edit Panel.
    Se invoca desde QTimer.singleShot(0, ...) para que el diálogo de import
    esté completamente cerrado antes de que CreateV000 abra su ventana.
    """
    try:
        _cv0_key = "LGA_NKS_Edit_Panel_py.LGA_NKS_CreateV000"
        if _cv0_key in sys.modules:
            del sys.modules[_cv0_key]
        _cv0 = importlib.import_module(_cv0_key)
        if hasattr(_cv0, "open_create_v000_dialog"):
            _cv0.open_create_v000_dialog(shot_targets=shot_targets)
        else:
            _cv0.main()
        debug_print("_launch_create_v000: CreateV000 abierto")
    except Exception as exc:
        debug_print("_launch_create_v000: error → %s" % exc, level="warning")


# ══════════════════════════════════════════════════════════════════
#  Entry point
# ══════════════════════════════════════════════════════════════════

def _pick_and_remember_shot_folders():
    """Abre el selector de carpetas y guarda donde quedo navegando el browser."""
    # Reutiliza la ultima carpeta elegida si sigue disponible.
    browser_settings = settings_mod.load_all_settings()
    initial_directory = browser_settings.get("ui", {}).get(
        "last_shot_directory", ""
    )
    if not initial_directory or not Path(initial_directory).is_dir():
        initial_directory = ""

    shot_roots = bulk_mod.pick_shot_folders(initial_directory, parent=None)
    if not shot_roots:
        return []

    shot_root = shot_roots[0].replace("\\", "/")
    browser_dir = ""
    try:
        browser_dir = (bulk_mod.get_last_browser_directory() or "").replace("\\", "/").rstrip("/")
    except Exception as exc:
        debug_print("Browser dir lookup failed: %s" % exc, level="warning")
    if not browser_dir or not Path(browser_dir).is_dir():
        # Fallback robusto: usar parent de la selección si no hubo dato del browser.
        browser_dir = str(Path(shot_root).parent).replace("\\", "/")
    debug_print(
        "Browser dir persist: initial='%s' selected='%s' browser_current='%s'"
        % (initial_directory, shot_root, browser_dir)
    )
    settings_mod.save_all_settings({
        "ui": {
            "last_shot_directory": browser_dir,
        }
    })
    return shot_roots


def main(shot_roots=None):
    """
    Importa uno o varios shots. Sin shot_roots abre el selector de carpetas;
    con shot_roots (las carpetas arrastradas al Edit Panel) usa esas y no toca
    la ultima carpeta del selector, que es del browser.
    """
    debug_print("=== LGA_import_shots start ===")

    if _scan_in_progress(shot_roots):
        return

    seq = hiero.ui.activeSequence()
    if not seq:
        show_warning(
            None, "Import Shot", "No hay sequence activa."
        )
        return

    if shot_roots:
        debug_print("Carpetas recibidas por drop: %s" % list(shot_roots))
    else:
        shot_roots = _pick_and_remember_shot_folders()
    if not shot_roots:
        debug_print("Cancelled — no folder selected")
        return

    shot_roots = [root.replace("\\", "/").rstrip("/") for root in shot_roots]
    shot_root = shot_roots[0]

    if len(shot_roots) > 1:
        seen_names = set()
        skipped = []
        roots, names = [], []
        in_timeline = _timeline_check(seq)
        for root in shot_roots:
            name = _get_shot_name_from_folder(root)
            key = name.lower()
            if key in seen_names or in_timeline(name, root):
                skipped.append(name)
                continue
            seen_names.add(key)
            debug_print("Bulk scan: %s" % root)
            roots.append(root)
            names.append(name)

        if not roots:
            _show_tool_message(
                None, "Bulk Import",
                "Todos los shots seleccionados ya existen en el timeline o estan repetidos."
            )
            return

        _scan_then(
            seq, roots, "%d shots" % len(roots) if len(roots) > 1 else names[0],
            functools.partial(_open_bulk_dialog, seq, roots, names, skipped),
            requested=shot_roots)
        return

    shot_name = _get_shot_name_from_folder(shot_root)
    set_debug_context(shot_name)
    debug_print("Shot root: %s  shot_name: %s" % (shot_root, shot_name))

    existing_dialog = _visible_import_dialog_for_shot(shot_name)
    if existing_dialog:
        _show_tool_message(
            None,
            "Import Shot",
            "Ya hay una ventana de Import Shot abierta para '%s'.\n\n"
            "No se puede abrir otra ventana para el mismo shot." % shot_name,
        )
        existing_dialog.raise_()
        existing_dialog.activateWindow()
        debug_print("Aborted — import dialog already open: %s" % shot_name, level="warning")
        return

    # Verificar si ya existe
    existed = _shot_exists_in_timeline(seq, shot_name, shot_root)
    if existed and not _import_existing_shot(shot_name):
        return

    # Analizar carpeta
    debug_print("Scanning...")
    _scan_then(
        seq, [shot_root], shot_name,
        functools.partial(_open_import_dialog, seq, shot_root, shot_name, existed))


def _import_existing_shot(shot_name):
    """Pregunta si se importa igual un shot que ya esta en el timeline."""
    if _show_shot_exists_confirm(shot_name):
        debug_print("User chose to continue despite existing shot: %s" % shot_name, level="warning")
        return True
    debug_print("Aborted — shot already exists: %s" % shot_name, level="warning")
    return False


def _open_bulk_dialog(seq, roots, names, skipped, found, hide):
    """Abre el Bulk Import con los shots ya escaneados."""
    # Otra ventana pudo importar alguno durante la lectura.
    in_timeline = _timeline_check(seq)
    skipped = list(skipped)
    entries = []
    for root, name, (input_items, publish_items) in zip(roots, names, found):
        if in_timeline(name, root):
            skipped.append(name)
            continue
        max_frames = _shot_frames(
            input_items, _default_import_items(input_items, publish_items)
        ) or 100
        entries.append({
            "shot_root": root,
            "shot_name": name,
            "input_items": input_items,
            "publish_items": publish_items,
            "max_frames": max_frames,
        })
    if not entries:
        hide()
        show_info(None, "Bulk Import",
                  "Nothing left to import: the shots were added to the timeline "
                  "while they were being read.")
        return
    # El timeline se lee ahora: pudo cambiar durante el escaneo.
    placements = bulk_mod.simulate_bulk_layout(
        _collect_timeline_shots(seq), entries
    )["placements"]
    dlg = BulkImportDialog(seq, placements, skipped=skipped)
    _keep_open(dlg)
    dlg.show()
    dlg.raise_()
    dlg.activateWindow()


def _open_import_dialog(seq, shot_root, shot_name, existed, found, hide):
    """Abre la ventana de un shot ya escaneado. existed: ya se pregunto por el."""
    if not existed and _shot_exists_in_timeline(seq, shot_name, shot_root):
        # Aparecio durante la lectura.
        hide()
        if not _import_existing_shot(shot_name):
            return
    input_items, publish_items = found[0]
    debug_print("Found %d input items, %d publish entries" % (
        len(input_items), len(publish_items)))

    # Calcular duracion del plate mas largo para posicionamiento
    # Largo del shot: el plate, o el render mas largo si lo supera (retime).
    # Al importar se recalcula con lo que quedo seleccionado.
    max_frames = _shot_frames(
        input_items, _default_import_items(input_items, publish_items)
    )
    if max_frames == 0:
        max_frames = 100  # fallback si no hay EXR todavia

    insert_frame, frames_to_push, prev_shot_name, next_shot_name = _find_insert_frame(
        seq, shot_name, max_frames)
    debug_print("Insert frame: %d  push: %d  duration: %d  prev='%s'  next='%s'" % (
        insert_frame, frames_to_push, max_frames,
        prev_shot_name or "", next_shot_name or ""))

    # Abrir dialogo (no bloqueante — igual que CreateV000)
    debug_print("Creating ImportShotDialog...")
    try:
        dlg = ImportShotDialog(
            shot_root, shot_name, seq,
            insert_frame, frames_to_push,
            prev_shot_name, next_shot_name,
            input_items, publish_items,
        )
    except Exception as exc:
        debug_print("ImportShotDialog creation failed: %s" % exc, level="error")
        debug_print(traceback.format_exc(), level="error")
        raise
    debug_print("ImportShotDialog created")
    _keep_open(dlg)
    debug_print("ImportShotDialog show...")
    dlg.show()
    dlg.raise_()
    dlg.activateWindow()
    debug_print("ImportShotDialog shown")


if __name__ == "__main__":
    main()
