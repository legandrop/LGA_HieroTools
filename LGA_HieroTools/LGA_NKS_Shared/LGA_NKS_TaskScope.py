# -*- coding: utf-8 -*-
"""
____________________________________________________________________

  LGA_NKS_TaskScope v1.03 | Lega

  Scope de tasks por contexto Studio/Client, en un solo lugar.

  Responde la pregunta que hasta ahora cada herramienta contestaba por su
  cuenta: "que tasks existen en el contexto activo". Antes ese saber vivia
  como constante local de LGA_NKS_CreateV000 (ALL_TASKS / CLIENT_TASKS) y
  ninguna otra tool podia consultarlo, asi que cada una mantenia su propia
  lista en paralelo y todas derivaron.

  Deliberadamente NO importa hiero: lo usan tanto scripts que corren dentro
  de NKS como los tests y los modulos compartidos. El import de contexto es
  lazy y tolerante a fallas, igual que en LGA_NKS_Flow_NamingUtils.

  El espejo de esta tabla son las constantes TRACK_*_EXR / TRACK_*_REV de
  LGA_NKS_GetClip.py, que no se pueden importar aca (ese modulo si importa
  hiero). La consistencia entre las dos la verifica
  tests/test_task_scope.py leyendo GetClip.py como texto.

  v1.03: Convencion de carpetas de task del 2026-12-02: se CREAN `Comp`,
         `Roto`, `Cleanup`, `CG`, `DMP` y las 3D bajo `3D/` con su
         subcarpeta numerada en minuscula (`3D/1_matchmove`). Comp, Roto,
         Cleanup y CG llevan cinco subcarpetas; DMP y todas las 3D, solo
         `1_projects`, `2_review` y `3_publish`. Nueva tabla TASK_FOLDERS
         (todas las tasks, con variantes numeradas `Comp2`), task_subfolders(),
         task_stage_folder() y resolve_stage_folder(), que busca review,
         publish o projects por sufijo sin distinguir mayusculas.
         resolve_task_folder() resuelve tramo por tramo (`3d/` se reusa).
         Revierte la minuscula de v1.02.
  v1.02: La carpeta canonica de cada task pasa a minuscula (`comp`, `roto`,
         `cleanup`, `cg`): es el nombre con el que se CREA en todo el
         pipeline. resolve_task_folder() sigue devolviendo el caso REAL de lo
         que ya existe, asi que los shots con `Comp/` se siguen leyendo.
         task_display_name() da el nombre para mostrar (`Comp`, `CG`), que ya
         no sale de la carpeta.
  v1.01: resolve_task_folder() devuelve el caso REAL de la carpeta de la
         task en disco. El creador de carpetas escribia en minuscula y los
         lectores arman la ruta en mayuscula: en macOS son dos carpetas
         distintas y el lector no encontraba nada. Solo considera
         DIRECTORIOS -un archivo homonimo no es la carpeta- y si en un
         filesystem case-sensitive coexisten `comp` y `Comp` elige de forma
         determinista: gana el canonico, y si no esta, el primero
         alfabetico.
  v1.00: Version inicial. Tabla TRACK_TASKS con scope por contexto,
         resolucion de nombre de track y de carpeta por task.
____________________________________________________________________

"""

import os

MODE_STUDIO = "studio"
MODE_CLIENT = "client"

BOTH = (MODE_STUDIO, MODE_CLIENT)
STUDIO_ONLY = (MODE_STUDIO,)
CLIENT_ONLY = (MODE_CLIENT,)


# Tasks que tienen TRACK propio en el timeline, en el orden vertical del stack
# (la primera va mas arriba, debajo de BurnIn). Cada entrada es:
#   (task, carpeta con la que se crea, contextos donde existe)
# La carpeta coincide con TASK_FOLDERS de abajo; la consistencia la verifica
# tests/test_task_scope.py.
#
# CG existe solo en client y agrupa todas las entregas 3D de los vendors
# (layout, lighting, anim, fx, ...); roto y cleanup existen solo en studio.
# Comp existe en los dos.
TRACK_TASKS = (
    ("comp", "Comp", BOTH),
    ("roto", "Roto", STUDIO_ONLY),
    ("cleanup", "Cleanup", STUDIO_ONLY),
    ("cg", "CG", CLIENT_ONLY),
)

