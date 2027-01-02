"""LGA BurnIn sin Nuke: el motor TCL de verdad (con el tcl84.dll que trae Nuke, sin abrirlo) contra un Nuke falso.

La posicion de cada campo se recalcula leyendo el mensaje caracter por caracter, con el redondeo de Text2, y se compara
con LGA_NKS_BurnIn_Layout.compute(), que es la geometria del efecto anterior."""
import atexit
import contextlib
import ctypes
import glob
import importlib
import io
import itertools
import json
import math
import os
import re
import struct
import sys
import types
import unittest
from pathlib import Path
from unittest import mock

ROOT = Path(__file__).resolve().parents[1]
PACK = ROOT / "LGA_NKS_BurnIn_py"
FONTS = ROOT / "LGA_NKS_Shared" / "fonts"
DLLS = sorted(glob.glob("C:/Program Files/Nuke*/tcl84.dll"))
MODULES = ("Fast", "Effect", "Logic", "Layout", "Config")


class Tcl:
    """Un interprete de TCL 8.4 con los comandos de Nuke que usa el motor (metadata, frame)."""

    def __init__(self):
        t = self.t = ctypes.CDLL(DLLS[-1])
        t.Tcl_CreateInterp.restype = ctypes.c_void_p
        t.Tcl_GetStringResult.restype = ctypes.c_char_p
        t.Tcl_GetStringResult.argtypes = [ctypes.c_void_p]
        t.Tcl_Eval.argtypes = [ctypes.c_void_p, ctypes.c_char_p]
        t.Tcl_FindExecutable(None)
        self.i = t.Tcl_CreateInterp()
        self.calls = 0
        self('proc frame {} { return $::_frame }; set ::_frame 0; array set ::_m {}')
        self('proc metadata {k} { if {$k eq "keys"} { return [array names ::_m] }; '
             'if {[info exists ::_m($k)]} { return $::_m($k) }; return "" }')

    def __call__(self, *words):
        self.calls += 1
        code = self.t.Tcl_Eval(self.i, " ".join(words).encode("utf-8"))
        out = self.t.Tcl_GetStringResult(self.i).decode("utf-8")
        if code:
            raise RuntimeError(out)
        return out or None


class Knob:
    def __init__(self, value):
        self.v, self.writes = value, 0

    def value(self, i=None):
        return self.v if i is None else (self.v[i] if isinstance(self.v, (list, tuple)) else self.v)

    getValue = value

    def getText(self):
        return self.v

    def toScript(self):
        return self.v if isinstance(self.v, str) else "{{ %s : %s : x.ttf : 0 }}" % tuple(self.v)

    def setValue(self, *value):
        self.v = value[0] if len(value) == 1 else value
        self.writes += 1

    fromScript = setValue


class Node(dict):
    def node(self, name):
        return self.inner[name]

    def knobs(self):
        return self

    def name(self):
        return "LGA_BurnIn1"

    fullName = name

    def writes(self):
        return sum(k.writes for k in self.values()) + sum(k.writes for n in self.inner.values() for k in n.values())


def gizmo(**knobs):
    g = Node({k: Knob(v) for k, v in dict(
        bi_layout="", bi_size=1, bi_bg_mode=0, bi_labels=False, bi_weight="SemiBold", bi_text_pad=28.0, bi_bg_radius=29.0,
        bi_custom1_text="", bi_custom2_text="", bi_mask_aspect=0.0, bi_pm="", bi_rev=0.0, bi_color=1.0, bi_opacity=1.0,
        bi_bg_color=[0.0, 0.0, 0.0, 1.0], bi_bg_opacity=0.79).items()})
    g.inner = {"BI_" + capa + lado: Node({k: Knob(v) for k, v in dict(
        disable=False, global_font_scale=0.5, leading=0.0, box=(0.0, 0.0, 1.0, 1.0), font=("x", "y"), opacity=1.0,
        color=[1.0] * 4, enable_shadows=False, shadow_distance=0.0, shadow_softness=0.0, group_animations="",
        animation_layers="{1 11 1024 778 0 0 1 1 0 0 0 0}").items()})
        for capa in ("Back", "Text", "Red") for lado in ("", "_L", "_R", "_T")}
    g.inner["Input1"] = Node()
    g.inner["Input1"].metadata = lambda k=None: {} if k is None else None
    for n in g.inner.values():
        n.inner = {}
    for k, v in knobs.items():
        g[k].v = v
    return g


class Clip:
    def __init__(self, name, cs="ACES", tc=86400):
        self.n, self.cs, self.tc = name, cs, tc

    name = lambda self: self.n
    sourceMediaColourTransform = lambda self: self.cs
    timecodeStart = lambda self: self.tc


class Item:
    def __init__(self, clip, a, z):
        self.c, self.a, self.z = clip, a, z

    source = lambda self: self.c
    timelineIn = lambda self: self.a
    timelineOut = lambda self: self.z
    sourceIn = lambda self: 0
    playbackSpeed = lambda self: 1.0


class Track:
    def __init__(self, name, *items):
        self.n, self.i = name, items

    name = lambda self: self.n
    items = lambda self: self.i


class Seq:
    def __init__(self, guid, *tracks):
        self.g, self.t, self.reads = guid, tracks, 0

    guid = lambda self: self.g

    def videoTracks(self):
        self.reads += 1
        return self.t


GIZMO = (PACK / "LGA_BurnIn.gizmo").read_text(encoding="utf-8")
# {capa: expresion del mensaje}, sin el escapado del archivo de Nuke
MESSAGES = {int(re.search(r"lga_bi (\d+)", m).group(1)): re.sub(r"\\(.)", r"\1", m)
            for m in re.findall(r'^  message "(.*)"$', GIZMO, re.M)}

META = {"hiero/clip": "PROJA_010_0010_comp_v001", "input/filename": "C:/x/PROJA_010_0010_comp_v001_1051.exr",
        "input/width": 3840, "input/height": 2160, "input/frame": 1051, "input/timecode": "01:00:00:10",
        "input/frame_rate": 24, "input/mtime": "2027-01-01 10:20:30", "exr/compressionName": "DWAA",
        "exr/dwaCompressionLevel": 60, "hiero/sequence/frame_rate": 24}


