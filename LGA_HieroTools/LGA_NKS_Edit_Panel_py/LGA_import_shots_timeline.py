"""
____________________________________________________________________

  LGA_import_shots_timeline v1.04 | Lega

  Helpers de timeline para la importacion real de LGA_import_shots.

  v1.04: ensure_sequence_open(). place_clip_in_timeline arma el item con su
         largo final antes de agregarlo: agregaba el clip entero y se comia el
         comienzo del shot siguiente.
  v1.03: push_clips_right no mueve los soft effects linkeados (se mueven
         solos con su clip; moverlos otra vez tiraba "Selected time is
         wrong") y estira, en vez de correr, un efecto suelto que cruza el
         punto de insercion. Medido en NKS 17 con explore_push_effects.py.
  v1.02: push_clips_right acepta keep_names: los clips de esos shots que
         cruzan from_frame no se mueven. place_clip_in_timeline acepta
         source_in para saltear el slate de cabeza de un render.

  v1.01: place_clip_in_timeline acepta track_ref con clave unica
         "track_name||bt_index" para resolver la instancia exacta del track
         cuando existen duplicados por nombre; fallback legacy por nombre.

____________________________________________________________________
"""

from __future__ import annotations

try:
    import hiero.core
    import hiero.ui
    _HIERO_AVAILABLE = True
except ImportError:
    _HIERO_AVAILABLE = False


# ── constantes ────────────────────────────────────────────────────────────────

_BURNIN_TRACK_NAMES = {"burnin", "burn in", "burn_in"}
_TRACK_KEY_SEP = "||"


# ── logging inyectable ────────────────────────────────────────────────────────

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


# ── helpers privados ──────────────────────────────────────────────────────────

def _is_burnin_track(track_name: str) -> bool:
    return track_name.lower().strip() in _BURNIN_TRACK_NAMES


def _parse_track_ref(track_ref):
    """
    track_ref puede ser:
      - "TrackName||<bt_index>"  (preferido, único por instancia de track)
      - "TrackName"              (legado)
    Retorna (track_name, bt_index|None).
    """
    text = str(track_ref or "")
    if _TRACK_KEY_SEP in text:
        name, idx_txt = text.rsplit(_TRACK_KEY_SEP, 1)
        try:
            return name, int(idx_txt)
        except Exception:
            return name, None
    return text, None


def _find_video_track(seq, track_ref):
    """
    Resuelve el track de video destino.

    Si track_ref incluye bt_index ("name||idx"), intenta resolver exactamente
    esa instancia de track. Si no puede, cae al lookup legacy por nombre.
    """
    track_name, bt_index = _parse_track_ref(track_ref)
    if bt_index is not None:
        try:
            tracks_bt = list(seq.videoTracks())  # índice 0 = fondo (bt-order)
            if 0 <= bt_index < len(tracks_bt):
                exact_track = tracks_bt[bt_index]
                if exact_track.name() == track_name:
                    return exact_track
                _log(
                    "_find_video_track: bt_index=%d existe pero nombre difiere ('%s' != '%s')"
                    % (bt_index, exact_track.name(), track_name),
                    level="warning",
                )
        except Exception as exc:
            _log("_find_video_track: error resolviendo bt_index → %s" % exc, level="warning")

    # Fallback legacy: track más alto (top del stack) por nombre.
    # Hiero devuelve videoTracks() de abajo hacia arriba; reversed() da top-to-bottom.
    for track in reversed(list(seq.videoTracks())):
        if track.name() == track_name:
            return track
    return None


# ── funciones públicas ────────────────────────────────────────────────────────

