"""
____________________________________________________________________

  LGA_NKS_StopPlayback v1.05 | Lega

  Frena la reproduccion de todos los visores antes de cerrar paneles.

  Cerrar el Media Spreadsheet con un visor reproduciendo congela Nuke Studio
  unos 20 segundos (medido en 17.0v4: 20.023 ms el close() del panel; con la
  reproduccion frenada antes, 0,1 s).

  hiero.ui solo da el visor activo. Los demas se buscan como widgets de Qt y
  se frenan con stopPlaying(), un slot propio del visor en NKS 16 y 17.

  v1.05: stop_viewer(), para frenar un solo visor antes de capturarlo.
  v1.04: Tambien espera a los visores de fondo. stopPlaying() vuelve antes de que
         frenen: necesitan procesar eventos, y cerrar la planilla en ese momento
         tardaba 10 s. Las esperas van adentro de timeline_change().
  v1.03: El Contact Sheet a la vista se frena, pero no cuenta como visor abierto.
  v1.02: Con el Contact Sheet oculto como unico visor no se pide currentViewer().
         stop_all_viewers() acepta los visores ya buscados.
  v1.01: La busqueda de visores pasa a LGA_NKS_HostWindows.
  v1.00: Version inicial.
____________________________________________________________________
"""

import time

import hiero.ui
from LGA_NKS_Shared.LGA_NKS_HostWindows import (
    VIEWER, find_host_windows, is_contact_sheet, open_viewers,
)
from LGA_NKS_Shared.LGA_NKS_TimelineChange import timeline_change
from LGA_NKS_Shared.LGA_QtAdapter_HieroTools import QtCore, is_widget_alive


# Tope para que el visor activo informe velocidad 0 despues de stop().
STOP_TIMEOUT = 0.5
# Cuanto se procesan eventos para que frenen los visores de fondo. Su velocidad no
# se puede leer: hiero.ui solo da el visor activo. Medido en 17.0v4: 4 a 16 ms.
BACKGROUND_SETTLE = 0.05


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


def stop_viewer(viewer, log=None):
    """Frena solo ese visor y espera a que lo confirme. True si reproducia."""
    return _stop_current(viewer, log or (lambda _text: None))


def _settle_background(count, log):
    """Procesa eventos, sin los del usuario, hasta que los visores de fondo frenen."""
    started = time.perf_counter()
    while time.perf_counter() - started < BACKGROUND_SETTLE:
        QtCore.QCoreApplication.processEvents(
            QtCore.QEventLoop.ExcludeUserInputEvents, 5
        )
        QtCore.QThread.msleep(1)
    log("StopPlayback: %d visor(es) de fondo frenados, %.0f ms de eventos"
        % (count, (time.perf_counter() - started) * 1000))


def stop_all_viewers(log=None, widgets=None):
    """
    Frena todos los visores. Llamar ANTES de leer el playhead y de cerrar nada.

    No reanuda la reproduccion. Devuelve True si el visor activo reproducia.
    log: funcion que recibe un texto (cada tool pasa su debug_print).
    widgets: resultado reciente de find_host_windows(VIEWER), para no buscar de nuevo.
    """
    log = log or (lambda _text: None)
    # Las esperas procesan eventos: que no entre otro cambio ni el vigia de mascara.
    with timeline_change(log):
        return _stop_all(log, widgets)


def _stop_all(log, widgets):
    stopped, background = False, 0
    try:
        widgets = find_host_windows(VIEWER) if widgets is None else widgets

        current_name = None
        # currentViewer() crea un visor vacio si no hay ninguno.
        viewer = hiero.ui.currentViewer() if open_viewers(widgets) else None
        if viewer:
            current_name = viewer.window().objectName()
            stopped = _stop_current(viewer, log)

        for widget in widgets:
            if not is_widget_alive(widget):
                continue
            name = widget.objectName()
            if name == current_name:
                continue
            if is_contact_sheet(widget) and not widget.isVisible():
                continue
            # De un visor que no es el activo no se puede saber si reproduce.
            if widget.metaObject().indexOfMethod("stopPlaying()") < 0:
                log("StopPlayback: %s no tiene stopPlaying()" % name)
                continue
            QtCore.QMetaObject.invokeMethod(
                widget, "stopPlaying", QtCore.Qt.DirectConnection
            )
            background += 1
        # Con un solo visor, que es lo comun, no hay nada que esperar.
        if background:
            _settle_background(background, log)
    except Exception as exc:
        log("StopPlayback: ERROR %s" % exc)
    return stopped
