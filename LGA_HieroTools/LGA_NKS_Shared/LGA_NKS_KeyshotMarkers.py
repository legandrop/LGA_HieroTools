"""
____________________________________________________________________

  LGA_NKS_KeyshotMarkers v1.03 | Lega

  Markers rojos de keyshot en el timeline activo. Los llama el Flow Pull
  al terminar, en cada corrida.

  v1.03: Acepta varias bases: un timeline puede tener proyectos de dos apps.
  v1.02: Incremental: los markers propios que ya estan en su lugar se
         quedan y solo se saca y se pone la diferencia (plan_marker_changes).
         Borrar y volver a poner los 75 markers de un timeline en cada Pull
         costaba 1,5 s del hilo principal, con NKS congelado. Si no hay nada
         que cambiar no se abre ni un undo.
  v1.01: El lugar del shot sale de sus tracks de task (_comp_, _roto_,
         _cleanup_, _cg_ y sus Rev); el EditRef y los demas tracks solo si
         no tiene ninguno. Un bPlate reusado debajo de otro shot le ponia un
         segundo marker al shot del bPlate. El marker pasa a ser de un
         cuadro, en el centro del clip, en vez de cubrir el rango desde el
         primer cuadro (no se leia a que clip apuntaba).

  Por que existe: en PipeSync un shot es keyshot si alguna de sus tasks
  tiene el flag (rombo rojo en el tab PROD). En NKS ese dato no se veia.
  Ahora cada shot keyshot lleva un marker rojo de secuencia (icono TagRed,
  el mismo de los Tag Presets de NKS) de un cuadro, en el centro del tramo
  que ocupan sus clips de task.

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


def load_keyshot_shots(stats_db_paths):
    """Set de (proyecto, shot) en minusculas con alguna task keyshot.

    Abre la DB en solo lectura. Devuelve None si la DB no existe o no se
    puede leer: el que llama distingue "sin dato" de "ningun keyshot", porque
    sin dato no hay que borrar los markers que ya estan. Con varias bases junta
    los de todas, y alcanza con que falte una para devolver None.
    """
    if isinstance(stats_db_paths, (list, tuple)):
        found = [load_keyshot_shots(path) for path in stats_db_paths]
        return None if not found or None in found else set().union(*found)
    stats_db_path = stats_db_paths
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

    shot_ranges: {(proyecto, shot_code): [(rango, in, out), ...]} con el
    shot_code como viene del nombre del clip (se usa para el nombre del
    marker). De cada shot se usan solo los clips del MEJOR rango (el numero
    mas chico, ver track_rank): un plate reusado debajo de otro shot no
    tiene que ubicar al shot del plate.
    """
    result = {}
    for (project, shot_code), entries in shot_ranges.items():
        key = (str(project or "").strip().lower(), str(shot_code or "").strip().lower())
        if key in keyshots:
            result.setdefault(shot_code, []).extend(entries)
    picked = {}
    for shot, entries in result.items():
        best = min(rank for rank, _in, _out in entries)
        picked[shot] = merge_ranges([(i, o) for rank, i, o in entries if rank == best])
    return picked


def marker_frame(frame_in, frame_out):
    """Cuadro del marker: el centro del tramo. En el primer cuadro quedaba
    pegado al corte y no se leia a que clip apuntaba."""
    return (int(frame_in) + int(frame_out)) // 2


def track_rank(track_name, file_path, task_tracks):
    """0 = track de task del shot, 1 = EditRef, 2 = cualquier otro.

    Los tracks de task tienen el render del shot en su lugar del corte. Los
    plates se reusan debajo de otros shots (un bPlate de 0100 bajo el 0200),
    asi que solo cuentan si el shot no tiene nada mejor.
    """
    name = str(track_name or "").lower()
    if name in {str(t).lower() for t in (task_tracks or ())}:
        return 0
    if "editref" in name or "editref" in os.path.basename(str(file_path or "")).lower():
        return 1
    return 2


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