def push_clips_right(seq, from_frame: int, amount: int, keep_names=None):
    """
    Empuja hacia la derecha todos los clips y soft effects que tienen contenido
    en from_frame o en cualquier frame posterior. Excluye tracks BurnIn.

    Criterio de seleccion: tl_out >= from_frame
    Captura clips que EMPIEZAN en from_frame o despues (tl_in >= from_frame)
    Y clips que CRUZAN from_frame (tl_in < from_frame, tl_out >= from_frame),
    que son los del shot siguiente con inicio desalineado entre tracks.

    keep_names (set de nombres en minuscula): un clip que CRUZA from_frame y
    se llama como uno de esos shots NO se mueve. Import Shot pasa los shots
    que van antes del nuevo: un comp del shot anterior que desborda un frame
    (el slate del frame 1000) cruzaba el punto de insercion, se movia junto
    con el shot siguiente y arrastraba el effective_insert_frame hasta el
    inicio del shot anterior, asi que el nuevo shot caia encima de el.

    Patron basado en LGA_H-SelectFromPlayhead.py:
    - Recolecta TrackItems via track.items() y EffectTrackItems via subTrackItems().
    - Selecciona los TrackItems en el Timeline Editor para visibilidad de debug.
    - Ordena todos de derecha a izquierda para evitar colisiones al expandir.
    - Mueve: setTimelineOut(out + amount) primero, luego setTimelineIn(in + amount).

    Retorna (moved_count, effective_insert_frame) donde:
      moved_count           — numero de TrackItems movidos (no cuenta soft effects)
      effective_insert_frame — min(tl_in de los TrackItems seleccionados) ANTES
                               de moverlos. Es el frame real donde debe empezar
                               el nuevo shot para quedar adyacente al siguiente.
                               Si no hay clips que mover, retorna from_frame.
    """
    if not _HIERO_AVAILABLE or amount <= 0:
        _log("push_clips_right: amount=%d <= 0, saltando." % amount, level="warning")
        return 0, from_frame

    _log("push_clips_right: buscando clips con tl_out >= %d para mover %d frames"
         % (from_frame, amount))
    keep_names = {str(n).lower() for n in (keep_names or ())}

    items_to_move   = []   # TrackItems (clips normales)
    effects_to_move = []   # EffectTrackItems (soft effects) en tracks no-BurnIn

    for track in seq.videoTracks():
        track_name = track.name()
        if _is_burnin_track(track_name):
            _log("push_clips_right: track '%s' es BurnIn, saltado" % track_name)
            continue

        track_total = 0
        track_selected = 0

        # ── TrackItems (clips normales) ───────────────────────────────────────
        for item in track.items():
            try:
                if isinstance(item, hiero.core.EffectTrackItem):
                    continue
                track_total += 1
                tl_in  = int(item.timelineIn())
                tl_out = int(item.timelineOut())

                if (tl_in < from_frame <= tl_out
                        and str(item.name()).lower() in keep_names):
                    _log("  track='%s' clip='%s' tl=%d-%d → omitido"
                         " (shot anterior que cruza from_frame=%d)"
                         % (track_name, item.name(), tl_in, tl_out, from_frame),
                         level="warning")
                elif tl_out >= from_frame:
                    items_to_move.append(item)
                    track_selected += 1
                    _log("  track='%s' clip='%s' tl=%d-%d → INCLUIDO"
                         " (tl_out=%d >= from_frame=%d)"
                         % (track_name, item.name(), tl_in, tl_out,
                            tl_out, from_frame))
                else:
                    _log("  track='%s' clip='%s' tl=%d-%d → omitido"
                         " (tl_out=%d < from_frame=%d)"
                         % (track_name, item.name(), tl_in, tl_out,
                            tl_out, from_frame))
            except Exception as exc:
                _log("push_clips_right: error leyendo item en track '%s' → %s"
                     % (track_name, exc), level="warning")

        # ── EffectTrackItems (soft effects) via subTrackItems ─────────────────
        try:
            for group in (track.subTrackItems() or []):
                for effect in group:
                    if not isinstance(effect, hiero.core.EffectTrackItem):
                        continue
                    try:
                        tl_out = int(effect.timelineOut())
                        linked = _linked_item_names(effect)
                        if linked:
                            # Medido en NKS 17 (+Building_Blocks/explore_push_effects.py):
                            # un efecto linkeado se mueve SOLO con su clip, y moverlo
                            # otra vez falla con "Selected time is wrong...".
                            _log("  track='%s' efecto='%s' linkeado a %s → omitido"
                                 " (se mueve con su clip)"
                                 % (track_name, effect.name(), linked))
                        elif tl_out >= from_frame:
                            effects_to_move.append(effect)
                            effect_name = (effect.name()
                                           if hasattr(effect, "name") else "<efecto>")
                            _log("  track='%s' efecto='%s' tl_out=%d → INCLUIDO"
                                 " (soft effect)"
                                 % (track_name, effect_name, tl_out))
                    except Exception as exc:
                        _log("push_clips_right: error leyendo efecto en track '%s' → %s"
                             % (track_name, exc), level="warning")
        except Exception as exc:
            _log("push_clips_right: error iterando subTrackItems de '%s' → %s"
                 % (track_name, exc), level="warning")

        _log("push_clips_right: track='%s' → %d/%d clips seleccionados"
             % (track_name, track_selected, track_total))

    _log("push_clips_right: total %d clips y %d soft effects para mover %d frames"
         % (len(items_to_move), len(effects_to_move), amount))

    if not items_to_move and not effects_to_move:
        _log("push_clips_right: sin items que mover, effective_insert_frame=%d"
             % from_frame, level="warning")
        return 0, from_frame

    # Calcular el effective_insert_frame ANTES de mover:
    # es el tl_in mas pequenio de los TrackItems seleccionados.
    # El nuevo shot debe empezar aqui para quedar pegado al shot siguiente.
    if items_to_move:
        effective_insert_frame = min(int(item.timelineIn()) for item in items_to_move)
    else:
        effective_insert_frame = from_frame
    _log("push_clips_right: effective_insert_frame=%d (min tl_in de %d clips)"
         % (effective_insert_frame, len(items_to_move)))

    # Seleccionar TrackItems en el editor para visibilidad de debug
    # (setSelection solo acepta TrackItems, no EffectTrackItems)
    try:
        te = hiero.ui.getTimelineEditor(seq)
        if te is not None:
            te.setSelection(items_to_move)
            _log("push_clips_right: seleccion aplicada en Timeline Editor")
    except Exception as exc:
        _log("push_clips_right: no se pudo seleccionar en editor → %s" % exc,
             level="warning")

    # Combinar y ordenar de derecha a izquierda para evitar colisiones al expandir
    all_to_move = items_to_move + effects_to_move
    all_to_move.sort(key=lambda x: x.timelineIn(), reverse=True)

    moved = 0
    effects_moved = 0
    for item in all_to_move:
        try:
            is_effect = isinstance(item, hiero.core.EffectTrackItem)
            old_in  = int(item.timelineIn())
            old_out = int(item.timelineOut())
            new_out = old_out + amount
            # Un efecto suelto que CRUZA from_frame se estira y no se corre:
            # corrido dejaba de cubrir el tramo anterior al punto de insercion
            # (medido: 10-150 pasaba a 40-180). Estirado sigue cubriendo todo
            # lo que cubria, mas el shot nuevo. Va ultimo en el orden (tl_in
            # menor), asi que lo que tenia despues ya se corrio.
            stretch = is_effect and old_in < from_frame
            new_in  = old_in if stretch else old_in + amount
            # Mover out primero para que el clip no colapse antes de ajustar in
            item.setTimelineOut(new_out)
            if not stretch:
                item.setTimelineIn(new_in)
            try:
                item_name = item.name()
            except Exception:
                item_name = "<item>"
            _log("  %s: '%s' tl %d-%d -> %d-%d"
                 % ("estirado" if stretch else "movido",
                    item_name, old_in, old_out, new_in, new_out))
            if is_effect:
                effects_moved += 1
            else:
                moved += 1
        except Exception as exc:
            try:
                item_name = item.name()
            except Exception:
                item_name = "<item>"
            _log("push_clips_right: error moviendo '%s' → %s" % (item_name, exc),
                 level="warning")

    _log("push_clips_right: resultado: %d clips + %d/%d soft effects movidos %d frames"
         " | effective_insert_frame=%d"
         % (moved, effects_moved, len(effects_to_move), amount, effective_insert_frame))
    return moved, effective_insert_frame


