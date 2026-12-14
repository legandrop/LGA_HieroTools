"""
____________________________________________________________________

  LGA_import_shots_transcode v1.08 | Lega

  Helper de transcode EXR para LGA_import_shots.

  Proporciona TranscodeWorkerSignals, TranscodeWorker y
  build_manifest_for_sequence. El worker procesa las secuencias
  en serie; el paralelismo por frame lo maneja internamente
  LGA_EXR_Convert.py con concurrent.futures.

  v1.08: Convivencia con el host leyendo los mismos EXR (Convert to DWAA
         trabaja sobre clips que estan en el timeline). Mover o restaurar un
         EXR tomado espera hasta 20 s a que lo suelten en vez de fallar al
         primer intento (medido: NKS abre el cuadro solo mientras lo lee).
         Si tras un transcode OK los originales no se pudieron borrar del
         todo, se reintenta una vez y el resultado lleva stats["warning"]:
         antes quedaba solo en el log y la cola mostraba un DONE limpio.
  v1.07: El convert corre solo con el Python del pack, aislado (-I). Si
         falta, la secuencia falla antes de mover ningun EXR, nombrando la
         ruta; antes caia en silencio al "python" del PATH de la maquina.
  v1.06: El worker se puede saltear desde la cola (request_skip): corta
         LGA_EXR_Convert junto con sus oiiotool/exrmetrics (Job Object en
         Windows, grupo de procesos en macOS/Linux), restaura los originales
         por el camino normal de fallo y devuelve el resultado marcado
         skipped. Antes, un transcode colgado frenaba la cola entera sin
         forma de cortarlo. Un fallo deja tambien el motivo en stats["error"]
         para que la cola lo muestre.
  v1.05: El dialogo de overwrite y sus avisos quedan enteros en ingles (antes
         mezclaba castellano). Cuando falta el registro de convertidos el
         mensaje nombra las dos causas: la mas comun, un transcode hecho con
         una version anterior, y un plate re-entregado.
  v1.04: Un plate re-entregado con los mismos nombres se reemplazaba por
         el viejo: el overwrite restauraba Originals/<plate> encima de EXR
         que no eran los convertidos. Ahora el transcode deja un manifiesto
         (nombre, tamano, mtime_ns de cada EXR que escribio) y el overwrite
         solo restaura si los EXR actuales coinciden todos; si no, aborta
         sin borrar y lo explica en ingles. Tambien aborta si _tc_temp_src
         tiene EXR: son originales de un transcode interrumpido.
  v1.03: Dos caminos de perdida de EXR originales. (1) Si mover los
         EXR fallaba a mitad, el restore borraba TODO *.exr de item_path,
         incluidos los originales que todavia no se habian movido: ahora
         solo borra un EXR de item_path si su original esta a salvo en la
         carpeta de origen, y el move es rename atomico (o copiar,
         verificar tamano y recien ahi borrar entre discos distintos).
         (2) El overwrite borraba los convertidos si Originals/<plate>
         tenia ALGUN EXR: ahora cada convertido tiene que tener su
         original con el mismo nombre, o no se borra nada.
  v1.02: Borrado honesto de Originals/ y _tc_temp_src/. Sin
         ignore_errors: se cuenta y se nombra lo que no se pudo
         borrar, y el log solo dice "eliminado" si se verifico. La
         contencion pasa a normcase + realpath, exige rutas absolutas,
         rechaza la raiz de una unidad y aborta sin borrar nada si hay
         un junction o symlink en el camino o en el arbol. El borrado
         posterior al exito ya no levanta excepcion: el except del
         worker restauraria originales encima de los convertidos.
  v1.01: El dialogo de sobreescritura migra al modulo de estilo
         LGA_UI_Style_HieroTools: Style.FORM + BTN_PRIMARY/BTN_SECONDARY
         y tokens. El ambar del icono y el titulo pasa a
         Color.WARNING_TEXT (rol de advertencia).

____________________________________________________________________
"""

from __future__ import annotations

import json
import os
import platform
import shutil
import stat
import subprocess
import sys
import tempfile
import threading
import time
from pathlib import Path

from LGA_NKS_Shared.LGA_QtAdapter_HieroTools import QtCore, QtWidgets

QObject    = QtCore.QObject
QRunnable  = QtCore.QRunnable
Signal     = QtCore.Signal
Slot       = QtCore.Slot


# ── Señales ───────────────────────────────────────────────────────────────────

class TranscodeWorkerSignals(QObject):
    """
    Señales emitidas por TranscodeWorker hacia el hilo principal de la UI.

    log_message      — línea de texto para el panel de log (plain text)
    sequence_started — (row_index, dst_dir_str, total_frames): archivos preparados,
                       subprocess a punto de arrancar — permite iniciar barra de progreso
    sequence_done    — (row_index, ok, stats_dict): la secuencia terminó
    all_done         — lista de dicts resultado por secuencia (worker terminó)
    error            — mensaje de error fatal (detiene el worker)
    """
    log_message      = Signal(str)
    sequence_started = Signal(int, str, int)   # row_i, dst_dir, total_frames
    sequence_done    = Signal(int, bool, dict)
    all_done         = Signal(list)
    error            = Signal(str)


# ── Manifest builder ──────────────────────────────────────────────────────────

def build_manifest_for_sequence(
    item: dict,
    src_dir: Path,
    dst_dir: Path,
    tw: int | None,
    th: int | None,
    compression: str,
    dwa_level: int,
    resize_filter: str,
    overwrite: bool = True,
    channels: str = "all",
    pixel_aspect_ratio: float | None = None,
) -> dict:
    """
    Construye el manifest dict para LGA_EXR_Convert.py para una sola secuencia EXR.

    Enumera todos los .exr en src_dir y mapea src→dst manteniendo el mismo filename.
    Si tw/th coinciden con las dimensiones originales del item, resize queda null.

    Args:
        item:                dict del item de _convert_rows (necesita 'width', 'height')
        src_dir:             directorio con los EXR fuente
        dst_dir:             directorio destino para los EXR convertidos
        tw, th:              resolución destino (None → no resize)
        compression:         "dwaa", "zip", etc.
        dwa_level:           nivel de compresión DWA (e.g. 45)
        resize_filter:       "lanczos3", "cubic", "box"
        overwrite:           si True, sobreescribe archivos existentes en dst
        channels:            "all" conserva todos; "rgb" descarta alpha y canales extra
        pixel_aspect_ratio:  si no None, escribe la metadata PixelAspectRatio en el output

    Returns:
        manifest dict listo para json.dumps()
    """
    src_path = Path(src_dir)
    dst_path = Path(dst_dir)

    exr_files = sorted(src_path.glob("*.exr"))
    if not exr_files:
        exr_files = sorted(src_path.glob("**/*.exr"))

    tasks = [
        {"src": str(f), "dst": str(dst_path / f.name)}
        for f in exr_files
    ]

    # Solo incluir resize si hay cambio real de dimensiones
    sw, sh = item.get("width"), item.get("height")
    resize = None
    if tw and th and sw and sh and (tw != sw or th != sh):
        resize = {"width": tw, "height": th, "filter": resize_filter}

    manifest: dict = {
        "compression": compression,
        "dwa_level":   dwa_level,
        "resize":      resize,
        "workers":     6,
        "overwrite":   overwrite,
        "channels":    channels,
        "tasks":       tasks,
    }
    if pixel_aspect_ratio is not None:
        manifest["pixel_aspect_ratio"] = pixel_aspect_ratio
    return manifest


# ── Pre-transcode helpers (file-system + UI) ──────────────────────────────────

