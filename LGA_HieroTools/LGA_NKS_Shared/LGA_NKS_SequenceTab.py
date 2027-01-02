"""
____________________________________________________________________

  LGA_NKS_SequenceTab v1.01 | Lega

  Asegura que una secuencia este abierta en el timeline antes de tocarla.

  setInTime() / setOutTime() sobre una secuencia que no esta abierta tira
  abajo NKS 16.0v4 con un access violation que Python no puede atajar. Le
  puede pasar a cualquier ventana NO modal que guarde la secuencia: alcanza
  con cambiar de timeline, cerrar su pestaña o cerrar el proyecto antes de
  apretar el boton.

  activeSequence() y seq.project() no alcanzan para saberlo: siguen
  devolviendo los objetos viejos despues de cerrar la pestaña o el proyecto.
  Medido con +Building_Blocks/explore_inout_seq_cerrada.py.

  v1.01: has_timeline_tab() mira primero la ultima pestaña encontrada, en vez de
         recorrer todos los widgets de Nuke en cada pedido.
  v1.00: Version inicial.
____________________________________________________________________
"""

import hiero.core
import hiero.ui

from LGA_NKS_Shared.LGA_QtAdapter_HieroTools import (
    QtWidgets,
    is_widget_alive,
    iter_live_widgets,
)


# Ultima pestaña encontrada por has_timeline_tab().
_last_tab = None


def _is_tab_of(widget, name):
    try:
        return ("TimelineEditor" in widget.metaObject().className()
                and widget.windowTitle() == name)
    except RuntimeError:  # murio mientras se recorria
        return False


def _timeline_tabs(seq):
    """
    Pestañas de timeline con el nombre de la secuencia (abiertas o de fondo).

    Limite conocido: el titulo no distingue dos secuencias con el mismo nombre
    en proyectos distintos.
    """
    name = seq.name()
    return [widget for widget in iter_live_widgets() if _is_tab_of(widget, name)]


def has_timeline_tab(seq):
    """
    True si la secuencia tiene una pestaña de timeline.

    Recorrer todos los widgets de Nuke cuesta, y el click en una fila del Pull
    lo pide cada vez: primero se mira si la ultima pestaña sigue viva y con ese
    titulo, que es lo mismo que buscaria el recorrido.
    """
    global _last_tab
    name = seq.name()
    if is_widget_alive(_last_tab) and _is_tab_of(_last_tab, name):
        return True
    _last_tab = next((w for w in iter_live_widgets() if _is_tab_of(w, name)), None)
    return _last_tab is not None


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
        if hiero.ui.activeSequence() == seq and has_timeline_tab(seq):
            return True
        for tab in _timeline_tabs(seq):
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
