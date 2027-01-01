"""
____________________________________________________________________

  LGA_import_shots_scan v1.01 | Lega

  Lee la metadata de los EXR y MOV de Import Shots con oiiotool y
  ffprobe. Solo disco y procesos: sin hiero, nuke ni Qt, porque corre en
  un hilo aparte.

  Los EXR van juntos en pocas llamadas a oiiotool y los MOV en hasta
  cuatro ffprobe a la vez. Un EXR ilegible corta la llamada: se conserva
  lo leido antes, ese se lee aparte y el resto sigue junto. Si la salida
  no se puede repartir archivo por archivo sin dudas, se leen de a uno.

  v1.01: La resolucion, los canales y la compresion ya no salen del nombre
         de la carpeta ("2048x858", "Compression Tests").
  v1.00: Version inicial, con los lectores que estaban en LGA_import_shots.
____________________________________________________________________
"""

import json
import locale
import re
import subprocess
import threading
from concurrent.futures import ThreadPoolExecutor
from pathlib import Path

MAX_PROCESSES = 4
# Windows corta la linea de comandos en 32767 caracteres.
MAX_COMMAND_CHARS = 24000
MAX_BATCH_FILES = 40
# Con tantos ilegibles en un grupo, lo que queda se lee de a uno.
MAX_BATCH_CUTS = 4
EXR_TIMEOUT = 10
MOV_TIMEOUT = 15
# oiiotool los toma como comodin de secuencia (# @ %) o expresion ({): un solo
# archivo asi hace fallar a todos los que van en la misma llamada.
_BATCH_UNSAFE = re.compile(r"[#@%{}]")

NO_EXR = (None,) * 7
NO_MOV = (None,) * 5


class ScanCancelled(Exception):
    """El usuario cancelo, o se esta cerrando Nuke Studio."""


def parse_exr_info(out):
    """(w, h, fps, compresion, bit depth, canales, PAR) de `oiiotool --info -v`."""
    w, h, fps, comp, bitdepth, channels, par = NO_EXR
    # "path/to/file.exr:  1920 x 1080, 3 channel, half openexr"
    m = re.search(r"(\d+)\s*x\s*(\d+),\s*(\d+)\s*channel,\s*(\w+)", out)
    if m:
        w, h = int(m.group(1)), int(m.group(2))
        channels = int(m.group(3))
        bitdepth = m.group(4)
    else:
        # Despues de ":": el error de un ilegible trae la ruta, y una carpeta
        # "2048x858" no es la resolucion.
        m = re.search(r":\s+(\d+)\s*x\s*(\d+)", out)
        if m:
            w, h = int(m.group(1)), int(m.group(2))
            rest = out[m.end():]
            m = re.search(r"(\d+)\s*channel", rest)
            if m:
                channels = int(m.group(1))
            m = re.search(r"channel,\s*(\w+)", rest)
            if m:
                bitdepth = m.group(1)
    # 'framesPerSecond: 24/1'  o  'framesPerSecond: 24'
    m = re.search(r'[Ff]rames[Pp]er[Ss]econd[:\s]+"?(\d+)/(\d+)"?', out)
    if m:
        num, den = int(m.group(1)), int(m.group(2))
        if den:
            fps = float(num) / float(den)
    if fps is None:
        m = re.search(r'[Ff]rames[Pp]er[Ss]econd[:\s]+"?([\d.]+)"?', out)
        if m:
            try:
                fps = float(m.group(1))
            except Exception:
                pass
    # '    compression: "zip"'  o  '    compression: dwaa'
    # Al principio de su linea: "Compression Tests" puede ser una carpeta.
    m = re.search(r'^\s+compression[:\s]+"?([A-Za-z0-9_]+)"?', out, re.IGNORECASE | re.MULTILINE)
    if m:
        comp = m.group(1)
    # '    PixelAspectRatio: 1'  o  '    PixelAspectRatio: 2'
    m = re.search(r'[Pp]ixel[Aa]spect[Rr]atio[:\s]+"?([\d.]+)"?', out)
    if m:
        try:
            par = float(m.group(1))
        except Exception:
            pass
    return w, h, fps, comp, bitdepth, channels, par


def _as_printed(path):
    """
    La ruta como se ve en la salida: oiiotool la escribe en UTF-8 y Python la
    lee con la pagina de codigos de la PC.
    """
    return path.encode("utf-8").decode(locale.getpreferredencoding(False))


