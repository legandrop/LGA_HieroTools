"""
Tests del naming con vendor code (PROYECTO_SEQ_SHOT_VENDOR).

Arma una pipesync_stats.db sintetica en un temp dir y apunta ahi el resolver de
rutas, asi que NO depende de que haya una instalacion de PipeSync ni de los
datos reales del estudio.
"""

import json
import os
import sqlite3
import sys
from tempfile import TemporaryDirectory


CURRENT_DIR = os.path.dirname(os.path.abspath(__file__))
SHARED_DIR = os.path.dirname(CURRENT_DIR)
if SHARED_DIR not in sys.path:
    sys.path.insert(0, SHARED_DIR)

import LGA_NKS_Vendors_Config as vendors_config  # noqa: E402
from LGA_NKS_Flow_NamingUtils import (  # noqa: E402
    clean_base_name,
    extract_shot_code,
    extract_shot_code_from_path,
    extract_task_name,
    is_shot_folder_name,
)


def _expect(condition, message):
    if not condition:
        raise AssertionError(message)


def _build_db(db_path, proyectos, shots=None):
    """proyectos: {nombre: [vendor, ...] | None}. None = proyecto sin settings.

    shots: codigos de shot, o None para una base sin la tabla.
    """
    conn = sqlite3.connect(db_path)
    conn.execute("CREATE TABLE projects (id INTEGER PRIMARY KEY, project_name TEXT)")
    conn.execute(
        "CREATE TABLE project_settings_cache (project_id INTEGER, settings_json TEXT)"
    )
    for idx, (nombre, vendors) in enumerate(proyectos.items(), start=1):
        conn.execute("INSERT INTO projects VALUES (?, ?)", (idx, nombre))
        if vendors is None:
            continue
        envelope = json.dumps({"project_color": "#112233", "vendors": vendors})
        conn.execute("INSERT INTO project_settings_cache VALUES (?, ?)", (idx, envelope))
    if shots is not None:
        conn.execute("CREATE TABLE shots (id INTEGER PRIMARY KEY, code TEXT)")
        conn.executemany("INSERT INTO shots (code) VALUES (?)", [(s,) for s in shots])
    conn.commit()
    conn.close()


def _parse(file_name):
    base = clean_base_name(file_name)
    return extract_shot_code(base), extract_task_name(base)