def _linked_item_names(effect):
    """Nombres de los clips a los que esta linkeado el efecto ([] si es suelto)."""
    try:
        return [str(li.name()) for li in (effect.linkedItems() or [])]
    except Exception:
        return []


def place_clip_in_timeline(seq, clip, track_ref: str,
                            tl_in: int, frame_count: int,
                            shot_name: str, source_in: int = 0):
    """
    Coloca clip en el track indicado dentro de seq.

    Retorna (track_item, error_str). error_str es None si OK.

    Politicas:
    - El track debe existir; si no existe, retorna error (no crea tracks).
    - Source in/out: source_in .. source_in+frame_count-1 (el primer frame
      EXR mapea a source 0). source_in > 0 saltea frames de cabeza: es el
      slate del frame 1000 de un render, que no tiene que verse.
    - setVersionLinkedToBin(True) se llama al final, cuando el item ya esta insertado.
    """
    target_track = _find_video_track(seq, track_ref)
    if target_track is None:
        msg = "Track no encontrado: '%s'" % track_ref
        _log("place_clip_in_timeline: %s" % msg, level="error")
        return None, msg

    target_track_name = target_track.name()
    tl_out = tl_in + frame_count - 1
    try:
        # Se arma con su largo final ANTES de agregarlo: addTrackItem(clip, tl_in)
        # agrega el clip entero y recorta (o borra) lo que pisa, asi que un clip
        # que va recortado se comia el comienzo del shot siguiente.
        source_in = max(0, int(source_in or 0))
        track_item = target_track.createTrackItem(shot_name)
        track_item.setSource(clip)
        track_item.setTimes(tl_in, tl_out, source_in, source_in + frame_count - 1)
        track_item = target_track.addTrackItem(track_item)
        track_item.setVersionLinkedToBin(True)
        _log("place_clip_in_timeline: '%s' → track='%s' (ref='%s') tl=%d-%d (%df)"
             " src=%d-%d"
             % (shot_name, target_track_name, track_ref, tl_in, tl_out, frame_count,
                source_in, source_in + frame_count - 1))
        return track_item, None
    except Exception as exc:
        _log("place_clip_in_timeline: excepcion → %s" % exc, level="error")
        return None, str(exc)


