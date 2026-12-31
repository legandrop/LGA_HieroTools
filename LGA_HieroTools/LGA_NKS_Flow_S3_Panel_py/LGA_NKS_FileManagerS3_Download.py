"""
____________________________________________________________________

  LGA_NKS_FileManagerS3_Download v1.04 | Lega

  Descarga el shot seleccionado desde Wasabi S3 usando FileManagerS3 CLI.
  Extrae la ruta del shot tomando las primeras 4 partes: unidad/proyecto/grupo/shot.
  Soporta modo desarrollo con variable Desarrollo = True y verificación automática.

  v1.04: No repite carpetas en sys.path en cada click.
  v1.03: _stop_previous_listener() en setup_debug_logging() guardando el
         QueueListener en logger._lga_queue_listener.
  v1.02: la carpeta del shot se detecta con is_shot_folder_name() de
         NamingUtils, que valida el vendor code contra la DB de PipeSync.
         El regex local no reconocia el naming PROYECTO_SEQ_SHOT_VENDOR y
         caia al fallback por profundidad de ruta.
  v1.01: migra al helper central FileManagerS3 + --context studio/client.
____________________________________________________________________
"""

from pathlib import Path
import sys
import os
import subprocess
import logging
import queue
from logging.handlers import QueueHandler, QueueListener
import datetime
import time
import re

# Agregar ruta del módulo utilitario
utils_path = Path(__file__).parent.parent / "LGA_NKS_Shared"
if utils_path.exists():
    if str(utils_path) not in sys.path:
        sys.path.insert(0, str(utils_path))
    from LGA_NKS_Shared.LGA_NKS_GetClip import get_clip_to_process
    from LGA_NKS_Shared import LGA_NKS_GetClip as clip_utils
    from LGA_NKS_Shared.LGA_NKS_FileManagerS3Launcher import (
        build_filemanagers3_command,
        resolve_context_mode,
    )

# Deteccion de la carpeta del shot: el helper central conoce los vendor codes de
# la DB de PipeSync (naming PROYECTO_SEQ_SHOT_VENDOR). Si no se puede importar,
# get_shot_path() cae al regex local, que no entiende vendor.
try:
    from LGA_NKS_Shared.LGA_NKS_Flow_NamingUtils import (
        is_shot_folder_name,
        extract_project_name_from_path,
    )
except ImportError:
    is_shot_folder_name = None
    extract_project_name_from_path = None

# Variables globales de logging (valores por defecto)
DEBUG = True
DEBUG_CONSOLE = False
DEBUG_LOG = True
script_start_time = None
debug_log_listener = None

# Variable de desarrollo para cambiar la ruta del ejecutable
Desarrollo = True

class RelativeTimeFormatter(logging.Formatter):
    """Formatter con hora absoluta y tiempo relativo desde el inicio."""

    def format(self, record):
        global script_start_time
        if script_start_time is None:
            script_start_time = record.created

        relative_time = record.created - script_start_time
        record.relative_time = f"{relative_time:.3f}s"
        return super().format(record)


def setup_debug_logging(script_name="FileManagerS3_Download"):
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


debug_logger = setup_debug_logging(script_name="FileManagerS3_Download")


def debug_print(*message, level="info"):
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


