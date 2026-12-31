"""
____________________________________________________________________

  LGA_NKS_ConvertToDWAA v1.06 | Lega

  Convierte a DWAA las secuencias EXR de los clips seleccionados en el
  timeline, en su misma carpeta, y borra los originales al terminar bien.
  Existe para liberar disco: plates y comps en PIZ/ZIP que ya no hace
  falta conservar sin perdida.

  No convierte nada por su cuenta: suma un job por secuencia a la cola
  global de transcode del pack (la misma de Import Shot) y abre su
  ventana. El move a Originals/, el convert, la restauracion ante fallo y
  el borrado verificado son los de TranscodeWorker. No toca el espacio de
  color: solo cambia la compresion.

  Detalle, decisiones y mediciones: docs/Docu_ConvertToDWAA.md

  v1.06: Los clips seleccionados que ya eran DWAA se refrescan juntos, con
         un solo recorrido del bin (refresh_clips_for_folders) y no uno por
         carpeta. Al terminar cada job se sigue refrescando en el momento.
  v1.05: Los jobs entran a la Transcode Queue en pausa (flag start_paused):
         encolar no mueve originales, no convierte ni hace rescan hasta que
         Lega aprieta Play en la ventana de la cola. Pedido de Lega: juntar
         todos los clips sin olvidarse de ninguno y convertir despues, con
         Studio recien abierto (tras un Convert, NKS queda lento hasta
         reiniciar; ver docs/Docu_Fuga_Handles.md).
  v1.04: El log anota los handles del proceso y los hilos de Python al
         empezar y al terminar el refresh de clips de cada carpeta
         ([Handles]), para rastrear la fuga de handles de NKS
         (docs/Docu_Fuga_Handles.md).
  v1.03: Sin cartel de confirmacion: apretar el boton encola directo. Lo
         descartado de una seleccion mixta va solo al log; el cartel queda
         para cuando no hay nada que convertir.
  v1.02: Un comp de Nuke convertido seguia diciendo PIZ en NKS: el EXR trae
         un atributo de TEXTO compressionName que la recompresion copiaba.
         El convertidor ya lo corrige (LGA_EXR_Convert v1.01). Aca, un clip
         seleccionado que ya es DWAA y trae ese texto viejo se corrige
         (solo header, sin tocar pixeles) antes del rescan.
  v1.01: Al terminar una conversion el visor quedaba clavado y el clip
         seguia informando la compresion vieja: el refresco llamaba a
         viewer.flushCache(), que en NKS 17 deja el visor sin leer mas y
         anula el rescan. Ahora solo se hace clip.rescan(). Ademas, un clip
         que ya es DWAA en disco se rescanea al apretar el boton, para
         corregir la compresion vieja que NKS pueda seguir mostrando.
  v1.00: Version inicial.
____________________________________________________________________
"""

from __future__ import annotations

import importlib
import logging
import os
import re
import subprocess
import time
from pathlib import Path

import hiero.core
import hiero.ui

from LGA_NKS_Shared.LGA_QtAdapter_HieroTools import QtCore
from LGA_NKS_Shared.LGA_NKS_MessageBox import show_info

DEBUG = False  # consola; el .log se escribe siempre

SHARED_DIR = Path(__file__).resolve().parent.parent / "LGA_NKS_Shared"
OIIOTOOL = SHARED_DIR / "OIIO_Win" / "oiiotool.exe"

WINDOW_ID = "edit_convert_dwaa"
TARGET_COMPRESSION = "dwaa"
DWA_LEVEL = 45
# Compresiones que ya son DWA: no se recomprimen (seria perder calidad dos veces).
_ALREADY_DWA = ("dwaa", "dwab")
_ALREADY_PREFIX = "already "  # arranque del motivo de descarte de esas carpetas
_FRAME_RE = re.compile(r"^(?P<prefix>.*?)(?P<frame>\d+)\.exr$", re.IGNORECASE)

_QUEUE_MODULE = "LGA_NKS_Edit_Panel_py.LGA_import_shots_transcode_queue"
_QUEUE_UI_MODULE = "LGA_NKS_Edit_Panel_py.LGA_import_shots_transcode_queue_ui"