def _exr_count(path: Path) -> int:
    return sum(1 for _ in Path(path).glob("*.exr")) if Path(path).exists() else 0


# Tope de nombres que se listan en el log cuando algo no se pudo borrar: diagnostico,
# no inventario.
_MAX_FAILED_NAMES_LOGGED = 10

# Espera maxima por UN EXR tomado por otro proceso antes de dar el move por fallido, y
# pausa entre intentos. Ver TranscodeWorker._move_one_exr_patient.
_LOCKED_EXR_WAIT_SECONDS = 20
_LOCKED_EXR_RETRY_INTERVAL = 0.5
# Pausa antes del segundo intento de borrar Originals/<plate> cuando el primero dejo algo.
_CLEANUP_RETRY_PAUSE_SECONDS = 3


def _resolved(path: Path) -> Path:
    return Path(path).resolve()


def _canonical_str(path: Path) -> str:
    """Ruta canonica (enlaces resueltos) y normalizada para comparar contencion.

    `normcase` en vez de `.lower()`: en Windows iguala mayusculas y separadores, y en
    macOS/Linux no inventa igualdades que el sistema de archivos no tiene.
    """
    return os.path.normcase(os.path.normpath(str(_resolved(path))))


def _is_inside(child: Path, parent: Path) -> bool:
    child_s = _canonical_str(child)
    parent_s = _canonical_str(parent).rstrip("\\/")
    return child_s == parent_s or child_s.startswith(parent_s + os.sep)


def _is_drive_root(path: Path) -> bool:
    absolute = Path(os.path.abspath(str(path)))
    return absolute.parent == absolute


def _is_reparse_point(path: Path) -> bool:
    """¿Es un enlace, incluido un junction de Windows?

    `os.path.islink()` y `Path.is_symlink()` dan False para un junction (`mklink /J`):
    hay que mirar el atributo FILE_ATTRIBUTE_REPARSE_POINT del lstat.
    """
    try:
        st = os.lstat(str(path))
    except OSError:
        return False
    if stat.S_ISLNK(st.st_mode):
        return True
    attrs = getattr(st, "st_file_attributes", 0)
    return bool(attrs & getattr(stat, "FILE_ATTRIBUTE_REPARSE_POINT", 0))


def _links_on_the_way(path: Path, parent: Path) -> list:
    """Enlaces en CADA tramo entre `parent` (excluido) y `path` (incluido).

    La contencion canonica sola no alcanza: si un tramo intermedio es un junction que
    apunta a otro lugar ADENTRO del mismo arbol, el destino resuelto sigue "adentro" y
    la comparacion lo da por bueno. Se recorre la ruta SIN resolver, tramo a tramo. La
    hoja se revisa solo si es carpeta: borrar un archivo-enlace saca el enlace, no el
    destino.
    """
    found = []
    current = Path(path)
    stop = os.path.normcase(os.path.normpath(os.path.abspath(str(parent))))
    is_leaf = True
    while True:
        here = os.path.normcase(os.path.normpath(os.path.abspath(str(current))))
        if here == stop or current.parent == current:
            break
        if (not is_leaf or current.is_dir()) and _is_reparse_point(current):
            found.append(current)
        is_leaf = False
        current = current.parent
    return found


def _ensure_safe_child(path: Path, parent: Path, label: str) -> None:
    path = Path(path)
    parent = Path(parent)
    if not path.is_absolute() or not parent.is_absolute():
        raise RuntimeError(
            "Ruta no absoluta para %s: path=%s parent=%s" % (label, path, parent)
        )
    if _is_drive_root(path) or _is_drive_root(parent):
        raise RuntimeError(
            "Raiz de unidad rechazada para %s: path=%s parent=%s" % (label, path, parent)
        )
    if _resolved(path) == _resolved(parent) or not _is_inside(path, parent):
        raise RuntimeError(
            "Ruta insegura para %s: path=%s parent=%s" % (label, _resolved(path), _resolved(parent))
        )
    links = _links_on_the_way(path, parent)
    if links:
        raise RuntimeError(
            "Ruta insegura para %s: el camino cruza un enlace (junction/symlink): %s"
            % (label, links[0])
        )


def _find_links_in_tree(root: Path) -> list:
    """Recorre el arbol ENTERO sin seguir enlaces y devuelve los que encuentra.

    Revisar solo el primer nivel no alcanza: un junction anidado tres carpetas adentro
    se cruza igual.
    """
    found = []
    pending = [Path(root)]
    while pending:
        current = pending.pop()
        try:
            entries = list(os.scandir(str(current)))
        except OSError:
            continue
        for entry in entries:
            entry_path = Path(entry.path)
            if _is_reparse_point(entry_path):
                found.append(entry_path)
                continue
            try:
                if entry.is_dir(follow_symlinks=False):
                    pending.append(entry_path)
            except OSError:
                continue
    return found


def _safe_rmtree(path: Path, parent: Path, label: str) -> list:
    """Borra `path` si pasa las guardas y devuelve lo que NO se pudo borrar.

    Levanta RuntimeError si la ruta no pasa las guardas o si hay un enlace a cualquier
    nivel del arbol: en esos casos no se borra NADA, porque del otro lado del enlace
    puede haber material del proyecto.

    Nunca con `ignore_errors=True`: eso se tragaba el fallo y el log decia
    "eliminado" con la carpeta todavia ahi. Los fallos se juntan en una lista, en ruta
    relativa a `path`, y un archivo de solo lectura se destraba y se reintenta.
    """
    target = Path(path)
    if not target.exists() and not _is_reparse_point(target):
        return []
    _ensure_safe_child(target, parent, label)
    links = _find_links_in_tree(target)
    if links:
        raise RuntimeError(
            "Delete bloqueado para %s: hay %d enlace(s) (junction/symlink) adentro de %s. "
            "No se borro nada. Primero: %s" % (label, len(links), target, links[0])
        )

    failures = []

    def _retry(func, failed_path, _exc):
        try:
            os.chmod(failed_path, stat.S_IWRITE)
            func(failed_path)
        except Exception:
            try:
                failures.append(os.path.relpath(failed_path, str(target)))
            except Exception:
                failures.append(str(failed_path))

    shutil.rmtree(str(target), onerror=_retry)
    if target.exists() and not failures:
        failures.append(".")
    return failures


def _describe_failures(failures: list) -> str:
    shown = ", ".join(failures[:_MAX_FAILED_NAMES_LOGGED])
    extra = len(failures) - _MAX_FAILED_NAMES_LOGGED
    return shown + (" (+%d mas)" % extra if extra > 0 else "")


def _safe_rmtree_or_raise(path: Path, parent: Path, label: str) -> None:
    failures = _safe_rmtree(path, parent, label)
    if failures:
        raise RuntimeError(
            "Delete incompleto para %s: quedaron %d entrada(s) en %s: %s"
            % (label, len(failures), path, _describe_failures(failures))
        )


def _cleanup_after_success(path: Path, parent: Path, label: str):
    """Borrado posterior a un transcode OK. NUNCA levanta excepcion.

    Si levantara, el `except` de `_process_sequence` llamaria a `_restore_exrs`, que
    borra TODOS los EXR convertidos y restaura solo los originales que hayan quedado:
    se perderian las dos cosas. Aca se informa y se deja todo como esta.

    Returns:
        (ok, detalle): ok solo si la carpeta ya no existe, verificado en disco.
    """
    try:
        failures = _safe_rmtree(path, parent, label)
    except Exception as exc:
        return False, "no se borro nada: %s" % exc
    if failures:
        return False, "quedaron %d entrada(s): %s" % (len(failures), _describe_failures(failures))
    if Path(path).exists():
        return False, "la carpeta sigue existiendo"
    return True, ""