def cut_by(err, paths, done):
    """
    True si el error es por paths[done], el que seguia a los `done` ya leidos, y
    por ningun otro. Si nombra a uno ya leido, ese bloque pudo quedar cortado.
    """
    # Despues de esto repite el comando, con todas las rutas.
    message = err.split("Full command line was:")[0]
    if done >= len(paths) or message.count("oiiotool ERROR") != 1:
        return False
    named = [i for i, p in enumerate(paths) if '"%s"' % _as_printed(p) in message]
    return named == [done]


def split_batch_output(out, paths):
    """
    Reparte la salida de `oiiotool --info -v a.exr b.exr ...`: un texto por
    archivo, en el orden de `paths`. Puede traer menos que los pedidos, si la
    llamada se corto. None si no se puede asignar sin dudas.

    Cada archivo abre con "Reading <ruta>" y sigue con "<ruta> : W x H ...".
    Tienen que ser los primeros de `paths`, una sola vez y en ese orden.
    """
    try:
        expected = [_as_printed(p) for p in paths]
    except UnicodeError:
        return None
    blocks = []
    for line in out.splitlines(True):
        if line.startswith("Reading "):
            blocks.append([line])
        elif blocks:
            blocks[-1].append(line)
        elif line.strip():
            return None
    if len(blocks) > len(expected):
        return None
    for block, path in zip(blocks, expected):
        if block[0].rstrip("\r\n") != "Reading " + path:
            return None
        if len(block) < 2 or not re.match(
                re.escape(path) + r"\s*:\s+\d+\s*x\s*\d+", block[1]):
            return None
    return ["".join(block) for block in blocks]


def make_batches(paths, prefix_chars=0):
    """Parte `paths` en grupos que entran en una linea de comandos."""
    batches, size = [], 0
    for path in paths:
        cost = len(subprocess.list2cmdline([path])) + 1
        if (not batches or len(batches[-1]) >= MAX_BATCH_FILES
                or size + cost > MAX_COMMAND_CHARS):
            batches.append([])
            size = prefix_chars
        batches[-1].append(path)
        size += cost
    return batches


class MediaPaths:
    """Hace de lector en la primera pasada: solo anota que habra que leer."""

    def __init__(self):
        self.exrs, self.movs = [], []

    def read_exr(self, path):
        self.exrs.append(str(path))
        return NO_EXR

    def read_mov(self, path):
        self.movs.append(str(path))
        return NO_MOV


