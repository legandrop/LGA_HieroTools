"""
____________________________________________________________________

  LGA_NKS_Flow_ShowInFlow v1.36 | Lega

  Abre la URL de la task del shot que corresponde al contexto (Comp en studio;
  Comp o, si no existe, CG en client), tomando información del clip en
  TRACK_comp_EXR bajo el playhead.
  Si no hay clip en playhead, usa el clip seleccionado como fallback.
  Verifica si existe más de un shot con el mismo nombre y te pide que selecciones uno.
  Usa el módulo utilitario LGA_NKS_GetClip para obtener clips.

  v1.36: No repite carpetas en sys.path en cada click.
  v1.35: El limite de 2 hilos va en un pool propio (_thread_pool). Antes se
         lo ponia al pool global de Qt, y Push, Assign, Shot Info, las
         marcas y el refresco de Projects quedaban de a 2 toda la sesion.
  v1.34: El boton pasa a llamarse Reveal in Web.
  v1.33: Abre el shot en la app que tiene el proyecto. Con un solo clip, el
         error se muestra: antes quedaba solo en el log.
  v1.32: La task a abrir sale de _task_preferida() y no del literal "Comp"
         repetido en cuatro lugares. En client, un shot que solo tiene la
         task CG abria la URL del shot pelado como si no tuviera ninguna
         task; ahora cae a CG. En studio no cambia NADA: el orden sigue
         siendo solo ("Comp",) -no se suman roto ni cleanup- y el helper
         conserva las dos semanticas de matcheo que tenia cada sitio, la
         exacta y la de substring del dialogo de seleccion. Normalizar el
         matcheo a minusculas, como estaba en la primera version, hacia
         matchear tasks que antes no matcheaban.
  v1.31: Limita máximo 2 threads simultáneos para evitar cuelgues de ShotGrid/navegador.
         Ahora funciona con clips offline (sin media presente).
  v1.30: Eliminado navegador hardcodeado (Chrome). Usa el navegador por defecto del sistema.
  v1.29: Project name extraído desde el segmento VFX-NOMBRE del path del archivo
         (con fallback al primer bloque del filename si el path no contiene VFX-).
         Corrige proyectos como PROJALT cuyos shots tienen prefijo PROJA en el filename.
  v1.28: Actualizado para usar shift+click para abrir el shot completo en Flow
  v1.27: Agrega manejo con hilos secundarios para procesar los clips en paralelo sin bloquear el hilo principal
  v1.26: Actualizado para ser compatible con ambos sistemas de nomenclatura:
         - PROYECTO_SEQ_SHOT_DESC1_DESC2 (5 bloques con descripción)
         - PROYECTO_SEQ_SHOT (3 bloques simplificado)
____________________________________________________________________
"""

import os
import sys
import re
import platform
import hiero.core
import hiero.ui
import webbrowser
import base64  # Importar base64
import binascii  # Importar binascii para la excepcion
from pathlib import Path
from LGA_NKS_Shared.LGA_QtAdapter_HieroTools import QtWidgets, QtGui, QtCore, Qt
from LGA_NKS_Shared.LGA_NKS_MessageBox import show_warning
QMessageBox = QtWidgets.QMessageBox
QDialog = QtWidgets.QDialog
QVBoxLayout = QtWidgets.QVBoxLayout
QHBoxLayout = QtWidgets.QHBoxLayout
QLabel = QtWidgets.QLabel
QPushButton = QtWidgets.QPushButton
QRunnable = QtCore.QRunnable
Slot = QtCore.Slot
QThreadPool = QtCore.QThreadPool
Signal = QtCore.Signal
QObject = QtCore.QObject

# Variable global para controlar el debug
DEBUG = False  # Poner en False para desactivar los mensajes de debug

# Limitar threads simultáneos para evitar cuelgues de ShotGrid/navegador
MAX_CONCURRENT_THREADS = 2


def _thread_pool():
    """Pool propio de Reveal in Web, uno por sesion. Hilo principal.

    Nunca cambiar el tope de QThreadPool.globalInstance(): lo comparte todo el pack.
    El panel vuelve a ejecutar este archivo en cada click, asi que el pool se guarda en
    hiero.core y es hijo de la aplicacion. Si fuera un global del modulo, Python lo
    destruiria al terminar el click y el destructor de QThreadPool espera a los workers
    con la interfaz congelada. Ademas, el tope de 2 vale entre clicks seguidos.
    """
    pool = getattr(hiero.core, "_lga_reveal_in_web_pool", None)
    if pool is None:
        pool = QThreadPool(QtCore.QCoreApplication.instance())
        pool.setMaxThreadCount(MAX_CONCURRENT_THREADS)
        hiero.core._lga_reveal_in_web_pool = pool
    return pool


