"""
____________________________________________________________________

  LGA_NKS_StopPlayback v1.00 | Lega

  Frena la reproduccion de todos los visores antes de cerrar paneles.

  Cerrar el Media Spreadsheet con un visor reproduciendo congela Nuke Studio
  unos 20 segundos (medido en 17.0v4: 20.023 ms el close() del panel; con la
  reproduccion frenada antes, 0,1 s).

  hiero.ui solo da el visor activo. Los demas se buscan como widgets de Qt y
  se frenan con stopPlaying(), un slot propio del visor en NKS 16 y 17.

  v1.00: Version inicial.
____________________________________________________________________
"""

import time

import hiero.ui
from LGA_NKS_Shared.LGA_QtAdapter_HieroTools import (
    QtCore, QtWidgets, is_widget_alive, iter_live_widgets,
)


# Tope para que el visor activo informe velocidad 0 despues de stop().
STOP_TIMEOUT = 0.5
_VIEWER_CLASS = "Foundry::Storm::UI::Viewer"
_VIEWER_NAME = r"^uk\.co\.thefoundry\.(sequence)?viewer\."


def _viewer_widgets():
    """Widgets de visor vivos, incluidos los de tabs de fondo y flotantes."""
    pattern = QtCore.QRegularExpression(_VIEWER_NAME)
    found = []
    for root in iter_live_widgets(only_top_level=True):
        # findChildren no incluye a la raiz, y un visor flotante puede serlo.
        candidates = [root] if pattern.match(root.objectName()).hasMatch() else []
        candidates.extend(root.findChildren(QtWidgets.QWidget, pattern))
        for widget in candidates:
            if (is_widget_alive(widget)
                    and _VIEWER_CLASS in widget.metaObject().className()
                    and widget not in found):
                found.append(widget)
    return found


def _speed(viewer):
    """0 con el visor quieto; None si no se pudo leer."""
    try:
        return viewer.playbackSpeed()
    except Exception:
        return None


def _stop_current(viewer, log):
    """stop() solo si reproduce, y espera a que lo confirme. True si freno."""
    if _speed(viewer) == 0:
        return False
    viewer.stop()
    limit = time.perf_counter() + STOP_TIMEOUT
    while _speed(viewer) not in (0, None):
        if time.perf_counter() >= limit:
            log("StopPlayback: el visor activo sigue reproduciendo tras %.1f s" % STOP_TIMEOUT)
            break
        QtCore.QCoreApplication.processEvents(
            QtCore.QEventLoop.ExcludeUserInputEvents, 10
        )
    return True


def stop_all_viewers(log=None):
    """
    Frena todos los visores. Llamar ANTES de leer el playhead y de cerrar nada.

    No reanuda la reproduccion. Devuelve True si el visor activo reproducia.
    log: funcion que recibe un texto (cada tool pasa su debug_print).
    """
    log = log or (lambda _text: None)
    stopped = False
    try:
        widgets = _viewer_widgets()
        if not widgets:
            # currentViewer() crea un visor vacio si no hay ninguno.
            return False

        current_name = None
        viewer = hiero.ui.currentViewer()
        if viewer:
            current_name = viewer.window().objectName()
            stopped = _stop_current(viewer, log)

        for widget in widgets:
            if not is_widget_alive(widget):
                continue
            name = widget.objectName()
            if name == current_name:
                continue
            # El Contact Sheet existe siempre, aunque nunca se haya abierto.
            if "contactsheet" in name.lower() and not widget.isVisible():
                continue
            # De un visor que no es el activo no se puede saber si reproduce.
            if widget.metaObject().indexOfMethod("stopPlaying()") < 0:
                log("StopPlayback: %s no tiene stopPlaying()" % name)
                continue
            QtCore.QMetaObject.invokeMethod(
                widget, "stopPlaying", QtCore.Qt.DirectConnection
            )
    except Exception as exc:
        log("StopPlayback: ERROR %s" % exc)
    return stopped
