"""
____________________________________________________________________

  LGA_NKS_VersionScan v1.02 | Lega

  Busca en disco las versiones de un clip y las suma a su binItem.

  Reemplaza a VersionScanner().doScan() de Hiero, que solo cambia el numero
  del nombre. En los proyectos donde el vendor va en el render y no en el
  shot, la misma task mezcla los dos nombres:

      PROJB_010_020_comp_v000   PROJB_010_020_VEN_comp_v001

  y desde uno Hiero no encuentra el otro. scan_versions() los une. Si hay
  renders de mas de un vendor no los mezcla: desde un nombre sin vendor no se
  puede saber cual corresponde.

  La v000 es un clip negro que crea el estudio con su codigo, aunque el shot lo
  haga otro: su vendor no cuenta, y desde ella se llega al que haya.

  v1.02: Escanear ya no deja un paso vacio de undo por cada version agregada.
  v1.01: El vendor de una v000 no cuenta como vendor del shot.
  v1.00: Version inicial.

  Usado por runtime activo:
  - LGA_NKS_Flow_Rev_Panel_py/LGA_NKS_Flow_Pull.py
  - LGA_NKS_Flow_S3_Panel_py/LGA_NKS_DownloadClip_Watcher.py
  - LGA_NKS_Review_Panel_py/LGA_NKS_MatchVerToEXR.py
  - LGA_NKS_Review_Panel_py/LGA_NKS_Compare_Versions.py
  - LGA_NKS_Review_Panel_py/LGA_NKS_CompareEXR_to_aPlate.py
  - LGA_NKS_Review_Panel_py/LGA_NKS_CompareVerToEditref.py
____________________________________________________________________
"""

import contextlib
import os
import re

# Lo que sigue al shot en un render: vendor opcional, task y version.
_TAIL_RE = re.compile(r"^(?:([A-Z][A-Z0-9]{1,4})_)?((?i:comp|compo|roto|cleanup|cg))_[vV](\d+)")


def sibling_names(path):
    """Rutas de la misma serie con el vendor puesto o sacado, o [] si no hay.

    El shot sale de la carpeta y no de contar bloques. Las rutas conservan el
    numero de version de `path`: son el patron para buscar, no archivos.
    """
    path = str(path or "").replace("\\", "/")
    parts = path.split("/")
    name = parts[-1]
    shot = max((p for p in parts[:-1] if name.startswith(p + "_")), key=len, default="")
    # La carpeta de version tambien es prefijo de sus cuadros: esa no es el shot.
    while shot and not _TAIL_RE.match(name[len(shot) + 1:]):
        shot = max(
            (p for p in parts[:-1] if name.startswith(p + "_") and len(p) < len(shot)),
            key=len,
            default="",
        )
    if not shot:
        return []

    vendor, task, number = _TAIL_RE.match(name[len(shot) + 1:]).groups()
    own = "%s_%s%s_" % (shot, vendor + "_" if vendor else "", task)
    in_folder = len(parts) > 2 and parts[-2].startswith(own)
    try:
        entries = os.listdir("/".join(parts[:-2] if in_folder else parts[:-1]))
    except OSError:
        return []

    vendors, real = set(), set()
    for entry in entries:
        match = _TAIL_RE.match(entry[len(shot) + 1:]) if entry.startswith(shot + "_") else None
        if match and match.group(2).lower() == task.lower():
            vendors.add(match.group(1))
            if int(match.group(3)):
                real.add(match.group(1))
    named = real - {None}
    if vendor and (int(number) or vendor in named):
        other = [None] if None in vendors else []
    elif vendor:
        other = ([None] if None in vendors else []) + (list(named) if len(named) == 1 else [])
    else:
        other = list(named) if len(named) == 1 else []
    return [
        path.replace(own, "%s_%s%s_" % (shot, v + "_" if v else "", task)) for v in other
    ]


@contextlib.contextmanager
def _without_nuke_undo():
    """Apaga el undo de Nuke. Si otro ya lo habia apagado, lo deja como estaba."""
    import nuke

    if nuke.Undo.disabled():
        yield
        return
    nuke.Undo.disable()
    try:
        yield
    finally:
        nuke.Undo.enable()


def scan_versions(version):
    """Como VersionScanner().doScan(version), con y sin vendor en el nombre.

    Cada version que se agrega deja un paso "change <clip>.version", que no deshace
    nada y queda suelto aunque haya un beginUndo abierto. Por eso el escaneo va con el
    undo de Nuke apagado. Agregar versiones no se deshace, ni con el undo prendido.
    Lo que si se deshace (activar una version, colores, tags) va afuera.
    """
    import hiero.core

    with _without_nuke_undo():
        scanner = hiero.core.VersionScanner()
        found = list(scanner.doScan(version) or [])
        bin_item = version.parent()
        for pattern in sibling_names(scanner.getFilename(version)):
            files = [
                f
                for f in scanner.findNewVersionsInPath(pattern)
                if scanner.filterVersion(bin_item, f)
            ]
            found += scanner.insertVersions(bin_item, scanner.sortVersions(files))
        return found