# Subcarpetas de una task. Comp, Roto, Cleanup y CG llevan las cinco; DMP y
# todas las 3D solo tres, con review y publish en otra posicion
# (`2_review`, `3_publish`). Por eso NADIE tiene que exigir `4_publish` o
# `3_review` literal: se busca por sufijo con resolve_stage_folder().
SUBFOLDERS_FULL = ("0_assets", "1_projects", "2_prerenders", "3_review", "4_publish")
SUBFOLDERS_SHORT = ("1_projects", "2_review", "3_publish")

# Carpeta con la que se CREA cada task, relativa al shot, y su juego de
# subcarpetas. Convencion de Lega del 2026-12-02. Espejo de
# TaskVersioningManager::initializeConfigs() de LGA_FileManagerS3: si se toca
# una, se toca la otra. Las claves van sin espacios ni guiones ("Match Move"
# -> "matchmove"). Una variante numerada (`comp2`, `matchmove2`) agrega el
# numero al ultimo tramo: `Comp2`, `3D/1_matchmove2`.
TASK_FOLDERS = {
    "comp": ("Comp", SUBFOLDERS_FULL),
    "roto": ("Roto", SUBFOLDERS_FULL),
    "cleanup": ("Cleanup", SUBFOLDERS_FULL),
    "cg": ("CG", SUBFOLDERS_FULL),
    "dmp": ("DMP", SUBFOLDERS_SHORT),
    "matchmove": ("3D/1_matchmove", SUBFOLDERS_SHORT),
    "model": ("3D/2_model", SUBFOLDERS_SHORT),
    "retopo": ("3D/3_retopo", SUBFOLDERS_SHORT),
    "rigging": ("3D/4_rigging", SUBFOLDERS_SHORT),
    "shaders": ("3D/5_shaders", SUBFOLDERS_SHORT),
    "animation": ("3D/6_animation", SUBFOLDERS_SHORT),
    "fx": ("3D/7_fx", SUBFOLDERS_SHORT),
    "lighting": ("3D/8_lighting", SUBFOLDERS_SHORT),
}

# Nombre de la task que agrupa las entregas 3D de los vendors en client.
# Espejo de CG_TASK_NAME de GetClip.py (que lo deriva de TRACK_cg_EXR); la
# consistencia la verifica tests/test_task_scope.py.
CG_TASK_NAME = "cg"


# Centinela para distinguir "no me pasaron default" de "me pasaron None".
_UNSET = object()


def _clean_task_key(task_name):
    """Normaliza un nombre de task a su clave de lookup, o None si no sirve.

    Castea a str a proposito: los callers vienen de filenames, de la DB y de
    widgets de Qt, y un valor no-string reventaba con AttributeError en el
    .strip(). Un string de solo espacios tampoco es una task: devuelve None
    en vez de degenerar en "".
    """
    if task_name is None:
        return None
    key = str(task_name).strip().lower()
    return key or None


def _normalize_mode(mode):
    return MODE_CLIENT if str(mode or "").strip().lower() == MODE_CLIENT else MODE_STUDIO


def resolve_mode(mode=None):
    """Devuelve el modo activo. Si no se pasa uno, lo lee del contexto.

    El import es lazy y tolerante: este modulo tiene que seguir funcionando
    sin la cadena de imports de contexto (scripts sueltos, tests). Ante
    cualquier falla cae a studio, que es el comportamiento historico.
    """
    if mode is not None:
        return _normalize_mode(mode)
    try:
        try:
            from LGA_NKS_ContextProfile import get_context_mode
        except ImportError:
            from LGA_NKS_Shared.LGA_NKS_ContextProfile import get_context_mode
        return _normalize_mode(get_context_mode())
    except Exception:
        return MODE_STUDIO


def all_track_task_names():
    """Todas las tasks con track registrado, sin filtrar por contexto."""
    return tuple(task for task, _folder, _contexts in TRACK_TASKS)


def active_track_tasks(mode=None):
    """Tasks con track que existen en el contexto activo.

    studio -> ("comp", "roto", "cleanup")
    client -> ("comp", "cg")

    El orden es el del stack de tracks del timeline, asi que sirve tambien
    para decidir donde insertar un track nuevo.
    """
    active = resolve_mode(mode)
    return tuple(
        task for task, _folder, contexts in TRACK_TASKS if active in contexts
    )


def is_track_task_active(task_name, mode=None):
    """True si esa task tiene track y existe en el contexto activo."""
    key = _clean_task_key(task_name)
    if key is None:
        return False
    return key in active_track_tasks(mode)


