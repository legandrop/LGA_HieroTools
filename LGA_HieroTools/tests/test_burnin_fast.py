"""LGA BurnIn sin Nuke: el motor TCL de verdad (con el tcl84.dll que trae Nuke, sin abrirlo) contra un Nuke falso.

La posicion de cada campo se recalcula leyendo el mensaje caracter por caracter, con el redondeo de Text2, y se compara
con LGA_NKS_BurnIn_Layout.compute(), que es la geometria del efecto anterior."""
import ctypes
import glob
import importlib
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
        for capa in ("Back", "Text", "Red") for lado in ("", "_L", "_R")}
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


META = {"hiero/clip": "PROJA_010_0010_comp_v001", "input/filename": "C:/x/PROJA_010_0010_comp_v001_1051.exr",
        "input/width": 3840, "input/height": 2160, "input/frame": 1051, "input/timecode": "01:00:00:10",
        "input/frame_rate": 24, "input/mtime": "2027-01-01 10:20:30", "exr/compressionName": "DWAA",
        "exr/dwaCompressionLevel": 60, "hiero/sequence/frame_rate": 24}


@unittest.skipUnless(DLLS, "sin tcl84.dll: hace falta un Nuke instalado")
class Base(unittest.TestCase):
    def setUp(self):
        self.tcl = Tcl()
        fonts = [("LGA BurnIn Back", "Regular", "")] + [("LGA BurnIn Text", s, "") for s in ("Regular", "SemiBold", "Bold")]
        self.nuke = types.SimpleNamespace(tcl=self.tcl, getFonts=lambda: self.fonts, addBeforeRender=lambda f: None)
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

    def meta(self, frame=50, **over):
        m = dict(META, **{k.replace("__", "/"): v for k, v in over.items()})
        self.tcl("array unset ::lga_bm k; array unset ::_m; array set ::_m {%s}; set ::_frame %d" % (
            " ".join("%s %s" % (self.fast.tq(k), self.fast.tq(v)) for k, v in m.items() if v is not None), frame))
        return m

    def message(self, g, layer):
        return self.tcl("lga_bi %d {%s} %s" % (layer, g["bi_pm"].v, g["bi_rev"].v)) or ""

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
        self.fast.tablas(Seq("a", Track("_comp_", Item(clip, 0, 99))))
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
            self.assertTrue(self.fast.aplica(g, fmt))
            self.meta()
            rects, fs = self.rects(g, fmt, texts)
            found = {}
            for j, side in enumerate(("", "_L", "_R")):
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
                # Los bordes caen exactos. Con campos arriba y abajo (o a los costados) comparten un interlineado, que
                # puede diferir hasta 1,5 % del ideal por linea; con un solo borde en uso es el exacto.
                used = [s for s in L.SLOTS if arr["slots"][s] and not (s in ("ml", "mr") and arr["sides"] == "rotated")]
                lines = max([len(arr["slots"][s]) for s in used] or [1])
                shared = len({s[0] for s in used}) > 1
                drift = 0.015 * (lines - 1) * L.line_height(fs, 28.0) * 1.1 if shared else 0.0
                self.assertAlmostEqual(y, rect[1], delta=1.5 + drift, msg=where)

    def test_mismatches_go_to_the_red_layer(self):
        plate, comp = Clip("plate", tc=86400), Clip(META["hiero/clip"])
        self.fast.tablas(Seq("a", Track("aPlate", Item(plate, 40, 99)), Track("_comp_", Item(comp, 0, 99))))
        g = gizmo()
        self.fast.aplica(g, (3840, 2160))

        def red(frame=50, **over):
            self.meta(frame, **over)
            return sorted(t[1] for t in self.pen(self.message(g, 2), "SemiBold", 50))

        self.assertEqual(red(), [])
        self.assertEqual(red(input__width=1920, input__height=1080), ["1920x1080"])
        self.assertEqual(red(input__width=1920, input__height=1080, input__filename="C:/x/a.mov"), [])
        self.assertEqual(red(input__frame_rate=25), ["01:00:00:10", "25 fps"])
        self.assertEqual(red(input__timecode="01:00:00:11"), ["01:00:00:11"])
        self.assertEqual(red(30, input__timecode="01:00:00:11"), [], "sin aPlate en ese frame no compara")
        self.assertEqual(red(input__timecode=None), [])

    def test_python_is_not_called_while_drawing(self):
        g = gizmo()
        self.fast.aplica(g, (3840, 2160))
        code = (PACK / "LGA_NKS_BurnIn_Fast.tcl").read_text(encoding="utf-8")
        giz = (PACK / "LGA_BurnIn.gizmo").read_text(encoding="utf-8")
        self.assertNotIn("[python", code)
        self.assertNotIn("python", giz.split(" Text2 {", 1)[1])
        self.assertEqual(giz.count(" Text2 {"), 9)
        self.assertNotIn("BlinkScript", giz)
        self.assertLess(max(map(ord, code)), 0x10000)
        built = int(self.tcl("set ::lga_bm(n)"))
        self.meta()
        for layer in range(9):
            self.message(g, layer)
        self.assertEqual(int(self.tcl("set ::lga_bm(n)")), built + 1, "un solo armado por cuadro")

    def test_custom_text(self):
        for typed, shown in (("Lega [x] $5 {a}", "Lega [x] $5 {a}"), ("TC [metadata input/timecode]", "TC 01:00:00:10"),
                             ("$HOME \\ \"ñ\"", "$HOME \\ \"ñ\"")):
            state = self.layout.default_state()
            self.layout.move_to(self.layout.active(state), "custom1", "tl")
            g = gizmo(bi_layout=self.layout.dump(state), bi_custom1_text=typed)
            self.fast.aplica(g, (3840, 2160))
            self.meta()
            self.assertIn(shown, [t[1] for t in self.pen(self.message(g, 0), "SemiBold", 50)])

    def test_band_covers_the_edges_with_glyphs_tcl_can_write(self):
        g = gizmo(bi_bg_mode=1)
        self.fast.aplica(g, (3840, 2160))
        self.meta()
        used = {ord(c) for c in self.message(g, 1)} - {10, 32}
        self.assertTrue(any(0xE400 <= u < 0xE800 for u in used) and any(0xE800 <= u < 0xEC00 for u in used))
        self.assertLessEqual(used, cmap(FONTS / "LGA_BurnIn_Back.ttf"))