# Textos visibles (ingles), fuera de la logica.
TITLE = "Convert to DWAA"
MSG_NO_SELECTION = "Select one or more EXR clips in the timeline."
MSG_NOTHING_TO_CONVERT = "Nothing to convert."
MSG_SCAN_BUSY = "Still checking the previous selection. Try again in a moment."


# ── Log a archivo (pisado en cada corrida) ───────────────────────────────────

def _setup_log():
    log_path = Path(__file__).resolve().parent.parent / "logs" / "DebugPy_ConvertToDWAA.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)
    logger = logging.getLogger("convert_to_dwaa_logger")
    logger.setLevel(logging.DEBUG)
    logger.propagate = False
    for handler in list(logger.handlers):
        logger.removeHandler(handler)
        try:
            handler.close()
        except Exception:
            pass
    handler = logging.FileHandler(str(log_path), mode="w", encoding="utf-8")
    handler.setFormatter(logging.Formatter("[%(asctime)s] %(message)s", "%H:%M:%S"))
    logger.addHandler(handler)
    return logger


_logger = _setup_log()


def debug_print(*message):
    msg = " ".join(str(m) for m in message)
    _logger.info(msg)
    if DEBUG:
        print(msg)


def _handles_log_text():
    """Handles e hilos del proceso para el log (rastreo de la fuga). Nunca falla."""
    try:
        from LGA_NKS_Shared.LGA_NKS_ProcessStats import process_stats

        return process_stats()
    except Exception:
        return "handles=?"


# ── Seleccion del timeline (hilo principal) ──────────────────────────────────

def _selected_exr_folders():
    """Carpetas de secuencia EXR de los clips seleccionados, sin repetir.

    Devuelve (candidatos, descartados). Cada candidato es un dict con la carpeta,
    el nombre de archivo del clip y el nombre del shot (para la columna de la cola).
    """
    seq = hiero.ui.activeSequence()
    if not seq:
        return [], []
    selection = hiero.ui.getTimelineEditor(seq).selection()
    candidates, rejected, seen = [], [], set()
    for item in selection:
        if not isinstance(item, hiero.core.TrackItem):
            continue  # efectos, transiciones
        try:
            filename = item.source().mediaSource().fileinfos()[0].filename()
        except Exception as exc:
            rejected.append((item.name(), "no media (%s)" % exc))
            continue
        filename = str(filename or "")
        if not filename.lower().endswith(".exr"):
            rejected.append((item.name(), "not an EXR sequence"))
            continue
        folder = os.path.dirname(filename)
        key = os.path.normcase(os.path.normpath(folder))
        if key in seen:
            continue
        seen.add(key)
        candidates.append({
            "folder": folder,
            "clip_file": os.path.basename(filename),
            "shot_name": item.name(),
        })
    return candidates, rejected


# ── Chequeo de cada carpeta (hilo de trabajo: toca disco y lanza oiiotool) ───

def _read_header(exr_path):
    """(ancho, alto, compresion, fps) del EXR con el oiiotool del pack."""
    extra = {}
    if os.name == "nt":
        extra["creationflags"] = subprocess.CREATE_NO_WINDOW
    result = subprocess.run(
        [str(OIIOTOOL), "--info", "-v", str(exr_path)],
        capture_output=True, text=True, timeout=30, **extra
    )
    out = (result.stdout or "") + (result.stderr or "")
    width = height = fps = None
    m = re.search(r"(\d+)\s*x\s*(\d+),\s*\d+\s*channel", out)
    if m:
        width, height = int(m.group(1)), int(m.group(2))
    m = re.search(r'^\s*compression:\s*"?([A-Za-z0-9_]+)"?', out, re.MULTILINE)
    compression = m.group(1).lower() if m else None
    m = re.search(r"[Ff]rames[Pp]er[Ss]econd[:\s]+\"?(\d+)/(\d+)", out)
    if m and int(m.group(2)):
        fps = float(m.group(1)) / float(m.group(2))
    return width, height, compression, fps