# Funcion debug_print
def debug_print(*message):
    if DEBUG:
        print(*message)


def get_user_config_dir():
    """
    Obtiene el directorio de configuracion del usuario segun el sistema operativo.
    Windows: %APPDATA%
    Mac: ~/Library/Application Support
    """
    system = platform.system()
    if system == "Windows":
        config_path = os.getenv("APPDATA")
        if not config_path:
            debug_print("Error: No se pudo encontrar la variable de entorno APPDATA.")
            return None
    elif system == "Darwin":  # macOS
        config_path = os.path.expanduser("~/Library/Application Support")
    else:
        # Para otros sistemas, usar el directorio home como fallback
        config_path = os.path.expanduser("~/.config")
        debug_print(
            f"Sistema no reconocido ({system}), usando ~/.config como fallback."
        )

    return config_path


# Agregar la ruta de LGA_NKS_Shared al sys.path
shared_dir = Path(__file__).parent.parent / "LGA_NKS_Shared"
if str(shared_dir) not in sys.path:
    sys.path.insert(0, str(shared_dir))
try:
    import shotgun_api3
except ImportError:
    shotgun_api3 = None

# --- INICIO: Importar el módulo de configuración segura ---
from SecureConfig_Reader import get_flow_credentials
from LGA_NKS_Shared.LGA_NKS_ContextProfile import get_context_mode, is_shotsync_backend
from LGA_NKS_Shared.LGA_NKS_ProjectBackend import (
    in_project_scope,
    project_scope,
    resolve_clip_backend,
)
from LGA_NKS_Shared.LGA_NKS_ShotSyncCli import (
    ShotSyncCliError,
    build_shotreview_url,
    find_shot_and_tasks as sp_find_shot_and_tasks,
)
# --- FIN: Importar el módulo de configuración segura ---

# Importar funciones de nomenclatura compartidas
from LGA_NKS_Flow_NamingUtils import (
    extract_shot_code,
    extract_project_name,
    extract_project_name_from_path,
    clean_base_name,
)

# Importar utilidades para obtener clips
utils_path = Path(__file__).parent.parent / "LGA_NKS_Shared"
if utils_path.exists():
    if str(utils_path) not in sys.path:
        sys.path.insert(0, str(utils_path))
    from LGA_NKS_Shared.LGA_NKS_GetClip import get_clips_to_process
    # Sincronizar el debug con el módulo utilitario
    from LGA_NKS_Shared import LGA_NKS_GetClip as clip_utils
    clip_utils.DEBUG = DEBUG
else:
    debug_print("ERROR: No se encontró el módulo LGA_NKS_GetClip")


def _nombres_preferidos():
    """Nombres de task a abrir, en orden de preferencia, segun el contexto.

    studio -> ("Comp",), exactamente como antes.
    client -> ("Comp", "CG"): si el shot no tiene Comp se cae a CG.

    En studio NO se agrega roto ni cleanup a proposito: esta herramienta
    siempre abrio la task Comp y sumarlas cambiaria su comportamiento sin
    que nadie lo haya pedido.
    """
    try:
        from LGA_NKS_Shared.LGA_NKS_TaskScope import is_track_task_active

        if is_track_task_active("cg"):
            return ("Comp", "CG")
    except Exception as e:
        debug_print(f"No se pudo resolver el contexto, se usa solo Comp: {e}")
    return ("Comp",)


def _task_preferida(tasks, permitir_substring=False):
    """Task del shot que conviene abrir, segun el contexto activo.

    En studio devuelve la task Comp, con el MISMO matcheo que tenia cada
    sitio antes de existir este helper: exacto y sensible a mayusculas por
    default, y por substring donde el codigo viejo usaba `"Comp" in ...`
    (el dialogo de seleccion de shot, que asi seguia encontrando tasks
    tipo "Comp 2"). Cambiar esa semantica fue un hallazgo de auditoria:
    normalizar a minusculas hacia matchear tasks que antes no matcheaban.

    En client, si el shot no tiene Comp cae a CG: antes se abria la URL del
    shot pelado aunque la task de CG existiera.

    Devuelve None si el shot no tiene ninguna task del contexto.
    """
    if not tasks:
        return None
    nombres = _nombres_preferidos()
    if permitir_substring:
        for nombre in nombres:
            for task in tasks:
                if nombre in (task.get("content") or ""):
                    return task
        return None
    for nombre in nombres:
        for task in tasks:
            if (task.get("content") or "") == nombre:
                return task
    return None


