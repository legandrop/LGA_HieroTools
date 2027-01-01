"""Al cortar el motor de Locate no queda vivo ningun proceso suyo.

La ventana lo corta con kill() al cerrarse. Se corre el motor real, con el
Python y los ffmpeg del pack y una pelicula sintetica, y se lo mata en los dos
momentos en que dejaba procesos: el indice del video y la busqueda.
"""

import array
import ctypes
from ctypes import wintypes
import importlib.util
import json
import os
from pathlib import Path
import shutil
import struct
import subprocess
import tempfile
import threading
import time
import unittest
import zlib

ROOT = Path(__file__).resolve().parents[1]
PANEL = ROOT / "LGA_NKS_Review_Panel_py"
ENGINE = "LGA_NKS_ShotMarks_Locate_Engine.py"
PYTHON = ROOT / "LGA_NKS_Shared" / "OIIO_Win" / "bin" / "python" / "python.exe"
FFMPEG = ROOT / "LGA_NKS_Shared" / "FFmpeg_Win" / "bin" / "ffmpeg_lga.exe"
FFPROBE = FFMPEG.with_name("ffprobe.exe")

WIDTH, HEIGHT = 160, 90
MOVIE_FRAMES = 400000   # al ffmpeg del indice le lleva bastante mas que GONE_TIMEOUT
INDEX_FRAMES = 20000
WORKERS = 2
RUN_TIMEOUT = 60        # el motor no llego a la etapa buscada
GONE_TIMEOUT = 5        # los hijos siguen vivos


