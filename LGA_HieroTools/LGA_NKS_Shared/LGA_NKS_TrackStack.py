"""
____________________________________________________________________

  LGA_NKS_TrackStack v1.01 | Lega

  Inserta tracks de video en el medio del stack, y completa la copia de un
  timeline, sin despegar los efectos de sus clips.

  Hiero no tiene insertTrack(): addTrack() siempre agrega arriba de todo,
  asi que para meter un track en el medio hay que sacar los de arriba y
  volver a ponerlos. Ese ida y vuelta ROMPE los links: un soft effect
  pegado a su clip (Apply AMF, un Grade) queda suelto, y dos clips
  linkeados quedan sueltos entre si. No da error ni aviso.

  insert_video_tracks() mueve lo minimo y restaura los links. Medido con
  +Building_Blocks/explore_insert_plate_tracks.py en NKS 16 y 17: run() mide
  el problema y run_helper() el arreglo (contenido identico, un solo undo).

  v1.01: finish_sequence_copy() repone lo que Sequence.copy() pierde: el link
         de cada efecto con su clip y, en NKS 17, las anotaciones. Los tracks
         bloqueados se desbloquean mientras se repone y quedan como estaban:
         removeSubTrackItem() tira error sobre un track bloqueado, y eso
         cortaba insert_video_tracks() a la mitad.
  v1.00: Version inicial.
____________________________________________________________________
"""

import re
import uuid

import hiero.core


def _is_clip(item):
    return isinstance(item, hiero.core.TrackItem)


def _linked_clips(item):
    return [other for other in (item.linkedItems() or []) if _is_clip(other)]


def _reattach_effects(effects):
    """
    Vuelve a linkear cada efecto con su clip. effects: [(track, fila, efecto)].
    Retorna los que quedaron sueltos, como textos.

    link() no acepta efectos. Hiero los linkea solo cuando se agregan con los
    mismos tiempos que su clip, asi que se saca y se repone el MISMO efecto.
    Sin eDontCollapseSubTracks la fila que queda vacia desaparece, las de
    arriba bajan una, y al reponer se pisa (y se borra) lo que habia ahi.
    Sin eDontRemoveLinkedItems, sacar un efecto que siga linkeado se lleva
    tambien a su clip.
    """
    options = hiero.core.TrackBase.RemoveItemOptions
    keep = options.eDontRemoveLinkedItems | options.eDontCollapseSubTracks
    lost, locked = [], []
    try:
        for track, sub_index, effect in effects:
            if track.isLocked():  # removeSubTrackItem() tira error
                locked.append(track)
                track.setLocked(False)
            track.removeSubTrackItem(effect, keep)
            track.addSubTrackItem(effect, sub_index)
            if not _linked_clips(effect):
                lost.append("%s (%s)" % (effect.name(), track.name()))
    finally:
        for track in locked:
            track.setLocked(True)
    return lost


def _copy_annotations(original, copy):
    """
    NKS 17: las anotaciones son de la secuencia y Sequence.copy() no las trae.
    En NKS 16 viven en los tracks y se copian solas: ahi no hay annotations().

    El XML conserva trazos, textos, notas y rango. Los guid se renuevan para que
    la copia no comparta identidad con el original.
    """
    if not hasattr(original, "annotations"):
        return 0
    annotations = original.annotations()
    for annotation in annotations:
        xml = re.sub(r'guid="\{[^}]*\}"', lambda _m: 'guid="{%s}"' % uuid.uuid4(),
                     annotation.serialize())
        copy.addAnnotation().deserialize(xml)
    return len(annotations)


def finish_sequence_copy(original, copy, log=None):
    """
    Completa `copy`, recien salida de original.copy(), con lo que Hiero pierde.

    Tracks, clips, versiones, transiciones, retimes, tags, In/Out y links entre
    clips salen bien. Se pierden, sin aviso, el link de los efectos con su clip
    y las anotaciones en NKS 17. Medido en NKS 16 y 17 con
    +Building_Blocks/explore_duplicate_rename_timeline.py.

    Los efectos de la copia salen con otro numero (Frame_Only -> Frame_Only1) y
    asi quedan: setName() no hace efecto en los sueltos, y las tools que los
    buscan miran como empieza el nombre.

    Llamar antes de sumar la copia al bin. Retorna los efectos que no se
    pudieron volver a linkear, para warn_lost_links().
    """
    log = log or (lambda *a, **k: None)
    unlinked = []
    for source, target in zip(original.videoTracks(), copy.videoTracks()):
        rows = zip(source.subTrackItems() or [], target.subTrackItems() or [])
        for sub_index, (source_row, target_row) in enumerate(rows):
            unlinked += [(target, sub_index, new) for old, new in zip(source_row, target_row)
                         if _linked_clips(old) and not _linked_clips(new)]
    lost = _reattach_effects(unlinked)
    annotations = _copy_annotations(original, copy)
    log("finish_sequence_copy: %d link(s), %d anotacion(es); sin linkear: %s"
        % (len(unlinked), annotations, lost or "ninguno"))
    return lost


def insert_video_tracks(seq, stack, log=None):
    """
    Deja los tracks de video de seq en el orden de `stack`.

    stack: lista de abajo hacia arriba (el orden de seq.videoTracks()). Cada
    elemento es el indice de un track existente o un VideoTrack nuevo. Los
    existentes tienen que estar todos y en su orden actual.

    El caller abre el bloque de undo. Retorna los links que no se pudieron
    reponer, como textos para mostrarle al usuario (vacia si salio todo bien).
    """
    log = log or (lambda *a, **k: None)
    existing = list(seq.videoTracks())
    if [s for s in stack if isinstance(s, int)] != list(range(len(existing))):
        raise ValueError("El stack no respeta los tracks existentes: %s" % (stack,))
    new_count = len(stack) - len(existing)
    if not new_count:
        return []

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

    lost = _reattach_effects(effects)
    for item, other in clip_links:
        if any(linked == other for linked in _linked_clips(item)):
            continue
        try:
            item.link(other)
        except Exception as exc:
            log("insert_video_tracks: link de '%s' → %s" % (item.name(), exc),
                level="warning")
        if not any(linked == other for linked in _linked_clips(item)):
            lost.append("%s (%s)" % (item.name(), item.parentTrack().name()))

    log("insert_video_tracks: %d nuevo(s), %d movido(s), %d efecto(s) y %d link(s);"
        " sin reponer: %s"
        % (new_count, len(moving), len(effects), len(clip_links), lost or "ninguno"))
    return lost


def lost_links_text(lost):
    """Aviso para el usuario cuando insert_video_tracks() devuelve algo."""
    return ("These items are no longer linked to their clip:"
            "\n%s" % "\n".join(sorted(set(lost))))


def warn_lost_links(lost, title):
    """Muestra lost_links_text() si hay algo. Sale cuando termina el click, para
    no abrir un cartel modal con el undo del caller todavia abierto."""
    if not lost:
        return
    from LGA_NKS_Shared.LGA_NKS_MessageBox import show_warning
    from LGA_NKS_Shared.LGA_QtAdapter_HieroTools import QtCore
    QtCore.QTimer.singleShot(0, lambda: show_warning(None, title, lost_links_text(lost)))
