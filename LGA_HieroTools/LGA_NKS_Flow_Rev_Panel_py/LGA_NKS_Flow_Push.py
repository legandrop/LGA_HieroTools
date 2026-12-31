"""
____________________________________________________________________

  LGA_NKS_Flow_Push v4.35 | Lega

  Envia a flow nuevos estados de las tasks comps.
  En algunos estados permite enviar un mensaje a la version
  También actualiza la base de datos local para mantenerla sincronizada
  Muestra thumbnails de imagenes capturadas en el dialogo de notas para referencia visual
  y envía las imagenes a la nota en Flow
  Actualizado para ser compatible con ambos sistemas de nomenclatura:
  - PROYECTO_SEQ_SHOT_DESC1_DESC2 (5 bloques con descripción)
  - PROYECTO_SEQ_SHOT (3 bloques simplificado)

  v4.35: Si el chequeo previo no contesta en 30 s, suelta el boton, avisa y descarta
         la respuesta tardia. Despues del click no guarda clips de Hiero, solo su
         guid(). Si se frena a mitad de varios clips, dice cuales salieron y cuales no.
  v4.34: El chequeo previo va en otro hilo: con ShotSync congelaba Nuke Studio
         ~0,9 s en cada click. Los clips, las rutas y las versiones se leen al
         hacer click, y sigue siendo la sesion del momento. Antes de escribir,
         el Worker vuelve a mirar que no hayan cambiado el contexto ni la sesion.
         Sigue solo con Nuke Studio libre. La ventana de la nota dice la version.
  v4.33: No repite carpetas en sys.path en cada click.
  v4.32: El tag de XYplorer usa la ruta del clip que se pusheo, leida en el
         hilo principal al empezar. Antes el Worker recorria el timeline con
         la API de Hiero desde su hilo, buscandola por nombre de archivo.
  v4.31: Se va la copia a Flow: en ShotSync se escribe solo en ShotSync.
  v4.30: Ofrecer solo la task se decide por error_code y no por el texto del
         error. Los avisos pasan a Push Status.
  v4.29: En client cada clip se pushea con la app que tiene su proyecto: la
         base local, el servidor y el aviso salen de la misma eleccion
         (LGA_NKS_ProjectBackend). Si no se sabe, no escribe nada y avisa.
         El conector de Flow anda tambien con PipeSync Client sola.
         El estado y la nota quedan en la base local en la version del clip,
         como en el servidor. Iban siempre a la ultima.
         La nota local de ShotSync guarda su numero (note_sg_id): sin el, el
         sync siguiente la agregaba otra vez y quedaba repetida.
  v4.28: push_from_selected_clips() reutiliza el resultado de preflight al
         llamar Push_Task_Status() en push simple y multiple, evitando
         invocaciones repetidas de ShotSync.exe --session-info en hilo UI.
  v4.27: El QueueListener del log de la corrida anterior se detiene y se
         cierra su FileHandler: se guarda en el logger (global del
         proceso), porque el Flow Panel recarga este archivo como modulo
         nuevo dos veces por Push. Antes cada Push dejaba dos hilos y sus
         archivos abiertos (medido 2026-12-17: 19 a 42 hilos en 9 Push).
  v4.26: El log anota los handles del proceso y los hilos de Python al
         empezar el Push y al terminar cada Worker ([Handles]), para
         rastrear la fuga de handles de NKS (docs/Docu_Fuga_Handles.md).
  v4.25: Dispara Dual-Write silencioso en segundo plano hacia shotsync-gateway
         en contexto Studio con los flow_ids exactos y staging síncrono de
         ReviewPic_Cache/extra_images antes de la limpieza en finally.
  v4.24: Si alguna imagen no llega a la nota, ReviewPic_Cache ya no se
         borra (antes se borraba igual y la captura se perdia). El timeout
         del conector suma 15 s por imagen para sus reintentos de subida.
  v4.23: Despues de escribir el estado de la task en pipesync.db, avisa a
         PipeSync abierto (LGA_NKS_PipeSyncEvents) para que el cambio se vea
         al instante en todos sus tabs.
  v4.22: Manda el playhead. Con 0 o 1 clip seleccionado en el track de la
         task se pushea el clip bajo el playhead, aunque el seleccionado sea
         otro (antes ganaba el seleccionado y se pusheaba el shot
         equivocado). Con 2 o mas se pushean los seleccionados solo si uno
         esta bajo el playhead; si no, cartel y no se pushea nada.
  v4.21: Una Submission Note vacia se confirma antes de guardar ("Save
         empty" / "Write it"): un OK sin texto dejaba el slate sin nota, o
         borraba la que habia, sin avisar.
  v4.20: Ctrl+Alt+Click en Rev Dir lee la Submission Note y el estado de la
         task de pipesync.db (el sync de Reviewer y Coordinator ya baja los
         tres campos): la ventana abre al instante, sin pasar por Flow. Si la
         base no los tiene (columnas viejas, version sin sincronizar, NULL o
         nombre ambiguo), cae a la lectura de Flow de siempre. Como la base
         puede estar vieja, al guardar el conector compara contra Flow lo que
         mostro el dialogo (submission_expected) y, si cambio, no guarda y la
         fila de la base vuelve a NULL para que la proxima vez lea de Flow.
         Al guardar bien, los tres campos se escriben en la base local, en la
         fila de esa Version (por version_sg_id) y solo si el sync ya la
         mantiene.
  v4.19: Submitting For y Media Color van en UNA fila y con ArrowComboBox
         (la flecha del pack a la vista): con la hoja sola no se veia que
         desplegaban opciones. Submitting For ofrece WIP y FINAL.
  v4.18: Submission Note del slate de entrega (submission_mode, llamado por
         Ctrl+Alt+Click en Rev Dir). Lee en background los valores que ya
         tiene la Version exacta del clip, abre el dialogo de notas con los
         selectores Submitting For y Media Color y sin imagenes, y el push
         guarda los tres campos en la Version en vez de crear una Note.
  v4.17: El proyecto se busca en pipesync.db sin distinguir mayusculas:
         en Client la ruta llega en minuscula (N:/vfx-proja) y la DB
         guarda PROJA, asi que el shot no aparecia.
  v4.16: Borrar ReviewPic_Cache ya no da por borrado lo que sigue ahi:
         los fallos se juntan, un archivo de solo lectura se destraba, y
         si la carpeta es un enlace no se toca. Devuelve True solo si ya
         no esta en disco.
  v4.15: El texto de la nota queda escrito en el log al arrancar el Worker.
         Solo viajaba por stdin al conector: si Flow no creaba la nota, el
         texto se perdia sin copia en ningun lado.
  v4.14: Los dialogos y carteles llevan la fuente del pack
         (apply_ui_font), tambien al sumar thumbnails arrastrados;
         sin eso salian con la fuente del host.
  v4.13: "Delete all saved review images from disk" lleva lgaLabeled:
         sin la propiedad la hoja del pack deja el texto pegado al
         cuadrito (spacing 0).
  v4.12: El cartel de verificacion de version ya no responde a Enter:
         Cancelar era el default pero sin marca visual. ESC cancela.
  v4.11: Migracion al modulo de estilo LGA_UI_Style_HieroTools: InputDialog,
         PushVersionDialog, el selector de version de Shift+Click y el dialogo
         multi-clip usan Style.FORM/BTN_PRIMARY y tokens de Color en el HTML;
         las preguntas pasan a ask_question() y los carteles sueltos a
         styled_message_box()/show_warning(). Sin cambios de logica.
  v4.10: Los carteles de aviso pasan al helper LGA_NKS_MessageBox con el
         estilo del pack.
  v4.09: Los estados que piden nota salen de NOTE_CAPABLE_CODES
         (LGA_NKS_Flow_Status_Config) via is_note_capable(). Estaban
         hardcodeados en cuatro listas identicas dentro de este archivo, dos
         de ellas en el mismo flujo de Push_Task_Status: una decidia si se
         abria el InputDialog y la otra con que argumentos se armaba el
         Worker. Suma "revprd" (Rev Prod), que no estaba en ninguna.
  v4.08: El dialogo de notas acepta media arrastrada. Al arrastrar png/jpg
         sobre la ventana aparece el cartel "Drop to add media" y al soltar
         se suman los thumbs debajo de las capturas de ReviewPic. Esa media
         viaja al conector por separado (extra_images) y se sube a la nota
         con su nombre original, no con la convencion de anotaciones. El
         checkbox de borrado y la x de cada thumb siguen borrando solo las
         capturas del cache: la media arrastrada nunca se toca en disco.
         La nota se crea aunque el mensaje quede vacio si hay imagenes que
         adjuntar, y un attach parcial ahora se avisa por ventana.
  v4.07: Soporte de la task CG (contexto client). Los clips del track _cg_
         pasan el filtro aunque el filename lleve una disciplina (layout,
         lighting, ...) en vez de un token de task; los demas tracks conservan
         el filtro historico. La familia CG la resuelve normalize_task_name.
         La DB local discrimina por stream
         (version_code) al buscar/actualizar versiones de CG que comparten
         numero, y los fallbacks de task tambien normalizan.
  v4.06: status_translation y task_status_dict salen de LGA_NKS_Flow_Status_Config,
         que es la misma fuente que usa el panel para armar los botones.

  v4.05: Limpieza de codigo muerto: se elimina la clase ShotGridManager del panel
         (nunca se instanciaba, el push va siempre por el conector), el dialogo
         MultipleShotsDialog, _show_task_selection_dialog, DBManager.find_project
         y los imports sin uso tempfile/shotgun_api3.
  v4.04: La DB local se escribe solo con lo que Flow confirmó (dict "applied"
         del conector). Si falla el estado de la Task en Flow, el push falla y
         no se escribe nada en la DB. El estado de Version se replica tal cual
         lo aplicó Flow y la nota local solo se agrega si Flow creó la nota.
  v4.03: Si Flow encuentra proyecto/shot/task pero no encuentra Version, pregunta
         si se quiere actualizar solo el estado de la Task sin enviar mensaje.
  v4.02: Los errores del Worker de Push y del callback post-push se muestran con
         QMessageBox, evitando fallos silenciosos cuando el conector no completa.

  v4.01: file_path propagado al conector (LGA_NKS_Flow_Push_connector) vía JSON
         para que también use extract_project_name_from_path. El conector además
         normaliza task_name y busca versiones con aliases inversos (_compo_, _cmp_).
  v4.00: Extracción de project_name desde el segmento de ruta "VFX-NOMBRE"
         en lugar del prefijo del filename. file_path se propaga por toda la
         cadena: push_from_selected_clips → Push_Task_Status → Worker/InputDialog.
         Fallback al método anterior si no se encuentra el patrón VFX-.
         Ver docs/Docu_ProjectName_Extraction.md.
  v3.99: Muestra ventana al iniciar el push listando clips cuya task en el filename no coincide con el nombre del track. Solo avisa, no bloquea ni modifica el push.
  v3.98: Prioriza selección explícita del usuario sobre playhead en push multi-task.
         Mejora logs para detallar clips seleccionados, filtrados y procesados.
  v3.97: Soporte multi-task: Push busca clips en todos los TASK_EXR_TRACKS (comp + roto).
         Cuando hay clips de múltiples tasks, muestra dialog para elegir a cuál aplicar el status.
  v3.96: Actualiza el módulo LGA_NKS_Flow_Push_connector.py para que funcione con el sistema de nombres sin descripción.
  v3.95: Agrega aplicación de tags en xyplorer después de actualizar estados exitosamente.
         Si xyplorer no está abierto, simplemente no aplica el tag sin dar error ni crashear el script.
  v3.94: Agrega ruta principal de Python dentro de PipeSync.app para macOS
  v3.93: Agrega método centralizado de selección con función push_from_selected_clips() que usa LGA_NKS_GetClip (Método 2 híbrido).
         Soporta selecciones múltiples del track TRACK_comp_EXR con límite de 4 clips (requiere confirmación).
         Mantiene compatibilidad con Push_Task_Status() para llamadas desde paneles.
  v3.91: Elimina la verificación de versiones con Flow duplicada en el Worker y envía comentarios a la version correcta del clip
  v3.90: Verifica si la version actual es la más alta y muestra un dialogo de advertencia si no lo es
  v3.89: Sistema de resumen con DEBUG_RESUMEN para mostrar solo información esencial
  v3.88: Fix timeout + detección correcta de shot_code con base_name sin versión
  v3.87: Logs detallados de envío de imágenes + Fix extracción de versión
____________________________________________________________________

"""

import os
import gc
import re
import sqlite3
import platform
import glob
import shutil
import json
import logging
import queue
from logging.handlers import QueueHandler, QueueListener
# QtCore classes ahora vienen del adapter (se asignarán después del import)
import datetime
import time
import subprocess  # Importar subprocess para abrir archivos
import sys
from pathlib import Path
import hiero.core
import hiero.ui
import ctypes
import ctypes.wintypes
import threading

shared_dir = Path(__file__).parent.parent / "LGA_NKS_Shared"
if str(shared_dir) not in sys.path:
    sys.path.insert(0, str(shared_dir))

# Importar shareds de dominio Flow
flow_shared_dir = shared_dir
from SecureConfig_Reader import get_flow_credentials

# Importar utilidades de naming
from LGA_NKS_Flow_NamingUtils import (
    extract_shot_code,
    extract_project_name,
    extract_project_name_from_path,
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
        get_clips_to_process,
        get_selected_clips,
        find_clip_at_playhead_in_track,
        is_clip_at_playhead,
        TASK_EXR_TRACKS,
        TRACK_cg_EXR,
        CG_TASK_NAME,
    )

    # Sincronizar el debug con el módulo utilitario
    from LGA_NKS_Shared import LGA_NKS_GetClip as clip_utils

    # Se sincronizará después cuando DEBUG se defina
else:
    debug_print("ERROR: No se encontró el módulo LGA_NKS_GetClip")

# LGA_NKS_TaskSelectionDialog y LGA_NKS_TaskMismatchDialog se importan de forma lazy
# (dentro de push_from_selected_clips) para evitar problemas de inicialización Qt.

# Importar compatibilidad Qt para Hiero Panels
from LGA_NKS_Shared.LGA_QtAdapter_HieroTools import (
    QtWidgets,
    QtGui,
    QtCore,
    Qt,
    QShortcut,
    is_widget_alive,
)
from LGA_NKS_Shared.LGA_NKS_PipeSyncPreflight import validate_push_preflight
from LGA_NKS_Shared.LGA_NKS_PipeSyncPaths import get_pipesync_db_path
from LGA_NKS_Shared.LGA_NKS_ContextProfile import (
    get_backend_label,
    get_context_mode,
    is_shotsync_backend,
)
from LGA_NKS_Shared.LGA_NKS_ProjectBackend import (
    in_project_scope,
    not_written_message,
    project_scope,
    resolve_clip_backend,
    write_blocker,
)
from LGA_NKS_Shared.LGA_NKS_ShotSync_DualWrite import enqueue_dual_write
from LGA_NKS_Shared.LGA_NKS_TimelineChange import MAX_WAIT_S, in_progress, window_frozen
from LGA_NKS_Shared.LGA_NKS_Flow_Status_Config import (
    get_status_translation,
    get_task_status_dict,
    is_note_capable,
)
from LGA_NKS_Shared.LGA_NKS_MessageBox import (
    show_info,
    show_warning,
    show_error,
    ask_question,
    styled_message_box,
)
from LGA_NKS_Shared.LGA_UI_Style_HieroTools import Style, Color, Metric, apply_ui_font
from LGA_NKS_Shared.LGA_NKS_ArrowComboBox import ArrowComboBox
from LGA_NKS_Shared.LGA_NKS_Slate_Config import (
    DELIVERY_QUEUE_CODES,
    FIELD_MEDIA_COLOR,
    FIELD_SUBMISSION_NOTE,
    FIELD_SUBMITTING_FOR,
    MEDIA_COLOR_OPTIONS,
    SUBMITTING_FOR_OPTIONS,
    submission_values,
)

# Reasignar clases para compatibilidad con código existente
QRunnable = QtCore.QRunnable
Slot = QtCore.Slot
QThreadPool = QtCore.QThreadPool
Signal = QtCore.Signal
QObject = QtCore.QObject
QApplication = QtWidgets.QApplication
QMessageBox = QtWidgets.QMessageBox
QDialog = QtWidgets.QDialog
QVBoxLayout = QtWidgets.QVBoxLayout
QHBoxLayout = QtWidgets.QHBoxLayout
QPlainTextEdit = QtWidgets.QPlainTextEdit
QPushButton = QtWidgets.QPushButton
QLabel = QtWidgets.QLabel
QScrollArea = QtWidgets.QScrollArea
QWidget = QtWidgets.QWidget
QCheckBox = QtWidgets.QCheckBox
QComboBox = QtWidgets.QComboBox
QGridLayout = QtWidgets.QGridLayout

QKeySequence = QtGui.QKeySequence
QPixmap = QtGui.QPixmap
QIcon = QtGui.QIcon

# Traduccion label -> codigo de Flow y catalogo de estados. La fuente unica es
# LGA_NKS_Flow_Status_Config: antes esto estaba copiado aca, en el conector y en
# Pull, y las copias se desincronizaron (colores distintos para el mismo estado).
status_translation = get_status_translation()
task_status_dict = get_task_status_dict()

# Variable global para activar/desactivar tags de XYplorer
XYPlorer_Tags = True

# Variables globales de logging (valores por defecto del MD)
DEBUG = True
DEBUG_CONSOLE = False
DEBUG_LOG = True
DEBUG_RESUMEN = False
script_start_time = None
debug_log_listener = None
debug_messages = []
resumen_messages = []
_ACTIVE_FLOW_VERSION_LOAD_WORKERS = []

# Sincronizar debug con el módulo utilitario
try:
    clip_utils.DEBUG = DEBUG
except:
    pass  # Si no se importó el módulo, ignorar


class RelativeTimeFormatter(logging.Formatter):
    """Formatter con hora absoluta y tiempo relativo desde el inicio."""

    def format(self, record):
        global script_start_time
        if script_start_time is None:
            script_start_time = record.created

        relative_time = record.created - script_start_time
        record.relative_time = f"{relative_time:.3f}s"
        return super().format(record)