def _check_folder(candidate):
    """Devuelve (item, "") si la carpeta se puede convertir, o (None, motivo)."""
    folder = Path(candidate["folder"])
    if not folder.is_dir():
        return None, "folder not found (offline media)"
    names = sorted(n for n in os.listdir(str(folder)) if n.lower().endswith(".exr"))
    if not names:
        return None, "no EXR files in the folder"

    # El worker mueve y convierte TODO *.exr de la carpeta. Si hay mas de una
    # secuencia adentro, convertiria tambien las que no se eligieron.
    prefixes = set()
    for name in names:
        m = _FRAME_RE.match(name)
        prefixes.add(m.group("prefix") if m else name)
    if len(prefixes) > 1:
        return None, "the folder holds more than one EXR sequence"

    originals = folder.parent / "Originals" / folder.name
    if originals.exists() and any(originals.glob("*.exr")):
        return None, "Originals/%s already holds EXR from an earlier transcode" % folder.name

    try:
        width, height, compression, fps = _read_header(folder / names[0])
    except Exception as exc:
        return None, "could not read the EXR header (%s)" % exc
    if compression is None:
        return None, "could not read the EXR compression"
    if compression in _ALREADY_DWA:
        return None, "%s%s" % (_ALREADY_PREFIX, compression.upper())

    size_bytes = 0
    for name in names:
        try:
            size_bytes += os.path.getsize(str(folder / name))
        except OSError:
            pass
    item = {
        "path": str(folder),
        "name": folder.name,
        "width": width,
        "height": height,
        "fps": fps,
        "frame_count": len(names),
        "compression": compression,
        "size_bytes": size_bytes,
        "shot_name": candidate["shot_name"],
    }
    return item, ""


def _fix_stale_label(folder):
    """Corrige el texto `compressionName` de una secuencia que ya es DWA. Hilo de trabajo.

    Un comp renderizado en Nuke y convertido antes de LGA_EXR_Convert v1.01 (o por
    otra herramienta) sigue diciendo "PIZ Wavelet" en ese atributo de texto, y eso
    es lo que muestra NKS. Solo se reescribe el header, sin tocar los pixeles (ver
    LGA_NKS_Shared/LGA_EXR_CompressionName.py). Devuelve el texto a sumar al motivo.
    """
    try:
        from LGA_NKS_Shared import LGA_EXR_CompressionName as label_mod

        result = label_mod.fix_folder(folder, retries=6)
    except Exception as exc:
        debug_print("compressionName: fallo en", folder, exc)
        return ""
    debug_print("compressionName carpeta=%s corregidos=%d ya_bien=%d sin_atributo=%d fallaron=%s" % (
        folder, result["fixed"], result["ok"], result["absent"], result["failed"][:5]))
    if result["failed"]:
        return ", %d frames still show the old compression name" % len(result["failed"])
    if result["fixed"]:
        return ", old compression name fixed in %d frames" % result["fixed"]
    return ""


class _ScanSignals(QtCore.QObject):
    # convertibles, descartados (nombre, motivo), carpetas que ya son DWA
    done = QtCore.Signal(list, list, list)


class _ScanTask(QtCore.QRunnable):
    def __init__(self, candidates):
        super(_ScanTask, self).__init__()
        self.candidates = candidates
        self.signals = _ScanSignals()

    def run(self):
        items, rejected, already_dwa = [], [], []
        if not OIIOTOOL.exists():
            # Sin el oiiotool del pack no se puede saber la compresion: no se usa otro.
            rejected = [(c["shot_name"], "missing pack binary: %s" % OIIOTOOL) for c in self.candidates]
        else:
            for candidate in self.candidates:
                try:
                    item, reason = _check_folder(candidate)
                except Exception as exc:
                    item, reason = None, str(exc)
                if item:
                    items.append(item)
                else:
                    if reason.startswith(_ALREADY_PREFIX):
                        already_dwa.append(candidate["folder"])
                        reason += _fix_stale_label(candidate["folder"])
                    rejected.append((os.path.basename(candidate["folder"]), reason))
        self.signals.done.emit(items, rejected, already_dwa)


# ── Coordinador: vive colgado del manager de la cola, uno por sesion ─────────