class ShotSelectionDialog(QDialog):
    """Dialogo para seleccionar entre multiples shots encontrados"""

    def __init__(self, shots_with_tasks, parent=None):
        super().__init__(parent)
        self.result_value = None

        self.setWindowTitle("Seleccion de Shot")
        self.setModal(True)

        layout = QVBoxLayout(self)

        # Mensaje
        msg = QLabel(f"Se encontraron {len(shots_with_tasks)} shots. Selecciona uno:")
        layout.addWidget(msg)

        # Botones para cada shot
        for i, (shot, tasks) in enumerate(shots_with_tasks):
            # Substring: el codigo viejo de este dialogo usaba `"Comp" in ...`
            task_preferida = _task_preferida(tasks, permitir_substring=True)
            if task_preferida:
                text = (
                    f"Shot ID: {shot['id']} - "
                    f"{task_preferida['content']}: {task_preferida['sg_status_list']}"
                )
            else:
                text = f"Shot ID: {shot['id']} - Sin task"

            btn = QPushButton(text)
            btn.clicked.connect(lambda checked=False, idx=i: self.select_shot(idx))
            layout.addWidget(btn)

        # Boton cancelar
        cancel_btn = QPushButton("Cancelar")
        cancel_btn.clicked.connect(self.reject)
        layout.addWidget(cancel_btn)

    def select_shot(self, index):
        self.result_value = index
        self.accept()



class ShotSyncManager:
    """Equivalente ShotSync para resolver URLs en ShotReview sin shotgun_api3."""

    def __init__(self, context_mode="studio"):
        self.context_mode = context_mode

    def find_shot_and_tasks(self, project_name, shot_code):
        _project, shot, tasks, _inspect = sp_find_shot_and_tasks(
            project_name, shot_code, context=self.context_mode
        )
        return shot, tasks

    def get_task_url(self, task_id):
        return build_shotreview_url("task", task_id, context=self.context_mode)

    def get_shot_url(self, shot_id):
        return build_shotreview_url("shot", shot_id, context=self.context_mode)


class ShotGridManager:
    def __init__(self, url, login, password):
        if shotgun_api3 is None:
            raise RuntimeError("shotgun_api3 no disponible.")
        self.sg = shotgun_api3.Shotgun(url, login=login, password=password)

    def find_shot_and_tasks(self, project_name, shot_code):
        debug_print(f"Buscando proyecto: {project_name}, shot: {shot_code}")

        # Buscar proyecto
        projects = self.sg.find(
            "Project", [["name", "is", project_name]], ["id", "name"]
        )
        if not projects:
            debug_print("No se encontro el proyecto")
            return None, None

        project_id = projects[0]["id"]
        debug_print(f"Proyecto encontrado: {project_id}")

        # Buscar shots
        filters = [
            ["project", "is", {"type": "Project", "id": project_id}],
            ["code", "is", shot_code],
        ]
        fields = ["id", "code", "description"]
        shots = self.sg.find("Shot", filters, fields)

        if not shots:
            debug_print("No se encontro el shot")
            return None, None

        debug_print(f"Encontrados {len(shots)} shots")

        # Si hay un solo shot, usarlo directamente (sin tiempo extra)
        if len(shots) == 1:
            shot = shots[0]
            debug_print(f"Shot unico encontrado: {shot['id']}")
            tasks = self.find_tasks_for_shot(shot["id"])
            return shot, tasks

        # Si hay multiples shots, devolver todos para que se maneje en el hilo principal
        shots_with_tasks = []
        for shot in shots:
            tasks = self.find_tasks_for_shot(shot["id"])
            shots_with_tasks.append((shot, tasks))
            debug_print(f"Shot {shot['id']} tiene {len(tasks)} tasks")

        # Devolver estructura especial que indica multiples shots
        return "MULTIPLE_SHOTS", shots_with_tasks

    def find_tasks_for_shot(self, shot_id):
        debug_print(f"Buscando tareas para el shot: {shot_id}")
        filters = [["entity", "is", {"type": "Shot", "id": shot_id}]]
        fields = ["id", "content", "sg_status_list"]
        tasks = self.sg.find("Task", filters, fields)
        debug_print(f"Tareas encontradas: {tasks}")
        return tasks

    def get_task_url(self, task_id):
        return f"{self.sg.base_url}/detail/Task/{task_id}"

    def get_shot_url(self, shot_id):
        return f"{self.sg.base_url}/detail/Shot/{shot_id}"


