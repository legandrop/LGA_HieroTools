"""
Apply AMF de NKS (LGA_NKS_ApplyAMF): las piezas puras del plan de color.

Lo que tiene que seguir siendo cierto:
  - un .cube se valida por estructura (tamano declarado y filas exactas) y un
    archivo inexistente, vacio o roto se rechaza ANTES de crear el efecto;
  - con varios .cube se elige uno de forma determinista (version mas alta de
    cada LUT y, entre LUT distintos, el ultimo alfabetico);
  - el working space de un .cube sale del nombre y, sin pista, es ACEScct;
  - match_colorspace_option devuelve el NOMBRE CORTO (antes del primer TAB) y
    deja los alias y los roles para el final;
  - la cadena va en un bloque contiguo de subtracks por ENCIMA del mas alto
    ocupado, nunca en uno ocupado (crear sobre uno ocupado borra el efecto que
    estaba) ni partida por un efecto del artista;
  - un efecto AJENO (fuera de Look_Files) no hace saltear el nuestro;
  - Node.hasError() en True no saca el efecto ni lo cuenta como error: marca
    efectos sanos cuando el working space no esta en el config de nuke.root();
  - si el .amf pide un CDL y no hay .cdl, el CDL sale de los valores embebidos
    en el .amf (con nota); un .cdl hermano distinto gana con nota, uno ilegible
    cae a los valores del .amf, uno suelto solo gana si coincide, y sin nada el
    motivo sube al cartel. Los knobs se releen: uno que no toma el valor es error.

El modulo importa `hiero`: se carga con stubs, sin abrir el host.
"""

import importlib.util
import os
import shutil
import sys
import tempfile
import types
import unittest
from pathlib import Path

sys.path.insert(0, str(Path(__file__).resolve().parents[1]))


SCRIPT_PATH = (
    Path(__file__).resolve().parents[1]
    / "LGA_NKS_Edit_Panel_py"
    / "LGA_NKS_ApplyAMF.py"
)


def load_module():
    """Carga el modulo con `hiero` stubbeado y deja sys.modules como estaba."""
    nombres = ("hiero", "hiero.core", "hiero.ui")
    guardados = {n: sys.modules.get(n) for n in nombres}
    hiero = types.ModuleType("hiero")
    hiero.core = types.ModuleType("hiero.core")
    hiero.ui = types.ModuleType("hiero.ui")
    sys.modules.update({"hiero": hiero, "hiero.core": hiero.core, "hiero.ui": hiero.ui})
    try:
        spec = importlib.util.spec_from_file_location("apply_amf_nks_under_test", str(SCRIPT_PATH))
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
    finally:
        for nombre, previo in guardados.items():
            if previo is None:
                sys.modules.pop(nombre, None)
            else:
                sys.modules[nombre] = previo
    return module


class FakeKnob:
    def __init__(self, values):
        self._values = values

    def values(self):
        return self._values


class FakeNode:
    def __init__(self, values):
        self._knobs = {"working_space": FakeKnob(values)}

    def __getitem__(self, name):
        return self._knobs[name]


# Opciones como las devuelve el enum de Nuke 17 (medidas en NKS y en Nuke).
ACES12 = [
    "color_picking\tcolor_picking (Output - sRGB)",
    "default\tdefault (ACES - ACES2065-1)",
    "scene_linear\tscene_linear (ACES - ACEScg)",
    "ACES - ACES2065-1\tColorspaces/ACES/ACES - ACES2065-1",
    "ACES - ACEScc\tColorspaces/ACES/ACES - ACEScc",
    "ACES - ACEScct\tColorspaces/ACES/ACES - ACEScct",
    "ACES - ACEScg\tColorspaces/ACES/ACES - ACEScg",
    "Input - ARRI - V3 LogC (EI160) - Wide Gamut\tColorspaces/Input/ARRI/Input - ARRI - V3 LogC (EI160) - Wide Gamut",
    "acescc\tColorspaces/Utility/Aliases/acescc",
    "acescct\tColorspaces/Utility/Aliases/acescct",
    "acescg\tColorspaces/Utility/Aliases/acescg",
]
V2 = [
    "aces_interchange\taces_interchange (ACES2065-1)",
    "scene_linear\tscene_linear (ACEScg)",
    "ACES2065-1\tColorspaces/ACES/ACES2065-1\t\taces2065_1,aces,ACES - ACES2065-1,lin_ap0,lin_ap0_scene",
    "ACEScc\tColorspaces/ACES/ACEScc\t\tACES - ACEScc,acescc_ap1",
    "ACEScct\tColorspaces/ACES/ACEScct\t\tACES - ACEScct,acescct_ap1",
    "ACEScg\tColorspaces/ACES/ACEScg\t\tACES - ACEScg,lin_ap1,lin_ap1_scene",
]


class ApplyAmfNksTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        cls.m = load_module()

    def setUp(self):
        self.m.reset_caches()
        self.tmp = tempfile.mkdtemp()

    def tearDown(self):
        shutil.rmtree(self.tmp, ignore_errors=True)

    def write(self, nombre, texto):
        path = os.path.join(self.tmp, nombre)
        with open(path, "w", newline="\n", encoding="utf-8") as handle:
            handle.write(texto)
        return path.replace("\\", "/")

    def cube3(self, nombre, n, filas=None):
        filas = n ** 3 if filas is None else filas
        texto = "TITLE \"t\"\nLUT_3D_SIZE %d\nDOMAIN_MIN 0 0 0\nDOMAIN_MAX 1 1 1\n" % n
        return self.write(nombre, texto + "0.1 0.2 0.3\n" * filas)

    # ------------------------------------------------------------ validacion
    def test_cube_valido_3d_y_1d(self):
        self.assertIsNone(self.m._motivo_cube_invalido(self.cube3("a.cube", 2)))
        uno_d = self.write("b.cube", "LUT_1D_SIZE 4\n" + "0 0 0\n" * 4)
        self.assertIsNone(self.m._motivo_cube_invalido(uno_d))

    def test_cube_ignora_palabras_clave_desconocidas(self):
        texto = "# c\nLUT_3D_SIZE 2\nLUT_IN_VIDEO_RANGE 0 1\n" + "0 0 0\n" * 8
        self.assertIsNone(self.m._motivo_cube_invalido(self.write("c.cube", texto)))

    def test_cube_truncado_con_filas_de_mas_y_sin_header(self):
        self.assertIn("truncated", self.m._motivo_cube_invalido(self.cube3("t.cube", 2, filas=3)))
        self.assertIn("extra", self.m._motivo_cube_invalido(self.cube3("e.cube", 2, filas=10)))
        self.assertIn("LUT_1D_SIZE", self.m._motivo_cube_invalido(self.write("h.cube", "foo bar\n")))
        self.assertIn("not a valid", self.m._motivo_cube_invalido(self.write("s.cube", "LUT_3D_SIZE abc\n")))

    def test_motivo_archivo_inutil(self):
        inexistente = os.path.join(self.tmp, "no_existe.cube").replace("\\", "/")
        self.assertIn("does not exist", self.m.motivo_archivo_inutil(inexistente))
        self.assertIn("is empty", self.m.motivo_archivo_inutil(self.write("v.cube", "")))
        self.assertIn("not valid XML", self.m.motivo_archivo_inutil(self.write("r.clf", "<ProcessList><Matrix")))
        self.assertIsNone(self.m.motivo_archivo_inutil(self.write("ok.clf", "<ProcessList/>")))
        self.assertIsNone(self.m.motivo_archivo_inutil(self.cube3("ok.cube", 2)))

    # ------------------------------------------------------------ pick_cube
    def test_pick_cube_sin_cubes_y_con_uno(self):
        self.assertIsNone(self.m.pick_cube(self.tmp.replace("\\", "/")))
        self.m.reset_caches()
        self.cube3("PROJA_LMT_v001.cube", 2)
        elegido = self.m.pick_cube(self.tmp.replace("\\", "/"))
        self.assertTrue(elegido.endswith("PROJA_LMT_v001.cube"))
        self.assertEqual(self.m._AVISOS_CORRIDA, [])

    def test_pick_cube_toma_la_version_mas_alta_sin_distinguir_mayusculas(self):
        for nombre in ("X_LMT_v001.cube", "X_LMT_V003.cube", "X_LMT_v002.cube"):
            self.cube3(nombre, 2)
        elegido = self.m.pick_cube(self.tmp.replace("\\", "/"))
        self.assertTrue(elegido.endswith("X_LMT_V003.cube"), elegido)
        self.assertEqual(self.m._AVISOS_CORRIDA, [])

    def test_pick_cube_varios_lut_elige_el_ultimo_alfabetico_y_avisa(self):
        for nombre in ("PROJA_Preview_v002.cube", "PROJA_Preview_v001.cube", "PROJA_Final_v001.cube"):
            self.cube3(nombre, 2)
        elegido = self.m.pick_cube(self.tmp.replace("\\", "/"))
        self.assertTrue(elegido.endswith("PROJA_Preview_v002.cube"), elegido)
        self.assertEqual(len(self.m._AVISOS_CORRIDA), 1)
        self.assertIn("PROJA_Final_v001.cube", self.m._AVISOS_CORRIDA[0])
        # Cacheado: una segunda pregunta no repite el aviso.
        self.m.pick_cube(self.tmp.replace("\\", "/"))
        self.assertEqual(len(self.m._AVISOS_CORRIDA), 1)

    # ------------------------------------------------------------------ .csp
    def test_csp_le_gana_a_todo(self):
        # Con .amf, .cdl, .clf y .cube en la carpeta, el plan es el .csp solo.
        self.write("PROJA_0010_aPlate_v001.amf", "<aces:acesMetadataFile/>")
        self.write("PROJA_0010_aPlate_v001.cdl", "<ColorDecisionList/>")
        self.write("lmt.clf", "<ProcessList/>")
        self.cube3("PROJA_LMT_v001.cube", 2)
        self.write("PROJA_0010_VFXrefLUT_ACEScg_64_v001.csp", "CSPLUTV100\n")
        plan = self.m.build_effect_plan(self.tmp.replace("\\", "/"), "aplate")
        self.assertEqual(len(plan), 1)
        spec = plan[0]
        self.assertEqual(spec["type"], "OCIOFileTransform")
        self.assertTrue(spec["file"].endswith("PROJA_0010_VFXrefLUT_ACEScg_64_v001.csp"))
        self.assertNotIn("\\", spec["file"])
        self.assertEqual(spec["working_space"], "ACEScg")
        self.assertEqual(spec["interpolation"], "linear")

    def test_csp_varias_versiones_toma_la_mas_alta(self):
        for nombre in ("X_LUT_v001.csp", "X_LUT_v003.csp", "X_LUT_v002.csp"):
            self.write(nombre, "CSPLUTV100\n")
        elegido = self.m.pick_csp(self.tmp.replace("\\", "/"))
        self.assertTrue(elegido.endswith("X_LUT_v003.csp"), elegido)

    def test_sin_csp_sigue_el_plan_de_siempre(self):
        self.write("PROJA_0010_aPlate_v001.cdl", "<ColorDecisionList/>")
        self.cube3("PROJA_LMT_v001.cube", 2)
        plan = self.m.build_effect_plan(self.tmp.replace("\\", "/"), "aplate")
        self.assertEqual([s["type"] for s in plan], ["OCIOCDLTransform", "OCIOFileTransform"])
        self.assertNotIn("interpolation", plan[1])

    # ------------------------------------------------------ working space
    def test_cube_working_space(self):
        casos = {
            "PROJA_LMT_ACEScct_v001.cube": ("ACEScct", "nombre"),
            "PROJA_acescc.cube": ("ACEScc", "nombre"),
            "show_ACEScg_look.cube": ("ACEScg", "nombre"),
            "show_AP1.cube": ("ACEScg", "nombre"),
            "show_ap0.cube": ("ACES2065-1", "nombre"),
            "show_Linear.cube": ("ACES2065-1", "nombre"),
            "show_nonlinear.cube": ("ACEScct", "default"),
            "PROJA_nohint.cube": ("ACEScct", "default"),
            "ACEScg_to_ACEScct.cube": ("ACEScg", "nombre"),
        }
        for nombre, esperado in casos.items():
            self.assertEqual(self.m.cube_working_space(nombre), esperado, nombre)

    # --------------------------------------------- match_colorspace_option
    def match(self, opciones, pedido):
        return self.m.match_colorspace_option(FakeNode(opciones), "working_space", pedido)

    def test_match_devuelve_el_nombre_corto_en_aces12(self):
        self.assertEqual(self.match(ACES12, "ACEScct"), "ACES - ACEScct")
        self.assertEqual(self.match(ACES12, "ACEScc"), "ACES - ACEScc")
        self.assertEqual(self.match(ACES12, "ACEScg"), "ACES - ACEScg")
        self.assertEqual(self.match(ACES12, "ACES2065-1"), "ACES - ACES2065-1")

    def test_match_con_configs_v2_no_arrastra_los_campos_con_tab(self):
        for pedido in ("ACEScct", "ACEScc", "ACEScg", "ACES2065-1"):
            resultado = self.match(V2, pedido)
            self.assertEqual(resultado, pedido)
            self.assertNotIn("\t", resultado)

    def test_match_alias_y_roles_quedan_para_el_final(self):
        # Los alias en minuscula no le ganan al nombre del espacio...
        self.assertEqual(self.match(ACES12, "ACEScct"), "ACES - ACEScct")
        # ...pero si es lo unico que hay, se usan.
        solo_alias = [o for o in ACES12 if "Aliases" in o]
        self.assertEqual(self.match(solo_alias, "ACEScct"), "acescct")
        # Un rol no le gana a un espacio directo.
        self.assertEqual(self.match(ACES12, "ACES2065-1"), "ACES - ACES2065-1")

    def test_match_con_parentesis_en_el_nombre_y_sin_resultado(self):
        self.assertEqual(
            self.match(ACES12, "Input - ARRI - V3 LogC (EI160) - Wide Gamut"),
            "Input - ARRI - V3 LogC (EI160) - Wide Gamut",
        )
        self.assertIsNone(self.match(V2, "NoExisteEnElConfig"))
        self.assertIsNone(self.match(V2, None))

    # ------------------------------------------------ subtracks de la cadena
    def efectos(self, *subs, **extra):
        return [dict({"sub": s}, **extra) for s in subs]

    def test_cadena_sin_ajenos_es_el_0_y_el_1(self):
        self.assertEqual(self.m.subtracks_para_la_cadena([], 2), [0, 1])
        self.assertEqual(self.m.subtracks_para_la_cadena([], 1), [0])
        self.assertEqual(self.m.subtracks_para_la_cadena([], 0), [])

    def test_cadena_va_por_encima_del_mas_alto_ocupado(self):
        casos = {
            (0,): [1, 2],
            (0, 1): [2, 3],
            (1,): [2, 3],      # un ajeno solo en el 1 NO se deja en el medio
            (2, 0, 5): [6, 7],
        }
        for ocupados, esperado in casos.items():
            self.assertEqual(
                self.m.subtracks_para_la_cadena(self.efectos(*ocupados), 2), esperado, ocupados
            )

    def test_cadena_es_contigua_y_no_usa_los_huecos_de_abajo(self):
        libres = self.m.subtracks_para_la_cadena(self.efectos(3), 3)
        self.assertEqual(libres, [4, 5, 6])
        self.assertTrue(all(b - a == 1 for a, b in zip(libres, libres[1:])))
        self.assertNotIn(0, libres)

    def test_cadena_con_un_solo_eslabon_pendiente(self):
        # El otro ya existe (ocupa el 0) o se descarto por su archivo.
        self.assertEqual(self.m.subtracks_para_la_cadena(self.efectos(0), 1), [1])
        self.assertEqual(self.m.subtracks_para_la_cadena([], 1), [0])

    def test_cadena_sin_dato_de_subtrack_no_se_arriesga(self):
        self.assertIsNone(self.m.subtracks_para_la_cadena([{"sub": 0}, {"sub": None}], 2))

    # ---------------------------------------- efectos ajenos vs. nuestros
    def test_un_efecto_ajeno_no_hace_saltear_el_nuestro(self):
        ajeno = {
            "class": "OCIOFileTransform", "linked": True, "same_range": True,
            "file": "D:/Mi_Carpeta/mi_lut.cube", "sub": 0,
        }
        nuestro = {
            "class": "OCIOFileTransform", "linked": True, "same_range": True,
            "file": "T:/VFX-PROJA/101/PROJA_101_0010/_input/Look_Files/x.cube", "sub": 1,
        }
        self.assertIsNone(self.m.find_existing_effect([ajeno], "OCIOFileTransform"))
        self.assertIs(self.m.find_existing_effect([ajeno, nuestro], "OCIOFileTransform"), nuestro)
        self.assertIsNone(self.m.find_existing_effect([nuestro], "OCIOCDLTransform"))

    # ------------------------------------------- Node.hasError() no decide
    def test_has_error_no_saca_el_efecto_ni_lo_cuenta_como_error(self):
        class Knob:
            def __init__(self, values=()):
                self._values, self._value = list(values), None

            def values(self):
                return self._values

            def setValue(self, value):
                self._value = value

            def value(self):
                return self._value

        class Node:
            def __init__(self):
                self._knobs = {
                    "file": Knob(),
                    "working_space": Knob(ACES12),
                }

            def __getitem__(self, name):
                return self._knobs[name]

            def knobs(self):
                return self._knobs

            def hasError(self):
                return True

            def error(self):
                return True

        class Effect:
            def __init__(self):
                self._node = Node()

            def node(self):
                return self._node

            def name(self):
                return "OCIOFileTransform1"

        class Track:
            def __init__(self):
                self.quitados = []

            def createEffect(self, **kwargs):
                return Effect()

            def removeSubTrackItem(self, *args):
                self.quitados.append(args)

        class TrackItem:
            def __init__(self):
                self.track = Track()

            def parent(self):
                return self.track

        item = TrackItem()
        fallos = {}
        spec = {
            "type": "OCIOFileTransform",
            "file": "T:/VFX-PROJA/101/PROJA_101_0010/_input/Look_Files/lmt.clf",
            "cccid": None,
            "working_space": "ACES2065-1",
        }
        self.assertEqual(self.m.apply_effect(item, spec, [], 0, fallos, "PROJA_101_0010"), "creado")
        self.assertEqual(item.track.quitados, [])
        self.assertEqual(fallos, {})

    # ------------------------------------------------ CDL embebido en el .amf
    AMF_CON_CDL = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<aces:acesMetadataFile xmlns:aces="urn:ampas:aces:amf:v2.0" '
        'xmlns:cdl="urn:ASC:CDL:v1.01" version="2.0"><aces:pipeline>\n'
        '<aces:lookTransform applied="true"><aces:description>RGC</aces:description>'
        "<aces:transformId>urn:x:LMT.Academy.ReferenceGamutCompress</aces:transformId>"
        "</aces:lookTransform>\n"
        '<aces:lookTransform applied="false"><aces:cdlWorkingSpace><aces:toCdlWorkingSpace>'
        "<aces:description>ACES2065-1 to ACEScct</aces:description>"
        "<aces:transformId>urn:ampas:aces:transformId:v1.5:ACEScsc.Academy.ACES_to_ACEScct.a1.0.3"
        "</aces:transformId></aces:toCdlWorkingSpace></aces:cdlWorkingSpace>"
        "%s</aces:lookTransform>\n</aces:pipeline></aces:acesMetadataFile>\n"
    )
    SOP_SAT = (
        "<cdl:SOPNode><cdl:Slope>1.05123 1.0012 0.9021</cdl:Slope>"
        "<cdl:Offset>-0.0512 -0.02134 0.01023</cdl:Offset>"
        "<cdl:Power>0.97815 1.00342 1.02117</cdl:Power></cdl:SOPNode>"
        "<cdl:SatNode><cdl:Saturation>0.87264</cdl:Saturation></cdl:SatNode>"
    )

    def cdl(self, nombre, slope="1.0512 1.0012 0.9021", texto=None):
        if texto is None:
            texto = (
                '<ColorDecisionList xmlns="urn:ASC:CDL:v1.01"><ColorDecision>'
                '<ColorCorrection id="PROJA_0010_APLATE_V001"><SOPNode>'
                "<Slope>%s</Slope><Offset>-0.0512 -0.0213 0.0102</Offset>"
                "<Power>0.9782 1.0034 1.0212</Power></SOPNode>"
                "<SatNode><Saturation>0.8726</Saturation></SatNode>"
                "</ColorCorrection></ColorDecision></ColorDecisionList>\n" % slope
            )
        return self.write(nombre, texto)

    def plan_cdl(self, cuerpo=None):
        self.write("PROJA_0010_aPlate_v001.amf", self.AMF_CON_CDL % (self.SOP_SAT if cuerpo is None else cuerpo))
        look = self.tmp.replace("\\", "/")
        return self.m.build_effect_plan(look, "aplate"), self.m.plan_avisos(look, "aplate")

    def test_sin_cdl_usa_los_valores_del_amf(self):
        plan, avisos = self.plan_cdl()
        self.assertEqual(avisos, [])
        self.assertEqual(len(plan), 1)
        spec = plan[0]
        self.assertEqual(spec["type"], "OCIOCDLTransform")
        self.assertTrue(spec["file"].endswith(".amf"))  # lo marca como nuestro
        self.assertEqual(spec["working_space"], "ACEScct")
        self.assertEqual(spec["cdl_values"]["slope"], (1.05123, 1.0012, 0.9021))
        self.assertEqual(spec["cdl_values"]["saturation"], 0.87264)
        self.assertIn("EditRef", spec["nota"])
        self.assertTrue(self.m._apunta_al_look({"file": "T:/S/_input/Look_Files/x.amf"}))

    def test_cdl_hermano_igual_no_avisa_y_distinto_avisa(self):
        self.cdl("PROJA_0010_aPlate_v001.cdl")
        plan, _ = self.plan_cdl()
        self.assertTrue(plan[0]["file"].endswith(".cdl"))
        self.assertIsNone(plan[0]["nota"])
        self.m.reset_caches()
        self.cdl("PROJA_0010_aPlate_v001.cdl", slope="1.2 1.0012 0.9021")
        plan, _ = self.plan_cdl()
        self.assertTrue(plan[0]["file"].endswith(".cdl"))
        self.assertNotIn("cdl_values", plan[0])
        self.assertIn("different values", plan[0]["nota"])

    def test_cdl_ilegible_cae_a_los_valores_del_amf(self):
        self.cdl("PROJA_0010_aPlate_v001.cdl", texto="no es xml\n")
        plan, avisos = self.plan_cdl()
        self.assertTrue(plan[0]["file"].endswith(".amf"))
        self.assertIn("could not be read", plan[0]["nota"])
        self.assertEqual(avisos, [])

    def test_sin_cdl_ni_valores_sube_al_cartel(self):
        plan, avisos = self.plan_cdl(cuerpo="")
        self.assertEqual(plan, [])
        self.assertEqual(len(avisos), 1)
        self.assertIn("NOT created", avisos[0])

    def test_cdl_suelto_solo_gana_si_coincide_con_el_amf(self):
        self.cdl("otro_nombre.cdl")
        plan, _ = self.plan_cdl()
        self.assertTrue(plan[0]["file"].endswith("otro_nombre.cdl"))
        os.remove(os.path.join(self.tmp, "otro_nombre.cdl"))
        self.m.reset_caches()
        self.cdl("otro_plate.cdl", slope="1.2 1.0012 0.9021")
        plan, _ = self.plan_cdl()
        self.assertTrue(plan[0]["file"].endswith(".amf"))
        self.assertIn("does not match", plan[0]["nota"])

    # Un .amf como el de un grade de Resolve con dos nodos: dos CDL, un .clf de
    # corrector que no llego y el LMT del show.
    AMF_DOS_CDL = (
        '<?xml version="1.0" encoding="UTF-8"?>\n'
        '<aces:acesMetadataFile xmlns:aces="urn:ampas:aces:amf:v2.0" '
        'xmlns:cdl="urn:ASC:CDL:v1.01" version="2.0"><aces:pipeline>\n'
        '<aces:lookTransform applied="false"><cdl:SOPNode><cdl:Slope>1.1 1.1 1.1</cdl:Slope>'
        "<cdl:Offset>0 0 0</cdl:Offset><cdl:Power>1 1 1</cdl:Power></cdl:SOPNode>"
        "</aces:lookTransform>\n"
        '<aces:lookTransform applied="false"><cdl:SOPNode><cdl:Slope>0.979128 0.979128 0.979128'
        "</cdl:Slope><cdl:Offset>0.0208716 0.0208716 0.0208716</cdl:Offset>"
        "<cdl:Power>1 1 1</cdl:Power></cdl:SOPNode></aces:lookTransform>\n"
        '<aces:lookTransform applied="false"><aces:file>Corrector_ClipGraph_4.clf</aces:file>'
        "</aces:lookTransform>\n"
        '<aces:lookTransform applied="false"><aces:file>show_lmt_acesap0_linear.clf</aces:file>'
        "</aces:lookTransform>\n</aces:pipeline></aces:acesMetadataFile>\n"
    )

    def cdl_id(self, nombre, cc_id, slope, offset):
        texto = (
            '<ColorDecisionList xmlns="urn:ASC:CDL:v1.01"><ColorDecision>'
            '<ColorCorrection id="%s"><SOPNode><Slope>%s</Slope><Offset>%s</Offset>'
            "<Power>1 1 1</Power></SOPNode></ColorCorrection></ColorDecision>"
            "</ColorDecisionList>\n" % (cc_id, slope, offset)
        )
        return self.write(nombre, texto)

    def test_dos_cdl_cada_uno_con_su_archivo_y_clf_faltante_avisa(self):
        self.write("PROJA_0010_aPlate_v001.amf", self.AMF_DOS_CDL)
        # El '_02' tiene los valores del PRIMER CDL: manda la coincidencia de
        # valores, no el orden de los nombres.
        self.cdl_id("PROJA_0010_aPlate_v001.cdl", "B", "0.9791 0.9791 0.9791", "0.0209 0.0209 0.0209")
        self.cdl_id("PROJA_0010_aPlate_v001_02.cdl", "A", "1.1 1.1 1.1", "0 0 0")
        self.write("show_lmt_acesap0_linear.clf", "<ProcessList/>\n")
        look = self.tmp.replace("\\", "/")
        plan = self.m.build_effect_plan(look, "aplate")
        avisos = self.m.plan_avisos(look, "aplate")
        self.assertEqual(
            [(s["type"], os.path.basename(s["file"]), s.get("cccid")) for s in plan],
            [
                ("OCIOCDLTransform", "PROJA_0010_aPlate_v001_02.cdl", "A"),
                ("OCIOCDLTransform", "PROJA_0010_aPlate_v001.cdl", "B"),
                ("OCIOFileTransform", "show_lmt_acesap0_linear.clf", None),
            ],
        )
        self.assertEqual(len(avisos), 1)
        self.assertEqual(avisos[0]["rotulo"], "Missing file")
        self.assertEqual(avisos[0]["dato"], "Corrector_ClipGraph_4.clf")
        self.assertNotIn(".amf", avisos[0]["dato"])

    def test_clf_faltante_usa_el_unico_que_el_amf_no_nombra(self):
        self.write("PROJA_0010_aPlate_v001.amf", self.AMF_DOS_CDL)
        self.write("show_lmt_acesap0_linear.clf", "<ProcessList/>\n")
        self.write("corrector_renombrado.clf", "<ProcessList/>\n")
        look = self.tmp.replace("\\", "/")
        plan = self.m.build_effect_plan(look, "aplate")
        lmts = [s for s in plan if s["type"] == "OCIOFileTransform"]
        self.assertEqual(
            [os.path.basename(s["file"]) for s in lmts],
            ["corrector_renombrado.clf", "show_lmt_acesap0_linear.clf"],
        )
        self.assertIn("was used instead", lmts[0]["nota"])
        self.assertIsNone(lmts[1]["nota"])
        # Con dos candidatos no se adivina: el paso no se crea y se avisa.
        self.m.reset_caches()
        self.write("otro.clf", "<ProcessList/>\n")
        self.m.build_effect_plan(look, "aplate")
        self.assertEqual(self.m.plan_avisos(look, "aplate")[0]["rotulo"], "Missing file")

    def test_cartel_agrupa_por_shot_y_el_log_es_texto_plano(self):
        fallos = {}
        faltante = self.m.aviso_estructurado("Missing file", "x.clf", "Not here.\nRun again.")
        self.m._anotar_fallo(fallos, "PROJA_0010", faltante)
        self.m._anotar_fallo(fallos, "PROJA_0010", faltante)  # no se repite
        self.m._anotar_fallo(fallos, "PROJA_0010", "no .cdl in Look_Files")
        self.assertEqual(len(fallos["PROJA_0010"]), 2)
        tipo, cabecera, pie = self.m._contenido_cartel(fallos, {})
        self.assertEqual(tipo, "warning")
        texto = self.m._texto_cartel(cabecera, fallos, {}, pie)
        self.assertIn("PROJA_0010  -  Missing file: x.clf - Not here. Run again.", texto)
        self.assertNotIn("<", texto.replace("<shot>", ""))
        html = self.m._html_cartel(cabecera, fallos, {"PROJA_0020": ["nota"]}, pie)
        self.assertIn("Also note:", html)
        self.assertIn("Not here.<br>Run again.", html)
        self.assertIn("&lt;shot&gt;", html)
        tipo, _, pie = self.m._contenido_cartel({}, {"PROJA_0020": ["nota"]})
        self.assertEqual((tipo, pie), ("info", None))

    def test_ya_estaba_por_archivo_con_dos_cdl(self):
        look = "T:/S/_input/Look_Files/"
        efectos = [{
            "class": "OCIOCDLTransform", "linked": True, "same_range": True,
            "file": look + "a_v001.cdl",
        }]
        primero = {"type": "OCIOCDLTransform", "file": look + "a_v001.cdl", "_por_archivo": True}
        segundo = {"type": "OCIOCDLTransform", "file": look + "a_v001_02.cdl", "_por_archivo": True}
        self.assertIs(self.m._ya_esta(efectos, primero), efectos[0])
        self.assertIsNone(self.m._ya_esta(efectos, segundo))
        # Con un solo CDL en el plan sigue alcanzando el tipo.
        self.assertIs(self.m._ya_esta(efectos, dict(segundo, _por_archivo=False)), efectos[0])

    def test_read_embedded_cdl_saturacion_opcional_y_nan(self):
        sin_sat = self.SOP_SAT.split("<cdl:SatNode>")[0]
        plan, _ = self.plan_cdl(cuerpo=sin_sat)
        self.assertEqual(plan[0]["cdl_values"]["saturation"], 1.0)
        self.m.reset_caches()
        plan, avisos = self.plan_cdl(cuerpo=self.SOP_SAT.replace("0.9021", "nan"))
        self.assertEqual(plan, [])
        self.assertEqual(len(avisos), 1)

    def test_configure_cdl_embebido_relee_los_knobs(self):
        class Knob:
            def __init__(self, value=None, values=()):
                self._value, self._values = value, list(values)

            def setValue(self, value):
                self._value = value

            def value(self):
                return self._value

            def values(self):
                return self._values

        class Node:
            def __init__(self, pisa_slope=False):
                # Un knob de color en su default devuelve un numero suelto.
                self._knobs = {
                    "read_from_file": Knob(True), "file": Knob(""), "slope": Knob(1.0),
                    "offset": Knob(0.0), "power": Knob(1.0), "saturation": Knob(1.0),
                    "working_space": Knob(values=ACES12),
                }
                if pisa_slope:
                    self._knobs["slope"].setValue = lambda v: None

            def __getitem__(self, name):
                return self._knobs[name]

        valores = {
            "slope": (1.05123, 1.0012, 0.9021), "offset": (-0.0512, -0.02134, 0.01023),
            "power": (0.97815, 1.00342, 1.02117), "saturation": 0.87264,
        }
        spec = {
            "type": "OCIOCDLTransform", "file": "T:/S/_input/Look_Files/x.amf",
            "cdl_values": valores, "cccid": None, "working_space": "ACEScct",
        }
        node = Node()
        self.assertEqual(self.m.configure_effect_node(node, spec), (True, None))
        self.assertFalse(node["read_from_file"].value())
        self.assertEqual(node["working_space"].value(), "ACES - ACEScct")
        # Un knob que no toma el valor queda en identidad: tiene que ser error.
        ok, motivo = self.m.configure_effect_node(Node(pisa_slope=True), spec)
        self.assertFalse(ok)
        self.assertIn("CDL values", motivo)


if __name__ == "__main__":
    unittest.main()