class Changes(Base):
    def test_second_apply_writes_nothing(self):
        g = gizmo()
        self.assertTrue(self.fast.aplica(g, (3840, 2160)))
        before = g.writes()
        self.assertFalse(self.fast.aplica(g, (3840, 2160)))
        self.assertEqual(g.writes(), before)
        g["bi_bg_opacity"].v = 0.5
        self.assertTrue(self.fast.aplica(g, (3840, 2160)))
        self.assertEqual(g.writes(), before + 1)
        self.assertTrue(self.fast.aplica(g, (1920, 1080)))

    def test_saved_project_draws_again_when_its_config_is_registered(self):
        g = gizmo()
        self.fast.aplica(g, (3840, 2160))
        saved = g["bi_pm"].v
        self.fast._state["ids"].clear()
        self.tcl("array unset ::lga_bc_" + saved)
        self.meta()
        self.assertEqual(self.message(g, 0).strip(), "")
        self.assertEqual(self.fast.novedades(), (0, True))
        self.assertTrue(self.fast.aplica(g, (3840, 2160)))
        self.assertIn("DWAA 60", self.message(g, 0))
        self.assertFalse(self.fast.novedades()[1])

    def test_tables_follow_the_sequence(self):
        name = META["hiero/clip"]
        clip_a, clip_b = Clip(name, "ACES"), Clip(name, "Rec709")
        a, b = Seq("a", Track("_comp_", Item(clip_a, 0, 99))), Seq("b", Track("edit", Item(clip_b, 0, 99)))
        state = self.layout.default_state()
        self.layout.move_to(self.layout.active(state), "track", "tl")
        g = gizmo(bi_layout=self.layout.dump(state))

        def shown():
            self.meta()
            texts = [t[1] for t in self.pen(self.message(g, 0), "SemiBold", 50)]
            return [t for t in texts if t in ("ACES", "Rec709", "_comp_", "edit")]

        self.assertTrue(self.fast.tablas(a))
        self.fast.aplica(g, (3840, 2160))
        self.assertEqual(sorted(shown()), ["ACES", "_comp_"])
        self.assertFalse(self.fast.tablas(a), "nada cambio")
        self.assertTrue(self.fast.tablas(b, releer=False))
        self.assertEqual(sorted(shown()), ["Rec709", "edit"])
        reads = a.reads
        self.fast.novedades()
        self.assertFalse(self.fast.tablas(a, releer=False), "ya estaba leida y nada se dibujo en el medio")
        self.assertEqual(a.reads, reads)
        self.assertEqual(sorted(shown()), ["ACES", "_comp_"])
        self.fast.tablas(a)
        self.assertFalse(self.fast.cambio_colorspace(50))
        clip_a.cs = "Linear"
        self.assertFalse(self.fast.cambio_colorspace(150), "ese clip no esta bajo el playhead")
        self.assertTrue(self.fast.cambio_colorspace(50))
        self.assertTrue(self.fast.tablas(a))
        self.fast.suelta_clips()
        self.assertEqual(self.fast._state["clips"][1], [])


class Missing(Base):
    def errors(self):
        return [m for m in self.log if m.startswith("ERROR")]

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
                self.assertFalse(self.fast.tablas(Seq("a")))
                self.assertEqual(len(self.errors()), 1, self.errors())
                self.assertIn("no se va a dibujar", self.errors()[0])

    def test_engine_error_is_logged(self):
        g = gizmo()
        self.fast.aplica(g, (3840, 2160))
        self.tcl("unset ::lga_bc_%s(pad)" % g["bi_pm"].v)
        self.meta()
        self.message(g, 0)
        self.fast.novedades()
        self.assertEqual(len(self.errors()), 1)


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
    unittest.main()