def _split_variant(task_name):
    """("comp2" -> ("comp", "2")). Saca espacios, `_` y `-` ("Match Move")."""
    key = _clean_task_key(task_name)
    if key is None:
        return None, ""
    key = key.replace(" ", "").replace("_", "").replace("-", "")
    base = key.rstrip("0123456789")
    if not base:
        return key, ""
    return base, key[len(base):]


def _task_entry(task_name):
    """(carpeta relativa al shot, subcarpetas) de la task, o (None, None)."""
    base, numero = _split_variant(task_name)
    if base is None or base not in TASK_FOLDERS:
        return None, None
    carpeta, subcarpetas = TASK_FOLDERS[base]
    return carpeta + numero, subcarpetas


def task_folder_name(task_name, default=_UNSET):
    """Carpeta con la que se CREA la task, relativa al shot.

    `comp` -> `Comp`, `cg` -> `CG`, `dmp` -> `DMP`, `Match Move` ->
    `3D/1_matchmove`, `comp2` -> `Comp2`. Sale de TASK_FOLDERS. Para LEER hay
    que pasar por resolve_task_folder(), que reusa lo que ya existe en disco
    con otro caso (`comp/`, `3d/`).

    Devuelve `default` si la task no esta registrada; si no se pasa uno,
    devuelve el nombre capitalizado. Pasar `default=None` explicitamente
    devuelve None, que es distinto de no pasar nada.
    """
    key = _clean_task_key(task_name)
    if key is None:
        return None if default is _UNSET else default
    carpeta, _subcarpetas = _task_entry(key)
    if carpeta:
        return carpeta
    if default is _UNSET:
        return key.capitalize()
    return default


def task_subfolders(task_name):
    """Subcarpetas que se crean dentro de la carpeta de la task.

    Comp, Roto, Cleanup, CG y cualquier task desconocida -> las cinco
    (SUBFOLDERS_FULL). DMP y las 3D -> las tres de SUBFOLDERS_SHORT.
    """
    _carpeta, subcarpetas = _task_entry(task_name)
    return subcarpetas or SUBFOLDERS_FULL


def task_stage_folder(task_name, stage):
    """Nombre canonico de una etapa (`publish`, `review`, `projects`...) de la task.

    `comp`/publish -> `4_publish`; `dmp`/publish -> `3_publish`. None si esa
    task no tiene la etapa (DMP no tiene `prerenders`).
    """
    sufijo = "_" + str(stage or "").strip().lower()
    for nombre in task_subfolders(task_name):
        if nombre.lower().endswith(sufijo):
            return nombre
    return None


def is_stage_folder(folder_name, stage):
    """True si `folder_name` es la carpeta de esa etapa: `<numero>_<etapa>`.

    `4_publish`, `3_publish` y `3_Publish` son publish; `publish` pelado u
    `old_publish` no lo son.
    """
    nombre = str(folder_name or "").strip().lower()
    prefijo, sep, resto = nombre.partition("_")
    return bool(sep) and prefijo.isdigit() and resto == str(stage or "").strip().lower()


def resolve_stage_folder(task_dir, stage, task_name=None):
    """Subcarpeta de una etapa dentro de la carpeta de una task, contra el disco.

    Busca un DIRECTORIO `<numero>_<etapa>` sin distinguir mayusculas
    (`4_publish` en Comp, `3_publish` en DMP o 3D). Si no hay ninguno,
    devuelve el canonico de la task (task_stage_folder) o, sin task conocida,
    el de las cinco subcarpetas. Si hay varios, gana el canonico de la task y
    si no el primero alfabetico.
    """
    canonico = task_stage_folder(task_name, stage) if task_name else None
    if not canonico:
        canonico = task_stage_folder("comp", stage)
    try:
        raiz = str(task_dir)
        candidatos = sorted(
            entrada
            for entrada in os.listdir(raiz)
            if is_stage_folder(entrada, stage)
            and os.path.isdir(os.path.join(raiz, entrada))
        )
    except (OSError, ValueError, TypeError):
        return canonico
    if not candidatos:
        return canonico
    for entrada in candidatos:
        if canonico and entrada.lower() == canonico.lower():
            return entrada
    return candidatos[0]


def task_display_name(task_name):
    """Nombre para MOSTRAR en la UI ("comp" -> "Comp", "cg" -> "CG").

    Separado de task_folder_name(): la carpeta es un dato de disco (y en las
    3D lleva `3D/` adelante) y la etiqueta es texto de interfaz.
    """
    key = _clean_task_key(task_name)
    if key is None:
        return ""
    return "CG" if key == CG_TASK_NAME else key.capitalize()


