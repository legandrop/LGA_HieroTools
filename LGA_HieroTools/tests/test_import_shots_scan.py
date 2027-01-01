"""
Escaneo de Import Shot en otro hilo.

Lo que tiene que seguir siendo cierto:
  - leer toda la media junta da los mismos items, en el mismo orden, que leer
    archivo por archivo (el "camino en serie", copiado aca de la v1.56);
  - un EXR roto, faltante o colgado no cambia el resultado de los demas;
  - si la salida de un grupo no se puede repartir sin dudas, se lee de a uno;
  - cancelar mata los procesos, y el aviso de fin no abre nada despues;
  - mientras hay un escaneo, un segundo Import Shot no arranca otro.

Sin hiero ni Qt: las funciones y clases de LGA_import_shots se extraen por AST
y Qt es falso. Los EXR y MOV son sinteticos, en una carpeta nueva dentro de
LGA_IMPORT_SCAN_TMP (o de la temporal del sistema).
"""

import ast
import functools
import importlib.util
import json
import os
import re
import struct
import subprocess
import sys
import tempfile
import threading
import time
import traceback
import types
import unittest
from pathlib import Path


ROOT = Path(__file__).resolve().parents[1]
PANEL = ROOT / "LGA_NKS_Edit_Panel_py"
IMPORT_PATH = PANEL / "LGA_import_shots.py"
# Los binarios no se versionan: en un worktree se toman de otro checkout.
SHARED = Path(os.environ.get("LGA_SHARED_DIR") or ROOT / "LGA_NKS_Shared")
OIIOTOOL = SHARED / "OIIO_Win" / "oiiotool.exe"
FFPROBE = SHARED / "FFmpeg_Win" / "bin" / "ffprobe.exe"
HAS_TOOLS = OIIOTOOL.exists() and FFPROBE.exists()
NO_WINDOW = {"creationflags": getattr(subprocess, "CREATE_NO_WINDOW", 0)}

sys.path.insert(0, str(ROOT))


def _load(name):
    spec = importlib.util.spec_from_file_location("_under_test_" + name, PANEL / (name + ".py"))
    module = importlib.util.module_from_spec(spec)
    spec.loader.exec_module(module)
    return module


scan_mod = _load("LGA_import_shots_scan")
tracks_mod = _load("LGA_import_shots_tracks")


def _extract(names, namespace):
    tree = ast.parse(IMPORT_PATH.read_text(encoding="utf-8-sig"))
    body = [n for n in tree.body
            if isinstance(n, (ast.FunctionDef, ast.ClassDef)) and n.name in names]
    assert {n.name for n in body} == set(names), set(names) - {n.name for n in body}
    exec(compile(ast.Module(body=body, type_ignores=[]), str(IMPORT_PATH), "exec"), namespace)
    return namespace


def _scan_namespace():
    """Las funciones de escaneo reales, con las carpetas de task fijas."""
    ns = {
        "os": os, "re": re, "Path": Path, "scan_mod": scan_mod, "tracks_mod": tracks_mod,
        "EXR_EXTENSIONS": {".exr"}, "MOV_EXTENSIONS": {".mov", ".mxf", ".mp4"},
        "IMAGE_EXTENSIONS": {".jpg", ".png"},
        "REF_KEYWORDS": [("editref", "EditRef"), ("seqref", None)],
        "CG_TASK_NAME": "cg",
        "resolve_task_folder": lambda root, task, default=None: default,
        "resolve_stage_folder": lambda task_dir, stage, task: "4_publish",
        "_OIIOTOOL": OIIOTOOL, "_FFPROBE": FFPROBE, "_SUBPROCESS_EXTRA": NO_WINDOW,
        "debug_print": lambda *a, **k: None,
        "_task_folders_for_context": lambda: dict(FOLDERS),
        "_ultima_version_cg_del_shot": lambda root: "lighting_v001",
        "_mismo_codigo": lambda name, code: bool(code) and name.endswith(code),
    }
    return _extract([
        "_media_reader", "_detect_track_from_name", "_version_number", "_scan_exr_sequence",
        "_scan_input_folder", "_scan_publish_folders", "_mark_latest_cg", "_scan_shots",
    ], ns)


FOLDERS = {"comp": ("Comp", "_comp_"), "cg": ("CG", "_cg_")}


class SerialReader:
    """Un subprocess.run por archivo, como hasta la v1.56."""

    def read_exr(self, path):
        try:
            r = subprocess.run([str(OIIOTOOL), "--info", "-v", str(path)],
                               capture_output=True, text=True, timeout=10, **NO_WINDOW)
            return scan_mod.parse_exr_info(r.stdout + r.stderr)
        except Exception:
            return (None,) * 7

    def read_mov(self, path):
        w = h = fps = codec = frames = None
        try:
            r = subprocess.run([str(FFPROBE), "-v", "quiet", "-print_format", "json",
                                "-show_streams", str(path)],
                               capture_output=True, text=True, timeout=15, **NO_WINDOW)
            for stream in json.loads(r.stdout).get("streams", []):
                if stream.get("codec_type") == "video":
                    w, h, codec = stream.get("width"), stream.get("height"), stream.get("codec_name")
                    num, den = stream["r_frame_rate"].split("/")
                    fps = float(num) / float(den)
                    frames = int(stream["nb_frames"])
                    break
        except Exception:
            pass
        return w, h, fps, codec, frames


