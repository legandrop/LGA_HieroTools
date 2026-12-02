"""
____________________________________________________________________

  LGA_NKS_Flow_CreateShot_Folders v1.39 | Lega

  Módulo para creación automática de estructura de carpetas por task.
  Se integra con CreateShot y ModifyShot para mantener consistencia.
  - Creación automática de carpetas según task
  - Estructura jerárquica para 2D (Comp, Roto, Cleanup, DMP, CG) y 3D (3D/)
  - Logging detallado de carpetas creadas/existentes
  - Normalización de paths para verificación de existencia

  v1.39: Convencion del 2026-12-02: se crean `Comp`, `Roto`, `Cleanup`,
         `CG` y `DMP`, y las 3D bajo `3D/` (`3D/1_matchmove`). DMP y todas
         las 3D llevan solo `1_projects`, `2_review` y `3_publish`; las
         demas, las cinco de siempre. La tabla sale de TASK_FOLDERS de
         LGA_NKS_TaskScope (una sola fuente) y acepta variantes numeradas
         (`Comp2`). Un `comp/` o `3d/` existente se sigue reusando.
  v1.38: Las carpetas se CREAN en minuscula (`comp`, `dmp`, `cg`,
         `3d/1_matchmove`, `3d/6_animation`), que pasa a ser la convencion
         unica del pipeline: Wasabi distingue mayusculas y hacian falta un
         solo nombre para crear. Las consultas siguen resolviendo sin
         distinguir mayusculas (resolve_existing_case), asi que un shot con
         `Comp/` o `3D/` existentes no se parte en dos.
  v1.37: Centraliza calculate_shot_base_path() para que Create Shot no llame
         un metodo de otra clase; ademas separa carpetas creadas, existentes
         y fallidas para que un error real produzca resultado parcial.
  v1.36: Las carpetas de las tasks 2D pasan a capitalizadas (`Comp`, `Roto`,
         `Cleanup`, `CG`), que es como arman la ruta TODOS los lectores del
         pipeline; esta tool era la unica que las creaba en minuscula. En
         Windows daba igual, pero en macOS `comp/` y `Comp/` son dos
         carpetas distintas y el lector no encontraba nada. Antes de crear
         se resuelve el caso de lo que YA exista (resolve_existing_case),
         asi que un shot historico con `comp/` no queda partido en dos. Esa
         resolucion mira solo DIRECTORIOS y desempata de forma determinista
         si coexisten dos variantes de caso.
  v1.35: Estructura de carpetas para la task CG (solo client). Una sola
         carpeta para todas las disciplinas: los streams se distinguen por
         el nombre de la version, no por la ruta.
  v1.34: Creación automática de estructura de carpetas por task
         Integración completa con CreateShot y ModifyShot
         Soporte para todas las tasks 2D y 3D del pipeline
____________________________________________________________________
"""

import os
import logging
from pathlib import Path
from typing import List, Dict, Set

# Configuración de logging
logger = logging.getLogger(__name__)


def calculate_shot_base_path(file_path: str):
    """Calcula el directorio del shot subiendo cuatro niveles desde el media."""
    if not file_path:
        return None

    normalized_path = os.path.normpath(file_path)
    if not os.path.isabs(normalized_path):
        return None

    shot_base_path = normalized_path
    for _level in range(4):
        parent = os.path.dirname(shot_base_path)
        if not parent or parent == shot_base_path:
            return None
        shot_base_path = parent
    return shot_base_path


def folder_summary_has_results(summary: Dict[str, List[str]]) -> bool:
    """Valida que haya rutas resueltas y ninguna carpeta fallida."""
    if not isinstance(summary, dict):
        return False
    return bool(
        (summary.get("created") or summary.get("existing"))
        and not summary.get("failed")
    )

# La convencion de carpetas vive en LGA_NKS_TaskScope (TASK_FOLDERS), que es
# espejo de TaskVersioningManager::initializeConfigs() de LGA_FileManagerS3.
# Este modulo se importa con distintos sys.path (panel, Create/Modify Shot,
# tests), asi que se prueban los tres caminos.
try:
    from LGA_NKS_TaskScope import (
        resolve_existing_case,
        task_folder_name,
        task_subfolders,
    )
except ImportError:
    try:
        from LGA_NKS_Shared.LGA_NKS_TaskScope import (
            resolve_existing_case,
            task_folder_name,
            task_subfolders,
        )
    except ImportError:
        import sys as _sys

        _SHARED_DIR = os.path.join(
            os.path.dirname(os.path.dirname(os.path.abspath(__file__))),
            "LGA_NKS_Shared",
        )
        if _SHARED_DIR not in _sys.path:
            _sys.path.insert(0, _SHARED_DIR)
        from LGA_NKS_TaskScope import (
            resolve_existing_case,
            task_folder_name,
            task_subfolders,
        )