def _get_last_timeline_out(seq) -> int | None:
    """
    Retorna el mayor timelineOut de todos los clips reales del timeline
    (excluye EffectTrackItem y tracks BurnIn).

    Identica a get_last_visible_clip() en LGA_NKS_BurnIn_Extend_To_LastVisible.py.
    """
    last_out = None
    for track in seq.videoTracks():
        for item in track.items():
            if isinstance(item, hiero.core.EffectTrackItem):
                continue
            try:
                tl_out = int(item.timelineOut())
                if last_out is None or tl_out > last_out:
                    last_out = tl_out
            except Exception:
                pass
    return last_out


def stretch_burnin(seq):
    """
    Extiende todos los soft effects del track BurnIn hasta el timelineOut
    del ultimo clip real del timeline (el maximo entre todos los tracks).

    Patron identico a LGA_NKS_BurnIn_Extend_To_LastVisible.py:
    - Localiza el track cuyo nombre normalizado es 'burnin'.
    - Recolecta EffectTrackItems via track.subTrackItems() (no track.items()).
    - Calcula target_out = max(timelineOut) de todos los clips reales del timeline.
    - Llama effect.setTimelineOut(target_out) en cada efecto que no llegue ahi.

    No recibe new_end_frame; lo calcula internamente para garantizar que
    el BurnIn cubre exactamente hasta el ultimo frame del timeline.

    Retorna el numero de efectos ajustados (0 si no habia nada que ajustar).
    """
    if not _HIERO_AVAILABLE:
        _log("stretch_burnin: Hiero no disponible", level="warning")
        return 0

    # Encontrar el track BurnIn
    burnin_track = None
    for track in seq.videoTracks():
        if _is_burnin_track(track.name()):
            burnin_track = track
            break

    if burnin_track is None:
        _log("stretch_burnin: no se encontro track BurnIn en la secuencia")
        return 0

    # Recolectar los EffectTrackItems via subTrackItems (identico al Building Block)
    effects = []
    try:
        for group in (burnin_track.subTrackItems() or []):
            if not group:
                continue
            for item in group:
                if isinstance(item, hiero.core.EffectTrackItem):
                    effects.append(item)
    except Exception as exc:
        _log("stretch_burnin: error leyendo subTrackItems → %s" % exc,
             level="warning")
        return 0

    if not effects:
        _log("stretch_burnin: el track BurnIn no tiene soft effects")
        return 0

    # Calcular el frame objetivo: maximo timelineOut del timeline
    target_out = _get_last_timeline_out(seq)
    if target_out is None:
        _log("stretch_burnin: no se encontro ningun clip real en el timeline",
             level="warning")
        return 0

    _log("stretch_burnin: target_out=%d (%d efectos a revisar)"
         % (target_out, len(effects)))

    adjusted = 0
    for effect in effects:
        try:
            effect_name = effect.name() if hasattr(effect, "name") else "<efecto>"
            old_out = int(effect.timelineOut())
            if old_out == target_out:
                _log("stretch_burnin: '%s' ya en frame %d, sin cambio"
                     % (effect_name, target_out))
                continue
            effect.setTimelineOut(target_out)
            _log("stretch_burnin: '%s' %d → %d"
                 % (effect_name, old_out, target_out))
            adjusted += 1
        except Exception as exc:
            _log("stretch_burnin: error ajustando efecto → %s" % exc,
                 level="warning")

    _log("stretch_burnin: %d/%d efectos ajustados hasta frame %d"
         % (adjusted, len(effects), target_out))
    return adjusted