def _tiny_mov(w, h, frames, fps=24):
    """Un MOV minimo a mano: el ffmpeg del pack no escribe MOV."""
    def atom(name, *parts):
        data = b"".join(parts)
        return struct.pack(">I", len(data) + 8) + name + data

    def ints(*values):
        return struct.pack(">%dI" % len(values), *values)

    matrix = ints(0x10000, 0, 0, 0, 0x10000, 0, 0, 0, 0x40000000)
    entry = atom(b"jpeg", bytes(6), struct.pack(">H", 1), bytes(16), struct.pack(">HH", w, h),
                 ints(0x480000, 0x480000, 0), struct.pack(">H", 1), bytes(32),
                 struct.pack(">Hh", 24, -1))
    ftyp = atom(b"ftyp", b"qt  ", ints(0), b"qt  ")
    stbl = atom(
        b"stbl", atom(b"stsd", ints(0, 1), entry), atom(b"stts", ints(0, 1, frames, 1)),
        atom(b"stsc", ints(0, 1, 1, frames, 1)), atom(b"stsz", ints(0, 4, frames)),
        atom(b"stco", ints(0, 1, len(ftyp) + 8)))
    minf = atom(b"minf", atom(b"vmhd", ints(1, 0, 0)),
                atom(b"dinf", atom(b"dref", ints(0, 1), atom(b"url ", ints(1)))), stbl)
    mdia = atom(b"mdia", atom(b"mdhd", ints(0, 0, 0, fps, frames, 0)),
                atom(b"hdlr", ints(0), b"mhlrvide", bytes(13)), minf)
    tkhd = atom(b"tkhd", ints(7, 0, 0, 1, 0, frames, 0, 0, 0, 0), matrix, ints(w << 16, h << 16))
    mvhd = atom(b"mvhd", ints(0, 0, 0, fps, frames, 0x10000), bytes(12), matrix, bytes(24), ints(2))
    return ftyp + atom(b"mdat", bytes(4 * frames)) + atom(
        b"moov", mvhd, atom(b"trak", tkhd, mdia))


def _reader(**kwargs):
    return scan_mod.MediaReader(OIIOTOOL, FFPROBE, popen_kwargs=NO_WINDOW, **kwargs)


def _count_runs(reader):
    """Anota los comandos que corre el lector, sin cambiar lo que hace."""
    calls, real = [], reader._run

    def run(cmd, timeout):
        calls.append(cmd)
        return real(cmd, timeout)
    reader._run = run
    return calls


