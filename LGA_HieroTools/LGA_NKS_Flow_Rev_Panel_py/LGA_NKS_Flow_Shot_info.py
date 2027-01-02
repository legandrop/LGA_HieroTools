"""
____________________________________________________________________

  LGA_NKS_Flow_Shot_info v2.12 | Lega

  Imprime informacion del shot y las versiones de la task seleccionada
  (comp, roto o cleanup) en el playhead.

  v2.12: Las imagenes se leen en otro hilo y quedan en memoria. Las versiones que no
         entran en la ventana se arman despues, de a poco. Leer el shot ya no procesa
         eventos en el medio.
  v2.11: No repite carpetas en sys.path en cada click.
  v2.10: La app sale del clip que se muestra y no del timeline (HieroOperations.load).
  v2.09: En client lee la app que tiene el proyecto del timeline, y los
         adjuntos de las notas se piden a esa misma. Si la app todavia no
         sincronizo lo dice, en vez de no abrir nada. Las fechas de ShotSync,
         que vienen en UTC, se muestran en hora local.
  v2.08: ShotSyncRefreshNoteAttachmentsWorker con cancelacion y autoDelete=False,
         guard de doble Shift+Click por nota y limpieza en closeEvent; reporta
         errores reales de refresh_passes/mkdir/descarga vacia, mantiene
         alineados attachment_info y local_attachment_paths y avisa si es partial.
  v2.07: WA_DeleteOnClose en GUIWindow y limpieza de referencias en
         closeEvent; _stop_previous_listener() en setup_debug_logging()
         guardando el QueueListener en logger._lga_queue_listener.
  v2.06: Ventana unica para todas las entradas (boton, Shift+T, Prev/Next
         Rev, fila del Flow Pull), manejada por LGA_NKS_ShotInfoOnReview:
         GUIWindow.reload() reemplaza el contenido de la ventana abierta
         en su lugar. Checkbox "Keep on top" en el pie (prendido por
         defecto, persiste en ShotInfo.ini). WA_ShowWithoutActivating se
         pone ANTES del primer show(): antes iba despues y la ventana igual
         se activaba. Los tooltips pasan al propio (set_custom_tooltip).
  v2.05: main(activate=False) muestra la ventana sin activarla
         (WA_ShowWithoutActivating): la abre el click en una fila del Flow
         Pull y el foco tiene que seguir en el Pull.
  v2.04: Distingue responsables de Viewers leyendo todas las asignaciones
         de la task. Conserva acceso e historial de autores y asignaciones.
  v2.03: La ventana se abre al alto de su contenido. El 900x700 de antes
         deja de ser el tamano fijo y pasa a ser el TOPE: con poco para
         mostrar abria igual a 700 de alto y quedaba casi toda vacia. Si
         el contenido cambia (Task history, thumbnails) el alto lo sigue
         hasta que el usuario la redimensiona a mano. La ubicacion se
         decide aca: centrada, o contra el borde izquierdo cuando la abre
         el flujo de review (main(align_left=True), ver
         LGA_NKS_ShotInfoOnReview).
  v2.02: El proyecto se busca en pipesync.db sin distinguir mayusculas:
         en Client la ruta llega en minuscula (N:/vfx-proja) y la DB
         guarda PROJA, asi que el shot no aparecia.
  v2.01: main() acepta task_name opcional. Si viene, no se resuelve la task
         en el playhead ni se abre el selector: la usa el Flow Pull, que ya
         sabe la task de la fila clickeada (ver LGA_NKS_ShotInfoOnReview).

  v2.00: Se elimina el desvio al Shot Info del Playlist Panel, que se borro
         del repo. En timelines de vendor con usuario Master, Shot Info le
         pasaba el control a un modulo del panel; ahora siempre muestra el
         Shot Info normal.

  v1.99: Shift+Click sobre el thumbnail de una nota fuerza la redescarga de TODOS
         sus attachments desde Flow, corriendo refresh_note_attachments.py de la
         instalacion de PipeSync en un QRunnable (no bloquea la UI de Hiero). La DB
         destino se fija con PIPESYNC_CACHE_DIR segun el contexto: sin eso, en Client
         el script escribia en la base de Studio, donde ese mismo note-id es OTRA nota.
         Solo Windows: en macOS no hay raiz de instalacion confirmada y queda inerte.
  v1.98: La ventana usa la fuente del pack. Con la franja de Task
         history ya en Inter y el resto en la del host, salia mezclada.
  v1.97: SHOT_INFO_QSS migra al modulo de estilo LGA_UI_Style_HieroTools:
         fondos WINDOW/SURFACE, textos TEXT/TEXT_STRONG/TEXT_DIM, bordes y
         scrollbars con tokens, y el header morado de version pasa al violeta
         de la marca (ACCENT). Los colores semanticos de notas (playlist,
         pastilla de attachment, colores de usuario) son data y quedan.
  v1.96: El header interno (shot | task | artistas) se elimina. El titulo de la
         ventana pasa a ser "shot | task"; los artistas quedan solo en Task history.
  v1.95: Task history colapsable (chips + grafico), Assigned then en notas,
         colores atenuados como PipeSync y autores de playlist en amarillo fijo.
         El titulo usa los assignees activos del historial (ya no un solo
         nombre que a veces no era el vigente).
  v1.94: Los colores de autor salen de la DB de PipeSync (tabla flow_users). Se
         eliminan el JSON local, el mapa de colores hardcodeado y el caso
         especial de Nombre Apellido.
  v1.93: Muestra replies de notas como hilos anidados y limita la linea vertical
         al contenedor exterior, sin bordes extra en autor ni contenido.
  v1.92: Project name extraído desde el segmento VFX-NOMBRE del path del archivo
         (con fallback al primer bloque del filename si el path no contiene VFX-).
         Corrige proyectos como PROJALT cuyos shots tienen prefijo PROJA en el filename.
  v1.91: Recupera descripcion de task inicial y texto del header de version.
  v1.90: Wrap de textos sin scroll horizontal y resaltado de comentarios de playlist.
  v1.89: Identacion comentarios, comentarios de playlist, colores de nombres de usuario
  v1.88: UI unificada con la de PipeSync (FlowNotesPopover).
         - Titulo: shot_code | task_type | assignee.
         - Header morado por version con "vNNN | subida X | por Y" y
           "Time logged: Xh/Xd" tomado de task_timelogs.
         - Descripcion con label "Descripcion: (por autor)".
         - Comentarios con separador horizontal y label
           "Comentario: (por autor, fecha a las HH:mm)".
         - Thumbnails 150px con label "Frame N" desde attachment_info.
         - Filtra notas espejo de descripcion (0-300s) y duplicados de content.
         - Fechas formateadas como en DateUtils::formatFriendlyDate.
  v1.87: Filtra notas auto-generadas por PipeSync al subir una version.
         Cuando el usuario sube una version desde PipeSync, se crea un
         comentario con el mismo contenido que la descripcion de la version,
         por el mismo usuario y unos segundos despues. Ese comentario duplicado
         ahora se descarta (umbral configurable, default 120s).
  v1.86: Soporte multi-task. Si el playhead atraviesa clips de varias tasks
         (TASK_EXR_TRACKS), muestra el popover compartido `LGA_NKS_TaskSelectionDialog`
         para que el usuario elija. Antes pedía siempre la task 'comp', así que
         nunca mostraba descripción/notas de roto o cleanup.
  v1.85: Actualizado para usar las clases del adapter para compatibilidad PySide2/6
  v1.84: Actualizado para ser compatible con ambos sistemas de nomenclatura:
         - PROYECTO_SEQ_SHOT_DESC1_DESC2 (5 bloques con descripción)
         - PROYECTO_SEQ_SHOT (3 bloques simplificado)
____________________________________________________________________

"""

import hiero.core
import hiero.ui
import os
import re
import json
import sys
import sqlite3
import subprocess
import gc
import platform
import logging
import queue
import time
from collections import OrderedDict
from datetime import datetime, timezone
from logging.handlers import QueueHandler, QueueListener
from pathlib import Path
# Importar compatibilidad Qt para Hiero Panels
from LGA_NKS_Shared import LGA_QtAdapter_HieroTools as _qt_adapter
from LGA_NKS_Shared.LGA_QtAdapter_HieroTools import QtWidgets, QtGui, QtCore, QShortcut, QApplication

_is_widget_alive = getattr(
    _qt_adapter, "is_widget_alive", lambda widget: widget is not None
)
from LGA_NKS_Shared.LGA_QtAdapter_HieroTools import primary_screen_geometry
from LGA_NKS_Shared.LGA_UI_Style_HieroTools import Color as UIColor
from LGA_NKS_Shared.LGA_UI_Style_HieroTools import apply_ui_font
from LGA_NKS_Shared.LGA_NKS_PipeSyncPaths import get_pipesync_db_path
from LGA_NKS_Shared.LGA_NKS_ContextProfile import (
    get_backend_label,
    get_context_mode,
    is_client_context,
)
from LGA_NKS_Shared.LGA_NKS_ProjectBackend import (
    in_project_scope,
    project_scope,
    resolve_clips_backend,
)
from LGA_NKS_Shared.LGA_NKS_ContextSwitch import subscribe_backend_change
from LGA_NKS_Shared.LGA_NKS_GcPause import pause_gc
from LGA_NKS_Shared.LGA_NKS_MessageBox import show_warning
from LGA_NKS_Shared.LGA_NKS_Flow_Users_Config import load_flow_users
from LGA_NKS_Shared.LGA_NKS_TaskAssignmentHistory import (
    active_at as history_active_at,
    currently_active as history_currently_active,
    load_for_task as load_assignment_history,
)
from LGA_NKS_Shared.LGA_NKS_TaskHistoryBand import build_assignment_history_band

from LGA_NKS_Shared.LGA_UI_Style_HieroTools import Style as UIStyle
from LGA_NKS_Shared.LGA_UI_CustomTooltip_HieroTools import set_custom_tooltip, tooltip_label
import configparser

# Textos de tooltip en un solo lugar (van a pasar a ser bilingues).
_TOOLTIPS = {
    "thumbnail": (
        tooltip_label("Click:") + " abre {name}<sbr/>"
        + tooltip_label("Shift+Click:") + " vuelve a bajar los thumbnails"
    ),
    "assigned_then": (
        "Quién tenía asignada la task cuando se escribió esto.<br>"
        "Solo aparece cuando no son los mismos que ahora."
    ),
    "keep_on_top": (
        "Deja esta ventana arriba de las demás.<br>"
        "Igual no toma el foco: los shortcuts siguen yendo a NKS."
    ),
}

# Estado del checkbox Keep on top, compartido por todas las aperturas.
_SETTINGS_SECTION = "ShotInfoWindow"


def _settings_path():
    if sys.platform.startswith("win"):
        root = os.getenv("APPDATA") or os.path.expanduser("~")
    elif sys.platform == "darwin":
        root = os.path.expanduser("~/Library/Application Support")
    else:
        root = os.path.expanduser("~/.config")
    return Path(root) / "LGA" / "HieroTools" / "ShotInfo.ini"


def load_keep_on_top():
    """Keep on top de la ventana; True si nunca se toco."""
    try:
        cfg = configparser.ConfigParser()
        p = _settings_path()
        if p.exists():
            cfg.read(str(p), encoding="utf-8")
        return cfg.getboolean(_SETTINGS_SECTION, "keep_on_top", fallback=True)
    except Exception:
        return True


def save_keep_on_top(value):
    try:
        p = _settings_path()
        cfg = configparser.ConfigParser()
        if p.exists():
            cfg.read(str(p), encoding="utf-8")
        if not cfg.has_section(_SETTINGS_SECTION):
            cfg.add_section(_SETTINGS_SECTION)
        cfg.set(_SETTINGS_SECTION, "keep_on_top", "true" if value else "false")
        p.parent.mkdir(parents=True, exist_ok=True)
        with open(str(p), "w", encoding="utf-8", newline="\n") as fh:
            cfg.write(fh)
    except Exception as e:
        debug_print(f"No se pudo guardar keep_on_top: {e}")

# Usar directamente las clases del adapter (ya manejan compatibilidad PySide2/6)
Qt = QtCore.Qt
QSize = QtCore.QSize
Signal = QtCore.Signal
QRunnable = QtCore.QRunnable
QThreadPool = QtCore.QThreadPool
QObject = QtCore.QObject
Slot = QtCore.Slot
QFontMetrics = QtGui.QFontMetrics
QKeySequence = QtGui.QKeySequence
QPixmap = QtGui.QPixmap
QCursor = QtGui.QCursor
QWidget = QtWidgets.QWidget
QVBoxLayout = QtWidgets.QVBoxLayout
QHBoxLayout = QtWidgets.QHBoxLayout
QTextEdit = QtWidgets.QTextEdit
QScrollArea = QtWidgets.QScrollArea
QLabel = QtWidgets.QLabel
QFrame = QtWidgets.QFrame
QPushButton = QtWidgets.QPushButton
QSizePolicy = QtWidgets.QSizePolicy
QIcon = QtGui.QIcon
QColor = QtGui.QColor

DEBUG = True
DEBUG_CONSOLE = False
DEBUG_LOG = True

script_start_time = None
debug_log_listener = None


class RelativeTimeFormatter(logging.Formatter):
    """Formatter que incluye tiempo relativo desde el inicio del script."""

    def format(self, record):
        global script_start_time
        if script_start_time is None:
            script_start_time = record.created
        relative_time = record.created - script_start_time
        record.relative_time = f"{relative_time:.3f}s"
        return super().format(record)


