"""
____________________________________________________________________

  LGA_NKS_Flow_ShotPriority v1.09 | Lega

  Script para cambiar la prioridad de shots en ShotGrid basado en el clip seleccionado.
  - Si la prioridad es normal (o no existe) → cambia a alta
  - Si la prioridad es alta → cambia a normal
  Usa el método híbrido centralizado de selección de clips.
  Compatible con ambos sistemas de nomenclatura:
  - PROYECTO_SEQ_SHOT_DESC1_DESC2 (5 bloques con descripción)
  - PROYECTO_SEQ_SHOT (3 bloques simplificado)

  v1.09: No repite carpetas en sys.path en cada click.
  v1.08: La red va en PriorityWorker, un solo hilo para todos los shots del
         click: Nuke Studio ya no se congela. Mientras trabaja, otro click
         avisa y no hace nada, porque leeria una prioridad a medio cambiar.
  v1.07: Se va la copia a Flow: en ShotSync se escribe solo en ShotSync.
  v1.06: Trabaja con la app que tiene el proyecto de los clips.
  v1.05: ShotSyncPriorityManager cachea resolve/inspect por proyecto en tandas
         multi-clip y captura ShotSyncCliError por clip para seguir con los
         demas shots y encolar ReverseBackup de los exitosos.
  v1.04: Sincroniza last_toggle_ok en ShotSyncPriorityManager y evita duplicar
         Dual-Write cuando el backend activo es ShotSync.
  v1.03: Dispara Dual-Write silencioso hacia shotsync-gateway en contexto
         Studio sin bloquear el hilo de UI tras actualizar sg_prioridad en Flow.
  v1.02: Los carteles de aviso pasan al helper LGA_NKS_MessageBox con el
         estilo del pack.
  v1.01: Extrae project_name desde el segmento VFX-NOMBRE del path en lugar
         del primer bloque del filename (corrige proyectos como PROJALT cuyos
         shots tienen prefijo PROJA en el filename).
____________________________________________________________________
"""

import hiero.core
import os
import sys
from pathlib import Path
from LGA_NKS_Shared.LGA_QtAdapter_HieroTools import QtWidgets, QtGui, QtCore, Qt
from LGA_NKS_Shared.LGA_NKS_MessageBox import show_info, show_warning
from LGA_NKS_Shared.LGA_NKS_ShotSync_DualWrite import enqueue_dual_write
QMessageBox = QtWidgets.QMessageBox
QApplication = QtWidgets.QApplication
QObject = QtCore.QObject
QRunnable = QtCore.QRunnable
QThreadPool = QtCore.QThreadPool
Signal = QtCore.Signal
Slot = QtCore.Slot

shared_dir = Path(__file__).parent.parent / "LGA_NKS_Shared"
if str(shared_dir) not in sys.path:
    sys.path.insert(0, str(shared_dir))
try:
    import shotgun_api3
except ImportError:
    shotgun_api3 = None

# Importar el modulo de configuracion segura
from SecureConfig_Reader import get_flow_credentials
from LGA_NKS_Shared.LGA_NKS_ContextProfile import get_context_mode, is_shotsync_backend
from LGA_NKS_Shared.LGA_NKS_ProjectBackend import (
    in_project_scope,
    not_written_message,
    resolve_clips_backend,
)
from LGA_NKS_Shared.LGA_NKS_ShotSyncCli import (
    ShotSyncCliError,
    find_shot_and_tasks as sp_find_shot_and_tasks,
    normalize_shot_record,
    priority_to_shotsync_value,
    run_command as sp_run_command,
)

# Importar utilidades de naming
from LGA_NKS_Flow_NamingUtils import (
    extract_shot_code,
    extract_project_name,
    extract_project_name_from_path,
    clean_base_name,
)

# Importar módulo centralizado para obtener clips
utils_path = Path(__file__).parent.parent / "LGA_NKS_Shared"
if utils_path.exists():
    if str(utils_path) not in sys.path:
        sys.path.insert(0, str(utils_path))
    from LGA_NKS_Shared.LGA_NKS_GetClip import get_clips_to_process


DEBUG = False


def debug_print(message):
    """Imprime un mensaje de debug si la variable DEBUG es True."""
    if DEBUG:
        print(message)