def _check_naming():
    casos = [
        # (filename, shot_code esperado, task esperada)
        # --- vendor al final del bloque base ---
        ("PROJA_1013_0800_VEN_comp_v000_%04d.exr", "PROJA_1013_0800_VEN", "comp"),
        ("PROJA_1013_0800_VEN_roto_v012_%04d.exr", "PROJA_1013_0800_VEN", "roto"),
        ("PROJA_1013_0800_VEN_v003_%04d.exr", "PROJA_1013_0800_VEN", None),
        (
            "PROJA_1013_0800_VEN_Chroma_Auto_comp_v001_%04d.exr",
            "PROJA_1013_0800_VEN_Chroma_Auto",
            "comp",
        ),
        # vendor sobre base de serie: PROYECTO_TEMP_EP_SEQ_SHOT_VENDOR
        ("PROJA_101_060_010_VEN_comp_v005_%04d.exr", "PROJA_101_060_010_VEN", "comp"),
        # --- REGRESIONES: nada de esto debe cambiar por soportar vendor ---
        # bloque alfabetico despues de dos numeros que NO es vendor: es una task
        ("PROJA_1048_060_Compo_v019_%04d.exr", "PROJA_1048_060", "Compo"),
        ("PROJA_1048_060_v019_%04d.exr", "PROJA_1048_060", None),
        ("PROJA_000_140_comp_v19.exr", "PROJA_000_140", "comp"),
        (
            "PROJA_000_140_Chroma_Auto_comp_v19.exr",
            "PROJA_000_140_Chroma_Auto",
            "comp",
        ),
        ("PROJB_101_060_010_comp_v05.exr", "PROJB_101_060_010", "comp"),
        # vendor adelante (formato historico, se detecta por estructura)
        ("PROJA_VEN_1013_0800_comp_v001_%04d.exr", "PROJA_VEN_1013_0800", "comp"),
        # PROJB esta en la DB SIN vendors cargados, asi que VEN no se reconoce
        # como vendor. Igual resuelve porque comp ancla el shot (v1.22).
        ("PROJB_1013_0800_VEN_comp_v001_%04d.exr", "PROJB_1013_0800_VEN", "comp"),
        # Sin ancla (disciplina CG) el conteo si depende de la DB: VEN_layout se
        # lee como DESC1_DESC2. Se arregla cargando el vendor en PipeSync.
        ("PROJB_1013_0800_VEN_layout_v001_%04d.exr", "PROJB_1013_0800_VEN_layout", None),
        # --- Ancla en task o plate (v1.22) ---
        # El caso que fallaba: DESC1 numerico se confundia con una serie y el
        # shot code se llevaba la task.
        (
            "PROJA_000_115_010_Desc_comp_v001_%04d.exr",
            "PROJA_000_115_010_Desc",
            "comp",
        ),
        (
            "PROJA_000_115_010_Desc_aPlate_v01_1001.exr",
            "PROJA_000_115_010_Desc",
            "aPlate",
        ),
        ("PROJA_000_140_bPlate_v01_1001.exr", "PROJA_000_140", "bPlate"),
        # descripcion de un solo bloque
        ("PROJA_000_140_Chroma_comp_v001_%04d.exr", "PROJA_000_140_Chroma", "comp"),
        ("PROJA_000_140_Chroma_Compo_v001_%04d.exr", "PROJA_000_140_Chroma", "Compo"),
        ("PROJA_000_140_Chroma_Auto_roto_v002.exr", "PROJA_000_140_Chroma_Auto", "roto"),
        # Sin ancla se cuenta con base de 3 bloques: ya no hay base de serie.
        (
            "PROJA_000_115_010_Desc_layout_v001_%04d.exr",
            "PROJA_000_115_010_Desc",
            "layout",
        ),
        ("PROJA_000_140_layout_v001_%04d.exr", "PROJA_000_140", "layout"),
        # un shot nunca queda con menos de 3 bloques
        ("PROJA_000_comp_v001.exr", "PROJA_000_comp", None),
    ]
    for file_name, shot_esperado, task_esperada in casos:
        shot, task = _parse(file_name)
        _expect(
            shot == shot_esperado,
            "{0}: shot_code {1!r}, esperado {2!r}".format(
                file_name, shot, shot_esperado
            ),
        )
        _expect(
            task == task_esperada,
            "{0}: task {1!r}, esperada {2!r}".format(file_name, task, task_esperada),
        )

    sup_shot, sup_task = _parse("PROJA_1013_0800_SUP_comp_v001_%04d.exr")
    _expect(
        sup_shot == "PROJA_1013_0800_SUP",
        "SUP debe mantenerse en el Shot Code sin depender de vendors[]",
    )
    _expect(
        sup_task == "comp",
        "SUP debe seguir separando correctamente la task",
    )


def _check_shot_folder():
    casos = [
        ("PROJA_1013_0800_VEN", "PROJA", True),
        ("PROJA_1013_0800", "PROJA", True),
        ("PROJA_VEN_1013_0800", "PROJA", True),
        ("PROJA_1013_0800_XXX", "PROJA", False),  # XXX no es vendor conocido
        ("Comp", "PROJA", False),
        ("4_publish", "PROJA", False),
        ("VFX-PROJA", "PROJA", False),
        ("", "PROJA", False),
    ]
    for segmento, proyecto, esperado in casos:
        got = is_shot_folder_name(segmento, proyecto)
        _expect(
            got == esperado,
            "is_shot_folder_name({0!r}) dio {1}, esperado {2}".format(
                segmento, got, esperado
            ),
        )


