"""
____________________________________________________________________

  LGA_import_shots_preview v1.04 | Lega

  Logica de datos para la pagina Import Preview de LGA_import_shots.

  v1.04: Varios clips por track y shot (before_clips / after_clips) y tracks
         que el import va a crear (is_new), en el lugar donde van a quedar.
  v1.03: classify_track_type reconoce tracks _cg_ como tipo "cg" (contexto
         client, familia 3D de vendors). El token de track sale de
         LGA_NKS_TaskScope.exr_track_for_task(CG_TASK_NAME) en vez de
         hardcodear "_cg_": la clasificacion sigue siendo por NOMBRE DE
         TRACK, nunca por filename (una entrega CG no lleva el token "cg"
         en el nombre de archivo, lleva el stream). No hay track "_cg_" en
         contexto studio, asi que esto no cambia nada ahi.
  v1.02: classify_track_type reconoce tracks _dmp_ como tipo "dmp".
  v1.01: Soporte de track keys unicas (name||bt_index) para distinguir tracks
         duplicados por nombre en preview/import. Expone track_key y
         track_label (con sufijo "(2)" cuando aplica), manteniendo
         compatibilidad con mapeo legado por nombre.

____________________________________________________________________
"""

from __future__ import annotations

import re

try:
    import hiero.core
    _HIERO_AVAILABLE = True
except ImportError:
    _HIERO_AVAILABLE = False

try:
    from LGA_NKS_TaskScope import CG_TASK_NAME, exr_track_for_task
except ImportError:
    from LGA_NKS_Shared.LGA_NKS_TaskScope import CG_TASK_NAME, exr_track_for_task

try:
    from LGA_NKS_Edit_Panel_py import LGA_import_shots_tracks as tracks_mod
except ImportError:
    import LGA_import_shots_tracks as tracks_mod

# Token de track de CG ("_cg_"), resuelto desde TaskScope: CG existe solo en
# contexto client. No hay track asi en studio, por eso clasificarlo aca no
# cambia nada del comportamiento de ese contexto.
_CG_EXR_TRACK = exr_track_for_task(CG_TASK_NAME)


# ── logging inyectable ────────────────────────────────────────────────────────

# Se reemplaza desde el módulo principal con set_debug_print()
_debug_print = None


def set_debug_print(fn):
    """Inyecta la función debug_print del módulo principal."""
    global _debug_print
    _debug_print = fn


def _log(*args, level="info"):
    if _debug_print is not None:
        try:
            _debug_print(*args, level=level)
        except Exception:
            pass


# ── utilidad de color ─────────────────────────────────────────────────────────

def mix_colors(hex_color: str, base: str = "#1e1e1e", factor: float = 1.0) -> str:
    """
    Mezcla hex_color con base a la intensidad indicada por factor.

    factor=1.0  → hex_color puro
    factor=0.0  → base puro
    factor=0.35 → 35% hex_color + 65% base  (útil para fondos de chips)

    Retorna string hex "#rrggbb".
    """
    def _parse(h):
        h = h.lstrip("#")
        return int(h[0:2], 16), int(h[2:4], 16), int(h[4:6], 16)

    r1, g1, b1 = _parse(hex_color)
    r2, g2, b2 = _parse(base)
    t = max(0.0, min(1.0, factor))
    r = int(r1 * t + r2 * (1 - t))
    g = int(g1 * t + g2 * (1 - t))
    b = int(b1 * t + b2 * (1 - t))
    return "#%02x%02x%02x" % (r, g, b)


# ── clasificación de track ────────────────────────────────────────────────────

def classify_track_type(track_name: str) -> str:
    """
    Clasifica el tipo de track por su nombre.

    Retorna: "plate" | "editref" | "comp" | "roto" | "cleanup" | "dmp" | "cg" | "other"
    """
    lower = str(track_name).strip().lower()
    if lower.endswith("plate"):
        return "plate"
    if "editref" in lower:
        return "editref"
    if lower == "_comp_" or lower.startswith("_comp_"):
        return "comp"
    if lower == "_roto_" or lower.startswith("_roto_"):
        return "roto"
    if lower == "_cleanup_" or lower.startswith("_cleanup_"):
        return "cleanup"
    if lower == "_dmp_" or lower.startswith("_dmp_"):
        return "dmp"
    if lower == _CG_EXR_TRACK or lower.startswith(_CG_EXR_TRACK):
        return CG_TASK_NAME
    return "other"


_TRACK_KEY_SEP = "||"


def _make_track_key(track_name: str, bt_index: int) -> str:
    return "%s%s%d" % (str(track_name), _TRACK_KEY_SEP, int(bt_index))


def _parse_track_key(track_ref):
    text = str(track_ref or "")
    if _TRACK_KEY_SEP in text:
        name, idx_txt = text.rsplit(_TRACK_KEY_SEP, 1)
        try:
            return name, int(idx_txt)
        except Exception:
            return name, None
    return text, None


