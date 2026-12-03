"""
____________________________________________________________________

  LGA_NKS_KeyshotMarkers v1.00 | Lega

  Markers rojos de keyshot en el timeline activo. Los llama el Flow Pull
  al terminar, en cada corrida.

  Por que existe: en PipeSync un shot es keyshot si alguna de sus tasks
  tiene el flag (rombo rojo en el tab PROD). En NKS ese dato no se veia.
  Ahora cada shot keyshot lleva un marker rojo de secuencia (Tag de rango,
  icono TagRed, el mismo de los Tag Presets de NKS) sobre el tramo de
  timeline que ocupan sus clips.

  Por que marker de secuencia y no tag de clip: el Pull borra todos los
  tags de cada clip que procesa (los de version vieja), y un marker de
  keyshot tiene que sobrevivir a eso.

  Se reconstruye entero en cada Pull: se borran los markers rojos y se
  vuelven a poner donde estan hoy los clips, asi un shot que se movio en
  el timeline o dejo de ser keyshot queda bien sin pensar en casos.
  Se borra todo marker de secuencia con icono rojo SALVO los de Shot Marks
  (metadata tag.lga_shotmarks): esos usan el rojo para "el shot ya no esta
  en la planilla" y son de otra herramienta.

  El nombre del marker es "<shot> Keyshot", no el shot pelado:
  hiero.core.Tag(nombre) nace con la metadata de un tag que ya existio con
  ese nombre (medido en NKS 16 por Shot Marks), y Shot Marks nombra sus
  marcas con el shot. Con el mismo nombre una herramienta heredaria la
  metadata de la otra y una podria borrar las marcas de la otra.

  Fuente del dato: tasks.keyshot de pipesync_stats.db del contexto activo
  (lo llena PipeSync desde el campo sg_pipesync_keyshot de Flow). El shot
  se cruza por proyecto + codigo, que en esa DB es el mismo shot_name de
  pipesync.db.

  v1.00: Version inicial.
____________________________________________________________________
"""

import os
import sqlite3

KEYSHOT_META_KEY = "tag.lga_keyshot"
SHOTMARKS_META_KEY = "tag.lga_shotmarks"
KEYSHOT_ICON = "icons:TagRed.png"
KEYSHOT_NAME_SUFFIX = " Keyshot"
KEYSHOT_NOTE = "Keyshot (PipeSync)"
UNDO_NAME = "Keyshot Markers"


def _noop_log(*_args):
    pass


def load_keyshot_shots(stats_db_path):
    """Set de (proyecto, shot) en minusculas con alguna task keyshot.

    Abre la DB en solo lectura. Devuelve None si la DB no existe o no se
    puede leer: el que llama distingue "sin dato" de "ningun keyshot", porque
    sin dato no hay que borrar los markers que ya estan.
    """
    if not stats_db_path or not os.path.exists(stats_db_path):
        return None
    uri = "file:%s?mode=ro" % stats_db_path.replace("\\", "/")
    conn = sqlite3.connect(uri, uri=True, timeout=5)
    try:
        rows = conn.execute(
            """
            SELECT DISTINCT p.project_name, s.code
            FROM tasks t
            JOIN shots s ON s.id = t.shot_id
            JOIN projects p ON p.id = s.project_id
            WHERE t.keyshot = 1
            """
        ).fetchall()
    finally:
        conn.close()
    return {
        (str(project or "").strip().lower(), str(code or "").strip().lower())
        for project, code in rows
        if code
    }


def merge_ranges(ranges):
    """Une rangos [in, out] inclusivos que se tocan o se pisan.

    Un shot con clips en varios tracks da un solo tramo; si el mismo shot
    aparece en dos lugares separados del timeline, da dos.
    """
    merged = []
    for frame_in, frame_out in sorted(ranges):
        if merged and frame_in <= merged[-1][1] + 1:
            merged[-1][1] = max(merged[-1][1], frame_out)
        else:
            merged.append([frame_in, frame_out])
    return [tuple(r) for r in merged]


def keyshot_ranges(shot_ranges, keyshots):
    """{shot_code: [(in, out), ...]} solo de los shots keyshot, ya unidos.

    shot_ranges: {(proyecto, shot_code): [(in, out), ...]} con el shot_code
    como viene del nombre del clip (se usa para el nombre del marker).
    """
    result = {}
    for (project, shot_code), ranges in shot_ranges.items():
        key = (str(project or "").strip().lower(), str(shot_code or "").strip().lower())
        if key in keyshots:
            result.setdefault(shot_code, []).extend(ranges)
    return {shot: merge_ranges(ranges) for shot, ranges in result.items()}


