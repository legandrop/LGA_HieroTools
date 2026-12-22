"""
____________________________________________________________________

  LGA_NKS_SequenceTab v1.00 | Lega

  Asegura que una secuencia este abierta en el timeline antes de tocarla.

  setInTime() / setOutTime() sobre una secuencia que no esta abierta tira
  abajo NKS 16.0v4 con un access violation que Python no puede atajar. Le
  puede pasar a cualquier ventana NO modal que guarde la secuencia: alcanza
  con cambiar de timeline, cerrar su pestaña o cerrar el proyecto antes de
  apretar el boton.

  activeSequence() y seq.project() no alcanzan para saberlo: siguen
  devolviendo los objetos viejos despues de cerrar la pestaña o el proyecto.
  Medido con +Building_Blocks/explore_inout_seq_cerrada.py.

  v1.00: Version inicial.
____________________________________________________________________
"""

import hiero.core
import hiero.ui

from LGA_NKS_Shared.LGA_QtAdapter_HieroTools import QtWidgets, iter_live_widgets


def _timeline_tabs(seq):
    """
    Pestañas de timeline con el nombre de la secuencia (abiertas o de fondo).

    Limite conocido: el titulo no distingue dos secuencias con el mismo nombre
    en proyectos distintos.
    """
    tabs = []
    for widget in iter_live_widgets():
        try:
            if ("TimelineEditor" in widget.metaObject().className()
                    and widget.windowTitle() == seq.name()):
                tabs.append(widget)
        except RuntimeError:  # murio mientras se recorria
            continue
    return tabs


def has_timeline_tab(seq):
    """True si la secuencia tiene una pestaña de timeline."""
    return bool(_timeline_tabs(seq))


def ensure_sequence_open(seq, log=None):
    """
    Deja seq abierta y activa. False si su proyecto se cerro o no se pudo.

    Una pestaña de fondo se trae al frente; openInTimeline() queda para cuando
    no hay ninguna, porque abre otra pestaña y otro visor aunque ya exista una.
    log: funcion que recibe un texto (cada tool pasa su debug_print).
    """
    log = log or (lambda _text: None)
    try:
        if seq.project() not in hiero.core.projects():
            log("ensure_sequence_open: el proyecto de la secuencia se cerro")
            return False
        tabs = _timeline_tabs(seq)
        if tabs and hiero.ui.activeSequence() == seq:
            return True
        for tab in tabs:
            stack = tab.parent()
            if isinstance(stack, QtWidgets.QStackedWidget):
                stack.setCurrentWidget(tab)
                tab.setFocus()
            if hiero.ui.activeSequence() == seq:
                log("ensure_sequence_open: '%s' traida al frente" % seq.name())
                return True
        log("ensure_sequence_open: reabriendo '%s'" % seq.name())
        hiero.ui.openInTimeline(seq.binItem())
        return True
    except Exception as exc:
        log("ensure_sequence_open: ERROR %s" % exc)
        return False