def setup_debug_logging(script_name="FlowShotInfo"):
    """Configura el logging para escribir solo en archivo."""
    global debug_log_listener

    log_filename = f"DebugPy_{script_name}.log"
    log_file_path = os.path.join(os.path.dirname(__file__), "..", "logs", log_filename)
    log_file_path = os.path.normpath(log_file_path)

    os.makedirs(os.path.dirname(log_file_path), exist_ok=True)

    logger_name = f"{script_name.lower()}_logger"
    logger = logging.getLogger(logger_name)
    # Antes de vaciar el archivo: el escritor anterior todavia puede tener lineas.
    _stop_previous_listener(logger, debug_log_listener)

    try:
        with open(log_file_path, "w", encoding="utf-8") as handle:
            handle.write(f"Fecha: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
    except Exception:
        pass

    logger.setLevel(logging.DEBUG)
    logger.propagate = False

    if logger.handlers:
        logger.handlers.clear()

    file_handler = logging.FileHandler(log_file_path, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    formatter = RelativeTimeFormatter("[%(relative_time)s] %(message)s")
    file_handler.setFormatter(formatter)

    log_queue = queue.Queue()
    queue_handler = QueueHandler(log_queue)
    queue_handler.setLevel(logging.DEBUG)
    logger.addHandler(queue_handler)

    debug_log_listener = QueueListener(
        log_queue, file_handler, respect_handler_level=True
    )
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


debug_logger = setup_debug_logging(script_name="FlowShotInfo")


def debug_print(*message, level="info"):
    """Loggea por defecto a archivo y opcionalmente a consola."""
    global script_start_time

    msg = " ".join(str(arg) for arg in message)

    if DEBUG and DEBUG_LOG:
        if script_start_time is None:
            script_start_time = time.time()
        if level == "debug":
            debug_logger.debug(msg)
        elif level == "warning":
            debug_logger.warning(msg)
        elif level == "error":
            debug_logger.error(msg)
        else:
            debug_logger.info(msg)

    if DEBUG and DEBUG_CONSOLE:
        if script_start_time is None:
            script_start_time = time.time()
        relative_time = time.time() - script_start_time
        print(f"[{relative_time:.3f}s] {msg}")

# Importar utilidades de naming desde shareds de dominio Flow
flow_shared_dir = Path(__file__).parent.parent / "LGA_NKS_Shared"
if str(flow_shared_dir) not in sys.path:
    sys.path.insert(0, str(flow_shared_dir))
from LGA_NKS_Flow_NamingUtils import (
    extract_shot_code,
    extract_project_name,
    extract_project_name_from_path,
    clean_base_name,
)

# Importar módulo utilitario para obtener clips
utils_path = Path(__file__).parent.parent / "LGA_NKS_Shared"
HAS_CLIP_UTILS = False
if utils_path.exists():
    try:
        if str(utils_path) not in sys.path:
            sys.path.insert(0, str(utils_path))
        from LGA_NKS_Shared.LGA_NKS_GetClip import get_clip_to_process, get_selected_clips
        from LGA_NKS_Shared import LGA_NKS_GetClip as clip_utils
        from LGA_NKS_Shared.LGA_NKS_TaskSelectionDialog import (
            resolve_task_at_playhead,
            track_for_task,
        )
        HAS_CLIP_UTILS = True
    except ImportError as e:
        debug_print(f"Error importando módulo LGA_NKS_GetClip: {e}")


# Umbral (en segundos) para considerar que una nota fue auto-generada al subir
# una version desde PipeSync. Si la nota tiene mismo autor y mismo contenido
# que la descripcion de la version, y se creo dentro de este umbral, se descarta.
VERSION_DUPLICATE_NOTE_WINDOW_SECONDS = 600


# --------------------------------------------------------------------------- #
# Paleta y QSS. Era un port directo de PipeSync 2 (mainwindow.cpp +
# flow_notes.qss); ahora los valores salen del modulo de estilo compartido
# (LGA_UI_Style_HieroTools) para que la ventana se lea como el resto del pack.
# Fondos con la jerarquia del pack (WINDOW abajo, SURFACE para las cajas, sin
# invertirla como hacia el port) y el header de version en el violeta de la
# marca (ACCENT). Los colores SEMANTICOS de notas quedan a mano: el amarillo
# de playlist y la pastilla ambar de attachment son informacion, no estilo.
COLORS = {
    "bg_principal": UIColor.WINDOW,  # sin uso en el QSS; se conserva la clave
    "bg_popover": UIColor.WINDOW,
    "bg_version_container": UIColor.SURFACE,
    "bg_version_header": UIColor.ACCENT,
    "bg_task_history": UIColor.SURFACE,
    "border_principal": UIColor.BORDER,
    "border_strong": UIColor.BORDER_STRONG,
    "border_hover": UIColor.BORDER_HOVER,
    "hover_bg": UIColor.SURFACE_HOVER,
    # Scrollbars: mismo mapa que Style.SCROLLBAR (track al fondo de la
    # ventana, manija en BORDER_STRONG). Las del Task history van sobre la
    # caja SURFACE, asi que su track usa ese fondo.
    "scroll_track": UIColor.WINDOW,
    "scroll_handle": UIColor.BORDER_STRONG,
    "scroll_handle_hover": UIColor.BORDER_HOVER,
    "chip_scroll_track": UIColor.SURFACE,
    "txt_principal": UIColor.TEXT,
    # Los tres siguientes viven SOLO en el header de version, que ahora es
    # ACCENT: el numero fuerte va en el blanco sobre acento.
    "txt_principal_strong": UIColor.TEXT_ON_COLOR,
    "txt_secundario": UIColor.TEXT,
    "txt_subtle": UIColor.TEXT_STRONG,
    "txt_desc_title": UIColor.TEXT_STRONG,
    "txt_desc_meta": UIColor.TEXT,
    "txt_body": UIColor.TEXT,
    "txt_dim": UIColor.TEXT_DIM,
    # --- data semantica: NO migrar -----------------------------------------
    "txt_playlist": "#ffcc33",
    "attachment_label_bg": "#2D2A26",
    "attachment_label_fg": "#8B7355",
}

SHOT_INFO_QSS = """
QWidget#flowNotesContentWidget {
    background-color: %(bg_popover)s;
}
QWidget#flowShotInfoFooter {
    background-color: %(bg_popover)s;
    border-top: 1px solid %(border_principal)s;
}
QWidget#flowNotesHeaderWidget {
    background-color: %(bg_popover)s;
    border-bottom: 1px solid %(border_principal)s;
}
QLabel#flowNotesTitle {
    color: %(txt_principal)s;
    font-family: "Segoe UI", "Inter", Arial, Helvetica, sans-serif;
    font-weight: 500;
    font-size: 18px;
    background-color: transparent;
}
QLabel#flowTaskDescription {
    background-color: transparent;
    border: none;
    font-size: 14px;
    padding: 0px;
    margin: 0px;
}
QScrollArea#flowNotesScrollArea {
    background-color: transparent;
    border: none;
}
QWidget#flowNotesScrollContent {
    background-color: transparent;
}
QScrollArea#flowNotesScrollArea QScrollBar:vertical {
    background-color: %(scroll_track)s; width: 8px; margin: 0px; border-radius: 4px;
}
QScrollArea#flowNotesScrollArea QScrollBar::handle:vertical {
    background-color: %(scroll_handle)s; min-height: 30px; border-radius: 4px;
}
QScrollArea#flowNotesScrollArea QScrollBar::handle:vertical:hover {
    background-color: %(scroll_handle_hover)s;
}
QScrollArea#flowNotesScrollArea QScrollBar::add-line:vertical,
QScrollArea#flowNotesScrollArea QScrollBar::sub-line:vertical {
    height: 0px; background: none;
}
QWidget#flowVersionContainer {
    background-color: %(bg_version_container)s;
    border: 1px solid %(border_principal)s;
    border-radius: 6px;
}
QWidget#flowVersionHeader {
    background-color: %(bg_version_header)s;
    border-top-left-radius: 6px;
    border-top-right-radius: 6px;
}
QLabel#flowVersionInfo {
    background-color: transparent; font-size: 14px; font-weight: 500;
}
QLabel#flowVersionTimeLogged {
    background-color: transparent; font-size: 13px; font-weight: 400;
}
QLabel#flowVersionDescriptionTitle,
QLabel#flowVersionDescriptionContent {
    background-color: transparent; font-size: 14px; border: none; padding: 4px 0px;
}
QWidget#flowVersionCommentsContainer {
    background-color: transparent; border-radius: 4px;
}
QWidget#flowVersionComment { background-color: transparent; }
QWidget#flowVersionCommentReply {
    border-left: 2px solid %(border_hover)s;
    background-color: transparent;
}
QFrame#flowCommentSeparator {
    color: %(border_principal)s;
    background-color: %(border_principal)s;
    border: none; max-height: 1px;
}
QLabel#flowVersionCommentHeader {
    background-color: transparent; padding-top: 4px;
    font-size: 14px; font-weight: 400;
}
QLabel#flowVersionCommentContent {
    background-color: transparent; color: %(txt_body)s; font-size: 14px;
    border: none; padding: 0; margin: 0;
}
QLabel#flowVersionCommentAttachment {
    color: %(attachment_label_fg)s;
    background-color: %(attachment_label_bg)s;
    border-radius: 0px; font-size: 13px;
}
QPushButton#flowVersionCommentThumbnail {
    border: 2px solid %(border_strong)s; border-radius: 8px;
    background-color: transparent; padding: 2px;
}
QPushButton#flowVersionCommentThumbnail:hover {
    border-color: %(border_hover)s; background-color: %(hover_bg)s;
}
QWidget#flowTaskHistory {
    background-color: %(bg_task_history)s;
    border: 1px solid %(border_principal)s;
    border-radius: 6px;
}
QLabel#flowTaskHistoryTitle {
    background-color: transparent; font-size: 13px; border: none; padding: 0px;
}
QLabel#flowTaskHistoryChevron {
    background-color: transparent; border: none; padding: 0px;
}
QWidget#flowTaskHistoryHeader,
QWidget#flowTaskHistoryToggle {
    background-color: transparent;
}
QScrollArea#flowTaskHistoryChipsScroll,
QScrollArea#flowTaskHistoryChipsScroll > QWidget#qt_scrollarea_viewport {
    background: transparent; border: none;
}
QWidget#flowTaskHistoryChips { background-color: transparent; }
QWidget#flowTaskHistoryChip { background-color: transparent; }
QLabel#flowTaskHistoryChipName,
QLabel#flowTaskHistoryChipDot {
    background-color: transparent; border: none;
}
QWidget#flowTaskHistoryChipsBarRow { background-color: transparent; }
QScrollBar#flowTaskHistoryChipsBar {
    background-color: %(chip_scroll_track)s; height: 10px; margin: 0px; border: none;
}
QScrollBar#flowTaskHistoryChipsBar::handle {
    background-color: %(scroll_handle)s; border-radius: 3px; min-width: 20px; margin: 2px;
}
QScrollBar#flowTaskHistoryChipsBar::handle:hover { background-color: %(scroll_handle_hover)s; }
QScrollBar#flowTaskHistoryChipsBar::add-line,
QScrollBar#flowTaskHistoryChipsBar::sub-line {
    width: 0px; height: 0px; background: none; border: none;
}
QScrollBar#flowTaskHistoryChipsBar::add-page,
QScrollBar#flowTaskHistoryChipsBar::sub-page {
    background: none; border: none;
}
QScrollArea#flowTaskHistoryScroll,
QScrollArea#flowTaskHistoryScroll > QWidget#qt_scrollarea_viewport {
    background: transparent; border: none;
}
QScrollArea#flowTaskHistoryScroll QScrollBar:horizontal {
    background-color: %(chip_scroll_track)s; height: 10px; margin: 0px; border: none;
}
QScrollArea#flowTaskHistoryScroll QScrollBar::handle:horizontal {
    background-color: %(scroll_handle)s; border-radius: 3px; min-width: 20px; margin: 2px;
}
QScrollArea#flowTaskHistoryScroll QScrollBar::handle:horizontal:hover {
    background-color: %(scroll_handle_hover)s;
}
QScrollArea#flowTaskHistoryScroll QScrollBar::add-line,
QScrollArea#flowTaskHistoryScroll QScrollBar::sub-line {
    width: 0px; height: 0px; background: none; border: none;
}
QWidget#flowTaskHistoryNodes { background-color: transparent; }
QWidget#flowTaskHistoryNode { background-color: transparent; }
QLabel#flowTaskHistoryName {
    background-color: transparent; font-size: 12px; font-weight: 600; border: none;
}
QLabel#flowTaskHistoryRange {
    background-color: transparent; color: %(txt_dim)s; font-size: 11px; border: none;
}
QLabel#flowTaskHistoryDays {
    background-color: transparent; color: %(txt_dim)s; font-size: 11px; border: none;
}
QLabel#flowAssignedThen {
    background-color: transparent; border: none; padding: 0px; margin: 0px;
}
""" % COLORS


# --------------------------------------------------------------------------- #
# Formato de fechas (port de DateUtils::formatFriendlyDate de PipeSync 2)
# --------------------------------------------------------------------------- #
_MONTHS_SHORT = {
    1: "Ene", 2: "Feb", 3: "Mar", 4: "Abr", 5: "May", 6: "Jun",
    7: "Jul", 8: "Ago", 9: "Sep", 10: "Oct", 11: "Nov", 12: "Dic",
}


def _format_friendly_date(dt, include_time=False):
    """Reproduce DateUtils::formatFriendlyDate del PipeSync C++."""
    if dt is None:
        return "Fecha desconocida"
    if dt.tzinfo:
        dt = dt.astimezone()  # ShotSync guarda la hora en UTC
    today = datetime.now().date()
    date_day = dt.date()
    days_diff = (today - date_day).days

    if days_diff > 0:
        if days_diff == 1:
            out = "Ayer"
        elif days_diff <= 15:
            out = f"Hace {days_diff} dias"
        elif date_day.year == today.year:
            out = f"{date_day.day} {_MONTHS_SHORT[date_day.month]}"
        else:
            out = f"{date_day.day} {_MONTHS_SHORT[date_day.month]} {date_day.year % 100}"
    elif days_diff == 0:
        out = "Hoy"
    else:
        d = -days_diff
        if d == 1:
            out = "Manana"
        elif d == 2:
            out = "Pasado manana"
        elif d <= 15:
            out = f"Dentro de {d} dias"
        elif date_day.year == today.year:
            out = f"{date_day.day} {_MONTHS_SHORT[date_day.month]}"
        else:
            out = f"{date_day.day} {_MONTHS_SHORT[date_day.month]} {date_day.year % 100}"

    if include_time:
        out += f" a las {dt.strftime('%H:%M')}"
    return out


def _format_logged_time(minutes):
    """Reproduce el formato de Time logged de PipeSync (8h = 1 dia)."""
    if not minutes or minutes <= 0:
        return ""
    days = minutes / (8.0 * 60.0)
    if days >= 1.0:
        return f"{days:.1f}d"
    hours = minutes / 60.0
    return f"{hours:.1f}h"


def _html_escape(text):
    return (
        (text or "")
        .replace("&", "&amp;")
        .replace("<", "&lt;")
        .replace(">", "&gt;")
    )


# --------------------------------------------------------------------------- #
# Colores de autores en notas (port de ShotCard_UI.cpp)
# --------------------------------------------------------------------------- #
_USER_COLOR_UNKNOWN = "#d6c94a"
_PLAYLIST_AUTHOR_COLOR = "#d6c94a"  # fijo; NO pasa por el mix atenuador
_ASSIGNEE_NEUTRAL_BG = QColor("#3C3C3C")
# Mismo mix que kAssigneeHistoryColorMix de PipeSync (chips/nodos + autores).
_ASSIGNEE_HISTORY_COLOR_MIX = 0.55


def _load_user_colors():
    """
    Colores de usuario desde la DB de PipeSync (tabla flow_users).

    Antes esto leia LGA_NKS_Flow_Users.json y ademas tenia un mapa hardcodeado de
    respaldo con los mismos colores que el C++ de PipeSync. Las tres copias se
    desincronizaron entre si. Ahora hay una sola fuente y no hay fallback: sin datos,
    los autores salen en amarillo (_USER_COLOR_UNKNOWN) y eso se ve.
    """
    colors = {}
    try:
        for user in load_flow_users(assignable_only=False):
            hex_color = (user.get("color") or "").strip()
            if not hex_color.startswith("#"):
                continue
            name = (user.get("name") or "").strip()
            wasabi = (user.get("wasabi_user") or "").strip()
            if name:
                colors[name.casefold()] = hex_color
            if wasabi:
                colors[wasabi.casefold()] = hex_color
    except Exception as exc:
        debug_print(f"Error cargando usuarios desde PipeSync: {exc}", level="warning")
    return colors


# Cargar una sola vez al importar el modulo y refrescar al cambiar de backend
_USER_COLORS = _load_user_colors()


def _refresh_user_colors(_backend=None):
    """Recarga los colores de usuario cuando cambia el backend (PipeSync <-> ShotSync)."""
    global _USER_COLORS
    _USER_COLORS = _load_user_colors()


subscribe_backend_change(_refresh_user_colors, key="shot_info_user_colors")


def start_session():
    """Deja el modulo como recien cargado: log de cero, colores al dia y sin ventana."""
    global debug_logger, script_start_time, window
    debug_logger = setup_debug_logging(script_name="FlowShotInfo")
    script_start_time = None
    window = None
    _refresh_user_colors()


def _get_user_readable_color(user_name):
    """Color legible para fondo oscuro (sin atenuar). Port de getAssigneeReadableTextColor."""
    if not user_name:
        return QColor(_USER_COLOR_UNKNOWN)
    normalized = user_name.strip().casefold()
    base_hex = _USER_COLORS.get(normalized)
    if not base_hex:
        return QColor(_USER_COLOR_UNKNOWN)
    color = QColor(base_hex)
    if not color.isValid():
        return QColor(_USER_COLOR_UNKNOWN)
    for _ in range(50):
        brightness = (color.red() * 299 + color.green() * 587 + color.blue() * 114) // 1000
        if brightness >= 155:
            break
        color = color.lighter(118)
        if color.red() >= 245 and color.green() >= 245 and color.blue() >= 245:
            break
    return color


def _blend_assignee_color(user_color, mix=_ASSIGNEE_HISTORY_COLOR_MIX):
    """Mezcla hacia el neutro #3C3C3C. Port de blendAssigneeColor()."""
    clamped = max(0.0, min(1.0, float(mix)))
    if not user_color or not user_color.isValid() or clamped <= 0.0:
        return QColor(_ASSIGNEE_NEUTRAL_BG)
    if clamped >= 1.0:
        return QColor(user_color)

    def lerp(base, target):
        return int(round(base + (target - base) * clamped))

    n = _ASSIGNEE_NEUTRAL_BG
    return QColor(
        lerp(n.red(), user_color.red()),
        lerp(n.green(), user_color.green()),
        lerp(n.blue(), user_color.blue()),
    )


def _get_history_accent_color(user_name):
    """Acento atenuado para Task history y nombres de autor en notas."""
    return _blend_assignee_color(_get_user_readable_color(user_name))


def _get_user_text_color(user_name):
    """Color CSS atenuado para autores (port de userColorSpan / history accent)."""
    return _get_history_accent_color(user_name).name()


def _user_name_span(user_name):
    """Nombre de usuario coloreado como <span> HTML (port de userColorSpan() de C++)."""
    safe = _html_escape((user_name or "").strip())
    if not safe:
        return ""
    return f"<span style='color: {_get_user_text_color(user_name)};'>{safe}</span>"


def _playlist_author_span(user_name):
    """Autor de nota from_playlist: amarillo fijo, sin mix."""
    safe = _html_escape((user_name or "").strip())
    if not safe:
        return ""
    return f"<span style='color: {_PLAYLIST_AUTHOR_COLOR};'>{safe}</span>"


def _playlist_meta_span(playlist_name):
    """Texto HTML para metadata de comentarios que vienen desde una playlist."""
    safe_name = _html_escape((playlist_name or "").strip())
    playlist_word = (
        f"<span style='color: {COLORS['txt_playlist']}; font-weight: 800;'>playlist</span>"
    )
    if safe_name:
        return f"{playlist_word}: {safe_name}"
    return playlist_word


def _assigned_then_html(spans, moment):
    """HTML 'Assigned then:' si los de ese momento != los de hoy. Port C++."""
    if not spans or moment is None:
        return ""
    then = history_active_at(spans, moment)
    if not then:
        return ""
    now = sorted(history_currently_active(spans))
    then_sorted = sorted(then)
    if now == then_sorted:
        return ""
    k_max = 3
    shown = [_user_name_span(n) for n in then[:k_max]]
    names = ", ".join(shown)
    if len(then) > k_max:
        names += f"<span style='color: {UIColor.TEXT_DIM};'> +{len(then) - k_max}</span>"
    return (
        f"<span style='color: {UIColor.TEXT_DIM}; font-size: 12px;'>Assigned then:&nbsp;</span>"
        f"<span style='font-size: 12px;'>{names}</span>"
    )


def _parse_pipesync_datetime(value):
    """Parsea las fechas de las bases locales y devuelve un datetime con tzinfo, o None.

    PipeSync guarda 'YYYY-MM-DD HH:MM:SS-03:00' y ShotSync 'YYYY-MM-DDTHH:MM:SSZ'.
    """
    if not value:
        return None
    if isinstance(value, datetime):
        return value if value.tzinfo else value.replace(tzinfo=timezone.utc)
    text = str(value).strip()
    if not text:
        return None
    # Antes de Python 3.11 fromisoformat no acepta ni el espacio ni la 'Z'.
    iso = text.replace(" ", "T", 1).replace("Z", "+00:00")
    try:
        dt = datetime.fromisoformat(iso)
    except ValueError:
        try:
            dt = datetime.strptime(text[:19], "%Y-%m-%d %H:%M:%S")
        except ValueError:
            return None
    if dt.tzinfo is None:
        dt = dt.replace(tzinfo=timezone.utc)
    return dt


def _is_version_upload_duplicate_note(note, version_description, version_created_by, version_created_on):
    """Detecta si una nota es la auto-generada por PipeSync al subir la version.

    Se considera duplicada cuando:
    - Mismo autor que la version.
    - Contenido (trim) igual a la descripcion de la version.
    - Fecha dentro de VERSION_DUPLICATE_NOTE_WINDOW_SECONDS respecto de la version.
    """
    note_user = (note["created_by"] or "").strip()
    version_user = (version_created_by or "").strip()
    if not note_user or note_user != version_user:
        return False

    note_text = (note["content"] or "").strip()
    desc_text = (version_description or "").strip()
    if not note_text or not desc_text or note_text != desc_text:
        return False

    note_dt = _parse_pipesync_datetime(note["created_on"])
    version_dt = _parse_pipesync_datetime(version_created_on)
    if not note_dt or not version_dt:
        # Si falta fecha pero coinciden autor y contenido, lo tratamos como duplicado.
        return True

    delta = abs((note_dt - version_dt).total_seconds())
    return delta <= VERSION_DUPLICATE_NOTE_WINDOW_SECONDS


def extract_frame_from_filename(filename):
    """
    Extrae el numero de frame de un nombre de archivo de attachment.
    Los archivos siguen el patron: {shot_name}_{task_name}_v{version_number}_{frame_number}[_{counter}].{extension}
    Retorna el numero de frame o "---" si no encuentra
    """
    try:
        # Obtener solo el nombre sin extension
        name_without_ext = os.path.splitext(os.path.basename(filename))[0]
        debug_print(f"Extrayendo frame de: {name_without_ext}")

        # Separar por guiones bajos
        parts = name_without_ext.split("_")

        # Patron 1: Buscar despues de v{numero} debe venir el frame
        for i, part in enumerate(parts):
            if part.lower().startswith("v") and len(part) > 1 and part[1:].isdigit():
                # Encontramos la version, el siguiente elemento deberia ser el frame
                if i + 1 < len(parts) and parts[i + 1].isdigit():
                    frame_number = parts[i + 1]
                    debug_print(f"Frame encontrado (patron v_frame): {frame_number}")
                    return frame_number

        # Patron 2: Buscar cualquier parte que sea solo numeros y tenga 2-4 digitos (frame range tipico)
        for part in parts:
            if part.isdigit() and 2 <= len(part) <= 4:
                debug_print(f"Frame encontrado (patron numerico): {part}")
                return part

        # Patron 3: Buscar numeros al final del nombre
        if parts and parts[-1].isdigit():
            debug_print(f"Frame encontrado (final): {parts[-1]}")
            return parts[-1]

        debug_print("No se encontro numero de frame en el nombre del archivo")
        return "---"

    except Exception as e:
        debug_print(f"Error al extraer frame: {e}")
        return "---"


class ThumbnailWidget(QLabel):
    """Widget personalizado para mostrar un thumbnail clickeable"""

    def __init__(self, image_path, thumbnail_size=80):
        super().__init__()
        self.image_path = image_path
        self.thumbnail_size = thumbnail_size
        self.original_pixmap = None
        self.load_image()
        self.update_size()
        self.setAlignment(Qt.AlignCenter)
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setStyleSheet(
            f"""
            QLabel {{
                border: 0px solid {UIColor.BORDER_STRONG};
                background-color: {UIColor.SURFACE_RAISED};
                margin: 2px;
                padding: 2px;
            }}
            QLabel:hover {{
                border: 0px solid {UIColor.ACCENT_HOVER};
            }}
        """
        )

    def load_image(self):
        """Carga la imagen original"""
        try:
            if os.path.exists(self.image_path):
                self.original_pixmap = QPixmap(self.image_path)
                if self.original_pixmap.isNull():
                    debug_print(f"No se pudo cargar la imagen: {self.image_path}")
                    self.create_placeholder()
            else:
                debug_print(f"Archivo de imagen no existe: {self.image_path}")
                self.create_placeholder()
        except Exception as e:
            debug_print(f"Error al cargar imagen {self.image_path}: {e}")
            self.create_placeholder()

    def create_placeholder(self):
        """Crea un pixmap de placeholder"""
        self.original_pixmap = QPixmap(self.thumbnail_size, self.thumbnail_size)
        self.original_pixmap.fill(Qt.gray)

    def update_size(self):
        """Actualiza el tamaño del thumbnail manteniendo la relación de aspecto"""
        if self.original_pixmap and not self.original_pixmap.isNull():
            scaled_pixmap = self.original_pixmap.scaled(
                self.thumbnail_size,
                self.thumbnail_size,
                Qt.KeepAspectRatio,
                Qt.SmoothTransformation,
            )
            self.setPixmap(scaled_pixmap)
            self.setFixedSize(
                self.thumbnail_size + 4, self.thumbnail_size + 4
            )  # +4 for border and padding

    def mousePressEvent(self, event):
        """Maneja el evento de clic del mouse para abrir la imagen"""
        if event.button() == Qt.LeftButton:
            debug_print(f"Abriendo imagen: {self.image_path}")
            try:
                if platform.system() == "Windows":
                    os.startfile(self.image_path)
                elif platform.system() == "Darwin":  # macOS
                    subprocess.Popen(["open", self.image_path])
                else:  # Linux
                    subprocess.Popen(["xdg-open", self.image_path])
            except Exception as e:
                debug_print(f"Error al abrir imagen: {e}")
        super().mousePressEvent(event)


class ThumbnailContainerWidget(QWidget):
    """Widget contenedor que incluye thumbnail y frame number"""

    def __init__(self, image_path, thumbnail_size=80):
        super().__init__()
        self.image_path = image_path
        self.thumbnail_size = thumbnail_size
        self.setup_ui()

    def setup_ui(self):
        """Configura la interfaz del contenedor"""
        layout = QVBoxLayout(self)
        layout.setSpacing(2)
        layout.setContentsMargins(2, 2, 2, 2)

        # Thumbnail principal
        self.thumbnail = ThumbnailWidget(self.image_path, self.thumbnail_size)
        layout.addWidget(self.thumbnail, alignment=Qt.AlignCenter)

        # Label de frame number
        frame_number = extract_frame_from_filename(self.image_path)
        self.frame_label = QLabel(f"f{frame_number}")
        self.frame_label.setStyleSheet(
            f"color: {UIColor.TEXT}; font-size: 10px; background-color: transparent;"
        )
        self.frame_label.setAlignment(Qt.AlignCenter)
        layout.addWidget(self.frame_label, alignment=Qt.AlignCenter)


_THUMBNAIL_WIDTH = 150
# Thumbnails ya achicados, por (ruta, fecha, tamano del archivo): si el adjunto
# se vuelve a bajar, la clave cambia. Cada uno pesa unos 50 KB.
_THUMBNAIL_CACHE = OrderedDict()
_THUMBNAIL_CACHE_MAX = 300
# Un QRunnable sin autoDelete no se puede soltar mientras corre.
_LIVE_LOADERS = []


def _thumbnail_key(path):
    try:
        info = os.stat(path)
        return (path, info.st_mtime_ns, info.st_size)
    except OSError:
        return (path, 0, 0)


def _remember_thumbnail(key, pixmap):
    _THUMBNAIL_CACHE[key] = pixmap
    _THUMBNAIL_CACHE.move_to_end(key)
    while len(_THUMBNAIL_CACHE) > _THUMBNAIL_CACHE_MAX:
        _THUMBNAIL_CACHE.popitem(last=False)


def _read_thumbnail(path):
    """QImage achicada, apta para otro hilo. Los mismos pasos que hacia QPixmap."""
    image = QtGui.QImage(path)
    if image.isNull():
        return image
    image = image.convertToFormat(
        QtGui.QImage.Format_ARGB32_Premultiplied
        if image.hasAlphaChannel()
        else QtGui.QImage.Format_RGB32
    )
    return image.scaledToWidth(_THUMBNAIL_WIDTH, Qt.SmoothTransformation)


def _expected_thumbnail_size(path):
    """Tamano que va a tener el thumbnail, leyendo solo el encabezado; None si no se sabe."""
    size = QtGui.QImageReader(path).size()
    if not size.isValid() or size.width() <= 0:
        return None
    return QSize(
        _THUMBNAIL_WIDTH, int(size.height() * (_THUMBNAIL_WIDTH / size.width()) + 0.5)
    )


class ThumbnailLoaderSignals(QObject):
    """Vive en el hilo principal. Mientras trabaja el otro hilo el recolector esta en
    pausa: si corriera alla, destruiria widgets fuera del hilo principal."""

    loaded = Signal(object, object)  # clave, QImage
    done = Signal()

    def __init__(self):
        super(ThumbnailLoaderSignals, self).__init__()
        self.finished = False
        self._resume_gc = pause_gc()
        self.done.connect(self.release, Qt.QueuedConnection)

    @Slot()
    def release(self):
        self.finished = True
        gc.collect(0)  # aca, y no en el otro hilo, que todavia esta saliendo de run()
        self._resume_gc()


class ThumbnailLoader(QRunnable):
    """Lee y achica thumbnails fuera del hilo principal, de a uno y en orden."""

    def __init__(self, keys):
        super(ThumbnailLoader, self).__init__()
        self.setAutoDelete(False)
        self._cancelled = False
        self.keys = keys
        self.signals = ThumbnailLoaderSignals()

    def cancel(self):
        self._cancelled = True

    @Slot()
    def run(self):
        try:
            for key in self.keys:
                if self._cancelled:
                    return
                try:
                    image = _read_thumbnail(key[0])
                except Exception:
                    image = QtGui.QImage()  # recuadro gris, y no se vuelve a pedir
                if self._cancelled:
                    return
                self.signals.loaded.emit(key, image)
        except RuntimeError:
            pass  # Nuke se esta cerrando y las senales ya no existen
        finally:
            try:
                self.signals.done.emit()
            except RuntimeError:
                pass


class ThumbnailButton(QPushButton):
    """QPushButton que muestra un thumbnail de imagen y lo abre al hacer clic.

    Shift+Click no abre la imagen: dispara `refresh_callback(note_db_id)` para
    forzar la redescarga de los attachments de la nota desde Flow.
    """

    def __init__(self, image_path, parent=None, note_db_id=None, refresh_callback=None):
        super().__init__(parent)
        self.image_path = image_path
        self.note_db_id = note_db_id
        self.refresh_callback = refresh_callback
        self.setObjectName("flowVersionCommentThumbnail")
        self.setCursor(QCursor(Qt.PointingHandCursor))
        self.setFlat(True)

        # Si no esta en la memoria, el boton nace con su tamano final y vacio, y
        # la ventana le trae la imagen de otro hilo (_load_waiting_thumbnails).
        self.image_key = _thumbnail_key(image_path)
        self.waiting = False
        pix = _THUMBNAIL_CACHE.get(self.image_key)
        size = None if pix is not None else _expected_thumbnail_size(image_path)
        if size is not None:
            self.waiting = True
            self.setFixedSize(size)
        else:
            if pix is None:
                pix = QPixmap.fromImage(_read_thumbnail(image_path))
            self.show_pixmap(pix)
        set_custom_tooltip(
            self, _TOOLTIPS["thumbnail"].format(name=os.path.basename(image_path))
        )
        self.clicked.connect(self._open_image)

    def show_pixmap(self, pix):
        self.waiting = False
        if pix.isNull():
            pix = QPixmap(_THUMBNAIL_WIDTH, 80)
            pix.fill(QColor(UIColor.SURFACE_RAISED))
        else:
            _remember_thumbnail(self.image_key, pix)
        # El tamano fijo va primero: asi el icono no vuelve a pedir layout.
        self.setFixedSize(pix.size())
        self.setIcon(QIcon(pix))
        self.setIconSize(pix.size())

    def mousePressEvent(self, event):
        # Shift+Click: forzar refresh de attachments en vez de abrir la imagen.
        # No se llama a super() en este caso para que el click no llegue a
        # disparar la señal `clicked` (y por lo tanto `_open_image`).
        if event.button() == Qt.LeftButton and (event.modifiers() & Qt.ShiftModifier):
            self._request_refresh()
            return
        super().mousePressEvent(event)

    def _request_refresh(self):
        if not self.note_db_id or not self.refresh_callback:
            debug_print(
                "Shift+Click sobre thumbnail sin note_db_id/callback asociado, se ignora.",
                level="warning",
            )
            return
        self.refresh_callback(self.note_db_id)

    def _open_image(self):
        debug_print(f"Abriendo imagen: {self.image_path}")
        try:
            if platform.system() == "Windows":
                os.startfile(self.image_path)
            elif platform.system() == "Darwin":
                subprocess.Popen(["open", self.image_path])
            else:
                subprocess.Popen(["xdg-open", self.image_path])
        except Exception as exc:
            debug_print(f"Error al abrir imagen: {exc}")


def _resolve_pipesync_install_root():
    """Raiz de instalacion de PipeSync (python_runtime/, py_scr/) para el contexto actual.

    Windows: Studio -> C:/Portable/LGA/PipeSync. Client -> C:/Portable/LGA/PipeSync_Client
    cuando existe en disco; si no, cae a la de Studio para el interprete y el
    script. Ese fallback de binarios NO mezcla datos de contexto: la DB
    efectiva la fija por separado _resolve_pipesync_cache_dir() via
    PIPESYNC_CACHE_DIR, que siempre apunta al cache correcto del contexto
    (create_database.get_db_path() la respeta por encima de todo lo demas).

    macOS: PENDIENTE a proposito, devuelve None. Los candidatos de mac en
    _resolve_pipesync_python_interpreter() no comparten una raiz de
    instalacion consistente: el primero apunta a un checkout de desarrollo
    (~/Desktop/Codin/LGA_PipeSync_2/deploy-MacOS-OLD/PipeSync.app/...) y el
    resto usa ~/Portable/LGA/PipeSync/python_runtime/macos/... sin ninguna
    variante Client. Devolver una ruta ahi seria adivinar una instalacion
    que no esta confirmada; el llamador loguea y no ejecuta el refresh en
    esta plataforma hasta que se defina la instalacion real de mac.
    """
    if platform.system() == "Windows":
        studio_root = Path(r"C:\Portable\LGA\PipeSync")
        if is_client_context():
            client_root = Path(r"C:\Portable\LGA\PipeSync_Client")
            if client_root.exists():
                return client_root
            debug_print(
                f"WARNING: contexto Client pero no existe {client_root}, "
                "se usan intérprete y script de la instalacion Studio "
                "(la DB sigue siendo la de Client via PIPESYNC_CACHE_DIR).",
                level="warning",
            )
        return studio_root

    return None


def _resolve_pipesync_cache_dir():
    """Directorio de cache de PipeSync del contexto ACTUAL (Studio o Client).

    Es el mismo directorio que ya usa este panel para leer la DB
    (get_pipesync_db_path -> LGA_NKS_PipeSyncPaths._installed_cache_dir):
    no reimplementa la logica Studio/Client, solo toma el dirname.
    """
    return os.path.dirname(get_pipesync_db_path("pipesync.db"))


def _resolve_pipesync_python_interpreter(install_root):
    """Resuelve el interprete de Python de la instalacion de PipeSync.

    Mismo patron de resolucion que `delegate_to_flow_connector` en
    LGA_NKS_Flow_Push.py (ruta fija por plataforma, fallback a candidatos
    de macOS y en ultima instancia al python3 del sistema), pero la ruta de
    Windows se arma sobre `install_root` (Studio o Client segun contexto)
    en vez de hardcodear siempre la de Studio.
    """
    import shutil

    if platform.system() == "Windows":
        windows_python_path = str(
            install_root / "python_runtime" / "windows" / "python.exe"
        )
        if os.path.exists(windows_python_path):
            return windows_python_path

        studio_python_path = r"C:\Portable\LGA\PipeSync\python_runtime\windows\python.exe"
        if windows_python_path != studio_python_path and os.path.exists(studio_python_path):
            debug_print(
                f"WARNING: Python no encontrado en {windows_python_path}, "
                f"se usa el de la instalacion Studio: {studio_python_path}",
                level="warning",
            )
            return studio_python_path

        debug_print(
            f"WARNING: Python personalizado no encontrado en {windows_python_path}",
            level="warning",
        )
        return shutil.which("python3")

    if platform.system() == "Darwin":
        MACOS_PYTHON_PATH = (
            "/Users/leg4/Desktop/Codin/LGA_PipeSync_2/deploy-MacOS-OLD/PipeSync.app/"
            "Contents/Resources/python_runtime/macos/python3/bin/python3"
        )
        possible_paths = [
            MACOS_PYTHON_PATH,
            "/Users/leg4/Desktop/Codin/LGA_PipeSync_2/deploy-MacOS-OLD/PipeSync.app/Contents/Resources/python_runtime/macos/python3/bin/python3.10",
            "/Users/leg4/Portable/LGA/PipeSync/python_runtime/macos/bin/python3",
            "/Users/leg4/Portable/LGA/PipeSync/python_runtime/macos/bin/python",
            os.path.expanduser("~/Portable/LGA/PipeSync/python_runtime/macos/python"),
            os.path.expanduser("~/Portable/LGA/PipeSync/python_runtime/macos/bin/python3"),
        ]
        for path in possible_paths:
            if os.path.exists(path):
                return path
        return shutil.which("python3")

    return shutil.which("python3")


def _resolve_refresh_note_attachments_script(install_root):
    """Ruta de refresh_note_attachments.py dentro de install_root/py_scr/."""
    return str(install_root / "py_scr" / "refresh_note_attachments.py")


class RefreshNoteAttachmentsSignals(QObject):
    """Señales para comunicar el resultado del refresh de attachments de una nota."""

    result_ready = Signal(object)  # dict parseado de la ultima linea JSON del stdout
    error = Signal(str, object)  # mensaje de error, note_db_id


class RefreshNoteAttachmentsWorker(QRunnable):
    """Corre refresh_note_attachments.py en un hilo secundario sin bloquear la UI."""

    def __init__(self, note_db_id, python_path, script_path, cache_dir):
        super(RefreshNoteAttachmentsWorker, self).__init__()
        self.note_db_id = note_db_id
        self.python_path = python_path
        self.script_path = script_path
        self.cache_dir = cache_dir
        self.signals = RefreshNoteAttachmentsSignals()

    @Slot()
    def run(self):
        cmd = [self.python_path, self.script_path, "--note-id", str(self.note_db_id)]
        debug_print(
            f"Refrescando attachments: {' '.join(cmd)} "
            f"(PIPESYNC_CACHE_DIR={self.cache_dir})"
        )
        # PIPESYNC_CACHE_DIR fuerza al script a resolver la MISMA DB que este
        # panel esta mostrando (create_database.get_db_path() la respeta por
        # encima de la deteccion Studio/Client propia del script). Sin esto,
        # en contexto Client el script resolveria la DB de Studio y el
        # --note-id (id local de sqlite) pisaria una nota ajena en silencio.
        env = os.environ.copy()
        env["PIPESYNC_CACHE_DIR"] = self.cache_dir
        try:
            proc = subprocess.run(
                cmd, capture_output=True, text=True, timeout=60, env=env
            )
        except Exception as exc:
            self.signals.error.emit(str(exc), self.note_db_id)
            return

        # Ultima linea de stdout que sea JSON valido Y un objeto (dict): el
        # contrato del script es un objeto {"status": ..., ...}, pero
        # json.loads tambien acepta 123 / "x" / true / null / [..] como JSON
        # valido, y eso rompe el .get() del lado UI si se cuela.
        result = None
        for line in reversed((proc.stdout or "").splitlines()):
            line = line.strip()
            if not line:
                continue
            try:
                parsed = json.loads(line)
            except (TypeError, ValueError):
                continue
            if not isinstance(parsed, dict):
                continue
            result = parsed
            break

        if result is None:
            stderr_tail = (proc.stderr or "").strip()[:500]
            self.signals.error.emit(
                f"No se pudo parsear la salida de refresh_note_attachments.py "
                f"(exit={proc.returncode}): {stderr_tail}",
                self.note_db_id,
            )
            return

        self.signals.result_ready.emit(result)


class ShotSyncRefreshNoteAttachmentsWorker(QRunnable):
    """Refresca attachments de una nota en modo ShotSync usando `--download-media`."""

    def __init__(self, note_db_id, db_path, cache_dir=None):
        super(ShotSyncRefreshNoteAttachmentsWorker, self).__init__()
        self.setAutoDelete(False)
        self._cancelled = False
        self.note_db_id = note_db_id
        self.db_path = db_path
        self.cache_dir = cache_dir
        self.context_mode = get_context_mode()
        self.signals = RefreshNoteAttachmentsSignals()

    def cancel(self):
        self._cancelled = True

    @Slot()
    def run(self):
        if self._cancelled:
            return
        try:
            from LGA_NKS_Shared.LGA_NKS_ShotSyncCli import (
                download_media,
                run_command,
            )
        except ImportError as exc:
            if not self._cancelled:
                self.signals.error.emit(str(exc), self.note_db_id)
            return

        if not self.db_path or not os.path.exists(self.db_path):
            if not self._cancelled:
                self.signals.error.emit(
                    f"pipesync.db de ShotSync no encontrada: {self.db_path}",
                    self.note_db_id,
                )
            return

        note_sg_id = None
        attachment_info = []
        conn = None
        try:
            conn = sqlite3.connect(f"file:{self.db_path}?mode=ro", uri=True)
            conn.row_factory = sqlite3.Row
            row = conn.execute(
                "SELECT note_sg_id, attachment_info FROM version_notes WHERE id = ?",
                (self.note_db_id,),
            ).fetchone()
            if not row:
                if not self._cancelled:
                    self.signals.result_ready.emit(
                        {
                            "note_id": self.note_db_id,
                            "status": "stale_note",
                            "message": "La nota ya no existe en la DB local.",
                        }
                    )
                return
            note_sg_id = row["note_sg_id"]
            raw_info = row["attachment_info"]
            if raw_info:
                try:
                    parsed = json.loads(raw_info)
                    if isinstance(parsed, list):
                        attachment_info = parsed
                except (TypeError, ValueError):
                    attachment_info = []
        except Exception as exc:
            if not self._cancelled:
                self.signals.error.emit(str(exc), self.note_db_id)
            return
        finally:
            if conn is not None:
                try:
                    conn.close()
                except Exception:
                    pass

        if self._cancelled:
            return

        if not note_sg_id:
            self.signals.result_ready.emit(
                {
                    "note_id": self.note_db_id,
                    "status": "no_sg_id",
                    "message": "Nota local pendiente de sync (sin note_sg_id).",
                }
            )
            return

        refresh_err = ""
        try:
            refreshed = run_command(
                "media.refresh_passes",
                {"note_ids": [int(note_sg_id)]},
                context=self.context_mode,
            )
            note_passes = (refreshed.data.get("note_attachments") or {}).get(
                str(note_sg_id)
            )
            if isinstance(note_passes, list) and note_passes:
                attachment_info = note_passes
        except Exception as exc:
            refresh_err = str(exc)
            debug_print(
                f"media.refresh_passes fallo para note_sg_id={note_sg_id}: {exc}",
                level="warning",
            )

        if self._cancelled:
            return

        if not attachment_info:
            if refresh_err:
                self.signals.error.emit(
                    f"No se pudieron consultar los attachments en ShotSync: {refresh_err}",
                    self.note_db_id,
                )
                return
            self.signals.result_ready.emit(
                {
                    "note_id": self.note_db_id,
                    "status": "no_attachments",
                    "attachment_info": [],
                    "local_attachment_paths": [],
                }
            )
            return

        base_cache = Path(self.cache_dir) if self.cache_dir else Path(self.db_path).parent
        attach_dir = base_cache / "note_attachments"
        try:
            attach_dir.mkdir(parents=True, exist_ok=True)
        except Exception as exc:
            if not self._cancelled:
                self.signals.error.emit(
                    f"No se pudo preparar la carpeta de attachments: {exc}",
                    self.note_db_id,
                )
            return

        downloaded_paths = []
        updated_info = []
        failed_count = 0
        for idx, entry in enumerate(attachment_info):
            if self._cancelled:
                return
            if not isinstance(entry, dict):
                continue
            item = dict(entry)
            url = str(
                item.get("url")
                or item.get("download_url")
                or item.get("thumb_url")
                or ""
            ).strip()
            raw_name = str(item.get("name") or item.get("filename") or f"att_{idx}.jpg")
            safe_name = re.sub(r"[^A-Za-z0-9._-]+", "_", raw_name) or f"att_{idx}.jpg"
            dest_path = attach_dir / f"note_{note_sg_id}_{idx}_{safe_name}"
            if url:
                try:
                    download_media(url, str(dest_path), context=self.context_mode)
                    if dest_path.exists() and dest_path.stat().st_size > 0:
                        downloaded_paths.append(str(dest_path))
                        updated_info.append(item)
                    else:
                        failed_count += 1
                        debug_print(
                            f"Attachment {idx} de note {note_sg_id} quedo vacio o inexistente tras descargar.",
                            level="warning",
                        )
                except Exception as exc:
                    failed_count += 1
                    debug_print(
                        f"Error descargando attachment {idx} de note {note_sg_id}: {exc}",
                        level="warning",
                    )
            else:
                failed_count += 1

        if self._cancelled:
            return

        if not downloaded_paths and failed_count:
            self.signals.error.emit(
                "No se pudieron descargar los attachments desde ShotSync.",
                self.note_db_id,
            )
            return

        status = "partial" if failed_count else "downloaded"
        self.signals.result_ready.emit(
            {
                "note_id": self.note_db_id,
                "status": status,
                "failed_count": failed_count,
                "attachment_info": updated_info,
                "local_attachment_paths": downloaded_paths,
            }
        )


app = None
window = None


class ShotGridManager:
    """Clase para manejar operaciones con datos de la base de datos SQLite en lugar de JSON."""

    def __init__(self, db_path):
        self.db_path = db_path
        self.conn = sqlite3.connect(self.db_path)
        self.conn.row_factory = sqlite3.Row
        self._has_version_note_replies_table = self._table_exists(
            "version_note_replies"
        )

    def _table_exists(self, table_name):
        cur = self.conn.cursor()
        cur.execute(
            "SELECT name FROM sqlite_master WHERE type = 'table' AND name = ?",
            (table_name,),
        )
        return cur.fetchone() is not None

    def find_project(self, project_name):
        cur = self.conn.cursor()
        cur.execute(
            "SELECT * FROM projects WHERE project_name COLLATE NOCASE = ?",
            (project_name,),
        )
        return cur.fetchone()

    def find_shot(self, project_name, shot_code):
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
        # Estructura igual al JSON original
        shot_dict = {
            "shot_name": shot["shot_name"],
            "sequence": shot["sequence"],
            "tasks": [],
        }
        # Obtener las tasks asociadas a este shot
        cur.execute("SELECT * FROM tasks WHERE shot_id = ?", (shot["id"],))
        tasks = cur.fetchall()
        cur.execute("PRAGMA table_info(task_assignments)")
        has_viewer_flag = any(row["name"] == "is_viewer" for row in cur.fetchall())
        cur.execute("PRAGMA table_info(task_assignments)")
        columns = {row['name'] for row in cur.fetchall()}
        has_identity = {'entity_type','entity_id'} <= columns
        for task in tasks:
            task_dict = {
                "task_type": task["task_type"],
                "task_description": task["task_description"],
                "task_status": task["task_status"],
                # tasks.task_id = id de Flow (clave de task_assignment_history en stats).
                "task_sg_id": int(task["task_id"] or 0) if task["task_id"] is not None else 0,
                "task_assigned_to": None,
                "responsible_assignees": [],
                "viewers": [],
                "access_groups": [],
                "unknown_assignees": [],
                "versions": [],
            }
            # Obtener asignado
            cur.execute(
                "SELECT assigned_to," + ("COALESCE(is_viewer,0)" if has_viewer_flag else "0")
                + " AS is_viewer," + ("entity_type,entity_id" if has_identity else "NULL AS entity_type,NULL AS entity_id")
                + " FROM task_assignments WHERE task_id = ? ORDER BY assigned_to",
                (task["id"],),
            )
            for assign in cur.fetchall():
                if not assign['entity_id'] or assign['entity_type'] not in ('HumanUser','Group'):
                    target='unknown_assignees'
                elif assign['entity_type']=='Group':target='access_groups'
                else:target = "viewers" if assign["is_viewer"] else "responsible_assignees"
                task_dict[target].append(assign["assigned_to"])
            task_dict["task_assigned_to"] = ", ".join(task_dict["responsible_assignees"]) or "Unassigned"
            # Obtener timelogs y agruparlos por numero de version (regex v0*N)
            timelog_minutes_by_version = {}
            try:
                cur.execute(
                    "SELECT duration, description FROM task_timelogs WHERE task_id = ?",
                    (task["id"],),
                )
                tl_re = re.compile(r"v0*(\d+)", re.IGNORECASE)
                for tl in cur.fetchall():
                    desc = (tl["description"] or "").strip()
                    m = tl_re.search(desc)
                    if not m:
                        continue
                    vn = int(m.group(1))
                    timelog_minutes_by_version[vn] = (
                        timelog_minutes_by_version.get(vn, 0.0)
                        + float(tl["duration"] or 0.0)
                    )
            except sqlite3.Error as exc:
                debug_print(
                    "Error consultando task_timelogs:", str(exc), level="warning"
                )
            # Obtener versiones
            cur.execute(
                "SELECT * FROM versions WHERE task_id = ? ORDER BY version_number DESC",
                (task["id"],),
            )
            versions = cur.fetchall()
            for v in versions:
                # Obtener comentarios/notas de la version con información de attachments
                cur.execute(
                    "SELECT id, content, created_by, created_on, local_attachment_paths, "
                    "attachment_info, from_playlist, playlist_name "
                    "FROM version_notes WHERE version_id = ? ORDER BY created_on ASC",
                    (v["id"],),
                )
                notes = cur.fetchall()
                comments = []
                seen_contents = set()
                for n in notes:
                    # Saltar la nota auto-generada por PipeSync al subir la version
                    # (mismo autor + mismo contenido que la descripcion + fecha cercana).
                    if _is_version_upload_duplicate_note(
                        n,
                        v["description"],
                        v["created_by"],
                        v["created_on"],
                    ):
                        debug_print(
                            "Skipping auto-generated upload note:",
                            f"version_id={v['id']}",
                            f"user='{n['created_by']}'",
                            f"note_date='{n['created_on']}'",
                            f"version_date='{v['created_on']}'",
                            level="debug",
                        )
                        continue
                    # Saltar duplicados de content exacto (igual que FlowNotesPopover de PipeSync)
                    content_key = (n["content"] or "").strip()
                    if content_key and content_key in seen_contents:
                        continue
                    seen_contents.add(content_key)
                    # Procesar attachment paths si existen
                    attachment_paths = []
                    if n["local_attachment_paths"]:
                        for path in n["local_attachment_paths"].split(";"):
                            path = path.strip()
                            if path and os.path.exists(path):
                                attachment_paths.append(path)

                    # Cargar replies asociados a esta nota.
                    replies_rows = []
                    if self._has_version_note_replies_table:
                        cur.execute(
                            "SELECT content, created_by, created_on "
                            "FROM version_note_replies "
                            "WHERE version_note_id = ? "
                            "ORDER BY created_on ASC",
                            (n["id"],),
                        )
                        replies_rows = cur.fetchall()
                    replies = [
                        {
                            "user": reply_row["created_by"] or "",
                            "text": reply_row["content"] or "",
                            "date": reply_row["created_on"],
                        }
                        for reply_row in replies_rows
                    ]

                    comments.append(
                        {
                            "note_db_id": n["id"],
                            "user": n["created_by"] or "",
                            "text": n["content"] or "",
                            "date": n["created_on"],
                            "attachments": attachment_paths,
                            "attachment_info": n["attachment_info"] or "",
                            "from_playlist": bool(n["from_playlist"] or 0),
                            "playlist_name": n["playlist_name"] or "",
                            "replies": replies,
                        }
                    )
                version_dict = {
                    "version_number": f"v{v['version_number']:03d}",
                    "version_number_int": int(v["version_number"]),
                    "version_description": v["description"] or "",
                    "version_date": v["created_on"] or "",
                    "created_by": v["created_by"] or "Unknown",
                    "logged_minutes": float(
                        timelog_minutes_by_version.get(int(v["version_number"]), 0.0)
                    ),
                    "comments": comments,
                }
                task_dict["versions"].append(version_dict)
            shot_dict["tasks"].append(task_dict)
        return shot_dict

    def find_task(self, shot, task_name):
        for t in shot["tasks"]:
            if t["task_type"].lower() == task_name.lower():
                return t
        return None

    def close(self):
        if hasattr(self, "conn") and self.conn:
            self.conn.close()


class HieroOperations:
    """Clase para manejar operaciones en Hiero."""

    def __init__(self):
        self.sg_manager = None
        self.target = None  # la app del shot que se esta mostrando
        # Sincronizar debug con el módulo utilitario
        if HAS_CLIP_UTILS:
            clip_utils.DEBUG = DEBUG

    def open_data(self, clips):
        """Abre la base de la app de esos clips. Devuelve por que no se pudo, o ""."""
        target = resolve_clips_backend(clips)
        if not target.certain:
            return target.reason
        if self.sg_manager is not None and self.target[1:3] == target[1:3]:  # lado y app
            self.target = target
            return ""
        with project_scope(target):
            db_path = get_pipesync_db_path("pipesync.db")
            app_label = get_backend_label()
        if not os.path.exists(db_path):
            debug_print(f"DB file not found at path: {db_path}")
            return (
                f"{app_label} has not synced on this computer yet.\n\n"
                "Open it, sync and try again."
            )
        self.close()
        self.sg_manager = ShotGridManager(db_path)
        self.target = target
        return ""

    def close(self):
        if self.sg_manager is not None:
            self.sg_manager.close()
            self.sg_manager = None

    def parse_exr_name(self, file_name):
        """Extrae el nombre base del archivo EXR y el numero de version."""
        # Usar función compartida para limpiar el nombre base
        base_name = clean_base_name(file_name)
        # Buscar versión en el nombre original (antes de limpiar)
        version_match = re.search(r"_v(\d+)", file_name)
        version_number = version_match.group(1) if version_match else "Unknown"
        return base_name, version_number

    def find_clips(self, task_override=None):
        """(clips, task) a mostrar: el del playhead, resolviendo su task.

        Si en el playhead hay clips de varias tasks (`_comp_`, `_roto_`, `_cleanup_`),
        muestra un popover para elegir cuál mostrar. Si hay una sola, la usa
        automáticamente. Si no hay clip en ninguna, cae al método actual con
        TRACK_comp_EXR y selección como fallback.
        """
        if not HAS_CLIP_UTILS:
            debug_print("ERROR: Módulo LGA_NKS_GetClip no disponible. No se pueden procesar clips.")
            return [], "comp"

        seq = hiero.ui.activeSequence()
        if task_override:
            # El llamador ya sabe la task (fila del Pull): no se pregunta.
            resolved_task = str(task_override).strip("_").lower()
            debug_print(f"Task indicada por el llamador: {resolved_task}")
        else:
            resolved_task = (
                resolve_task_at_playhead(seq, title="Select task") if seq else None
            )
            debug_print(f"Task resuelta para Shot_info: {resolved_task}")

        if resolved_task:
            target_track = track_for_task(resolved_task)
            playhead_clip = get_clip_to_process(track_name=target_track)
        else:
            playhead_clip = get_clip_to_process(track_name=None)

        if playhead_clip:
            clips_to_process = [playhead_clip]
            debug_print(
                f">>> Usando clip del playhead. resolved_task='{resolved_task}'"
            )
        else:
            clips_to_process = get_selected_clips()
            debug_print(
                ">>> No hay clip en playhead; usando clips seleccionados como fallback"
            )

        # Task name a usar en find_task: la resuelta del playhead, o 'comp' por compatibilidad
        active_task_name = resolved_task or "comp"
        # Pasar de largo los clips que sean efectos
        clips = [
            clip
            for clip in clips_to_process
            if not isinstance(clip, hiero.core.EffectTrackItem)
        ]
        if not clips:
            debug_print("No se encontraron clips para procesar.")
        return clips, active_task_name

    def load(self, task_override=None):
        """(resultados, motivo) del shot del playhead. Con motivo no hay nada que mostrar."""
        clips, active_task_name = self.find_clips(task_override)
        if not clips:
            return [], ""
        paths = [clip.source().mediaSource().fileinfos()[0].filename() for clip in clips]
        reason = self.open_data([(path, os.path.basename(path)) for path in paths])
        if reason:
            return [], reason
        with project_scope(self.target):
            return self.process_clips(clips, active_task_name), ""

    def process_clips(self, clips, active_task_name):
        """Los datos de cada clip, de la base de su app."""
        results = []
        for clip in clips:
            file_path = clip.source().mediaSource().fileinfos()[0].filename()
            exr_name = os.path.basename(file_path)
            base_name, version_number = self.parse_exr_name(exr_name)
            clip_name = ""
            try:
                clip_name = clip.name()
            except Exception:
                clip_name = exr_name

            # Usar funciones compartidas para extraer información
            project_name = extract_project_name_from_path(file_path)
            if project_name:
                debug_print(f"Project name (from path): {project_name}")
            else:
                project_name = extract_project_name(base_name)
                debug_print(f"Project name (from filename fallback): {project_name}")
            shot_code = extract_shot_code(base_name)
            debug_print(
                "Clip context:",
                f"clip_name='{clip_name}'",
                f"file_path='{file_path}'",
                f"exr_name='{exr_name}'",
                f"base_name='{base_name}'",
                f"project_name='{project_name}'",
                f"shot_code='{shot_code}'",
            )

            # Sin processEvents(): un click o un cierre de la ventana en el medio
            # dejaba en pantalla el shot viejo. Leer un shot son pocos ms.
            shot = self.sg_manager.find_shot(project_name, shot_code)
            debug_print(f"Shot found: {shot}")
            if not shot:
                debug_print(
                    "No se encontro shot en pipesync.db para la combinacion parseada.",
                    f"project_name='{project_name}'",
                    f"shot_code='{shot_code}'",
                    level="warning",
                )

            if shot:
                task = self.sg_manager.find_task(shot, active_task_name)
                debug_print(f"Task found ({active_task_name}): {task}")
                task_description = (
                    task["task_description"] if task else "No info available"
                )
                assignee = task["task_assigned_to"] if task else "No assignee"
                versions = task["versions"] if task else []
                task_sg_id = int(task.get("task_sg_id") or 0) if task else 0

                last_versions = sorted(
                    versions, key=lambda v: v["version_date"], reverse=True
                )
                version_info = []
                for v in last_versions:
                    match = re.search(r"v(\d+)", v["version_number"])
                    version_number = match.group() if match else v["version_number"]
                    version_info.append(
                        {
                            "version_number": version_number,
                            "version_description": v["version_description"]
                            or "",
                            "version_date": v.get("version_date", ""),
                            "comments": v.get("comments", []),
                            "created_by": v.get("created_by", "Unknown"),
                            "logged_minutes": v.get("logged_minutes", 0.0),
                        }
                    )

                # Display name de la task (capitalizado: "comp" -> "Comp")
                task_type_display = (task["task_type"] if task else active_task_name) or active_task_name
                if task_type_display:
                    task_type_display = task_type_display[:1].upper() + task_type_display[1:]

                shot_info = {
                    "shot_code": shot["shot_name"],
                    "task_type": task_type_display,
                    "description": task_description,
                    "assignee": assignee,
                    "responsible_assignees": task.get("responsible_assignees", []) if task else [],
                    "viewers": task.get("viewers", []) if task else [],
                    "access_groups":task.get('access_groups',[]) if task else [],
                    "unknown_assignees":task.get('unknown_assignees',[]) if task else [],
                    "task_sg_id": task_sg_id,
                    "versions": version_info,
                }
                results.append(shot_info)

        debug_print("Processing completed.")
        return results


# --------------------------------------------------------------------------- #
# Tamano y ubicacion de apertura.
# El alto NO es fijo: la ventana se abre al alto que pide su contenido y
# WINDOW_MAX_AUTO_HEIGHT es el tope (era el alto fijo de siempre). Pasado el
# tope aparece el scroll. El usuario la puede agrandar a mano mas alla.
WINDOW_WIDTH = 900
WINDOW_MAX_AUTO_HEIGHT = 700
WINDOW_MIN_HEIGHT = 120
# Margen que se le deja a la pantalla (barra de titulo y bordes) cuando el
# monitor es mas bajo que el tope.
WINDOW_SCREEN_MARGIN = 60
# Un poco menos de lo que ocupa la version mas corta con su separacion (137). Con
# esto se sabe si el contenido pasa el tope seguro, sin medirlo.
VERSION_MIN_HEIGHT = 130
# Cuanto se arma por vuelta de lo que queda debajo del borde, en segundos.
PENDING_WIDGETS_SLICE = 0.008


def _host_screen_geometry():
    """Area util (sin la barra de tareas) del monitor donde esta el host."""
    screen = None
    try:
        main_window = hiero.ui.mainWindow()
        handle = main_window.windowHandle() if main_window is not None else None
        screen = handle.screen() if handle is not None else None
    except Exception:
        screen = None
    if screen is None:
        return primary_screen_geometry()
    return screen.availableGeometry()


class GUIWindow(QWidget):
    def __init__(self, hiero_ops, parent=None):
        super(GUIWindow, self).__init__(parent)
        self.setAttribute(Qt.WA_DeleteOnClose, True)
        self._closing = False
        self.hiero_ops = hiero_ops
        # La ventana queda abierta despues de main(): lo que se le pida mas
        # tarde tiene que ir a la misma app de la que salieron sus datos.
        self.project_backend = hiero_ops.target
        self._wrapping_labels = []
        self._assignment_spans = []
        # Alto automatico: vigente hasta que el usuario redimensiona la
        # ventana. _auto_size es el ultimo tamano que puso el ajuste, para
        # distinguir en resizeEvent un resize propio de uno del usuario.
        self._auto_fit = True
        self._auto_size = None
        self._fit_pending = False
        # Ubicacion de apertura (ver set_opening_placement).
        self._align_left = False
        self._previous_placement = None
        # Widgets de thumbnails vivos, indexados por note_db_id, para poder
        # reconstruirlos in-place cuando el Shift+Click sobre un thumbnail
        # trae attachments nuevos desde refresh_note_attachments.py.
        self._thumbnail_widgets_by_note = {}
        self._active_refresh_workers = {}
        # Botones que esperan su imagen, por clave del archivo. Va por archivo y
        # no por turno: una imagen que llega tarde nunca cae en otro shot.
        self._waiting_thumbnails = {}
        self._thumbnail_turn = 0
        # Lo que falta armar del shot a la vista (ver _add_pending_widgets).
        self._pending_widgets = None
        self.initUI()

    def initUI(self):
        self.setWindowTitle("Info")
        self.setObjectName("flowNotesContentWidget")
        self.setStyleSheet(SHOT_INFO_QSS)
        self.setMinimumSize(WINDOW_WIDTH, WINDOW_MIN_HEIGHT)

        main_layout = QVBoxLayout(self)
        main_layout.setContentsMargins(0, 0, 0, 0)
        main_layout.setSpacing(0)

        # Scroll area (sin header interno: shot|task van en setWindowTitle)
        self.scroll_area = QScrollArea()
        self.scroll_area.setObjectName("flowNotesScrollArea")
        # El tamano del contenido lo pone _resize_content: con widgetResizable Qt
        # vuelve a medir todo varias veces por cada cambio (45 ms con 45 versiones).
        self.scroll_area.setWidgetResizable(False)
        self.scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAlwaysOff)

        self.scroll_content = QWidget()
        self.scroll_content.setObjectName("flowNotesScrollContent")
        self.scroll_content.setMinimumWidth(0)
        self.scroll_content.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        self.scroll_layout = QVBoxLayout(self.scroll_content)
        self.scroll_layout.setContentsMargins(12, 12, 12, 12)
        self.scroll_layout.setSpacing(16)
        self.scroll_layout.setAlignment(Qt.AlignTop)

        self.scroll_area.setWidget(self.scroll_content)
        main_layout.addWidget(self.scroll_area, 1)

        # Pie con Keep on top. La ventana nunca toma el foco al abrirse, asi
        # que quedar arriba no le roba los shortcuts a NKS.
        self.footer = QWidget()
        self.footer.setObjectName("flowShotInfoFooter")
        self.footer.setAttribute(Qt.WA_StyledBackground, True)
        footer_layout = QHBoxLayout(self.footer)
        footer_layout.setContentsMargins(12, 4, 12, 4)
        footer_layout.addStretch(1)
        self.keep_on_top_chk = QtWidgets.QCheckBox("Keep on top")
        self.keep_on_top_chk.setProperty("lgaLabeled", True)
        self.keep_on_top_chk.setStyleSheet(UIStyle.CHECKBOX)
        self.keep_on_top_chk.setChecked(load_keep_on_top())
        set_custom_tooltip(self.keep_on_top_chk, _TOOLTIPS["keep_on_top"])
        self.keep_on_top_chk.toggled.connect(self._on_keep_on_top_toggled)
        footer_layout.addWidget(self.keep_on_top_chk, 0, Qt.AlignRight | Qt.AlignVCenter)
        main_layout.addWidget(self.footer, 0)
        # Para seguir con el alto los cambios de contenido (ver eventFilter).
        self.scroll_content.installEventFilter(self)

        # Cerrar con ESC
        shortcut = QShortcut(QKeySequence(Qt.Key_Escape), self)
        shortcut.activated.connect(self.close)

        # La franja de Task history ya venia en Inter y el resto de la
        # ventana quedaba con la fuente del host: la ventana salia mezclada.
        # Va al final del armado porque apply_ui_font recorre los hijos.
        apply_ui_font(self)

    def resizeEvent(self, event):
        super(GUIWindow, self).resizeEvent(event)
        if (
            self._auto_fit
            and self._auto_size is not None
            and self.isVisible()
            and event.size() != self._auto_size
        ):
            # Un tamano que no puso el ajuste: la redimensiono el usuario. A
            # partir de aca el alto es suyo y el scroll vuelve a ser normal.
            self._auto_fit = False
            self.scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
            debug_print("Alto automatico liberado: la ventana se redimensiono a mano.")
        self._update_wrapping_widths()

    def eventFilter(self, obj, event):
        # El contenido cambio de alto (se expandio Task history, llegaron
        # thumbnails nuevos): la ventana lo sigue mientras el alto sea automatico.
        if (
            obj is getattr(self, "scroll_content", None)
            and event.type() == QtCore.QEvent.LayoutRequest
        ):
            self._resize_content()
            self._schedule_fit()
        return super(GUIWindow, self).eventFilter(obj, event)

    # ----------------------------------------------------------------- #
    # Alto automatico y ubicacion de apertura
    # ----------------------------------------------------------------- #
    def set_opening_placement(self, align_left=False, previous_placement=None):
        """Donde se abre la ventana. Llamar ANTES de display_results.

        align_left: contra el borde izquierdo de la pantalla en vez de centrada.
        previous_placement: (QPoint, ancho) de la ventana a la que reemplaza;
            si viene, se abre en ese lugar y con ese ancho.
        """
        self._align_left = bool(align_left)
        self._previous_placement = previous_placement

    def _auto_height_cap(self):
        """Tope del alto automatico: el historico, o lo que entre en la pantalla."""
        available = _host_screen_geometry()
        return max(
            WINDOW_MIN_HEIGHT,
            min(WINDOW_MAX_AUTO_HEIGHT, available.height() - WINDOW_SCREEN_MARGIN),
        )

    def _content_height(self, window_width):
        """Alto que pide el contenido, sin scroll, para un ancho de ventana.

        Es la misma cuenta con la que QScrollArea decide si hace falta el
        scroll (heightForWidth del widget interno), asi que si la ventana
        tiene este alto el contenido entra justo. No modifica nada.
        """
        # scroll_content se fija en (viewport - 1): ver _update_wrapping_widths.
        content_width = max(0, window_width - 1)
        needed = self.scroll_content.heightForWidth(content_width)
        if needed < 0:
            needed = self.scroll_content.sizeHint().height()
        return needed

    def _resize_content(self):
        """Le da al contenido el alto que pide, y por lo menos el de la ventana."""
        content, viewport = self.scroll_content, self.scroll_area.viewport()
        width = max(0, viewport.width() - 1)
        height = max(viewport.height(), content.heightForWidth(width))
        if content.size() != QSize(width, height):
            content.resize(width, height)

    def _show_sections(self, sections):
        """Muestra secciones ya agregadas. Con el layout activo se mediria todo en cada una."""
        margins = self.scroll_layout.contentsMargins()
        width = self.scroll_content.width() - margins.left() - margins.right()
        self.scroll_layout.setEnabled(False)
        try:
            for section in sections:
                # Con su ancho antes de aparecer: angosta, Task history suma su barra un instante.
                section.resize(width, section.height())
                section.show()
        finally:
            self.scroll_layout.setEnabled(True)

    def _section_height(self, section):
        """Alto de una seccion recien agregada, todavia sin mostrar."""
        section.ensurePolished()
        for child in section.findChildren(QWidget):
            child.ensurePolished()
        return max(0, section.layout().heightForWidth(self._wrapping_base_width()))

    def _surely_overflows(self, cap):
        """True si el contenido pasa el tope seguro, sin medirlo (medir 45 versiones cuesta)."""
        # Menos 2: la franja de Task history y la descripcion, que son mas bajas.
        versions = self.scroll_layout.count() - 2
        return self._pending_widgets is not None or versions * VERSION_MIN_HEIGHT > cap

    def _schedule_fit(self):
        if not self._auto_fit or self._fit_pending or not self.isVisible():
            return
        if self._pending_widgets is not None:
            return  # ya esta en el tope; se ajusta al entrar lo ultimo
        self._fit_pending = True
        QtCore.QTimer.singleShot(0, self._fit_height)

    def _fit_height(self, width=None):
        """Lleva el alto de la ventana al de su contenido, con el tope."""
        self._fit_pending = False
        if not self._auto_fit:
            return
        try:
            if width is None:
                width = self.width()
            cap = self._auto_height_cap()
            # El pie (Keep on top) va fuera del scroll: se suma a lo que pide
            # el contenido para que el contenido entre sin barra.
            if self._surely_overflows(cap):
                needed = cap + 1
            else:
                needed = self._content_height(width) + self.footer.sizeHint().height()
            fits = needed <= cap
            target = max(WINDOW_MIN_HEIGHT, min(needed, cap))

            # Si entra entero, el scroll vertical se apaga del todo. Con
            # AsNeeded el estado es biestable: una barra que aparece un
            # instante angosta el viewport 8 px, el texto envuelve en mas
            # lineas, y la barra ya no se va aunque el alto sea el justo.
            policy = Qt.ScrollBarAlwaysOff if fits else Qt.ScrollBarAsNeeded
            if self.scroll_area.verticalScrollBarPolicy() != policy:
                self.scroll_area.setVerticalScrollBarPolicy(policy)

            self._auto_size = QSize(width, target)
            if self.size() != self._auto_size:
                debug_print(
                    f"Alto automatico: contenido={needed} tope={cap} -> {width}x{target}"
                )
                self.resize(self._auto_size)
                if self.isVisible():
                    self._keep_on_screen()
        except RuntimeError:
            # La ventana se destruyo entre el pedido y el ajuste.
            pass

    def _keep_on_screen(self):
        """Si al crecer la ventana se paso del borde de abajo, la sube."""
        frame = self.frameGeometry()
        available = primary_screen_geometry(frame.center())
        overflow = frame.bottom() - available.bottom()
        if overflow > 0:
            self.move(frame.x(), max(available.top(), frame.y() - overflow))

    def _opening_position(self, width, height):
        """Esquina superior izquierda (del marco) con la que se abre la ventana."""
        title_h = self.style().pixelMetric(QtWidgets.QStyle.PM_TitleBarHeight)
        if self._previous_placement is not None:
            # Reemplaza a otra ventana: mismo lugar, por si el usuario la movio.
            pos = self._previous_placement[0]
            available = primary_screen_geometry(
                pos + QtCore.QPoint(width // 2, title_h // 2)
            )
            x, y = pos.x(), pos.y()
        elif self._align_left:
            available = _host_screen_geometry()
            x = available.left()
            # El borde de arriba es el que tendria una ventana de alto maximo
            # centrada: asi no salta de un shot a otro aunque cambie el alto.
            full_h = self._auto_height_cap() + title_h
            y = available.top() + max(0, (available.height() - full_h) // 2)
        else:
            available = _host_screen_geometry()
            x = available.left() + max(0, (available.width() - width) // 2)
            y = available.top() + max(
                0, (available.height() - (height + title_h)) // 2
            )
        # Que no quede colgando por debajo de la pantalla.
        lowest_y = available.bottom() - (height + title_h)
        y = max(available.top(), min(y, lowest_y))
        return QtCore.QPoint(x, y)

    def _open_fitted(self):
        """Dimensiona y ubica la ventana antes de mostrarla, y la muestra."""
        width = WINDOW_WIDTH
        if self._previous_placement is not None:
            width = max(WINDOW_WIDTH, int(self._previous_placement[1]))
            manual_height = (
                self._previous_placement[2] if len(self._previous_placement) > 2 else None
            )
            if manual_height:
                # La anterior tenia el alto puesto a mano: se respeta.
                self._auto_fit = False
                self.scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)
                self.resize(width, int(manual_height))

        # Recarga sobre la ventana ya visible (reload): Qt muestra los hijos
        # nuevos recien en el proximo ciclo, y medidos ocultos no ocupan
        # lugar, asi que la ventana se achicaba vacia un instante. Se
        # muestran ya, salvo los que se ocultaron a proposito.
        if self.isVisible():
            children = [
                self.scroll_layout.itemAt(i).widget()
                for i in range(self.scroll_layout.count())
            ]
            self._show_sections(
                child
                for child in children
                if child is not None
                and not child.testAttribute(Qt.WA_WState_ExplicitShowHide)
            )

        # El alto se mide con la ventana todavia oculta: cada widget tiene
        # que tener su hoja aplicada (font-size, padding) para que la medida
        # sea la que va a tener en pantalla.
        for child in self.scroll_content.findChildren(QWidget):
            child.ensurePolished()
        self._fit_height(width)
        position = self._opening_position(width, self.height())
        self.move(position)
        debug_print(
            f"Apertura: {self.width()}x{self.height()} en "
            f"({position.x()}, {position.y()}) align_left={self._align_left} "
            f"reemplaza_anterior={self._previous_placement is not None}"
        )
        self.show()
        self._update_wrapping_widths()
        QtCore.QTimer.singleShot(0, self._after_show)

    def _after_show(self):
        """Con la ventana ya en pantalla: anchos reales y alto verificado."""
        try:
            self._update_wrapping_widths()
        except RuntimeError:
            return
        self._fit_height()

    # ----------------------------------------------------------------- #
    # Ventana unica: recarga y Keep on top
    # ----------------------------------------------------------------- #
    def placement(self):
        """(posicion del marco, ancho, alto manual o None) para reabrir aca."""
        manual_height = None if self._auto_fit else self.height()
        return (self.pos(), self.width(), manual_height)

    def reload(self, task_name=None):
        """Reemplaza el contenido por el shot del playhead, sin mover la ventana.

        Es lo que usa LGA_NKS_ShotInfoOnReview cuando la ventana ya esta
        abierta: mismo lugar, mismo tamano, sin parpadeo y sin activarla.
        """
        results, reason = self.hiero_ops.load(task_name)
        if reason:
            show_warning(None, "Shot Info", reason)
            return
        # El shot nuevo puede ser de otra app que el anterior.
        previous, self.project_backend = self.project_backend, self.hiero_ops.target
        changed = (previous or ())[1:3] != (self.project_backend or ())[1:3]
        self.set_opening_placement(previous_placement=self.placement())
        with project_scope(self.project_backend):
            if changed:
                _refresh_user_colors()
            self.display_results(results)
        self.scroll_area.verticalScrollBar().setValue(0)

    def _on_keep_on_top_toggled(self, checked):
        save_keep_on_top(checked)
        self.apply_keep_on_top()

    def apply_keep_on_top(self):
        """Aplica el checkbox. En Windows via SetWindowPos (sin activar)."""
        on = self.keep_on_top_chk.isChecked()
        applied = False
        try:
            from LGA_NKS_Shared.LGA_NKS_ShotInfoOnReview import _set_topmost_native

            applied = _set_topmost_native(self, on)
        except Exception as e:
            debug_print(f"Topmost nativo no disponible: {e}")
        if not applied:
            # Fuera de Windows: el flag recrea la ventana y hay que volver a
            # mostrarla, siempre sin activarla.
            geom = self.geometry()
            flags = self.windowFlags()
            if on:
                flags |= Qt.WindowStaysOnTopHint
            else:
                flags &= ~Qt.WindowStaysOnTopHint
            self.setWindowFlags(flags)
            self.setAttribute(Qt.WA_ShowWithoutActivating, True)
            self.setGeometry(geom)
            self.show()
        debug_print(f"Keep on top={on} (nativo={applied})")

    def closeEvent(self, event):
        self._closing = True
        for worker in list(getattr(self, "_active_refresh_workers", {}).values()):
            if hasattr(worker, "cancel"):
                try:
                    worker.cancel()
                except Exception:
                    pass
        if hasattr(self, "_active_refresh_workers"):
            self._active_refresh_workers.clear()
        # Cerrar la conexión de sg_manager si existe
        if hasattr(self.hiero_ops, "sg_manager") and self.hiero_ops.sg_manager:
            self.hiero_ops.sg_manager.close()
            self.hiero_ops.sg_manager = None
        self._wrapping_labels = []
        self._assignment_spans = []
        self._thumbnail_widgets_by_note = {}
        self._waiting_thumbnails = {}
        self._pending_widgets = None
        self.hiero_ops = None
        if globals().get("window") is self:
            globals()["window"] = None
        super(GUIWindow, self).closeEvent(event)

    def _set_window_title(self, shot_code, task_type):
        """Titulo de la barra de ventana: shot | task (sin artistas)."""
        parts = [p for p in ((shot_code or "").strip(), (task_type or "").strip()) if p]
        self.setWindowTitle("  |  ".join(parts) if parts else "Info")

    def _configure_wrapping_label(self, label, extra_width=0):
        label.setWordWrap(True)
        label.setMinimumWidth(0)
        label.setSizePolicy(QSizePolicy.Ignored, QSizePolicy.Preferred)
        # Con el ancho de ahora desde el principio: cambiarlo despues obliga a medirlo de nuevo.
        label.setMaximumWidth(max(80, self._wrapping_base_width() - extra_width))
        self._wrapping_labels.append((label, extra_width))

    def _wrapping_base_width(self):
        # QScrollArea::viewport() ya descuenta el scrollbar vertical, pero no los
        # margenes de los layouts internos ni los indentados de cada label.
        # Antes del primer show() el viewport todavia no tiene su ancho: vale el de la ventana.
        area = self.scroll_area.viewport() if self.isVisible() else self
        scroll_margins = self.scroll_layout.contentsMargins()
        return (
            area.width()
            - scroll_margins.left()
            - scroll_margins.right()
            - 4
        )

    def _update_wrapping_widths(self):
        if not hasattr(self, "scroll_area") or not hasattr(self, "scroll_layout"):
            return
        viewport_width = self.scroll_area.viewport().width()
        if viewport_width <= 0:
            return

        base_width = self._wrapping_base_width()
        self.scroll_content.setFixedWidth(max(0, viewport_width - 1))

        for label, extra_width in list(self._wrapping_labels):
            if label is None:
                continue
            try:
                if label.parent() is None:
                    continue
                label.setMaximumWidth(max(80, base_width - extra_width))
            except RuntimeError:
                continue
        self._resize_content()

    def create_task_description_widget(self, description, responsible=None, viewers=None, access_groups=None, unknown_assignees=None):
        """Crea el bloque inicial de descripcion general de la task."""
        section = QWidget()
        section.setMinimumWidth(0)
        section.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        layout = QVBoxLayout(section)
        layout.setContentsMargins(12, 0, 8, 0)
        layout.setSpacing(0)

        raw_description = (description or "").strip()
        if not raw_description or raw_description == "No info available":
            raw_description = "Sin descripcion"

        esc_description = _html_escape(raw_description).replace("\n", "<br/>")
        roles_html = "<b>Responsible:</b> " + _html_escape(", ".join(responsible or []) or ("Unavailable" if unknown_assignees else "Unassigned"))
        if viewers:
            roles_html += "<br/><b>Viewers:</b> " + _html_escape(", ".join(viewers))
        if access_groups:roles_html += '<br/><b>Access groups:</b> '+_html_escape(', '.join(access_groups))
        if unknown_assignees:roles_html += '<br/><b>Assigned (type unavailable):</b> '+_html_escape(', '.join(unknown_assignees))
        roles_html = f"<span style='color: {COLORS['txt_body']};'>{roles_html}</span>"
        html = roles_html + "<br/><br/>" + (
            f"<span style='color: {COLORS['txt_desc_title']}; font-weight: 700; font-size: 15px;'>"
            f"Descripción de task:</span> "
            f"<span style='color: {COLORS['txt_body']};'>{esc_description}</span>"
        )

        label = QLabel(html)
        label.setObjectName("flowTaskDescription")
        label.setTextFormat(Qt.RichText)
        self._configure_wrapping_label(label, extra_width=20)
        layout.addWidget(label)
        return section

    def create_version_widget(self, version):
        """Crea el widget contenedor para una version (header morado + descripcion + comentarios)."""
        container = QWidget()
        container.setObjectName("flowVersionContainer")
        container.setMinimumWidth(0)
        container.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)

        c_layout = QVBoxLayout(container)
        c_layout.setContentsMargins(0, 0, 0, 12)
        c_layout.setSpacing(0)

        c_layout.addWidget(self._build_version_header(version))
        c_layout.addWidget(self._build_description_section(version))

        comments = version.get("comments", [])
        if comments:
            c_layout.addWidget(self._build_comments_section(comments))

        return container

    def _build_version_header(self, version):
        header = QWidget()
        header.setObjectName("flowVersionHeader")
        header.setFixedHeight(40)

        hl = QHBoxLayout(header)
        hl.setContentsMargins(16, 8, 16, 8)

        # version_number puede venir como "v007" o "v7"; normalizar a 3 digitos
        raw_vn = version.get("version_number", "")
        m = re.search(r"\d+", raw_vn or "")
        vn_text = f"v{int(m.group()):03d}" if m else (raw_vn or "v???")

        version_dt = _parse_pipesync_datetime(version.get("version_date"))
        date_text = _html_escape(_format_friendly_date(version_dt, include_time=False))
        author_text = _html_escape(version.get("created_by") or "Unknown")

        info_html = (
            f"<span style='color: {COLORS['txt_principal_strong']}; font-weight: 800;'>{vn_text}</span>"
            f"<span style='color: {COLORS['txt_secundario']};'> &nbsp;&nbsp; | &nbsp;&nbsp; subida </span>"
            f"<span style='color: {COLORS['txt_subtle']};'>{date_text}</span>"
            f"<span style='color: {COLORS['txt_secundario']};'> &nbsp;&nbsp; por </span>"
            f"<span style='color: {COLORS['txt_subtle']};'>{author_text}</span>"
        )
        info_label = QLabel(info_html)
        info_label.setObjectName("flowVersionInfo")
        info_label.setTextFormat(Qt.RichText)
        info_label.setMinimumWidth(0)
        info_label.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        info_label.setAlignment(Qt.AlignLeft | Qt.AlignVCenter)
        hl.addWidget(info_label, 1)

        time_text = _format_logged_time(version.get("logged_minutes", 0.0))
        if time_text:
            time_html = (
                f"<span style='color: {COLORS['txt_secundario']};'>Time logged: </span>"
                f"<span style='color: {COLORS['txt_subtle']};'>{time_text}</span>"
            )
            time_label = QLabel(time_html)
            time_label.setObjectName("flowVersionTimeLogged")
            time_label.setTextFormat(Qt.RichText)
            time_label.setMinimumWidth(0)
            time_label.setSizePolicy(QSizePolicy.Preferred, QSizePolicy.Preferred)
            time_label.setAlignment(Qt.AlignRight | Qt.AlignVCenter)
            hl.addWidget(time_label)

        return header

    def _build_description_section(self, version):
        section = QWidget()
        section.setMinimumWidth(0)
        section.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        sl = QVBoxLayout(section)
        sl.setContentsMargins(12, 8, 8, 8)
        sl.setSpacing(0)

        author = (version.get("created_by") or "").strip()
        title_html = (
            f"<span style='color: {COLORS['txt_desc_title']}; font-weight: 700; font-size: 15px;'>Descripción:</span>"
        )
        if author:
            title_html += (
                f"<span style='color: {COLORS['txt_desc_meta']}; font-size: 14px;'>"
                f"&nbsp;(por {_user_name_span(author)})</span>"
            )
        title_label = QLabel(title_html)
        title_label.setObjectName("flowVersionDescriptionTitle")
        title_label.setTextFormat(Qt.RichText)
        self._configure_wrapping_label(title_label, extra_width=20)
        sl.addWidget(title_label)
        sl.addSpacing(2)

        desc = (version.get("version_description") or "").strip()
        if desc:
            esc = _html_escape(desc).replace("\n", "<br/>")
            content_html = f"<span style='color: {COLORS['txt_body']};'>{esc}</span>"
        else:
            content_html = f"<span style='color: {COLORS['txt_body']};'>Sin descripción</span>"

        content_label = QLabel(content_html)
        content_label.setObjectName("flowVersionDescriptionContent")
        content_label.setTextFormat(Qt.RichText)
        self._configure_wrapping_label(content_label, extra_width=20)
        content_label.setContentsMargins(12, 0, 0, 0)
        sl.addWidget(content_label)

        return section

    def _build_comments_section(self, comments):
        section = QWidget()
        section.setObjectName("flowVersionCommentsContainer")
        section.setMinimumWidth(0)
        section.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        sl = QVBoxLayout(section)
        sl.setContentsMargins(6, 0, 6, 0)
        sl.setSpacing(4)

        for comment in comments:
            sep = QFrame()
            sep.setObjectName("flowCommentSeparator")
            sep.setFrameShape(QFrame.HLine)
            sep.setFixedHeight(1)
            sl.addWidget(sep)
            sl.addWidget(self.create_comment_widget(comment))

        return section

    def _make_assigned_then_label(self, moment):
        html = _assigned_then_html(self._assignment_spans, moment)
        if not html:
            return None
        label = QLabel()
        label.setObjectName("flowAssignedThen")
        label.setTextFormat(Qt.RichText)
        label.setWordWrap(True)
        label.setText(html)
        set_custom_tooltip(label, _TOOLTIPS["assigned_then"])
        self._configure_wrapping_label(label, extra_width=30)
        return label

    def create_comment_widget(self, comment):
        """Crea el widget para un comentario con header, contenido y thumbnails."""
        w = QWidget()
        w.setObjectName("flowVersionComment")
        w.setMinimumWidth(0)
        w.setSizePolicy(QSizePolicy.Expanding, QSizePolicy.Preferred)
        wl = QVBoxLayout(w)
        wl.setContentsMargins(18, 0, 0, 8)
        wl.setSpacing(0)

        author = (comment.get("user") or "").strip()
        n_dt = _parse_pipesync_datetime(comment.get("date"))
        date_str = _format_friendly_date(n_dt, include_time=True)

        from_playlist = comment.get("from_playlist", False)
        playlist_name = (comment.get("playlist_name") or "").strip()

        author_span = (
            _playlist_author_span(author) if from_playlist else _user_name_span(author)
        )
        meta_parts = author_span + f", {_html_escape(date_str)}"
        if from_playlist:
            meta_parts += f", {_playlist_meta_span(playlist_name)}"

        header_html = (
            f"<span style='color: {COLORS['txt_desc_title']}; font-size: 15px; font-weight: 700;'>Comentario:</span>"
            f"<span style='color: {COLORS['txt_desc_meta']}; font-size: 14px;'>"
            f"&nbsp;(por {meta_parts})</span>"
        )
        header_label = QLabel(header_html)
        header_label.setObjectName("flowVersionCommentHeader")
        header_label.setTextFormat(Qt.RichText)
        self._configure_wrapping_label(header_label, extra_width=30)
        header_label.setContentsMargins(0, 8, 0, 0)
        wl.addWidget(header_label)

        assigned_then = self._make_assigned_then_label(n_dt)
        if assigned_then:
            assigned_then.setContentsMargins(0, 2, 0, 0)
            wl.addWidget(assigned_then)

        wl.addSpacing(6)

        text = (comment.get("text") or "").strip()
        if text:
            esc = _html_escape(text).replace("\n", "<br/>")
            content_html = f"<span style='color: {COLORS['txt_body']};'>{esc}</span>"
            content_label = QLabel(content_html)
            content_label.setObjectName("flowVersionCommentContent")
            content_label.setTextFormat(Qt.RichText)
            self._configure_wrapping_label(content_label, extra_width=30)
            content_label.setContentsMargins(12, 0, 0, 0)
            wl.addWidget(content_label)

        # Attachments con frame info
        attachments = comment.get("attachments", []) or []
        frame_texts = self._frame_texts_from_attachment_info(comment.get("attachment_info"))
        if attachments:
            wl.addWidget(
                self.create_thumbnails_widget(
                    attachments, frame_texts, comment.get("note_db_id")
                )
            )

        for reply in comment.get("replies", []) or []:
            wl.addWidget(self.create_reply_widget(reply, from_playlist=from_playlist))

        return w

    def create_reply_widget(self, reply, from_playlist=False):
        reply_widget = QWidget()
        reply_widget.setObjectName("flowVersionCommentReply")
        reply_layout = QVBoxLayout(reply_widget)
        reply_layout.setSpacing(4)
        reply_layout.setContentsMargins(30, 4, 0, 4)

        author = (reply.get("user") or "").strip()
        r_dt = _parse_pipesync_datetime(reply.get("date"))
        date_str = _format_friendly_date(r_dt, include_time=True)

        author_span = (
            _playlist_author_span(author) if from_playlist else _user_name_span(author)
        )
        header_html = (
            f"<span style='color: {COLORS['txt_desc_meta']}; font-size: 14px;'>"
            f"{author_span}</span>"
            f"<span style='color: {COLORS['txt_desc_meta']}; font-size: 13px;'>&nbsp;{_html_escape(date_str)}</span>"
        )
        header_label = QLabel(header_html)
        header_label.setTextFormat(Qt.RichText)
        header_label.setWordWrap(True)
        reply_layout.addWidget(header_label)

        text = (reply.get("text") or "").strip()
        if text:
            esc = _html_escape(text).replace("\n", "<br/>")
            content_label = QLabel(f"<span style='color: {COLORS['txt_body']};'>{esc}</span>")
            content_label.setTextFormat(Qt.RichText)
            content_label.setWordWrap(True)
            content_label.setContentsMargins(12, 0, 0, 0)
            reply_layout.addWidget(content_label)

        return reply_widget

    @staticmethod
    def _frame_texts_from_attachment_info(attachment_info):
        out = []
        if not attachment_info:
            return out
        try:
            data = json.loads(attachment_info)
        except (TypeError, ValueError):
            return out
        if not isinstance(data, list):
            return out
        for entry in data:
            if isinstance(entry, dict) and entry.get("frame") is not None:
                out.append(f"Frame {entry['frame']}")
            else:
                out.append("Sin Frame Number")
        return out

    def _populate_thumbnails_widget(self, thumbs_w, attachment_paths, frame_texts, note_db_id=None):
        """(Re)llena el layout horizontal de thumbnails de `thumbs_w`.

        Separado de create_thumbnails_widget para poder reconstruir los
        thumbnails de una nota in-place (mismo objectName, mismo ancho 150,
        mismo filtro de extensiones y mismo label de frame) cuando el
        Shift+Click sobre un thumbnail trae attachments nuevos desde Flow.
        """
        if frame_texts is None:
            frame_texts = []

        tl = thumbs_w.layout()
        while tl.count():
            item = tl.takeAt(0)
            child = item.widget()
            if child is not None:
                child.setParent(None)
                child.deleteLater()

        valid_idx = 0
        for path in attachment_paths:
            if not path.lower().endswith((".jpg", ".jpeg", ".png", ".tiff", ".tif")):
                continue
            col = QWidget()
            cl = QVBoxLayout(col)
            cl.setContentsMargins(0, 0, 0, 0)
            cl.setSpacing(4)

            btn = ThumbnailButton(
                path, note_db_id=note_db_id, refresh_callback=self._on_thumbnail_shift_click
            )
            cl.addWidget(btn)
            if btn.waiting:
                self._waiting_thumbnails.setdefault(btn.image_key, []).append(btn)

            frame_text = (
                frame_texts[valid_idx] if valid_idx < len(frame_texts) else "Sin Frame Number"
            )
            lab = QLabel(frame_text)
            lab.setObjectName("flowVersionCommentAttachment")
            lab.setFixedWidth(150)
            lab.setAlignment(Qt.AlignCenter)
            cl.addWidget(lab)

            tl.addWidget(col)
            valid_idx += 1

        tl.addStretch(1)

    def _load_waiting_thumbnails(self):
        """Pide las imagenes que faltan. Un lector por vez: al terminar se vuelve a mirar."""
        if not _is_widget_alive(self) or getattr(self, "_closing", False):
            return
        for name, worker in self._active_refresh_workers.items():
            if isinstance(name, tuple) and not worker.signals.finished:
                return
        keys = list(self._waiting_thumbnails)
        if not keys:
            return
        _LIVE_LOADERS[:] = [loader for loader in _LIVE_LOADERS if not loader.signals.finished]
        loader = ThumbnailLoader(keys)
        loader.signals.loaded.connect(self._on_thumbnail_loaded)
        # Va despues de release(), que se conecto primero.
        loader.signals.done.connect(self._load_waiting_thumbnails, Qt.QueuedConnection)
        _LIVE_LOADERS.append(loader)
        # Mismo registro que el Shift+Click: closeEvent ya los cancela a todos.
        self._thumbnail_turn += 1
        self._active_refresh_workers[("thumbnails", self._thumbnail_turn)] = loader
        try:
            QThreadPool.globalInstance().start(loader)
        except Exception:
            loader.signals.release()
            raise

    def _cancel_thumbnails(self):
        for name in [n for n in self._active_refresh_workers if isinstance(n, tuple)]:
            self._active_refresh_workers.pop(name).cancel()
        self._waiting_thumbnails = {}

    def _on_thumbnail_loaded(self, key, image):
        """Slot (hilo principal): le pone la imagen a los botones de ese archivo."""
        if not _is_widget_alive(self) or getattr(self, "_closing", False):
            return
        buttons = self._waiting_thumbnails.pop(key, None)
        if not buttons:
            return
        pixmap = QPixmap.fromImage(image)
        for button in buttons:
            if _is_widget_alive(button):
                button.show_pixmap(pixmap)

    def create_thumbnails_widget(self, attachment_paths, frame_texts=None, note_db_id=None):
        """Layout horizontal de thumbnails con label "Frame N" debajo de cada uno."""
        thumbs_w = QWidget()
        thumbs_w.setObjectName("flowVersionCommentThumbnails")
        tl = QHBoxLayout(thumbs_w)
        tl.setContentsMargins(12, 8, 0, 8)
        tl.setSpacing(8)

        self._populate_thumbnails_widget(thumbs_w, attachment_paths, frame_texts, note_db_id)

        if note_db_id:
            self._thumbnail_widgets_by_note[note_db_id] = thumbs_w

        return thumbs_w

    @in_project_scope
    def _on_thumbnail_shift_click(self, note_db_id):
        """Dispara el refresh de attachments de una nota desde Flow o ShotSync (Shift+Click)."""
        if not note_db_id:
            return
        if note_db_id in getattr(self, "_active_refresh_workers", {}):
            debug_print(
                f"Shift+Click ignorado: ya hay un refresh en curso para note_id={note_db_id}."
            )
            return

        try:
            from LGA_NKS_Shared.LGA_NKS_ContextProfile import is_shotsync_backend
        except ImportError:
            is_shotsync_backend = lambda: False

        if is_shotsync_backend():
            db_path = get_pipesync_db_path("pipesync.db")
            cache_dir = str(Path(db_path).parent) if db_path else ""
            debug_print(
                f"Shift+Click (ShotSync): refrescando attachments para note_id={note_db_id}"
            )
            worker = ShotSyncRefreshNoteAttachmentsWorker(
                note_db_id, db_path, cache_dir=cache_dir
            )
            worker.signals.result_ready.connect(self._handle_refresh_note_attachments_result)
            worker.signals.error.connect(self._handle_refresh_note_attachments_error)
            self._active_refresh_workers[note_db_id] = worker
            QThreadPool.globalInstance().start(worker)
            return

        install_root = _resolve_pipesync_install_root()
        if install_root is None:
            # macOS (u otra plataforma no-Windows): sin raiz de instalacion
            # confiable todavia (ver docstring de _resolve_pipesync_install_root).
            # No es un caso de "actualizar PipeSync": es una plataforma sin
            # soporte implementado aun, asi que no se muestra el modal de
            # "Update PipeSync" (seria un mensaje enganoso en Studio con
            # PipeSync al dia). Se loguea y no se hace nada mas.
            debug_print(
                f"Shift+Click: refresh de attachments no soportado todavia en "
                f"{platform.system()} (falta definir la raiz de instalacion de mac).",
                level="warning",
            )
            return

        script_path = _resolve_refresh_note_attachments_script(install_root)
        if not os.path.exists(script_path):
            debug_print(
                f"refresh_note_attachments.py no encontrado en {script_path}. "
                "Hace falta actualizar PipeSync a una version que lo incluya.",
                level="warning",
            )
            show_warning(
                self,
                "PipeSync Client Update Required",
                "Update PipeSync Client to use this feature.",
            )
            return

        python_path = _resolve_pipesync_python_interpreter(install_root)
        if not python_path:
            debug_print(
                "No se encontro un interprete de Python valido para refrescar attachments.",
                level="error",
            )
            return

        cache_dir = _resolve_pipesync_cache_dir()
        debug_print(
            f"Shift+Click: forzando refresh de attachments para note_id={note_db_id} "
            f"(install_root={install_root}, cache_dir={cache_dir})"
        )
        worker = RefreshNoteAttachmentsWorker(note_db_id, python_path, script_path, cache_dir)
        worker.signals.result_ready.connect(self._handle_refresh_note_attachments_result)
        worker.signals.error.connect(self._handle_refresh_note_attachments_error)
        QThreadPool.globalInstance().start(worker)

    def _rebuild_note_thumbnails(self, note_id, attachment_paths, frame_texts, success_log):
        """Reconstruye in-place los thumbnails de note_id (o vacia la fila con listas vacias).

        Comun a los status repoblables ("downloaded"/"partial" con paths nuevos,
        y "no_attachments" con listas vacias): busca el widget vivo y lo
        repuebla, o loguea si ya no existe (ventana cerrada/refrescada entre
        el Shift+Click y la respuesta del script).
        """
        if not _is_widget_alive(self) or getattr(self, "_closing", False):
            return
        thumbs_w = self._thumbnail_widgets_by_note.get(note_id)
        if thumbs_w is None:
            debug_print(
                f"No se encontro el widget de thumbnails para note_id={note_id} "
                "(la ventana pudo haberse refrescado o cerrado mientras corria el refresh).",
                level="warning",
            )
            return

        try:
            self._populate_thumbnails_widget(thumbs_w, attachment_paths, frame_texts, note_id)
            self._load_waiting_thumbnails()
            debug_print(success_log)
        except RuntimeError:
            # El widget C++ ya fue destruido (p.ej. se cerro el panel entre el
            # Shift+Click y la respuesta del script).
            debug_print(
                f"Widget de thumbnails de note_id={note_id} ya no existe, se descarta el refresh.",
                level="warning",
            )

    def _handle_refresh_note_attachments_result(self, result):
        """Slot (hilo principal): reconstruye los thumbnails de la nota con el JSON del script."""
        note_id = result.get("note_id") if isinstance(result, dict) else None
        if note_id is not None and hasattr(self, "_active_refresh_workers"):
            self._active_refresh_workers.pop(note_id, None)
        if not _is_widget_alive(self) or getattr(self, "_closing", False):
            return
        if not isinstance(result, dict):
            debug_print(
                f"Refresh de attachments devolvio un JSON valido pero no es un objeto: {result!r}",
                level="error",
            )
            return

        status = result.get("status")
        message = result.get("message") or ""

        if status == "error":
            # El script NO toca archivos/DB en este caso (no borra lo viejo ni
            # vacia la fila), asi que tampoco tocamos la UI: sigue mostrando
            # lo que ya habia, que sigue siendo valido.
            debug_print(
                f"Error refrescando attachments de note_id={note_id}: {message}",
                level="error",
            )
            return

        if status in ("no_sg_id", "stale_note"):
            # no_sg_id: nota escrita localmente por el Push, todavia sin volver
            # de Flow. stale_note: la nota fue reemplazada por un sync de Flow
            # mientras corria el refresh. En los dos casos no hay nada
            # confiable para reconstruir; no se toca la UI.
            debug_print(
                f"Refresh de attachments para note_id={note_id}: {status} ({message}). "
                "Nada que reconstruir."
            )
            return

        if status == "no_attachments":
            # Flow ya no tiene attachments para esta nota: el script vacio
            # attachment_info/local_attachment_paths en la DB. Si no se
            # repuebla aca, quedan ThumbnailButton viejos en pantalla
            # mostrando imagenes que la DB ya no referencia.
            self._rebuild_note_thumbnails(
                note_id,
                [],
                [],
                f"Thumbnails de note_id={note_id} vaciados (Flow ya no tiene attachments).",
            )
            return

        if status not in ("downloaded", "partial"):
            debug_print(
                f"Refresh de attachments para note_id={note_id}: status desconocido '{status}'.",
                level="warning",
            )
            return

        attachment_paths = result.get("local_attachment_paths") or []
        attachment_info_raw = json.dumps(result.get("attachment_info") or [])
        frame_texts = self._frame_texts_from_attachment_info(attachment_info_raw)
        self._rebuild_note_thumbnails(
            note_id,
            attachment_paths,
            frame_texts,
            f"Thumbnails de note_id={note_id} reconstruidos in-place (status={status}).",
        )
        if status == "partial":
            failed_count = int(result.get("failed_count") or 0)
            detail_msg = (
                f"Downloaded {len(attachment_paths)} attachment(s), but {failed_count} failed."
                if failed_count
                else "Some attachments could not be downloaded."
            )
            show_warning(self, "Partial Refresh", detail_msg)

    def _handle_refresh_note_attachments_error(self, error_msg, note_db_id):
        """Slot (hilo principal, misma conexion en cola que result_ready)."""
        if note_db_id is not None and hasattr(self, "_active_refresh_workers"):
            self._active_refresh_workers.pop(note_db_id, None)
        debug_print(
            f"Error refrescando attachments de note_id={note_db_id}: {error_msg}",
            level="error",
        )
        if not _is_widget_alive(self) or getattr(self, "_closing", False):
            return
        show_warning(
            self,
            "Refresh Failed",
            "Could not refresh attachments.",
        )

    def _result_widgets(self, results):
        """Las secciones de los resultados, en orden. Cada una se arma al pedirla."""
        for result in results:
            yield self.create_task_description_widget(
                result.get("description", ""),
                result.get("responsible_assignees", []), result.get("viewers", []),
                result.get('access_groups', []), result.get('unknown_assignees', []),
            )
            for version in result.get("versions", []):
                yield self.create_version_widget(version)

    def _add_pending_widgets(self, pending):
        """Agrega de a poco lo que quedo debajo del borde de la ventana."""
        if (
            not _is_widget_alive(self)
            or getattr(self, "_closing", False)
            or pending is not self._pending_widgets
        ):
            return  # se cerro, o ya se pidio otro shot
        limit = time.perf_counter() + PENDING_WIDGETS_SLICE
        try:
            for widget in pending:
                self.scroll_layout.addWidget(widget)
                self._show_sections([widget])
                if time.perf_counter() > limit:
                    break
            else:
                self._pending_widgets = None
        except Exception as e:
            # El generador ya no sigue: sin esto la ventana quedaba esperando el resto.
            debug_print(f"Error armando las versiones que faltaban: {e}", level="error")
            self._pending_widgets = None
        self._update_wrapping_widths()
        self._load_waiting_thumbnails()
        if self._pending_widgets is not None:
            QtCore.QTimer.singleShot(0, lambda: self._add_pending_widgets(pending))
        else:
            self._schedule_fit()

    def display_results(self, results):
        """Muestra los resultados recopilados en el scroll area."""
        debug_print("Displaying results...")

        # Limpiar contenido anterior
        self._cancel_thumbnails()
        self._pending_widgets = None
        for i in reversed(range(self.scroll_layout.count())):
            child = self.scroll_layout.itemAt(i).widget()
            if child:
                child.setParent(None)
        self._wrapping_labels = []
        self._assignment_spans = []
        self._thumbnail_widgets_by_note = {}

        if not results:
            no_results_label = QLabel("No se encontraron resultados")
            no_results_label.setAlignment(Qt.AlignCenter)
            no_results_label.setStyleSheet(
                f"color: {UIColor.TEXT_DIM}; font-size: 14px;"
            )
            self.scroll_layout.addWidget(no_results_label)
            self._open_fitted()
            return

        # Titulo + historial: datos del primer resultado (una task por invocacion).
        first = results[0]
        task_sg_id = int(first.get("task_sg_id") or 0)
        if task_sg_id > 0:
            self._assignment_spans = load_assignment_history(task_sg_id)
            debug_print(
                f"Historial de assignees: {len(self._assignment_spans)} tramos "
                f"para task_sg_id={task_sg_id}"
            )

        history_band = build_assignment_history_band(
            self._assignment_spans, _get_history_accent_color, parent=self.scroll_content
        )
        if history_band:
            self.scroll_layout.addWidget(history_band)

        # Primero lo que llena la ventana, para que el texto salga enseguida y sin
        # huecos. Lo que queda debajo del borde entra por partes, sin trabar.
        room = max(self._auto_height_cap(), self.height())
        pending = self._result_widgets(results)
        for widget in pending:
            self.scroll_layout.addWidget(widget)
            room -= self._section_height(widget)
            if room < 0:
                self._pending_widgets = pending
                break

        # setWindowFlags puede recrear la ventana: el titulo va despues.
        self.setWindowFlags(self.windowFlags() | Qt.Window)
        self._set_window_title(
            first.get("shot_code", ""),
            first.get("task_type", ""),
        )
        self._open_fitted()
        self._load_waiting_thumbnails()
        if self._pending_widgets is not None:
            QtCore.QTimer.singleShot(0, lambda: self._add_pending_widgets(pending))
        debug_print("Results displayed successfully.")


def main(task_name=None, align_left=False, previous_placement=None, activate=True):
    """Abre el Shot Info del shot del playhead.

    task_name: task a mostrar; None la resuelve en el playhead.
    align_left: abrir contra el borde izquierdo de la pantalla en vez de
        centrada. Lo usa el flujo de review (LGA_NKS_ShotInfoOnReview).
    previous_placement: (QPoint, ancho) de la ventana a la que reemplaza.
    activate: False la muestra sin sacarle el foco a la ventana que la pidio.
    """
    hiero_ops = HieroOperations()
    results, reason = hiero_ops.load(task_name)
    if reason:
        show_warning(None, "Shot Info", reason)
        return
    # Todo lo que sigue corre con la app de ese shot, no con la del timeline: en un
    # timeline puede haber proyectos de las dos.
    with project_scope(hiero_ops.target):
        if is_client_context():
            _refresh_user_colors()
        _open_window(hiero_ops, results, align_left, previous_placement, activate)


def _open_window(hiero_ops, results, align_left, previous_placement, activate):
    global app, window
    if not QApplication.instance():
        app = QApplication(sys.argv)
    else:
        app = QApplication.instance()
    window = GUIWindow(hiero_ops)
    window.set_opening_placement(
        align_left=align_left, previous_placement=previous_placement
    )
    # Antes del primer show(), que ocurre dentro de display_results: puesto
    # despues no tiene efecto y la ventana se activa igual.
    if not activate:
        window.setAttribute(Qt.WA_ShowWithoutActivating, True)
    debug_print(f"Results: {results}")
    window.display_results(results)
    window.show()
    window.apply_keep_on_top()
    app.exec_()


if __name__ == "__main__":
    main()