class HieroOperations:
    def __init__(self, shotgrid_manager):
        self.sg_manager = shotgrid_manager

    def parse_exr_name(self, file_name):
        """Extrae el nombre base del archivo EXR usando funciones compartidas de NamingUtils."""
        # Usar función compartida para limpiar el nombre base (compatible con ambos formatos)
        base_name = clean_base_name(file_name)
        # Buscar versión en el nombre original (antes de limpiar)
        version_match = re.search(r"_v(\d+)", file_name)
        version_number = version_match.group(1) if version_match else "Unknown"
        return base_name, version_number

    def process_clip(self, clip):
        """Procesa un clip específico y abre la URL correspondiente."""
        if not clip:
            debug_print("No se proporciono un clip para procesar.")
            return False

        if isinstance(clip, hiero.core.EffectTrackItem):
            debug_print("El clip es un efecto, se omite.")
            return False

        if not clip.source().mediaSource().isMediaPresent():
            debug_print("El clip no tiene media presente.")
            return False

        fileinfos = clip.source().mediaSource().fileinfos()
        if not fileinfos:
            debug_print("No se encontraron fileinfos para el clip.")
            return False

        file_path = fileinfos[0].filename()
        exr_name = os.path.basename(file_path)
        debug_print(f"Hiero clip file path: {file_path}")
        debug_print(f"Hiero clip name: {exr_name}")

        base_name, hiero_version_number = self.parse_exr_name(exr_name)
        debug_print(
            f"Parsed base name: {base_name}, version number: {hiero_version_number}"
        )

        # Usar funciones compartidas para extraer información (compatible con ambos formatos)
        project_name = extract_project_name_from_path(file_path)
        if project_name:
            debug_print(f"Project name (from path): {project_name}")
        else:
            project_name = extract_project_name(base_name)
            debug_print(f"Project name (from filename fallback): {project_name}")
        shot_code = extract_shot_code(base_name)
        debug_print(f"Project name: {project_name}, shot code: {shot_code}")

        shot, tasks = self.sg_manager.find_shot_and_tasks(
            project_name, shot_code
        )

        # Verificar si tenemos multiples shots
        if shot == "MULTIPLE_SHOTS":
            # Devolver informacion para manejar en el hilo principal
            return ("MULTIPLE_SHOTS", tasks)

        if shot:
            # Buscar task Comp
            comp_task = _task_preferida(tasks)

            if comp_task:
                # Si hay task Comp, abrir la URL de la task
                task_url = self.sg_manager.get_task_url(comp_task["id"])
                debug_print(
                    f"  - Task: {comp_task['content']} (Status: {comp_task['sg_status_list']}) URL: {task_url}"
                )
                target_url = task_url
            else:
                # Si no hay task Comp, abrir la URL del shot
                shot_url = self.sg_manager.get_shot_url(shot["id"])
                debug_print(
                    f"No hay task Comp. Abriendo URL del shot: {shot_url}"
                )
                target_url = shot_url

            webbrowser.open(target_url)
            return True
        else:
            debug_print(
                "No se encontro el shot correspondiente en ShotGrid."
            )
            return False


    def open_url_in_browser(self, url):
        webbrowser.open(url)
        debug_print(f"Opening {url} in default browser...")


class ShowInFlowWorkerSignals(QObject):
    """Señales para comunicar resultados del worker"""
    result_ready = Signal(object, object)  # result, clip_info
    error = Signal(str, object)  # error_message, clip_info


