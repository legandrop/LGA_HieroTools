"""
____________________________________________________________________

  LGA_NKS_OrganizeProject v1.03 | Lega

  Script para organizar clips en bins basado en rutas de archivos.

  v1.03: Los bins de destino se buscan una vez por corrida y no por cada clip.
         Organiza el proyecto de la secuencia activa y no projects()[0]; si no
         se sabe cual es, avisa y no toca nada.
  v1.02: _stop_previous_listener() en setup_debug_logging() guardando el
         QueueListener en logger._lga_queue_listener.
  v1.01: Movido al Projects Panel; la accion se ejecuta desde su barra lateral.
____________________________________________________________________

"""

import hiero.ui
import hiero.core
import logging
import os
import queue
import time
from logging.handlers import QueueHandler, QueueListener

# Variables globales de logging (valores por defecto)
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


def setup_debug_logging(script_name="OrganizeProject"):
    """Configura el logging para escribir SOLO en archivo."""
    global debug_log_listener

    log_filename = f"debugPy_{script_name}.log"
    log_file_path = os.path.join(
        os.path.dirname(__file__), "..", "logs", log_filename
    )

    os.makedirs(os.path.dirname(log_file_path), exist_ok=True)

    try:
        with open(log_file_path, "w", encoding="utf-8") as f:
            f.write(f"Fecha: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
    except Exception:
        pass

    logger_name = f"{script_name.lower()}_logger"
    logger = logging.getLogger(logger_name)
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


debug_logger = setup_debug_logging(script_name="OrganizeProject")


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

def get_active_project():
    """Proyecto de la secuencia activa; sin secuencia, el unico abierto.

    Mismo criterio que LGA_NKS_RevealNKS_Project. Con varios proyectos abiertos y
    ninguna secuencia activa devuelve None: no se adivina cual organizar.
    """
    try:
        sequence = hiero.ui.activeSequence()
        if sequence is not None:
            return sequence.project()
    except Exception as exc:
        debug_print(f"No se pudo resolver el proyecto de la secuencia activa: {exc}")

    projects = hiero.core.projects()
    return projects[0] if len(projects) == 1 else None

class OrganizeProject:
    def find_or_create_bin(self, path):
        """Bin de destino (carpeta, shot). Lee cada bin padre una sola vez.

        self._children vale solo durante el recorrido que mueve clips, donde no
        se borra ni se renombra ningun bin.
        """
        *parent_path, bin_name = path
        parent_path = tuple(parent_path)
        parent = (
            self.find_or_create_bin(parent_path)
            if parent_path
            else self.project.clipsBin()
        )
        children = self._children.get(parent_path)
        if children is None:
            children = self._children[parent_path] = {}
            for item in parent.items():
                if isinstance(item, hiero.core.Bin):
                    children.setdefault(item.name(), item)
        if bin_name not in children:
            new_bin = hiero.core.Bin(bin_name)
            parent.addItem(new_bin)
            children[bin_name] = new_bin
        return children[bin_name]

    def move_clips_from_bin(self, bin_item):
        if (
            bin_item.name() == "Published"
        ):  # Ignorar el bin 'Published' y sus subcarpetas
            return
        for item in bin_item.items():
            if isinstance(item, hiero.core.BinItem) and isinstance(
                item.activeItem(), hiero.core.Clip
            ):
                clip = item.activeItem()
                media_source = clip.mediaSource()
                if media_source and media_source.fileinfos():
                    file_path = media_source.fileinfos()[0].filename()
                    parts = file_path.split("/")
                    if len(parts) > 3:
                        folder_name = f"F {parts[2]}"
                        shot_name = parts[3]
                        shot_bin = self.find_or_create_bin((folder_name, shot_name))
                        clip_item = clip.binItem()
                        if clip_item.parentBin() != shot_bin:
                            clip_item.parentBin().removeItem(clip_item)
                            shot_bin.addItem(clip_item)
            elif isinstance(item, hiero.core.Bin):
                self.move_clips_from_bin(item)

    def clean_empty_bins(self, bin_item):
        if bin_item.name() == "Published":
            return
        items_to_check = list(bin_item.items())
        for item in items_to_check:
            if isinstance(item, hiero.core.Bin):
                self.clean_empty_bins(item)
        if not bin_item.items() and bin_item.parentBin():
            bin_item.parentBin().removeItem(bin_item)

    def move_clips_based_on_path(self, project):
        self.project = project
        with project.beginUndo("Reorganize Clips Based on Path"):
            self._children = {}
            for bin_item in project.clipsBin().items():
                if isinstance(bin_item, hiero.core.Bin):
                    self.move_clips_from_bin(bin_item)
            self._children = {}

            for bin_item in list(project.clipsBin().items()):
                if isinstance(bin_item, hiero.core.Bin):
                    self.clean_empty_bins(bin_item)

    def organize_project(self):
        project = get_active_project()
        if project:
            self.move_clips_based_on_path(project)
        else:
            debug_print("No se pudo determinar el proyecto a organizar.")
            # El Projects Panel muestra este texto como aviso
            raise RuntimeError(
                "Couldn't tell which project to organize. Nothing was changed.\n"
                "Open a timeline of that project and try again."
            )

def main():
    """Función principal que ejecuta organize_project."""
    organizer = OrganizeProject()
    organizer.organize_project()

if __name__ == "__main__":
    main()
