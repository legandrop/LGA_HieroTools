"""
____________________________________________________________________

  LGA_import_shots_tracks v1.01 | Lega

  Decide en que track va cada plate de Import Shots. Logica pura: sin
  hiero ni Qt, para poder probarla sola.

  Reglas:
  1. Un plate con letra (aPlate, bPlate...) va a su track.
  2. Un plate sin letra (cbPlate, witnessPlate, chart_plate...) es un plate
     EXTRA: va al siguiente track de plate libre. Si no hay, se propone uno
     nuevo.
  3. El aPlate manda: los extras cortos que entran uno detras del otro en
     su duracion comparten track, y un extra mas largo se coloca recortado
     a esa duracion.
  4. El EditRef o un track de task (_comp_, _roto_...) que falta se propone como
     nuevo.
  5. Lo que no va al timeline (SeqRef, el MOV de un plate en EXR) va solo al
     bin.

  Aca no se crea nada: los tracks nuevos se proponen y los crea el import.

  v1.01: Tracks de task y EditRef nuevos, con su lugar en el stack, y destino
         Bin only.
  v1.00: Version inicial.
____________________________________________________________________
"""

import re

from LGA_NKS_Shared.LGA_NKS_TaskScope import all_track_task_names, exr_track_for_task

TRACK_KEY_SEP = "||"
NEW_TRACK_MARK = "new"
# Destino de lo que se importa al bin y no se coloca en el timeline.
BIN_ONLY_KEY = TRACK_KEY_SEP + "bin"

# Tracks de task, de arriba hacia abajo. DMP publica pero no figura en TaskScope.
_TASK_TRACKS = tuple(exr_track_for_task(t) for t in all_track_task_names()) + ("_dmp_",)
_EDITREF_TRACK = "EditRef"

# Un tramo de letras faltantes mas largo que esto no se completa: un xPlate
# suelto en un timeline que llega a jPlate no tiene que crear 13 tracks vacios.
MAX_FILL_RUN = 6

# Sin aPlate en disco, el extra mas largo ocupa el track aPlate, salvo que su
# nombre diga que es material de referencia.
_REFERENCE_WORDS = (
    "ref", "ball", "chrome", "chart", "checker", "witness", "clean", "grey",
    "gray", "cbplate", "ccplate", "crplate", "clplate", "gpplate",
)

# La letra tiene que estar suelta: "cbPlate" no es bPlate ni "LocaPlate" aPlate.
_LETTER_RE = re.compile(r"(?<![a-z])([a-z])plate", re.IGNORECASE)
_TRACK_LETTER_RE = re.compile(r"(?<![a-z])([a-z])plate\s*$", re.IGNORECASE)


# ── nombres ───────────────────────────────────────────────────────────────────

def plate_letter(name):
    """'a' para PROJA_0010_aPlate_v001; None si el plate no tiene letra."""
    match = _LETTER_RE.search(str(name or ""))
    return match.group(1).lower() if match else None


def _exact_letter(track_name):
    """Letra de un track llamado exactamente <letra>Plate; None si no."""
    name = str(track_name or "").strip().lower()
    return name[0] if len(name) == 6 and name.endswith("plate") and name[0].isalpha() else None


def _norm(name):
    return re.sub(r"[^a-z0-9]", "", str(name or "").lower())


def plate_identity(name):
    """Nombre normalizado hasta 'plate': iguala un EXR con su MOV proxy."""
    lower = str(name or "").lower()
    return _norm(lower[:lower.rfind("plate") + 5]) if "plate" in lower else _norm(lower)


def _full_identity(name):
    """Como plate_identity, pero con lo que sigue a 'plate' antes de la version."""
    base = re.split(r"[._-]v\d+", str(name or "").lower())[0]
    return _norm(base) if "plate" in base else plate_identity(name)


def same_plate(item, other):
    """
    True si son versiones del mismo plate. plate_A y plate_B, o aPlate y
    aPlate_denoise, son distintos. Un MOV se compara solo hasta 'plate' contra
    un EXR: su proxy suele llevar un sufijo propio (aPlate_H264).
    """
    if item.get("kind") == other.get("kind"):
        return _full_identity(item["name"]) == _full_identity(other["name"])
    return plate_identity(item["name"]) == plate_identity(other["name"])


def is_mov_proxy(item, items):
    """True si es el MOV de un plate que tambien esta en EXR."""
    return (item.get("kind") == "mov" and "plate" in str(item.get("name", "")).lower()
            and any(it.get("kind") == "exr_seq" and same_plate(item, it) for it in items))


def goes_to_bin(item, items):
    """
    True si un item de _input sin track va solo al bin: el SeqRef, el MOV de un
    plate que esta en EXR y un MOV que no es plate ni EditRef (turntable).
    """
    return ("seqref" in str(item.get("name", "")).lower() or item.get("track") == "?"
            or is_mov_proxy(item, items))


