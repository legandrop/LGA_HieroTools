"""
____________________________________________________________________

  LGA_NKS_ActiveProject v1.02 | Lega

  El proyecto en el que esta trabajando el usuario: el de la secuencia
  activa. hiero.core.projects()[0] y [-1] pueden ser otro proyecto cuando
  hay mas de uno abierto, y ahi el undo de la herramienta queda en el que
  no es (docs/Docu_PySide_UI_Aprendizajes.md).

  v1.02: clips_by_guid(): los clips del click que siguen en su timeline.
         Reemplaza a project_of_clip().
  v1.01: is_open(), para lo que sigue un rato despues del click.
  v1.00: Version inicial.

  Usado por runtime activo:
  - LGA_NKS_Flow_Panel.py
  - LGA_NKS_Edit_Panel.py
  - LGA_NKS_Edit_Panel_py/LGA_NKS_Reconnect.py
  - LGA_NKS_Edit_Panel_py/LGA_NKS_SetShotName.py
  - LGA_NKS_Review_Panel_py/LGA_NKS_RevealInExplorer.py
  - LGA_NKS_Shared/LGA_NKS_SelfReplaceClip.py
____________________________________________________________________
"""


def active_project():
    """El proyecto de la secuencia activa; sin secuencia, el primero abierto, o None."""
    import hiero.core
    import hiero.ui

    projects = list(hiero.core.projects())
    try:
        project = hiero.ui.activeSequence().project()
        # Tras cerrar un proyecto, activeSequence() puede seguir dando su secuencia.
        if project in projects:
            return project
    except Exception:
        pass
    return projects[0] if projects else None


def is_open(project):
    """False si ese proyecto ya se cerro (o es None)."""
    import hiero.core

    return project is not None and project in list(hiero.core.projects())


def clips_by_guid(project, sequence_guid, guids):
    """Los clips con esos guid() que siguen en los tracks de esa secuencia, en ese orden.

    Para lo que sigue un rato despues del click: se guardan los guid() y no los clips,
    y asi nunca se toca uno que ya se borro.
    """
    if not guids or not is_open(project):
        return []
    found = {}
    for sequence in project.sequences():
        if sequence.guid() != sequence_guid:
            continue
        for track in list(sequence.videoTracks()) + list(sequence.audioTracks()):
            for item in track.items():
                guid = item.guid()
                if guid in guids:
                    found[guid] = item
    return [found[guid] for guid in guids if guid in found]