@unittest.skipUnless(HAS_TOOLS, "faltan oiiotool y ffprobe")
class RealMediaTest(unittest.TestCase):
    @classmethod
    def setUpClass(cls):
        base = os.environ.get("LGA_IMPORT_SCAN_TMP") or None
        cls.tmp = Path(tempfile.mkdtemp(prefix="scan_", dir=base))
        cls.exrs = {}
        for i, (size, comp) in enumerate((("64x36", "zip"), ("80x40", "dwaa"), ("96x54", "piz"))):
            path = cls.tmp / ("seed%d.exr" % i)
            subprocess.run([str(OIIOTOOL), "--create", size, "3", "-d", "half",
                            "--attrib", "framesPerSecond", str(24 + i),
                            "--compression", comp, "-o", str(path)], check=True, **NO_WINDOW)
            cls.exrs[i] = path.read_bytes()
        cls.movs = [_tiny_mov(64, 36, 12), _tiny_mov(80, 40, 30)]

    def _seq(self, folder, seed, frames=2, data=None):
        folder.mkdir(parents=True)
        for f in range(1001, 1001 + frames):
            (folder / ("%s_%04d.exr" % (folder.name, f))).write_bytes(
                self.exrs[seed] if data is None else data)

    def _shots(self, name, count=5, odd=True):
        """Shots con plates en dos versiones, publish, CG y MOV."""
        base, roots = self.tmp / name, []
        for i in range(count):
            shot = "PROJA_010_%03d" % ((i + 1) * 10)
            root = base / shot
            self._seq(root / "_input" / (shot + "_aPlate_v001"), i % 3)
            self._seq(root / "_input" / (shot + "_aPlate_v002"), (i + 1) % 3)
            self._seq(root / "Comp" / "4_publish" / (shot + "_comp_v001"), (i + 2) % 3)
            self._seq(root / "CG" / "4_publish" / (shot + "_lighting_v001"), 0)
            self._seq(root / "CG" / "4_publish" / (shot + "_animation_v013"), 1)
            (root / "_input" / (shot + "_EditRef_v001.mov")).write_bytes(self.movs[i % 2])
            (root / "_input" / (shot + "_witness.mov")).write_bytes(b"roto")
            roots.append(str(root).replace("\\", "/"))
        if odd:
            first = Path(roots[0]) / "_input"
            self._seq(first / "con espacio & (x)_bPlate_v001", 0)
            self._seq(first / "ñandú [1]_cPlate_v001", 1)
            self._seq(first / "raro #_dPlate_v001", 2)
            self._seq(first / "raro %04d_ePlate_v001", 2)
        return roots

    def _compare(self, roots, reader=None):
        ns = _scan_namespace()
        serial = SerialReader()
        expected = [(ns["_scan_input_folder"](r, serial), ns["_scan_publish_folders"](r, serial))
                    for r in roots]
        found = ns["_scan_shots"](roots, dict(FOLDERS), reader or _reader())
        for root, (_inp, pub) in zip(roots, found):
            ns["_mark_latest_cg"](root, pub)
        self.assertEqual(found, expected)
        return found

    def test_mismo_contenido_y_orden_que_en_serie(self):
        reader = _reader()
        calls = _count_runs(reader)
        found = self._compare(self._shots("iguales"), reader)
        exr_calls = [c for c in calls if "--info" in c]
        # 25 EXR comunes + 2 raros en un grupo; los de # y % van solos.
        self.assertEqual(sorted(len(c) - 3 for c in exr_calls), [1, 1, 27])
        # Que la igualdad no sea entre vacios.
        widths = {it["width"] for inp, _pub in found for it in inp if it["kind"] == "exr_seq"}
        self.assertTrue({64, 80, 96} <= widths)
        self.assertEqual([it["frame_count"] for inp, _pub in found for it in inp
                          if it["track"] == "EditRef"], [12, 30, 12, 30, 12])
        latest = [it["version_name"][14:] for it in found[0][1] if it["is_latest"]]
        self.assertEqual(latest, ["comp_v001", "lighting_v001"])

    def test_exr_roto_en_el_medio(self):
        roots = self._shots("roto", odd=False)
        middle = Path(roots[2]) / "_input" / "PROJA_010_030_aPlate_v001"
        for f in middle.iterdir():
            f.write_bytes(b"esto no es un exr")
        found = self._compare(roots)
        self.assertEqual([[it["width"] for it in inp if it["kind"] == "exr_seq"][0]
                          for inp, _pub in found], [64, 80, None, 64, 80])

    def _broken_group(self, name, count, broken):
        """Lee `count` EXR con los de `broken` rotos. Devuelve los comandos."""
        folder = self.tmp / name
        folder.mkdir()
        paths = []
        for i in range(count):
            path = folder / ("ñ %02d.exr" % i)
            path.write_bytes(b"esto no es un exr" if i in broken else self.exrs[i % 3])
            paths.append(str(path))
        reader, serial = _reader(), SerialReader()
        calls = _count_runs(reader)
        reader.preload(paths, [])
        self.assertEqual([reader._cache[p] for p in paths], [serial.read_exr(p) for p in paths])
        self.assertEqual([i for i, p in enumerate(paths) if reader._cache[p][0] is None],
                         sorted(broken))
        return calls

    def test_un_roto_no_hace_releer_el_grupo(self):
        for label, broken, processes in (
            ("primero", {0}, 3), ("medio", {10}, 3), ("anteultimo", {18}, 3),
            ("ultimo", {19}, 2), ("dos", {4, 12}, 5), ("dos seguidos", {4, 5}, 5),
        ):
            with self.subTest(label):
                self.assertEqual(
                    len(self._broken_group("grupo_" + label, 20, broken)), processes)

    def test_muchos_rotos_tienen_tope(self):
        # Todos rotos: uno por archivo, mas los grupos que se cortaron.
        calls = self._broken_group("todos", 12, set(range(12)))
        self.assertEqual(len(calls), 12 + scan_mod.MAX_BATCH_CUTS)

    def test_exr_que_ya_no_esta(self):
        exrs = [str(self.tmp / n) for n in ("seed0.exr", "no_existe.exr", "seed2.exr")]
        reader = _reader()
        reader.preload(exrs, [])
        self.assertEqual([reader.read_exr(p)[0] for p in exrs], [64, None, 96])

    def test_ilegible_en_una_carpeta_con_nombre_de_resolucion(self):
        folder = self.tmp / "Compression Tests 3 channel, raro 2048 x 858_78x52"
        folder.mkdir()
        (folder / "roto.exr").write_bytes(b"esto no es un exr")
        (folder / "sano.exr").write_bytes(self.exrs[0])
        paths = [str(folder / n) for n in ("roto.exr", "falta.exr", "sano.exr")]
        reader = _reader()
        reader.preload(paths, [])
        self.assertEqual([reader._cache[p] for p in paths[:2]], [scan_mod.NO_EXR] * 2)
        seed = str(self.tmp / "seed0.exr")
        reader.preload([seed], [])
        self.assertEqual(reader._cache[paths[2]], reader._cache[seed])
        # Sin los canales en la misma linea, la resolucion se sigue leyendo.
        self.assertEqual(scan_mod.parse_exr_info("C:/a/b.exr :  1920 x 1080\n")[:2], (1920, 1080))

    def test_ilegibles_primero_en_el_medio_y_ultimos(self):
        good = self.exrs[0]
        bad = {"falta": None, "cero": b"", "cabecera": good[:60],
               "basura": b"esto no es un exr", "truncado": good[:-40]}
        folder = self.tmp / "ilegibles"
        folder.mkdir()
        for name, data in dict(bad, ok1=self.exrs[1], ok2=self.exrs[2]).items():
            if data is not None:
                (folder / (name + ".exr")).write_bytes(data)
        serial = SerialReader()
        for name in bad:
            for order in ((name, "ok1", "ok2"), ("ok1", name, "ok2"), ("ok1", "ok2", name)):
                with self.subTest(order=order):
                    paths = [str(folder / (n + ".exr")) for n in order]
                    reader = _reader()
                    calls = _count_runs(reader)
                    reader.preload(paths, [])
                    metas = [reader._cache[p] for p in paths]
                    self.assertEqual(metas, [serial.read_exr(p) for p in paths])
                    # El truncado conserva la cabecera y hoy se lee bien.
                    self.assertEqual(metas[order.index(name)][0],
                                     64 if name == "truncado" else None)
                    # --missingfile cambia un ilegible por una imagen inventada.
                    self.assertFalse([c for c in calls if "--missingfile" in c])

    def test_lote_partido(self):
        old = scan_mod.MAX_BATCH_FILES
        scan_mod.MAX_BATCH_FILES = 4
        self.addCleanup(setattr, scan_mod, "MAX_BATCH_FILES", old)
        reader = _reader()
        calls = _count_runs(reader)
        self._compare(self._shots("partido", odd=False), reader)
        self.assertEqual(sorted(len(c) - 3 for c in calls if "--info" in c),
                         [1, 4, 4, 4, 4, 4, 4])