def task_relative_folders(task_name: str) -> List[str]:
    """Subcarpetas relativas al shot que se crean para una task de Flow.

    `Comp` -> `Comp/0_assets` ... `Comp/4_publish`; `DMP` -> `DMP/1_projects`,
    `DMP/2_review`, `DMP/3_publish`; `Match Move` -> `3D/1_matchmove/...` con
    las mismas tres. Acepta variantes numeradas (`Comp2`). Lista vacia si la
    task no esta en la convencion.
    """
    carpeta = task_folder_name(task_name, default=None)
    if not carpeta:
        return []
    return ["%s/%s" % (carpeta, sub) for sub in task_subfolders(task_name)]


# Estructura de carpetas por task de Flow (nombre como se muestra en Create
# Shot). Se deriva de TaskScope: no escribir rutas a mano aca. Se crean con
# este caso; leer nunca depende de el (resolve_existing_case reusa `comp/` o
# `3d/` si ya existen).
TASK_FOLDER_STRUCTURE = {
    name: task_relative_folders(name)
    for name in (
        "Comp", "Roto", "Cleanup", "CG", "DMP",
        "Model", "Retopo", "Rigging", "Shaders",
        "Match Move", "Animation", "FX", "Lighting",
    )
}


def normalize_path(path: str) -> str:
    """
    Normaliza un path para comparación consistente.
    Convierte separadores, resuelve rutas relativas, etc.
    """
    return os.path.normpath(path)


def ensure_folder_exists(folder_path: str) -> tuple[str, str]:
    """
    Asegura que una carpeta existe, creándola si es necesario.

    Args:
        folder_path: Path completo de la carpeta

    Returns:
        tuple: (estado: "created", "existing" o "error", mensaje de log)
    """
    folder_path = normalize_path(folder_path)

    if os.path.exists(folder_path):
        return "existing", f"📁 Carpeta ya existe: {folder_path}"
    else:
        try:
            os.makedirs(folder_path, exist_ok=True)
            return "created", f"✅ Carpeta creada: {folder_path}"
        except Exception as e:
            error_msg = f"❌ Error creando carpeta {folder_path}: {e}"
            logger.error(error_msg)
            return "error", error_msg


def create_task_folders(shot_base_path: str, task_names: List[str]) -> tuple[Dict[str, List[str]], List[str]]:
    """
    Crea la estructura de carpetas para las tasks especificadas.

    Args:
        shot_base_path: Path base del shot (ej: /project/seq/shot/)
        task_names: Lista de nombres de tasks para crear carpetas

    Returns:
        tuple: (Dict con resumen de carpetas, List con mensajes de log)
    """
    log_messages = []
    log_messages.append(f"🏗️  Creando estructura de carpetas para shot: {shot_base_path}")
    log_messages.append(f"📋 Tasks a procesar: {', '.join(task_names)}")

    created_folders = []
    existing_folders = []
    failed_folders = []

    for task_name in task_names:
        task_folders = TASK_FOLDER_STRUCTURE.get(task_name) or task_relative_folders(task_name)
        if not task_folders:
            warning_msg = f"⚠️  Task '{task_name}' no tiene estructura de carpetas definida"
            log_messages.append(warning_msg)
            logger.warning(warning_msg)
            continue

        log_messages.append(f"🔧 Procesando task: {task_name}")

        for relative_folder in task_folders:
            # Respetar el caso de las carpetas que ya existan en el shot, para
            # no crear `Comp/` al lado de un `comp/` (o `3D/` de un `3d/`).
            relative_folder = resolve_existing_case(shot_base_path, relative_folder)
            # Construir path completo
            full_folder_path = os.path.join(shot_base_path, relative_folder)

            # Crear la carpeta
            folder_status, log_msg = ensure_folder_exists(full_folder_path)
            log_messages.append(log_msg)

            if folder_status == "created":
                created_folders.append(full_folder_path)
            elif folder_status == "existing":
                existing_folders.append(full_folder_path)
            else:
                failed_folders.append(full_folder_path)

    # Resumen final
    summary = {
        "created": created_folders,
        "existing": existing_folders,
        "failed": failed_folders,
    }

    total_created = len(created_folders)
    total_existing = len(existing_folders)
    total_failed = len(failed_folders)
    log_messages.append("🎯 Resumen de carpetas:")
    log_messages.append(f"   ✅ Creadas: {total_created}")
    log_messages.append(f"   📁 Existentes: {total_existing}")
    log_messages.append(f"   ❌ Fallidas: {total_failed}")

    if created_folders:
        log_messages.append("📂 Carpetas creadas:")
        for folder in created_folders:
            log_messages.append(f"   • {folder}")

    return summary, log_messages