def _safe_remove_exr(path: Path, parent: Path, label: str) -> None:
    target = Path(path)
    _ensure_safe_child(target, parent, label)
    if target.suffix.lower() != ".exr":
        raise RuntimeError("Delete bloqueado: no es EXR (%s)" % target)
    target.unlink()


# Manifiesto que deja un transcode OK adentro de Originals/<plate>: la firma (tamano y
# mtime_ns) de cada EXR convertido que escribio en el plate. Es la unica forma confiable de
# saber, despues, que los EXR del plate SON esos convertidos: la compresion o los metadatos
# no sirven (un EXR de camara tambien puede venir en DWAA) y el tamano solo tampoco (un plate
# sin comprimir de la misma resolucion pesa igual). Un falso negativo (el mtime cambio porque
# se copio el shot con una herramienta que no lo preserva) solo lleva a NO restaurar.
OUTPUTS_MANIFEST_NAME = ".lga_transcode_outputs.json"


def _exr_signatures(folder: Path) -> dict:
    signatures = {}
    for f in sorted(Path(folder).glob("*.exr")):
        st = f.stat()
        signatures[f.name] = [st.st_size, st.st_mtime_ns]
    return signatures


def _write_outputs_manifest(originals_dir: Path, plate_dir: Path) -> None:
    data = {"version": 1, "plate": Path(plate_dir).name, "outputs": _exr_signatures(plate_dir)}
    with open(Path(originals_dir) / OUTPUTS_MANIFEST_NAME, "w", encoding="utf-8") as fh:
        json.dump(data, fh)


def _plate_matches_outputs_manifest(originals_dir: Path, plate_dir: Path):
    """(True, "") si TODOS los EXR del plate son los que dejo el transcode anterior."""
    manifest = Path(originals_dir) / OUTPUTS_MANIFEST_NAME
    if not manifest.is_file():
        return False, ("there is no record of which files that transcode wrote. Most likely it was "
                       "made with an older version of this tool; it can also be a re-delivered plate")
    try:
        with open(manifest, "r", encoding="utf-8") as fh:
            recorded = json.load(fh).get("outputs") or {}
    except Exception as exc:
        return False, "its record could not be read (%s)" % exc
    current = _exr_signatures(plate_dir)
    changed = sorted(n for n, sig in current.items() if recorded.get(n) != sig)
    if changed:
        return False, "%d EXR are not the converted files it wrote (%s)" % (
            len(changed), _describe_failures(changed))
    return True, ""


def _log_optional(log_fn, message: str) -> None:
    if log_fn:
        try:
            log_fn(message)
        except Exception:
            pass


def check_existing_outputs(item: dict, test_mode: bool, move_originals: bool):
    """Detecta si ya existen archivos de un transcode previo para la secuencia.

    Estructura esperada (move_originals):
      _input/
        Originals/
          <nombre_carpeta_plate>/  ← misma subcarpeta que item_path dentro de _input

    Returns:
        (has_conflict: bool, description: str)
    """
    item_path = Path(item["path"])
    if test_mode:
        dst = item_path / "test_transcode"
        if dst.exists():
            count = sum(1 for _ in dst.glob("*.exr"))
            if count > 0:
                return True, "test_transcode/ already contains %d EXR files." % count
    elif move_originals:
        orig = item_path.parent / "Originals" / item_path.name
        if orig.exists():
            count = sum(1 for _ in orig.glob("*.exr"))
            label = "%d EXR" % count if count else "empty folder"
            desc = "_input/Originals/%s already exists (%s from an earlier transcode)." % (
                item_path.name, label)
            if count and any(item_path.glob("*.exr")):
                same, why = _plate_matches_outputs_manifest(orig, item_path)
                if same:
                    desc += ("\nOverwrite restores those originals into %s and DELETES the "
                             "converted EXR currently there." % item_path.name)
                else:
                    desc += ("\nThe EXR now in %s cannot be confirmed as that transcode's output: "
                             "%s. Overwrite will be refused and nothing will be deleted."
                             % (item_path.name, why))
            return True, desc
    else:
        tmp = item_path / "_tc_temp_src"
        if tmp.exists():
            return True, "_tc_temp_src/ exists (an earlier transcode did not finish)."
    return False, ""