class ConvertCoordinator(QtCore.QObject):
    """Encola los jobs y refresca los clips cuando cada uno termina.

    El script se vuelve a ejecutar en cada click del boton, asi que el estado que
    tiene que sobrevivir (jobs en curso, numeracion de filas) vive en este objeto,
    guardado en el manager de la cola.
    """

    def __init__(self, manager, state):
        super(ConvertCoordinator, self).__init__(manager)
        self.manager = manager
        # Estado compartido entre cargas del script (mismo dict, no una copia):
        # "pending" es row_i -> carpeta, "row_seq" el ultimo numero de fila usado.
        self.state = state
        self.pending = state.setdefault("pending", {})
        self.scan_task = None
        manager.sequence_done.connect(self._on_sequence_done)
        manager.job_cancelled.connect(self._on_job_cancelled)

    def detach(self):
        for signal, slot in (
            (self.manager.sequence_done, self._on_sequence_done),
            (self.manager.job_cancelled, self._on_job_cancelled),
        ):
            try:
                signal.disconnect(slot)
            except Exception:
                pass

    # -- flujo del boton ---------------------------------------------------

    def start(self, candidates, rejected):
        if self.scan_task is not None:
            show_info(None, TITLE, MSG_SCAN_BUSY)
            return
        queued = {os.path.normcase(os.path.normpath(p)) for p in self.pending.values()}
        fresh = []
        for candidate in candidates:
            if os.path.normcase(os.path.normpath(candidate["folder"])) in queued:
                rejected.append((os.path.basename(candidate["folder"]), "already in the queue"))
            else:
                fresh.append(candidate)
        self._rejected_before_scan = list(rejected)
        if not fresh:
            self._report_nothing(self._rejected_before_scan)
            return
        task = _ScanTask(fresh)
        task.signals.done.connect(self._on_scan_done)
        self.scan_task = task  # referencia viva hasta que emita
        QtCore.QThreadPool.globalInstance().start(task)

    def _on_scan_done(self, items, rejected, already_dwa):
        self.scan_task = None
        # Un clip que en disco ya es DWA puede seguir mostrando en NKS la
        # compresion vieja (metadata leida antes de convertir): se le pide que
        # relea. Es barato y deja el burn-in diciendo la verdad.
        if already_dwa:
            refresh_clips_for_folders(already_dwa)
        rejected = list(self._rejected_before_scan) + list(rejected)
        for name, reason in rejected:
            debug_print("descartado:", name, "|", reason)
        if not items:
            self._report_nothing(rejected)
            return

        # Sin cartel de confirmacion (pedido de Lega): apretar el boton encola.
        # La red de seguridad es la cola misma, que deja cancelar cada job, y
        # el worker, que no borra un original sin validar la salida. Lo que se
        # descarta de una seleccion mixta queda solo en el log; el cartel
        # aparece unicamente cuando no hay NADA para convertir.
        total_gb = sum(i["size_bytes"] for i in items) / float(1024 ** 3)
        debug_print("a encolar: %d secuencias, %.1f GB, descartadas=%d" % (len(items), total_gb, len(rejected)))
        self._enqueue(items)

    def _report_nothing(self, rejected):
        text = MSG_NOTHING_TO_CONVERT
        if rejected:
            text += "\n\n" + "\n".join("%s  (%s)" % (n, r) for n, r in rejected)
        show_info(None, TITLE, text)

    def _enqueue(self, items):
        global_opts = {
            "compression": TARGET_COMPRESSION,
            "dwa_level": DWA_LEVEL,
            "resize_filter": "lanczos3",  # sin uso: no hay resize
            "workers": 6,
            "channels": "all",
            "pixel_aspect_ratio": None,
        }
        # start_paused: el job espera el Play de la Transcode Queue. Encolar no
        # mueve originales ni convierte; Lega junta los clips y arranca despues.
        flags = {
            "test_mode": False,
            "move_originals": True,
            "delete_originals": True,
            "start_paused": True,
        }
        # Un enqueue por shot: la columna Shot de la cola sale del shot_name del lote.
        for item in items:
            row_i = int(self.state.get("row_seq", 0)) + 1
            self.state["row_seq"] = row_i
            self.pending[row_i] = item["path"]
            debug_print("encolado row=%d %s comp=%s frames=%d" % (
                row_i, item["path"], item["compression"], item["frame_count"]))
            # target None/None: sin resize.
            self.manager.enqueue_jobs(
                WINDOW_ID, item["shot_name"], [(row_i, item, None, None)],
                global_opts, flags, str(SHARED_DIR), ui_parent=None,
            )
        show_queue = importlib.import_module(_QUEUE_UI_MODULE).show_queue_window
        show_queue(self.manager, parent=None)

    # -- fin de cada job ---------------------------------------------------

    def _on_sequence_done(self, window_id, row_i, ok, stats):
        if window_id != WINDOW_ID:
            return
        folder = self.pending.pop(row_i, None)
        debug_print("job terminado row=%s ok=%s carpeta=%s stats=%s" % (row_i, ok, folder, stats))
        if folder:
            # Con exito o con fallo los archivos cambiaron (convertidos, o
            # restaurados): el host tiene que volver a leerlos. Va en el momento:
            # la cola convierte de a uno y entre dos finales pasa una conversion
            # entera, asi que no hay otra carpeta con la que juntarlo sin que el
            # clip espere a la siguiente.
            refresh_clips_for_folders([folder])

    def _on_job_cancelled(self, window_id, row_i, _result):
        if window_id == WINDOW_ID:
            self.pending.pop(row_i, None)