def get_shot_path(file_path):
    normalized_path = os.path.normpath(file_path)
    path_parts = normalized_path.replace("\\", "/").split("/")
    debug_print(f"Partes de la ruta: {path_parts}")

    # 1) Deteccion por patron de nombre de shot (ej: PROJF_050_010)
    # El helper central valida el vendor code contra la DB de PipeSync; el regex
    # queda como fallback para cuando NamingUtils no se pudo importar.
    shot_pattern = re.compile(
        r"^[A-Za-z0-9]+(?:_[A-Za-z]+|_[0-9]{3,5}[A-Za-z]?)?_[0-9]{3,5}[A-Za-z]?_[0-9]{3,4}$"
    )
    project_name = (
        extract_project_name_from_path(file_path)
        if extract_project_name_from_path
        else None
    )
    for i in range(len(path_parts) - 1, -1, -1):
        segmento = path_parts[i]
        if is_shot_folder_name:
            es_shot = is_shot_folder_name(segmento, project_name)
        else:
            es_shot = bool(shot_pattern.match(segmento))
        if es_shot:
            shot_path = "/".join(path_parts[: i + 1])
            debug_print(f"Ruta del shot detectada por patron: {shot_path}")
            return shot_path

    # 2) Deteccion por estructura de ruta (root + proyecto/grupo/shot)
    root_len = 0
    if len(path_parts) >= 2 and path_parts[0] == "" and path_parts[1] == "Volumes":
        root_len = 3  # /Volumes/<volumen>
        if len(path_parts) > 3 and re.match(r"^[A-Za-z]$", path_parts[3]):
            root_len = 4  # /Volumes/<volumen>/<drive>
    elif path_parts and re.match(r"^[A-Za-z]:$", path_parts[0]):
        root_len = 1  # T:
    elif len(path_parts) >= 4 and path_parts[0] == "" and path_parts[1] == "":
        root_len = 4  # //server/share
    else:
        root_len = 1 if path_parts and path_parts[0] else 0

    expected_len = root_len + 3
    if expected_len > 0 and len(path_parts) >= expected_len:
        shot_path = "/".join(path_parts[:expected_len])
        debug_print(f"Ruta del shot por estructura: {shot_path}")
        return shot_path

    # 3) Fallback si no hay suficientes partes
    debug_print("Ruta no tiene suficientes partes, usando fallback")
    clip_folder = os.path.dirname(file_path)
    input_folder = os.path.dirname(clip_folder)
    return os.path.dirname(input_folder)


def build_filemanagers3_cmd(action_flag, shot_path):
    try:
        context_mode = resolve_context_mode()
        cmd = build_filemanagers3_command(
            [action_flag, shot_path],
            desarrollo=Desarrollo,
            script_dir=Path(__file__).parent,
            context_mode=context_mode,
        )
        debug_print(f"Contexto FileManagerS3 resuelto: {context_mode}")
        return cmd
    except Exception as exc:
        debug_print(f"No se pudo construir comando de FileManagerS3: {exc}", level="error")
        return None

def main():
    """Función principal que descarga el shot seleccionado desde Wasabi S3"""
    debug_print("=== FILEMANAGER DOWNLOAD SHOT ===")

    try:
        # Obtener el clip usando el método híbrido inteligente (playhead primero, selección como fallback)
        clip = get_clip_to_process(track_name=None, prioritize_multiple_selection=False)

        if not clip:
            debug_print("No se encontró clip para procesar")
            return

        # Obtener la ruta del archivo del clip
        file_path = clip.source().mediaSource().fileinfos()[0].filename() if clip.source().mediaSource().fileinfos() else None

        if file_path:
            # La estructura es: unidad:/proyecto/grupo/shot/_input/version/archivo
            # Necesitamos llegar a: unidad:/proyecto/grupo/shot
            # Partimos desde el archivo y subimos hasta encontrar la carpeta del shot

            # Normalizar la ruta y dividir por ambos separadores (/ y \)
            shot_path = get_shot_path(file_path)

            debug_print(f"Ruta del archivo: {file_path}")
            debug_print(f"Ruta del shot: {shot_path}")

            # Ejecutar FileManagerS3 con --download
            cmd = build_filemanagers3_cmd("--download", shot_path)
            if not cmd:
                return

            debug_print(f"Ejecutando: {' '.join(cmd)}")

            try:
                # Ejecutar el comando (no esperamos que termine, FileManagerS3 abre la GUI)
                subprocess.Popen(cmd, shell=False)
                debug_print("FileManagerS3 iniciado para descarga")
            except Exception as cmd_error:
                debug_print(f"Error al ejecutar FileManagerS3: {cmd_error}")
        else:
            debug_print("No se pudo obtener la ruta del archivo del clip")

    except Exception as e:
        debug_print(f"Error al procesar el clip: {e}")

if __name__ == "__main__":
    main()