def _is_reference(name):
    """True si lo que dice antes de 'plate' es material de referencia."""
    # Desde el ultimo digito: asi el nombre del shot no cuenta.
    words = _norm(re.search(r"[^0-9]*plate", str(name).lower()).group(0))
    return any(word in words for word in _REFERENCE_WORDS)


def new_track_key(track_name):
    return "%s%s%s" % (track_name, TRACK_KEY_SEP, NEW_TRACK_MARK)


def is_new_track_key(track_key):
    return str(track_key or "").endswith(TRACK_KEY_SEP + NEW_TRACK_MARK)


def _letter_track(letter):
    return "%sPlate" % letter


def can_create(track_name):
    """True si el import sabe crear ese track: <letra>Plate, EditRef o uno de task."""
    return (bool(_exact_letter(track_name)) or track_name == _EDITREF_TRACK
            or track_name in _TASK_TRACKS)


# ── duracion ──────────────────────────────────────────────────────────────────

def timeline_frames(item, fallback=0):
    """Frames que el item ocupa en el timeline (un extra largo va recortado)."""
    frames = item.get("frame_count") or fallback or 0
    limit = item.get("timeline_limit")
    return min(frames, limit) if limit else frames


def is_main_plate(item):
    return bool(plate_letter(item.get("track"))) and not item.get("extra_plate")


def plate_capacity(items):
    """
    Duracion que manda: el aPlate; si no hay, el plate mas largo. 0 si no se
    sabe (un aPlate en MOV sin ffprobe): sin ese dato no se recorta ni se agrupa.
    """
    latest = [it for it in items if it.get("is_latest")]
    mains = [it for it in latest if is_main_plate(it)]
    group = ([it for it in mains if plate_letter(it["track"]) == "a"] or mains
             or [it for it in latest if it.get("extra_plate")])
    exrs = [it for it in group if it.get("kind") == "exr_seq"]
    return max((it.get("frame_count") or 0 for it in exrs or group), default=0)


# ── clasificacion (al escanear _input) ────────────────────────────────────────

def _claim_order(item):
    """Quien se queda con un track pedido por varios: EXR, ultima version."""
    return (item.get("kind") != "exr_seq", not item.get("is_latest"),
            -item.get("version_num", -1))


def mark_plates(items):
    """
    Pone en cada plate de `items`: track (<letra>Plate o None), extra_plate y,
    si es mas largo que el aPlate, timeline_limit. No toca EditRef ni SeqRef.
    """
    plates = [it for it in items
              if it.get("kind") in ("exr_seq", "mov")
              and "plate" in str(it.get("name", "")).lower()
              and not re.search(r"editref|seqref", it["name"], re.IGNORECASE)]
    for it in plates:
        letter = plate_letter(it["name"])
        it["track"] = _letter_track(letter) if letter else None
        it["extra_plate"] = letter is None

    # Dos plates DISTINTOS con la misma letra (aPlate y denoised_aPlate): el de
    # nombre mas corto se queda con el track y el otro pasa a extra.
    for track in {it["track"] for it in plates if it["track"]}:
        claimants = [it for it in plates if it["track"] == track]
        winner = min(claimants, key=lambda it: (
            it["kind"] != "exr_seq", len(plate_identity(it["name"])),
            len(_full_identity(it["name"]))))
        for it in claimants:
            if not same_plate(it, winner):
                it["track"], it["extra_plate"] = None, True

    if not any(it["track"] == "aPlate" for it in plates):
        candidates = [
            it for it in plates
            if it["extra_plate"] and it.get("is_latest") and it.get("frame_count")
            and not _is_reference(it["name"])
        ]
        if candidates:
            main = max(candidates, key=lambda it: it["frame_count"])
            for it in plates:
                if same_plate(it, main):
                    it["track"], it["extra_plate"] = "aPlate", False

    limit = plate_capacity(plates)
    for it in plates:
        it.pop("timeline_limit", None)
        if limit and it["extra_plate"] and (it.get("frame_count") or limit + 1) > limit:
            it["timeline_limit"] = limit
    return items


# ── asignacion ────────────────────────────────────────────────────────────────

def _missing_letters(existing_names, wanted_names):
    """Letras a crear: las pedidas que faltan y los huecos que quedan debajo."""
    existing = {_exact_letter(n) for n in existing_names} - {None}
    wanted = {_exact_letter(n) for n in wanted_names} - {None} - existing
    if not wanted:
        return []
    missing, run = set(wanted), []
    for code in range(ord("a"), ord(max(wanted)) + 1):
        letter = chr(code)
        if letter in existing or letter in wanted:
            if len(run) <= MAX_FILL_RUN:
                missing.update(run)
            run = []
        else:
            run.append(letter)
    return sorted(missing)