def _folder_key(folder):
    return os.path.normcase(os.path.normpath(folder))


def refresh_clips_for_folders(folders):
    """Hace que NKS vuelva a leer del disco los clips de esas carpetas. Hilo principal.

    Un solo recorrido por proyecto para todas: cada recorrido del bin deja en memoria
    objetos que NKS no libera (docs/Docu_Fuga_Handles.md).
    """
    refreshed = {_folder_key(folder): 0 for folder in folders}
    text = ", ".join(folders)
    debug_print("[Handles] inicio refresh carpeta=%s: %s" % (text, _handles_log_text()))
    for project in hiero.core.projects():
        try:
            clips = hiero.core.findItemsInProject(project, hiero.core.Clip)
        except Exception as exc:
            debug_print("refresh: no se pudieron listar clips de", project.name(), exc)
            continue
        for clip in clips:
            try:
                filename = clip.mediaSource().fileinfos()[0].filename()
                key = _folder_key(os.path.dirname(filename))
                if key not in refreshed:
                    continue
                clip.rescan()
                refreshed[key] += 1
            except Exception as exc:
                debug_print("refresh: fallo en clip", clip.name(), exc)
    # NO llamar viewer.flushCache() aca: deja el visor clavado en el ultimo cuadro
    # (no vuelve a leer nada hasta cambiar de secuencia) y ademas impide que el
    # rescan actualice la metadata. El rescan solo alcanza: el visor relee los
    # cuadros nuevos. Medido en NKS 17.0v4, ver docs/Docu_ConvertToDWAA.md.
    for folder in folders:
        debug_print("refresh carpeta=%s clips=%d" % (folder, refreshed[_folder_key(folder)]))
    debug_print("[Handles] fin refresh carpeta=%s: %s" % (text, _handles_log_text()))
    return sum(refreshed.values())


def _coordinator():
    manager = importlib.import_module(_QUEUE_MODULE).get_manager()
    previous = getattr(manager, "_convert_dwaa_coordinator", None)
    if previous is not None and getattr(previous, "scan_task", None) is not None:
        # Todavia esta chequeando la seleccion anterior: lo atiende el mismo
        # coordinador (avisa que espere) en vez de pisarlo a mitad.
        return previous
    # Cada click vuelve a ejecutar este archivo: el coordinador se recrea con el
    # codigo nuevo y hereda el estado, que vive en el manager.
    if previous is not None:
        try:
            previous.detach()
        except Exception:
            pass
    state = getattr(manager, "_convert_dwaa_state", None)
    if not isinstance(state, dict):
        state = {}
        manager._convert_dwaa_state = state
    coordinator = ConvertCoordinator(manager, state)
    manager._convert_dwaa_coordinator = coordinator
    return coordinator


def main():
    debug_print("=== Convert to DWAA %s ===" % time.strftime("%Y-%m-%d %H:%M:%S"))
    candidates, rejected = _selected_exr_folders()
    debug_print("seleccion: candidatos=%d descartados=%d" % (len(candidates), len(rejected)))
    if not candidates and not rejected:
        show_info(None, TITLE, MSG_NO_SELECTION)
        return
    _coordinator().start(candidates, rejected)