class SplitTest(unittest.TestCase):
    A, B = "C:/x/a.exr", "C:/x/b c.exr"

    @staticmethod
    def _block(path, extra=""):
        return "Reading %s\n%s :  64 x   36, 3 channel, half openexr\n    a: 1\n%s" % (
            path, path, extra)

    def test_reparte(self):
        out = self._block(self.A) + self._block(self.B)
        self.assertEqual(scan_mod.split_batch_output(out, [self.A, self.B]),
                         [self._block(self.A), self._block(self.B)])

    def test_dudas(self):
        a, b = self._block(self.A), self._block(self.B)
        for label, out in (
            ("cruzados", b + a), ("empieza por otro", b), ("repetido", a + a + b),
            ("sin cabecera", a + "Reading %s\n" % self.B),
            ("texto suelto antes", "aviso\n" + a + b),
            ("metadata que imita una cabecera", self._block(self.A, "Reading C:/z.exr\n") + b),
        ):
            with self.subTest(label):
                self.assertIsNone(scan_mod.split_batch_output(out, [self.A, self.B]))

    def test_cortada_devuelve_los_primeros(self):
        a = self._block(self.A)
        self.assertEqual(scan_mod.split_batch_output(a, [self.A, self.B]), [a])
        self.assertEqual(scan_mod.split_batch_output("", [self.A, self.B]), [])

    def test_quien_corto(self):
        paths = [self.A, self.B]
        tail = "Full command line was:\n> oiiotool --info -v %s %s\n" % (self.A, self.B)
        error = lambda path: 'oiiotool ERROR: read : "%s" is not an OpenEXR file\n' % path
        self.assertTrue(scan_mod.cut_by(error(self.B) + tail, paths, 1))
        for label, err, done in (
            ("nombra a uno ya leido", error(self.A) + tail, 1),
            ("dos errores", error(self.A) + error(self.B) + tail, 1),
            ("no nombra a ninguno", "oiiotool ERROR: out of memory\n" + tail, 1),
            ("sin error", "", 1),
            ("ya estaban todos", error(self.B), 2),
        ):
            with self.subTest(label):
                self.assertFalse(scan_mod.cut_by(err, paths, done))

    def test_grupos_por_largo_de_comando(self):
        paths = ["C:/%s/%04d con espacio.exr" % ("x" * 900, i) for i in range(100)]
        batches = scan_mod.make_batches(paths, 100)
        self.assertEqual([p for b in batches for p in b], paths)
        self.assertGreater(len(batches), 3)
        for batch in batches:
            self.assertLess(len(subprocess.list2cmdline(batch)) + 100, 32767)


class _PythonTool:
    """Reemplaza el binario por este Python con un script, para forzar demoras."""

    def __init__(self, code):
        self.code = code

    def patch(self, reader):
        real = reader._run
        reader._run = lambda cmd, timeout: real(
            [sys.executable, "-c", self.code] + cmd[1:], timeout)


