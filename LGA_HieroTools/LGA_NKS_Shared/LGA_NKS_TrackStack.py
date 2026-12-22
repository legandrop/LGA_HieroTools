"""
____________________________________________________________________

  LGA_NKS_TrackStack v1.00 | Lega

  Inserta tracks de video en el medio del stack sin despegar los efectos.

  Hiero no tiene insertTrack(): addTrack() siempre agrega arriba de todo,
  asi que para meter un track en el medio hay que sacar los de arriba y
  volver a ponerlos. Ese ida y vuelta ROMPE los links: un soft effect
  pegado a su clip (Apply AMF, un Grade) queda suelto, y dos clips
  linkeados quedan sueltos entre si. No da error ni aviso.

  insert_video_tracks() mueve lo minimo y restaura los links. Medido con
  +Building_Blocks/explore_insert_plate_tracks.py: el contenido queda
  identico y un solo undo lo revierte.

  v1.00: Version inicial.
____________________________________________________________________
"""

import hiero.core


def _is_clip(item):
    return isinstance(item, hiero.core.TrackItem)


def _linked_clips(item):
    return [other for other in (item.linkedItems() or []) if _is_clip(other)]


def insert_video_tracks(seq, stack, log=None):
    """
    Deja los tracks de video de seq en el orden de `stack`.

    stack: lista de abajo hacia arriba (el orden de seq.videoTracks()). Cada
    elemento es el indice de un track existente o un VideoTrack nuevo. Los
    existentes tienen que estar todos y en su orden actual.

    El caller abre el bloque de undo. Retorna la cantidad de tracks nuevos.
    """
    log = log or (lambda *a, **k: None)
    existing = list(seq.videoTracks())
    if [s for s in stack if isinstance(s, int)] != list(range(len(existing))):
        raise ValueError("El stack no respeta los tracks existentes: %s" % (stack,))
    new_count = len(stack) - len(existing)
    if not new_count:
        return 0

    # Los que estan por debajo del primer track nuevo no se tocan.
    first = next(i for i, s in enumerate(stack) if not isinstance(s, int))
    moving = existing[first:]

    clip_links, effects = [], []
    for track in moving:
        for item in track.items():
            clip_links += [(item, other) for other in _linked_clips(item)]
        for sub_index, group in enumerate(track.subTrackItems() or []):
            effects += [(track, sub_index, effect) for effect in group
                        if _linked_clips(effect)]

    for track in moving:
        seq.removeTrack(track)
    for entry in stack[first:]:
        seq.addTrack(existing[entry] if isinstance(entry, int) else entry)

    # link() no acepta efectos. Hiero los linkea solo cuando se agregan con los
    # mismos tiempos que su clip, asi que se saca y se repone el MISMO efecto.
    # Sin eDontCollapseSubTracks la fila que queda vacia desaparece, las de
    # arriba bajan una, y al reponer se pisa (y se borra) lo que habia ahi.
    keep_rows = hiero.core.VideoTrack.RemoveItemOptions.eDontCollapseSubTracks
    for track, sub_index, effect in effects:
        track.removeSubTrackItem(effect, keep_rows)
        track.addSubTrackItem(effect, sub_index)
        if not _linked_clips(effect):
            log("insert_video_tracks: '%s' en '%s' quedo sin link"
                % (effect.name(), track.name()), level="warning")
    for item, other in clip_links:
        if not any(linked == other for linked in _linked_clips(item)):
            item.link(other)

    log("insert_video_tracks: %d nuevo(s), %d movido(s), %d efecto(s) y %d link(s) repuestos"
        % (new_count, len(moving), len(effects), len(clip_links)))
    return new_count