def _check_shot_code_from_path():
    ruta = (
        "N:/VFX-PROJA/101/PROJA_1013_0800_VEN/Comp/4_publish/"
        "PROJA_1013_0800_VEN_PLATE_comp_v001/"
        "PROJA_1013_0800_VEN_PLATE_comp_v001_%04d.exr"
    )
    _expect(
        extract_shot_code_from_path(ruta, "PROJA") == "PROJA_1013_0800_VEN",
        "La carpeta de shot con vendor debe ganar sobre el sufijo de publish",
    )
    _expect(
        extract_shot_code_from_path(ruta.replace("/", "\\\\"), "PROJA")
        == "PROJA_1013_0800_VEN",
        "La extraccion desde carpeta debe aceptar separadores de Windows",
    )
    _expect(
        extract_shot_code_from_path("N:/VFX-PROJA/101/Comp/file.exr", "PROJA") == "",
        "Una ruta sin carpeta de shot debe conservar el fallback del caller",
    )


def _check_sin_db():
    """Sin DB, solo degrada lo que no ancla en una task o plate conocidos."""
    shot, task = _parse("PROJA_1013_0800_VEN_comp_v000_%04d.exr")
    _expect(
        (shot, task) == ("PROJA_1013_0800_VEN", "comp"),
        "Sin DB, comp tiene que seguir anclando el shot, dio {0!r}".format((shot, task)),
    )
    shot, task = _parse("PROJA_1013_0800_VEN_layout_v000_%04d.exr")
    _expect(
        shot == "PROJA_1013_0800_VEN_layout",
        "Sin DB y sin ancla el shot_code deberia degradar, dio {0!r}".format(shot),
    )
    _expect(task is None, "Sin DB la task deberia ser None, dio {0!r}".format(task))


def _check_cache_no_envenena():
    """Un error de lectura no se puede cachear como 'no hay vendors'."""
    original = vendors_config._load_vendors_uncached

    _expect(
        sorted(vendors_config.get_vendor_codes("PROJA")) == ["VEN"],
        "Precondicion: PROJA deberia resolver VEN",
    )

    vendors_config.refresh_vendors_cache()
    vendors_config._load_vendors_uncached = lambda **_kw: ({}, False)  # lectura fallida
    try:
        _expect(
            vendors_config.get_vendor_codes("PROJA") == set(),
            "Durante el error no hay datos que devolver",
        )
    finally:
        vendors_config._load_vendors_uncached = original

    _expect(
        sorted(vendors_config.get_vendor_codes("PROJA")) == ["VEN"],
        "Pasado el error, el vendor tiene que volver sin esperar a que cambie la DB",
    )


def _check_stamp_incluye_wal():
    """El stamp tiene que moverse cuando cambia el -wal, no solo el .db."""
    with TemporaryDirectory() as tmp:
        db_path = os.path.join(tmp, "x.db")
        with open(db_path, "wb") as fh:
            fh.write(b"x")
        antes = vendors_config._db_stamp(db_path)
        with open(db_path + "-wal", "wb") as fh:
            fh.write(b"cambio en el wal")
        despues = vendors_config._db_stamp(db_path)
        _expect(
            antes != despues,
            "El stamp ignora el -wal: un commit de PipeSync pasaria inadvertido",
        )


def _check_imports_flow_s3_panel():
    """
    Los 5 scripts del panel Flow | S3 tienen que dejar TODOS sus imports
    fuera del `except ImportError` del helper de naming.

    Existe porque ya pasó: al insertar ese try/except, el import del launcher de
    FileManagerS3 quedo adentro de la rama de error y las tres tools de Wasabi
    se murieron en silencio (NameError tragado por un except Exception).
    """
    import ast

    panel_dir = os.path.join(
        os.path.dirname(SHARED_DIR), "LGA_NKS_Flow_S3_Panel_py"
    )
    archivos = [
        "LGA_NKS_FileManagerS3_Upload.py",
        "LGA_NKS_FileManagerS3_Download.py",
        "LGA_NKS_FileManagerS3_OpenPath.py",
        "LGA_NKS_PipeSync_CreatePsync.py",
        "LGA_NKS_PipeSync_OpenPath.py",
    ]
    permitidos = {"LGA_NKS_Shared.LGA_NKS_Flow_NamingUtils"}

    for nombre in archivos:
        ruta = os.path.join(panel_dir, nombre)
        _expect(os.path.exists(ruta), "No existe {0}".format(ruta))
        with open(ruta, encoding="utf-8") as fh:
            tree = ast.parse(fh.read())

        for nodo in ast.walk(tree):
            if not isinstance(nodo, ast.ExceptHandler):
                continue
            for hijo in ast.walk(nodo):
                if isinstance(hijo, ast.ImportFrom) and hijo.module not in permitidos:
                    raise AssertionError(
                        "{0}: el import de {1} quedo dentro de un except".format(
                            nombre, hijo.module
                        )
                    )