# ── vista de timeline post-import ─────────────────────────────────────────────

def _has_timeline_tab(seq) -> bool:
    """True si hay una pestaña de timeline con el nombre de la secuencia."""
    from LGA_NKS_Shared.LGA_QtAdapter_HieroTools import QtWidgets
    return any(
        "TimelineEditor" in w.metaObject().className() and w.windowTitle() == seq.name()
        for w in QtWidgets.QApplication.allWidgets()
    )


def ensure_sequence_open(seq) -> bool:
    """
    Deja seq abierta y activa en el timeline. False si su proyecto se cerro.

    setInTime() / setOutTime() sobre una secuencia que no esta abierta tira
    abajo NKS 16.0v4 con un access violation que Python no puede atajar. La
    ventana de Import no es modal: alcanza con cambiar de secuencia, o cerrar
    la pestaña del timeline, antes de apretar Import.

    activeSequence() y seq.project() no alcanzan para saberlo: siguen devolviendo
    los objetos viejos despues de cerrar la pestaña o el proyecto. Y no se puede
    llamar siempre a openInTimeline(): abre otra pestaña y otro visor aunque la
    secuencia ya este abierta. Medido con explore_inout_seq_cerrada.py.
    """
    if not _HIERO_AVAILABLE:
        return False
    try:
        if seq.project() not in hiero.core.projects():
            _log("ensure_sequence_open: el proyecto de la secuencia se cerro",
                 level="warning")
            return False
        if hiero.ui.activeSequence() != seq or not _has_timeline_tab(seq):
            _log("ensure_sequence_open: reabriendo '%s'" % seq.name())
            hiero.ui.openInTimeline(seq.binItem())
        return True
    except Exception as exc:
        _log("ensure_sequence_open: %s" % exc, level="warning")
        return False