# ── helpers de búsqueda en track ─────────────────────────────────────────────

def _clip_display_name(item) -> str:
    """
    Devuelve el nombre de display de un TrackItem de Hiero a partir del
    nombre del archivo fuente, eliminando el número de frame y la extensión.

    Ejemplos:
      "TEST_013_010_aPlate_v01_%04d.exr"  → "TEST_013_010_aPlate_v01"
      "TEST_013_010_aPlate_v01_1001.exr"  → "TEST_013_010_aPlate_v01"
      "TEST_013_020_EditRef.mov"           → "TEST_013_020_EditRef"

    Esto es más informativo que item.name() que devuelve solo el shot/basename.
    Si la extracción falla, se usa item.name() como fallback.
    """
    try:
        fileinfos = item.source().mediaSource().fileinfos()
        if fileinfos:
            import os as _os
            basename = _os.path.basename(fileinfos[0].filename())
            # Paso 1: quitar patrones tipo _%04d.exr  (EXR sequences con printf format)
            name = re.sub(r'[_.]%\d*[dD]\.[^.]+$', '', basename)
            # Paso 2: quitar patrones tipo _1001.exr  (frame number explícito, ≥4 dígitos)
            name = re.sub(r'[_.]\d{4,}\.[^.]+$', '', name)
            # Paso 3: quitar extensión restante  (.mov, .mxf, .mp4, etc.)
            name = re.sub(r'\.[^.]+$', '', name)
            if name:
                _log("_clip_display_name: '%s' → '%s'" % (basename, name))
                return name
    except Exception as exc:
        _log("_clip_display_name: error extrayendo nombre de archivo → %s" % exc)
    # Fallback
    fallback = item.name()
    _log("_clip_display_name: usando fallback item.name() = '%s'" % fallback)
    return fallback


def _find_adjacent_clips(track, prev_shot_name, next_shot_name):
    """
    Dado un track de Hiero y los nombres exactos del shot anterior y siguiente,
    devuelve los clips de cada uno (un track puede tener varios plates cortos
    del mismo shot).

    Busca por item.name() — el shot name del TrackItem — en lugar de por posición
    de frames. Esto evita que clips lejanos de otros shots sean clasificados
    incorrectamente como vecinos cuando el track tiene un gap en ese slot.

    Retorna:
        (before, after)  — listas de dicts con keys: name, tl_in, tl_out, duration
    """
    before, after = [], []

    for item in track.items():
        if not _HIERO_AVAILABLE:
            break
        try:
            if isinstance(item, hiero.core.EffectTrackItem):
                continue
            shot_name = item.name()
            tl_in     = int(item.timelineIn())
            tl_out    = int(item.timelineOut())
            disp_name = _clip_display_name(item)
        except Exception as exc:
            _log("_find_adjacent_clips: excepción leyendo item → %s" % exc)
            continue

        _log(
            "_find_adjacent_clips: examinando clip '%s' (shot='%s') TL %d-%d"
            % (disp_name, shot_name, tl_in, tl_out)
        )

        clip = {"name": disp_name, "tl_in": tl_in, "tl_out": tl_out,
                "duration": tl_out - tl_in + 1}
        if prev_shot_name and shot_name == prev_shot_name:
            before.append(clip)
        elif next_shot_name and shot_name == next_shot_name:
            after.append(clip)

    _log("_find_adjacent_clips: → before=%s | after=%s" % (
        [(c["name"], c["duration"]) for c in before],
        [(c["name"], c["duration"]) for c in after]))
    return before, after


# ── función principal ─────────────────────────────────────────────────────────