@unittest.skipUnless(DLLS, "sin tcl84.dll: hace falta un Nuke instalado")
class Base(unittest.TestCase):
    def setUp(self):
        self.tcl = Tcl()
        fonts = [("LGA BurnIn Back", "Regular", "")] + [("LGA BurnIn Text", s, "") for s in ("Regular", "SemiBold", "Bold")]
        self.hooks, self.nodes, self.env = {}, [], {"studio": True, "hiero": False}
        self.nuke = types.SimpleNamespace(
            tcl=self.tcl, getFonts=lambda: self.fonts, env=self.env, allNodes=lambda _c, recurseGroups: self.nodes,
            addBeforeRender=lambda f: self.hooks.update(render=f), addOnScriptLoad=lambda f: self.hooks.update(load=f),
            addKnobChanged=lambda f, nodeClass: self.hooks.update(knob=f),
            addAfterRender=lambda f: self.hooks.update(after=f))
        self.fonts = fonts
        names = ["LGA_NKS_BurnIn_" + m for m in MODULES]
        patch = mock.patch.dict(sys.modules, {"nuke": self.nuke})
        patch.start()
        self.addCleanup(patch.stop)
        sys.path.insert(0, str(PACK))
        self.addCleanup(sys.path.remove, str(PACK))
        for n in names:
            sys.modules.pop(n, None)
        self.fast, self.effect, self.logic, self.layout, self.config = (importlib.import_module(n) for n in names)
        self.log = []
        self.logic._log = self.log.append
        self.cfg = self.config.resolve({}, None, None)[0]
        self.logic.get_config = lambda name: self.cfg
        self.metrics = json.loads((PACK / "LGA_NKS_BurnIn_Fast.json").read_text(encoding="utf-8"))["m"]

    def table(self, seq, **how):
        return self.fast.tablas(seq, **how)[0]

    def sync(self, g, seq, releer=True, fmt=(3840, 2160)):
        """Lo que hace el registro despues de una edicion. True si el efecto se vuelve a dibujar."""
        table, parts = self.fast.tablas(seq, releer, self.fast.tabla_de(g))
        return self.fast.aplica(g, fmt, table, partes=parts)

    def shown(self, g, frame=50, size=50, **over):
        """Textos del cuadro, sin y con rojo, como los pide Nuke: sin vaciar lo que el motor guarda del anterior."""
        m = dict(META, **{k.replace("__", "/"): v for k, v in over.items()})
        self.tcl("array unset ::_m; array set ::_m {%s}; set ::_frame %d" % (
            " ".join("%s %s" % (self.fast.tq(k), self.fast.tq(v)) for k, v in m.items() if v is not None), frame))
        return [self.inks(g, layer, size) for layer in (0, 2)]

    def errors(self):
        return [m for m in self.log if m.startswith("ERROR")]

    def meta(self, frame=50, **over):
        m = dict(META, **{k.replace("__", "/"): v for k, v in over.items()})
        self.tcl("array unset ::lga_bm k; array unset ::_m; array set ::_m {%s}; set ::_frame %d" % (
            " ".join("%s %s" % (self.fast.tq(k), self.fast.tq(v)) for k, v in m.items() if v is not None), frame))
        return m

    def message(self, g, layer):
        """Lo que escribe el Text2 de esa capa: la expresion del gizmo, evaluada por TCL."""
        self.tcl("proc value {k} { return $::_v($k) }; array set ::_v {parent.bi_pm %s parent.bi_rev %s}" % (
            self.fast.tq(g["bi_pm"].v), g["bi_rev"].v))
        return self.tcl("subst {%s}" % MESSAGES[layer]) or ""

    def inks(self, g, layer, size=50):
        """Textos de una capa: primero el bloque de arriba y despues el principal."""
        return [t[1] for j in (9, 0) for t in self.pen(self.message(g, j + layer), "SemiBold", size)]

    def pen(self, message, style, size):
        """[(renglon, texto, x de la tinta, ancho de la tinta)] de un mensaje, como lo ubica Text2."""
        out = []
        for row, line in enumerate(message.split("\n")):
            x, run, start, prev = 0, "", 0, None
            for ch in line + "\0":
                u = ord(ch)
                plain = 32 <= u < 0xE000
                if not plain and run.strip():
                    first, last = (self.metrics[style][str(ord(c))] for c in (run[0], run[-1]))
                    out.append((row, run, start + first[1] * size / 2048.0,
                                x - start - (first[1] + last[2]) * size / 2048.0))
                if not plain:
                    run = ""
                if plain:
                    if not run:
                        start = x
                    run += ch
                    x += math.floor(self.metrics[style][str(u)][0] * size / 2048.0 + 0.5)
                elif 0xE000 <= u < 0xE020:
                    x += math.floor((1 << (u & 15)) * size / 2048.0 + 0.5)
                elif u == 0xE020:
                    v = (1 << (ord(prev) - 0xE030)) * size / 2048.0
                    x += math.floor(0.5 - (v * size / 25.0 if size < 25 else v))
                prev = ch
        return out


