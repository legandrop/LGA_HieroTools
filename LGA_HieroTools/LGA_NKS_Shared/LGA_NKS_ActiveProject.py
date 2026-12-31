"""
____________________________________________________________________

  LGA_NKS_ActiveProject v1.01 | Lega

  El proyecto en el que esta trabajando el usuario: el de la secuencia
  activa. hiero.core.projects()[0] y [-1] pueden ser otro proyecto cuando
  hay mas de uno abierto, y ahi el undo de la herramienta queda en el que
  no es (docs/Docu_PySide_UI_Aprendizajes.md).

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


def project_of_clip(clip):
    """El proyecto del clip. Para lo que termina despues, cuando ya puede haber otro activo."""
    try:
        project = clip.source().project()
        if project is not None:
            return project
    except Exception:
        pass
    return active_project()