class TimeoutAndCancelTest(unittest.TestCase):
    # Un "oiiotool" que se cuelga si le toca el archivo colgado.
    CODE = (
        "import sys, time\n"
        "paths = sys.argv[3:]\n"
        "if any('cuelga' in p for p in paths): time.sleep(60)\n"
        "for p in paths:\n"
        "    print('Reading ' + p)\n"
        "    print(p + ' :  64 x   36, 3 channel, half openexr')\n"
    )

    def setUp(self):
        for name, value in (("EXR_TIMEOUT", 1.5),):
            self.addCleanup(setattr, scan_mod, name, getattr(scan_mod, name))
            setattr(scan_mod, name, value)
        here = Path(sys.executable)
        self.reader = scan_mod.MediaReader(here, here, popen_kwargs=NO_WINDOW)
        _PythonTool(self.CODE).patch(self.reader)

    def test_timeout_no_afecta_a_los_demas(self):
        paths = ["C:/x/a.exr", "C:/x/cuelga.exr", "C:/x/b.exr"]
        self.reader.preload(paths, [])
        self.assertEqual([self.reader._cache[p][0] for p in paths], [64, None, 64])
        self.assertEqual(self.reader._procs, set())

    def test_metadata_inventada_no_pasa(self):
        # Un oiiotool que en grupo reemplaza el ilegible por una imagen negra
        # con su resolucion, y de a uno da el error de siempre.
        code = (
            "import sys\n"
            "paths = sys.argv[3:]\n"
            "for p in paths:\n"
            "    if 'roto' in p: print('not an OpenEXR file', file=sys.stderr)\n"
            "    if 'roto' in p and len(paths) == 1: continue\n"
            "    print('Reading ' + p)\n"
            "    print(p + ' :  64 x   36, 3 channel, half openexr')\n"
            "sys.exit(any('roto' in p for p in paths))\n")
        names = ["a.exr", "b.exr"]
        for position in range(3):
            with self.subTest(position=position):
                paths = ["C:/x/" + n for n in names[:position] + ["roto.exr"] + names[position:]]
                here = Path(sys.executable)
                reader = scan_mod.MediaReader(here, here, popen_kwargs=NO_WINDOW)
                _PythonTool(code).patch(reader)
                reader.preload(paths, [])
                self.assertEqual([reader._cache[p][0] for p in paths],
                                 [None if "roto" in p else 64 for p in paths])

    def test_cancelar_mata_los_procesos(self):
        scan_mod.EXR_TIMEOUT = 60
        result, procs = [], []

        def work():
            try:
                self.reader.preload(["C:/x/cuelga.exr"], [])
            except scan_mod.ScanCancelled:
                result.append("cancelado")
        thread = threading.Thread(target=work)
        thread.start()
        deadline = time.time() + 20
        while not self.reader._procs and time.time() < deadline:
            time.sleep(0.02)
        procs.extend(self.reader._procs)
        self.assertTrue(procs)
        self.reader.cancel()
        thread.join(10)
        self.assertFalse(thread.is_alive())
        self.assertEqual(result, ["cancelado"])
        self.assertTrue(all(p.poll() is not None for p in procs))
        # Y despues de cancelar no se lanza nada mas.
        with self.assertRaises(scan_mod.ScanCancelled):
            self.reader.read_exr("C:/x/a.exr")


# ── Ventana de espera, con Qt falso ─────────────────────────────────────────

class _Signal:
    def __init__(self, *_types):
        self.slots = []

    def connect(self, slot):
        self.slots.append(slot)

    def disconnect(self, slot):
        self.slots.remove(slot)

    def emit(self, *args):
        for slot in list(self.slots):
            slot(*args)


class _Widget:
    """Acepta cualquier llamada de armado de UI."""

    def __init__(self, *_args):
        self.name, self.visible, self.props, self.text = "", False, {}, ""

    def setText(self, text):
        self.text = text

    def __getattr__(self, name):
        if name.startswith("__"):
            raise AttributeError(name)
        if name == "clicked":
            return _Signal()
        return lambda *a, **k: None


class _Dialog(_Widget):
    def setObjectName(self, name):
        self.name = name

    def setProperty(self, name, value):
        self.props[name] = value

    def property(self, name):
        return self.props.get(name)

    def objectName(self):
        return self.name

    def isVisible(self):
        return self.visible

    def show(self):
        self.visible = True

    def hide(self):
        self.visible = False

    def accept(self):
        self.visible = False

    reject = accept


class _Timer:
    """QTimer que vence cuando la prueba quiere."""
    single_shots = []

    def __init__(self, parent):
        self.parent, self.timeout, self.active, self.ms = parent, _Signal(), False, None

    @classmethod
    def singleShot(cls, _ms, fn):
        cls.single_shots.append(fn)

    def setSingleShot(self, _on):
        pass

    def start(self, ms):
        self.active, self.ms = True, ms

    def stop(self):
        self.active = False

    def expire(self):
        if self.active:
            self.active = False
            self.timeout.emit()