def get_task_folder_structure(task_name: str) -> List[str]:
    """
    Obtiene la estructura de carpetas para una task específica.

    Args:
        task_name: Nombre de la task

    Returns:
        Lista de paths relativos de carpetas para esta task
    """
    return TASK_FOLDER_STRUCTURE.get(task_name) or task_relative_folders(task_name)


def get_all_available_tasks() -> List[str]:
    """
    Obtiene lista de todas las tasks que tienen estructura de carpetas definida.

    Returns:
        Lista de nombres de tasks
    """
    return list(TASK_FOLDER_STRUCTURE.keys())


def validate_shot_base_path(shot_base_path: str) -> tuple[bool, List[str]]:
    """
    Valida que el path base del shot sea válido y accesible.

    Args:
        shot_base_path: Path a validar

    Returns:
        tuple: (bool: True si válido, List[str]: mensajes de log)
    """
    log_messages = []
    shot_base_path = normalize_path(shot_base_path)

    if not os.path.exists(shot_base_path):
        error_msg = f"❌ Path del shot no existe: {shot_base_path}"
        log_messages.append(error_msg)
        logger.error(error_msg)
        return False, log_messages

    if not os.path.isdir(shot_base_path):
        error_msg = f"❌ Path del shot no es un directorio: {shot_base_path}"
        log_messages.append(error_msg)
        logger.error(error_msg)
        return False, log_messages

    # Verificar permisos de escritura
    if not os.access(shot_base_path, os.W_OK):
        error_msg = f"❌ No hay permisos de escritura en: {shot_base_path}"
        log_messages.append(error_msg)
        logger.error(error_msg)
        return False, log_messages

    log_messages.append(f"✅ Path del shot validado: {shot_base_path}")

    return True, log_messages


# Funciones de compatibilidad para integración con código existente
def create_folders_for_shot_tasks(shot_path: str, enabled_tasks: List[str]) -> tuple[Dict[str, List[str]], List[str]]:
    """
    Función de compatibilidad para integración con CreateShot/ModifyShot.

    Args:
        shot_path: Path completo del shot
        enabled_tasks: Lista de tasks habilitadas

    Returns:
        tuple: (Dict con resumen de carpetas, List con mensajes de log)
    """
    all_log_messages = []

    # Agregar mensaje inicial
    all_log_messages.append(f"create_folders_for_shot_tasks called with shot_path='{shot_path}', tasks={enabled_tasks}")

    # Validar el path
    is_valid, validation_logs = validate_shot_base_path(shot_path)
    all_log_messages.extend(validation_logs)

    if not is_valid:
        return {"created": [], "existing": [], "failed": []}, all_log_messages

    # Crear las carpetas
    all_log_messages.append("validate_shot_base_path passed, calling create_task_folders")
    try:
        task_result = create_task_folders(shot_path, enabled_tasks)
        
        if not isinstance(task_result, tuple) or len(task_result) != 2:
            all_log_messages.append(f"ERROR: create_task_folders devolvió formato inválido: {type(task_result)}")
            return {"created": [], "existing": [], "failed": []}, all_log_messages
        
        summary, folder_logs = task_result
        
        if not isinstance(summary, dict) or not isinstance(folder_logs, (list, tuple)):
            all_log_messages.append(f"ERROR: Tipos inválidos - summary: {type(summary)}, folder_logs: {type(folder_logs)}")
            return {"created": [], "existing": [], "failed": []}, all_log_messages
        
        all_log_messages.extend(folder_logs)
        return summary, all_log_messages
        
    except Exception as e:
        import traceback
        error_msg = f"ERROR creando carpetas: {e}"
        all_log_messages.append(error_msg)
        all_log_messages.append(traceback.format_exc())
        return {"created": [], "existing": [], "failed": []}, all_log_messages


if __name__ == "__main__":
    # Ejemplo de uso para testing
    import sys

    def test_debug_print(msg):
        print(f"[DEBUG] {msg}")

    # Ejemplo de uso
    test_shot_path = "/test/project/seq/shot_001"
    test_tasks = ["Comp", "Model", "Lighting"]

    print("=== Test de creación de carpetas ===")
    result, logs = create_task_folders(test_shot_path, test_tasks)
    print("\nResultado:", result)
    print("\nLogs:")
    for log in logs:
        print(f"  {log}")