class ShowInFlowWorker(QRunnable):
    """Worker para procesar un clip en hilo secundario sin bloquear el principal"""
    
    def __init__(self, clip_info):
        super(ShowInFlowWorker, self).__init__()
        self.clip_info = clip_info
        self.project_backend = resolve_clip_backend(*clip_info)
        self.signals = ShowInFlowWorkerSignals()
    
    @Slot()
    @in_project_scope
    def run(self):
        """Procesa el clip en un hilo secundario."""
        file_path, exr_name = self.clip_info

        if not self.project_backend.certain:
            self.signals.error.emit(self.project_backend.reason, self.clip_info)
            return

        if is_shotsync_backend():
            try:
                sp_manager = ShotSyncManager(context_mode=get_context_mode())
                hiero_ops = HieroOperations(sp_manager)
                base_name, hiero_version_number = hiero_ops.parse_exr_name(exr_name)
                debug_print(
                    f"[ShotSync] Parsed base name: {base_name}, version number: {hiero_version_number}"
                )
                project_name = extract_project_name_from_path(file_path) or extract_project_name(base_name)
                shot_code = extract_shot_code(base_name)
                shot, tasks = sp_manager.find_shot_and_tasks(project_name, shot_code)
                if shot == "MULTIPLE_SHOTS":
                    self.signals.result_ready.emit(("MULTIPLE_SHOTS", tasks), self.clip_info)
                    return
                if shot:
                    comp_task = _task_preferida(tasks)
                    target_url = (
                        sp_manager.get_task_url(comp_task["id"])
                        if comp_task
                        else sp_manager.get_shot_url(shot["id"])
                    )
                    self.signals.result_ready.emit(("OPEN_URL", target_url), self.clip_info)
                    return
                self.signals.error.emit(
                    f"No se encontro el shot '{shot_code}' en ShotSync ({project_name}).",
                    self.clip_info,
                )
            except ShotSyncCliError as exc:
                self.signals.error.emit(str(exc), self.clip_info)
            except Exception as exc:
                self.signals.error.emit(f"Error consultando ShotSync: {exc}", self.clip_info)
            return

        # Leer credenciales desde el archivo .dat usando la funcion adaptada
        url, login, password = get_flow_credentials()
        if not url or not login or not password:
            config_path = get_user_config_dir() or "LGA/ToolPack/ShowInFlow.dat"
            error_msg = f"No se pudieron leer las credenciales desde: {config_path}\nRevise la consola para detalles y asegúrese de que el archivo esté completo usando LGA_ToolPack_settings."
            self.signals.error.emit(error_msg, self.clip_info)
            return

        # Si las credenciales son validas, proceder con la logica original
        try:
            debug_print(f"Conectando a ShotGrid URL: {url} con login: {login}")
            sg_manager = ShotGridManager(url, login, password)
            hiero_ops = HieroOperations(sg_manager)
            
            # Extraer información del clip
            base_name, hiero_version_number = hiero_ops.parse_exr_name(exr_name)
            debug_print(
                f"Parsed base name: {base_name}, version number: {hiero_version_number}"
            )

            # Usar funciones compartidas para extraer información (compatible con ambos formatos)
            project_name = extract_project_name_from_path(file_path)
            if project_name:
                debug_print(f"Project name (from path): {project_name}")
            else:
                project_name = extract_project_name(base_name)
                debug_print(f"Project name (from filename fallback): {project_name}")
            shot_code = extract_shot_code(base_name)
            debug_print(f"Project name: {project_name}, shot code: {shot_code}")

            shot, tasks = sg_manager.find_shot_and_tasks(
                project_name, shot_code
            )

            # Verificar si tenemos multiples shots
            if shot == "MULTIPLE_SHOTS":
                # Devolver informacion para manejar en el hilo principal
                self.signals.result_ready.emit(("MULTIPLE_SHOTS", tasks), self.clip_info)
                return

            if shot:
                # Buscar task Comp
                comp_task = _task_preferida(tasks)

                if comp_task:
                    # Si hay task Comp, abrir la URL de la task
                    task_url = sg_manager.get_task_url(comp_task["id"])
                    debug_print(
                        f"  - Task: {comp_task['content']} (Status: {comp_task['sg_status_list']}) URL: {task_url}"
                    )
                    target_url = task_url
                else:
                    # Si no hay task Comp, abrir la URL del shot
                    shot_url = sg_manager.get_shot_url(shot["id"])
                    debug_print(
                        f"No hay task Comp. Abriendo URL del shot: {shot_url}"
                    )
                    target_url = shot_url

                # Abrir URL en el hilo principal usando señal
                self.signals.result_ready.emit(("OPEN_URL", target_url), self.clip_info)
                return
            
            # No se encontró el shot
            error_msg = "No se pudo procesar el clip. Verifique que haya un clip en el track bajo el playhead o que haya seleccionado un clip válido."
            debug_print("No se encontro el shot correspondiente en ShotGrid.")
            self.signals.error.emit(error_msg, self.clip_info)

        except shotgun_api3.AuthenticationFault:
            # Error especifico de autenticacion
            error_message = f"Error de autenticación con ShotGrid.\nVerifique las credenciales en:\n{get_user_config_dir()}"
            debug_print("Error de autenticación con ShotGrid.")
            self.signals.error.emit(error_message, self.clip_info)

        except Exception as e:
            # Otros errores durante la conexion o procesamiento
            error_message = (
                f"No se pudo leer el shot: {e}"
            )
            debug_print(f"Error detallado: {e}")
            self.signals.error.emit(error_message, self.clip_info)