def png():
    def chunk(kind, data):
        return (struct.pack(">I", len(data)) + kind + data
                + struct.pack(">I", zlib.crc32(kind + data)))
    row = b"\x00" + bytes((x * 255 // WIDTH) for x in range(WIDTH) for _ in range(3))
    return (b"\x89PNG\r\n\x1a\n" + chunk(b"IHDR", struct.pack(">IIBBBBB", WIDTH, HEIGHT, 8, 2, 0, 0, 0))
            + chunk(b"IDAT", zlib.compress(row * HEIGHT)) + chunk(b"IEND", b""))


def write_movie(path, image, frames):
    """MOV a 24 fps con `frames` cuadros que apuntan todos a la misma imagen."""
    def atom(kind, *parts):
        data = b"".join(parts)
        return struct.pack(">I4s", len(data) + 8, kind) + data

    def ints(*values):
        return struct.pack(">%dI" % len(values), *values)

    matrix = ints(0x10000, 0, 0, 0, 0x10000, 0, 0, 0, 0x40000000)
    ftyp = atom(b"ftyp", b"qt  ", ints(0), b"qt  ")
    entry = atom(b"png ", bytes(6), struct.pack(">H", 1), bytes(16), struct.pack(">HH", WIDTH, HEIGHT),
                 ints(72 << 16, 72 << 16, 0), struct.pack(">H", 1), bytes(32), struct.pack(">Hh", 24, -1))
    stbl = atom(b"stbl", atom(b"stsd", ints(0, 1), entry), atom(b"stts", ints(0, 1, frames, 1)),
                atom(b"stsc", ints(0, 1, 1, 1, 1)), atom(b"stsz", ints(0, len(image), frames)),
                atom(b"stco", ints(0, frames), ints(len(ftyp) + 8) * frames))
    url = atom(b"dinf", atom(b"dref", ints(0, 1), atom(b"url ", ints(1))))
    mdia = atom(b"mdia", atom(b"mdhd", ints(0, 0, 0, 24, frames, 0)),
                atom(b"hdlr", ints(0), b"mhlrvide", bytes(13)),
                atom(b"minf", atom(b"vmhd", ints(1, 0, 0)), url, stbl))
    tkhd = atom(b"tkhd", ints(7, 0, 0, 1, 0, frames, 0, 0, 0, 0), matrix, ints(WIDTH << 16, HEIGHT << 16))
    mvhd = atom(b"mvhd", ints(0, 0, 0, 24, frames, 0x10000), bytes(12), matrix, bytes(24), ints(2))
    path.write_bytes(ftyp + atom(b"mdat", image) + atom(b"moov", mvhd, atom(b"trak", tkhd, mdia)))


class ProcessGroup:
    """Job Object de la prueba: cuenta los procesos vivos del motor, hijos
    incluidos, y los cierra al final aunque la prueba falle."""

    def __init__(self):
        self.k32 = ctypes.WinDLL("kernel32", use_last_error=True)
        self.k32.CreateJobObjectW.restype = wintypes.HANDLE
        self.k32.CreateJobObjectW.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR]
        self.k32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
        self.k32.QueryInformationJobObject.argtypes = [
            wintypes.HANDLE, ctypes.c_int, wintypes.LPVOID, wintypes.DWORD, wintypes.LPVOID]
        self.k32.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
        self.k32.CloseHandle.argtypes = [wintypes.HANDLE]
        self.handle = self.k32.CreateJobObjectW(None, None)

    def add(self, process):
        if not self.k32.AssignProcessToJobObject(self.handle, int(process._handle)):
            raise ctypes.WinError(ctypes.get_last_error())

    def alive(self):
        # JOBOBJECT_BASIC_ACCOUNTING_INFORMATION: cuatro tiempos de 64 bits y
        # cuatro DWORD; el tercero es ActiveProcesses.
        data = (wintypes.DWORD * 12)()
        if not self.k32.QueryInformationJobObject(self.handle, 1, data, ctypes.sizeof(data), None):
            raise ctypes.WinError(ctypes.get_last_error())
        return data[10]

    def wait_empty(self, seconds):
        limit = time.monotonic() + seconds
        while self.alive() and time.monotonic() < limit:
            time.sleep(0.02)
        return self.alive()

    def kill(self):
        self.k32.TerminateJobObject(self.handle, 1)

    def close(self):
        self.kill()
        self.wait_empty(10)
        self.k32.CloseHandle(self.handle)


@unittest.skipUnless(os.name == "nt", "Windows")
class KilledEngineTests(unittest.TestCase):
    def setUp(self):
        temp = tempfile.TemporaryDirectory()
        self.addCleanup(self._remove, temp)
        self.root = Path(temp.name)
        # Copia del motor: su log va al lado y no pisa el de una corrida real.
        for name in (ENGINE, "LGA_NKS_ShotMarks_Sheet.py", "LGA_NKS_ShotMarks_EDL.py"):
            shutil.copy2(str(PANEL / name), str(self.root / name))
        self.image = png()
        self.movie = self.root / "movie.mov"
        write_movie(self.movie, self.image, MOVIE_FRAMES)

    def _remove(self, temp):
        # Windows suelta los archivos de un proceso un momento despues de que
        # deja de contar como vivo.
        limit = time.monotonic() + 10
        while True:
            try:
                return temp.cleanup()
            except OSError:
                if time.monotonic() > limit:
                    raise
                time.sleep(0.1)

    def _start_engine(self, thumbs):
        """(proceso, grupo) del motor con `thumbs` filas, con tope de tiempo."""
        thumb = self.root / "thumb.png"
        thumb.write_bytes(self.image)
        rows = [{"row": n, "shot": "PROJA_001_%04d" % n, "status": "", "sha1": "%040x" % n,
                 "file": str(thumb)} for n in range(1, thumbs + 1)]
        job = self.root / "job.json"
        job.write_text(json.dumps({
            "ffmpeg": str(FFMPEG), "ffprobe": str(FFPROBE), "video": str(self.movie),
            "cache_dir": str(self.root), "rows": rows, "out": str(self.root / "result.json"),
            "workers": WORKERS}), encoding="utf-8")
        group = ProcessGroup()
        self.addCleanup(group.close)
        process = subprocess.Popen([str(PYTHON), "-I", "-B", str(self.root / ENGINE), str(job)],
                                   stdout=subprocess.PIPE, stderr=subprocess.DEVNULL,
                                   creationflags=subprocess.CREATE_NO_WINDOW)
        self.addCleanup(process.stdout.close)
        group.add(process)
        watchdog = threading.Timer(RUN_TIMEOUT, group.kill)
        watchdog.start()
        self.addCleanup(watchdog.cancel)
        return process, group

    def _kill_engine_at(self, stage, children):
        """Corre el motor, lo mata en el primer aviso de `stage` y devuelve
        cuantos procesos suyos quedan despues de GONE_TIMEOUT."""
        process, group = self._start_engine(60)
        events = []
        for line in process.stdout:
            events.append(json.loads(line))
            if events[-1].get("stage") == stage:
                break
        else:
            self.fail("El motor termino sin llegar a %s: %s" % (stage, events[-3:]))
        self.assertGreaterEqual(group.alive(), 1 + children)
        process.kill()
        process.wait(10)
        return group.wait_empty(GONE_TIMEOUT)

    def test_killed_while_indexing_leaves_no_ffmpeg(self):
        self.assertEqual(self._kill_engine_at("index", 1), 0)

    def test_killed_while_searching_leaves_no_workers(self):
        # Con el indice ya en cache, el motor va directo a la busqueda.
        spec = importlib.util.spec_from_file_location("locate_engine_orphans", PANEL / ENGINE)
        engine = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(engine)
        folder = self.root / "index" / engine.video_key(str(self.movie))
        folder.mkdir(parents=True)
        # El mismo gradiente que el thumb: todos los cuadros se parecen y cada
        # busqueda compara la pelicula entera, asi sigue en curso al matarlo.
        (folder / "d8.bin").write_bytes(bytes(range(0, 90, 10)) * 8 * INDEX_FRAMES)
        (folder / "g32.bin").write_bytes(bytes(range(0, 256, 8)) * 18 * INDEX_FRAMES)
        scores = array.array("f", [0.0]) * INDEX_FRAMES
        (folder / "scd.bin").write_bytes(scores.tobytes())
        (folder / "meta.json").write_text(json.dumps({"frames": INDEX_FRAMES}), encoding="utf-8")
        self.assertEqual(self._kill_engine_at("match", WORKERS), 0)

    def test_without_a_job_object_the_engine_still_works(self):
        engine = self.root / ENGINE
        source = engine.read_text(encoding="utf-8")
        head = "def _tie_children():\n"
        self.assertIn(head, source)
        engine.write_text(source.replace(head, head + '    raise OSError("simulado")\n'), encoding="utf-8")
        write_movie(self.movie, self.image, 48)
        process, _group = self._start_engine(2)
        output = process.stdout.read().decode("utf-8", "replace")
        self.assertEqual(process.wait(10), 0, output)
        self.assertTrue((self.root / "result.json").is_file())
        log = (self.root / "logs" / "DebugPy_LGA_NKS_ShotMarks_Locate_Engine.log").read_text(encoding="utf-8")
        self.assertIn("Sin Job Object (simulado)", log)


if __name__ == "__main__":
    unittest.main()