def plan_marker_changes(existing, desired):
    """Que markers sacar y cuales poner para llegar a `desired`.

    existing: [(tag, nombre, cuadro, es_propio)] de los markers rojos
    borrables de la secuencia. desired: [(nombre, cuadro)] de los keyshots.
    Un marker propio (con tag.lga_keyshot) que ya esta en su lugar se queda:
    borrar y volver a poner los mismos 75 markers en cada Pull costaba 1,5 s
    del hilo principal (medido en NKS 17). Los rojos ajenos y los duplicados
    se sacan. Devuelve (tags_a_sacar, [(nombre, cuadro)] a poner).
    """
    pending = {}
    for key in desired:
        pending[key] = pending.get(key, 0) + 1
    to_remove = []
    for tag, name, frame, own in existing:
        key = (name, frame)
        if own and pending.get(key, 0) > 0:
            pending[key] -= 1
        else:
            to_remove.append(tag)
    to_add = []
    for key in desired:
        if pending.get(key, 0) > 0:
            pending[key] -= 1
            to_add.append(key)
    return to_remove, to_add


def collect_shot_ranges(sequence, resolve_shot, log=_noop_log, task_tracks=()):
    """Recorre todos los clips de video y agrupa (rango, in, out) por shot.

    resolve_shot(file_path) -> (proyecto, shot_code) o None. Es el parseo del
    Pull, que se pasa de afuera para no duplicar la logica de nombres.
    task_tracks: nombres de los tracks de task (los del Pull).
    """
    import hiero.core

    shot_ranges = {}
    for track in sequence.videoTracks():
        track_name = track.name()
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
            rank = track_rank(track_name, file_path, task_tracks)
            shot_ranges.setdefault(tuple(resolved), []).append((rank, frame_in, frame_out))
    return shot_ranges


def rebuild_keyshot_markers(sequence, stats_db_path, resolve_shot, log=_noop_log, undo=True,
                            task_tracks=()):
    """Borra los markers rojos de la secuencia y pinta uno por keyshot.

    undo=True lo hace en un undo propio. El Pull pasa undo=False: ya corre
    dentro del beginUndo que abre el Flow Panel alrededor de FPT_Hiero(), y
    anidar bloques de undo es lo que el repo evita. Devuelve un dict con lo que hizo, para el log.
    Sin DB legible no toca nada: borrar sin poder repintar dejaria el
    timeline sin keyshots.
    """
    import hiero.core

    summary = {"removed": 0, "added": 0, "kept": 0, "keyshots_in_timeline": 0, "skipped": None}
    if sequence is None:
        summary["skipped"] = "sin secuencia activa"
        return summary
    keyshots = load_keyshot_shots(stats_db_path)
    if keyshots is None:
        summary["skipped"] = "no se pudo leer %s" % stats_db_path
        log("[Keyshot] %s; no se tocan los markers." % summary["skipped"])
        return summary

    ranges_by_shot = keyshot_ranges(
        collect_shot_ranges(sequence, resolve_shot, log, task_tracks), keyshots
    )
    summary["keyshots_in_timeline"] = len(ranges_by_shot)

    desired = [
        (shot_code + KEYSHOT_NAME_SUFFIX, marker_frame(frame_in, frame_out))
        for shot_code in sorted(ranges_by_shot)
        for frame_in, frame_out in ranges_by_shot[shot_code]
    ]
    existing = []
    for tag in list(sequence.tags()):
        if not is_removable_red_marker(tag):
            continue
        try:
            frame = int(tag.inTime())
        except Exception:
            frame = None
        existing.append(
            (tag, tag.name(), frame, _tag_has_key(tag, KEYSHOT_META_KEY))
        )
    to_remove, to_add = plan_marker_changes(existing, desired)
    summary["kept"] = len(existing) - len(to_remove)

    def _apply():
        for tag in to_remove:
            sequence.removeTag(tag)
            summary["removed"] += 1
        for name, frame in to_add:
            tag = hiero.core.Tag(name, KEYSHOT_ICON)
            tag.setNote(KEYSHOT_NOTE)
            tag.metadata().setValue(KEYSHOT_META_KEY, "1")
            sequence.addTagToRange(tag, frame, frame)
            summary["added"] += 1

    if not to_remove and not to_add:
        pass  # Todo en su lugar: ni un undo vacio.
    elif undo:
        with sequence.project().beginUndo(UNDO_NAME):
            _apply()
    else:
        _apply()

    log(
        "[Keyshot] Markers: %d borrados, %d puestos, %d ya estaban (%d shots keyshot en el timeline, %d en la DB)."
        % (summary["removed"], summary["added"], summary["kept"],
           summary["keyshots_in_timeline"], len(keyshots))
    )
    return summary