def delete_existing_outputs(item: dict, test_mode: bool, move_originals: bool, log_fn=None) -> int:
    """Elimina EXRs del destino antes de un re-transcode para limpiar el contador.

    - TEST mode:      borra *.exr de test_transcode/
    - no-move mode:   borra _tc_temp_src/ completa (era buffer de run fallido)
    - move_originals: borra la subcarpeta de Originals del plate y los EXR
                      convertidos que quedaron en item_path del run anterior

    Returns:
        Cantidad de archivos/directorios eliminados.
    """
    item_path = Path(item["path"])
    deleted = 0
    if test_mode:
        dst = item_path / "test_transcode"
        if dst.exists():
            _log_optional(log_fn, "cleanup snapshot test dst=%s dst_exr=%d" % (dst, _exr_count(dst)))
            for f in list(dst.glob("*.exr")):
                _safe_remove_exr(f, dst, "test_transcode cleanup")
                deleted += 1
    elif move_originals:
        # Si existe Originals/<plate>/, es un transcode anterior. Para re-transcodear
        # no podemos borrar esos EXR: son la fuente original. Los restauramos a
        # item_path, limpiando antes los EXR convertidos que quedaron ahi.
        orig_plate = item_path.parent / "Originals" / item_path.name
        if orig_plate.exists():
            orig_exrs = sorted(orig_plate.glob("*.exr"))
            item_exr_before = _exr_count(item_path)
            _log_optional(
                log_fn,
                "cleanup snapshot item_path=%s originals_dir=%s item_exr_count=%d originals_exr_count=%d"
                % (item_path, orig_plate, item_exr_before, len(orig_exrs))
            )
            if orig_exrs:
                _ensure_safe_child(orig_plate, item_path.parent / "Originals", "Originals restore")
                # Restaurar Originals encima del plate solo si se PUEDE DEMOSTRAR que los EXR
                # del plate son los convertidos de ese transcode. Si llego un plate nuevo con
                # los mismos nombres, restaurar lo reemplazaba por el viejo.
                if any(item_path.glob("*.exr")):
                    same, why = _plate_matches_outputs_manifest(orig_plate, item_path)
                    if not same:
                        raise RuntimeError(
                            "Overwrite refused, nothing was deleted. _input/Originals/%s holds the "
                            "originals of an earlier transcode, but the EXR now in %s cannot be "
                            "confirmed as that transcode's output: %s. Restoring would replace "
                            "them with the old plate. If %s is a new delivery, move "
                            "_input/Originals/%s out of the way (or delete it once you are sure it "
                            "is obsolete) and transcode again."
                            % (item_path.name, item_path.name, why, item_path.name, item_path.name)
                        )
                # Antes de borrar UN solo convertido: cada EXR de item_path tiene que tener
                # su original, con el MISMO nombre, en Originals/<plate> (el manifest mapea
                # src->dst con el mismo filename). Si un borrado anterior quedo a medias (un
                # original bloqueado), Originals puede tener 1 EXR de 5: borrar ahi los
                # convertidos dejaba el plate con 1 frame. Que Originals tenga frames DE MAS
                # no es riesgo: nada de item_path se queda sin copia.
                orig_names = {f.name for f in orig_exrs}
                sin_original = sorted(
                    f.name for f in item_path.glob("*.exr") if f.name not in orig_names
                )
                if sin_original:
                    raise RuntimeError(
                        "Overwrite refused, nothing was deleted: %d EXR in %s have no original "
                        "in Originals/%s (%d originals there). Those EXR are the only copy of their "
                        "frames. Without original: %s. Check by hand before transcoding again."
                        % (len(sin_original), item_path.name, item_path.name, len(orig_exrs),
                           _describe_failures(sin_original))
                    )
                # Borra los EXR convertidos que quedaron en item_path del run anterior.
                for f in list(item_path.glob("*.exr")):
                    _safe_remove_exr(f, item_path, "converted output cleanup")
                    deleted += 1
                # Restaura los originales para que TranscodeWorker pueda moverlos de
                # nuevo a Originals/<plate>/ y usarlos como source.
                item_path.mkdir(parents=True, exist_ok=True)
                for f in orig_exrs:
                    # Mismo move seguro que el worker: sin copias a medias ni pisar nada.
                    TranscodeWorker._move_one_exr(f, item_path / f.name)
                restored_count = _exr_count(item_path)
                remaining_orig_count = _exr_count(orig_plate)
                _log_optional(
                    log_fn,
                    "restore snapshot item_path=%s originals_dir=%s restored_item_exr_count=%d remaining_originals_exr_count=%d"
                    % (item_path, orig_plate, restored_count, remaining_orig_count)
                )
                if restored_count < len(orig_exrs) or remaining_orig_count != 0:
                    raise RuntimeError(
                        "Restore inseguro: item_path=%s restored=%d expected=%d remaining_originals=%d"
                        % (item_path, restored_count, len(orig_exrs), remaining_orig_count)
                    )
                _safe_rmtree_or_raise(orig_plate, item_path.parent / "Originals", "empty Originals plate")
                deleted += 1
            else:
                # Carpeta vacia: limpiarla, pero conservar los EXR actuales de
                # item_path como unica fuente disponible para el re-transcode.
                if item_exr_before <= 0:
                    raise RuntimeError(
                        "Overwrite abortado: no hay EXR en item_path ni en Originals. item_path=%s originals_dir=%s"
                        % (item_path, orig_plate)
                    )
                _safe_rmtree_or_raise(orig_plate, item_path.parent / "Originals", "empty Originals plate")
                deleted += 1
            try:
                orig_plate.parent.rmdir()
            except Exception:
                pass
    else:
        # Borra la carpeta temporal de buffer si quedó de un run fallido
        tmp = item_path / "_tc_temp_src"
        if tmp.exists():
            tmp_count = _exr_count(tmp)
            item_count = _exr_count(item_path)
            _log_optional(
                log_fn,
                "cleanup snapshot item_path=%s temp_src=%s item_exr_count=%d temp_exr_count=%d"
                % (item_path, tmp, item_count, tmp_count)
            )
            if tmp_count <= 0 and item_count <= 0:
                raise RuntimeError(
                    "Cleanup abortado: no hay EXR en item_path ni en _tc_temp_src. item_path=%s temp=%s"
                    % (item_path, tmp)
                )
            if tmp_count > 0:
                # En modo sin Originals, _tc_temp_src guarda los ORIGINALES mientras dura el
                # transcode. Si quedo con EXR, el transcode se corto sin restaurar: borrarlo
                # era borrar los originales y quedarse con un plate a medio convertir.
                raise RuntimeError(
                    "Overwrite refused, nothing was deleted. %s/_tc_temp_src holds %d original "
                    "EXR from an interrupted transcode. Move them back into %s by hand (replacing "
                    "the partial files there), delete the empty _tc_temp_src and transcode again."
                    % (item_path.name, tmp_count, item_path.name)
                )
            _safe_rmtree_or_raise(tmp, item_path, "_tc_temp_src cleanup")
            deleted += 1
    return deleted


def show_overwrite_warning(seq_name: str, conflict_desc: str, parent=None) -> bool:
    """Muestra un diálogo personalizado cuando el destino ya tiene archivos.

    Returns:
        True  → el usuario confirma sobreescribir
        False → el usuario cancela esta secuencia
    """
    from LGA_NKS_Shared.LGA_UI_Style_HieroTools import Style, Color

    dlg = QtWidgets.QDialog(parent)
    dlg.setWindowTitle("Existing files")
    dlg.setMinimumWidth(440)
    dlg.setWindowFlags(QtCore.Qt.Dialog | QtCore.Qt.FramelessWindowHint)
    # Style.FORM cubre fondo, labels y el separador. El borde va aparte
    # porque la ventana es frameless: sin el, el dialogo se funde con el
    # fondo del host.
    dlg.setStyleSheet(
        Style.FORM + "QDialog { border: 1px solid %s; }" % Color.BORDER_HOVER
    )

    layout = QtWidgets.QVBoxLayout(dlg)
    layout.setContentsMargins(24, 20, 24, 20)
    layout.setSpacing(10)

    header_row = QtWidgets.QHBoxLayout()
    icon_lbl  = QtWidgets.QLabel("⚠")
    # Icono y titulo en el amarillo de advertencia del pack: este cartel SI
    # es una advertencia (se van a pisar archivos).
    icon_lbl.setStyleSheet("color:%s; font-size:20px;" % Color.WARNING_TEXT)
    title_lbl = QtWidgets.QLabel("Existing files")
    title_lbl.setStyleSheet(
        "color:%s; font-size:13px; font-weight:bold;" % Color.WARNING_TEXT
    )
    header_row.addWidget(icon_lbl)
    header_row.addSpacing(8)
    header_row.addWidget(title_lbl)
    header_row.addStretch()
    layout.addLayout(header_row)

    # El separador lo pinta la regla de QFrame HLine de Style.FORM.
    sep = QtWidgets.QFrame()
    sep.setFrameShape(QtWidgets.QFrame.HLine)
    sep.setFixedHeight(1)
    layout.addWidget(sep)

    name_lbl = QtWidgets.QLabel(seq_name)
    # El nombre de la secuencia es lo que decide la respuesta: va destacado.
    name_lbl.setStyleSheet(
        "color:%s; font-size:12px; font-weight:bold; margin-top:4px;"
        % Color.TEXT_STRONG
    )
    layout.addWidget(name_lbl)

    desc_lbl = QtWidgets.QLabel(conflict_desc)
    desc_lbl.setWordWrap(True)
    desc_lbl.setStyleSheet("color:%s; font-size:11px;" % Color.TEXT_DIM)
    layout.addWidget(desc_lbl)

    q_lbl = QtWidgets.QLabel("Overwrite the existing files?")
    q_lbl.setStyleSheet("font-size:11px; margin-top:4px;")
    layout.addWidget(q_lbl)

    layout.addSpacing(8)

    btn_row = QtWidgets.QHBoxLayout()
    btn_row.addStretch()
    cancel_btn    = QtWidgets.QPushButton("Cancel")
    overwrite_btn = QtWidgets.QPushButton("Overwrite")
    cancel_btn.setStyleSheet(Style.BTN_SECONDARY)
    overwrite_btn.setStyleSheet(Style.BTN_PRIMARY)
    btn_row.addWidget(cancel_btn)
    btn_row.addSpacing(8)
    btn_row.addWidget(overwrite_btn)
    layout.addLayout(btn_row)

    result = [False]
    cancel_btn.clicked.connect(dlg.reject)
    overwrite_btn.clicked.connect(lambda: (result.__setitem__(0, True), dlg.accept()))

    dlg.exec_()
    return result[0]


# ── Arbol de procesos del convert (para poder saltear un job) ─────────────────

# Motivo que se muestra en la cola y en el log de la ventana cuando el usuario saltea.
SKIPPED_BY_USER = "Skipped by user"