def build_import_preview_data(
    seq,
    shot_name: str,
    insert_frame: int,
    prev_shot_name,
    next_shot_name,
    items_by_track: dict[str, list[dict]],
    unassigned_items: list[dict],
    new_track_names=(),
) -> dict:
    """
    Construye la estructura de datos para el preview de importación.

    Args:
        seq:              hiero.core.Sequence activa
        shot_name:        nombre del shot que se importa
        insert_frame:     frame de inserción calculado por _find_insert_frame()
        prev_shot_name:   nombre exacto del shot anterior en el timeline (o None)
        next_shot_name:   nombre exacto del shot siguiente en el timeline (o None)
        items_by_track:   dict track_key → [item_dict] de los ítems chequeados.
                          track_key puede ser:
                            - "TrackName||<bt_index>" (preferido, único)
                            - "TrackName" (legado)
        unassigned_items: ítems chequeados sin track asignado, cada uno con
                          un campo extra "_color" con su color de barra
        new_track_names:  tracks que el import va a crear; se intercalan en el
                          lugar donde van a quedar (is_new=True)

    Retorna:
        {
          "tracks": [
            {
              "track_key": str,
              "track_name": str,
              "track_label": str,
              "track_type": "plate"|"editref"|"comp"|"roto"|"cleanup"|"dmp"|"cg"|"other",
              "is_new": bool,
              "before_clips": [{"name": str, "tl_in": int, "tl_out": int, "duration": int}],
              "new_items":   [item_dict],
              "after_clips":  [{"name": str, "tl_in": int, "tl_out": int, "duration": int}],
            },
            ...
          ],
          "unassigned": [item_dict],  # cada uno tiene "_color"
        }

    Reglas de inclusión de tracks:
    - Se incluyen TODOS los tracks del timeline sin excepción.
    - El orden es de arriba hacia abajo como se ve en el timeline (reversed de videoTracks()).
    - Los tracks asignados a ítems nuevos que no existen en el timeline
      se añaden al final de la lista.
    """
    tracks_result = []

    if not _HIERO_AVAILABLE or seq is None:
        _log("build_import_preview_data: Hiero no disponible o seq es None", level="warning")
        return {
            "tracks": tracks_result,
            "unassigned": list(unassigned_items),
        }

    try:
        # bt-order: índice 0 = fondo del timeline.
        tracks_bt = list(seq.videoTracks())
    except Exception as exc:
        _log("build_import_preview_data: error obteniendo videoTracks: %s" % exc, level="error")
        tracks_bt = []

    _log(
        "build_import_preview_data: seq='%s', insert_frame=%d, "
        "prev_shot='%s', next_shot='%s', "
        "tracks_en_timeline=%d, tracks_con_items=%d, unassigned=%d"
        % (seq.name(), insert_frame,
           prev_shot_name or "", next_shot_name or "",
           len(tracks_bt), len(items_by_track), len(unassigned_items))
    )

    total_by_name = {}
    for track in tracks_bt:
        tname = track.name()
        if tname.strip().lower() in {"burnin", "burn in", "burn_in"}:
            continue
        total_by_name[tname] = total_by_name.get(tname, 0) + 1

    seen_by_name = {}
    seen_track_keys = set()
    seen_track_names = set()
    # Compatibilidad: si llegan claves legadas por nombre y hay duplicados,
    # solo el primer track topmost consume esos ítems.
    assigned_legacy_names = set()

    stack = tracks_mod.merged_stack([t.name() for t in tracks_bt], new_track_names)
    for tname, bt_index in reversed(stack):  # top→bottom
        if bt_index is None:
            track_key = tracks_mod.new_track_key(tname)
            seen_track_keys.add(track_key)
            tracks_result.append({
                "track_key": track_key,
                "track_name": tname,
                "track_label": "%s (new)" % tname,
                "track_type": classify_track_type(tname),
                "is_new": True,
                "before_clips": [],
                "new_items": list(items_by_track.get(track_key, [])),
                "after_clips": [],
            })
            continue
        track = tracks_bt[bt_index]

        if tname.strip().lower() in {"burnin", "burn in", "burn_in"}:
            continue

        seen_track_names.add(tname)
        track_key = _make_track_key(tname, bt_index)
        seen_track_keys.add(track_key)

        seen_by_name[tname] = seen_by_name.get(tname, 0) + 1
        occ = seen_by_name[tname]
        track_label = tname if total_by_name.get(tname, 0) <= 1 else "%s (%d)" % (tname, occ)

        before, after = _find_adjacent_clips(track, prev_shot_name, next_shot_name)

        if track_key in items_by_track:
            new_items = items_by_track[track_key]
        elif tname in items_by_track and tname not in assigned_legacy_names:
            new_items = items_by_track[tname]
            assigned_legacy_names.add(tname)
        else:
            new_items = []

        _log(
            "  track='%s' | before=%d | new_items=%d | after=%d"
            % (track_label, len(before), len(new_items), len(after))
        )

        tracks_result.append({
            "track_key": track_key,
            "track_name": tname,
            "track_label": track_label,
            "track_type": classify_track_type(tname),
            "is_new": False,
            "before_clips": before,
            "new_items": list(new_items),
            "after_clips": after,
        })

    # Tracks asignados a ítems nuevos que NO existen en el timeline
    for track_ref, items in items_by_track.items():
        track_name, bt_index = _parse_track_key(track_ref)
        explicit_key = _make_track_key(track_name, bt_index) if bt_index is not None else None
        if track_ref in seen_track_keys:
            continue
        if explicit_key and explicit_key in seen_track_keys:
            continue
        if bt_index is None and track_name in seen_track_names:
            continue
        _log("  track='%s' no existe en timeline → se añade al final" % track_name)
        tracks_result.append({
            "track_key": explicit_key or track_name,
            "track_name": track_name,
            "track_label": track_name,
            "track_type": classify_track_type(track_name),
            "is_new": False,
            "before_clips": [],
            "new_items": list(items),
            "after_clips": [],
        })

    return {
        "tracks": tracks_result,
        "unassigned": list(unassigned_items),
    }