class ShotSyncPriorityManager:
    """Equivalente ShotSync para consultar y alternar prioridad de shots."""

    def __init__(self, context_mode="studio"):
        self.context_mode = context_mode
        self._shots_by_id = {}
        self._project_shots_cache = {}
        self.last_toggle_ok = False
        self.last_find_error = ""

    def find_shot(self, project_name, shot_code):
        self.last_find_error = ""
        proj_key = str(project_name or "").strip().lower()
        code_key = str(shot_code or "").strip().lower()

        cached_shots = self._project_shots_cache.get(proj_key)
        if cached_shots is not None:
            shot = cached_shots.get(code_key)
            if shot:
                self._shots_by_id[int(shot["id"])] = shot
            return shot

        try:
            project, shot, _tasks, inspect_data = sp_find_shot_and_tasks(
                project_name, shot_code, context=self.context_mode
            )
        except ShotSyncCliError as exc:
            self.last_find_error = str(exc)
            debug_print(
                f"[ShotSync] Error buscando shot '{shot_code}' en '{project_name}': {exc}"
            )
            return None

        if project and isinstance(inspect_data, dict) and "shots" in inspect_data:
            sequences = inspect_data.get("sequences") or []
            seq_by_id = {
                int(sq["id"]): sq for sq in sequences if sq.get("id") is not None
            }
            by_code = {}
            for row in inspect_data.get("shots") or []:
                if not isinstance(row, dict) or row.get("id") is None:
                    continue
                norm_shot = normalize_shot_record(
                    row, project=project, sequences_by_id=seq_by_id
                )
                norm_key = str(norm_shot.get("code") or "").strip().lower()
                if norm_key:
                    by_code[norm_key] = norm_shot
                    self._shots_by_id[int(norm_shot["id"])] = norm_shot
            self._project_shots_cache[proj_key] = by_code
            if code_key in by_code:
                return by_code[code_key]

        if shot:
            self._shots_by_id[int(shot["id"])] = shot
        return shot

    def toggle_shot_priority(self, shot_id):
        self.last_toggle_ok = False
        shot = self._shots_by_id.get(int(shot_id))
        if not shot:
            return None, f"Error: No se encontró el shot con ID {shot_id}"
        current_priority = (shot.get("sg_prioridad") or "").lower()
        if current_priority == "high":
            new_priority_token = None
            new_priority_num = priority_to_shotsync_value(0)
            message = "Prioridad cambiada de ALTA a NORMAL"
        else:
            new_priority_token = "high"
            new_priority_num = priority_to_shotsync_value("high")
            message = "Prioridad cambiada de NORMAL a ALTA"
        try:
            sp_run_command(
                "shot.set_priority",
                {"shot_id": int(shot_id), "priority": new_priority_num},
                context=self.context_mode,
            )
            shot["sg_prioridad"] = new_priority_token
            shot["priority"] = new_priority_num
            self.last_toggle_ok = True
            return new_priority_token, message
        except ShotSyncCliError as exc:
            return None, f"Error al cambiar prioridad en ShotSync: {exc}"


class ShotGridManager:
    """Clase para manejar operaciones de prioridad en ShotGrid."""

    def __init__(self, url, login, password):
        debug_print("Inicializando conexion a ShotGrid para cambiar prioridad")
        self.last_toggle_ok = False
        try:
            self.sg = shotgun_api3.Shotgun(url, login=login, password=password)
            debug_print("Conexion a ShotGrid inicializada exitosamente")
        except Exception as e:
            debug_print(f"Error al inicializar la conexion a ShotGrid: {e}")
            self.sg = None

    def find_shot(self, project_name, shot_code):
        """Encuentra el shot en ShotGrid."""
        if not self.sg:
            debug_print("Conexion a ShotGrid no esta inicializada")
            return None

        projects = self.sg.find(
            "Project", [["name", "is", project_name]], ["id", "name"]
        )
        if not projects:
            debug_print(f"No se encontro el proyecto '{project_name}' en ShotGrid.")
            return None

        project_id = projects[0]["id"]
        filters = [
            ["project", "is", {"type": "Project", "id": project_id}],
            ["code", "is", shot_code],
        ]
        fields = ["id", "code", "sg_prioridad"]
        shots = self.sg.find("Shot", filters, fields)
        
        if shots:
            shots[0]["_project_id"] = project_id
            return shots[0]
        else:
            debug_print(f"No se encontro el shot '{shot_code}' en el proyecto '{project_name}'.")
            return None

    def toggle_shot_priority(self, shot_id):
        """Cambia la prioridad del shot: high -> normal, normal/None -> high.
        Retorna: (nueva_prioridad, mensaje)"""
        self.last_toggle_ok = False
        if not self.sg:
            debug_print("Conexion a ShotGrid no esta inicializada")
            return None, "Error: Conexión a ShotGrid no inicializada"

        try:
            # Obtener shot actual para ver su prioridad
            shot = self.sg.find_one("Shot", [["id", "is", shot_id]], ["sg_prioridad"])
            if not shot:
                return None, f"Error: No se encontró el shot con ID {shot_id}"

            current_priority = shot.get("sg_prioridad")
            debug_print(f"Prioridad actual: {current_priority}")

            # Determinar nueva prioridad
            if current_priority == "high":
                new_priority = None  # None = normal en ShotGrid
                message = "Prioridad cambiada de ALTA a NORMAL"
            else:
                new_priority = "high"
                message = "Prioridad cambiada de NORMAL a ALTA"

            # Actualizar prioridad
            update_data = {"sg_prioridad": new_priority}
            self.sg.update("Shot", shot_id, update_data)
            self.last_toggle_ok = True
            debug_print(f"Prioridad actualizada a: {new_priority}")

            return new_priority, message

        except Exception as e:
            debug_print(f"ERROR al cambiar prioridad: {e}")
            return None, f"Error al cambiar prioridad: {str(e)}"