def resolve_task_folder(shot_root, task_name, default=_UNSET):
    """Carpeta de la task dentro de un shot, con el caso REAL que hay en disco.

    Devuelve el nombre canonico (`Comp`, `CG`, `3D/1_matchmove`), salvo que
    en el shot ya exista ese tramo con otro caso -por ejemplo `comp/` o
    `3d/`, de convenciones anteriores-, y entonces reusa el que existe. Se
    resuelve tramo por tramo: con `3d/` existente devuelve `3d/1_matchmove`
    en vez de crear `3D/` al lado.

    Existe porque el pipeline tuvo varias convenciones de caso. En Windows no
    se nota, porque el filesystem no distingue mayusculas; en un filesystem
    que distingue son DOS carpetas distintas y el lector no encuentra nada.
    Resolver contra el disco deja andar los shots que ya existen sin tener
    que renombrarles nada.
    """
    canonico = task_folder_name(task_name, default=default)
    if not canonico or not shot_root:
        return canonico
    return resolve_existing_case(shot_root, canonico)


def resolve_existing_case(base_path, relative_folder):
    """`relative_folder` con el caso REAL de cada tramo que ya existe en disco.

    Tramo por tramo, si ya hay un DIRECTORIO que coincide sin distinguir
    mayusculas, se usa ese; los tramos que no existen quedan con el caso
    canonico. Asi `3D/1_matchmove` sobre un shot con `3d/` devuelve
    `3d/1_matchmove`, y crear no parte la task en dos carpetas. Devuelve la
    ruta con `/`. En Windows no cambia nada visible porque el filesystem no
    distingue mayusculas.
    """
    partes = [p for p in str(relative_folder).replace(chr(92), "/").split("/") if p]
    actual = str(base_path)
    resueltas = []
    for parte in partes:
        encontrada = parte
        try:
            objetivo = parte.lower()
            # Solo DIRECTORIOS: un archivo que se llame igual que la carpeta
            # no es la carpeta, y tomarlo mandaba a construir una ruta que no
            # se puede crear.
            candidatos = sorted(
                entrada
                for entrada in os.listdir(actual)
                if entrada.lower() == objetivo
                and os.path.isdir(os.path.join(actual, entrada))
            )
            if candidatos:
                # En un filesystem case-sensitive pueden coexistir `comp` y
                # `Comp`. El orden de os.listdir no esta garantizado: gana el
                # canonico si esta y si no el primero alfabetico.
                encontrada = parte if parte in candidatos else candidatos[0]
        except (OSError, ValueError):
            # Ese nivel todavia no existe: sigue el caso canonico.
            pass
        resueltas.append(encontrada)
        actual = os.path.join(actual, encontrada)
    return "/".join(resueltas)


def exr_track_for_task(task_name):
    """Nombre del track EXR de una task ("cg" -> "_cg_")."""
    key = _clean_task_key(task_name)
    if key is None or key not in all_track_task_names():
        return None
    return "_%s_" % key


def rev_track_for_task(task_name):
    """Nombre del track de review de una task ("cg" -> "_cgRev_")."""
    key = _clean_task_key(task_name)
    if key is None or key not in all_track_task_names():
        return None
    return "_%sRev_" % key


def task_for_track(track_name):
    """Task a la que pertenece un track EXR ("_cg_" -> "cg"). None si no aplica."""
    key = _clean_task_key(track_name)
    if key is None:
        return None
    for task in all_track_task_names():
        if key == "_%s_" % task:
            return task
    return None


__all__ = [
    "MODE_STUDIO",
    "MODE_CLIENT",
    "BOTH",
    "STUDIO_ONLY",
    "CLIENT_ONLY",
    "TRACK_TASKS",
    "TASK_FOLDERS",
    "SUBFOLDERS_FULL",
    "SUBFOLDERS_SHORT",
    "CG_TASK_NAME",
    "resolve_mode",
    "all_track_task_names",
    "active_track_tasks",
    "is_track_task_active",
    "task_folder_name",
    "task_display_name",
    "task_subfolders",
    "task_stage_folder",
    "is_stage_folder",
    "resolve_stage_folder",
    "resolve_task_folder",
    "resolve_existing_case",
    "exr_track_for_task",
    "rev_track_for_task",
    "task_for_track",
]