class TranscodeSkipped(Exception):
    """El usuario salteo la secuencia antes de que arrancara el convert."""


def _win_kernel32():
    import ctypes
    from ctypes import wintypes

    k32 = ctypes.WinDLL("kernel32", use_last_error=True)
    k32.CreateJobObjectW.restype = wintypes.HANDLE
    k32.CreateJobObjectW.argtypes = [wintypes.LPVOID, wintypes.LPCWSTR]
    k32.OpenProcess.restype = wintypes.HANDLE
    k32.OpenProcess.argtypes = [wintypes.DWORD, wintypes.BOOL, wintypes.DWORD]
    k32.AssignProcessToJobObject.restype = wintypes.BOOL
    k32.AssignProcessToJobObject.argtypes = [wintypes.HANDLE, wintypes.HANDLE]
    k32.TerminateJobObject.restype = wintypes.BOOL
    k32.TerminateJobObject.argtypes = [wintypes.HANDLE, wintypes.UINT]
    k32.CloseHandle.restype = wintypes.BOOL
    k32.CloseHandle.argtypes = [wintypes.HANDLE]
    return k32


def _attach_kill_group(proc):
    """Mete el convert recien lanzado en un Job Object de Windows.

    LGA_EXR_Convert lanza hasta `workers` oiiotool/exrmetrics a la vez. Matar solo el
    python los deja huerfanos, escribiendo EXR en la carpeta del plate mientras el
    worker restaura los originales: un huerfano que termina despues PISA el original
    restaurado con el convertido. Todo hijo que el convert lance despues de asignarlo
    cae en el mismo Job, y TerminateJobObject los corta a todos de una.

    Devuelve el handle del Job, o None si no se pudo (fuera de Windows, o el host
    no permite anidar Jobs): en ese caso se corta con taskkill /T.
    """
    if os.name != "nt":
        return None
    try:
        k32 = _win_kernel32()
        job = k32.CreateJobObjectW(None, None)
        if not job:
            return None
        # PROCESS_SET_QUOTA | PROCESS_TERMINATE: lo minimo que pide AssignProcessToJobObject.
        handle = k32.OpenProcess(0x0100 | 0x0001, False, proc.pid)
        ok = bool(handle) and bool(k32.AssignProcessToJobObject(job, handle))
        if handle:
            k32.CloseHandle(handle)
        if not ok:
            k32.CloseHandle(job)
            return None
        return job
    except Exception:
        return None


def _release_kill_group(job):
    if job:
        try:
            _win_kernel32().CloseHandle(job)
        except Exception:
            pass


def _kill_process_tree(proc, job):
    """Corta el convert y todos sus hijos. Devuelve una descripcion para el log."""
    if job:
        try:
            if _win_kernel32().TerminateJobObject(job, 1):
                return "job object"
        except Exception:
            pass
    if os.name == "nt":
        subprocess.run(
            ["taskkill", "/PID", str(proc.pid), "/T", "/F"],
            stdout=subprocess.DEVNULL,
            stderr=subprocess.DEVNULL,
            creationflags=subprocess.CREATE_NO_WINDOW,
        )
        return "taskkill /T"
    import signal

    try:
        os.killpg(os.getpgid(proc.pid), signal.SIGKILL)
        return "killpg"
    except Exception:
        proc.kill()
        return "kill"


# ── Worker ────────────────────────────────────────────────────────────────────