def tracks_to_create(existing_names, wanted_names):
    """Tracks que faltan para que existan los pedidos, huecos de letras incluidos."""
    existing = {n.strip().lower() for n in existing_names}
    return ([_letter_track(c) for c in _missing_letters(existing_names, wanted_names)]
            + [t for t in (_EDITREF_TRACK,) + _TASK_TRACKS
               if t in wanted_names and t.lower() not in existing])


def next_free_track(existing_names, taken_names=()):
    """Primer <letra>Plate que no existe ni esta propuesto; None si no quedan."""
    used = {_exact_letter(n) for n in list(existing_names) + list(taken_names)}
    for code in range(ord("a"), ord("z") + 1):
        if chr(code) not in used:
            return _letter_track(chr(code))
    return None


def assign_tracks(items, existing_names):
    """
    Track sugerido para cada item de _input.

    items: dicts ya pasados por mark_plates(). existing_names: tracks del
    timeline. Retorna una lista paralela a items con el nombre del track (puede
    no existir todavia) o None.
    """
    by_lower = {}
    for name in existing_names:
        by_lower.setdefault(name.strip().lower(), name)
    result = [None] * len(items)
    capacity = plate_capacity(items)
    # Tracks con nombre propio (refPlate, Denoised_aPlate), del mas largo al mas
    # corto: el plate que se llama igual va ahi.
    named = sorted((n for n in existing_names
                    if _norm(n).endswith("plate") and not _exact_letter(n)),
                   key=lambda n: -len(_norm(n)))

    def own_track(item):
        identity = plate_identity(item["name"])
        return next((n for n in named if identity.endswith(_norm(n))), None)

    # 1. Los que tienen track propio: plates con letra y EditRef.
    claims = {}
    for index, item in enumerate(items):
        track = item.get("track")
        if not track or track == "?" or item.get("extra_plate"):
            continue
        promoted = _exact_letter(track) and not plate_letter(item["name"])
        track = ((own_track(item) if promoted else None)
                 or (track if track in existing_names else by_lower.get(track.lower()))
                 or (track if can_create(track) else None))
        if track:
            claims.setdefault(track, []).append(index)
    for track, indexes in claims.items():
        result[min(indexes, key=lambda i: _claim_order(items[i]))] = track

    # 2. Los extras, del mas largo al mas corto.
    extras = [i for i, item in enumerate(items) if item.get("extra_plate")]
    exr_ids = {plate_identity(items[i]["name"]) for i in extras
               if items[i]["kind"] == "exr_seq"}
    extras = [i for i in extras if items[i]["kind"] == "exr_seq"
              or plate_identity(items[i]["name"]) not in exr_ids]  # sin los MOV proxy

    taken = {_exact_letter(t) for t in claims}
    free = sorted({_exact_letter(n) for n in existing_names} - {None, "a"} - taken)
    filled = _missing_letters(existing_names, claims)
    pool = free + [c for c in filled if c not in taken and c != "a"]
    pool += [c for c in map(chr, range(ord("b"), ord("z") + 1))
             if c not in pool and c not in taken]
    used = {}  # track -> frames ocupados por extras

    def fits(track, frames):
        return frames and used[track] + frames <= capacity

    def place(index, track, frames):
        result[index] = track
        used[track] = used.get(track, 0) + (frames or capacity or 1)

    latest = [i for i in extras if items[i].get("is_latest")]
    latest.sort(key=lambda i: -(timeline_frames(items[i]) or float("inf")))
    for index in latest:
        frames = timeline_frames(items[index])
        own = own_track(items[index])
        if own and (own not in used or fits(own, frames)):
            place(index, own, frames)
            continue
        track = next((t for t in used if fits(t, frames)), None)
        if track is None and pool:
            letter = pool.pop(0)
            track = by_lower.get(letter + "plate") or _letter_track(letter)
        if track:
            place(index, track, frames)

    # Las versiones viejas de un extra corto usan el lugar que sobra: quedan
    # con track por si se las tilda, pero nunca piden uno nuevo.
    for index in sorted((i for i in extras if i not in latest),
                        key=lambda i: -items[i].get("version_num", -1)):
        frames = timeline_frames(items[index])
        track = next((t for t in used if fits(t, frames)), None)
        if track:
            place(index, track, frames)
    return result


def can_share(items, capacity):
    """True si estos plates entran uno detras del otro en el largo del aPlate."""
    frames = [timeline_frames(it) for it in items]
    if not capacity or not all(frames) or sum(frames) > capacity:
        return False
    if not all(it.get("extra_plate") or is_main_plate(it) for it in items):
        return False
    mains = [_full_identity(it["name"]) for it in items if not it.get("extra_plate")]
    return len(mains) == len(set(mains))  # dos versiones del mismo plate no