class MediaReader:
    """
    Lector de metadata. read_exr() y read_mov() leen un archivo; preload() lee
    muchos juntos y deja el resultado listo para esas dos.
    cancel() se puede llamar desde otro hilo: mata los procesos en curso.
    """

    def __init__(self, oiiotool, ffprobe, log=None, popen_kwargs=None):
        self._oiiotool = oiiotool
        self._ffprobe = ffprobe
        self._log = log or (lambda *args, **kwargs: None)
        self._popen_kwargs = dict(popen_kwargs or {})
        self._lock = threading.Lock()
        self._procs = set()
        self._cancelled = False
        self._cache = {}

    # -- cancelacion ---------------------------------------------------

    def cancel(self):
        with self._lock:
            self._cancelled = True
            procs = list(self._procs)
        for proc in procs:
            try:
                proc.kill()
            except OSError:
                pass

    def check_cancelled(self):
        if self._cancelled:
            raise ScanCancelled()

    def _run(self, cmd, timeout):
        """Como subprocess.run(capture_output, text, timeout), pero cancelable."""
        self.check_cancelled()
        proc = subprocess.Popen(
            cmd, stdout=subprocess.PIPE, stderr=subprocess.PIPE, text=True,
            **self._popen_kwargs)
        with proc:
            with self._lock:
                self._procs.add(proc)
                cancelled = self._cancelled
            try:
                if cancelled:
                    raise ScanCancelled()
                out, err = proc.communicate(timeout=timeout)
            except subprocess.TimeoutExpired:
                proc.kill()
                proc.communicate()
                raise
            except BaseException:
                proc.kill()
                raise
            finally:
                with self._lock:
                    self._procs.discard(proc)
        self.check_cancelled()
        return proc.returncode, out, err

    # -- de a uno ------------------------------------------------------

    def read_exr(self, path):
        path = str(path)
        if path in self._cache:
            return self._cache[path]
        if not (self._oiiotool and self._oiiotool.exists()):
            self._log("read_exr: oiiotool no disponible", level="warning")
            return NO_EXR
        try:
            _rc, out, err = self._run(
                [str(self._oiiotool), "--info", "-v", path], EXR_TIMEOUT)
            meta = parse_exr_info(out + err)
        except ScanCancelled:
            raise
        except Exception as e:
            self._log("read_exr error en %s: %s" % (Path(path).name, e), level="error")
            return NO_EXR
        self._log("EXR meta %s: %s" % (Path(path).name, meta))
        return meta

    def read_mov(self, path):
        """(w, h, fps, codec, nb_frames) de un MOV/MXF via ffprobe (JSON)."""
        path = str(path)
        if path in self._cache:
            return self._cache[path]
        w, h, fps, codec, nb_frames = NO_MOV
        if not (self._ffprobe and self._ffprobe.exists()):
            self._log("read_mov: ffprobe no disponible", level="warning")
            return NO_MOV
        try:
            _rc, out, _err = self._run(
                [str(self._ffprobe), "-v", "quiet", "-print_format", "json",
                 "-show_streams", path], MOV_TIMEOUT)
            data = json.loads(out)
            for stream in data.get("streams", []):
                if stream.get("codec_type") == "video":
                    w     = stream.get("width")
                    h     = stream.get("height")
                    codec = stream.get("codec_name")
                    rfr   = stream.get("r_frame_rate", "")
                    if "/" in rfr:
                        num, den = rfr.split("/")
                        try:
                            fps = float(num) / float(den)
                        except Exception:
                            pass
                    # nb_frames: campo directo o calculado desde duracion * fps
                    raw_nb = stream.get("nb_frames")
                    if raw_nb:
                        try:
                            nb_frames = int(raw_nb)
                        except Exception:
                            pass
                    if nb_frames is None and fps and stream.get("duration"):
                        try:
                            nb_frames = int(round(float(stream["duration"]) * fps))
                        except Exception:
                            pass
                    break
            self._log("MOV meta %s: %sx%s fps=%s codec=%s frames=%s" % (
                Path(path).name, w, h, fps, codec, nb_frames))
        except ScanCancelled:
            raise
        except Exception as e:
            self._log("read_mov error en %s: %s" % (Path(path).name, e), level="error")
        return w, h, fps, codec, nb_frames

    # -- todos juntos --------------------------------------------------

    def _read_exr_batch(self, paths):
        """
        ({ruta: metadata}, rutas a leer de a uno) de un grupo.

        Sin `--missingfile black`: haria seguir al grupo despues de un EXR
        ilegible, pero lo que promete es una imagen negra en su lugar, y esa
        resolucion inventada no puede llegar a la tabla.
        """
        found, singles = {}, []
        for _cut in range(MAX_BATCH_CUTS):
            if len(paths) < 2:
                break
            try:
                rc, out, err = self._run(
                    [str(self._oiiotool), "--info", "-v"] + paths,
                    EXR_TIMEOUT + 0.5 * len(paths))
                texts = split_batch_output(out, paths)
                whole = not rc and not err.strip() and len(texts or ()) == len(paths)
                if texts is None or not (whole or cut_by(err, paths, len(texts))):
                    self._log("grupo de %d EXR sin resultado claro (rc=%s)" % (
                        len(paths), rc), level="warning")
                    break
            except ScanCancelled:
                raise
            except Exception as e:
                self._log("grupo de %d EXR: %s" % (len(paths), e), level="warning")
                break
            found.update((p, parse_exr_info(text)) for p, text in zip(paths, texts))
            if whole:
                return found, singles
            # El que corto se lee aparte y el grupo sigue con los de despues.
            singles.append(paths[len(texts)])
            paths = paths[len(texts) + 1:]
        return found, singles + paths

    def preload(self, exrs, movs):
        exrs, movs = list(dict.fromkeys(exrs)), list(dict.fromkeys(movs))
        singles, batches = exrs, []
        if self._oiiotool and self._oiiotool.exists():
            singles = [p for p in exrs if _BATCH_UNSAFE.search(p)]
            batches = make_batches(
                [p for p in exrs if not _BATCH_UNSAFE.search(p)],
                len(str(self._oiiotool)) + 20)
        found = {}
        with ThreadPoolExecutor(MAX_PROCESSES) as pool:
            mov_jobs = [(p, pool.submit(self.read_mov, p)) for p in movs]
            batch_jobs = [pool.submit(self._read_exr_batch, b) for b in batches]
            for job in batch_jobs:
                metas, pending = job.result()
                found.update(metas)
                singles = singles + pending
            exr_jobs = [(p, pool.submit(self.read_exr, p)) for p in singles]
            for path, job in mov_jobs + exr_jobs:
                found[path] = job.result()
        self._cache.update(found)
        self._log("metadata: %d EXR en %d grupos (%d de a uno), %d MOV" % (
            len(exrs), len(batches), len(singles), len(movs)))