class Draw(Base):
    def rects(self, g, fmt, texts):
        """Geometria del efecto anterior, con las medidas de la fuente."""
        L = self.layout
        arr = L.active(L.parse(g["bi_layout"].v))
        fs = max(8, int(round(L.SIZE_FRACTIONS[g["bi_size"].v][1] * fmt[1])))
        pad, widths = g["bi_text_pad"].v, {}
        for f in L.visible_fields(arr):
            m = [self.metrics[g["bi_weight"].v][str(ord("0" if c.isdigit() else c))] for c in texts[f]]
            widths[f] = (sum(a for a, _l, _r in m) - m[0][1] - m[-1][2]) * fs / 2048.0 + 2 * pad
        inset = L.mask_inset(g["bi_mask_aspect"].v, *fmt)
        return L.compute(arr, widths, fmt[0], fmt[1], fs, pad, inset)[0], fs

    def test_every_field_lands_where_the_old_geometry_put_it(self):
        L = self.layout
        texts = {"clip": META["hiero/clip"], "cspace": "ACES", "res": "3840x2160", "frame": "1051", "tc": "01:00:00:10",
                 "fps": "24 fps", "track": "_comp_", "date": "2027-01-01", "codec": "DWAA 60", "custom1": "Uno", "custom2": "Dos"}
        clip = Clip(META["hiero/clip"])
        table = self.table(Seq("a", Track("_comp_", Item(clip, 0, 99))))
        cases = itertools.product([p for p, _n in L.PRESETS], (0, 1, 2), (0, 1, 2), ("Regular", "SemiBold", "Bold"),
                                  ((3840, 2160), (1920, 1080), (2048, 858)), (0.0, 1.5, 2.39))
        for preset, mode, size, weight, fmt, mask in list(cases)[::7]:
            state = L.default_state()
            state["preset"] = preset
            arr = L.active(state)
            for field, slot in (("track", "tl"), ("date", "tl"), ("custom1", "tc"), ("custom2", "mr")):
                L.move_to(arr, field, slot)
            g = gizmo(bi_layout=L.dump(state), bi_bg_mode=mode, bi_size=size, bi_weight=weight, bi_mask_aspect=mask,
                      bi_custom1_text="Uno", bi_custom2_text="Dos")
            self.assertTrue(self.fast.aplica(g, fmt, table))
            self.meta()
            rects, fs = self.rects(g, fmt, texts)
            found = {}
            for j, side in enumerate(("", "_L", "_R", "_T")):
                node = g.inner["BI_Text" + side]
                if node["disable"].v:
                    continue
                step = fs * (node["leading"].v + 1.0)
                for message in (self.message(g, 3 * j), self.message(g, 3 * j + 2)):
                    for row, text, x, w in self.pen(message, weight, fs):
                        y = node["box"].v[1] - g["bi_text_pad"].v + 0.2 * fs + (message.count("\n") - row) * step
                        found[text.strip()] = (x, y, w)
            self.assertIsNone(self.tcl("set ::lga_bm(err)"))
            for field, rect in rects.items():
                x, y, w = found[texts[field]]
                where = (preset, mode, size, weight, fmt, mask, field)
                self.assertAlmostEqual(x, rect[0] + g["bi_text_pad"].v, delta=2.0 + len(texts[field]) * 0.5, msg=where)
                # Lo de arriba y lo de abajo van en bloques separados, con el interlineado exacto. Con campos derechos en los
                # costados, o franjas ahi, comparten una grilla que puede diferir hasta 1,5 % del ideal por linea.
                sides = [s for s in ("ml", "mr") if arr["slots"][s]]
                shared = sides and (arr["sides"] != "rotated" or mode == 1)
                lines = max([len(arr["slots"][s]) for s in L.SLOTS if arr["slots"][s]] or [1])
                drift = 0.015 * (lines - 1) * L.line_height(fs, 28.0) * 1.1 if shared else 0.0
                self.assertAlmostEqual(y, rect[1], delta=1.5 + drift, msg=where)

    def test_mismatches_go_to_the_red_layer(self):
        plate, comp = Clip("plate", tc=86400), Clip(META["hiero/clip"])
        table = self.table(Seq("a", Track("aPlate", Item(plate, 40, 99)), Track("_comp_", Item(comp, 0, 99))))
        g = gizmo()
        self.fast.aplica(g, (3840, 2160), table)

        def red(frame=50, **over):
            self.meta(frame, **over)
            return sorted(self.inks(g, 2))

        self.assertEqual(red(), [])
        self.assertEqual(red(input__width=1920, input__height=1080), ["1920x1080"])
        self.assertEqual(red(input__width=1920, input__height=1080, input__filename="C:/x/a.mov"), [])
        self.assertEqual(red(input__frame_rate=25), ["01:00:00:10", "25 fps"])
        self.assertEqual(red(input__timecode="01:00:00:11"), ["01:00:00:11"])
        self.assertEqual(red(30, input__timecode="01:00:00:11"), [], "sin aPlate en ese frame no compara")
        self.assertEqual(red(input__timecode=None), [])
        self.assertEqual(red(hiero__sequence__frame_rate=30), ["24 fps"])
        self.assertEqual(red(hiero__sequence__frame_rate=24.01), ["24 fps"])
        # La capa roja pinta de rojo, con el nivel y la opacidad del color elegido.
        g["bi_color"].v = [0.8, 0.7, 0.6, 1.0]
        self.fast.aplica(g, (3840, 2160))
        for red_node in ("BI_Red", "BI_Red_T"):
            self.assertEqual(tuple(g.inner[red_node]["color"].v), (0.8, 0.0, 0.0, 1.0))
        self.assertEqual(list(g.inner["BI_Text"]["color"].v), [0.8, 0.7, 0.6, 1.0])

    def test_one_bad_value_only_empties_its_field(self):
        plate, comp = Clip("plate"), Clip(META["hiero/clip"])
        seq = Seq("a", Track("aPlate", Item(plate, 0, 99)), Track("_comp_", Item(comp, 0, 99)))
        g = gizmo()
        self.sync(g, seq)

        def texts(layer, **over):
            self.meta(**over)
            return set(self.inks(g, layer))

        self.assertEqual(texts(2), {"01:00:00:10"}, "la tabla esta: el TC no coincide")
        full = texts(0) | texts(2)
        for key, field in (("input__frame_rate", "24 fps"), ("input__width", "3840x2160"), ("input__height", "3840x2160"),
                           ("input__timecode", "01:00:00:10"), ("hiero__sequence__frame_rate", None)):
            for bad in (None, "abc", "24/1", "1 2"):
                with self.subTest(key, bad=bad):
                    shown, red = texts(0, **{key: bad}), texts(2, **{key: bad})
                    self.assertLessEqual(full - {field}, shown | red)
                    self.assertLessEqual(red, {"01:00:00:10"})
                    if key in ("input__frame_rate", "input__timecode"):
                        self.assertEqual(red, set(), "ante la duda, sin rojo")
                    self.assertTrue(self.message(g, 1).strip())
                    self.fast.novedades()
        self.assertEqual(self.errors(), [], "un dato ausente o ilegible no es un error")

    def test_exported_script_takes_the_track_from_the_metadata(self):
        state = self.layout.default_state()
        self.layout.move_to(self.layout.active(state), "track", "tl")
        g = gizmo(bi_layout=self.layout.dump(state), bi_labels=True, bi_pm="0123456789.0123456789")
        self.fast.aplica(g, (3840, 2160))
        self.meta(hiero__track="_comp_")
        self.assertIn("Track: _comp_", self.inks(g, 0))
        self.assertIsNone(self.tcl("set ::lga_bm(err)"))

    def test_python_is_not_called_while_drawing(self):
        g = gizmo()
        self.fast.aplica(g, (3840, 2160))
        code = (PACK / "LGA_NKS_BurnIn_Fast.tcl").read_text(encoding="utf-8")
        giz = (PACK / "LGA_BurnIn.gizmo").read_text(encoding="utf-8")
        self.assertNotIn("[python", code)
        self.assertNotIn("python", giz.split(" Text2 {", 1)[1])
        self.assertEqual(giz.count(" Text2 {"), 12)
        self.assertNotIn("BlinkScript {", giz)
        nodes = {re.search(r"^  name (\S+)", n, re.M).group(1): n for n in giz.split(" Text2 {")[1:]}
        layers = {"BI_" + capa + suf: 3 * j + i for j, suf in enumerate(self.fast.LIENZOS)
                  for i, capa in enumerate(("Text", "Back", "Red"))}
        self.assertEqual({n: int(re.search(r"lga_bi (\d+)", t).group(1)) for n, t in nodes.items()}, layers)
        self.assertEqual(set(gizmo().inner) - {"Input1"}, set(layers), "los nodos de la prueba son los del archivo")
        # bbox borra todo lo que cae fuera de la entrada; format recorta la imagen mas grande que el formato.
        self.assertEqual({re.search(r"^  cliptype (\S+)", t, re.M).group(1) for t in nodes.values()}, {"union"})
        self.assertLess(max(map(ord, code)), 0x10000)
        built = int(self.tcl("set ::lga_bm(n)"))
        self.meta()
        for layer in range(12):
            self.message(g, layer)
        self.assertEqual(int(self.tcl("set ::lga_bm(n)")), built + 1, "un solo armado por cuadro")

    def test_custom_text(self):
        for typed, shown in (("Lega [x] $5 {a}", "Lega [x] $5 {a}"), ("TC [metadata input/timecode]", "TC 01:00:00:10"),
                             ("$HOME \\ \"ñ\"", "$HOME \\ \"ñ\""),
                             ("C:\\new [metadata input/timecode]", "C:\\new 01:00:00:10"),
                             ("a\nb", "a b"), ("[string repeat \"a\n\" 2]z", "a a z")):
            state = self.layout.default_state()
            self.layout.move_to(self.layout.active(state), "custom1", "tl")
            g = gizmo(bi_layout=self.layout.dump(state), bi_custom1_text=typed)
            self.fast.aplica(g, (3840, 2160))
            self.meta()
            self.assertIn(shown, self.inks(g, 0))

    def test_band_covers_the_edges_with_glyphs_tcl_can_write(self):
        g = gizmo(bi_bg_mode=1)
        self.fast.aplica(g, (3840, 2160))
        self.meta()
        top, bottom = (self.message(g, j).split("\n") for j in (10, 1))
        used = {ord(c) for row in top + bottom for c in row} - {32}
        has = lambda row, a: any(a <= ord(c) < a + 0x400 for c in row)  # 0xE400 crece hacia abajo, 0xE800 hacia arriba
        self.assertTrue(has(top[0], 0xE800) and has(bottom[-1], 0xE400), "la barra de arriba y la de abajo llegan al borde")
        self.assertTrue(any(has(r, 0xE400) for r in top) and any(has(r, 0xE800) for r in bottom))
        wide = math.floor(8192 * 92 / 2048.0 + 0.5)
        for row in (top[0], bottom[-1]):
            self.assertGreaterEqual(sum(ord(c) >= 0xE400 for c in row) * wide, 3840 + 12)
        self.assertLessEqual(used, cmap(FONTS / "LGA_BurnIn_Back.ttf"))

    def test_band_draws_each_bar_once_in_its_own_block(self):
        for up, down in ((3, 1), (1, 3), (2, 2)):  # renglones de arriba y de abajo
            state = self.layout.default_state()
            arr = self.layout.active(state)
            fields = ["clip", "tc", "frame", "fps"]
            for f in self.layout.visible_fields(arr):
                if f not in fields:
                    self.layout.move_to(arr, f, "off")
            for i, f in enumerate(fields):
                self.layout.move_to(arr, f, "tl" if i < up else "bl")
            g = gizmo(bi_bg_mode=1, bi_layout=self.layout.dump(state))
            self.fast.aplica(g, (3840, 2160))
            self.meta()
            for suf, text, back, lines in (("_T", 9, 10, up), ("", 0, 1, down)):
                with self.subTest(up=up, down=down, block=suf or "abajo"):
                    rows = self.message(g, back).split("\n")
                    self.assertEqual(len(rows), 2 * lines - 1, "medio paso por renglon")
                    self.assertEqual(len(self.message(g, text).split("\n")), len(rows), "la misma grilla que su texto")
                    edges = [i for i, row in enumerate(rows) for a in (0xE400, 0xE800) if any(a <= ord(c) < a + 0x400 for c in row)]
                    self.assertEqual(edges, [0, len(rows) - 1], "los dos bordes de su franja, una vez cada uno")
                    node = g.inner["BI_Back" + suf]
                    self.assertFalse(node["disable"].v)
                    self.assertLess(node["leading"].v, 0.0, "los renglones del fondo se tocan")


