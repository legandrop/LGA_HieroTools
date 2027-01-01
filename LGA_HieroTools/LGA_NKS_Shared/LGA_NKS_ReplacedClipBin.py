"""
____________________________________________________________________

  LGA_NKS_ReplacedClipBin v1.00 | Lega

  Devuelve al bin del original el clip que crea TrackItem.replaceClips().
  Nuke lo deja en Conform/<nombre del clip>/, una carpeta por clip. Se mueve
  el BinItem y no esa carpeta, y se lo toma del timeline, no por nombre.

  Lo que ya estaba en Conform, o en cualquier otro bin, no se toca.

  v1.00: Version inicial.

  Usado por runtime activo:
  - LGA_NKS_Edit_Panel_py/LGA_NKS_ReplaceClip.py
  - LGA_NKS_Shared/LGA_NKS_SelfReplaceClip.py
____________________________________________________________________
"""

CONFORM = "Conform"


def original_bin(track_item):
    """El bin del clip, para leer antes del replace. None si el clip esta zombie."""
    try:
        return track_item.source().binItem().parentBin()
    except Exception:
        return None


def bin_path(folder):
    """Nombres desde la raiz del proyecto hasta ese bin."""
    names = []
    while hasattr(folder, "parentBin"):  # el parentBin() de la raiz es el proyecto
        names.append(folder.name())
        folder = folder.parentBin()
    return names[::-1]


def conform_guids(project):
    """guid() de todo lo que ya hay en Conform, para no confundirlo con lo nuevo."""
    import hiero.core

    known = set()
    pending = [
        item for item in project.clipsBin().items()
        if isinstance(item, hiero.core.Bin) and item.name() == CONFORM
    ]
    while pending:
        item = pending.pop()
        known.add(item.guid())
        if isinstance(item, hiero.core.Bin):
            pending.extend(item.items())
    return known


def move_to_bin(track_item, target, known):
    """Lleva a `target` el clip que acaba de crear replaceClips(). Devuelve una linea para el log.

    target: original_bin() leido antes del replace. known: conform_guids() de antes.
    Va adentro del undo de la herramienta.
    """
    if target is None:
        return "El original no tenia bin: el clip queda donde lo dejo Nuke."
    item = track_item.source().binItem()
    folder = item.parentBin()
    if folder.guid() == target.guid():
        return "El clip ya esta en el bin del original."
    path = bin_path(folder)  # [raiz, Conform, <nombre del clip>]
    if path[1:2] != [CONFORM] or item.guid() in known:
        return f"El clip ya existia en '{'/'.join(path)}' y no se mueve."

    folder.removeItem(item)
    try:
        target.addItem(item)
    except Exception:
        folder.addItem(item)  # sin bin quedaria zombie
        raise
    # La carpeta del clip se saca solo si la creo este replace y quedo vacia. Conform se deja.
    if len(path) > 2 and folder.guid() not in known and not folder.items():
        folder.parentBin().removeItem(folder)
    return f"Clip '{item.name()}' movido de '{'/'.join(path)}' a '{'/'.join(bin_path(target))}'."