def _check_vendor_solo_en_archivos(tmp):
    """El vendor va en los renders de los dos proyectos, pero en PROJD no es del shot."""
    db_path = os.path.join(tmp, "con_shots.db")
    propio = vendors_config.STUDIO_VENDOR_CODE
    _build_db(
        db_path,
        {"PROJA": ["VEN"], "PROJD": ["VEN", "OTR"], "PROJE": []},
        shots=[
            # PROJA lo lleva en el shot; uno sin vendor convive con el que si.
            "PROJA_010_010_VEN", "PROJA_010_020_VEN", "PROJA_010_030_VEN", "PROJA_010_010",
            "PROJA_000_000_Assets",
            # PROJD no, salvo uno que se creo con el vendor.
            "PROJD_010_010", "PROJD_010_020", "PROJD_010_030_Desc", "PROJD_010_040_VEN",
            "PROJE_010_010",
        ],
    )
    vendors_config.get_pipesync_db_path = lambda filename="pipesync.db": db_path
    original_mode = vendors_config.get_context_mode
    try:
        for modo in ("client", "studio"):
            vendors_config.get_context_mode = lambda modo=modo: modo
            vendors_config.refresh_vendors_cache()
            casos = [
                ("PROJD_010_010_VEN_comp_v018_%04d.exr", "PROJD_010_010", "comp"),
                ("PROJD_010_010_OTR_roto_v001_%04d.exr", "PROJD_010_010", "roto"),
                ("PROJD_010_010_VEN_layout_v001_%04d.exr", "PROJD_010_010", "layout"),
                ("PROJD_010_010_VEN_v018.mov", "PROJD_010_010", None),
                ("PROJD_010_010_VEN_PLATE_comp_v001_%04d.exr", "PROJD_010_010", "comp"),
                ("PROJD_010_030_Desc_VEN_comp_v001_%04d.exr", "PROJD_010_030_Desc", "comp"),
                ("PROJD_010_010_SUP_comp_v001_%04d.exr", "PROJD_010_010", "comp"),
                ("PROJD_010_010_comp_v001_%04d.exr", "PROJD_010_010", "comp"),
                ("PROJD_010_010_aPlate_v01_%04d.exr", "PROJD_010_010", "aPlate"),
                # todavia no bajo a la base: decide lo que hacen los demas shots
                ("PROJD_010_990_VEN_comp_v001_%04d.exr", "PROJD_010_990", "comp"),
                # existe con el vendor: ese shot es ese
                ("PROJD_010_040_VEN_comp_v001_%04d.exr", "PROJD_010_040_VEN", "comp"),
                # ni desconocido ni en minusculas se toma por vendor
                ("PROJD_010_010_XYZ_comp_v001_%04d.exr", "PROJD_010_010_XYZ", "comp"),
                ("PROJD_010_010_Ven_comp_v001_%04d.exr", "PROJD_010_010_Ven", "comp"),
                # PROJA lo lleva: nada cambia, tampoco en un shot nuevo ni en SUP
                ("PROJA_010_010_VEN_comp_v001_%04d.exr", "PROJA_010_010_VEN", "comp"),
                ("PROJA_010_990_VEN_comp_v001_%04d.exr", "PROJA_010_990_VEN", "comp"),
                ("PROJA_010_990_SUP_comp_v001_%04d.exr", "PROJA_010_990_SUP", "comp"),
                # sin shots de donde aprender, como antes
                ("PROJZ_010_010_VEN_comp_v001_%04d.exr", "PROJZ_010_010_VEN", "comp"),
                # el codigo propio se reconoce sin estar cargado, solo en studio
                (
                    "PROJE_010_010_%s_comp_v001.exr" % propio,
                    "PROJE_010_010" if modo == "studio" else "PROJE_010_010_" + propio,
                    "comp",
                ),
            ]
            for file_name, shot, task in casos:
                got = _parse(file_name)
                _expect(
                    got == (shot, task),
                    "[{0}] {1}: {2!r}, esperado {3!r}".format(modo, file_name, got, (shot, task)),
                )
            _expect(is_shot_folder_name("PROJA_010_010_VEN", "PROJA"), "PROJA: carpeta con vendor")
            _expect(
                not is_shot_folder_name("PROJD_010_010_VEN", "PROJD"),
                "PROJD: una carpeta con vendor no es la del shot",
            )
            _expect(
                extract_shot_code_from_path(
                    "T:/VFX-PROJD/010/PROJD_010_010/Comp/4_publish/PROJD_010_010_VEN/x.exr", "PROJD"
                )
                == "PROJD_010_010",
                "PROJD: tiene que seguir subiendo hasta la carpeta del shot",
            )

        # Un shot nuevo que baja con la app abierta se ve sin reiniciar.
        conn = sqlite3.connect(db_path)
        conn.execute("INSERT INTO shots (code) VALUES ('PROJD_010_010_VEN')")
        conn.commit()
        conn.close()
        for key, value in list(vendors_config._shots_cache.items()):
            vendors_config._shots_cache[key] = (float("-inf"),) + value[1:]
        _expect(
            _parse("PROJD_010_010_VEN_comp_v001.exr")[0] == "PROJD_010_010_VEN",
            "La base cambio y los shots no se releyeron",
        )
    finally:
        vendors_config.get_context_mode = original_mode