class Changes(Base):
    def test_second_apply_writes_nothing(self):
        g = gizmo()
        self.assertTrue(self.fast.aplica(g, (3840, 2160)))
        before = g.writes()
        self.assertFalse(self.fast.aplica(g, (3840, 2160)))
        self.assertEqual(g.writes(), before)
        rev = g["bi_rev"].v
        g["bi_bg_opacity"].v = 0.5
        self.assertTrue(self.fast.aplica(g, (3840, 2160)))
        self.assertEqual((g.writes(), g["bi_rev"].v), (before + 3, rev + 1), "la opacidad de los dos bloques y un solo aviso")
        g["bi_labels"].v = True
        self.assertTrue(self.fast.aplica(g, (3840, 2160)))
        self.assertEqual((g.writes(), g["bi_rev"].v), (before + 4, rev + 1), "bi_pm ya avisa")
        self.assertTrue(self.fast.aplica(g, (3840, 2160), forzar=True))
        self.assertEqual(g["bi_rev"].v, rev + 2)
        self.assertTrue(self.fast.aplica(g, (1920, 1080)))

    def reopen(self, g):
        """Nuke cerrado y vuelto a abrir con el efecto guardado."""
        saved, shot = g["bi_pm"].v, g["bi_layout"].v
        self.setUp()
        return gizmo(bi_pm=saved, bi_layout=shot, bi_rev=g["bi_rev"].v)

    def test_saved_project_is_written_again_only_if_it_was_drawn_without_its_data(self):
        seq = Seq("a", Track("_comp_", Item(Clip(META["hiero/clip"]), 0, 99)))
        g = gizmo()
        self.sync(g, seq)
        for drawn in (False, True):
            with self.subTest(drawn=drawn):
                g = self.reopen(g)
                self.fast.asegura_tcl()
                if drawn:
                    self.meta()
                    self.assertEqual(self.message(g, 0).strip(), "")
                    self.assertEqual(self.fast.novedades(), (0, True))
                self.effect.setup(g)
                pm, rev = g["bi_pm"].writes, g["bi_rev"].v
                self.assertEqual(pm, 0)
                if drawn:
                    self.meta()
                    self.message(g, 0)  # con configuracion y sin tabla
                self.sync(g, seq)
                self.assertEqual((g["bi_pm"].writes, g["bi_rev"].v - rev), (0, int(drawn)))
                self.meta()
                self.assertIn("ACES", self.message(g, 0))
                self.assertFalse(self.sync(g, seq))

    def test_drawn_before_its_configuration(self):
        g = gizmo()
        self.fast.aplica(g, (3840, 2160))
        name = "::lga_bc_" + g["bi_pm"].v
        saved = self.tcl("array get " + name)
        self.tcl("array unset %s; array unset ::lga_bm k" % name)
        self.assertEqual(self.shown(g)[0], [])
        self.tcl("array set %s {%s}" % (name, saved))
        self.assertTrue(self.fast.aplica(g, (3840, 2160)))
        self.assertIn("DWAA 60", self.shown(g)[0])
        self.assertFalse(self.fast.aplica(g, (3840, 2160)))

    def test_two_equal_effects_drawn_too_early_are_both_drawn_again(self):
        seq = Seq("a", Track("_comp_", Item(Clip(META["hiero/clip"]), 0, 99)))
        first = gizmo()
        self.sync(first, seq)
        a = self.reopen(first)
        b = gizmo(bi_pm=a["bi_pm"].v, bi_rev=a["bi_rev"].v)
        self.fast.aplica(a, (3840, 2160)), self.fast.aplica(b, (3840, 2160))
        self.meta()
        self.message(a, 0)
        (table, parts), before = self.fast.tablas(seq, True, self.fast.tabla_de(a)), (a["bi_rev"].v, b["bi_rev"].v)
        for g in (a, b):
            self.fast.aplica(g, (3840, 2160), table, partes=parts)
        self.assertEqual((a["bi_rev"].v, b["bi_rev"].v), (before[0] + 1, before[1] + 1))

    def test_a_project_of_the_previous_gizmo(self):
        for old in ("2160 {} {a b} {\ue000\ue100}", "a(b) [exit] x{", "1234567890", "x.y"):
            g = gizmo(bi_pm=old)
            self.fast.asegura_tcl()
            self.meta()
            self.assertEqual(self.message(g, 0).strip(), "")
            self.effect.setup(g)
            self.assertRegex(g["bi_pm"].v, r"^[0-9a-f]{10}$")
            self.meta()
            self.assertIn("DWAA 60", self.message(g, 0))

    def test_a_frame_never_shows_the_data_of_another(self):
        g = gizmo()
        self.fast.aplica(g, (3840, 2160))
        m = self.meta(50)

        def shown(frame, **over):  # cambia el cuadro sin vaciar lo guardado, como Nuke
            new = dict(m, **{k.replace("__", "/"): v for k, v in over.items()})
            self.tcl("array set ::_m {%s}; set ::_frame %d" % (
                " ".join("%s %s" % (self.fast.tq(k), self.fast.tq(v)) for k, v in new.items()), frame))
            return " ".join(self.inks(g, 0) + self.inks(g, 2))

        for frame, one in ((50, {"input__filename": "C:/x/otro.exr"}), (50, {"input__frame": 7}), (51, {})):
            with self.subTest(frame=frame, **one):
                self.assertIn("01:00:00:10", shown(50))
                self.assertIn("02:02:02:02", shown(frame, input__timecode="02:02:02:02", **one))

    def test_rotated_sides_and_back_font(self):
        state = self.layout.default_state()
        state["preset"] = "edge"
        g = gizmo(bi_layout=self.layout.dump(state))
        self.fast.aplica(g, (3840, 2160))
        for side, angle in (("_L", 90.0), ("_R", 270.0)):
            if not g.inner["BI_Text" + side]["disable"].v:
                for layer in ("Back", "Text", "Red"):
                    n = g.inner["BI_" + layer + side]
                    self.assertEqual(self.fast.blob_nums(n["animation_layers"].v)[10], angle)
                    self.assertIn("selected: 0", n["group_animations"].v)
        self.assertFalse(all(g.inner["BI_Text" + s]["disable"].v for s in ("_L", "_R")))
        for name, n in g.inner.items():
            if name != "Input1" and not n["disable"].v:
                self.assertEqual(n["font"].v, ("LGA BurnIn Back", "Regular") if "Back" in name else ("LGA BurnIn Text", "SemiBold"))

    def full(self, **knobs):
        """Efecto con Track a la vista."""
        state = self.layout.default_state()
        self.layout.move_to(self.layout.active(state), "track", "tl")
        return gizmo(bi_layout=self.layout.dump(state), **knobs)

    def test_each_effect_draws_with_its_own_table(self):
        name = META["hiero/clip"]
        clip_a, clip_b = Clip(name, "ACES"), Clip(name, "Rec709")
        a, b = Seq("a", Track("_comp_", Item(clip_a, 0, 99))), Seq("b", Track("edit", Item(clip_b, 0, 99)))
        ga, gb = self.full(), self.full()

        def shown(g):
            return sorted(t for t in self.shown(g)[0] if t in ("ACES", "Rec709", "Linear", "_comp_", "edit"))

        self.sync(ga, a), self.sync(gb, b)
        self.assertEqual((shown(ga), shown(gb)), (["ACES", "_comp_"], ["Rec709", "edit"]))
        # Ir y volver, habiendo dibujado, no lee ni escribe nada.
        reads, writes = (a.reads, b.reads), (ga.writes(), gb.writes())
        for seq, g in ((a, ga), (b, gb), (a, ga)):
            self.assertFalse(self.sync(g, seq, releer=False))
            shown(g)
        self.assertEqual(((a.reads, b.reads), (ga.writes(), gb.writes())), (reads, writes))
        # Un cambio en A no toca a B.
        self.sync(ga, a)
        self.assertFalse(self.fast.cambio_sin_aviso(50))
        clip_a.cs = "Linear"
        self.assertFalse(self.fast.cambio_sin_aviso(150), "ese clip no esta bajo el playhead")
        self.assertTrue(self.fast.cambio_sin_aviso(50))
        pm = ga["bi_pm"].v
        self.assertTrue(self.sync(ga, a))
        self.assertFalse(self.sync(gb, b))
        self.assertEqual((shown(ga), shown(gb), ga["bi_pm"].v), (["Linear", "_comp_"], ["Rec709", "edit"], pm))
        # Un efecto pegado de A en B arranca con la tabla de A y se corrige al leer B.
        pasted = self.full(bi_pm=pm)
        self.effect.setup(pasted)
        self.assertTrue(self.sync(pasted, b))
        self.assertEqual((shown(pasted), pasted["bi_pm"].v), (["Rec709", "edit"], gb["bi_pm"].v))

    def test_an_edit_redraws_only_if_something_drawn_would_change(self):
        name, other = META["hiero/clip"], "PROJA_020_0010_comp_v001"
        mine, far = Item(Clip(name), 0, 99), Item(Clip(other), 200, 299)
        comp, top = Track("_comp_", mine, far), Track("_fix_")
        plate = Track("aPlate", Item(Clip("plate"), 0, 99))
        seq, g = Seq("a", plate, comp, top), self.full()
        self.sync(g, seq)
        red = self.shown(g)[1]
        self.assertEqual(red, ["01:00:00:10"])
        far.a = 205
        self.assertEqual(self.fast.tablas(seq)[1], (), "mover un clip no cambia la tabla")
        self.assertFalse(self.fast.cambio_sin_aviso(50))
        comp.n = "_c_"
        self.assertTrue(self.fast.cambio_sin_aviso(50), "Nuke no avisa que se renombro un track")
        comp.n = "_comp_"
        quiet = {
            "mover un clip": lambda: setattr(far, "a", 210),
            "mover el que se ve": lambda: setattr(mine, "z", 120),
            "agregar un clip": lambda: setattr(comp, "i", comp.i + (Item(Clip("nuevo"), 300, 310),)),
            "cambiar la version de otro": lambda: setattr(far.c, "n", "PROJA_020_0010_comp_v002"),
            "colorspace de uno que no se vio": lambda: setattr(far.c, "cs", "Linear"),
            "borrar otro": lambda: setattr(comp, "i", comp.i[:1]),
            "agregar un plate lejos": lambda: setattr(plate, "i", plate.i + (Item(Clip("p2"), 400, 499),)),
            "renombrar otro track": lambda: setattr(top, "n", "_otro_"),
        }
        for what, edit in quiet.items():
            with self.subTest(what):
                writes = g.writes()
                edit()
                self.assertFalse(self.sync(g, seq))
                self.assertEqual(g.writes(), writes)
        loud = {
            "renombrar su track": (lambda: setattr(comp, "n", "_c2_"), ("_c2_", 0)),
            "pasarlo a otro track": (lambda: (setattr(top, "i", comp.i), setattr(comp, "i", ())), ("_otro_", 0)),
            "su colorspace": (lambda: setattr(mine.c, "cs", "Linear"), ("Linear", 0)),
            "correr el plate": (lambda: setattr(plate.i[0].c, "tc", 86400 - 40), ("01:00:00:10", 0)),
        }
        for what, (edit, (text, layer)) in loud.items():
            with self.subTest(what):
                pm, rev = g["bi_pm"].v, g["bi_rev"].v
                edit()
                self.assertTrue(self.sync(g, seq))
                self.assertEqual((g["bi_pm"].v, g["bi_rev"].v), (pm, rev + 1), "una sola escritura")
                self.assertIn(text, self.shown(g)[layer])
                self.assertFalse(self.sync(g, seq))
        # Otra version del que se ve: Nuke dibuja solo esos cuadros. Si vuelve la anterior, cambiada, si hay que avisar.
        mine.c, old = Clip("PROJA_010_0010_comp_v002", "Rec709"), mine.c
        self.assertFalse(self.sync(g, seq))
        self.assertIn("Rec709", self.shown(g, hiero__clip="PROJA_010_0010_comp_v002")[0])
        mine.c, old.cs = old, "ACES"
        self.assertTrue(self.sync(g, seq))

    def test_a_clip_in_two_tracks_follows_its_position(self):
        up, down = Item(Clip(META["hiero/clip"]), 0, 20), Item(Clip(META["hiero/clip"]), 30, 99)
        seq, g = Seq("a", Track("bajo", down), Track("alto", up)), self.full()
        self.sync(g, seq)
        self.assertIn("bajo", self.shown(g, 50)[0])
        self.assertIn("alto", self.shown(g, 10)[0])
        down.z = 90
        self.assertFalse(self.sync(g, seq), "los cuadros 10 y 50 siguen igual")
        down.a = 60
        self.assertTrue(self.sync(g, seq))
        self.assertIn("alto", self.shown(g, 50)[0])
        seq.t[1].i = ()
        self.assertTrue(self.sync(g, seq), "queda en un solo track")
        self.assertIn("bajo", self.shown(g, 50)[0])
        seq.t[1].i = (up,)
        self.assertTrue(self.sync(g, seq), "y vuelve a estar en dos")
        seq.t[0].i = ()
        self.sync(g, seq)
        self.assertIn("alto", self.shown(g, 70)[0])
        seq.t[0].i = (down,)
        self.assertTrue(self.sync(g, seq), "se suma en un track de abajo")
        self.assertIn("bajo", self.shown(g, 70)[0])

    def test_a_clip_drawn_before_its_edit_was_read(self):
        seq, g = Seq("a", Track("_comp_")), self.full()
        self.sync(g, seq)
        self.fast.novedades()
        self.assertNotIn("ACES", self.shown(g)[0])
        self.assertTrue(self.fast.novedades()[1], "avisa aunque Nuke no haya avisado la edicion")
        self.assertFalse(self.sync(g, seq), "sigue sin estar")
        self.shown(g, 51)
        self.assertFalse(self.fast.novedades()[1], "avisa una sola vez")
        seq.t[0].i = (Item(Clip(META["hiero/clip"]), 0, 99),)
        self.assertTrue(self.sync(g, seq))
        self.assertIn("ACES", self.shown(g)[0])

    def test_undo_brings_back_an_old_message(self):
        clip = Clip(META["hiero/clip"])
        seq, g = Seq("a", Track("_comp_", Item(clip, 0, 99))), gizmo()
        self.sync(g, seq)
        self.shown(g)
        before = (g["bi_pm"].v, g["bi_rev"].v)
        g["bi_labels"].v = True
        self.sync(g, seq)
        self.shown(g)
        clip.cs = "Linear"
        self.sync(g, seq)
        g["bi_labels"].v, g["bi_pm"].v, g["bi_rev"].v = False, before[0], before[1]
        # El registro pide revisar todo cuando bi_pm lo cambio otro.
        table = self.table(seq)
        self.assertTrue(self.fast.aplica(g, (3840, 2160), table, partes=self.fast.PARTES))
        self.assertIn("Linear", self.shown(g)[0])
        self.assertFalse(self.fast.aplica(g, (3840, 2160), table, partes=self.fast.PARTES))

    def test_going_back_to_a_look_never_shows_what_it_had_before_an_edit(self):
        other = "PROJA_020_0010_comp_v001"
        state = self.layout.default_state()
        hidden = self.layout.dump(state)
        for knob, away in (("bi_layout", hidden), ("bi_mask_aspect", 2.39), ("bi_labels", True)):
            with self.subTest(knob):
                near, far = Clip(META["hiero/clip"], "ACES"), Clip(other, "ACES")
                track = Track("_comp_", Item(near, 0, 99), Item(far, 100, 199))
                seq, g, cache = Seq(knob, track), self.full(), {}

                def seen(frame, clip):
                    """Como Nuke: con los mismos valores en todos los knobs, el cuadro guardado."""
                    key = (frame, repr([(k, v.v) for k, v in g.items()]),
                           repr([(n, k, str(v.v)) for n, x in g.inner.items() for k, v in x.items()]))
                    if key not in cache:
                        cache[key] = self.shown(g, frame, hiero__clip=clip)[0]
                    return cache[key]

                self.sync(g, seq)
                seen(50, near.n), seen(150, other)
                home, g[knob].v = g[knob].v, away
                self.fast.aplica(g, (3840, 2160))
                seen(50, near.n)
                far.cs = "Linear"  # nada de lo que este look dibujo
                track.n = "_nuevo_" if knob == "bi_layout" else track.n
                self.assertFalse(self.sync(g, seq))
                seen(50, near.n)
                g[knob].v = home
                self.assertTrue(self.fast.aplica(g, (3840, 2160)))
                self.assertIn(track.n, " ".join(seen(50, near.n)))
                self.assertIn("Linear", seen(150, other))
                self.assertFalse(self.sync(g, seq), "y nada mas")

    def test_a_look_never_drawn_is_written_once(self):
        seq, g = Seq("a", Track("_comp_", Item(Clip(META["hiero/clip"]), 0, 99))), self.full()
        self.sync(g, seq)
        self.shown(g)
        rev, g["bi_labels"].v = g["bi_rev"].v, True
        self.assertTrue(self.fast.aplica(g, (3840, 2160)))
        self.assertEqual(g["bi_rev"].v, rev)

    def test_the_silent_check_looks_at_each_clip_and_survives_a_dead_track(self):
        name = META["hiero/clip"]
        up, down = Clip(name, "ACES"), Clip(name, "Linear")
        top = Track("alto", Item(up, 0, 99))
        seq = Seq("a", Track("bajo", Item(down, 0, 99)), top)
        self.table(seq)
        self.assertFalse(self.fast.cambio_sin_aviso(50), "mismo nombre, cada uno con su colorspace: nada cambio")
        down.cs = "Rec709"
        self.assertTrue(self.fast.cambio_sin_aviso(50))
        self.table(seq)
        self.assertFalse(self.fast.cambio_sin_aviso(50))

        def dead():
            raise RuntimeError("track borrado")

        top.name = dead
        self.assertTrue(self.fast.cambio_sin_aviso(50))
        seq.t = (seq.t[0],)
        self.table(seq)
        self.assertFalse(self.fast.cambio_sin_aviso(50))

    def test_a_forgotten_message_is_drawn_again(self):
        seq, g = Seq("a", Track("_comp_", Item(Clip(META["hiero/clip"]), 0, 99))), gizmo()
        self.sync(g, seq)
        self.shown(g)
        for i in range(13):
            self.shown(gizmo(bi_pm=g["bi_pm"].v, bi_rev=100.0 + i))
        self.assertEqual(self.tcl("llength $::lga_brl"), "12")
        self.assertEqual(len(self.tcl("info vars ::lga_br_*").split()), 12)
        seq.t[0].i[0].c.cs = "Linear"
        self.assertTrue(self.sync(g, seq))

    def test_closed_projects_leave_nothing_in_memory(self):
        opened = ["C:/a_v001.hrox", "C:/b.hrox"]
        projects = lambda: [types.SimpleNamespace(path=lambda p=p: p, guid=lambda: "g") for p in opened]
        core = types.SimpleNamespace(projects=projects)

        def seq(i):
            s = Seq("s%d" % i, Track("t", Item(Clip(META["hiero/clip"]), 0, 99)))
            s.project = lambda: projects()[i]
            return s

        with mock.patch.dict(sys.modules, {"hiero": types.SimpleNamespace(core=core), "hiero.core": core}):
            a, b, ga, gb = seq(0), seq(1), gizmo(), gizmo()
            self.sync(ga, a), self.sync(gb, b)
            pm = ga["bi_pm"].v
            for i in range(2, 30):  # «Guardar como», con una edicion en el medio
                opened[0] = "C:/a_v%03d.hrox" % i
                a.t[0].i[0].a = i
                self.assertFalse(self.sync(ga, a))
            self.assertEqual((ga["bi_pm"].v, self.tcl("array size ::lga_bt")), (pm, "2"))
            self.fast.suelta_cerrados()
            self.assertEqual(self.tcl("array size ::lga_bt"), "2", "los dos siguen abiertos")
            self.shown(gb)
            opened.pop()
            self.fast.suelta_cerrados()
            self.assertEqual((self.tcl("array size ::lga_bt"), len(self.tcl("info vars ::lga_bcs_*").split())), ("1", 1))
            self.assertEqual(self.fast._state["clips"][1], [])
            self.assertTrue(self.fast.cambio_sin_aviso(50), "vuelve a leer")
            opened.append("C:/b.hrox")  # reabierto: conserva el nombre y no se escribe nada
            self.assertFalse(self.sync(gb, b))
            self.assertIn("ACES", self.shown(gb)[0])

    def test_a_new_effect_is_born_with_the_active_table_and_a_loaded_one_keeps_its_own(self):
        ui = types.SimpleNamespace(activeSequence=lambda: seq)
        seq = Seq("a", Track("_comp_", Item(Clip(META["hiero/clip"]), 0, 99)))
        seq.format = lambda: types.SimpleNamespace(width=lambda: 3840, height=lambda: 2160)
        with mock.patch.dict(sys.modules, {"hiero": types.SimpleNamespace(ui=ui), "hiero.ui": ui}):
            new, loaded = gizmo(), gizmo(bi_pm="0123456789.abcdef0123")
            self.effect.setup(new)
            self.effect.setup(loaded)
            asked = mock.Mock()
            self.effect.on_setup = asked
            self.effect.setup(gizmo(bi_pm=loaded["bi_pm"].v))
        asked.assert_called_once_with()  # un efecto pegado pide leer, aunque Nuke no avise la edicion
        self.assertEqual(self.fast.tabla_de(new), self.table(seq))
        self.assertEqual(self.fast.tabla_de(loaded), "abcdef0123")
        self.meta()
        self.assertIn("ACES", self.message(new, 0))

    def test_two_versions_of_a_project_and_save_as(self):
        def seq(path, cs):
            s = Seq("mismo guid", Track("t", Item(Clip(META["hiero/clip"], cs), 0, 99)))
            s.project = lambda: types.SimpleNamespace(path=lambda: s.path, guid=lambda: "g")
            s.path = path
            return s

        a, b = seq("C:/a_v1.hrox", "ACES"), seq("C:/a_v2.hrox", "Rec709")
        core = types.SimpleNamespace(projects=lambda: [a.project(), b.project()])
        with mock.patch.dict(sys.modules, {"hiero": types.SimpleNamespace(core=core), "hiero.core": core}):
            ga = gizmo()
            self.sync(ga, a)
            gb = gizmo(bi_pm=ga["bi_pm"].v)
            self.assertTrue(self.sync(gb, b), "la misma tabla guardada en las dos versiones abiertas")
            self.assertNotEqual(ga["bi_pm"].v, gb["bi_pm"].v)
            self.assertIn("ACES", self.shown(ga)[0])
            self.assertIn("Rec709", self.shown(gb)[0])
            for path in ("C:/a_v3.hrox", ""):
                with self.subTest(path or "sin guardar"):
                    writes, a.path = ga.writes(), path
                    self.assertFalse(self.sync(ga, a))
                    self.assertEqual(ga.writes(), writes, "guardar con otro nombre no ensucia el proyecto")