def setup_debug_logging(script_name="FlowPush"):
    """Configura el logging para escribir SOLO en archivo."""
    global debug_log_listener

    log_filename = f"debugPy_{script_name}.log"
    log_file_path = os.path.join(
        os.path.dirname(__file__), "..", "logs", log_filename
    )

    os.makedirs(os.path.dirname(log_file_path), exist_ok=True)

    # Limpieza diaria: si el log no es de hoy, se borra y se agrega encabezado con fecha
    today_str = datetime.date.today().isoformat()
    should_reset = True
    if os.path.exists(log_file_path):
        try:
            with open(log_file_path, "r", encoding="utf-8") as f:
                first_line = f.readline().strip()
            should_reset = first_line != f"Fecha: {today_str}"
        except Exception:
            should_reset = True

    if should_reset:
        try:
            with open(log_file_path, "w", encoding="utf-8") as f:
                f.write(f"Fecha: {today_str}\n")
        except Exception as e:
            print(f"Warning: No se pudo resetear el log: {e}")

    logger_name = f"{script_name.lower()}_logger"
    logger = logging.getLogger(logger_name)
    logger.setLevel(logging.DEBUG)
    logger.propagate = False

    if logger.handlers:
        logger.handlers.clear()

    file_handler = logging.FileHandler(log_file_path, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    formatter = RelativeTimeFormatter(
        "[%(asctime)s] [%(relative_time)s] %(message)s", datefmt="%H:%M:%S"
    )
    file_handler.setFormatter(formatter)

    log_queue = queue.Queue()
    queue_handler = QueueHandler(log_queue)
    queue_handler.setLevel(logging.DEBUG)
    logger.addHandler(queue_handler)

    # Detener el listener anterior. El Flow Panel vuelve a ejecutar este
    # archivo como un modulo NUEVO dos veces por Push, asi que el global
    # debug_log_listener arranca en None y los de corridas anteriores quedaban
    # vivos (dos hilos y sus FileHandler por Push, medido 2026-12-17). El
    # logger si es global del proceso: ahi se guarda el listener.
    _stop_previous_listener(logger, debug_log_listener)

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


debug_logger = setup_debug_logging(script_name="FlowPush")


def debug_print(*message, level="info"):
    global script_start_time

    msg = " ".join(str(arg) for arg in message)

    if DEBUG:
        debug_messages.append(msg)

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


def _handles_log_text():
    """Handles e hilos del proceso para el log (rastreo de la fuga). Nunca falla."""
    try:
        from LGA_NKS_Shared.LGA_NKS_ProcessStats import process_stats

        return process_stats()
    except Exception:
        return "handles=?"


def debug_resumen_print(message):
    """Imprime mensajes de resumen que se mostrarán al final"""
    if DEBUG_RESUMEN:
        resumen_messages.append(message)


def call_flow_connector(operation, **kwargs):
    """
    Llama al conector de Flow usando el Python personalizado, o al ejecutor de
    ShotSync cuando el backend activo es ShotSync.
    """
    blocked = write_blocker()
    if blocked:
        return {"success": False, "error": blocked}

    try:
        from LGA_NKS_Shared.LGA_NKS_ContextProfile import (
            get_context_mode,
            is_shotsync_backend,
        )

        if is_shotsync_backend():
            try:
                from LGA_NKS_Flow_Rev_Panel_py.LGA_NKS_ShotSync_Push import (
                    execute_shotsync_push_operation,
                )
            except ImportError:
                from LGA_NKS_ShotSync_Push import execute_shotsync_push_operation

            return execute_shotsync_push_operation(
                operation, context=get_context_mode(), **kwargs
            )
    except Exception as exc:
        debug_print(f"Error en dispatch ShotSync ({operation}): {exc}")
        return {"success": False, "error": str(exc)}

    import shutil
    
    try:
        # Configuración del Python personalizado para Windows. El de PipeSync
        # Client es el mismo, para la PC que solo tiene esa.
        WINDOWS_PYTHON_PATH = (
            r"C:\Portable\LGA\PipeSync\python_runtime\windows\python.exe"
        )
        if not os.path.exists(WINDOWS_PYTHON_PATH):
            WINDOWS_PYTHON_PATH = (
                r"C:\Portable\LGA\PipeSync_Client\python_runtime\windows\python.exe"
            )
        
        # Configuración del Python personalizado para macOS
        # Ruta principal: Python dentro de PipeSync.app
        MACOS_PYTHON_PATH = (
            "/Users/leg4/Desktop/Codin/LGA_PipeSync_2/deploy-MacOS-OLD/PipeSync.app/Contents/Resources/python_runtime/macos/python3/bin/python3"
        )

        # Obtener credenciales y agregarlas a los parámetros
        sg_url, sg_login, sg_password = get_flow_credentials()
        kwargs["url"] = sg_url
        kwargs["login"] = sg_login
        kwargs["password"] = sg_password

        # Ruta al script conector
        connector_script = os.path.join(
            os.path.dirname(__file__), "LGA_NKS_Flow_Push_connector.py"
        )

        if not os.path.exists(connector_script):
            debug_print(f"Conector no encontrado: {connector_script}")
            return {"success": False, "error": "Conector no encontrado"}

        # Preparar comando según el sistema operativo
        
        if platform.system() == "Windows":
            if os.path.exists(WINDOWS_PYTHON_PATH):
                cmd = [WINDOWS_PYTHON_PATH, connector_script, operation]
            else:
                debug_print(f"WARNING: Python personalizado no encontrado en {WINDOWS_PYTHON_PATH}")
                python3_path = shutil.which("python3")
                if python3_path:
                    cmd = [python3_path, connector_script, operation]
                    debug_print(f"Usando python3 del sistema: {python3_path}")
                else:
                    debug_print("ERROR: No se encontró Python personalizado ni python3 del sistema")
                    return {"success": False, "error": "No se encontró intérprete de Python válido"}
        elif platform.system() == "Darwin":  # macOS
            # Buscar Python personalizado en múltiples ubicaciones posibles
            possible_paths = [
                MACOS_PYTHON_PATH,  # Ruta principal de PipeSync.app
                "/Users/leg4/Desktop/Codin/LGA_PipeSync_2/deploy-MacOS-OLD/PipeSync.app/Contents/Resources/python_runtime/macos/python3/bin/python3.10",
                "/Users/leg4/Portable/LGA/PipeSync/python_runtime/macos/bin/python3",
                "/Users/leg4/Portable/LGA/PipeSync/python_runtime/macos/bin/python",
                os.path.expanduser("~/Portable/LGA/PipeSync/python_runtime/macos/python"),
                os.path.expanduser("~/Portable/LGA/PipeSync/python_runtime/macos/bin/python3"),
            ]
            
            python_path = None
            for path in possible_paths:
                if os.path.exists(path):
                    python_path = path
                    debug_print(f"Python personalizado encontrado: {python_path}")
                    break
            
            if python_path:
                cmd = [python_path, connector_script, operation]
            else:
                # Fallback: intentar usar python3 del sistema
                debug_print(f"WARNING: Python personalizado no encontrado en ninguna de las rutas:")
                for path in possible_paths:
                    debug_print(f"  - {path}")
                python3_path = shutil.which("python3")
                if python3_path:
                    cmd = [python3_path, connector_script, operation]
                    debug_print(f"Usando python3 del sistema: {python3_path}")
                else:
                    debug_print("ERROR: No se encontró Python personalizado ni python3 del sistema")
                    return {"success": False, "error": "No se encontró intérprete de Python válido"}
        else:
            # Linux u otros sistemas
            python3_path = shutil.which("python3")
            if python3_path:
                cmd = [python3_path, connector_script, operation]
            else:
                debug_print("ERROR: No se encontró python3 del sistema")
                return {"success": False, "error": "No se encontró intérprete de Python válido"}

        debug_print(f"Llamando conector: {' '.join(cmd)}")

        # Timeout dinámico basado en la operación
        if operation == "attach_images":
            timeout_seconds = 30  # Más tiempo para subir imágenes
        elif operation == "execute_full_push":
            # Calcular timeout basado en número de imágenes a enviar
            review_count = len(kwargs.get("review_images", []) or [])
            extra_paths = kwargs.get("extra_images", []) or []
            num_images = review_count + len(extra_paths)
            if num_images > 0:
                # 10 segundos base + 10 segundos por imagen (para copiar, subir, etc.).
                # Las capturas de ReviewPic son jpg chicos, pero la media arrastrada
                # puede ser un png full-res de varios MB: ademas del costo por
                # archivo se presupuestan 10s por cada 5 MB arrastrados. Si el
                # timeout corta a mitad del upload, Flow queda a medio escribir y
                # el panel no puede saber que se aplico.
                extra_bytes = 0
                for extra_path in extra_paths:
                    try:
                        extra_bytes += os.path.getsize(extra_path)
                    except OSError:
                        pass
                size_budget = int(extra_bytes / (5 * 1024 * 1024)) * 10
                # El conector reintenta cada adjunto 3 veces cada 5 s
                # (connector v1.16): ese margen va por imagen, o el timeout
                # corta los reintentos que justo iban a salvarla.
                retry_budget = num_images * 15
                timeout_seconds = 10 + (num_images * 10) + size_budget + retry_budget
                debug_print(
                    f"Timeout ajustado para execute_full_push: {timeout_seconds}s "
                    f"({num_images} imágenes, {extra_bytes / (1024 * 1024):.1f} MB arrastrados)"
                )
            elif kwargs.get("submission"):
                # Submission escribe la Version ademas de Task y estado (~6
                # llamadas): con 10 s un Flow lento cortaba a mitad.
                timeout_seconds = 25
            else:
                timeout_seconds = 10  # Sin imágenes, timeout normal
        else:
            timeout_seconds = 10  # Tiempo normal para otras operaciones

        # Ejecutar conector
        result = subprocess.run(
            cmd,
            input=json.dumps(kwargs),
            capture_output=True,
            text=True,
            timeout=timeout_seconds,
        )

        if result.returncode == 0:
            # Capturar logs de debug del stderr
            if result.stderr:
                for line in result.stderr.strip().split("\n"):
                    if line:
                        debug_print(f"[Conector] {line}")

            try:
                response = json.loads(result.stdout.strip())
                debug_print(f"Conector completado: {response}")
                return response
            except json.JSONDecodeError:
                debug_print(f"Error parseando respuesta JSON")
                debug_print(f"STDOUT recibido: {result.stdout}")
                return {
                    "success": False,
                    "error": f"Respuesta inválida: {result.stdout}",
                }
        else:
            error_msg = f"Conector falló: {result.stderr}"
            debug_print(error_msg)
            return {"success": False, "error": error_msg}

    except subprocess.TimeoutExpired:
        debug_print("Timeout en conector")
        return {"success": False, "error": "Timeout"}
    except Exception as e:
        debug_print(f"Error llamando conector: {e}")
        return {"success": False, "error": str(e)}


# Ancho de cada thumbnail del dialogo de notas, en px.
THUMBNAIL_WIDTH = 150


def get_review_pic_cache_dir():
    """Carpeta donde ReviewPic deja las capturas que el push adjunta."""
    return os.path.join(os.path.dirname(__file__), "ReviewPic_Cache")


def is_inside_review_cache(path):
    """
    True si la ruta cuelga del cache de ReviewPic. Esa carpeta la borra entera
    el checkbox de limpieza, asi que lo que vive adentro no puede tratarse como
    media arrastrada: se estaria prometiendo que no se toca el disco.
    """
    try:
        cache_dir = os.path.normcase(os.path.abspath(get_review_pic_cache_dir()))
        target = os.path.normcase(os.path.abspath(path))
        return target == cache_dir or target.startswith(cache_dir + os.sep)
    except Exception:
        return False

# Extensiones que el dialogo de notas acepta cuando se le arrastra media.
DROPPED_MEDIA_EXTENSIONS = (".png", ".jpg", ".jpeg")

# Qt no expone QWIDGETSIZE_MAX en PySide: es el tope de setMaximumWidth y se
# usa para soltar el ancho fijo antes de recalcularlo.
QWIDGETSIZE_MAX = 16777215

# Violeta de la marca para el cartel de drop. Sale del modulo de estilo
# compartido; el literal es el mismo valor, por si el import no esta.
try:
    from LGA_NKS_Shared.LGA_UI_Style_HieroTools import Color as _UIColor

    DROP_ACCENT_COLOR = _UIColor.ACCENT_HOVER
except Exception:  # fallback defensivo
    DROP_ACCENT_COLOR = "#774DCB"


def find_review_images(base_name, original_file_name=None):
    """
    Busca imagenes de ReviewPic para el shot y version especificados.
    Retorna una lista de rutas de imagenes encontradas.

    Args:
        base_name: Nombre base sin versión (ej: "PROJF_080_010_comp")
        original_file_name: Nombre original del archivo con versión (opcional, ej: "PROJF_080_010_comp_v007_%04d.exr")
    """
    try:
        cache_dir = get_review_pic_cache_dir()

        # Si tenemos el nombre original, extraer la versión de ahí
        version_number_str = None
        if original_file_name:
            import re

            version_match = re.search(r"_v(\d+)", original_file_name)
            if version_match:
                version_number_str = f"v{version_match.group(1)}"
                # Construir el nombre de carpeta exacto: {base_name}_v{version}
                clip_folder_name = f"{base_name}_{version_number_str}"
                clip_dir = os.path.join(cache_dir, clip_folder_name)

                debug_print(f"Buscando imagenes en carpeta específica: {clip_dir}")
                debug_print(f"Nombre de carpeta construido: {clip_folder_name}")

                if os.path.exists(clip_dir):
                    image_pattern = os.path.join(clip_dir, "*.jpg")
                    images = glob.glob(image_pattern)
                    debug_print(
                        f"Imagenes encontradas en {clip_folder_name}: {len(images)}"
                    )
                    return sorted(images)
                else:
                    debug_print(f"Carpeta específica no existe: {clip_dir}")

        # Fallback: buscar en todas las carpetas que coincidan con el patrón {base_name}_v*
        debug_print(f"Buscando en todas las carpetas que coincidan con: {base_name}_v*")
        pattern = os.path.join(cache_dir, f"{base_name}_v*")
        matching_folders = glob.glob(pattern)

        all_images = []
        for folder in matching_folders:
            if os.path.isdir(folder):
                image_pattern = os.path.join(folder, "*.jpg")
                images = glob.glob(image_pattern)
                all_images.extend(images)
                debug_print(
                    f"Encontradas {len(images)} imágenes en {os.path.basename(folder)}"
                )

        if all_images:
            debug_print(f"Total de imagenes encontradas: {len(all_images)}")
            return sorted(all_images)
        else:
            debug_print(
                f"No se encontraron imagenes en ninguna carpeta que coincida con {base_name}_v*"
            )
            return []

    except Exception as e:
        debug_print(f"Error buscando imagenes de review: {e}")
        import traceback

        debug_print(traceback.format_exc())
        return []


class DBManager:
    """Clase para manejar operaciones con la base de datos SQLite local."""

    def __init__(self):
        self.db_path = get_pipesync_db_path("pipesync.db")

        if self.db_path and os.path.exists(self.db_path):
            try:
                self.conn = sqlite3.connect(self.db_path)
                self.conn.row_factory = sqlite3.Row
                debug_print(f"Conexión exitosa a la base de datos: {self.db_path}")
            except Exception as e:
                debug_print(f"Error al conectar a la base de datos: {e}")
                self.conn = None
        else:
            debug_print(f"DB file not found at path: {self.db_path}")
            self.conn = None

    def find_shot(self, project_name, shot_code):
        """Busca un shot por nombre y código en la base de datos."""
        if not self.conn:
            debug_print("No hay conexión a la base de datos")
            return None

        try:
            cur = self.conn.cursor()
            cur.execute(
                """
                SELECT s.* FROM shots s
                JOIN projects p ON s.project_id = p.id
                WHERE p.project_name COLLATE NOCASE = ? AND s.shot_name = ?
                """,
                (project_name, shot_code),
            )
            return cur.fetchone()
        except Exception as e:
            debug_print(
                f"Error al buscar shot {shot_code} en proyecto {project_name}: {e}"
            )
            return None

    def find_task(self, shot_id, task_name):
        """Busca una tarea específica por nombre y shot_id."""
        if not self.conn:
            debug_print("No hay conexión a la base de datos")
            return None

        try:
            cur = self.conn.cursor()
            cur.execute(
                """
                SELECT * FROM tasks 
                WHERE shot_id = ? AND LOWER(task_type) = LOWER(?)
                """,
                (shot_id, task_name),
            )
            return cur.fetchone()
        except Exception as e:
            debug_print(
                f"Error al buscar tarea {task_name} para shot_id {shot_id}: {e}"
            )
            return None

    def update_task_status(self, task_id, status):
        """Actualiza el estado de una tarea en la base de datos."""
        if not self.conn:
            debug_print("No hay conexión a la base de datos")
            return False

        try:
            cur = self.conn.cursor()
            cur.execute(
                "UPDATE tasks SET task_status = ? WHERE id = ?", (status, task_id)
            )
            self.conn.commit()
            debug_print(
                f"Estado de la tarea (ID: {task_id}) actualizado a '{status}' en la base de datos local"
            )
            return True
        except Exception as e:
            debug_print(
                f"Error al actualizar el estado de la tarea en la DB local: {e}"
            )
            return False

    @staticmethod
    def _version_stream_token(row):
        """Token de stream (disciplina) del version_code de una fila, o None.

        En la task CG conviven streams de naming (layout_v003 / lighting_v003)
        que repiten numero dentro de la misma task; el stream sale del bloque
        antes de _vNNN del version_code. Filas legacy sin columna o sin code
        devuelven None.
        """
        try:
            code = row["version_code"] if "version_code" in row.keys() else None
        except Exception:
            code = None
        if not code:
            return None
        match = re.search(r"_([^_]+)_v\d+", str(code), re.IGNORECASE)
        return match.group(1).lower() if match else None

    def _pick_version_row(self, rows, stream_token):
        """Elige la fila correcta entre candidatas con el mismo numero.

        Con stream_token, prioriza la fila cuyo version_code pertenece a ese
        stream; si ninguna matchea (filas legacy sin code), cae a la primera.
        """
        if not rows:
            return None
        if stream_token:
            for row in rows:
                if self._version_stream_token(row) == stream_token.lower():
                    return row
        return rows[0]

    def update_version_status(self, task_id, version_number, status, stream_token=None):
        """Actualiza el estado de una versión específica en la base de datos.

        stream_token (task CG): discrimina entre versiones que comparten numero
        dentro de la task, para no pisar el stream equivocado.
        """
        if not self.conn:
            debug_print("No hay conexión a la base de datos")
            return False

        try:
            cur = self.conn.cursor()
            cur.execute(
                "SELECT * FROM versions WHERE task_id = ? AND version_number = ?",
                (task_id, version_number),
            )
            row = self._pick_version_row(cur.fetchall(), stream_token)
            if row is None:
                debug_print(
                    f"No se encontró versión {version_number} (task_id: {task_id}) para actualizar"
                )
                return False
            cur.execute(
                "UPDATE versions SET status = ? WHERE id = ?",
                (status, row["id"]),
            )
            self.conn.commit()
            debug_print(
                f"Estado de la versión {version_number} (task_id: {task_id}, id: {row['id']}) actualizado a '{status}' en la base de datos local"
            )
            return True
        except Exception as e:
            debug_print(
                f"Error al actualizar el estado de la versión en la DB local: {e}"
            )
            return False

    SUBMISSION_COLUMNS = (
        ("sg_submission_note", "submission_note"),
        ("sg_submitting_for", "submitting_for"),
        ("sg_media_color", "media_color"),
    )

    def _has_submission_columns(self):
        """True si la tabla versions ya tiene las columnas del slate (PipeSync al dia)."""
        cur = self.conn.cursor()
        cur.execute("PRAGMA table_info(versions)")
        names = {row["name"] for row in cur.fetchall()}
        return all(column in names for _field, column in self.SUBMISSION_COLUMNS)

    def read_submission(self, version_code):
        """Campos del slate y estado de la task de la Version `version_code`, de la base.

        Devuelve el mismo dict que la lectura de Flow (`read_submission` del
        conector) o None si la base no alcanza: sin conexion, columnas viejas,
        ninguna o varias filas con ese code, o campos en NULL (nunca
        sincronizados por un Reviewer/Coordinator). None = leer de Flow.
        """
        if not self.conn or not version_code:
            return None
        try:
            if not self._has_submission_columns():
                debug_print("Submission DB: la tabla versions no tiene las columnas del slate")
                return None
            cur = self.conn.cursor()
            cur.execute(
                """
                SELECT v.version_sg_id, v.version_code, v.submission_note,
                       v.submitting_for, v.media_color, t.task_status
                FROM versions v JOIN tasks t ON v.task_id = t.id
                WHERE v.version_code = ? COLLATE NOCASE
                """,
                (version_code,),
            )
            rows = cur.fetchall()
            if len(rows) != 1:
                debug_print(f"Submission DB: {len(rows)} filas para '{version_code}'")
                return None
            row = rows[0]
            if any(row[column] is None for _field, column in self.SUBMISSION_COLUMNS):
                debug_print(f"Submission DB: '{version_code}' nunca sincronizada (NULL)")
                return None
            return {
                "success": True,
                "source": "db",
                "version_id": row["version_sg_id"],
                "version_code": row["version_code"],
                "task_status": row["task_status"],
                "fields": {field: row[column] for field, column in self.SUBMISSION_COLUMNS},
            }
        except Exception as e:
            debug_print(f"Submission DB: error leyendo '{version_code}': {e}")
            return None

    def update_version_submission(self, version_sg_id, fields):
        """Escribe en la base local los campos del slate que Flow confirmo.

        Solo en la fila de esa Version (version_sg_id) y solo si el sync ya la
        mantiene (campos no NULL): en la base de un rol que no sincroniza estos
        campos, escribirlos los dejaria congelados para siempre.
        """
        if not self.conn or not version_sg_id or not fields:
            return False
        try:
            if not self._has_submission_columns():
                return False
            cur = self.conn.cursor()
            cur.execute(
                """
                UPDATE versions SET submission_note = ?, submitting_for = ?, media_color = ?
                WHERE version_sg_id = ? AND submission_note IS NOT NULL
                """,
                tuple(fields.get(field) or "" for field, _column in self.SUBMISSION_COLUMNS)
                + (int(version_sg_id),),
            )
            self.conn.commit()
            debug_print(f"Submission DB: {cur.rowcount} fila(s) actualizada(s) para Version {version_sg_id}")
            return cur.rowcount == 1
        except Exception as e:
            debug_print(f"Submission DB: error escribiendo Version {version_sg_id}: {e}")
            return False

    def forget_version_submission(self, version_sg_id):
        """Vuelve a NULL los campos del slate de esa Version: la proxima vez se leen de Flow."""
        if not self.conn or not version_sg_id:
            return False
        try:
            if not self._has_submission_columns():
                return False
            cur = self.conn.cursor()
            cur.execute(
                """
                UPDATE versions SET submission_note = NULL, submitting_for = NULL, media_color = NULL
                WHERE version_sg_id = ?
                """,
                (int(version_sg_id),),
            )
            self.conn.commit()
            debug_print(f"Submission DB: Version {version_sg_id} vuelta a NULL ({cur.rowcount} fila(s))")
            return True
        except Exception as e:
            debug_print(f"Submission DB: error olvidando Version {version_sg_id}: {e}")
            return False

    def get_user_name(self):
        """Obtiene el nombre del usuario actual desde app_settings."""
        if not self.conn:
            debug_print("No hay conexión a la base de datos para obtener user_name")
            return "Desconocido"
        try:
            cur = self.conn.cursor()
            cur.execute(
                "SELECT setting_value FROM app_settings WHERE setting_key = 'user_name'"
            )
            row = cur.fetchone()
            if row and row[0]:
                return row[0]
            else:
                return "Desconocido"
        except Exception as e:
            debug_print(f"Error al obtener user_name de app_settings: {e}")
            return "Desconocido"

    def get_task_assignee(self, task_id):
        """Obtiene el assignee de una tarea específica."""
        if not self.conn:
            debug_print("No hay conexión a la base de datos")
            return None
        try:
            cur = self.conn.cursor()
            cur.execute(
                "SELECT assigned_to FROM task_assignments WHERE task_id = ?",
                (task_id,),
            )
            assign = cur.fetchone()
            if assign and assign[0]:
                return assign[0]
            else:
                return None
        except Exception as e:
            debug_print(f"Error al obtener assignee de task_id {task_id}: {e}")
            return None

    def add_version_note(self, version_id, content, created_by=None, note_sg_id=None):
        """Añade una nota a una versión en la base de datos.

        note_sg_id: numero que le puso ShotSync. Su sync reconoce la nota por ese numero;
        sin el la agrega otra vez y queda repetida.
        """
        if not self.conn:
            debug_print("No hay conexión a la base de datos")
            return False
        if created_by is None:
            created_by = self.get_user_name()
        # Obtener fecha y hora local con zona horaria en formato igual a Flow
        created_on = (
            datetime.datetime.now().astimezone().isoformat(sep=" ", timespec="seconds")
        )
        try:
            cur = self.conn.cursor()
            columns = {
                "version_id": version_id, "content": content,
                "created_by": created_by, "created_on": created_on,
            }
            if note_sg_id:
                if cur.execute(
                    "SELECT 1 FROM version_notes WHERE note_sg_id = ?", (int(note_sg_id),)
                ).fetchone():
                    debug_print(f"La nota {note_sg_id} ya llegó con el sync; no se repite")
                    return True
                columns["note_sg_id"] = int(note_sg_id)
            cur.execute(
                "INSERT INTO version_notes (%s) VALUES (%s)"
                % (", ".join(columns), ", ".join("?" * len(columns))),
                tuple(columns.values()),
            )
            self.conn.commit()
            debug_print(
                f"Nota añadida a la versión (ID: {version_id}) en la base de datos local por {created_by} en {created_on}"
            )
            return True
        except Exception as e:
            debug_print(f"Error al añadir nota a la versión en la DB local: {e}")
            return False

    def find_latest_version(self, task_id, stream_token=None):
        """Encuentra la versión más reciente para una tarea específica.

        stream_token (task CG): acota al stream del clip (layout, lighting...).
        Si ninguna fila tiene version_code de ese stream, cae al listado
        completo (comportamiento legacy).
        """
        if not self.conn:
            debug_print("No hay conexión a la base de datos")
            return None

        try:
            cur = self.conn.cursor()
            cur.execute(
                """
                SELECT * FROM versions
                WHERE task_id = ?
                ORDER BY version_number DESC
                """,
                (task_id,),
            )
            rows = cur.fetchall()
            if not rows:
                return None
            if stream_token:
                stream_rows = [
                    r for r in rows
                    if self._version_stream_token(r) == stream_token.lower()
                ]
                if stream_rows:
                    return stream_rows[0]
                debug_print(
                    f"Sin versiones del stream '{stream_token}' en task_id {task_id}; fallback a la más alta de la task"
                )
            return rows[0]
        except Exception as e:
            debug_print(
                f"Error al buscar la última versión para task_id {task_id}: {e}"
            )
            return None

    def find_version_by_number(self, task_id, version_number, stream_token=None):
        """Busca una versión específica por número para una tarea.

        stream_token (task CG): discrimina entre versiones que comparten numero.
        """
        if not self.conn:
            debug_print("No hay conexión a la base de datos")
            return None

        try:
            cur = self.conn.cursor()
            cur.execute(
                """
                SELECT * FROM versions
                WHERE task_id = ? AND version_number = ?
                """,
                (task_id, version_number),
            )
            return self._pick_version_row(cur.fetchall(), stream_token)
        except Exception as e:
            debug_print(
                f"Error al buscar versión {version_number} para task_id {task_id}: {e}"
            )
            return None

    def close(self):
        """Cierra la conexión a la base de datos."""
        if hasattr(self, "conn") and self.conn:
            try:
                self.conn.close()
                self.conn = None
                debug_print("Conexión a la base de datos cerrada")
            except Exception as e:
                debug_print(f"Error al cerrar la conexión a la base de datos: {e}")


def note_window_title(submission_mode, version_number, file_name):
    """Titulo con la version: la elegida con Shift+Click o la del archivo del clip."""
    title = "Submission Note" if submission_mode else "Input Dialog"
    if version_number is None:
        match = re.search(r"_v(\d+)", file_name or "", re.IGNORECASE)
        version_number = match and match.group(1)
    return title if version_number is None else "%s - v%03d" % (title, int(version_number))


class InputDialog(QDialog):
    def __init__(
        self,
        base_name,
        original_file_name=None,
        task_name=None,
        file_path=None,
        submission=None,
        version_number=None,
    ):
        super(InputDialog, self).__init__()
        # submission: dict con los valores actuales de la Version en Flow
        # (puede venir vacio). Si no es None, el dialogo pide la Submission Note
        # del slate de entrega en vez de una nota: suma los selectores
        # Submitting For y Media Color y no acepta imagenes, porque no se crea
        # ninguna Note donde colgarlas.
        self.submission_mode = submission is not None
        self.submitting_for_combo = None
        self.media_color_combo = None
        self.setWindowTitle(
            note_window_title(self.submission_mode, version_number, original_file_name)
        )
        # Estilo del pack: fondo, labels, campos de texto y checkbox
        self.setStyleSheet(Style.FORM)
        self.base_name = base_name
        self.original_file_name = original_file_name
        self.file_path = file_path
        self.review_images = []
        self.delete_images_checkbox = None
        # Media que el usuario arrastra al dialogo. Va aparte de review_images
        # porque no son capturas del cache: no se borran del disco y se suben a
        # Flow con su nombre original.
        self.dropped_images = []
        self.thumbnails_scroll_area = None
        self.thumbnails_layout = None
        self.drop_overlay = None
        # El mimeData no cambia durante un arrastre: se valida una vez en
        # dragEnterEvent y dragMoveEvent solo consulta este flag, para no hacer
        # un stat a disco por cada movimiento del mouse.
        self._drag_has_media = False
        # task_name puede venir explícito o se extrae del base_name.
        # normalize_task_name resuelve aliases del filename ("compo" → "comp")
        # para que la búsqueda en DB use siempre el nombre canonical.
        if task_name:
            self.task_name = normalize_task_name(task_name)
        else:
            extracted = extract_task_name(base_name)
            self.task_name = normalize_task_name(extracted) if extracted else "comp"

        self.layout = QVBoxLayout(self)

        # Obtener información del shot y assignee desde la DB
        assignee = self.get_shot_assignee(base_name, file_path=file_path)

        # Label para el mensaje con formato HTML usando tokens del modulo de
        # estilo: el shot es lo destacado (TEXT_STRONG), la task es una entidad
        # del pipeline (ENTITY) y el assignee es informativo (INFO).
        task_label = f"<span style='color:{Color.ENTITY}; font-weight:bold;'>[{self.task_name}]</span>"
        if self.submission_mode:
            label_text = (
                f"Submission note for <b style='color:{Color.TEXT_STRONG};'>{base_name}</b> "
                f"{task_label}:"
            )
        elif assignee:
            label_text = (
                f"Message for <b style='color:{Color.TEXT_STRONG};'>{base_name}</b> {task_label} | "
                f"<span style='color:{Color.INFO}; font-weight:bold;'>{assignee}</span>:"
            )
        else:
            label_text = f"Message for <b style='color:{Color.TEXT_STRONG};'>{base_name}</b> {task_label}:"

        self.label = QLabel(label_text)
        self.label.setTextFormat(Qt.RichText)  # Permitir formato HTML
        self.layout.addWidget(self.label)

        if self.submission_mode:
            # Sin thumbnails el dialogo se achica al label; la nota es un texto
            # de varias lineas y necesita ancho para leerse.
            self.setMinimumWidth(Metric.DIALOG_MIN_WIDTH + 100)
            self._add_submission_selectors(submission)

        # Area de texto para el mensaje
        self.text_edit = QPlainTextEdit(self)
        self.text_edit.setFixedHeight(120)  # Ajustar la altura de la caja de texto
        self.layout.addWidget(self.text_edit)
        if self.submission_mode:
            self.text_edit.setPlainText(submission.get(FIELD_SUBMISSION_NOTE) or "")

        # El dialogo acepta media arrastrada. Al QPlainTextEdit hay que apagarle
        # los drops: acepta URLs por su cuenta y pegaria la ruta como texto en
        # vez de dejar que el evento suba al dialogo.
        # En modo submission no: no hay Note donde adjuntar nada.
        self.setAcceptDrops(not self.submission_mode)
        self.text_edit.setAcceptDrops(False)
        # QPlainTextEdit es un QAbstractScrollArea: quien recibe el drop es su
        # viewport, asi que se lo apagamos tambien y no dependemos de que Qt
        # propague el AcceptDropsChange al hijo.
        self.text_edit.viewport().setAcceptDrops(False)

        # Buscar imagenes de ReviewPic y mostrar thumbnails si existen. En
        # modo submission no se muestran: no viajarian a ningun lado.
        if self.submission_mode:
            self.review_images = []
        else:
            self.review_images = find_review_images(base_name, original_file_name)
        debug_print(f"=== InputDialog: Búsqueda de imágenes completada ===")
        debug_print(
            f"InputDialog: Total de imágenes encontradas: {len(self.review_images)}"
        )
        if self.review_images:
            debug_print(
                f"InputDialog: Lista de imágenes que se mostrarán en la ventana:"
            )
            for idx, img_path in enumerate(self.review_images, 1):
                debug_print(f"  [{idx}] {os.path.basename(img_path)}")
            self.add_thumbnails_section(self.review_images)
            self.adjust_window_size()  # Esto establece el ancho y la altura actual
            self.setFixedWidth(
                self.width()
            )  # Fijar el ancho para que adjustSize solo afecte la altura
        else:
            debug_print(f"InputDialog: No se encontraron imágenes para mostrar")

        # Boton OK: el unico violeta, ultimo y a la derecha como en el resto
        # del pack. Va adentro de un contenedor (ok_row_widget) para poder
        # alinearlo; _insert_above_ok_button referencia ese contenedor.
        self.ok_button = QPushButton("OK", self)
        self.ok_button.setStyleSheet(Style.BTN_PRIMARY)
        self.ok_button.clicked.connect(self.accept)
        self.ok_row_widget = QWidget(self)
        ok_row = QHBoxLayout(self.ok_row_widget)
        ok_row.setContentsMargins(0, 0, 0, 0)
        ok_row.addStretch()
        ok_row.addWidget(self.ok_button)
        self.layout.addWidget(self.ok_row_widget)

        # Conectar Ctrl+Enter al metodo accept
        shortcut = QShortcut(QKeySequence(Qt.CTRL | Qt.Key_Return), self)
        shortcut.activated.connect(self.accept)

        if self.submission_mode:
            # El primer widget es el combo editable: con OK como default, un
            # Enter al escribir "Submitting For" aceptaba el dialogo sin nota.
            # Solo Ctrl+Enter o el boton confirman; el foco arranca en el texto.
            self.ok_button.setAutoDefault(False)
            self.ok_button.setDefault(False)
            self.text_edit.setFocus()

        # Cartel de drop, siempre por encima del resto del dialogo
        self._create_drop_overlay()

        # Fuente del pack al final del armado y ANTES del adjustSize: el alto
        # sale de la metrica de la fuente, y con la del host quedaba calculado
        # sobre otra.
        apply_ui_font(self)

        # Ajustar el tamaño del diálogo para que se ajuste a su contenido (ahora solo ajusta la altura)
        self.adjustSize()

    def get_shot_assignee(self, base_name, file_path=None):
        """
        Obtiene el assignee de la task activa para el shot especificado.
        Retorna el nombre del assignee o None si no se encuentra.
        """
        try:
            # Extraer project_name desde la ruta (VFX-NOMBRE) o fallback al filename
            project_name = extract_project_name_from_path(file_path)
            if project_name:
                debug_print(f"get_shot_assignee: project_name (from path): {project_name}")
            else:
                project_name = extract_project_name(base_name)
                debug_print(f"get_shot_assignee: project_name (from filename fallback): {project_name}")
            shot_code = extract_shot_code(base_name)

            if not project_name or not shot_code:
                debug_print(
                    f"No se pudo extraer project_name o shot_code de: {base_name}"
                )
                return None

            # Conectar a la base de datos
            db_manager = DBManager()
            if not db_manager.conn:
                debug_print("No hay conexión a la base de datos para obtener assignee")
                return None

            # Buscar el shot
            db_shot = db_manager.find_shot(project_name, shot_code)
            if not db_shot:
                debug_print(
                    f"No se encontró el shot {shot_code} en proyecto {project_name}"
                )
                db_manager.close()
                return None

            # Buscar la task activa (usa self.task_name en lugar de "comp" hardcodeado)
            db_task = db_manager.find_task(db_shot["id"], self.task_name)
            if not db_task:
                debug_print(f"No se encontró la task '{self.task_name}' para shot_id {db_shot['id']}")
                db_manager.close()
                return None

            # Obtener el assignee
            assignee = db_manager.get_task_assignee(db_task["id"])
            db_manager.close()

            if assignee:
                debug_print(f"Assignee encontrado para {base_name}: {assignee}")
            else:
                debug_print(f"No se encontró assignee para {base_name}")

            return assignee

        except Exception as e:
            debug_print(f"Error obteniendo assignee para {base_name}: {e}")
            import traceback

            debug_print(traceback.format_exc())
            return None

    def add_thumbnails_section(self, image_paths):
        """
        Agrega la seccion de thumbnails con las capturas de ReviewPic encontradas.
        """
        try:
            self._ensure_thumbnails_section()
            for image_path in image_paths:
                if os.path.exists(image_path):
                    self._add_thumbnail_widget(image_path, dropped=False)

            # El checkbox de borrado solo aplica al cache de ReviewPic
            self._ensure_delete_checkbox()

            debug_print(
                f"Seccion de thumbnails agregada con {len(image_paths)} imagenes"
            )

        except Exception as e:
            debug_print(f"Error agregando seccion de thumbnails: {e}")

    def _insert_above_ok_button(self, widget):
        """
        Inserta un widget arriba del pie del dialogo: el checkbox de limpieza y
        el boton OK. Cuando el dialogo se arma no existe ninguno de los dos y el
        widget va al final. Mirar solo el boton no alcanza: si el usuario borra
        todas las capturas, el scroll se saca pero el checkbox queda, y el
        scroll que recrea el primer drop entraria DEBAJO de ese checkbox.
        """
        indices = []
        for reference in (
            getattr(self, "delete_images_checkbox", None),
            # El OK vive adentro de ok_row_widget: indexOf() solo encuentra
            # hijos directos del layout, asi que se mira el contenedor.
            getattr(self, "ok_row_widget", None),
        ):
            if reference is None:
                continue
            index = self.layout.indexOf(reference)
            if index >= 0:
                indices.append(index)

        if indices:
            self.layout.insertWidget(min(indices), widget)
        else:
            self.layout.addWidget(widget)

    def _ensure_thumbnails_section(self):
        """
        Crea el scroll de thumbnails si todavia no existe. Lo puede pedir tanto el
        arranque del dialogo (capturas de ReviewPic) como el primer drop, que
        llega cuando no habia ninguna imagen.
        """
        if self.thumbnails_layout is not None:
            return

        scroll_area = QScrollArea()
        scroll_area.setMaximumHeight(220)  # alto para imagen + pie
        scroll_area.setWidgetResizable(True)
        scroll_area.setHorizontalScrollBarPolicy(Qt.ScrollBarAsNeeded)
        scroll_area.setVerticalScrollBarPolicy(Qt.ScrollBarAsNeeded)

        thumbnails_widget = QWidget()
        thumbnails_layout = QHBoxLayout(thumbnails_widget)
        thumbnails_layout.setSpacing(10)
        # Stretch final: los thumbnails se insertan siempre antes, para que
        # queden alineados a la izquierda sin importar cuando se agregaron.
        thumbnails_layout.addStretch()

        scroll_area.setWidget(thumbnails_widget)
        self.thumbnails_scroll_area = scroll_area
        self.thumbnails_layout = thumbnails_layout
        self._insert_above_ok_button(scroll_area)

    def _ensure_delete_checkbox(self):
        """
        Checkbox de borrado de las capturas de ReviewPic. Solo se ofrece cuando
        hay capturas en el cache: la media arrastrada nunca se borra del disco.
        """
        if self.delete_images_checkbox is not None:
            return

        self.delete_images_checkbox = QCheckBox(
            "Delete all saved review images from disk"
        )
        # Checkbox con texto: lgaLabeled le da aire entre el cuadrito y la
        # etiqueta (el default de la hoja del pack es spacing 0)
        self.delete_images_checkbox.setProperty("lgaLabeled", True)
        self.delete_images_checkbox.setChecked(True)  # Tildado por defecto
        self.delete_images_checkbox.setStyleSheet("margin-top: 5px;")
        self._insert_above_ok_button(self.delete_images_checkbox)

    def _add_thumbnail_widget(self, image_path, dropped=False):
        """
        Agrega un thumbnail al scroll y devuelve su contenedor.

        dropped=False: captura de ReviewPic. El pie muestra el numero de frame y
                       la x borra el archivo del disco.
        dropped=True:  media arrastrada por el usuario. El pie muestra el nombre
                       del archivo y la x solo la saca del mensaje.
        """
        try:
            pixmap = QPixmap(image_path)
            if pixmap.isNull():
                debug_print(f"No se pudo cargar la imagen: {image_path}")
                return None

            # Contenedor vertical: imagen arriba, pie abajo
            thumbnail_container = QWidget()
            container_layout = QVBoxLayout(thumbnail_container)
            container_layout.setSpacing(2)
            container_layout.setContentsMargins(0, 0, 0, 0)
            thumbnail_container.setFixedWidth(THUMBNAIL_WIDTH)

            image_label = QLabel()
            scaled_pixmap = pixmap.scaledToWidth(
                THUMBNAIL_WIDTH, Qt.SmoothTransformation
            )
            image_label.setPixmap(scaled_pixmap)
            image_label.setToolTip(os.path.basename(image_path))
            image_label.setAlignment(Qt.AlignCenter)
            if dropped:
                image_label.setStyleSheet(
                    f"border: 1px solid {DROP_ACCENT_COLOR}; padding: 2px;"
                )
            else:
                image_label.setStyleSheet(
                    f"border: 1px solid {Color.BORDER_STRONG}; padding: 2px;"
                )

            # Clic en el thumbnail: abrir con el visor del sistema
            image_label.mousePressEvent = (
                lambda event, path=image_path: self.open_image_with_default_viewer(path)
            )
            container_layout.addWidget(image_label, alignment=Qt.AlignCenter)

            # Pie: boton de quitar + descripcion
            footer_layout = QHBoxLayout()
            footer_layout.setContentsMargins(4, 0, 0, 0)
            footer_layout.setSpacing(4)

            delete_button = QPushButton()
            delete_button.setFixedSize(16, 16)
            # Accion destructiva chica: los tokens DANGER_* del modulo de
            # estilo (icono rojo apagado, hover con caja apenas rojiza).
            delete_button.setStyleSheet(
                f"""
                QPushButton {{
                    background-color: transparent;
                    border: none;
                    color: {Color.DANGER_ICON};
                    font-size: 12px;
                    font-weight: bold;
                }}
                QPushButton:hover {{
                    background-color: {Color.DANGER_BG_HOVER};
                    color: {Color.DANGER_ICON_HOVER};
                    border-radius: 2px;
                }}
                """
            )
            delete_button.setText("×")  # simbolo de tachito

            if dropped:
                delete_button.setToolTip(
                    "Quitar esta imagen del mensaje (no la borra del disco)"
                )
                delete_button.clicked.connect(
                    lambda checked=False, path=image_path, container=thumbnail_container: self.remove_dropped_image(
                        path, container
                    )
                )
            else:
                delete_button.setToolTip("Borrar esta imagen")
                delete_button.clicked.connect(
                    lambda checked=False, path=image_path, container=thumbnail_container: self.delete_single_image(
                        path, container
                    )
                )

            footer_layout.addWidget(delete_button)

            info_label = QLabel()
            # El pie va a 11px por hoja de estilo, pero el QSS no cambia el
            # QFont del widget: sin este font explicito el elide se calcularia
            # con la fuente por defecto y cortaria los nombres de mas.
            footer_font = info_label.font()
            footer_font.setPixelSize(11)
            info_label.setFont(footer_font)
            if dropped:
                # La media arrastrada no tiene numero de frame: se muestra el
                # nombre del archivo, elidido al ancho del thumbnail.
                metrics = QtGui.QFontMetrics(footer_font)
                info_label.setText(
                    metrics.elidedText(
                        os.path.basename(image_path),
                        Qt.ElideMiddle,
                        THUMBNAIL_WIDTH - 30,
                    )
                )
                info_label.setToolTip(image_path)
            else:
                frame_number = self.extract_frame_number_from_filename(image_path)
                info_label.setText(f"Frame: {frame_number}")
            info_label.setStyleSheet(f"color: {Color.TEXT_DIM}; font-size: 11px;")
            info_label.setAlignment(Qt.AlignLeft)
            footer_layout.addWidget(info_label)
            footer_layout.addStretch()  # Empujar contenido a la izquierda

            footer_widget = QWidget()
            footer_widget.setLayout(footer_layout)
            # Que el pie no ensanche la columna mas alla de la imagen
            footer_widget.setMaximumWidth(THUMBNAIL_WIDTH)
            container_layout.addWidget(footer_widget)

            # Insertar antes del stretch final del scroll
            self.thumbnails_layout.insertWidget(
                self.thumbnails_layout.count() - 1, thumbnail_container
            )
            debug_print(
                f"Thumbnail agregado: {os.path.basename(image_path)} (dropped={dropped})"
            )
            return thumbnail_container

        except Exception as e:
            debug_print(f"Error agregando thumbnail de {image_path}: {e}")
            return None

    # ------------------------------------------------------------------
    # Media arrastrada al dialogo
    # ------------------------------------------------------------------
    def _create_drop_overlay(self):
        """
        Cartel "Drop to add media" que tapa el dialogo mientras se arrastra media
        encima. Es un hijo del dialogo, asi que se reposiciona en resizeEvent.
        """
        try:
            overlay = QWidget(self)
            overlay.setObjectName("DropOverlay")
            # Sin WA_StyledBackground un QWidget pelado ignora el fondo y el
            # borde que le pide la hoja de estilo, y el cartel saldria vacio.
            overlay.setAttribute(Qt.WA_StyledBackground, True)
            # El cartel queda justo abajo del cursor mientras se arrastra: si
            # participara del hit test podria quedarse con el drop.
            overlay.setAttribute(Qt.WA_TransparentForMouseEvents, True)
            # El fondo casi opaco del overlay se deriva del violeta profundo de
            # la marca (ACCENT_DISABLED) en vez de un rgba propio: si cambia la
            # paleta, el overlay acompania.
            _r, _g, _b = (
                int(Color.ACCENT_DISABLED[i : i + 2], 16) for i in (1, 3, 5)
            )
            overlay.setStyleSheet(
                f"""
                QWidget#DropOverlay {{
                    background-color: rgba({_r}, {_g}, {_b}, 235);
                    border: 2px dashed {DROP_ACCENT_COLOR};
                    border-radius: 8px;
                }}
                QLabel#DropOverlayLabel {{
                    color: {DROP_ACCENT_COLOR};
                    font-size: 22px;
                    font-weight: bold;
                    background: transparent;
                    border: none;
                }}
                """
            )
            overlay_layout = QVBoxLayout(overlay)
            overlay_label = QLabel("Drop to add media")
            overlay_label.setObjectName("DropOverlayLabel")
            overlay_label.setAlignment(Qt.AlignCenter)
            overlay_layout.addWidget(overlay_label)

            overlay.setGeometry(self.rect())
            overlay.hide()
            self.drop_overlay = overlay

        except Exception as e:
            debug_print(f"Error creando el overlay de drop: {e}")
            self.drop_overlay = None

    def resizeEvent(self, event):
        super(InputDialog, self).resizeEvent(event)
        if self.drop_overlay is not None:
            self.drop_overlay.setGeometry(self.rect())

    def _set_drop_overlay_visible(self, visible):
        """Muestra u oculta el cartel de drop."""
        if self.drop_overlay is None:
            return
        if visible:
            self.drop_overlay.setGeometry(self.rect())
            self.drop_overlay.raise_()
            self.drop_overlay.show()
        else:
            self.drop_overlay.hide()

    @staticmethod
    def _media_paths_from_mime(mime_data):
        """
        Rutas locales de png/jpg dentro de un drop. Todo lo demas (carpetas,
        otros formatos, urls remotas) se ignora.
        """
        paths = []
        if mime_data is None or not mime_data.hasUrls():
            return paths

        for url in mime_data.urls():
            if not url.isLocalFile():
                continue
            local_path = url.toLocalFile()
            if os.path.splitext(local_path)[1].lower() not in DROPPED_MEDIA_EXTENSIONS:
                continue
            if not os.path.isfile(local_path):
                continue
            paths.append(local_path)

        return paths

    def dragEnterEvent(self, event):
        self._drag_has_media = bool(self._media_paths_from_mime(event.mimeData()))
        if self._drag_has_media:
            event.acceptProposedAction()
            self._set_drop_overlay_visible(True)
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if self._drag_has_media:
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragLeaveEvent(self, event):
        self._drag_has_media = False
        self._set_drop_overlay_visible(False)
        event.accept()

    def dropEvent(self, event):
        self._drag_has_media = False
        self._set_drop_overlay_visible(False)
        paths = self._media_paths_from_mime(event.mimeData())
        if not paths:
            debug_print("Drop ignorado: no hay png/jpg validos")
            event.ignore()
            return
        event.acceptProposedAction()
        self.add_dropped_images(paths)

    def add_dropped_images(self, image_paths):
        """
        Suma media arrastrada al dialogo, sin repetir la que ya esta cargada.

        Descarta dos casos y avisa por los dos: lo que ya vive en el cache de
        ReviewPic, porque el checkbox de limpieza borra esa carpeta entera y a
        la media arrastrada se le prometio que no se toca; y lo que Qt no puede
        decodificar, porque sin thumbnail no hay boton para sacarla del mensaje
        y se subiria a Flow a ciegas.
        """
        known = set()
        for path in list(self.review_images) + list(self.dropped_images):
            known.add(os.path.normcase(os.path.abspath(path)))

        candidates = []
        from_cache = []
        for path in image_paths:
            key = os.path.normcase(os.path.abspath(path))
            if key in known:
                debug_print(f"Media arrastrada repetida, se ignora: {path}")
                continue
            known.add(key)
            if is_inside_review_cache(path):
                from_cache.append(path)
                continue
            candidates.append(path)

        added = []
        unreadable = []
        if candidates:
            self._ensure_thumbnails_section()
            for path in candidates:
                if self._add_thumbnail_widget(path, dropped=True) is None:
                    unreadable.append(path)
                    continue
                self.dropped_images.append(path)
                added.append(path)
            # Los thumbnails arrastrados se crean recien aca: hay que volver a
            # pasar la fuente del pack para que no salgan con la del host.
            apply_ui_font(self)
            self._refresh_window_size()
            debug_print(
                f"Media arrastrada agregada: {len(added)} "
                f"(total {len(self.dropped_images)})"
            )

        self._warn_about_rejected_media(from_cache, unreadable)

    def _warn_about_rejected_media(self, from_cache, unreadable):
        """
        Avisa por la media que no entro al mensaje. Sin esto el usuario ve que
        no aparecio el thumbnail y no tiene forma de saber por que.
        """
        if not from_cache and not unreadable:
            return

        lines = []
        if from_cache:
            lines.append(
                "Estas imágenes ya están en el cache de ReviewPic. Se manejan "
                "con el checkbox de borrado, no como media adjunta:"
            )
            lines.extend(f"  - {os.path.basename(path)}" for path in from_cache)
        if unreadable:
            if lines:
                lines.append("")
            lines.append("Estos archivos no se pudieron leer como imagen:")
            lines.extend(f"  - {os.path.basename(path)}" for path in unreadable)

        message = "\n".join(lines)
        debug_print(f"Media arrastrada descartada:\n{message}")
        # El aviso se difiere: abrir un modal adentro del dropEvent deja el
        # loop de drag de Qt abierto y en Windows puede colgar el arrastre.
        # singleShot con un callable pelado no tiene objeto de contexto, asi
        # que Qt no puede autodesconectarlo: hoy no dangla solo porque el lambda
        # sostiene al dialogo. Si alguien le diera un parent o WA_DeleteOnClose,
        # el objeto C++ moriria primero y el slot reventaria.
        QtCore.QTimer.singleShot(
            0,
            lambda: (
                show_info(self, "Media no agregada", message)
                if is_widget_alive(self)
                else None
            ),
        )

    def remove_dropped_image(self, image_path, container_widget):
        """
        Saca del mensaje una imagen arrastrada. Nunca toca el archivo en disco:
        es media del usuario, no una captura del cache de ReviewPic.
        """
        try:
            if image_path in self.dropped_images:
                self.dropped_images.remove(image_path)

            container_widget.setParent(None)
            container_widget.deleteLater()
            self._refresh_window_size()

            debug_print(f"Media arrastrada quitada del mensaje: {image_path}")

        except Exception as e:
            debug_print(f"Error quitando media arrastrada: {e}")

    def _remove_thumbnails_section(self):
        """
        Saca el scroll cuando no queda ninguna imagen. Si no, deja un hueco
        vacio del alto del scroll abajo de la caja de texto.
        """
        if self.thumbnails_scroll_area is None:
            return

        self.layout.removeWidget(self.thumbnails_scroll_area)
        self.thumbnails_scroll_area.setParent(None)
        self.thumbnails_scroll_area.deleteLater()
        self.thumbnails_scroll_area = None
        self.thumbnails_layout = None

    def _refresh_window_size(self):
        """
        Recalcula ancho y alto despues de sumar o sacar thumbnails. El ancho esta
        fijado para que adjustSize solo mueva la altura, asi que primero hay que
        soltarlo; si ya no queda ninguna imagen se lo deja suelto para que la
        ventana pueda volver a su tamano natural.
        """
        try:
            if not self.review_images and not self.dropped_images:
                self._remove_thumbnails_section()

            self.setMinimumWidth(0)
            self.setMaximumWidth(QWIDGETSIZE_MAX)
            if self.thumbnails_layout is not None:
                self.adjust_window_size()
                self.setFixedWidth(self.width())
            self.adjustSize()
        except Exception as e:
            debug_print(f"Error refrescando el tamano de la ventana: {e}")

    def extract_frame_number_from_filename(self, filename):
        """
        Extrae el numero de frame de un nombre de archivo.
        Busca patrones como _0001.jpg, _1234.jpg, etc.
        """
        try:
            # Obtener solo el nombre sin extension
            name_without_ext = os.path.splitext(os.path.basename(filename))[0]

            # Buscar el ultimo grupo de 4 digitos precedido por guion bajo
            import re

            match = re.search(r"_(\d{4})(?:_\d+)?$", name_without_ext)
            if match:
                return match.group(1)

            # Si no encuentra el patron, buscar cualquier numero al final
            match = re.search(r"_(\d+)(?:_\d+)?$", name_without_ext)
            if match:
                return match.group(1).zfill(4)  # Rellenar con ceros a la izquierda

            return "----"

        except Exception as e:
            debug_print(f"Error extrayendo numero de frame: {e}")
            return "----"

    def adjust_window_size(self):
        """
        Ajusta el ancho de la ventana basado en el numero de thumbnails.
        Minimo: ancho actual, Maximo: 1500px
        """
        try:
            # Cuenta las capturas de ReviewPic y la media arrastrada: las dos
            # ocupan una columna del mismo ancho en el scroll.
            num_images = len(self.review_images) + len(self.dropped_images)
            if not num_images:
                return

            # Calcular ancho necesario basado en thumbnails
            thumbnail_width = THUMBNAIL_WIDTH
            thumbnail_spacing = 10
            margin = 40  # Margen total (izquierda + derecha)
            required_width = (
                (num_images * thumbnail_width)
                + ((num_images - 1) * thumbnail_spacing)
                + margin
            )

            # Obtener ancho actual de la ventana
            current_width = self.width() if hasattr(self, "width") else 400

            # Aplicar limites: minimo el ancho actual, maximo 1500
            min_width = max(current_width, 400)
            max_width = 1500

            new_width = max(min_width, min(required_width, max_width))

            debug_print(
                f"Ajustando ancho de ventana: {num_images} imagenes, ancho requerido: {required_width}, nuevo ancho: {new_width}"
            )

            self.resize(new_width, self.height())

        except Exception as e:
            debug_print(f"Error ajustando tamaño de ventana: {e}")

    def delete_single_image(self, image_path, container_widget):
        """
        Borra una imagen individual del disco y la remueve de la UI.

        Args:
            image_path: Ruta completa del archivo de imagen a borrar
            container_widget: Widget contenedor del thumbnail a remover
        """
        try:
            # Confirmar borrado. recommended=False: es destructivo y el default
            # original era No, asi que ningun boton queda empujado.
            reply = ask_question(
                self,
                "Confirmar borrado",
                f"¿Estás seguro de que quieres borrar esta imagen?\n{os.path.basename(image_path)}",
                recommended=False,
            )

            if reply:
                # Borrar archivo del disco
                if os.path.exists(image_path):
                    os.remove(image_path)
                    debug_print(f"Imagen borrada del disco: {image_path}")

                # Remover de la lista de review_images
                if image_path in self.review_images:
                    self.review_images.remove(image_path)
                    debug_print(
                        f"Imagen removida de la lista. Quedan {len(self.review_images)} imágenes"
                    )

                # Remover el widget del thumbnail de la UI
                container_widget.setParent(None)
                container_widget.deleteLater()

                # Actualizar tamaño de ventana si es necesario
                self._refresh_window_size()

                debug_print(f"Thumbnail removido de la UI")
            else:
                debug_print("Borrado cancelado por el usuario")

        except Exception as e:
            debug_print(f"Error borrando imagen individual: {e}")
            import traceback

            debug_print(traceback.format_exc())
            show_warning(
                self, "Error", f"No se pudo borrar la imagen:\n{str(e)}"
            )

    def _add_submission_selectors(self, submission):
        """Una fila con Submitting For (editable) y Media Color, arriba del texto."""
        row = QHBoxLayout()
        row.setSpacing(Metric.SPACING)

        self.submitting_for_combo = ArrowComboBox(self)
        self.submitting_for_combo.setEditable(True)
        self.submitting_for_combo.addItems(list(SUBMITTING_FOR_OPTIONS))
        current_for = (submission.get(FIELD_SUBMITTING_FOR) or "").strip()
        # Un valor custom guardado antes se muestra tal cual en el campo editable.
        self.submitting_for_combo.setCurrentText(current_for or SUBMITTING_FOR_OPTIONS[0])
        # Un valor largo se lee desde el principio (si no, queda corrido y corta la primera letra).
        self.submitting_for_combo.lineEdit().setCursorPosition(0)

        self.media_color_combo = ArrowComboBox(self)
        self.media_color_combo.addItems(list(MEDIA_COLOR_OPTIONS))
        current_color = (submission.get(FIELD_MEDIA_COLOR) or "").strip()
        if current_color and current_color not in MEDIA_COLOR_OPTIONS:
            # Valor escrito a mano en Flow: se conserva como opcion extra para
            # no pisarlo sin que el supervisor lo vea.
            self.media_color_combo.addItem(current_color)
        if current_color:
            self.media_color_combo.setCurrentText(current_color)

        row.addWidget(QLabel("Submitting For:"))
        row.addWidget(self.submitting_for_combo, 1)
        row.addSpacing(Metric.SPACING)
        row.addWidget(QLabel("Media Color:"))
        row.addWidget(self.media_color_combo, 1)
        self.layout.addLayout(row)

    def accept(self):
        """En modo submission, una nota vacia se confirma antes de guardarla.

        El slate de entrega sale con la nota que haya: un OK sin texto (o un
        Ctrl+Enter de mas) la dejaba vacia, o borraba la que ya estaba, sin
        avisar. recommended=False: ninguna opcion queda empujada por Enter.
        """
        if self.submission_mode and not self.text_edit.toPlainText().strip():
            if not ask_question(
                self,
                "Empty Submission Note",
                "The submission note is empty. The delivery slate will go out without one.\n\n"
                "Save it empty anyway?",
                yes_text="Save empty",
                no_text="Write it",
                recommended=False,
            ):
                self.text_edit.setFocus()
                return
        super(InputDialog, self).accept()

    def get_submission(self):
        """Dict de campos de Version con lo que eligio el supervisor."""
        if not self.submission_mode:
            return None
        return submission_values(
            self.text_edit.toPlainText(),
            self.submitting_for_combo.currentText(),
            self.media_color_combo.currentText(),
        )

    def get_text(self):
        if self.exec_() == QDialog.Accepted:
            return self.text_edit.toPlainText()
        else:
            return None

    def should_delete_images(self):
        """
        Retorna True si el usuario marco el checkbox para borrar imagenes.
        """
        return self.delete_images_checkbox and self.delete_images_checkbox.isChecked()

    def get_review_images(self):
        """
        Retorna la lista de capturas de ReviewPic encontradas en el cache.
        """
        return self.review_images

    def get_dropped_images(self):
        """
        Retorna la media que el usuario arrastro al dialogo. Va separada de las
        capturas: se sube a Flow con su nombre original y no se borra del disco.
        """
        return self.dropped_images

    def open_image_with_default_viewer(self, image_path):
        """
        Abre la imagen especificada con el visor de imagenes predeterminado del sistema operativo.
        """
        debug_print(f"Intentando abrir imagen: {image_path}")
        try:
            if platform.system() == "Windows":
                os.startfile(image_path)
            elif platform.system() == "Darwin":  # macOS
                subprocess.call(["open", image_path])
            else:  # Linux y otros
                subprocess.call(["xdg-open", image_path])
            debug_print(f"Imagen abierta exitosamente: {image_path}")
        except Exception as e:
            debug_print(f"Error al abrir la imagen {image_path}: {e}")


def delete_review_pic_cache():
    """
    Borra completamente la carpeta ReviewPic_Cache y todo su contenido.
    """
    try:
        cache_dir = get_review_pic_cache_dir()

        if os.path.exists(cache_dir):
            # Carpeta propia de nombre fijo; si es un enlace, del otro lado no hay nada
            # nuestro y no se toca.
            st = os.lstat(cache_dir)
            if (getattr(st, "st_file_attributes", 0) & 0x400) or os.path.islink(cache_dir):
                debug_print(f"ReviewPic_Cache es un enlace, no se borra: {cache_dir}", level="warning")
                return False
            failures = []

            def _retry(func, failed, _exc):
                try:
                    os.chmod(failed, 0o666)
                    func(failed)
                except Exception:
                    failures.append(os.path.relpath(failed, cache_dir))

            shutil.rmtree(cache_dir, onerror=_retry)
            if failures or os.path.exists(cache_dir):
                debug_print(
                    f"ReviewPic_Cache NO se borro por completo ({cache_dir}). "
                    f"Quedaron: {', '.join(failures[:10]) or 'la carpeta'}",
                    level="warning",
                )
                return False
            debug_print(f"Carpeta ReviewPic_Cache borrada (verificado): {cache_dir}")
            return True
        else:
            debug_print(f"Carpeta ReviewPic_Cache no existe: {cache_dir}")
            return False

    except Exception as e:
        debug_print(f"Error borrando carpeta ReviewPic_Cache: {e}")
        return False


##### Funciones para comunicación con XYplorer (copiadas de Pull)
##### Estas funciones aplican tags en xyplorer de forma segura sin crashear si xyplorer no está abierto

def get_xy_hwnd(xy_class="ThunderRT6FormDC"):
    """Obtiene el handle de la ventana de XYplorer. Retorna None si no está abierto."""
    try:
        if platform.system() != "Windows":
            return None  # Solo funciona en Windows
        
        user32 = ctypes.windll.user32
        EnumWindows = user32.EnumWindows
        EnumWindowsProc = ctypes.WINFUNCTYPE(
            ctypes.wintypes.BOOL, ctypes.wintypes.HWND, ctypes.wintypes.LPARAM
        )
        GetClassName = user32.GetClassNameW
        EnumChildWindows = user32.EnumChildWindows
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
    except Exception as e:
        debug_print(f"Error obteniendo handle de XYplorer: {e}")
        return None


# Determina la arquitectura del sistema y define COPYDATASTRUCT
# Solo se usa en Windows, pero la definimos siempre para evitar errores
if platform.system() == "Windows":
    if platform.architecture()[0] == "32bit":
        ULONG_PTR = ctypes.wintypes.ULONG
    else:
        ULONG_PTR = ctypes.c_uint64
else:
    # Valores por defecto para sistemas no-Windows (no se usarán)
    ULONG_PTR = ctypes.c_uint64

# Define la estructura COPYDATASTRUCT (siempre definida, pero solo usada en Windows)
class COPYDATASTRUCT(ctypes.Structure):
    _fields_ = [
        ("dwData", ULONG_PTR),
        ("cbData", ctypes.wintypes.DWORD),
        ("lpData", ctypes.c_void_p),
    ]


def Send_WM_COPYDATA(xyHwnd, message):
    """Envía un mensaje WM_COPYDATA a XYplorer. Retorna None si falla."""
    try:
        if not xyHwnd or platform.system() != "Windows":
            return None
        
        cds = COPYDATASTRUCT()
        cds.dwData = 4194305
        cds.cbData = len(message.encode("utf-16-le"))
        cds_data = ctypes.create_unicode_buffer(message)
        cds.lpData = ctypes.cast(ctypes.addressof(cds_data), ctypes.c_void_p)
        user32 = ctypes.WinDLL("user32", use_last_error=True)
        result = user32.SendMessageW(xyHwnd, 0x004A, 0, ctypes.byref(cds))  # 0x004A = WM_COPYDATA
        return result
    except Exception as e:
        debug_print(f"Error enviando mensaje a XYplorer: {e}")
        return None


def _tag_shot_folder_thread(shot_base_path, tag):
    """Función que ejecuta el tagging de XYplorer en un thread separado para no bloquear Hiero."""
    try:
        debug_print(f"tag_shot_folder_thread started with shot_base_path='{shot_base_path}', tag='{tag}'")
        if tag is None:
            debug_print("Tag is None, returning without action")
            return
        
        debug_print("Getting XYplorer window handle...")
        hwnd = get_xy_hwnd()
        debug_print(f"XYplorer hwnd: {hwnd}")
        
        if hwnd:
            tag_command = f"::tag '{tag}', '{shot_base_path}';"
            debug_print(f"Sending command to XYplorer: {tag_command}")
            result = Send_WM_COPYDATA(hwnd, tag_command)
            debug_print(f"Send_WM_COPYDATA result: {result}")
            if result:
                debug_print(f"Tag '{tag}' applied to {shot_base_path}")
            else:
                debug_print(f"Failed to apply tag '{tag}' to {shot_base_path}")
        else:
            debug_print("XYplorer window not found - tag no aplicado (esto es normal si xyplorer no está abierto)")
    except Exception as e:
        debug_print(f"Error applying tag in XYplorer: {e}")
        # No re-lanzar la excepción para evitar crashear el script


def tag_shot_folder(shot_base_path, tag):
    """Inicia el tagging de XYplorer en un thread separado para no bloquear Hiero."""
    try:
        debug_print(f"tag_shot_folder called with shot_base_path='{shot_base_path}', tag='{tag}' - starting thread")
        xyplorer_thread = threading.Thread(
            target=_tag_shot_folder_thread,
            args=(shot_base_path, tag),
            daemon=True  # Thread daemon para que termine cuando termine el programa principal
        )
        xyplorer_thread.start()
        debug_print("XYplorer tagging thread started successfully")
    except Exception as e:
        debug_print(f"Error starting XYplorer tagging thread: {e}")
        # No re-lanzar la excepción para evitar crashear el script

##### Fin de funciones para XYplorer


class WorkerSignals(QObject):
    result_ready = Signal(str, int, int)
    task_finished = Signal(bool)  # Ahora incluye el estado de exito
    error = Signal(str)
    # Push que termino bien pero dejo algo sin escribir en Flow (por ejemplo
    # imagenes que no llegaron a la nota). Sin esto solo quedaba en el log.
    warning = Signal(str)
    task_only_confirmation = Signal(dict)
    debug_output = Signal()  # Nueva señal para imprimir logs
    version_check_result = Signal(
        dict
    )  # Nueva señal para resultado de verificación de versiones
    resumen_output = Signal()  # Nueva señal para imprimir resumen


class FlowVersionListSignals(QObject):
    loaded = Signal(list)
    error = Signal(str)


class SubmissionLoadSignals(QObject):
    loaded = Signal(dict)
    error = Signal(str)


def submission_version_code(base_name, original_file_name=None):
    """Code exacto de la Version del clip: el base_name con su _vNNN.

    Misma regla que read_submission_operation() del conector: si el base_name
    no trae numero, se toma el del nombre del archivo.
    """
    if original_file_name:
        version_match = re.search(r"_v(\d+)", original_file_name)
        if version_match and not any(
            part.startswith("v") and part[1:].isdigit() for part in base_name.split("_")
        ):
            return base_name + version_match.group(0)
    return base_name


class LoadSubmissionWorker(QRunnable):
    """Lee en background los campos de submission de la Version exacta del clip."""

    def __init__(self, base_name, original_file_name=None, file_path=None):
        super(LoadSubmissionWorker, self).__init__()
        self.project_backend = resolve_clip_backend(file_path, base_name)
        self.base_name = base_name
        self.original_file_name = original_file_name
        self.file_path = file_path
        self.signals = SubmissionLoadSignals()

    @Slot()
    @in_project_scope
    def run(self):
        try:
            result = call_flow_connector(
                "read_submission",
                base_name=self.base_name,
                original_file_name=self.original_file_name,
                file_path=self.file_path,
            )
            if result.get("success"):
                self.signals.loaded.emit(result)
            else:
                self.signals.error.emit(result.get("error", "Error desconocido"))
        except Exception as exc:
            self.signals.error.emit(str(exc))


class LoadFlowVersionsWorker(QRunnable):
    """Worker en background para listar versiones Flow sin bloquear UI."""

    def __init__(self, base_name, original_file_name=None, file_path=None):
        super(LoadFlowVersionsWorker, self).__init__()
        self.project_backend = resolve_clip_backend(file_path, base_name)
        self.base_name = base_name
        self.original_file_name = original_file_name
        self.file_path = file_path
        self.signals = FlowVersionListSignals()

    @Slot()
    @in_project_scope
    def run(self):
        try:
            result = call_flow_connector(
                "list_versions_for_task",
                base_name=self.base_name,
                original_file_name=self.original_file_name,
                file_path=self.file_path,
            )
            if result.get("success"):
                versions = result.get("versions", []) or []
                self.signals.loaded.emit(versions)
            else:
                self.signals.error.emit(result.get("error", "Error desconocido"))
        except Exception as exc:
            self.signals.error.emit(str(exc))


class Worker(QRunnable):
    def __init__(
        self,
        button_name,
        base_name,
        message,
        review_images=None,
        should_delete_images=False,
        original_file_name=None,
        file_path=None,
        target_version_number=None,
        allow_task_only=False,
        extra_images=None,
        submission=None,
        submission_only=False,
        submission_expected=None,
        push_check=None,
    ):
        super(Worker, self).__init__()
        # Con que contexto y que sesion se valido este push (PushCheck).
        self.push_check = push_check
        self.blocked = False  # lo freno push_check: no se escribio nada
        self.silent = False  # otro clip del mismo Push ya mostro el aviso
        # Con que app se trabaja el proyecto del clip: la base local, el
        # servidor y el aviso de este push salen todos de aca.
        self.project_backend = resolve_clip_backend(file_path, base_name)
        self.button_name = button_name
        self.base_name = base_name
        self.message = message
        self.review_images = review_images or []
        # Media arrastrada al dialogo de notas: se adjunta a la misma nota que
        # las capturas, pero con su nombre original.
        self.extra_images = extra_images or []
        # Campos del slate de entrega (Ctrl+Alt+Click en Rev Dir). Si vienen,
        # el conector los escribe en la Version y no crea Note.
        self.submission = submission
        self.submission_only = submission_only
        # Lo que mostro el dialogo al abrirse (campos, estado de la task y
        # version_id): el conector lo compara contra Flow antes de escribir.
        self.submission_expected = submission_expected
        self.should_delete_images = should_delete_images
        self.original_file_name = original_file_name
        self.file_path = file_path
        self.target_version_number = target_version_number
        self.allow_task_only = allow_task_only
        self.task_only_mode = False
        self.task_only_prompt_context = None
        self.last_error_message = None
        self.pending_warnings = []
        self.signals = WorkerSignals()

    def _push_context_lines(self):
        project_name = extract_project_name_from_path(self.file_path)
        if not project_name:
            project_name = extract_project_name(self.base_name)

        shot_code = extract_shot_code(self.base_name) or "No detectado"
        task_name = extract_task_name(self.base_name)
        task_name = normalize_task_name(task_name) if task_name else "No detectada"

        version_label = None
        if self.target_version_number is not None:
            try:
                version_label = f"v{int(self.target_version_number):03d}"
            except Exception:
                version_label = str(self.target_version_number)
        if not version_label and self.original_file_name:
            match = re.search(r"_v(\d+)", self.original_file_name, re.IGNORECASE)
            if match:
                version_label = f"v{int(match.group(1)):03d}"
        if not version_label:
            match = re.search(r"_v(\d+)", self.base_name, re.IGNORECASE)
            if match:
                version_label = f"v{int(match.group(1)):03d}"
        if not version_label:
            version_label = "No detectada"

        return [
            f"Proyecto buscado: {project_name or 'No detectado'}",
            f"Shot buscado: {shot_code}",
            f"Task buscada: {task_name}",
            f"Version buscada: {version_label}",
            f"Estado solicitado: {self.button_name}",
            f"Archivo: {self.original_file_name or os.path.basename(self.file_path or '') or 'No disponible'}",
        ]

    def _push_context_dict(self):
        lines = self._push_context_lines()
        context = {}
        for line in lines:
            key, _sep, value = line.partition(": ")
            context[key] = value
        context["error_message"] = self.last_error_message or ""
        return context

    def _format_error_with_context(self, error_message):
        context = "\n".join(self._push_context_lines())
        return f"{error_message}\n\nContexto de busqueda:\n{context}"

    @staticmethod
    def _is_task_only_candidate(result):
        """La task existe y le falta la Version: se puede ofrecer cambiar solo la task.

        Se decide por el codigo del resultado y no por el texto del error, que
        es para la persona y puede cambiar.
        """
        return result.get("error_code") == "version_not_found"

    def _blocked_result(self):
        """Resultado con error si ya no vale lo que se valido al empezar, o None."""
        if not self.push_check:
            return None
        try:
            reason = self.push_check.blocker(self.base_name)
        except Exception as exc:
            debug_print(f"Worker: fallo el chequeo antes de escribir: {exc}")
            reason = self.push_check.block(f"The ShotSync session could not be checked:\n{exc}")
        if not reason:
            return None
        self.blocked = True
        self.silent = not self.push_check.first_notice()
        if len(self.push_check.names) > 1:
            reason += self.push_check.clips_text()
        else:
            reason += f"\n\n{self.base_name} was not pushed."
        if self.message:
            reason += f"\n\nYour note, to send it again:\n{self.message}"
        if self.extra_images:
            reason += (
                f"\n\n{len(self.extra_images)} image(s) you added were not sent. "
                "Add them again next time."
            )
        if self.review_images:
            reason += (
                f"\n\n{len(self.review_images)} Review Pic image(s) were not sent. "
                "They will show up again in the note."
            )
        return {"success": False, "error": reason}

    @Slot()
    @in_project_scope
    def run(self):
        db_manager = DBManager()  # Crear la conexión en el hilo correcto
        success = False
        # El finally los usa para decidir si borra ReviewPic_Cache.
        images_total = len(self.review_images) + len(self.extra_images)
        images_attached = 0

        try:
            debug_print(
                f"Worker: Iniciando operación {self.button_name} para {self.base_name}"
            )
            # El texto de la nota solo viaja por stdin al conector: si Flow no
            # la crea, esta linea es la unica copia que queda para reenviarla.
            if self.message:
                debug_print(f"Worker: Texto de la nota:\n{self.message}")

            # La verificación de versiones ya se hizo en el timeline antes de crear el Worker
            # No es necesario hacer otra verificación con Flow aquí (era redundante)
            debug_print(
                "Worker: Verificación de versiones ya realizada en timeline, procediendo con push"
            )

            # Usar la operación optimizada que hace todo en una sola llamada
            debug_print(f"=== Worker: Preparando envío de imágenes ===")
            debug_print(
                f"Worker: Total de imágenes a enviar: "
                f"{len(self.review_images) + len(self.extra_images)} "
                f"({len(self.review_images)} de ReviewPic, "
                f"{len(self.extra_images)} arrastradas)"
            )
            if self.review_images or self.extra_images:
                debug_print(f"Worker: Lista de imágenes que se enviarán a Flow:")
                for idx, img_path in enumerate(
                    list(self.review_images) + list(self.extra_images), 1
                ):
                    debug_print(f"  [{idx}] {img_path}")
                    if not os.path.exists(img_path):
                        debug_print(
                            f"  ⚠️  ADVERTENCIA: La imagen [{idx}] NO EXISTE en disco: {img_path}"
                        )
            else:
                debug_print(f"Worker: No hay imágenes para enviar")

            result = self._blocked_result() or call_flow_connector(
                "execute_full_push",
                button_name=self.button_name,
                base_name=self.base_name,
                message=self.message,
                review_images=self.review_images,
                extra_images=self.extra_images,
                original_file_name=getattr(self, "original_file_name", None),
                file_path=getattr(self, "file_path", None),
                target_version_number=getattr(self, "target_version_number", None),
                allow_task_only=getattr(self, "allow_task_only", False),
                submission=getattr(self, "submission", None),
                submission_only=getattr(self, "submission_only", False),
                submission_expected=getattr(self, "submission_expected", None),
            )

            # Capturar información para el resumen
            images_total = len(self.review_images) + len(self.extra_images)
            images_attached = 0
            error_message = None

            if result["success"]:
                debug_print("Worker: Operación de red completada exitosamente")
                # Dual-Write silencioso ANTES de que finally borre ReviewPic_Cache
                flow_ids = result.get("flow_ids")
                if isinstance(flow_ids, dict):
                    all_push_imgs = list(self.review_images or []) + list(
                        self.extra_images or []
                    )
                    enqueue_dual_write(
                        "push",
                        {
                            "flow_ids": flow_ids,
                            "review_images": list(self.review_images or []),
                            "extra_images": list(self.extra_images or []),
                        },
                        temp_files=all_push_imgs if all_push_imgs else None,
                    )
                # Verificar si hay información sobre imágenes adjuntadas en el resultado
                if "images_attached" in result:
                    images_attached = result["images_attached"]
                    debug_print(
                        f"Worker: Imágenes adjuntadas según Flow: {images_attached} de {images_total} enviadas"
                    )
                success = True
                self.task_only_mode = bool(result.get("task_only"))

                # Warnings de Flow: partes del push que no se escribieron.
                self.pending_warnings = list(result.get("warnings") or [])
                for warning in self.pending_warnings:
                    debug_print(f"Worker: Advertencia de Flow: {warning}")

                # Si fue exitoso, actualizar también la base de datos local.
                # La DB es cache de Flow: solo se escribe lo que Flow confirmó.
                self.update_local_database(db_manager, result.get("applied"))
                
                # Aplicar tag en xyplorer después de actualizar exitosamente
                # Guardar solo la submission note no cambia estados: sin tag.
                if not self.submission_only:
                    self.apply_xyplorer_tag()
            else:
                error_message = result.get("error", "Unknown error")
                # Submission que no se guardo (desactualizada o fallo a mitad):
                # la fila de la base deja de valer y la proxima vez se lee de Flow.
                expected = getattr(self, "submission_expected", None) or {}
                if self.submission and expected.get("version_id") and not self.blocked:
                    db_manager.forget_version_submission(expected["version_id"])
                self.last_error_message = (
                    error_message if self.blocked
                    else self._format_error_with_context(error_message)
                )
                debug_print(f"Worker: Error en operación de red: {error_message}")
                debug_print(self.last_error_message)
                if self._is_task_only_candidate(result):
                    self.task_only_prompt_context = self._push_context_dict()
                success = False

            # Generar resumen
            self.generate_resumen(success, images_total, images_attached, error_message)

        except Exception as e:
            debug_print(f"Worker: Exception in Worker.run: {e}")
            success = False
            self.last_error_message = self._format_error_with_context(
                f"Excepcion: {str(e)}"
            )
            # Generar resumen incluso en caso de excepción
            images_total = len(self.review_images) + len(self.extra_images)
            self.generate_resumen(success, images_total, 0, f"Excepción: {str(e)}")
        finally:
            # Cerrar la conexión a la base de datos
            if db_manager:
                db_manager.close()
            debug_print(f"[Handles] fin Push (Worker {self.base_name}): {_handles_log_text()}")

            # Borrar imagenes SOLO si se completó exitosamente, todas llegaron
            # a la nota y el usuario lo solicitó. Si alguna no subió, la
            # captura queda en ReviewPic_Cache para volver a mandarla.
            images_missing = images_attached < images_total
            if success and self.should_delete_images and not images_missing:
                debug_print(
                    "Worker: Operacion exitosa: Borrando carpeta ReviewPic_Cache como solicitó el usuario"
                )
                delete_review_pic_cache()
            elif self.should_delete_images:
                debug_print(
                    "Worker: NO se borra la carpeta ReviewPic_Cache "
                    f"(success={success}, imagenes {images_attached} de {images_total})"
                )

            if not success and self.task_only_prompt_context:
                self.signals.task_only_confirmation.emit(self.task_only_prompt_context)
            elif not success and self.last_error_message and not self.silent:
                self.signals.error.emit(self.last_error_message)
            elif success and self.pending_warnings:
                self.signals.warning.emit("\n".join(self.pending_warnings))
            self.signals.task_finished.emit(success)
            self.signals.debug_output.emit()  # Emitir señal al finalizar
            self.signals.resumen_output.emit()  # Emitir señal para imprimir resumen

    def continue_after_version_check(self):
        """Método para continuar la operación después de que el usuario confirme la versión"""
        debug_print("Worker: Continuando después de verificación de versiones")

        # Crear una nueva instancia del Worker con skip_version_check=True
        new_worker = Worker(
            self.button_name,
            self.base_name,
            self.message,
            self.review_images,
            self.should_delete_images,
            self.original_file_name,
            self.file_path,
            target_version_number=self.target_version_number,
            allow_task_only=self.allow_task_only,
            extra_images=self.extra_images,
            push_check=self.push_check,
        )

        # Conectar las mismas señales
        new_worker.signals.result_ready.connect(self.signals.result_ready)
        new_worker.signals.task_finished.connect(self.signals.task_finished)
        new_worker.signals.debug_output.connect(self.signals.debug_output)
        new_worker.signals.resumen_output.connect(self.signals.resumen_output)
        new_worker.signals.version_check_result.connect(
            self.signals.version_check_result
        )
        new_worker.signals.error.connect(self.signals.error)
        new_worker.signals.warning.connect(self.signals.warning)
        new_worker.signals.task_only_confirmation.connect(
            self.signals.task_only_confirmation
        )

        # Marcar que debe saltar la verificación de versiones
        new_worker.skip_version_check = True
        new_worker.project_backend = self.project_backend

        # Ejecutar el nuevo Worker
        QThreadPool.globalInstance().start(new_worker)

    def continue_task_only(self):
        debug_print("Worker: Reintentando Push en modo task-only")
        new_worker = Worker(
            self.button_name,
            self.base_name,
            None,
            [],
            False,
            self.original_file_name,
            self.file_path,
            target_version_number=self.target_version_number,
            allow_task_only=True,
            push_check=self.push_check,
        )
        new_worker.project_backend = self.project_backend
        new_worker.signals.result_ready.connect(self.signals.result_ready)
        new_worker.signals.task_finished.connect(self.signals.task_finished)
        new_worker.signals.debug_output.connect(self.signals.debug_output)
        new_worker.signals.resumen_output.connect(self.signals.resumen_output)
        new_worker.signals.version_check_result.connect(
            self.signals.version_check_result
        )
        new_worker.signals.error.connect(self.signals.error)
        new_worker.signals.warning.connect(self.signals.warning)
        new_worker.signals.task_only_confirmation.connect(
            self.signals.task_only_confirmation
        )
        QThreadPool.globalInstance().start(new_worker)

    def update_local_database(self, db_manager, applied=None):
        """Actualiza la base de datos local (cache de Flow) con los cambios.

        Solo se escribe lo que Flow confirmó como aplicado (`applied`).
        Si Flow no informa `applied` no se escribe nada: es preferible dejar
        la DB desactualizada (el Pull la refresca) antes que dejarla con
        información que Flow nunca recibió.
        """
        try:
            if not applied:
                debug_print(
                    "Worker: Flow no informó qué se aplicó; no se escribe la DB local"
                )
                return
            # Campos del slate: a la Version EXACTA del clip, no a la ultima de la
            # task (la que usa el resto de este metodo).
            expected = getattr(self, "submission_expected", None) or {}
            if applied.get("submission") and self.submission and expected.get("version_id"):
                db_manager.update_version_submission(expected["version_id"], self.submission)
            # Extraer project_name desde la ruta (VFX-NOMBRE) o fallback al filename
            project_name = extract_project_name_from_path(self.file_path)
            if project_name:
                debug_print(f"Worker: project_name (from path): {project_name}")
            else:
                project_name = extract_project_name(self.base_name)
                debug_print(f"Worker: project_name (from filename fallback): {project_name}")
            shot_code = extract_shot_code(self.base_name)

            # Extraer task_name usando función compartida.
            # normalize_task_name resuelve aliases ("compo" → "comp") para la búsqueda en DB.
            task_name_extracted = extract_task_name(self.base_name)
            if task_name_extracted:
                task_name = normalize_task_name(task_name_extracted)
            else:
                # Fallback: buscar task antes de la versión
                parts = self.base_name.split("_")
                version_number_str = None
                for part in parts:
                    if part.startswith("v") and part[1:].isdigit():
                        version_number_str = part
                        break

                if version_number_str:
                    try:
                        version_index = parts.index(version_number_str)
                        if version_index > 0:
                            # normalize aplica aliases y la familia CG en client
                            task_name = normalize_task_name(parts[version_index - 1])
                        else:
                            task_name = "comp"  # Fallback por defecto
                    except ValueError:
                        task_name = "comp"  # Fallback por defecto
                else:
                    task_name = "comp"  # Fallback por defecto

            sg_status = status_translation.get(self.button_name, None)

            if not sg_status:
                return

            # Buscar shot en base de datos local
            db_shot = db_manager.find_shot(project_name, shot_code)
            if not db_shot:
                debug_print(
                    f"Worker: No se encontró el shot {shot_code} en la base de datos local"
                )
                return

            # Buscar tarea en base de datos local
            db_task = db_manager.find_task(db_shot["id"], task_name)
            if not db_task:
                debug_print(
                    f"Worker: No se encontró la tarea {task_name} en la base de datos local"
                )
                return

            # Actualizar estado de tarea local (solo si Flow lo aplicó)
            if applied.get("task_status"):
                debug_print(
                    f"Worker: Actualizando estado de tarea local (ID: {db_task['id']}) a: {sg_status}"
                )
                db_manager.update_task_status(db_task["id"], sg_status)
                # PipeSync abierto no se entera de una escritura externa a la base:
                # se le avisa para que repinte Shots, Review, Prod y Gantt ya.
                # Corre en el hilo del worker; si PipeSync no esta abierto, no pasa nada.
                try:
                    from LGA_NKS_Shared.LGA_NKS_PipeSyncEvents import (
                        notify_task_status_changed,
                    )

                    task_keys = db_task.keys()
                    notify_task_status_changed(
                        db_task["task_id"] if "task_id" in task_keys else None,
                        sg_status,
                        task_local_id=db_task["id"],
                        log=debug_print,
                    )
                except Exception as e:
                    debug_print(f"Worker: no se pudo avisar a PipeSync: {e}")
            else:
                debug_print(
                    "Worker: Flow no aplicó el estado de la task; no se actualiza en la DB local"
                )

            if self.task_only_mode:
                debug_print(
                    "Worker: task_only_mode=True, no se actualiza Version local ni se agrega nota local"
                )
                return

            # Task CG: el stream (disciplina) del clip discrimina entre
            # versiones que comparten numero dentro de la misma task.
            stream_token = None
            if task_name == CG_TASK_NAME:
                raw_stream = extract_task_name(self.base_name)
                stream_token = raw_stream.lower() if raw_stream else None
                debug_print(f"Worker: stream CG del clip: '{stream_token}'")

            # La misma versión que escribió el servidor: la elegida con Shift+Click
            # o la del clip. Si no está en la DB local, la más reciente.
            target_version = None
            wanted_number = self.target_version_number
            if wanted_number is None:
                wanted_number = extract_version_number_from_string(self.original_file_name or "")
            if wanted_number:
                target_version = db_manager.find_version_by_number(
                    db_task["id"], int(wanted_number),
                    stream_token=stream_token,
                )
                if target_version:
                    debug_print(
                        f"Worker: Usando versión local v{target_version['version_number']} (ID: {target_version['id']})"
                    )
                else:
                    debug_print(
                        f"Worker: No se encontró la versión v{wanted_number} en DB local, fallback a latest"
                    )

            if not target_version:
                target_version = db_manager.find_latest_version(
                    db_task["id"], stream_token=stream_token
                )

            if target_version:
                # El estado de versión se replica tal cual lo aplicó Flow,
                # para no reintroducir divergencias de traducción de estados.
                version_status = (
                    applied.get("version_status_value")
                    if applied.get("version_status")
                    else None
                )

                if version_status:
                    debug_print(
                        f"Worker: Actualizando estado de versión local (ID: {target_version['id']}, "
                        f"version: {target_version['version_number']}) a: {version_status}"
                    )
                    db_manager.update_version_status(
                        db_task["id"],
                        target_version["version_number"],
                        version_status,
                        stream_token=stream_token,
                    )
                else:
                    debug_print(
                        "Worker: Flow no aplicó estado de versión; no se actualiza en la DB local"
                    )

                # Añadir nota solo si Flow creó la nota
                if self.message and applied.get("note"):
                    debug_print(
                        f"Worker: Añadiendo nota a versión local (ID: {target_version['id']})"
                    )
                    db_manager.add_version_note(
                        target_version["id"], self.message, note_sg_id=applied.get("note_id")
                    )
                elif self.message:
                    debug_print(
                        "Worker: Flow no creó la nota; no se agrega a la DB local "
                        "(el texto quedó arriba, en 'Texto de la nota')"
                    )

        except Exception as e:
            debug_print(f"Worker: Error actualizando base de datos local: {e}")

    def apply_xyplorer_tag(self):
        """Aplica el tag correspondiente en xyplorer basándose en el estado.
        Si xyplorer no está abierto, simplemente no aplica el tag sin dar error."""
        try:
            # Obtener el tag de xyplorer del diccionario de estados
            sg_status = status_translation.get(self.button_name, None)
            if not sg_status:
                debug_print("Worker: No se encontró estado válido para aplicar tag")
                return
            
            # Buscar el tag en el diccionario
# El orden de los valores es:
            # (nombre en Flow/ShotGrid, color_hex[, tag XYplorer])
            task_status_name, new_color_hex, xyplorer_tag = task_status_dict.get(
                sg_status,
                ("Estado desconocido", "#000000", None),
            )
            
            if not xyplorer_tag:
                debug_print(f"Worker: No hay tag de xyplorer para el estado '{sg_status}'")
                return
            
            # La ruta del clip llega leida desde el hilo principal: aca, en el
            # hilo del Worker, no se puede usar la API de Hiero.
            file_path = self.file_path
            if not file_path:
                debug_print("Worker: No se tiene file_path para calcular shot_base_path")
                return
            
            # Calcular shot_base_path (igual que en Pull)
            normalized_path = os.path.normpath(file_path)
            path_parts = normalized_path.split(os.sep)
            
            if os.path.isabs(file_path) and len(path_parts) >= 5:
                shot_base_path = os.path.dirname(
                    os.path.dirname(os.path.dirname(os.path.dirname(file_path)))
                )
                debug_print(f"Worker: shot_base_path calculado: {shot_base_path}")
            else:
                debug_print("Worker: No se puede calcular shot_base_path (ruta inválida)")
                return
            
            # Aplicar el tag en xyplorer (solo si está habilitado y tenemos los datos necesarios)
            if XYPlorer_Tags and shot_base_path and xyplorer_tag:
                debug_print(f"Worker: Aplicando tag '{xyplorer_tag}' a '{shot_base_path}'")
                tag_shot_folder(shot_base_path, xyplorer_tag)
            else:
                debug_print(f"Worker: No se aplicará tag - XYPlorer_Tags: {XYPlorer_Tags}, shot_base_path: {shot_base_path}, xyplorer_tag: {xyplorer_tag}")
        
        except Exception as e:
            debug_print(f"Worker: Error aplicando tag en xyplorer: {e}")
            import traceback
            debug_print(traceback.format_exc())
            # No re-lanzar la excepción para evitar crashear el script

    def generate_resumen(self, success, images_total, images_attached, error_message):
        """Genera un resumen del proceso de push"""
        debug_resumen_print("=" * 70)
        debug_resumen_print("RESUMEN DEL PUSH")
        debug_resumen_print("=" * 70)
        debug_resumen_print(f"Shot: {self.base_name}")
        debug_resumen_print(f"Estado: {self.button_name}")

        if success:
            debug_resumen_print("✅ RESULTADO: ÉXITO")
        else:
            debug_resumen_print("❌ RESULTADO: ERROR")
            if error_message:
                debug_resumen_print(f"   Error: {error_message}")

        debug_resumen_print("")
        debug_resumen_print("IMÁGENES:")
        debug_resumen_print(f"   Total encontradas: {images_total}")
        if images_total > 0:
            debug_resumen_print(f"   Subidas exitosamente: {images_attached}")
            if images_attached < images_total:
                debug_resumen_print(f"   ⚠️  FALLIDAS: {images_total - images_attached}")
            elif images_attached == images_total:
                debug_resumen_print(
                    f"   ✅ Todas las imágenes se subieron correctamente"
                )
        else:
            debug_resumen_print("   No había imágenes para enviar")

        debug_resumen_print("=" * 70)


class MessageBoxManager:
    def __init__(self):
        self.message_boxes = []

    def show_warning_message(self, info):
        app = QApplication.instance()
        if app is None:
            app = QApplication([])
        # Cartel con el estilo del pack; sigue siendo no modal y vive en la
        # lista para que no lo recoja el garbage collector.
        msg_box = styled_message_box(None, "Version Warning", "")
        msg_box.setTextFormat(Qt.RichText)  # Permite el formato HTML
        msg_box.setText(info)
        msg_box.setStandardButtons(QMessageBox.Ok)
        msg_box.setWindowModality(Qt.NonModal)
        msg_box.show()
        self.message_boxes.append(msg_box)


def extract_version_number_from_string(version_str):
    """Extrae el número de versión de una cadena como 'LC_4007_010_DeAging_Pamela_comp_v05'."""
    # Buscar el patrón _v\d+ al final del nombre (igual que en LGA_NKS_Flow_Pull.py)
    match = re.search(r"_v(\d+)(?:[-\(][^)]+)?", version_str)
    if match:
        try:
            version_num = int(match.group(1))
            debug_print(f"Versión extraída de '{version_str}': v{version_num:02d}")
            return version_num
        except ValueError:
            debug_print(f"Error convirtiendo versión a número: {match.group(1)}")
            return 0
    debug_print(f"No se encontró versión en: {version_str}")
    return 0


def get_clip_versions_from_timeline():
    """
    Obtiene las versiones disponibles del clip seleccionado en el timeline usando la API de Hiero.
    Retorna: (current_version_number, highest_version_number, all_versions_list)
    """
    try:
        seq = hiero.ui.activeSequence()
        if not seq:
            debug_print("No hay secuencia activa")
            return None, None, []

        te = hiero.ui.getTimelineEditor(seq)
        selected_clips = te.selection()

        if not selected_clips:
            debug_print("No hay clips seleccionados")
            return None, None, []

        # Tomar el primer clip seleccionado
        clip = selected_clips[0]
        if isinstance(clip, hiero.core.EffectTrackItem):
            debug_print("El clip seleccionado es un efecto, ignorando")
            return None, None, []

        # Obtener el binItem del clip
        bin_item = clip.source().binItem()
        if not bin_item:
            debug_print("No se pudo obtener binItem del clip")
            return None, None, []

        # Obtener todas las versiones disponibles
        existing_versions = list(bin_item.items())
        debug_print(f"=== Versiones encontradas para el clip ===")
        debug_print(f"Total de versiones: {len(existing_versions)}")

        version_numbers = []
        for idx, version in enumerate(existing_versions):
            version_name = version.name()
            version_num = extract_version_number_from_string(version_name)
            version_numbers.append(version_num)
            debug_print(f"  [{idx}] {version_name} -> v{version_num:02d}")

        if not version_numbers:
            debug_print("No se encontraron versiones con números válidos")
            return None, None, []

        # Obtener versión actual (activa)
        current_version_item = bin_item.activeVersion()
        current_version_name = (
            current_version_item.name() if current_version_item else None
        )
        current_version_number = (
            extract_version_number_from_string(current_version_name)
            if current_version_name
            else None
        )

        # Encontrar versión más alta
        highest_version_number = max(version_numbers)

        debug_print(
            f"Versión actual: v{current_version_number:02d}"
            if current_version_number is not None
            else "Versión actual: No detectada"
        )
        debug_print(f"Versión más alta: v{highest_version_number:02d}")

        return (
            current_version_number,
            highest_version_number,
            sorted(version_numbers, reverse=True),
        )

    except Exception as e:
        debug_print(f"Error obteniendo versiones del timeline: {e}")
        import traceback

        debug_print(traceback.format_exc())
        return None, None, []


class PushVersionDialog(QDialog):
    """Diálogo personalizado para verificación de versión antes del push"""

    def __init__(
        self, base_name, current_version, highest_version, all_versions, parent=None
    ):
        super().__init__(parent)
        self.result_value = (
            None  # None = cancelado, True = continuar con versión actual
        )

        self.setWindowTitle("Version Check")
        self.setModal(True)
        self.setStyleSheet(Style.FORM)

        layout = QVBoxLayout(self)

        # Mensaje HTML
        message_label = QLabel()
        message_label.setTextFormat(Qt.RichText)

        # Formatear el nombre base con la versión resaltada
        base_version_highlighted = re.sub(
            r"(_)(v\d+)",
            r'\1<span style="color: %s;">\2</span>' % Color.WARNING_TEXT,
            base_name,
        )

        # Lista de versiones disponibles
        versions_list = ", ".join([f"v{v:02d}" for v in all_versions])

        message_label.setText(
            f"<div style='text-align: center;'>"
            f"<span style='color: {Color.WARNING_TEXT};'><b>¡Atención!</b></span><br><br>"
            f"La versión que intentas actualizar no es la más reciente:<br><br>"
            f"<span style='font-weight: bold;'>{base_version_highlighted}</span><br><br>"
            f"Versión actual en timeline: <span style='color: {Color.WARNING_TEXT};'>v{current_version:02d}</span><br>"
            f"Última versión disponible: <span style='color: {Color.OK_TEXT};'>v{highest_version:02d}</span><br>"
            f"Versiones disponibles: <span style='color: {Color.TEXT_DIM}; font-size: 0.9em;'>{versions_list}</span><br><br>"
            f"¿Deseas continuar con el push de la versión actual de todos modos?</div>"
        )
        layout.addWidget(message_label)

        # Botones. Los dos van en secundario a proposito: la opcion recomendada
        # es Cancelar, asi que ninguno lleva el violeta de accion.
        button_layout = QHBoxLayout()

        self.yes_button = QPushButton("Continuar con versión actual")
        self.no_button = QPushButton("Cancelar")
        self.yes_button.setStyleSheet(Style.BTN_SECONDARY)
        self.no_button.setStyleSheet(Style.BTN_SECONDARY)

        self.yes_button.clicked.connect(self.accept_continue)
        self.no_button.clicked.connect(self.reject)

        button_layout.addStretch()
        button_layout.addWidget(self.yes_button)
        button_layout.addWidget(self.no_button)
        layout.addLayout(button_layout)

        # Ningun boton responde a Enter: la recomendada es Cancelar pero no
        # se marca (Cancel nunca va en violeta), y un default invisible es un
        # cartel que miente. ESC cancela, el click decide.
        self.no_button.setAutoDefault(False)
        self.yes_button.setAutoDefault(False)

        # Fuente del pack al final del armado: recorre los hijos ya creados.
        apply_ui_font(self)

    def accept_continue(self):
        debug_print("Usuario eligió continuar con versión actual")
        self.result_value = True
        self.accept()

    def closeEvent(self, event):
        debug_print("Usuario cerró el diálogo con X o ESC, cancelando operación")
        self.result_value = None
        event.accept()

    def get_result(self):
        return self.result_value


def show_version_dialog(base_name, local_version, flow_version):
    """Muestra un diálogo preguntando si se desea continuar cuando la versión local es más antigua."""
    app = QApplication.instance()
    if app is None:
        app = QApplication([])

    # Cartel a medida con el estilo del pack (dos botones con texto propio)
    msgBox = styled_message_box(None, "Version Check", "")
    msgBox.setTextFormat(Qt.RichText)

    # Formatear el nombre base con la versión resaltada
    base_version_highlighted = re.sub(
        r"(_)(v\d+)",
        r'\1<span style="color: %s;">\2</span>' % Color.WARNING_TEXT,
        base_name,
    )

    msgBox.setText(
        f"<div style='text-align: center;'>"
        f"<span style='color: {Color.WARNING_TEXT};'><b>¡Atención!</b></span><br><br>"
        f"La versión que intentas actualizar no es la más reciente:<br><br>"
        f"<span style='font-weight: bold;'>{base_version_highlighted}</span><br><br>"
        f"Versión local: <span style='color: {Color.WARNING_TEXT};'>v{local_version}</span><br>"
        f"Última versión publicada: <span style='color: {Color.OK_TEXT};'>v{flow_version}</span><br><br>"
        f"¿Deseas continuar de todos modos?</div>"
    )

    msgBox.setStandardButtons(QMessageBox.Yes | QMessageBox.No)
    msgBox.setDefaultButton(QMessageBox.No)
    msgBox.button(QMessageBox.Yes).setText("Continuar de todos modos")
    msgBox.button(QMessageBox.No).setText("Cancelar")
    apply_ui_font(msgBox)  # de nuevo: los botones recien existen ahora

    response = msgBox.exec_()
    return response == QMessageBox.Yes


def show_flow_version_selection_dialog(base_name, versions):
    """Selector modal de versión destino para Shift+Click."""
    if not versions:
        return None

    app = QApplication.instance()
    if app is None:
        app = QApplication([])

    dialog = QDialog()
    dialog.setWindowTitle("Select Version")
    dialog.setStyleSheet(Style.FORM)
    layout = QVBoxLayout(dialog)

    title = QLabel(
        f"Elegí la versión destino para <b>{base_name}</b><br/>"
        f"<span style='color:{Color.TEXT_DIM}'>Shift+Click: la nota se enviará a esta versión.</span>"
    )
    title.setTextFormat(Qt.RichText)
    layout.addWidget(title)

    list_widget = QtWidgets.QListWidget(dialog)
    list_widget.setSelectionMode(QtWidgets.QAbstractItemView.SingleSelection)
    # Style.FORM no cubre QListWidget: caja y seleccion con los tokens del pack
    list_widget.setStyleSheet(
        "QListWidget { background-color: %s; color: %s; border: 1px solid %s;"
        " border-radius: %dpx; }"
        " QListWidget::item { padding: 2px 6px; }"
        " QListWidget::item:selected { background-color: %s; color: %s; }"
        % (
            Color.SURFACE,
            Color.TEXT,
            Color.BORDER,
            Metric.RADIUS_SMALL,
            Color.SURFACE_SELECTED,
            Color.TEXT_STRONG,
        )
        + Style.SCROLLBAR
    )
    for version in versions:
        version_number = version.get("version_number")
        if version_number is None:
            continue
        try:
            version_number = int(version_number)
        except Exception:
            continue

        version_label = version.get("version_label") or f"v{version_number:03d}"
        user_name = version.get("user_name") or "Desconocido"
        created_at = str(version.get("created_at") or "")
        created_short = created_at.replace("T", " ")[:16] if created_at else ""
        code = version.get("code") or ""

        line = f"{version_label}  |  {user_name}"
        if created_short:
            line += f"  |  {created_short}"
        if code:
            line += f"  |  {code}"

        item = QtWidgets.QListWidgetItem(line)
        item.setData(Qt.UserRole, version_number)
        list_widget.addItem(item)

    if list_widget.count() > 0:
        list_widget.setCurrentRow(0)
    layout.addWidget(list_widget)

    buttons_layout = QHBoxLayout()
    cancel_button = QPushButton("Cancelar", dialog)
    ok_button = QPushButton("OK", dialog)
    cancel_button.setStyleSheet(Style.BTN_SECONDARY)
    ok_button.setStyleSheet(Style.BTN_PRIMARY)
    cancel_button.clicked.connect(dialog.reject)
    ok_button.clicked.connect(dialog.accept)
    buttons_layout.addStretch()
    buttons_layout.addWidget(cancel_button)
    buttons_layout.addWidget(ok_button)
    layout.addLayout(buttons_layout)

    # Fuente del pack al final del armado: recorre los hijos ya creados.
    apply_ui_font(dialog)

    dialog.resize(760, 380)
    if dialog.exec_() != QDialog.Accepted:
        return None

    current_item = list_widget.currentItem()
    if not current_item:
        return None
    return current_item.data(Qt.UserRole)


def handle_results(info, sg_version_number, version_number):
    if sg_version_number > version_number:
        msg_manager.show_warning_message(info)


def show_push_warning_message(warning_text):
    """
    Avisos de un push que Flow acepto a medias. No es un error -el estado se
    aplico- pero el usuario tiene que enterarse de lo que no se escribio.
    """
    show_warning(None, "Push Status - Warning", warning_text)


def show_push_error_message(error_text):
    debug_print(f"Mostrando error de Push al usuario: {error_text}")
    show_error(
        None,
        "Push Status - Error",
        f"No se pudo completar el Push:\n\n{error_text}",
    )


def handle_task_only_confirmation(context, worker):
    context_lines = [
        f"Proyecto: {context.get('Proyecto buscado', 'No detectado')}",
        f"Shot: {context.get('Shot buscado', 'No detectado')}",
        f"Task: {context.get('Task buscada', 'No detectada')}",
        f"Version: {context.get('Version buscada', 'No detectada')}",
        f"Estado: {context.get('Estado solicitado', 'No detectado')}",
        f"Archivo: {context.get('Archivo', 'No disponible')}",
    ]
    message = (
        "No se encontro la Version, pero si se encontro el proyecto, "
        "el shot y la task.\n\n"
        + "\n".join(context_lines)
        + "\n\nNo se puede enviar mensaje ni adjuntar imagenes porque no existe Version.\n"
        "Queres cambiar igualmente el estado de la Task?"
    )
    # recommended=False: el default original era No, ningun boton empujado
    response = ask_question(
        None,
        "Push Status - Version Not Found",
        message,
        recommended=False,
    )
    if response:
        worker.continue_task_only()
    else:
        debug_print("Usuario cancelo Push task-only sin Version en Flow")


def handle_version_check_result(version_check_result, worker, update_callback):
    """Maneja el resultado de la verificación de versiones desde el Worker"""
    debug_print("Manejando resultado de verificación de versiones")

    if version_check_result["needs_confirmation"]:
        # Mostrar diálogo de confirmación en el hilo principal
        local_version = version_check_result["local_version"]
        flow_version = version_check_result["flow_version"]
        base_name = version_check_result["base_name"]

        debug_print(
            f"Mostrando diálogo de confirmación: v{local_version} vs v{flow_version}"
        )

        # Mostrar el diálogo y esperar respuesta del usuario
        if show_version_dialog(base_name, local_version, flow_version):
            # Usuario confirmó, continuar con la operación
            debug_print("Usuario confirmó, continuando con la operación")
            # Aquí podríamos crear un nuevo Worker o continuar el actual
            # Por simplicidad, vamos a crear un nuevo Worker sin verificación
            worker.continue_after_version_check()
        else:
            debug_print("Usuario canceló la operación")
            # Emitir señal de finalización con fallo
            worker.signals.task_finished.emit(False)
            worker.signals.debug_output.emit()


# Pasado este rato (el dialogo de la nota abierto), se vuelve a chequear antes de escribir.
CHECK_FRESH_SEC = 5.0
# Cuanto se espera al chequeo. El CLI tiene su propio tope (8 s), pero subprocess puede
# quedar esperando a un proceso hijo que se quedo con la salida abierta.
CHECK_LIMIT_SEC = 30
_NO_ANSWER = (
    "The check before the Push did not answer in %d seconds.\n\n"
    "The status was not pushed. Try again." % CHECK_LIMIT_SEC
)
# Mientras un hilo sin respuesta siga vivo, cada cuanto se junta la basura a mano.
_GC_MS = 5000
_CHECK_THREAD = "LGA_PushPreflight"
# Cuantos clips nombra el aviso de un Push frenado; el log los tiene todos.
_MAX_NAMES = 12

_TOO_LONG = (
    "Nuke Studio was busy for too long with a dialog, a menu or a timeline change.\n\n"
    "The status was not pushed. Try again."
)


class PushCheck:
    """Con que contexto y que sesion se valido un Push. Lo comparten sus Workers.

    strict: si no se puede repetir el chequeo tampoco se escribe. Es lo de Shift+Click
    y Submission Note, que siempre chequearon de nuevo despues de leer del servidor.
    """

    def __init__(self, mode, states, names=(), strict=False):
        self.mode = mode
        self.states = states  # {app: estado del preflight, con checked_at}
        self.names = list(dict.fromkeys(names))  # los clips del Push, en orden
        self.sent = set()  # los que ya pasaron a escribirse
        self.strict = strict
        self.reason = ""
        self.noticed = False
        self.failed_at = None  # el ultimo intento sin respuesta, y su error
        self.failure = ""
        self.lock = threading.Lock()

    def blocker(self, name=""):
        """Por que ya no se puede escribir ese clip, o "". Corre en el Worker, justo antes."""
        with self.lock:
            if not self.reason:
                self.reason = self._look()
            if self.reason:
                self.sent.discard(name)  # un reintento que no llego a salir
            else:
                self.sent.add(name)
            return self.reason

    def clips_text(self):
        """Que clips salieron y cuales no. Una vez frenado ya no cambia."""
        with self.lock:
            sent = [name for name in self.names if name in self.sent]
            rest = [name for name in self.names if name not in self.sent]
        debug_print(f"Push frenado. Enviados: {sent}. Sin enviar: {rest}")

        def listed(title, names):
            if not names:
                return ""
            more = len(names) - _MAX_NAMES
            lines = names[:_MAX_NAMES] + (["and %d more" % more] if more > 0 else [])
            return "\n\n%s\n%s" % (title, "\n".join("- " + line for line in lines))

        return listed("Already sent:", sent) + listed("Not pushed, they keep their color:", rest)

    def block(self, reason):
        """Frena tambien a los clips que faltan. Devuelve el motivo que vale."""
        with self.lock:
            self.reason = self.reason or reason
            return self.reason

    def first_notice(self):
        """True una sola vez: varios clips frenados dan un solo cartel."""
        with self.lock:
            first, self.noticed = not self.noticed, True
            return first

    def _look(self):
        if get_context_mode() != self.mode:
            return "The Studio/Client context changed during the Push."
        if not is_shotsync_backend():
            return ""
        if time.monotonic() - self.states["shotsync"]["checked_at"] < CHECK_FRESH_SEC:
            return ""
        if self.failed_at is not None and time.monotonic() - self.failed_at < CHECK_FRESH_SEC:
            return self.failure if self.strict else ""
        is_valid, error_text, state = validate_push_preflight()
        if state.get("session_error"):
            # No se pudo preguntar. Se recuerda, o cada clip esperaria hasta 8 s.
            debug_print(f"Push: no se pudo repetir el chequeo: {state['session_error']}")
            self.failed_at, self.failure = time.monotonic(), error_text or state["session_error"]
            # En el Push comun decide la escritura, que usa la misma sesion.
            return self.failure if self.strict else ""
        if not is_valid:
            return error_text
        if state.get("session_email") != self.states["shotsync"].get("session_email"):
            return "The ShotSync session changed during the Push."
        self.states["shotsync"] = dict(state, checked_at=time.monotonic())
        return ""


def _run_preflights(targets):
    """({app: estado}, None), o ({}, (app, error)). No usa hiero ni Qt: corre en su hilo."""
    states = {}
    for target in targets:
        if target.backend in states:
            continue
        with project_scope(target):
            is_valid, error_text, state = validate_push_preflight()
        if not is_valid:
            return {}, (state["backend"], error_text)
        states[target.backend] = dict(state, checked_at=time.monotonic())
    return states, None


def _check_in_thread(targets, checked):
    """El hilo del chequeo. Recibe solo esto: los clips no salen del hilo principal."""
    try:
        result = _run_preflights(targets)
    except Exception as exc:
        debug_print(f"Preflight Push: excepcion: {exc}")
        result = {}, (targets[0].backend, str(exc))
    try:
        checked.emit(result)
    except RuntimeError:
        pass  # Nuke Studio se esta cerrando


# Cada cuanto se vuelve a mirar si Nuke Studio esta libre.
_RETRY_MS = 50
# Lo que recibe el callback de _when_free().
FREE = "free"
TOO_LONG = "too_long"
CLOSING = "closing"


def _nuke_is_busy():
    """True si no es momento de tocar el proyecto ni de mostrar un cartel.

    Un timer tambien corre con un cartel abierto (por ejemplo el de guardar, al
    cerrar Nuke), con un menu abierto o mientras se arrastra un clip.
    """
    app = QtWidgets.QApplication
    return bool(
        in_progress()
        or window_frozen()
        or app.activeModalWidget() is not None
        or app.activePopupWidget() is not None
        or app.mouseButtons()
    )


class CloseWatch:
    """Mira si se esta cerrando un proyecto (`closing`) o Nuke Studio (`quitting`).

    Entre el cartel de guardar y el cierre pueden correr timers. aboutToQuit no
    sirve: llega cuando los proyectos ya se cerraron.
    """

    def __init__(self):
        self.closing = self.quitting = self._on = False

    def start(self):
        if not self._on:
            self._on = True
            self._listen(hiero.core.events.registerInterest)
        return self

    def stop(self):
        if self._on:
            self._on = False
            self._listen(hiero.core.events.unregisterInterest)

    def _listen(self, change):
        change("kBeforeProjectClose", self._project_closing)
        change("kAfterProjectClose", self._project_closed)
        change("kShutdown", self._shutdown)

    def _project_closing(self, _event):
        self.closing = True

    def _project_closed(self, _event):
        self.closing = False

    def _shutdown(self, _event):
        self.quitting = True


def _host_gone():
    try:
        return not hiero.ui.mainWindow().isVisible()
    except Exception:
        return True


def _when_free(callback, watch=None, limit=MAX_WAIT_S):
    """Llama una sola vez a callback(FREE | TOO_LONG | CLOSING), siempre en otro evento.

    FREE: Nuke Studio esta libre. TOO_LONG: pasaron `limit` segundos y sigue
    ocupado (None espera sin tope). CLOSING: el programa se cierra, no hay que
    tocar ni mostrar nada. watch: un CloseWatch ya escuchando; el cierre de un
    proyecto cuenta como ocupado.
    """
    end = None if limit is None else time.monotonic() + limit

    def look():
        if (watch is not None and watch.quitting) or _host_gone():
            callback(CLOSING)
        elif not (_nuke_is_busy() or (watch is not None and watch.closing)):
            callback(FREE)
        elif end is not None and time.monotonic() >= end:
            if watch is not None:
                watch.closing = False  # un cierre que la persona cancelo no avisa
            callback(TOO_LONG)
        else:
            QtCore.QTimer.singleShot(_RETRY_MS, look)

    QtCore.QTimer.singleShot(0, look)


def _warn_when_free(watch, text):
    """El cartel, cuando se pueda mostrar. Es lo ultimo: deja de escuchar los cierres."""

    def warn(outcome):
        watch.stop()
        if outcome == FREE:
            show_warning(None, "Push", text)

    _when_free(warn, watch, limit=None)


def _run_when_free(watch, action, gave_up=None, closing=None):
    """Corre action() con Nuke Studio libre. Si no se libera, gave_up() y un aviso."""

    def go(outcome):
        if outcome == FREE:
            action()
        elif outcome == CLOSING:
            debug_print("Push cancelado: Nuke Studio se esta cerrando")
            if closing:
                closing()
        else:
            debug_print("Push cancelado: Nuke Studio estuvo ocupado demasiado tiempo")
            if gave_up:
                gave_up()
            _warn_when_free(watch, _TOO_LONG)

    _when_free(go, watch)


def _open_when_free(watch, show, data):
    """Sigue con lo que trajo un worker de lectura: show(data) abre dialogos."""

    def go():
        try:
            show(data)
        finally:
            watch.stop()

    _run_when_free(watch, go, closing=watch.stop)


# El PushPreflight en curso: nadie mas lo sostiene hasta que contesta el hilo.
_preflight = None


class PushPreflight(QObject):
    """Corre el chequeo previo en un hilo y sigue el Push en el hilo principal.

    Hilo propio y no el pool: al cerrar Nuke Studio no se espera al CLI, y un Push
    de muchos clips, que llena el pool, no demora el chequeo del siguiente.

    on_wait(True/False): empieza y termina la espera. resume(estados, error): sigue
    el Push. on_end(): termino, salga como salga, salvo que se cierre Nuke Studio.
    Si no contesta en CHECK_LIMIT_SEC se deja de esperar y lo que llegue se descarta.
    """

    checked = Signal(object)

    def __init__(self, targets, on_wait, resume, on_end):
        super(PushPreflight, self).__init__()
        self.targets, self.on_wait, self.resume, self.on_end = targets, on_wait, resume, on_end
        self.watch = CloseWatch()
        self.thread = None
        self.checked.connect(self._on_checked, Qt.QueuedConnection)

    def start(self):
        global _preflight
        self.thread = threading.Thread(
            target=_check_in_thread,
            args=(self.targets, self.checked),
            name=_CHECK_THREAD,
            daemon=True,
        )
        # Python junta basura en el hilo que justo pide memoria: si es este, destruye
        # ahi objetos de la interfaz, y eso puede cerrar Nuke Studio.
        self.thread.paused_gc = gc.isenabled()
        gc.disable()
        try:
            self.on_wait(True)
            self.watch.start()
            self.thread.start()
            _preflight = self
        except Exception:
            self._resume_gc()
            on_wait, self.on_wait, self.resume, self.on_end = self.on_wait, None, None, None
            self.watch.stop()
            on_wait(False)
            raise
        QtCore.QTimer.singleShot(CHECK_LIMIT_SEC * 1000, lambda: self._limit())

    def _take(self):
        """(on_wait, resume, on_end), y los suelta: no quedan colgados de este objeto."""
        taken = self.on_wait, self.resume, self.on_end
        self.on_wait = self.resume = self.on_end = None
        return taken

    @Slot(object)
    def _on_checked(self, result):
        global _preflight
        _preflight = None
        self.thread.join()  # ya aviso: solo le falta morir
        self._resume_gc()
        if self.resume is None:
            debug_print("Push: el chequeo contesto tarde, se descarta")
            return
        on_wait, resume, on_end = self._take()

        def let_go():
            self.watch.stop()
            on_wait(False)

        def go():
            try:
                on_wait(False)
                resume(*result)
            except Exception as exc:
                import traceback

                debug_print(traceback.format_exc())
                show_error(None, "Push Status - Error", f"The Push could not continue:\n\n{exc}")
            finally:
                quitting = self.watch.quitting
                self.watch.stop()
                if not quitting:
                    on_end()

        _run_when_free(
            self.watch, go, lambda: self._cancel(on_wait, on_end), closing=let_go
        )

    def _cancel(self, on_wait, on_end):
        """El boton vuelve ya. on_end() toca el proyecto: recien con Nuke Studio libre."""
        on_wait(False)
        _when_free(
            lambda outcome: on_end() if outcome == FREE else None, self.watch, limit=None
        )

    def _limit(self):
        if self.resume is None or not self.thread.is_alive():
            return  # ya contesto
        debug_print(f"Push cancelado: el chequeo no contesto en {CHECK_LIMIT_SEC} s")
        on_wait, _resume, on_end = self._take()
        self.watch.closing = False  # un cierre que la persona cancelo no avisa
        self._cancel(on_wait, on_end)
        _warn_when_free(self.watch, _NO_ANSWER)
        self._collect_while_checking()

    def _collect_while_checking(self):
        """El recolector sigue en pausa mientras el hilo viva: la basura se junta desde aca."""
        if self.thread.is_alive():
            gc.collect(1)
            # La lambda sostiene este objeto aunque otro Push ya haya recargado el modulo.
            QtCore.QTimer.singleShot(_GC_MS, lambda: self._collect_while_checking())
        else:
            self._resume_gc()

    def _resume_gc(self):
        """El recolector vuelve, salvo que quede otro hilo de Push vivo: ahi lo devuelve ese."""
        if not self.thread.paused_gc:
            return
        self.thread.paused_gc = False
        others = [
            thread for thread in threading.enumerate()
            if thread.name == _CHECK_THREAD and thread is not self.thread
        ]
        for thread in others:
            thread.paused_gc = True
        if not others:
            gc.enable()


def _show_preflight_error(backend, error_text):
    debug_print(f"Preflight Push falló:\n{error_text}")
    show_warning(None, "%s Not Configured" % get_backend_label(backend), error_text)


def _validated_push_preflight():
    """Estado del preflight de Push, o None si falta algo (ya avisado)."""
    is_valid, error_text, state = validate_push_preflight()
    if is_valid:
        return state
    _show_preflight_error(state["backend"], error_text)
    return None


def Push_Task_Status(button_name, base_name, update_callback=None,
                     original_file_name=None, file_path=None, **options):
    """Pushea un clip con la app que tiene su proyecto. Opciones: ver _push_task_status().

    Si no se sabe de que app es el proyecto, avisa y no escribe nada.
    """
    target = resolve_clip_backend(file_path, base_name)
    if not target.certain:
        show_warning(None, "Push", not_written_message(target))
        return False
    with project_scope(target):
        return _push_task_status(
            button_name, base_name, update_callback, original_file_name,
            file_path, **options
        )


def _push_task_status(
    button_name,
    base_name,
    update_callback=None,
    original_file_name=None,
    file_path=None,
    target_version_number=None,
    submission_prefill=None,
    submission_only=False,
    submission_expected=None,
    preflight_state=None,
    push_check=None,
    clip_versions=None,
):
    """
    submission_expected: {"fields", "task_status", "version_id"} con lo que
    se leyo al abrir (de pipesync.db o de Flow); el conector lo compara contra
    Flow antes de escribir.
    submission_prefill: dict con los campos de submission que ya tiene la
    Version en Flow (puede venir vacio). Si no es None, el dialogo pide la
    Submission Note del slate de entrega (Ctrl+Alt+Click en Rev Dir) y el
    push la escribe en la Version en vez de crear una Note.
    submission_only: con submission_prefill, guarda solo la nota y no toca el
    estado de la Task ni de la Version (shot ya en la cola de entrega).
    preflight_state: estado ya validado por push_from_selected_clips() para no
    repetir validate_push_preflight() por cada clip en push multiple.
    push_check: PushCheck que el Worker mira justo antes de escribir.
    clip_versions: get_clip_versions_from_timeline() leido al hacer click. Sin
    esto se lee ahora, y la seleccion puede ser otra.
    """
    global msg_manager
    debug_print(
        f"Push solicitado: estado='{button_name}', shot='{base_name}'"
    )

    state = preflight_state if preflight_state is not None else _validated_push_preflight()
    if state is None:
        return False

    if not (isinstance(state, dict) and state.get("backend") == "shotsync"):
        # Verificar que tengamos las credenciales disponibles
        sg_url, sg_login, sg_password = get_flow_credentials()

        if not sg_url or not sg_login or not sg_password:
            debug_print(
                "No se pudieron obtener las credenciales de Flow desde la configuración encriptada."
            )
            return False  # Retornar False si faltan credenciales

    # PRIMERO: Verificar versiones del timeline ANTES de abrir el diálogo de notas
    sg_status = status_translation.get(button_name, None)
    if (
        is_note_capable(sg_status)
        and target_version_number is None
    ):
        debug_print("=== Verificando versiones del timeline antes del push ===")

        # Obtener versiones del clip seleccionado
        current_version, highest_version, all_versions = (
            clip_versions or get_clip_versions_from_timeline()
        )

        if current_version is not None and highest_version is not None:
            debug_print(
                f"Versión actual detectada: v{current_version:02d}, Versión más alta: v{highest_version:02d}"
            )

            # Si la versión actual no es la más alta, mostrar diálogo de advertencia
            if current_version < highest_version:
                debug_print(
                    f"⚠️  ADVERTENCIA: La versión actual (v{current_version:02d}) no es la más alta (v{highest_version:02d})"
                )

                # Construir base_name con versión para el diálogo
                version_base_name = base_name
                if not any(
                    part.startswith("v") and part[1:].isdigit()
                    for part in base_name.split("_")
                ):
                    version_base_name = f"{base_name}_v{current_version:02d}"

                # Mostrar diálogo personalizado
                app = QApplication.instance()
                if app is None:
                    app = QApplication([])

                dialog = PushVersionDialog(
                    version_base_name, current_version, highest_version, all_versions
                )
                dialog.exec_()
                result = dialog.get_result()

                if result is None:
                    # Usuario cerró el diálogo sin confirmar
                    debug_print(
                        "Usuario canceló la operación cerrando el diálogo de versión"
                    )
                    debug_resumen_print("=" * 70)
                    debug_resumen_print("RESUMEN DEL PUSH")
                    debug_resumen_print("=" * 70)
                    debug_resumen_print(f"Shot: {base_name}")
                    debug_resumen_print(f"Estado: {button_name}")
                    debug_resumen_print("⚠️  RESULTADO: OPERACIÓN CANCELADA")
                    debug_resumen_print("")
                    debug_resumen_print(
                        "El usuario canceló porque la versión actual no es la más reciente."
                    )
                    debug_resumen_print(
                        f"Versión actual en timeline: v{current_version:02d}"
                    )
                    debug_resumen_print(
                        f"Última versión disponible: v{highest_version:02d}"
                    )
                    debug_resumen_print("")
                    debug_resumen_print("Ningún cambio se aplicó en Flow.")
                    debug_resumen_print("=" * 70)
                    print_debug_messages()
                    print_resumen()
                    return False
                elif not result:
                    # Usuario canceló explícitamente
                    debug_print("Usuario canceló la operación")
                    debug_resumen_print("=" * 70)
                    debug_resumen_print("RESUMEN DEL PUSH")
                    debug_resumen_print("=" * 70)
                    debug_resumen_print(f"Shot: {base_name}")
                    debug_resumen_print(f"Estado: {button_name}")
                    debug_resumen_print("⚠️  RESULTADO: OPERACIÓN CANCELADA")
                    debug_resumen_print("")
                    debug_resumen_print(
                        "El usuario canceló porque la versión actual no es la más reciente."
                    )
                    debug_resumen_print("=" * 70)
                    print_debug_messages()
                    print_resumen()
                    return False
                else:
                    debug_print("Usuario confirmó continuar con la versión actual")
            else:
                debug_print(
                    f"✓ Versión actual (v{current_version:02d}) es la más alta, continuando sin advertencia"
                )
        else:
            debug_print(
                "No se pudieron obtener versiones del timeline, continuando sin verificación"
            )

    # SEGUNDO: Solicitar el mensaje al usuario para ciertos estados
    message = None
    review_images = []
    extra_images = []
    should_delete_images = False
    submission = None
    if is_note_capable(sg_status):
        app = QApplication.instance()
        if app is None:
            app = QApplication([])

        input_dialog = InputDialog(
            base_name,
            original_file_name,
            file_path=file_path,
            submission=submission_prefill,
            version_number=target_version_number,
        )
        message = input_dialog.get_text()
        if message is None:
            # Operación cancelada por el usuario al cerrar el diálogo de comentarios
            debug_print("Usuario canceló la operación cerrando el diálogo")
            # Generar resumen de cancelación
            debug_resumen_print("=" * 70)
            debug_resumen_print("RESUMEN DEL PUSH")
            debug_resumen_print("=" * 70)
            debug_resumen_print(f"Shot: {base_name}")
            debug_resumen_print(f"Estado: {button_name}")
            debug_resumen_print("⚠️  RESULTADO: OPERACIÓN CANCELADA")
            debug_resumen_print("")
            debug_resumen_print("El usuario cerró el diálogo sin confirmar.")
            debug_resumen_print("Ningún cambio se aplicó en Flow.")
            debug_resumen_print(
                "Todo permanece como estaba antes de ejecutar el script."
            )
            debug_resumen_print("")
            images_found = len(input_dialog.get_review_images()) + len(
                input_dialog.get_dropped_images()
            )
            debug_resumen_print("IMÁGENES:")
            debug_resumen_print(f"   Total encontradas: {images_found}")
            debug_resumen_print("   No se enviaron (operación cancelada)")
            debug_resumen_print("=" * 70)
            print_debug_messages()  # Imprimir logs si el usuario cancela
            print_resumen()  # Imprimir resumen de cancelación
            return False

        # Obtener información adicional del diálogo
        review_images = input_dialog.get_review_images()
        extra_images = input_dialog.get_dropped_images()
        should_delete_images = bool(input_dialog.should_delete_images())
        submission = input_dialog.get_submission()
        if submission is not None:
            debug_print(
                f"Submission: for='{submission.get(FIELD_SUBMITTING_FOR)}' "
                f"color='{submission.get(FIELD_MEDIA_COLOR)}'"
            )
        print_debug_messages()  # Imprimir logs después de obtener la información del diálogo

    # No hacer verificación de versiones aquí - se hace en el Worker
    # Esto evita congelar la UI mientras se consulta Flow

    # Una vez que el usuario ha confirmado (o no hay problema de versiones), proceder con las actualizaciones
    if is_note_capable(sg_status):
        worker = Worker(
            button_name,
            base_name,
            message,
            review_images,
            should_delete_images,
            original_file_name,
            file_path=file_path,
            target_version_number=target_version_number,
            extra_images=extra_images,
            submission=submission,
            submission_only=submission_only,
            submission_expected=submission_expected,
            push_check=push_check,
        )
        # Conectar señales
        worker.signals.result_ready.connect(handle_results)
        worker.signals.error.connect(show_push_error_message)
        worker.signals.warning.connect(show_push_warning_message)
        worker.signals.debug_output.connect(lambda: print_debug_messages())
        worker.signals.resumen_output.connect(lambda: print_resumen())
        worker.signals.version_check_result.connect(
            lambda result: handle_version_check_result(result, worker, update_callback)
        )
        worker.signals.task_only_confirmation.connect(
            lambda context: handle_task_only_confirmation(context, worker)
        )
        if update_callback:
            worker.signals.task_finished.connect(update_callback)
        QThreadPool.globalInstance().start(worker)
    else:
        worker = Worker(
            button_name,
            base_name,
            None,
            [],
            False,
            original_file_name,
            file_path=file_path,
            target_version_number=target_version_number,
            push_check=push_check,
        )
        worker.signals.result_ready.connect(handle_results)
        worker.signals.error.connect(show_push_error_message)
        worker.signals.warning.connect(show_push_warning_message)
        worker.signals.debug_output.connect(lambda: print_debug_messages())
        worker.signals.resumen_output.connect(lambda: print_resumen())
        worker.signals.version_check_result.connect(
            lambda result: handle_version_check_result(result, worker, update_callback)
        )
        worker.signals.task_only_confirmation.connect(
            lambda context: handle_task_only_confirmation(context, worker)
        )
        if update_callback:
            worker.signals.task_finished.connect(update_callback)
        QThreadPool.globalInstance().start(worker)

    return True  # Retornar True indicando que la operación fue iniciada


def print_debug_messages():
    if DEBUG and DEBUG_CONSOLE and debug_messages:
        print("\n".join(debug_messages))
    debug_messages.clear()  # Limpiar mensajes después de imprimir


def print_resumen():
    """Imprime el resumen del push"""
    if DEBUG_RESUMEN and resumen_messages:
        print("\n".join(resumen_messages))
        resumen_messages.clear()  # Limpiar mensajes después de imprimir


def _describe_clip_for_log(clip):
    """Devuelve una descripción compacta del clip para debug."""
    try:
        clip_name = clip.name() if hasattr(clip, "name") else "<sin nombre>"
        track_name = (
            clip.parentTrack().name()
            if hasattr(clip, "parentTrack") and clip.parentTrack()
            else "<sin track>"
        )
        timeline_in = clip.timelineIn() if hasattr(clip, "timelineIn") else "?"
        timeline_out = clip.timelineOut() if hasattr(clip, "timelineOut") else "?"

        file_path = ""
        try:
            media_source = clip.source().mediaSource() if clip.source() else None
            fileinfos = media_source.fileinfos() if media_source else []
            if fileinfos:
                file_path = fileinfos[0].filename()
        except Exception:
            file_path = ""

        file_name = os.path.basename(file_path) if file_path else "<sin fileinfo>"
        return (
            f"clip='{clip_name}' track='{track_name}' "
            f"range=[{timeline_in}-{timeline_out}] file='{file_name}'"
        )
    except Exception as e:
        return f"<error describiendo clip: {e}>"


def push_from_selected_clips(
    button_name,
    per_clip_callback=None,
    flow_target_version_mode=False,
    submission_mode=False,
    on_wait=None,
    on_end=None,
):
    """
    Función principal que usa el método centralizado para obtener clips.
    Resuelve la task activa en el playhead mediante el selector compartido antes de
    recopilar clips, de modo que solo se procesan clips del track de la task elegida.
    Si hay mismatch filename/track, avisa y excluye las opciones incorrectas del selector.

    Args:
        button_name: Nombre del botón de estado (ej: "Corrections", "Rev Dir", etc.)
        per_clip_callback: Función opcional que se ejecuta después de cada push exitoso.
                          Recibe (guid del clip, base_name, exr_name).
                          Se ejecuta SOLO cuando el push es exitoso (no se cancela).
        flow_target_version_mode: Si True, activa el flujo Shift+Click para elegir
                          versión destino en Flow (solo permitido con 1 clip).
        submission_mode: Si True, flujo Ctrl+Alt+Click de Rev Dir: pide la
                          Submission Note del slate y la guarda en la Version
                          exacta del clip, sin crear Note (solo 1 clip).

        on_wait: Función opcional que recibe True cuando empieza a esperar el chequeo
                          previo y False cuando termina (el botón del panel).
        on_end: Función opcional que se llama cuando el Push terminó en el hilo principal,
                          salga como salga. No se llama si devolvió False, ni si Nuke
                          Studio se cierra en el medio.

    Todo lo que sale de Hiero se lee acá, en el click. El chequeo previo va en otro
    hilo y el Push sigue en _push_checked_clips().

    Returns:
        bool: True si se inició la operación exitosamente, False si se canceló o hubo error
    """
    debug_print(f"push_from_selected_clips iniciado: estado='{button_name}'")
    debug_print(f"[Handles] inicio Push: {_handles_log_text()}")

    context_mode = get_context_mode()

    # Imports locales (lazy) para evitar problemas de inicialización Qt al cargar el módulo.
    from LGA_NKS_Shared.LGA_NKS_TaskSelectionDialog import (
        resolve_task_with_mismatch_check,
        track_for_task,
    )

    # Resolver la task a usar mediante el selector compartido (con chequeo de mismatch).
    # Esto muestra el diálogo de mismatch si hay clips con filename/track inconsistentes,
    # y luego pide elegir task si hay más de una válida en el playhead.
    seq = hiero.ui.activeSequence()
    if not seq:
        debug_print("Push cancelado: no hay secuencia activa")
        return False

    def _extract_task_normalized(base_name):
        """Wrapper local: extrae task del filename y aplica aliases (compo→comp)."""
        raw = extract_task_name(base_name)
        return normalize_task_name(raw) if raw else raw

    resolved_task = resolve_task_with_mismatch_check(
        seq, _extract_task_normalized, clean_base_name,
        title="Push — Seleccionar task"
    )
    if resolved_task is None:
        debug_print("Push cancelado: no se seleccionó ninguna task")
        return False

    task_track = track_for_task(resolved_task)
    debug_print(f"Task resuelta para push: '{resolved_task}' → track '{task_track}'")

    # Regla de prioridad (v4.22): manda el PLAYHEAD.
    # - 0 o 1 clip seleccionado en el track de la task: se usa el clip del
    #   playhead, aunque el seleccionado sea otro. Hiero autoselecciona el clip
    #   bajo el playhead, asi que "uno seleccionado" no prueba una eleccion.
    # - 2 o mas: se usan esos clips SOLO si uno de ellos esta bajo el
    #   playhead. Si ninguno lo esta, se avisa y no se pushea nada.
    explicitly_selected_clips = get_selected_clips()
    debug_print(f"Selección detectada: {len(explicitly_selected_clips)} clip(s)")
    for idx, clip in enumerate(explicitly_selected_clips, start=1):
        debug_print(f"  [selección {idx}] {_describe_clip_for_log(clip)}")

    selected_in_track = []
    for clip in explicitly_selected_clips:
        clip_track_name = clip.parentTrack().name() if clip.parentTrack() else ""
        if clip_track_name.upper() == task_track.upper():
            selected_in_track.append(clip)
        else:
            debug_print(
                f"Clip seleccionado fuera del track task (track '{clip_track_name}' ≠ '{task_track}'): {_describe_clip_for_log(clip)}"
            )

    all_clips = []
    if len(selected_in_track) >= 2:
        if not any(is_clip_at_playhead(c) for c in selected_in_track):
            debug_print(
                f"Push cancelado: {len(selected_in_track)} clips seleccionados en '{task_track}' y ninguno bajo el playhead"
            )
            show_warning(
                None,
                "Push Status - Selection",
                f"{len(selected_in_track)} clips are selected, but none of them is "
                "under the playhead.\n\n"
                "Move the playhead onto one of the selected clips, or select a "
                "single clip, and push again.",
            )
            return False
        debug_print(
            f"Selección múltiple con un clip bajo el playhead: se usan los {len(selected_in_track)} clips seleccionados"
        )
        all_clips.extend(selected_in_track)
    else:
        playhead_clip = find_clip_at_playhead_in_track(seq, track_name=task_track)
        debug_print(
            f"0/1 clip seleccionado en '{task_track}': se usa el playhead -> "
            f"{_describe_clip_for_log(playhead_clip) if playhead_clip else 'nada'}"
        )
        if playhead_clip:
            all_clips.append(playhead_clip)

    # Deduplicar por id (por si algún clip aparece en múltiples llamadas)
    seen_ids = set()
    clips = []
    for c in all_clips:
        if id(c) not in seen_ids:
            seen_ids.add(id(c))
            clips.append(c)
        else:
            debug_print(f"Clip duplicado descartado: {_describe_clip_for_log(c)}")

    debug_print(f"Clips candidatos luego de deduplicar: {len(clips)}")
    for idx, clip in enumerate(clips, start=1):
        debug_print(f"  [candidato {idx}] {_describe_clip_for_log(clip)}")

    if not clips:
        show_warning(
            None,
            "Push Status - Error",
            "No se pudo obtener ningún clip. Verifique que haya un clip en los tracks de task bajo el playhead o que haya seleccionado clips válidos.",
        )
        return False

    # Patrones válidos de task: nombres de TASK_EXR_TRACKS + alias _cmp_ + aliases de naming
    task_name_patterns = [t.strip("_") for t in TASK_EXR_TRACKS] + ["cmp"] + list(TASK_NAME_ALIASES.keys())

    # Filtrar clips que corresponden a algún task track registrado
    valid_clips = []
    for clip in clips:
        if isinstance(clip, hiero.core.EffectTrackItem):
            debug_print(f"Clip es un efecto, se omite: {_describe_clip_for_log(clip)}")
            continue

        if not clip.source().mediaSource().isMediaPresent():
            debug_print(
                f"Clip no tiene media presente, se omite: {_describe_clip_for_log(clip)}"
            )
            continue

        fileinfos = clip.source().mediaSource().fileinfos()
        if not fileinfos:
            debug_print(f"Clip no tiene fileinfos, se omite: {_describe_clip_for_log(clip)}")
            continue

        file_path = fileinfos[0].filename()
        exr_name = os.path.basename(file_path)

        # Filtrar solo clips cuyo filename corresponde a un task track registrado.
        # Excepción: un clip que vive en un track _cg_ pasa siempre, porque ahi el
        # filename lleva la DISCIPLINA (layout, lighting, ...) y no un token de
        # task conocido. SOLO el track CG: en los demas tracks el filtro por
        # filename se conserva igual que siempre (comportamiento studio intacto).
        _parent_track = clip.parentTrack()
        _on_cg_track = bool(
            _parent_track and _parent_track.name().upper() == TRACK_cg_EXR.upper()
        )
        if not _on_cg_track and not any(
            f"_{p}_" in exr_name.lower() for p in task_name_patterns
        ):
            debug_print(
                f"Clip no corresponde a ningún task track, se omite: {_describe_clip_for_log(clip)}"
            )
            continue

        valid_clips.append((clip, file_path, exr_name))
        debug_print(
            f"Clip válido para push: {_describe_clip_for_log(clip)} task_patterns={task_name_patterns}"
        )

    if not valid_clips:
        task_names_str = ", ".join(f"_{n}_" for n in task_name_patterns if n != "cmp")
        show_warning(
            None,
            "Push Status - Error",
            f"No se encontraron clips válidos de task tracks ({task_names_str}).",
        )
        return False

    targets = [
        resolve_clip_backend(file_path, clean_base_name(exr_name.replace(".%", "_%")))
        for _clip, file_path, exr_name in valid_clips
    ]
    for target in targets:
        if not target.certain:
            debug_print(f"Push cancelado: {target.reason}")
            # Sin "Nothing was changed": despues Clear Tag borra los tags.
            show_warning(None, "Push", f"{target.reason}\n\nThe status was not pushed.")
            return False

    debug_print(f"Task resuelta '{resolved_task}': clips finales a procesar: {len(valid_clips)}")
    for idx, (clip, _fp, _en) in enumerate(valid_clips, start=1):
        debug_print(f"  [final {idx}] {_describe_clip_for_log(clip)}")

    # De aca en adelante no se guarda ningun clip: en la espera se puede borrar.
    checked_clips = [(clip.guid(), file_path, exr_name) for clip, file_path, exr_name in valid_clips]

    clip_versions = None
    if len(valid_clips) == 1 and is_note_capable(status_translation.get(button_name)):
        clip_versions = get_clip_versions_from_timeline()

    def resume(preflight_by_app, error):
        if get_context_mode() != context_mode or any(t.mode != context_mode for t in targets):
            debug_print("Push cancelado: cambio el contexto durante el chequeo")
            show_warning(
                None,
                "Push",
                "The Studio/Client context changed during the Push.\n\n"
                "The status was not pushed.",
            )
            return
        if error:
            _show_preflight_error(*error)
            return
        started = _push_checked_clips(
            button_name,
            checked_clips,
            targets,
            preflight_by_app,
            PushCheck(
                context_mode,
                preflight_by_app,
                names=[clean_base_name(name.replace(".%", "_%")) for _, _, name in checked_clips],
                strict=submission_mode or flow_target_version_mode,
            ),
            clip_versions,
            per_clip_callback,
            flow_target_version_mode,
            submission_mode,
        )
        if not started:
            debug_print("Push cancelado o fallido")

    PushPreflight(
        targets, on_wait or (lambda _waiting: None), resume, on_end or (lambda: None)
    ).start()
    return True


def _push_checked_clips(
    button_name,
    valid_clips,
    targets,
    preflight_by_app,
    push_check,
    clip_versions,
    per_clip_callback,
    flow_target_version_mode,
    submission_mode,
):
    """El Push de los clips ya leídos y validados: diálogos y Workers. No lee el timeline.

    valid_clips: [(guid del clip, ruta, nombre del archivo)].
    """
    # Determinar si el estado requiere comentario.
    sg_status = status_translation.get(button_name, None)
    needs_message = is_note_capable(sg_status)

    def create_clip_callback(clip_guid, current_base_name, current_exr_name):
        """Crea un callback que ejecuta per_clip_callback si existe."""
        def callback_wrapper(success):
            if success and per_clip_callback:
                try:
                    per_clip_callback(clip_guid, current_base_name, current_exr_name)
                except Exception as e:
                    debug_print(f"Error ejecutando per_clip_callback: {e}")
                    show_error(
                        None,
                        "Push Status - Local Update Error",
                        f"El Push termino, pero fallo la actualizacion local:\n\n{e}",
                    )
        return callback_wrapper

    # Ctrl+Alt+Click en Rev Dir: Submission Note del slate de entrega (1 clip).
    # Primero se leen en background los valores que ya tenga la Version, para
    # que el dialogo los muestre y el supervisor corrija en vez de reescribir.
    if submission_mode:
        if not needs_message or len(valid_clips) != 1:
            show_warning(
                None,
                "Submission Note - Invalid selection",
                "The submission note is written one clip at a time. Deselect the "
                "other clips (the clip under the playhead is used) and "
                "Ctrl+Alt+Click again.",
            )
            return False

        clip_guid, file_path, exr_name = valid_clips[0]
        base_name = clean_base_name(exr_name.replace(".%", "_%"))
        clip_callback = create_clip_callback(clip_guid, base_name, exr_name)

        submission_loader = LoadSubmissionWorker(base_name, exr_name, file_path=file_path)
        watch = CloseWatch()

        def _cleanup_submission_loader():
            if submission_loader in _ACTIVE_FLOW_VERSION_LOAD_WORKERS:
                _ACTIVE_FLOW_VERSION_LOAD_WORKERS.remove(submission_loader)

        def _on_submission_loaded(result):
            _cleanup_submission_loader()
            debug_print(
                f"Submission: Version {result.get('version_code')} "
                f"(ID {result.get('version_id')}) leida de "
                f"{'pipesync.db' if result.get('source') == 'db' else 'Flow'}"
            )
            task_status = result.get("task_status")
            submission_only = False
            if task_status in DELIVERY_QUEUE_CODES:
                status_name = task_status_dict.get(task_status, (task_status,))[0]
                if not ask_question(
                    None,
                    "Submission Note",
                    f"The task is already in '{status_name}' (delivery queue).\n\n"
                    "Only the submission note will be saved; the task stays where it is "
                    "and does not go back to Rev Dir.",
                    yes_text="Save note only",
                    no_text="Cancel",
                ):
                    debug_print("Submission: cancelada (task en cola de entrega)")
                    return
                submission_only = True
            debug_print(
                f"Submission: task_status={task_status} submission_only={submission_only}"
            )
            Push_Task_Status(
                button_name,
                base_name,
                # Sin cambio de estado no se repinta el clip ni se limpian tags.
                None if submission_only else clip_callback,
                exr_name,
                file_path=file_path,
                submission_prefill=result.get("fields") or {},
                submission_only=submission_only,
                submission_expected={
                    "fields": result.get("fields") or {},
                    "task_status": task_status,
                    "version_id": result.get("version_id"),
                },
                preflight_state=preflight_by_app[targets[0].backend],
                push_check=push_check,
                clip_versions=clip_versions,
            )

        def _on_submission_error(error_text):
            _cleanup_submission_loader()
            show_warning(
                None,
                "Submission Note - Error",
                f"Could not read the clip's version:\n{error_text}",
            )

        # Primero la base de PipeSync: el sync de Reviewer/Coordinator ya baja los
        # tres campos y el estado de la task, asi que la ventana abre al instante.
        version_code = submission_version_code(base_name, exr_name)
        with project_scope(targets[0]):
            db_reader = DBManager()
        try:
            db_result = db_reader.read_submission(version_code)
        finally:
            if db_reader.conn:
                db_reader.conn.close()
        if db_result:
            debug_print(f"Submission: datos de '{version_code}' leidos de pipesync.db")
            _on_submission_loaded(db_result)
            return True

        # La base no alcanza (PipeSync viejo, version sin sincronizar o ambigua):
        # se lee de Flow en background, como antes.
        debug_print(f"Submission: '{version_code}' no esta en pipesync.db; se lee de Flow")
        _ACTIVE_FLOW_VERSION_LOAD_WORKERS.append(submission_loader)
        watch.start()
        submission_loader.signals.loaded.connect(
            lambda result: _open_when_free(watch, _on_submission_loaded, result)
        )
        submission_loader.signals.error.connect(
            lambda text: _open_when_free(watch, _on_submission_error, text)
        )
        QThreadPool.globalInstance().start(submission_loader)
        debug_print(f"Submission Note iniciada en background para '{base_name}'")
        return True

    # Shift+Click: elegir versión destino en Flow en background (solo 1 clip).
    if flow_target_version_mode:
        if not needs_message:
            debug_print(
                f"Shift+Click ignorado para estado '{button_name}' (no requiere comentario); se usa flujo normal."
            )
        elif len(valid_clips) != 1:
            show_warning(
                None,
                "Shift+Click - Selección inválida",
                "Shift+Click para elegir versión solo admite 1 clip seleccionado.",
            )
            return False
        else:
            clip_guid, file_path, exr_name = valid_clips[0]
            exr_name_processed = exr_name.replace(".%", "_%")
            base_name = clean_base_name(exr_name_processed)
            clip_callback = create_clip_callback(clip_guid, base_name, exr_name)

            loader_worker = LoadFlowVersionsWorker(
                base_name, exr_name, file_path=file_path
            )
            _ACTIVE_FLOW_VERSION_LOAD_WORKERS.append(loader_worker)

            def _cleanup_loader():
                if loader_worker in _ACTIVE_FLOW_VERSION_LOAD_WORKERS:
                    _ACTIVE_FLOW_VERSION_LOAD_WORKERS.remove(loader_worker)

            def _on_versions_loaded(versions):
                _cleanup_loader()
                if not versions:
                    show_warning(
                        None,
                        "Shift+Click - Sin versiones",
                        "No se encontraron versiones para esta task.",
                    )
                    return

                selected_version = show_flow_version_selection_dialog(base_name, versions)
                if selected_version is None:
                    debug_print("Shift+Click cancelado por el usuario en selector de versión.")
                    return

                result = Push_Task_Status(
                    button_name,
                    base_name,
                    clip_callback,
                    exr_name,
                    file_path=file_path,
                    target_version_number=selected_version,
                    preflight_state=preflight_by_app[targets[0].backend],
                    push_check=push_check,
                )
                if not result:
                    debug_print("Shift+Click: push no iniciado después de seleccionar versión.")

            def _on_versions_error(error_text):
                _cleanup_loader()
                show_warning(
                    None,
                    "Shift+Click - Error",
                    f"No se pudieron listar las versiones:\n{error_text}",
                )

            watch = CloseWatch().start()
            loader_worker.signals.loaded.connect(
                lambda versions: _open_when_free(watch, _on_versions_loaded, versions)
            )
            loader_worker.signals.error.connect(
                lambda text: _open_when_free(watch, _on_versions_error, text)
            )
            QThreadPool.globalInstance().start(loader_worker)
            debug_print(
                f"Shift+Click iniciado en background para '{base_name}' (estado '{button_name}')"
            )
            return True

    # Confirmar si hay más de 4 clips (igual que en el panel)
    if len(valid_clips) > 4:
        if not ask_question(
            None,
            "Confirm Status Application",
            f"¿Estás seguro de que quieres aplicar el estado '{button_name}' a {len(valid_clips)} clips?",
        ):
            debug_print("Usuario canceló la operación (más de 4 clips)")
            return False

    # Para múltiples clips con mensaje, usar un mensaje compartido
    shared_message = None
    shared_review_images = []
    should_delete_images = False

    if needs_message and len(valid_clips) > 1:
        # Mostrar un diálogo simplificado sin imágenes específicas de clip
        app = QApplication.instance()
        if app is None:
            app = QApplication([])

        # Crear un diálogo simple sin imágenes, con el estilo del pack
        dialog = QDialog()
        dialog.setWindowTitle("Input Dialog")
        dialog.setStyleSheet(Style.FORM)
        layout = QVBoxLayout(dialog)

        # Label con información de cuántos clips se procesarán
        label_text = f"Mensaje para <b>{len(valid_clips)} clips</b>:"
        label = QLabel(label_text)
        label.setTextFormat(Qt.RichText)
        layout.addWidget(label)

        # Area de texto para el mensaje
        text_edit = QPlainTextEdit(dialog)
        text_edit.setFixedHeight(120)
        layout.addWidget(text_edit)

        # Botón OK: violeta de accion, ultimo y a la derecha
        ok_button = QPushButton("OK", dialog)
        ok_button.setStyleSheet(Style.BTN_PRIMARY)
        ok_button.clicked.connect(dialog.accept)
        ok_row = QHBoxLayout()
        ok_row.addStretch()
        ok_row.addWidget(ok_button)
        layout.addLayout(ok_row)

        # Conectar Ctrl+Enter
        shortcut = QShortcut(QKeySequence(Qt.CTRL | Qt.Key_Return), dialog)
        shortcut.activated.connect(dialog.accept)

        dialog.adjustSize()

        if dialog.exec_() == QDialog.Accepted:
            shared_message = text_edit.toPlainText()
        else:
            debug_print(
                f"Usuario canceló el diálogo de mensaje compartido para {len(valid_clips)} clip(s)"
            )
            # Generar resumen de cancelación
            debug_resumen_print("=" * 70)
            debug_resumen_print("RESUMEN DEL PUSH")
            debug_resumen_print("=" * 70)
            debug_resumen_print(f"Clips a procesar: {len(valid_clips)}")
            debug_resumen_print(f"Estado: {button_name}")
            for idx, (_clip, _fp, exr_name) in enumerate(valid_clips, start=1):
                debug_resumen_print(f"  - Clip {idx}: {exr_name}")
            debug_resumen_print("⚠️  RESULTADO: OPERACIÓN CANCELADA")
            debug_resumen_print("")
            debug_resumen_print("El usuario cerró el diálogo sin confirmar.")
            debug_resumen_print("=" * 70)
            print_debug_messages()
            print_resumen()
            return False

    # Procesar cada clip
    success_count = 0
    failed_count = 0

    for (clip_guid, file_path, exr_name), target in zip(valid_clips, targets):
        try:
            # Extraer base_name del clip
            # Reemplazar patrón .% por _% para análisis
            exr_name_processed = exr_name.replace(".%", "_%")

            # Usar la función del módulo de naming para obtener base_name
            base_name = clean_base_name(exr_name_processed)

            debug_print(f"Procesando clip: {base_name}")

            # Llamar a Push_Task_Status para cada clip
            # Si es un solo clip con mensaje, usar el diálogo completo (con imágenes)
            # Si son múltiples clips, ya tenemos el mensaje compartido
            if len(valid_clips) == 1:
                # Un solo clip: usar Push_Task_Status con callback
                clip_callback = create_clip_callback(clip_guid, base_name, exr_name)
                result = Push_Task_Status(
                    button_name,
                    base_name,
                    clip_callback,
                    exr_name,
                    file_path=file_path,
                    preflight_state=preflight_by_app[target.backend],
                    push_check=push_check,
                    clip_versions=clip_versions,
                )
            else:
                # Múltiples clips: pasar el mensaje compartido directamente
                # Necesitamos crear un worker manualmente porque ya tenemos el mensaje
                if needs_message:
                    # Estados que necesitan mensaje: usar el mensaje compartido
                    clip_callback = create_clip_callback(clip_guid, base_name, exr_name)
                    worker = Worker(
                        button_name,
                        base_name,
                        shared_message,
                        shared_review_images,
                        should_delete_images,
                        exr_name,
                        file_path=file_path,
                        push_check=push_check,
                    )
                    worker.signals.result_ready.connect(handle_results)
                    worker.signals.error.connect(show_push_error_message)
                    worker.signals.warning.connect(show_push_warning_message)
                    worker.signals.debug_output.connect(lambda: print_debug_messages())
                    worker.signals.resumen_output.connect(lambda: print_resumen())
                    worker.signals.task_only_confirmation.connect(
                        lambda context, current_worker=worker: handle_task_only_confirmation(
                            context, current_worker
                        )
                    )
                    # Conectar el callback para ejecutarse cuando el push sea exitoso
                    worker.signals.task_finished.connect(clip_callback)
                    QThreadPool.globalInstance().start(worker)
                    result = True
                else:
                    # Estados que NO necesitan mensaje: usar Push_Task_Status con callback
                    clip_callback = create_clip_callback(clip_guid, base_name, exr_name)
                    result = Push_Task_Status(
                        button_name,
                        base_name,
                        clip_callback,
                        exr_name,
                        file_path=file_path,
                        preflight_state=preflight_by_app[target.backend],
                        push_check=push_check,
                    )

            if result:
                success_count += 1
            else:
                failed_count += 1

        except Exception as e:
            debug_print(f"Error procesando clip {os.path.basename(file_path)}: {e}")
            failed_count += 1

    # Resumen final si procesamos múltiples clips
    if len(valid_clips) > 1:
        debug_resumen_print("=" * 70)
        debug_resumen_print("RESUMEN DEL PUSH MÚLTIPLE")
        debug_resumen_print("=" * 70)
        debug_resumen_print(f"Total de clips procesados: {len(valid_clips)}")
        debug_resumen_print(f"Estado aplicado: {button_name}")
        debug_resumen_print(f"✅ Exitosos: {success_count}")
        if failed_count > 0:
            debug_resumen_print(f"❌ Fallidos: {failed_count}")
        debug_resumen_print("=" * 70)
        print_resumen()

    return success_count > 0


msg_manager = MessageBoxManager()