class HieroOperations:
    """Clase para manejar operaciones en Hiero."""

    def get_selected_clips_info(self):
        """Obtiene informacion de los clips usando el método híbrido centralizado.
        Permite selección múltiple: si hay múltiples clips seleccionados en el track,
        procesa todos ellos. Si no, usa el clip del playhead."""
        seq = hiero.ui.activeSequence()
        if not seq:
            debug_print("No se encontro una secuencia activa en Hiero.")
            return []

        # Usar módulo centralizado con selección múltiple habilitada
        # track_name=None para respetar TRACK_comp_EXR del módulo
        clips = get_clips_to_process(track_name=None, prioritize_multiple_selection=True)

        if not clips:
            debug_print("No se encontraron clips para procesar (ni en playhead ni seleccionados).")
            return []

        clips_info = []
        for clip in clips:
            try:
                file_path = clip.source().mediaSource().fileinfos()[0].filename()
                exr_name = os.path.basename(file_path)
                base_name = clean_base_name(exr_name)

                # Usar funciones de naming utils para extraer información
                project_name = extract_project_name_from_path(file_path)
                if project_name:
                    debug_print(f"Project name (from path): {project_name}")
                else:
                    project_name = extract_project_name(base_name)
                    debug_print(f"Project name (from filename fallback): {project_name}")
                shot_code = extract_shot_code(base_name)

                clips_info.append(
                    {
                        "base_name": base_name,
                        "project_name": project_name,
                        "shot_code": shot_code,
                        "file_path": file_path,
                    }
                )
            except Exception as e:
                debug_print(f"Error procesando clip {clip.name()}: {e}")
                continue

        return clips_info


def get_flow_credentials_secure():
    """Obtiene las credenciales de Flow de forma segura."""
    sg_url, sg_login, sg_password = get_flow_credentials()
    if not sg_url or not sg_login or not sg_password:
        debug_print("No se pudieron obtener las credenciales de Flow desde SecureConfig.")
        return None, None, None

    # Para Flow, usamos login directo en lugar de API key
    return sg_url, sg_login, sg_password


def toggle_shot_priority_from_selected_clip():
    """
    Función principal del script de cambio de prioridad.
    Obtiene el clip seleccionado, encuentra el shot en ShotGrid y cambia su prioridad.
    """
    debug_print("=== Iniciando LGA_NKS_Flow_ShotPriority ===")

    # Crear aplicación Qt si no existe
    app = QApplication.instance()
    if app is None:
        app = QApplication([])

    # Obtener información de clips
    hiero_ops = HieroOperations()
    clips_info = hiero_ops.get_selected_clips_info()

    if not clips_info:
        show_warning(
            None, "Error", "No se encontraron clips seleccionados en Hiero."
        )
        return

    target = resolve_clips_backend([(c["file_path"], c["base_name"]) for c in clips_info])
    if not target.certain:
        show_warning(None, "Shot Priority", not_written_message(target))
        return
    start_priority_worker(clips_info, target)


# Donde queda el worker mientras trabaja. El panel vuelve a ejecutar este archivo
# en cada click, asi que va en hiero.core, que dura toda la sesion. Tenerlo ahi
# ademas evita que Python destruya sus señales antes de que llegue el resultado.
_RUNNING = "_lga_shot_priority_worker"


class PrioritySignals(QObject):
    finished = Signal(bool, str, str)  # salio bien, titulo, texto


class PriorityWorker(QRunnable):
    """Cambia la prioridad de los shots de un click, de a uno y en orden. No usa hiero."""

    def __init__(self, clips_info, project_backend):
        super(PriorityWorker, self).__init__()
        self.clips_info = clips_info
        self.project_backend = project_backend
        self.signals = PrioritySignals()

    @Slot()
    def run(self):
        try:
            result = self._toggle()
        except Exception as exc:
            result = (False, "Error", f"Error al cambiar prioridad: {exc}")
        self.signals.finished.emit(*result)

    @in_project_scope
    def _toggle(self):
        return _toggle_priority(self.clips_info)