class Outside(Base):
    """NukeX o el proceso que renderiza un export: sin hiero, el formato y el proyecto salen de la entrada."""

    def setUp(self):
        super().setUp()
        self.env["studio"] = False
        self.g = gizmo()
        self.source = None
        self.g.input = lambda _i: self.source
        self.g.inner["Input1"].metadata = lambda k=None: META if k is None else dict(
            META, **{"hiero/project": "SHOW_v001" if self.source else ""}).get(k)
        self.nodes.append(self.g)
        self.nuke.thisNode = lambda: self.g

    def connect(self, w, h):
        self.source = types.SimpleNamespace(format=lambda: types.SimpleNamespace(width=lambda: w, height=lambda: h))

    def width(self):
        return self.g.inner["BI_Text"]["box"].v[2] / 3

    def test_the_input_format_arrives_by_every_way(self):
        self.effect.setup(self.g)
        self.assertEqual(self.width(), 3840)
        self.connect(1920, 1080)
        self.nuke.thisKnob = lambda: types.SimpleNamespace(name=lambda: "selected")
        self.hooks["knob"]()
        self.assertEqual(self.width(), 3840)
        self.nuke.thisKnob = lambda: types.SimpleNamespace(name=lambda: "inputChange")
        self.hooks["knob"]()
        self.assertEqual(self.width(), 1920)
        self.connect(2048, 858)
        self.hooks["load"]()
        self.assertEqual(self.width(), 2048)
        self.connect(1280, 720)
        self.hooks["render"]()
        self.assertEqual(self.width(), 1280)
        writes = self.g.writes()
        self.hooks["render"]()
        self.assertEqual(self.g.writes(), writes)
        self.assertEqual([m for m in self.log if "ERROR" in m], [])
        pasted = gizmo()
        pasted.input = lambda _i: self.source
        self.effect.setup(pasted)
        self.assertEqual(pasted.inner["BI_Text"]["box"].v[2] / 3, 1280, "ya conectado al crearse")
        writes = pasted.writes()
        self.effect.setup(pasted)
        self.assertEqual(pasted.writes(), writes)

    def test_inside_hiero_the_input_is_not_used(self):
        self.env["studio"] = True
        self.connect(640, 480)
        self.effect.setup(self.g)
        self.assertEqual((self.width(), sorted(self.hooks)), (3840, ["render"]))

    def test_project_targets(self):
        data = {"projects": {"SHOW": {"res_target": "1920x1080", "fps_target": 25}}}
        self.logic.get_config = lambda name: self.config.resolve(data, name, None)[0]
        self.effect.setup(self.g)
        self.connect(3840, 2160)
        self.hooks["render"]()
        self.meta()
        self.assertEqual(sorted(t[1] for t in self.pen(self.message(self.g, 2), "SemiBold", 50)), ["24 fps", "3840x2160"])