def _zoom_and_restore(seq, tc_in: int, tc_out: int):
    """
    Dispara la acción 'Zoom to Fit' (que encaja el rango In/Out actual del
    timeline en la ventana) y luego restaura el In/Out exacto del shot.

    Llamada desde un QTimer.singleShot para que la ventana del timeline ya
    sea la activa cuando se dispare el comando de zoom.
    """
    try:
        action = hiero.ui.findMenuAction("Zoom to Fit")
        if action:
            action.trigger()
            _log("_zoom_and_restore: Zoom to Fit ejecutado")
        else:
            _log("_zoom_and_restore: accion 'Zoom to Fit' no encontrada",
                 level="warning")
        # Restaurar el In/Out exacto del shot (el padding era solo para el zoom)
        seq.setInTime(tc_in)
        seq.setOutTime(tc_out)
        _log("_zoom_and_restore: in/out restaurados → %d-%d" % (tc_in, tc_out))
    except Exception as exc:
        _log("_zoom_and_restore: %s" % exc, level="warning")


def set_viewer_to_shot(seq, tc_in: int, tc_out: int):
    """
    Ajusta la vista del timeline al shot recien importado (operaciones de UI pura):

      1. Deselecciona todos los clips del timeline.
      2. Mueve el playhead a tc_in.
      3. Activa la ventana del timeline y programa un 'Zoom to Fit' con padding
         lateral (shot_dur // 2 en cada lado) para que los shots vecinos sean
         visibles, luego restaura el In/Out exacto del shot.

    El In/Out del timeline ya fue establecido dentro del bloque beginUndo del
    import (PASO 4), por lo que undo revierte ese cambio automaticamente.

    Esta funcion solo hace operaciones de vista. No deben estar en el bloque de undo.

    Patron basado en LGA_NKS_PrevNext_Rev.py:
    - timeline_editor.selectNone() → deseleccionar clips
    - move_playhead_to_position    → viewer.setTime
    - ajustar_vista_al_clip        → window.activateWindow + QTimer + Zoom to Fit
    """
    if not _HIERO_AVAILABLE:
        return

    te = hiero.ui.getTimelineEditor(seq)

    # 1. Deseleccionar todos los clips
    try:
        if te is not None:
            te.selectNone()
            _log("set_viewer_to_shot: selectNone ejecutado")
    except Exception as exc:
        _log("set_viewer_to_shot: selectNone → %s" % exc, level="warning")

    # 2. Playhead al TC IN
    try:
        viewer = hiero.ui.currentViewer()
        if viewer:
            viewer.setTime(tc_in)
            _log("set_viewer_to_shot: playhead → %d" % tc_in)
    except Exception as exc:
        _log("set_viewer_to_shot: playhead → %s" % exc, level="warning")

    # 3. Zoom con contexto lateral
    # Ampliamos el In/Out con padding para que "Zoom to Fit" muestre vecinos;
    # _zoom_and_restore restaura los valores exactos tras el zoom.
    try:
        shot_dur = max(tc_out - tc_in + 1, 1)
        pad = shot_dur // 2  # 50 % del shot en cada lado → shot ocupa ~50 % de la vista

        if te is not None:
            window = te.window()
            window.activateWindow()
            window.setFocus()

        # Poner rango ampliado antes de disparar el zoom
        seq.setInTime(max(0, tc_in - pad))
        seq.setOutTime(tc_out + pad)

        try:
            from LGA_NKS_Shared.LGA_QtAdapter_HieroTools import QtCore as _QtCore
            _QtCore.QTimer.singleShot(
                50,
                lambda: _zoom_and_restore(seq, tc_in, tc_out)
            )
            _log("set_viewer_to_shot: zoom programado con pad=%d (shot_dur=%d)"
                 % (pad, shot_dur))
        except Exception as qt_exc:
            _log("set_viewer_to_shot: Qt no disponible, zoom omitido → %s"
                 % qt_exc, level="warning")
    except Exception as exc:
        _log("set_viewer_to_shot: zoom → %s" % exc, level="warning")