def _tag_has_key(tag, key):
    try:
        return tag.metadata().hasKey(key)
    except Exception:
        return False


def _tag_icon(tag):
    try:
        return str(tag.icon() or "")
    except Exception:
        return ""


def is_removable_red_marker(tag):
    """Markers que el Pull borra antes de repintar: los propios y cualquier
    rojo que no sea de Shot Marks."""
    if _tag_has_key(tag, KEYSHOT_META_KEY):
        return True
    if _tag_has_key(tag, SHOTMARKS_META_KEY):
        return False
    # "icons:TagRed.png": el prefijo "icons:" no es un drive para
    # os.path.basename, asi que se corta a mano por ":" y por las barras.
    icon = _tag_icon(tag).replace("\\", "/").replace(":", "/")
    return icon.rsplit("/", 1)[-1].lower() == "tagred.png"


def collect_shot_ranges(sequence, resolve_shot, log=_noop_log):
    """Recorre todos los clips de video y agrupa sus rangos por shot.

    resolve_shot(file_path) -> (proyecto, shot_code) o None. Es el parseo del
    Pull, que se pasa de afuera para no duplicar la logica de nombres.
    """
    import hiero.core

    shot_ranges = {}
    for track in sequence.videoTracks():
        for item in track.items():
            if isinstance(item, hiero.core.EffectTrackItem):
                continue
            try:
                infos = item.source().mediaSource().fileinfos()
                file_path = infos[0].filename() if infos else None
            except Exception:
                file_path = None
            if not file_path:
                continue
            try:
                resolved = resolve_shot(file_path)
            except Exception as exc:
                log("[Keyshot] No se pudo resolver el shot de %s: %s" % (file_path, exc))
                continue
            if not resolved or not resolved[1]:
                continue
            frame_in, frame_out = int(item.timelineIn()), int(item.timelineOut())
            if frame_out < frame_in:
                continue
            shot_ranges.setdefault(tuple(resolved), []).append((frame_in, frame_out))
    return shot_ranges


def rebuild_keyshot_markers(sequence, stats_db_path, resolve_shot, log=_noop_log, undo=True):
    """Borra los markers rojos de la secuencia y pinta uno por keyshot.

    undo=True lo hace en un undo propio. El Pull pasa undo=False: ya corre
    dentro del beginUndo que abre el Flow Panel alrededor de FPT_Hiero(), y
    anidar bloques de undo es lo que el repo evita. Devuelve un dict con lo que hizo, para el log.
    Sin DB legible no toca nada: borrar sin poder repintar dejaria el
    timeline sin keyshots.
    """
    import hiero.core

    summary = {"removed": 0, "added": 0, "keyshots_in_timeline": 0, "skipped": None}
    if sequence is None:
        summary["skipped"] = "sin secuencia activa"
        return summary
    keyshots = load_keyshot_shots(stats_db_path)
    if keyshots is None:
        summary["skipped"] = "no se pudo leer %s" % stats_db_path
        log("[Keyshot] %s; no se tocan los markers." % summary["skipped"])
        return summary

    ranges_by_shot = keyshot_ranges(collect_shot_ranges(sequence, resolve_shot, log), keyshots)
    summary["keyshots_in_timeline"] = len(ranges_by_shot)

    def _apply():
        for tag in list(sequence.tags()):
            if is_removable_red_marker(tag):
                sequence.removeTag(tag)
                summary["removed"] += 1
        for shot_code in sorted(ranges_by_shot):
            for frame_in, frame_out in ranges_by_shot[shot_code]:
                tag = hiero.core.Tag(shot_code + KEYSHOT_NAME_SUFFIX, KEYSHOT_ICON)
                tag.setNote(KEYSHOT_NOTE)
                tag.metadata().setValue(KEYSHOT_META_KEY, "1")
                sequence.addTagToRange(tag, frame_in, frame_out)
                summary["added"] += 1

    if undo:
        with sequence.project().beginUndo(UNDO_NAME):
            _apply()
    else:
        _apply()

    log(
        "[Keyshot] Markers: %d borrados, %d puestos (%d shots keyshot en el timeline, %d en la DB)."
        % (summary["removed"], summary["added"], summary["keyshots_in_timeline"], len(keyshots))
    )
    return summary