class Missing(Base):
    def test_missing_font_is_logged(self):
        self.fonts = self.fonts[1:3]
        self.fast.aplica(gizmo(), (3840, 2160))
        self.assertEqual(len(self.errors()), 1)
        self.assertIn("LGA BurnIn Back Regular, LGA BurnIn Text Bold", self.errors()[0])

    def test_missing_engine_files_are_logged_once(self):
        for name in ("TCL", "METRICS"):
            with self.subTest(name), mock.patch.object(self.fast, name, str(PACK / "no_existe")):
                self.log.clear()
                self.logic._logged_error_keys.clear()
                self.assertFalse(self.fast.aplica(gizmo(), (3840, 2160)))
                self.assertEqual(self.fast.tablas(Seq("a")), ("", ()))
                self.assertEqual(len(self.errors()), 1, self.errors())
                self.assertIn("no se va a dibujar", self.errors()[0])
                self.assertEqual(self.message(gizmo(bi_pm="0123456789"), 0).strip(), "", "nada de errores sobre la imagen")

    def test_engine_errors_are_logged_by_place(self):
        """Un nombre mal escrito en cada lugar del motor deja su ERROR; el resto del cuadro sale igual."""
        for proc, args, where in (("lga_bi_codec", "fn", "codec"), ("lga_bi_ok", "cv f fn", "comparar"), ("lga_bi_med", "a b c", "")):
            with self.subTest(proc):
                self.setUp()
                g = gizmo()
                self.fast.aplica(g, (3840, 2160))
                self.tcl("proc %s {%s} { no_existe }" % (proc, args))
                for frame in (50, 51):
                    text, red = self.shown(g, frame)
                    self.assertEqual((bool(text), red), (bool(where), []))
                    self.fast.novedades()
                self.assertTrue(self.errors())
                for message in self.errors():
                    self.assertIn(where, message)
                    self.assertIn("no_existe", message)

    def test_outside_hiero_the_render_output_says_it(self):
        self.env["studio"] = False
        g = gizmo()
        self.effect.setup(g)
        err = io.StringIO()
        with contextlib.redirect_stderr(err):
            self.shown(g)
            self.hooks["after"]()
            self.assertEqual(err.getvalue(), "")
            self.tcl("proc lga_bi_codec {fn} { no_existe }")
            self.shown(g, 51)
            self.hooks["after"]()
        self.assertIn("[LGA_BurnIn] ERROR: codec", err.getvalue())