def pack_offsets(items):
    """Offset de cada plate dentro del shot: uno detras del otro."""
    offsets, position = [], 0
    for item in items:
        offsets.append(position)
        position += timeline_frames(item)
    return offsets


# ── orden del stack ───────────────────────────────────────────────────────────

def _insert_position(names, letter):
    """
    Donde va <letra>Plate en `names` (de abajo hacia arriba).

    El orden real de los timelines es EditRef, kPlate ... bPlate, aPlate,
    _cleanup_, _roto_, _comp_, BurnIn: el aPlate es el mas ALTO de los plates y
    cada letra va debajo de la anterior.
    """
    by_letter = {}
    for i, name in enumerate(names):
        match = _TRACK_LETTER_RE.search(name)
        if match:
            by_letter.setdefault(match.group(1).lower(), []).append(i)

    def indexes(of_letter):
        # Con nombres repetidos vale el de mas arriba; un Denoised_aPlate
        # cuenta como parte del aPlate.
        found = by_letter[of_letter]
        exact = [i for i in found if _exact_letter(names[i])]
        return exact[-1:] + [i for i in found if i not in exact]

    before = [c for c in by_letter if c < letter]
    if before:
        return min(indexes(max(before)))
    after = [c for c in by_letter if c > letter]
    if after:
        return max(indexes(min(after))) + 1

    # Sin plates en el timeline: debajo de los tracks de task.
    for i, name in enumerate(names):
        low = name.strip().lower()
        if low.startswith("_") or low.replace(" ", "") in ("burnin", "exr", "exrehq", "cg"):
            return i
    return len(names)


def _task_position(names, track):
    """
    Donde va un track de task en `names` (de abajo hacia arriba): _cleanup_,
    _roto_, _compRev_, _comp_, BurnIn. El track de review va pegado debajo del
    suyo, asi que cuenta como parte de esa task.
    """
    lower = [n.strip().lower() for n in names]

    def indexes(task_track):
        return [i for i, n in enumerate(lower)
                if n in (task_track, task_track[:-1] + "rev_")]

    rank = _TASK_TRACKS.index(track)
    for above in reversed(_TASK_TRACKS[:rank]):
        if indexes(above):
            return min(indexes(above))
    for below in _TASK_TRACKS[rank:]:  # la primera es ella: puede estar solo su review
        if indexes(below):
            return max(indexes(below)) + 1
    return next((i for i, n in enumerate(lower)
                 if re.sub(r"[ _]", "", n) == "burnin"), len(names))


def _editref_position(names):
    """El EditRef va abajo de todo; en los timelines reales solo tiene debajo un SeqRef."""
    return next((i for i, n in enumerate(names) if _norm(n) != "seqref"), len(names))


def merged_stack(existing_names, new_names):
    """Stack final, de abajo hacia arriba: [(nombre, indice viejo o None)]."""
    stack = [(name, i) for i, name in enumerate(existing_names)]
    # Primero las letras, en orden; despues el EditRef y las tasks.
    for track in sorted(new_names, key=lambda t: _exact_letter(t) or "~"):
        names, letter = [name for name, _ in stack], _exact_letter(track)
        if letter:
            position = _insert_position(names, letter)
        elif track == _EDITREF_TRACK:
            position = _editref_position(names)
        else:
            position = _task_position(names, track)
        stack.insert(position, (track, None))
    return stack


def rekey(track_key, old_names, new_names):
    """
    Clave de track despues de un cambio del timeline hecho afuera de la ventana
    (otra ventana importo, un undo). El indice de la clave ya no vale: se sigue
    al mismo track por nombre y, si el nombre esta repetido, por cual de ellos
    era. Uno que ya no existe vuelve a ser un track sugerido, si se puede crear.
    """
    if track_key == BIN_ONLY_KEY:
        return track_key
    name, _sep, mark = str(track_key).rpartition(TRACK_KEY_SEP)
    same = [i for i, n in enumerate(new_names)
            if n.strip().lower() == name.strip().lower()]
    if not same:
        return new_track_key(name) if can_create(name) else None
    if mark == NEW_TRACK_MARK:
        index = same[-1]  # el de mas arriba
    else:
        exact = [i for i in same if new_names[i] == name] or same
        index = exact[min(old_names[:int(mark)].count(name), len(exact) - 1)]
    return "%s%s%d" % (new_names[index], TRACK_KEY_SEP, index)


def remap_keys(stack):
    """Clave de track antes de crear los nuevos -> clave despues."""
    keys = {}
    for position, (name, old_index) in enumerate(stack):
        old = (new_track_key(name) if old_index is None
               else "%s%s%d" % (name, TRACK_KEY_SEP, old_index))
        keys[old] = "%s%s%d" % (name, TRACK_KEY_SEP, position)
    return keys