class ScanWindowTest(unittest.TestCase):
    def setUp(self):
        self.timers = _Timer.single_shots = []
        self.pools = []

        class Pool:
            def __init__(pool, parent):
                pool.parent, pool.threads = parent, 1
                self.pools.append(pool)
                pool.start = self.queue.append

            def setObjectName(pool, name):
                pool.name = name

            def setMaxThreadCount(pool, count):
                pool.threads = count

            @staticmethod
            def globalInstance():
                raise AssertionError("el pool global es de todas las tools")

        self.app = types.SimpleNamespace(
            aboutToQuit=_Signal(),
            findChild=lambda _cls, name: next((p for p in self.pools if p.name == name), None))
        self.queue, self.shown, self.windows = [], [], []
        qtcore = types.SimpleNamespace(
            QObject=type("QObject", (), {}), QRunnable=type("QRunnable", (), {}),
            Signal=_Signal, Qt=types.SimpleNamespace(WA_QuitOnClose=1),
            QCoreApplication=types.SimpleNamespace(instance=lambda: self.app),
            QThreadPool=Pool,
            QTimer=_Timer,
        )
        qtwidgets = types.SimpleNamespace(
            QDialog=_Dialog, QVBoxLayout=_Widget, QHBoxLayout=_Widget, QLabel=_Widget,
            QProgressBar=_Widget, QPushButton=_Widget)
        project = types.SimpleNamespace(guid=lambda: "g1")
        self.projects = [project]
        self.seq = types.SimpleNamespace(project=lambda: project)
        self.readers = []

        def media_reader():
            self.readers.append(types.SimpleNamespace(cancelled=False))
            reader = self.readers[-1]
            reader.cancel = lambda: setattr(reader, "cancelled", True)
            reader.check_cancelled = lambda: None
            return reader

        self.scan_result = [([], [])]

        def scan_shots(roots, folders, reader):
            if reader.cancelled:
                raise scan_mod.ScanCancelled()
            if isinstance(self.scan_result, Exception):
                raise self.scan_result
            return self.scan_result

        note = lambda kind: lambda _parent, _title, text: self.shown.append((kind, text))
        self.ns = _extract(
            ["_scan_pool", "_root_key", "_timeline_check", "_shot_exists_in_timeline", "_import_existing_shot",
             "_open_bulk_dialog", "_open_import_dialog", "_get_shot_name_from_folder",
             "_ScanSignals", "_ScanTask", "_ScanWindow", "_release_scan_window",
             "_running_scan_window", "_scan_in_progress", "_sequence_still_open", "_scan_then", "main"],
            {
                "QtCore": qtcore, "QtWidgets": qtwidgets, "threading": threading,
                "traceback": traceback, "functools": functools, "scan_mod": scan_mod,
                "Color": types.SimpleNamespace(WARNING_TEXT="#fff"), "Style": _Widget(), "apply_ui_font": lambda w: self.windows.append(w),
                "Metric": types.SimpleNamespace(DIALOG_MIN_WIDTH=1, WINDOW_MARGIN=1, SPACING=1),
                "emphasis": str, "debug_print": lambda *a, **k: None, "_open_dialogs": [],
                "_SCAN_POOL_NAME": "pool", "Path": Path, "functools": functools,
                "_SCAN_WINDOW_NAME": "scan", "_SCAN_WINDOW_DELAY_MS": 400,
                "widget_property": lambda w, name, default="": str(w.property(name) or default),
                "_task_folders_for_context": dict,
                "_media_reader": media_reader, "_scan_shots": scan_shots,
                "_mark_latest_cg": lambda *a: None, "_trim_render_slates": lambda *a: None,
                "show_info": note("info"), "show_error": note("error"),
                "show_warning": note("warning"),
                "iter_live_widgets": lambda only_top_level: list(self.windows),
                "without_gc": lambda call, *args: call(*args),
                "safe_widget_call": lambda w, name, default=None: getattr(w, name)(),
                "hiero": types.SimpleNamespace(
                    core=types.SimpleNamespace(projects=lambda: self.projects)),
            })
        self.ready = []
        self.ns["_scan_then"](self.seq, ["C:/PROJA_010_010"], "PROJA_010_010", self._ready)
        self.window = self.windows[0]

    def _ready(self, found, _hide):
        # La espera sigue a la vista mientras se arma la ventana de import.
        self.ready.append((found, self.window.visible))

    def _finish(self):
        self.queue.pop().run()
        for fn in self.timers:
            fn()

    def test_lectura_corta_abre_directo(self):
        self.assertEqual(self.window._show_timer.ms, 400)
        self.assertFalse(self.window.visible)
        self._finish()
        self.assertEqual(self.ready, [([([], [])], False)])

    def test_timer_vencido_despues_del_final_no_muestra_nada(self):
        for label, end in (
            ("termino", lambda w, q: q.pop().run()), ("cancelo", lambda w, q: w.reject()),
            ("cerro nuke", lambda w, q: w._on_quit()),
        ):
            with self.subTest(label):
                self.setUp()
                end(self.window, self.queue)
                self.assertFalse(self.window._show_timer.active)
                # Aunque el evento ya estuviera en la cola de Qt.
                self.window._show_timer.timeout.emit()
                self.assertFalse(self.window.visible)
                self.assertFalse(self.ns["_scan_in_progress"]())

    def test_timer_es_hijo_de_la_ventana(self):
        self.assertIs(self.window._show_timer.parent, self.window)

    def test_abre_al_terminar(self):
        self.window._show_timer.expire()
        self.assertTrue(self.window.visible)
        self.assertEqual(self.ready, [])
        self._finish()
        self.assertEqual(self.ready, [([([], [])], True)])
        self.assertFalse(self.window.visible)
        self.assertEqual(self.ns["_open_dialogs"], [])
        self.assertEqual(self.app.aboutToQuit.slots, [])

    def test_cancelar_no_abre_nada(self):
        self.window.reject()
        self.assertTrue(self.readers[0].cancelled)
        # Viva hasta que el worker avise.
        self.assertEqual(self.ns["_open_dialogs"], [self.window])
        self._finish()
        self.assertEqual((self.ready, self.shown), ([], []))
        self.assertEqual(self.ns["_open_dialogs"], [])

    def test_cancelar_con_el_resultado_ya_en_camino(self):
        task = self.queue.pop()
        self.window.reject()
        task.signals.done.emit([([], [])], "")
        self.assertEqual(self.ready, [])

    def test_cerrar_nuke_durante_el_escaneo(self):
        task = self.queue.pop()
        running = threading.Event()

        def scanning():
            running.set()
            while not self.readers[0].cancelled:
                time.sleep(0.01)
            time.sleep(0.2)
            raise scan_mod.ScanCancelled()
        self.readers[0].check_cancelled = scanning
        threading.Thread(target=task.run).start()
        self.assertTrue(running.wait(5))
        self.app.aboutToQuit.emit()
        self.assertTrue(self.readers[0].cancelled)
        self.assertTrue(task.finished.is_set())
        self.assertEqual(self.ready, [])

    def test_cerrar_nuke_sin_haber_empezado_no_espera(self):
        self.window._task.finished.wait = lambda _s: self.fail("espero a un worker que no arranco")
        self.app.aboutToQuit.emit()
        self.assertTrue(self.readers[0].cancelled)

    def test_pool_propio_y_uno_solo(self):
        self.ns["_scan_then"](self.seq, ["C:/PROJA_010_020"], "PROJA_010_020", self._ready)
        self.assertEqual(len(self.pools), 1)
        self.assertIs(self.pools[0].parent, self.app)
        self.assertGreater(self.pools[0].threads, 1)

    # -- el timeline cambio durante la lectura -------------------------------

    def _import_flow(self, roots, existing):
        """main() completo; devuelve lo que se abrio. existing: shots del timeline."""
        opened = []
        dialog = lambda kind: lambda *args, **kw: opened.append((kind, args, kw)) or _Dialog()
        self.windows[0].reject()
        self.queue.clear()
        self.windows.clear()
        self.scan_result = [([], [])] * len(roots)

        def clip(entry):
            """Un nombre de clip, o la ruta de media de un clip con otro nombre."""
            info = types.SimpleNamespace(filename=lambda: entry)
            media = types.SimpleNamespace(fileinfos=lambda: [info] if "/" in entry else [])
            return types.SimpleNamespace(
                name=lambda: "otro" if "/" in entry else entry,
                source=lambda: types.SimpleNamespace(mediaSource=lambda: media))
        self.seq.videoTracks = lambda: [
            types.SimpleNamespace(items=lambda: [clip(e) for e in existing])]
        self.ns.update({
            "_collect_timeline_shots": lambda _s: [],
            "_shot_frames": lambda *a: 10, "_default_import_items": lambda *a: [],
            "_find_insert_frame": lambda *a: (0, 0, "", ""), "_keep_open": lambda _d: None,
            "bulk_mod": types.SimpleNamespace(
                simulate_bulk_layout=lambda _shots, entries: {"placements": entries}),
            "BulkImportDialog": dialog("bulk"), "ImportShotDialog": dialog("single"),
            "_visible_import_dialog_for_shot": lambda _n: None, "set_debug_context": lambda _n: None,
            "_show_shot_exists_confirm": self._confirm,
            "hiero": types.SimpleNamespace(
                core=types.SimpleNamespace(
                    projects=lambda: self.projects, EffectTrackItem=type("Effect", (), {})),
                ui=types.SimpleNamespace(activeSequence=lambda: self.seq)),
        })
        self.asked, self.answer = [], False
        self.ns["main"](roots)
        return opened

    def _confirm(self, name):
        self.asked.append((name, any(w.visible for w in self.windows)))
        return self.answer

    def test_shot_importado_durante_la_lectura_se_saltea(self):
        existing = ["PROJA_010_030"]
        opened = self._import_flow(
            ["C:/PROJA_010_010", "C:/PROJA_010_020", "C:/PROJA_010_030"], existing)
        existing.append("PROJA_010_010")
        self._finish()
        ((_kind, (_seq, entries), kwargs),) = opened
        self.assertEqual([e["shot_name"] for e in entries], ["PROJA_010_020"])
        self.assertEqual(kwargs["skipped"], ["PROJA_010_030", "PROJA_010_010"])
        self.assertEqual(self.shown, [])

    def test_por_la_media_y_sin_confundir_nombres_parecidos(self):
        existing = []
        opened = self._import_flow(["C:/PROJA_010_010", "C:/PROJA_010_010_SUP"], existing)
        existing.append("c:/proja_010_010_sup/Comp/a.exr")
        self._finish()
        self.assertEqual(opened[0][2]["skipped"], ["PROJA_010_010_SUP"])

    def test_no_queda_ninguno(self):
        existing = []
        roots = ["C:/PROJA_010_010", "C:/PROJA_010_020"]
        opened = self._import_flow(roots, existing)
        existing += ["PROJA_010_010", "PROJA_010_020"]
        self._finish()
        self.assertEqual(opened, [])
        self.assertEqual([kind for kind, _t in self.shown], ["info"])

    def test_un_shot_que_aparece_durante_la_lectura_se_pregunta(self):
        for answer, count in ((False, 0), (True, 1)):
            with self.subTest(answer=answer):
                self.setUp()
                existing = []
                opened = self._import_flow(["C:/PROJA_010_010"], existing)
                self.windows[0]._show_timer.expire()
                self.answer = answer
                existing.append("PROJA_010_010")
                self._finish()
                self.assertEqual(self.asked, [("PROJA_010_010", False)])  # sin la espera detras
                self.assertEqual(len(opened), count)

    def test_si_ya_se_pregunto_no_se_repite(self):
        self._confirm = lambda name: self.asked.append(name) or True
        opened = self._import_flow(["C:/PROJA_010_010"], ["PROJA_010_010"])
        self._finish()
        self.assertEqual((self.asked, len(opened)), (["PROJA_010_010"], 1))

    # -- otro pedido durante la lectura --------------------------------------

    def _note(self):
        return self.window._note.text

    def test_otros_shots_se_dicen_en_la_espera(self):
        self.ns["main"](["C:/PROJA_010_010/", "C:\\PROJA_010_020"])
        self.assertIn("Not added to this import: PROJA_010_020.", self._note())
        self.ns["main"](["C:/PROJA_010_030"])
        self.assertIn("PROJA_010_020, PROJA_010_030.", self._note())
        self.ns["main"](["C:/PROJA_010_04%d" % i for i in range(3)])
        self.assertIn("5 more shots", self._note())
        self.assertEqual(self.shown, [])

    def test_el_mismo_pedido_no_lleva_texto(self):
        self.ns["main"](["c:\\proja_010_010\\"])
        self.assertEqual(self._note(), "")
        # Tampoco si alguno se habia salteado por estar en el timeline.
        roots = ["C:/PROJA_010_010", "C:/PROJA_010_020"]
        self._import_flow(roots, ["PROJA_010_020"])
        self.ns["main"](roots)
        self.assertEqual(self.windows[0]._note.text, "")

    def test_el_boton_durante_la_lectura(self):
        self.ns["main"]()
        self.assertIn("when this one finishes", self._note())

    def test_falla_al_armar_no_dice_que_no_se_pudo_leer(self):
        def broken(_found, _hide):
            raise ValueError("sin armar")
        self.window._on_ready = broken
        self._finish()
        self.assertEqual(self.shown, [
            ("error", "The import window could not be opened.\n\nsin armar")])

    def test_doble_disparo_con_la_espera_a_la_vista(self):
        self.window._show_timer.expire()
        self.assertTrue(self.ns["_scan_in_progress"]())

    def test_el_log_no_se_pisa_durante_el_escaneo(self):
        # setup_debug_logging() lo vacia salvo que haya una ventana en curso.
        tree = ast.parse(IMPORT_PATH.read_text(encoding="utf-8-sig"))
        setup = next(n for n in tree.body if getattr(n, "name", "") == "setup_debug_logging")
        self.assertIn("_running_scan_window", {
            n.func.id for n in ast.walk(setup)
            if isinstance(n, ast.Call) and isinstance(n.func, ast.Name)})
        self.assertFalse(self.window.visible)
        self.assertIs(self.ns["_running_scan_window"](), self.window)

    def test_doble_disparo(self):
        self.assertFalse(self.window.visible)
        self.ns["main"](["C:/PROJA_010_020"])
        self.assertEqual(len(self.windows), 1)
        self.assertEqual(len(self.queue), 1)
        # Sin cartel modal: la espera aparece ya, sin esperar al timer.
        self.assertEqual(self.shown, [])
        self.assertTrue(self.window.visible)
        self.assertTrue(self.window._show_timer.active)
        # Y el primero termina como siempre: abre el import y se cierra.
        self._finish()
        self.assertEqual(len(self.ready), 1)
        self.assertEqual(self.shown, [])
        self.assertFalse(self.window.visible)
        self.assertFalse(self.ns["_scan_in_progress"]())

    def test_doble_disparo_y_cancelar(self):
        self.ns["main"](["C:/PROJA_010_020"])
        self.window.reject()
        self.assertFalse(self.window.visible)
        self.assertFalse(self.ns["_scan_in_progress"]())
        self.assertFalse(self.window.visible)
        self._finish()
        self.assertEqual((self.ready, self.shown), ([], []))

    def test_proyecto_cerrado_durante_el_escaneo(self):
        self.projects.clear()
        self._finish()
        self.assertEqual(self.ready, [])
        self.assertEqual([kind for kind, _text in self.shown], ["warning"])

    def test_un_error_se_ve(self):
        self.scan_result = PermissionError("sin acceso")
        self._finish()
        self.assertEqual(self.ready, [])
        self.assertEqual(self.shown[0][0], "error")
        self.assertIn("could not be read.\n\nsin acceso", self.shown[0][1])
        self.assertFalse(self.window.visible)


if __name__ == "__main__":
    unittest.main()
