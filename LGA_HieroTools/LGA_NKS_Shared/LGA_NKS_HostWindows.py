"""
____________________________________________________________________

  LGA_NKS_HostWindows v1.01 | Lega

  Encuentra los visores y timelines de Hiero sin recorrer desde Python todas
  las ventanas: Qt filtra por objectName y solo se revisa la clase de lo que
  coincide.

  v1.01: open_viewers(), para no pedir currentViewer() cuando no hay ninguno.
  v1.00: Version inicial.
____________________________________________________________________
"""

import gc

from LGA_NKS_Shared.LGA_QtAdapter_HieroTools import (
    QtCore, QtWidgets, is_widget_alive, iter_live_widgets,
)


VIEWER = "viewer"
TIMELINE = "timeline"
_KINDS = {
    VIEWER: ("sequenceviewer|viewer", "Foundry::Storm::UI::Viewer"),
    TIMELINE: ("timeline", "TimelineEditor"),
}


def find_host_windows(*kinds):
    """
    Widgets vivos de los tipos pedidos (sin argumentos, todos), incluidos los
    de tabs de fondo, los flotantes y el visor del Contact Sheet.

    El recolector de Python queda en pausa durante toda la busqueda: findChildren()
    tambien crea un objeto por widget, y si el recolector destruye uno justo ahi,
    PySide lee memoria liberada (ver live_top_level_widgets()).
    """
    was_enabled = gc.isenabled()
    gc.disable()
    try:
        return _search(kinds)
    finally:
        if was_enabled:
            gc.enable()


def open_viewers():
    """
    Widgets de los visores abiertos. Sin ninguno no hay que llamar a
    hiero.ui.currentViewer(): crea uno vacio.

    El Contact Sheet existe siempre: cuenta solo si esta a la vista.
    """
    return [widget for widget in find_host_windows(VIEWER)
            if "contactsheet" not in widget.objectName().lower() or widget.isVisible()]


def _search(kinds):
    wanted = [_KINDS[kind] for kind in kinds or _KINDS]
    names = "|".join(name for name, _class_part in wanted)
    class_parts = [class_part for _name, class_part in wanted]
    pattern = QtCore.QRegularExpression(r"^uk\.co\.thefoundry\.(%s)\." % names)
    found = []
    for root in iter_live_widgets(only_top_level=True):
        # findChildren no incluye a la raiz, y una ventana flotante puede serlo.
        candidates = [root] if pattern.match(root.objectName()).hasMatch() else []
        candidates.extend(root.findChildren(QtWidgets.QWidget, pattern))
        for widget in candidates:
            if not is_widget_alive(widget) or widget in found:
                continue
            class_name = widget.metaObject().className()
            if any(part in class_name for part in class_parts):
                found.append(widget)
    return found