def run():
    original_path_fn = vendors_config.get_pipesync_db_path

    _check_stamp_incluye_wal()
    _check_imports_flow_s3_panel()

    try:
        _run_con_db_sintetica()
    finally:
        # Sin finally, un _expect fallado deja el modulo parcheado al temp dir.
        vendors_config.get_pipesync_db_path = original_path_fn
        vendors_config.refresh_vendors_cache()


def _run_con_db_sintetica():
    with TemporaryDirectory() as tmp:
        db_path = os.path.join(tmp, "pipesync_stats.db")

        # 1) Sin DB: comportamiento degradado.
        vendors_config.get_pipesync_db_path = lambda filename="pipesync.db": db_path
        # Una sola base: con la PC en client, by_project junta las dos apps reales.
        vendors_config.by_project = lambda loader: loader()
        vendors_config.refresh_vendors_cache()
        _check_sin_db()

        # 2) Con DB: PROJA tiene vendor, PROJB no, PROJC no tiene settings.
        _build_db(db_path, {"PROJA": ["VEN"], "PROJB": [], "PROJC": None})
        vendors_config.refresh_vendors_cache()

        _expect(
            sorted(vendors_config.get_vendor_codes("PROJA")) == ["VEN"],
            "PROJA deberia tener VEN",
        )
        _expect(
            vendors_config.get_vendor_codes("PROJB") == set(),
            "PROJB esta en la DB sin vendors: no hay que inventarle ninguno",
        )
        _expect(
            sorted(vendors_config.get_vendor_codes("DESCONOCIDO")) == ["VEN"],
            "Un proyecto ausente de la DB usa la union de vendors",
        )
        _expect(
            vendors_config.is_vendor_code("ven", "PROJA"),
            "El lookup de vendor debe ser case-insensitive",
        )

        _check_naming()
        _check_shot_folder()
        _check_shot_code_from_path()
        _check_cache_no_envenena()
        _check_vendor_solo_en_archivos(tmp)


if __name__ == "__main__":
    run()
    print("test_vendor_naming: OK")