def _open_chosen_shot(clip_info, shot, tasks):
    """Abre el shot elegido (o su task preferida, si se pasan) con la app del clip."""
    with project_scope(resolve_clip_backend(*clip_info)):
        if is_shotsync_backend():
            manager = ShotSyncManager(context_mode=get_context_mode())
        else:
            url, login, password = get_flow_credentials()
            if not (url and login and password):
                return
            manager = ShotGridManager(url, login, password)
        task = _task_preferida(tasks)
        target_url = (
            manager.get_task_url(task["id"]) if task else manager.get_shot_url(shot["id"])
        )
    webbrowser.open(target_url)


def show_in_flow_from_selected_clip():
    """
    Funcion principal que puede ser llamada desde el panel.
    Procesa los clips seleccionados en el track TRACK_comp_EXR (o el clip en playhead) y abre la task comp en Flow.
    Si hay múltiples clips seleccionados en el track TRACK_comp_EXR, procesa todos ellos.
    """
    # Obtener los clips en el hilo principal ANTES de entrar al hilo secundario
    # Usa prioritize_multiple_selection=True para priorizar múltiples clips seleccionados sobre playhead
    # ⚠️ IMPORTANTE: Usar track_name=None para respetar TRACK_comp_EXR del módulo
    clips = get_clips_to_process(track_name=None, prioritize_multiple_selection=True)
    
    if not clips:
        msg = QMessageBox()
        msg.setIcon(QMessageBox.Warning)
        msg.setWindowTitle("Reveal in Web - Error")
        msg.setText("No se pudo obtener ningún clip. Verifique que haya un clip en el track bajo el playhead o que haya seleccionado clips válidos.")
        msg.exec_()
        return

    # Función para manejar resultados cuando lleguen
    def handle_result(result, clip_info):
        """Maneja el resultado del procesamiento de un clip"""
        file_path, exr_name = clip_info
        
        # Si es una tupla con múltiples shots, manejar en el hilo principal
        if isinstance(result, tuple) and result[0] == "MULTIPLE_SHOTS":
            shots_with_tasks = result[1]

            # Mostrar dialogo de seleccion en el hilo principal
            dialog = ShotSelectionDialog(shots_with_tasks)
            if dialog.exec_() == QDialog.Accepted and dialog.result_value is not None:
                selected_shot, selected_tasks = shots_with_tasks[dialog.result_value]
                debug_print(f"Shot seleccionado: {selected_shot['id']}")

                _open_chosen_shot(clip_info, selected_shot, selected_tasks)

        elif isinstance(result, tuple) and result[0] == "OPEN_URL":
            # Abrir URL directamente
            target_url = result[1]
            webbrowser.open(target_url)

    def handle_error(error_msg, clip_info):
        """Maneja errores del procesamiento de un clip"""
        file_path, exr_name = clip_info
        debug_print(f"Error procesando clip {os.path.basename(file_path)}: {error_msg}")
        # Con varios clips no se abre un cartel por cada uno: solo se loguea
        if len(clips) == 1:
            show_warning(None, "Reveal in Web", error_msg)
    
    # Procesar todos los clips en paralelo sin bloquear el hilo principal
    for clip in clips:
        try:
            fileinfos = clip.source().mediaSource().fileinfos()
            if not fileinfos:
                debug_print(f"No se encontraron fileinfos para el clip {clip.name()}. Saltando...")
                continue

            # Extraer información del clip en el hilo principal
            file_path = fileinfos[0].filename()
            exr_name = os.path.basename(file_path)
            clip_info = (file_path, exr_name)

            # Crear worker para procesar este clip
            worker = ShowInFlowWorker(clip_info)

            # Conectar señales para manejar resultados cuando lleguen
            worker.signals.result_ready.connect(handle_result)
            worker.signals.error.connect(handle_error)

            # Ejecutar en hilo separado sin bloquear (con límite de threads)
            _thread_pool().start(worker)
        except Exception as e:
            debug_print(f"Error procesando clip {clip.name()}: {e}")
            continue