def start_priority_worker(clips_info, target):
    """Arranca el cambio en segundo plano. Hilo principal."""
    if getattr(hiero.core, _RUNNING, None) is not None:
        show_info(
            None,
            "Shot Priority",
            "Todavía se está cambiando la prioridad anterior.\n"
            "Esperá a que aparezca el resultado y probá de nuevo.",
        )
        return
    worker = PriorityWorker(clips_info, target)
    worker.signals.finished.connect(_show_result)
    setattr(hiero.core, _RUNNING, worker)
    try:
        QThreadPool.globalInstance().start(worker)
    except Exception:
        setattr(hiero.core, _RUNNING, None)
        raise


def _show_result(success, title, text):
    worker = getattr(hiero.core, _RUNNING, None)
    try:
        (show_info if success else show_warning)(None, title, text)
    finally:
        # Se suelta en otro evento y con el cartel ya cerrado: el cartel procesa
        # eventos, y destruir las señales adentro de su propio slot puede cerrar NKS.
        QtCore.QTimer.singleShot(0, lambda: _release_worker(worker))


def _release_worker(worker):
    if getattr(hiero.core, _RUNNING, None) is worker:
        setattr(hiero.core, _RUNNING, None)


def _toggle_priority(clips_info):
    """Cambia la prioridad de los shots con la app del proyecto. Corre en el worker.

    Devuelve (salio bien, titulo, texto) del cartel que se muestra al terminar.
    """
    if is_shotsync_backend():
        sg_manager = ShotSyncPriorityManager(context_mode=get_context_mode())
    else:
        # Obtener credenciales de Flow
        sg_url, sg_login, sg_password = get_flow_credentials_secure()
        if not all([sg_url, sg_login, sg_password]):
            return (
                False,
                "Error",
                "No se pudieron obtener las credenciales de Flow desde SecureConfig.",
            )

        # Crear manager ShotGrid
        sg_manager = ShotGridManager(sg_url, sg_login, sg_password)
        if not sg_manager.sg:
            return False, "Error", "No se pudo inicializar la conexión a ShotGrid."

    # Procesar cada clip
    results = []
    dual_items = []
    for clip_info in clips_info:
        project_name = clip_info["project_name"]
        shot_code = clip_info["shot_code"]

        try:
            # Buscar shot en ShotGrid / ShotSync
            shot = sg_manager.find_shot(project_name, shot_code)
            if not shot:
                find_err = getattr(sg_manager, "last_find_error", "") or ""
                fail_msg = (
                    f"Error consultando '{shot_code}': {find_err}"
                    if find_err
                    else f"Shot '{shot_code}' no encontrado en proyecto '{project_name}'"
                )
                results.append(
                    {
                        "shot_code": shot_code,
                        "project_name": project_name,
                        "success": False,
                        "message": fail_msg,
                    }
                )
                continue

            # Cambiar prioridad
            new_priority, message = sg_manager.toggle_shot_priority(shot["id"])
            if sg_manager.last_toggle_ok:
                if not is_shotsync_backend():
                    dual_items.append(
                        {
                            "shot_id": int(shot["id"]),
                            "priority": 1 if new_priority == "high" else 0,
                            "project_id": shot.get("_project_id"),
                            "shot_code": shot_code,
                        }
                    )
                results.append(
                    {
                        "shot_code": shot_code,
                        "project_name": project_name,
                        "success": True,
                        "message": message,
                    }
                )
            else:
                results.append(
                    {
                        "shot_code": shot_code,
                        "project_name": project_name,
                        "success": False,
                        "message": message,
                    }
                )
        except Exception as exc:
            debug_print(f"Error procesando prioridad de '{shot_code}': {exc}")
            results.append(
                {
                    "shot_code": shot_code,
                    "project_name": project_name,
                    "success": False,
                    "message": f"Error al cambiar prioridad: {exc}",
                }
            )

    if dual_items and not is_shotsync_backend():
        enqueue_dual_write("shot_priority", {"items": dual_items})

    # Armar el cartel
    if len(results) == 1:
        # Un solo shot: mostrar mensaje simple
        result = results[0]
        if result["success"]:
            return (
                True,
                "Prioridad Cambiada",
                f"Shot: {result['shot_code']}\n{result['message']}",
            )
        return False, "Error", result["message"]
    else:
        # Múltiples shots: mostrar resumen
        success_count = sum(1 for r in results if r["success"])
        total_count = len(results)

        if success_count == total_count:
            # Todos exitosos
            message = f"Se cambiaron las prioridades de {success_count} shots:\n\n"
            for result in results:
                message += f"• {result['shot_code']}: {result['message']}\n"
            return True, "Prioridades Cambiadas", message
        else:
            # Algunos fallaron
            message = f"Resultados ({success_count}/{total_count} exitosos):\n\n"
            for result in results:
                status = "✓" if result["success"] else "✗"
                message += f"{status} {result['shot_code']}: {result['message']}\n"
            return False, "Resultados", message


def main():
    """Función principal para compatibilidad hacia atrás."""
    toggle_shot_priority_from_selected_clip()


if __name__ == "__main__":
    main()