def table(path, tag):
    data = Path(path).read_bytes()
    for i in range(struct.unpack(">H", data[4:6])[0]):
        t, _c, off, size = struct.unpack(">4sLLL", data[12 + 16 * i:28 + 16 * i])
        if t.decode() == tag:
            return data[off:off + size]


def cmap(path):
    c, out = table(path, "cmap"), set()
    for i in range(struct.unpack(">H", c[2:4])[0]):
        off = struct.unpack(">L", c[8 + 8 * i:12 + 8 * i])[0]
        if struct.unpack(">H", c[off:off + 2])[0] == 12:
            for k in range(struct.unpack(">L", c[off + 12:off + 16])[0]):
                a, z = struct.unpack(">LL", c[off + 16 + 12 * k:off + 24 + 12 * k])
                out.update(range(a, z + 1))
    return out


def names(path):
    n = table(path, "name")
    count, base = struct.unpack(">HH", n[2:6])
    recs = [struct.unpack(">6H", n[6 + 12 * i:18 + 12 * i]) for i in range(count)]
    return {r[3]: n[base + r[5]:base + r[5] + r[4]].decode("utf-16-be") for r in recs}


class Fonts(unittest.TestCase):
    def test_license_travels_with_the_derived_fonts(self):
        text = (FONTS / "OFL-Inter.txt").read_text(encoding="utf-8")
        self.assertIn("SIL OPEN FONT LICENSE Version 1.1", text)
        self.assertNotIn("with Reserved Font Name", text.split("-----")[0])
        for weight in (400, 600, 700):
            n = names(FONTS / ("LGA_BurnIn_Text-%d.ttf" % weight))
            self.assertIn("The Inter Project Authors", n[0])
            self.assertIn("SIL Open Font License", n[13])
            self.assertFalse(n[16].startswith("Inter"))

    def test_metrics_match_the_fonts(self):
        metrics = json.loads((PACK / "LGA_NKS_BurnIn_Fast.json").read_text(encoding="utf-8"))["m"]
        for weight, style in ((400, "Regular"), (600, "SemiBold"), (700, "Bold")):
            path = FONTS / ("LGA_BurnIn_Text-%d.ttf" % weight)
            self.assertEqual({int(u) for u in metrics[style]}, {u for u in cmap(path) if u < 0xE000})
            self.assertEqual(len({tuple(metrics[style][str(u)]) for u in range(48, 58)}), 1, "digitos tabulares")

    def test_gizmo_keeps_every_knob_and_adds_none(self):
        giz = (PACK / "LGA_BurnIn.gizmo").read_text(encoding="utf-8")
        knobs = set(re.findall(r"addUserKnob \{\d+ (bi_\w+)", giz))
        fields = ("clip", "cspace", "res", "frame", "tc", "fps", "track", "date", "codec", "custom1", "custom2")
        self.assertLessEqual({"bi_%s_%s" % (f, s) for f in fields for s in ("on", "bg", "x", "y", "size", "rot", "ax", "ay")}, knobs)
        self.assertLessEqual({"bi_layout", "bi_pm", "bi_rev", "bi_font", "bi_shape_font", "bi_open_panel"}, knobs)
        self.assertNotIn("bi_id", knobs)


if __name__ == "__main__":
    if not DLLS:
        atexit.register(print, "SALTEADAS: las pruebas del motor necesitan el tcl84.dll de un Nuke instalado. El OK de "
                        "arriba NO las incluye.", file=sys.stderr)
    unittest.main()