def show_shot_in_flow_from_selected_clip():
    """
    Funcion principal que puede ser llamada desde el panel con Shift+Click.
    Procesa los clips seleccionados en el track TRACK_comp_EXR (o el clip en playhead) y abre el shot completo en Flow (sin task específica).
    Si hay múltiples clips seleccionados en el track TRACK_comp_EXR, procesa todos ellos.
    """
    debug_print("=== SHOW SHOT IN FLOW (Shift+Click) ===")

    # Obtener los clips en el hilo principal ANTES de entrar al hilo secundario
    # Usa prioritize_multiple_selection=True para priorizar múltiples clips seleccionados sobre playhead
    # ⚠️ IMPORTANTE: Usar track_name=None para respetar TRACK_comp_EXR del módulo
    clips = get_clips_to_process(track_name=None, prioritize_multiple_selection=True)

    if not clips:
        msg = QMessageBox()
        msg.setIcon(QMessageBox.Warning)
        msg.setWindowTitle("Reveal in Web - Error")
        msg.setText("No se pudo obtener ningún clip. Verifique que haya un clip en el track bajo el playhead o que haya seleccionado clips válidos.")
        msg.exec_()
        return

    # Función para manejar resultados cuando lleguen
    def handle_result(result, clip_info):
        """Maneja el resultado del procesamiento de un clip"""
        file_path, exr_name = clip_info

        # Si es una tupla con múltiples shots, manejar en el hilo principal
        if isinstance(result, tuple) and result[0] == "MULTIPLE_SHOTS":
            shots_with_tasks = result[1]

            # Mostrar dialogo de seleccion en el hilo principal
            dialog = ShotSelectionDialog(shots_with_tasks)
            if dialog.exec_() == QDialog.Accepted and dialog.result_value is not None:
                selected_shot, selected_tasks = shots_with_tasks[dialog.result_value]
                debug_print(f"Shot seleccionado: {selected_shot['id']}")

                # El shot directamente, sin buscar su task
                _open_chosen_shot(clip_info, selected_shot, None)

        elif isinstance(result, tuple) and result[0] == "OPEN_URL":
            # Abrir URL directamente
            target_url = result[1]
            webbrowser.open(target_url)

    def handle_error(error_msg, clip_info):
        """Maneja errores del procesamiento de un clip"""
        file_path, exr_name = clip_info
        debug_print(f"Error procesando clip {os.path.basename(file_path)}: {error_msg}")
        # Con varios clips no se abre un cartel por cada uno: solo se loguea
        if len(clips) == 1:
            show_warning(None, "Reveal in Web", error_msg)

    # Procesar todos los clips en paralelo sin bloquear el hilo principal
    for clip in clips:
        try:
            fileinfos = clip.source().mediaSource().fileinfos()
            if not fileinfos:
                debug_print(f"No se encontraron fileinfos para el clip {clip.name()}. Saltando...")
                continue

            # Extraer información del clip en el hilo principal
            file_path = fileinfos[0].filename()
            exr_name = os.path.basename(file_path)
            clip_info = (file_path, exr_name)

            # Crear worker para procesar este clip
            worker = ShowShotInFlowWorker(clip_info)

            # Conectar señales para manejar resultados cuando lleguen
            worker.signals.result_ready.connect(handle_result)
            worker.signals.error.connect(handle_error)

            # Ejecutar en hilo separado sin bloquear (con límite de threads)
            _thread_pool().start(worker)
        except Exception as e:
            debug_print(f"Error procesando clip {clip.name()}: {e}")
            continue


class ShowShotInFlowWorkerSignals(QObject):
    """Señales para comunicar resultados del worker de shot"""
    result_ready = Signal(object, object)  # result, clip_info
    error = Signal(str, object)  # error_message, clip_info