class TranscodeWorker(QRunnable):
    """
    Worker de transcode EXR. Diseñado para ejecutarse en QThreadPool.

    Itera las secuencias en serie. Por cada secuencia:
      1. Prepara paths de src/dst según modo (test / move_originals / temp)
      2. Construye el manifest JSON
      3. Llama a LGA_EXR_Convert.py via subprocess con el Python bundled de OIIO
      4. Parsea el resultado JSON y emite señales hacia la UI

    En caso de fallo (no test_mode), restaura los originales automáticamente.
    """

    def __init__(
        self,
        job_sequences: list[tuple[int, dict, int | None, int | None]],
        global_opts: dict,
        test_mode: bool,
        move_originals: bool,
        delete_originals: bool,
        shared_dir: str,
    ):
        """
        Args:
            job_sequences:    lista de (row_index, item_dict, target_w, target_h)
            global_opts:      dict con compression, dwa_level, resize_filter, workers
            test_mode:        si True, output a {seq}/test_transcode/ sin mover nada
            move_originals:   si True, mueve originales a {seq}/Originals/ antes de convertir
            delete_originals: si True (y move_originals), borra Originals/ tras éxito
            shared_dir:       path a LGA_NKS_Shared/ (str)
        """
        super(TranscodeWorker, self).__init__()
        self.job_sequences    = job_sequences
        self.global_opts      = global_opts
        self.test_mode        = test_mode
        self.move_originals   = move_originals
        self.delete_originals = delete_originals
        self.shared_dir       = Path(shared_dir)
        self.signals          = TranscodeWorkerSignals()

        self._convert_script = self.shared_dir / "LGA_EXR_Convert.py"
        # Python bundled con OIIO — garantiza stdlib completa + no depende de sys.executable
        self._python_exe = self.shared_dir / "OIIO_Win" / "bin" / "python" / "python.exe"
        self._start_time: float = 0.0

        # Skip pedido desde la cola (hilo de UI). El lock ordena el pedido contra el
        # arranque del convert: o el worker ve el pedido antes de lanzar, o el pedido
        # ve el proceso ya lanzado y lo corta.
        self._skip_lock = threading.Lock()
        self._skip_requested = False
        self._proc = None
        self._kill_job = None
        self._kill_done = threading.Event()
        self._kill_done.set()

    # ── Skip (llamado desde el hilo de UI) ───────────────────────────────

    def request_skip(self) -> None:
        """Saltea la secuencia en curso sin bloquear la UI.

        - Antes del convert: el worker no lo lanza y restaura lo que ya movio.
        - Durante el convert: se corta el arbol de procesos en un hilo aparte y el
          worker sigue por el camino normal de fallo (restaura originales).
        - Despues del convert (postflight, borrados): no se interrumpe; esa parte es
          corta y cortarla a mitad de un move es lo peligroso.
        """
        with self._skip_lock:
            if self._skip_requested:
                return
            self._skip_requested = True
            proc = self._proc
            if proc is None or proc.poll() is not None:
                return
            job = self._kill_job
            self._kill_done.clear()

        def _kill():
            try:
                how = _kill_process_tree(proc, job)
                self.signals.log_message.emit("  %s ⏭ Skip: convert cortado (%s)." % (self._t(), how))
            except Exception as exc:
                self.signals.log_message.emit("  %s ⚠ Skip: no se pudo cortar el convert: %s" % (self._t(), exc))
            finally:
                self._kill_done.set()

        threading.Thread(target=_kill, name="TranscodeSkipKill", daemon=True).start()

    # ── Helpers de tiempo ────────────────────────────────────────────────

    def _t(self) -> str:
        """Retorna el tiempo transcurrido desde el inicio del worker como '[N.Ns]'."""
        return "[%.1fs]" % (time.perf_counter() - self._start_time)

    # ── Entry point del hilo secundario ──────────────────────────────────

    @Slot()
    def run(self):
        self._start_time = time.perf_counter()
        total = len(self.job_sequences)
        self.signals.log_message.emit(
            "%s Iniciando transcode — %d secuencia%s" % (
                self._t(), total, "" if total == 1 else "s"
            )
        )

        all_results = []
        try:
            for idx, (row_i, item, tw, th) in enumerate(self.job_sequences, 1):
                seq_name = item.get("name", Path(item["path"]).name)
                self.signals.log_message.emit(
                    "%s [%d/%d] %s" % (self._t(), idx, total, seq_name)
                )
                result = self._transcode_sequence(row_i, item, tw, th, idx, total)
                all_results.append(result)

            ok_count = sum(1 for r in all_results if r.get("ok"))
            self.signals.log_message.emit(
                "%s Transcode completo: %d/%d OK" % (self._t(), ok_count, total)
            )
        except Exception as exc:
            self.signals.error.emit("Error inesperado en worker: %s" % str(exc))
            return

        self.signals.all_done.emit(all_results)

    # ── Proceso de una secuencia ──────────────────────────────────────────

    def _transcode_sequence(
        self,
        row_i: int,
        item: dict,
        tw: int | None,
        th: int | None,
        seq_idx: int,
        seq_total: int,
    ) -> dict:
        item_path = Path(item["path"])
        seq_name  = item.get("name", item_path.name)
        seq_start = time.perf_counter()

        originals_dir: Path | None = None
        temp_src_dir:  Path | None = None
        cleanup_warning = ""

        try:
            if self._skip_requested:
                raise TranscodeSkipped(SKIPPED_BY_USER)

            # Antes de mover un solo EXR: sin el Python del pack no hay convert,
            # y no se usa ningun otro Python de la maquina.
            if not self._python_exe.exists():
                raise RuntimeError(
                    "Falta el Python del pack: %s. Reinstalar LGA HieroTools." % self._python_exe
                )

            # ── 1. Preparar paths de src / dst ────────────────────────
            if self.test_mode:
                src_dir = item_path
                dst_dir = item_path / "test_transcode"
                src_count = _exr_count(src_dir)
                self.signals.log_message.emit(
                    "  %s preflight item_path=%s item_exr_count=%d mode=test" % (
                        self._t(), item_path, src_count
                    )
                )
                if src_count <= 0:
                    raise RuntimeError("No se encontraron EXR fuente en: %s" % item_path)
                dst_dir.mkdir(parents=True, exist_ok=True)

            elif self.move_originals:
                # Mueve los EXR a _input/Originals/<nombre_carpeta_plate>/
                originals_dir = item_path.parent / "Originals" / item_path.name
                originals_parent = originals_dir.parent
                _ensure_safe_child(originals_dir, originals_parent, "Originals plate dir")
                item_count = _exr_count(item_path)
                originals_count = _exr_count(originals_dir)
                self.signals.log_message.emit(
                    "  %s preflight item_path=%s originals_dir=%s item_exr_count=%d originals_exr_count=%d"
                    % (self._t(), item_path, originals_dir, item_count, originals_count)
                )
                if item_count <= 0 and originals_count <= 0:
                    raise RuntimeError(
                        "Preflight abortado: no hay EXR fuente en item_path ni Originals. item_path=%s originals_dir=%s"
                        % (item_path, originals_dir)
                    )
                if originals_count > 0:
                    raise RuntimeError(
                        "Preflight abortado: Originals/%s ya contiene EXR. Debe resolverse por overwrite antes del worker."
                        % item_path.name
                    )
                originals_dir.mkdir(parents=True, exist_ok=True)
                moved = self._move_exrs(item_path, originals_dir)
                if moved == 0:
                    raise RuntimeError("No se encontraron EXR en: %s" % item_path)
                moved_count = _exr_count(originals_dir)
                if moved_count < moved:
                    raise RuntimeError(
                        "Move inseguro: movidos=%d pero Originals tiene %d EXR. originals_dir=%s"
                        % (moved, moved_count, originals_dir)
                    )
                self.signals.log_message.emit(
                    "  %s %d EXR movidos a Originals/%s/" % (self._t(), moved, item_path.name)
                )
                src_dir = originals_dir
                dst_dir = item_path

            else:
                # Sin move_originals: usar carpeta temporal como buffer
                temp_src_dir = item_path / "_tc_temp_src"
                _ensure_safe_child(temp_src_dir, item_path, "_tc_temp_src")
                item_count = _exr_count(item_path)
                temp_count = _exr_count(temp_src_dir)
                self.signals.log_message.emit(
                    "  %s preflight item_path=%s temp_src=%s item_exr_count=%d temp_exr_count=%d"
                    % (self._t(), item_path, temp_src_dir, item_count, temp_count)
                )
                if item_count <= 0 and temp_count <= 0:
                    raise RuntimeError(
                        "Preflight abortado: no hay EXR fuente en item_path ni _tc_temp_src. item_path=%s temp=%s"
                        % (item_path, temp_src_dir)
                    )
                if temp_count > 0:
                    raise RuntimeError(
                        "Preflight abortado: _tc_temp_src ya contiene EXR. Debe resolverse por overwrite antes del worker."
                    )
                temp_src_dir.mkdir(parents=True, exist_ok=True)
                moved = self._move_exrs(item_path, temp_src_dir)
                if moved == 0:
                    raise RuntimeError("No se encontraron EXR en: %s" % item_path)
                src_dir = temp_src_dir
                dst_dir = item_path

            # ── 2. Construir manifest ─────────────────────────────────
            compression        = self.global_opts.get("compression", "dwaa")
            dwa_level          = int(self.global_opts.get("dwa_level", 45))
            resize_filter      = self.global_opts.get("resize_filter", "lanczos3")
            workers            = int(self.global_opts.get("workers", 6))
            exrmetrics_threads = int(self.global_opts.get("exrmetrics_threads", workers))
            cpu_preset         = self.global_opts.get("cpu_preset")
            channels           = self.global_opts.get("channels", "all")
            pixel_aspect_ratio = self.global_opts.get("pixel_aspect_ratio", None)

            manifest = build_manifest_for_sequence(
                item, src_dir, dst_dir, tw, th,
                compression, dwa_level, resize_filter,
                overwrite=True,
                channels=channels,
                pixel_aspect_ratio=pixel_aspect_ratio,
            )
            manifest["workers"] = workers
            manifest["exrmetrics_threads"] = exrmetrics_threads
            has_resize = bool(manifest.get("resize"))
            # hdr_resize y ocio_round_trip NO se fuerzan desde aquí.
            # LGA_EXR_Convert los auto-detecta: si el material es AP0 y hay resize,
            # activa hdr_resize automáticamente sin intervención manual.

            frame_count = len(manifest["tasks"])
            if frame_count == 0:
                raise RuntimeError("No se encontraron frames EXR en: %s" % src_dir)

            # Emitir sequence_started DESPUÉS de preparar archivos y conocer frame_count.
            # La UI puede iniciar la barra de progreso sabiendo dst_dir y total de frames.
            self.signals.sequence_started.emit(row_i, str(dst_dir), frame_count)

            resize_info = (
                "%dx%d · %s" % (tw, th, resize_filter)
                if manifest["resize"] else "resolución original"
            )
            mode_info = " | hdr_mode=auto" if has_resize else ""
            self.signals.log_message.emit(
                "  %s %d frames | %s%s | comp: %s%s | CPU: %s | workers: %d | exrmetrics threads: %d" % (
                    self._t(), frame_count, resize_info, mode_info,
                    compression,
                    (":%d" % dwa_level) if compression.lower().startswith("dwa") else "",
                    cpu_preset or "custom",
                    workers,
                    exrmetrics_threads,
                )
            )

            # ── 3. Escribir manifest a archivo temporal ───────────────
            with tempfile.NamedTemporaryFile(
                mode="w", suffix=".json", delete=False, encoding="utf-8"
            ) as tf:
                json.dump(manifest, tf, indent=2)
                manifest_path = Path(tf.name)

            log_json_path = manifest_path.with_suffix(".result.json")

            # ── 4. Ejecutar LGA_EXR_Convert.py ───────────────────────
            # -I: aislado de PYTHONPATH/PYTHONHOME que hereda de NKS; el convert
            # usa solo la libreria estandar del Python del pack.
            cmd = [
                str(self._python_exe),
                "-I",
                str(self._convert_script),
                "--manifest", str(manifest_path),
                "--log-json", str(log_json_path),
            ]

            extra = {}
            if platform.system() == "Windows":
                extra["creationflags"] = subprocess.CREATE_NO_WINDOW
            else:
                # Grupo propio: el skip corta convert e hijos con killpg.
                extra["start_new_session"] = True

            with self._skip_lock:
                if self._skip_requested:
                    raise TranscodeSkipped(SKIPPED_BY_USER)
                proc = subprocess.Popen(
                    cmd,
                    stdout=subprocess.PIPE,
                    stderr=subprocess.PIPE,
                    text=True,
                    **extra,
                )
                self._proc = proc
                self._kill_job = _attach_kill_group(proc)
            try:
                proc_stdout, proc_stderr = proc.communicate()
            finally:
                with self._skip_lock:
                    self._proc = None
                    skipped = self._skip_requested
            if skipped:
                # El restore de abajo no puede empezar hasta que el ultimo hijo este
                # muerto: un oiiotool vivo escribiria encima del original restaurado.
                self._kill_done.wait(30)
            _release_kill_group(self._kill_job)
            self._kill_job = None

            # ── 5. Parsear resultado ──────────────────────────────────
            report = None
            if skipped:
                report = {"ok": False, "error": SKIPPED_BY_USER, "skipped": True}
            if report is None and log_json_path.exists():
                try:
                    report = json.loads(log_json_path.read_text(encoding="utf-8"))
                except Exception:
                    pass
            if report is None and (proc_stdout or "").strip():
                try:
                    report = json.loads(proc_stdout)
                except Exception:
                    pass
            if report is None:
                stderr_snippet = (proc_stderr or "sin salida")[:300]
                report = {"ok": False, "error": stderr_snippet}

            elapsed   = time.perf_counter() - seq_start
            ok        = bool(report.get("ok", False))
            ok_count  = report.get("ok_count", 0)
            fps_rate  = report.get("fps", 0.0)

            if ok:
                self.signals.log_message.emit(
                    "  %s ✓ OK — %d/%d frames en %.1fs (%.1f fps)" % (
                        self._t(), ok_count, frame_count, elapsed, fps_rate
                    )
                )
            elif skipped:
                self.signals.log_message.emit(
                    "  %s ⏭ SKIPPED — salteado desde la cola tras %.1fs" % (self._t(), elapsed)
                )
            else:
                failed   = report.get("failed_count", frame_count - ok_count)
                err_msg  = report.get("error") or "fallo desconocido"
                self.signals.log_message.emit(
                    "  %s ✗ ERROR — %d frames fallaron: %s" % (
                        self._t(), failed, err_msg[:200]
                    )
                )

            # ── 6. Post-transcode: originales / restauración ──────────
            if ok and not self.test_mode:
                final_count = _exr_count(dst_dir)
                self.signals.log_message.emit(
                    "  %s postflight dst_dir=%s output_exr_count=%d expected_ok_count=%d" % (
                        self._t(), dst_dir, final_count, ok_count
                    )
                )
                if final_count <= 0 or (ok_count and final_count < ok_count):
                    ok = False
                    report["ok"] = False
                    report["error"] = (
                        "Postflight abortado: output incompleto. dst_dir=%s output_exr_count=%d expected=%d"
                        % (dst_dir, final_count, ok_count)
                    )
                    self.signals.log_message.emit("  %s ✗ %s" % (self._t(), report["error"]))

            if ok and not self.test_mode:
                if originals_dir and self.delete_originals:
                    final_count = _exr_count(dst_dir)
                    if final_count <= 0:
                        raise RuntimeError(
                            "Delete Originals bloqueado: output sin EXR. dst_dir=%s originals_dir=%s"
                            % (dst_dir, originals_dir)
                        )
                    # Nunca levanta: ver _cleanup_after_success. Y "eliminado" solo si se
                    # verifico en disco que la carpeta ya no esta.
                    removed_ok, detail = _cleanup_after_success(
                        originals_dir, originals_dir.parent, "delete Originals after success"
                    )
                    if not removed_ok and originals_dir.exists():
                        # Un original tomado un instante por el host: segundo intento.
                        time.sleep(_CLEANUP_RETRY_PAUSE_SECONDS)
                        removed_ok, detail = _cleanup_after_success(
                            originals_dir, originals_dir.parent, "delete Originals after success"
                        )
                    if not removed_ok:
                        cleanup_warning = (
                            "Converted OK, but the originals could not be fully deleted (%s). "
                            "What is left is in %s" % (detail, originals_dir)
                        )
                    if removed_ok:
                        self.signals.log_message.emit(
                            "  %s Originals/%s eliminado (verificado)." % (self._t(), item_path.name)
                        )
                        # Remover la carpeta padre Originals/ si quedó vacía
                        parent_orig = originals_dir.parent
                        try:
                            parent_orig.rmdir()
                        except Exception:
                            pass
                    else:
                        self.signals.log_message.emit(
                            "  %s ⚠ Originals/%s NO se borro por completo (%s). "
                            "El transcode esta OK; los originales que quedaron siguen en %s"
                            % (self._t(), item_path.name, detail, originals_dir)
                        )
                elif originals_dir:
                    # Se conservan los originales: dejar registrado QUE convertidos se
                    # escribieron, para que un overwrite futuro pueda demostrarlo. Nunca
                    # levanta (ver _cleanup_after_success).
                    try:
                        _write_outputs_manifest(originals_dir, dst_dir)
                    except Exception as exc:
                        self.signals.log_message.emit(
                            "  %s ⚠ No se pudo escribir el registro de convertidos en %s: %s"
                            % (self._t(), originals_dir, exc)
                        )
                elif temp_src_dir and temp_src_dir.exists():
                    removed_ok, detail = _cleanup_after_success(
                        temp_src_dir, item_path, "_tc_temp_src after success"
                    )
                    if removed_ok:
                        self.signals.log_message.emit(
                            "  %s _tc_temp_src/ eliminado (verificado)." % self._t()
                        )
                    else:
                        self.signals.log_message.emit(
                            "  %s ⚠ _tc_temp_src/ NO se borro por completo (%s). "
                            "El transcode esta OK; lo que quedo sigue en %s"
                            % (self._t(), detail, temp_src_dir)
                        )

            elif not ok and not self.test_mode:
                # Restaurar originales en caso de fallo
                restore_from = originals_dir or temp_src_dir
                if restore_from and restore_from.exists():
                    before_restore = _exr_count(restore_from)
                    restored = self._restore_exrs(restore_from, item_path)
                    item_after_restore = _exr_count(item_path)
                    self._remove_empty_buffer_dirs(restore_from, originals_dir)
                    if before_restore > 0 and item_after_restore <= 0:
                        raise RuntimeError(
                            "Restore fallido: source=%s item_path=%s restored=%d item_exr_count=%d"
                            % (restore_from, item_path, restored, item_after_restore)
                        )
                    self.signals.log_message.emit(
                        "  %s ↩ %d originales restaurados." % (self._t(), restored)
                    )

            # Limpiar archivos temporales del manifest
            try:
                manifest_path.unlink(missing_ok=True)
                log_json_path.unlink(missing_ok=True)
            except Exception:
                pass

            stats = {
                "ok":              ok,
                "frame_count":     frame_count,
                "ok_count":        ok_count,
                "elapsed_seconds": elapsed,
                "fps":             fps_rate,
            }
            if not ok:
                stats["error"] = report.get("error") or "fallo desconocido"
                stats["skipped"] = skipped
            elif cleanup_warning:
                # El transcode esta bien pero quedo algo sin borrar: la cola lo
                # muestra como DONE con aviso, no como un DONE limpio.
                stats["warning"] = cleanup_warning
            self.signals.sequence_done.emit(row_i, ok, stats)

            return {"row_i": row_i, "ok": ok, "name": seq_name, **stats}

        except Exception as exc:
            elapsed  = time.perf_counter() - seq_start
            err_msg  = str(exc)
            if isinstance(exc, TranscodeSkipped):
                self.signals.log_message.emit(
                    "  %s ⏭ SKIPPED — salteado desde la cola antes del convert" % self._t()
                )
            else:
                self.signals.log_message.emit(
                    "  %s ✗ EXCEPCIÓN: %s" % (self._t(), err_msg)
                )
            # Intentar restaurar si hay carpeta de buffer
            restore_from = originals_dir or temp_src_dir
            if restore_from and restore_from.exists() and not self.test_mode:
                before_restore = _exr_count(restore_from)
                restored = self._restore_exrs(restore_from, item_path)
                item_after_restore = _exr_count(item_path)
                self._remove_empty_buffer_dirs(restore_from, originals_dir)
                self.signals.log_message.emit(
                    "  %s ↩ %d originales restaurados (tras excepción). item_exr_count=%d source_before=%d" % (
                        self._t(), restored, item_after_restore, before_restore
                    )
                )
            stats = {"ok": False, "error": err_msg, "elapsed_seconds": elapsed,
                     "frame_count": 0, "ok_count": 0, "fps": 0.0,
                     "skipped": isinstance(exc, TranscodeSkipped)}
            self.signals.sequence_done.emit(row_i, False, stats)
            return {"row_i": row_i, "ok": False, "name": seq_name, **stats}

    # ── File helpers ──────────────────────────────────────────────────────

    @staticmethod
    def _remove_empty_buffer_dirs(restore_from: Path, originals_dir) -> None:
        """Tras un restore, saca la carpeta de buffer y, si era Originals/<plate>, tambien
        el `Originals/` padre. Solo `rmdir`: si queda cualquier cosa adentro, no se toca."""
        try:
            restore_from.rmdir()
        except Exception:
            return
        if originals_dir is not None and restore_from == originals_dir:
            try:
                originals_dir.parent.rmdir()
            except Exception:
                pass

    @staticmethod
    def _move_one_exr(src: Path, dst: Path) -> None:
        """Mueve UN EXR sin dejar nunca una copia a medias como unica version.

        - Nunca pisa: si el destino ya existe, levanta.
        - Mismo disco: `os.rename`, atomico. Si falla (archivo tomado por un antivirus o
          un indexador), levanta y el archivo sigue entero en el origen. Antes se caia a
          `shutil.move`, que copia y puede dejar un destino parcial.
        - Discos distintos: copiar, verificar el tamano y recien ahi borrar el origen. Si
          la copia falla, se borra SOLO esa copia parcial (la acabamos de crear).
        """
        src = Path(src)
        dst = Path(dst)
        if dst.exists():
            raise RuntimeError("Move bloqueado: el destino ya existe: %s" % dst)
        try:
            os.rename(str(src), str(dst))
            return
        except OSError:
            try:
                same_device = os.stat(str(src)).st_dev == os.stat(str(dst.parent)).st_dev
            except OSError:
                same_device = True
            if same_device:
                raise
        try:
            shutil.copy2(str(src), str(dst))
            if os.path.getsize(str(dst)) != os.path.getsize(str(src)):
                raise RuntimeError("Copia incompleta: %s" % dst)
        except Exception:
            try:
                if dst.exists():
                    dst.unlink()
            except Exception:
                pass
            raise
        # Si esto falla quedan DOS copias completas: no se pierde nada.
        os.unlink(str(src))

    @staticmethod
    def _move_exrs(src_dir: Path, dst_dir: Path) -> int:
        """
        Mueve todos los .exr de src_dir a dst_dir, uno por uno con `_move_one_exr`.

        Si falla a mitad, levanta: cada EXR queda entero en el origen O en el destino,
        nunca a medias, y el restore solo devuelve lo que efectivamente se movio.

        Returns:
            Número de archivos movidos.
        """
        src_path = Path(src_dir)
        dst_path = Path(dst_dir)
        dst_path.mkdir(parents=True, exist_ok=True)
        moved = 0
        for f in sorted(src_path.glob("*.exr")):
            TranscodeWorker._move_one_exr_patient(f, dst_path / f.name)
            moved += 1
        return moved

    @staticmethod
    def _move_one_exr_patient(src: Path, dst: Path) -> None:
        """`_move_one_exr` con espera si el EXR esta tomado por otro proceso.

        El host (NKS) abre un cuadro solo mientras lo lee y lo suelta enseguida
        (medido: en reposo no deja ningun handle). Un rename que cae justo en esa
        lectura falla con PermissionError; reintentar un momento despues alcanza.
        Reintentar no arriesga nada: el rename es atomico y mientras falla el EXR
        sigue entero en el origen. Si sigue tomado al agotar la espera, levanta
        nombrando el archivo. Solo para hilos de trabajo: duerme entre intentos.
        """
        deadline = time.monotonic() + _LOCKED_EXR_WAIT_SECONDS
        while True:
            try:
                TranscodeWorker._move_one_exr(src, dst)
                return
            except PermissionError as exc:
                if time.monotonic() >= deadline:
                    raise RuntimeError(
                        "EXR tomado por otro proceso tras %ds de espera, no se pudo mover: %s (%s)"
                        % (_LOCKED_EXR_WAIT_SECONDS, src, exc)
                    )
                time.sleep(_LOCKED_EXR_RETRY_INTERVAL)

    @staticmethod
    def _restore_exrs(src_dir: Path, dst_dir: Path) -> int:
        """
        Restaura EXR fuente a dst_dir.

        Un EXR de dst_dir se borra SOLO si su original con el mismo nombre esta a salvo
        en src_dir: ese es un output (parcial o no) que el original va a reemplazar. Todo
        EXR de dst_dir SIN par en src_dir se deja: si el move fallo a mitad, esos son
        originales que todavia no se habian movido y son la unica copia. Antes se borraba
        todo `*.exr` de dst_dir.
        """
        src_path = Path(src_dir)
        dst_path = Path(dst_dir)
        source_count = _exr_count(src_path)
        if source_count <= 0:
            return 0
        dst_path.mkdir(parents=True, exist_ok=True)
        safe_names = {f.name for f in src_path.glob("*.exr") if f.is_file()}
        for f in list(dst_path.glob("*.exr")):
            if f.name in safe_names:
                # Misma paciencia que el move: el host puede estar leyendo ese
                # convertido parcial. Su original sigue a salvo en src_dir.
                deadline = time.monotonic() + _LOCKED_EXR_WAIT_SECONDS
                while True:
                    try:
                        _safe_remove_exr(f, dst_path, "partial output cleanup before restore")
                        break
                    except PermissionError:
                        if time.monotonic() >= deadline:
                            raise
                        time.sleep(_LOCKED_EXR_RETRY_INTERVAL)
        restored = TranscodeWorker._move_exrs(src_path, dst_path)
        restored_count = _exr_count(dst_path)
        if restored_count < source_count:
            raise RuntimeError(
                "Restore incompleto: source=%s dst=%s restored_count=%d expected=%d"
                % (src_path, dst_path, restored_count, source_count)
            )
        return restored