class ShowShotInFlowWorker(QRunnable):
    """Worker para procesar un clip en hilo secundario sin bloquear el principal - Versión para Shot"""

    def __init__(self, clip_info):
        super(ShowShotInFlowWorker, self).__init__()
        self.clip_info = clip_info
        self.project_backend = resolve_clip_backend(*clip_info)
        self.signals = ShowShotInFlowWorkerSignals()

    @Slot()
    @in_project_scope
    def run(self):
        """Procesa el clip en un hilo secundario."""
        file_path, exr_name = self.clip_info

        if not self.project_backend.certain:
            self.signals.error.emit(self.project_backend.reason, self.clip_info)
            return

        if is_shotsync_backend():
            try:
                sp_manager = ShotSyncManager(context_mode=get_context_mode())
                hiero_ops = HieroOperations(sp_manager)
                base_name, _ver = hiero_ops.parse_exr_name(exr_name)
                project_name = extract_project_name_from_path(file_path) or extract_project_name(base_name)
                shot_code = extract_shot_code(base_name)
                shot, tasks = sp_manager.find_shot_and_tasks(project_name, shot_code)
                if shot == "MULTIPLE_SHOTS":
                    self.signals.result_ready.emit(("MULTIPLE_SHOTS", tasks), self.clip_info)
                    return
                if shot:
                    self.signals.result_ready.emit(
                        ("OPEN_URL", sp_manager.get_shot_url(shot["id"])),
                        self.clip_info,
                    )
                    return
                self.signals.error.emit(
                    f"No se encontro el shot '{shot_code}' en ShotSync ({project_name}).",
                    self.clip_info,
                )
            except ShotSyncCliError as exc:
                self.signals.error.emit(str(exc), self.clip_info)
            except Exception as exc:
                self.signals.error.emit(f"Error consultando ShotSync: {exc}", self.clip_info)
            return

        # Leer credenciales desde el archivo .dat usando la funcion adaptada
        url, login, password = get_flow_credentials()
        if not url or not login or not password:
            config_path = get_user_config_dir() or "LGA/ToolPack/ShowInFlow.dat"
            error_msg = f"No se pudieron leer las credenciales desde: {config_path}\nRevise la consola para detalles y asegúrese de que el archivo esté completo usando LGA_ToolPack_settings."
            self.signals.error.emit(error_msg, self.clip_info)
            return

        # Si las credenciales son validas, proceder con la logica original
        try:
            debug_print(f"Conectando a ShotGrid URL: {url} con login: {login}")
            sg_manager = ShotGridManager(url, login, password)
            hiero_ops = HieroOperations(sg_manager)

            # Extraer información del clip
            base_name, hiero_version_number = hiero_ops.parse_exr_name(exr_name)
            debug_print(
                f"Parsed base name: {base_name}, version number: {hiero_version_number}"
            )

            # Usar funciones compartidas para extraer información (compatible con ambos formatos)
            project_name = extract_project_name_from_path(file_path)
            if project_name:
                debug_print(f"Project name (from path): {project_name}")
            else:
                project_name = extract_project_name(base_name)
                debug_print(f"Project name (from filename fallback): {project_name}")
            shot_code = extract_shot_code(base_name)
            debug_print(f"Project name: {project_name}, shot code: {shot_code}")

            shot, tasks = sg_manager.find_shot_and_tasks(
                project_name, shot_code
            )

            # Verificar si tenemos multiples shots
            if shot == "MULTIPLE_SHOTS":
                # Devolver informacion para manejar en el hilo principal
                self.signals.result_ready.emit(("MULTIPLE_SHOTS", tasks), self.clip_info)
                return

            if shot:
                # Siempre abrir la URL del shot (sin buscar task específica)
                shot_url = sg_manager.get_shot_url(shot["id"])
                debug_print(f"Abriendo URL del shot: {shot_url}")
                target_url = shot_url

                # Abrir URL en el hilo principal usando señal
                self.signals.result_ready.emit(("OPEN_URL", target_url), self.clip_info)
                return

            # No se encontró el shot
            error_msg = "No se pudo procesar el clip. Verifique que haya un clip en el track bajo el playhead o que haya seleccionado un clip válido."
            debug_print("No se encontro el shot correspondiente en ShotGrid.")
            self.signals.error.emit(error_msg, self.clip_info)

        except shotgun_api3.AuthenticationFault:
            # Error especifico de autenticacion
            error_message = f"Error de autenticación con ShotGrid.\nVerifique las credenciales en:\n{get_user_config_dir()}"
            debug_print("Error de autenticación con ShotGrid.")
            self.signals.error.emit(error_message, self.clip_info)

        except Exception as e:
            # Otros errores durante la conexion o procesamiento
            error_message = (
                f"No se pudo leer el shot: {e}"
            )
            debug_print(f"Error detallado: {e}")
            self.signals.error.emit(error_message, self.clip_info)


if __name__ == "__main__":
    show_in_flow_from_selected_clip()
