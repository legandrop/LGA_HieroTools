"""
____________________________________________________________________

  LGA_NKS_MediaSpreadsheetColumns v1.10 | Lega

  Ajusta las columnas del Media Spreadsheet abierto de Hiero/Nuke Studio.
  La API de SpreadsheetView no expone este control, pero su tabla interna
  usa un QHeaderView; se identifica por clase y cabeceras para no tocar
  otras tablas del host. Solo modifica la vista, nunca los clips.

  v1.10: Con dos timelines del mismo nombre, TL Refresh sumaba un tab cada vez. Anota
         que tab nacio con cada timeline y la proxima vez cierra ese.
  v1.09: close_for_refresh() y refresh() pueden limitarse a una secuencia, por el
         titulo de cada tab. Cerrar un tab se lleva el visor y el timeline de SU
         secuencia: TL Refresh cerraba los otros timelines abiertos.
  v1.08: Las busquedas de widgets de Hiero pausan el recolector de Python
         (without_gc): si corria en el medio podia cerrar Nuke Studio.
  v1.07: refresh() busca el Spreadsheet una sola vez.
  v1.06: close_for_refresh() frena antes la reproducción: cerrar el tab con un
         visor reproduciendo congelaba NKS unos 20 segundos.
  v1.05: Módulo compartido de TL Refresh y Projects Panel. Cierra los tabs
         anteriores antes de reconstruir el timeline; ajusta también tabs ocultos.
  v1.04: Clip Media queda segunda a 99 px; filas ordenadas por Clip ascendente.
         Se ocultan también Reel y Version cuando existen.
  v1.03: Color queda cuarta a 33 px y Shot Name quinta con ancho automático.
         Se agrupa el repintado y se evitan cambios Qt redundantes.
  v1.02: Status y Clip Media fijan los anchos medidos; Clip Media queda
         tercera y se ocultan Event, Action, Num Versions y Link Status.
  v1.01: Clip se ajusta al contenido como con doble click en el header.
  v1.00: Orden, anchos y visibilidad configurables por nombre de columna.
____________________________________________________________________
"""

import os
import time
import traceback

import hiero.ui
from LGA_NKS_Shared.LGA_QtAdapter_HieroTools import (
    QtCore, QtWidgets, is_widget_alive, iter_live_widgets, without_gc,
)
from LGA_NKS_Shared.LGA_NKS_HostWindows import TIMELINE, find_host_windows
from LGA_NKS_Shared.LGA_NKS_StopPlayback import stop_all_viewers


DEBUG = False
_LOG_DIR = os.path.join(os.path.dirname(__file__), "..", "logs")
_LOG_PATH = os.path.join(_LOG_DIR, "DebugPy_LGA_NKS_MediaSpreadsheetColumns.log")
_DEFAULT_ORDER = ("Status", "Clip Media", "Clip", "Color", "Shot Name")
_DEFAULT_WIDTHS = {"Status": 51, "Clip": "auto", "Clip Media": 99,
                   "Color": 33, "Shot Name": "auto"}
_DEFAULT_HIDDEN = ("Event", "Action", "Num Versions", "Link Status", "Reel", "Version")


# Por objectName, que Hiero numera y no repite. Nunca se guardan widgets ni items.
_sheet_of = {}  # timeline que abrio TL Refresh -> el tab que nacio con el
_kept = None  # (tabs que habia, cuantos cerro) el ultimo close_for_refresh(only=...)


def _log(message):
    os.makedirs(_LOG_DIR, exist_ok=True)
    with open(_LOG_PATH, "a", encoding="utf-8", newline="\n") as handle:
        handle.write(str(message) + "\n")
    if DEBUG:
        print(message)


def _start_log(message):
    os.makedirs(_LOG_DIR, exist_ok=True)
    with open(_LOG_PATH, "w", encoding="utf-8", newline="\n") as handle:
        handle.write(message + "\n")


def _panels():
    # Las raíces incluyen docks flotantes; solo se buscan tablas del Spreadsheet.
    panels = []
    roots = [hiero.ui.mainWindow()]
    roots.extend(root for root in iter_live_widgets(only_top_level=True) if root not in roots)
    for root in roots:
        for tree in without_gc(root.findChildren, QtWidgets.QTreeView):
            if not is_widget_alive(tree):
                continue
            panel = tree.parentWidget()
            if (is_widget_alive(panel)
                    and panel.metaObject().className() == "Foundry::Storm::UI::SpreadsheetView"
                    and panel not in panels):
                panels.append(panel)
    return panels


def tab_count():
    """Incluye tabs detrás de otros y spreadsheets flotantes."""
    return len(_panels())


def _title(widget):
    try:
        return str(widget.windowTitle() or "")
    except RuntimeError:  # murio mientras se recorria
        return ""


def _name(widget):
    try:
        return str(widget.objectName() or "")
    except RuntimeError:
        return ""


def _titled(widgets, sequence):
    """Los que llevan de titulo el nombre de la secuencia (medido en 17.0v4)."""
    name = sequence.name()
    return [widget for widget in widgets if _title(widget) == name]


def _closable(panels, sequence, timeline):
    """
    Tabs que se pueden cerrar sin llevarse el timeline de otra secuencia.

    Con un solo timeline abierto, todos. Con varios, los que tienen el titulo de
    esta. Si otro timeline se llama igual (dos versiones del proyecto tienen cada una
    su "101"), solo el que nacio con este en un refresh anterior. Si no se puede
    saber, ninguno: un tab de mas se cierra a mano.
    """
    timelines = find_host_windows(TIMELINE)
    if len(timelines) <= 1:
        return panels
    own, same = _titled(panels, sequence), _titled(timelines, sequence)
    if len(same) == 1:
        return own
    sheet = _sheet_of.get(timeline)
    own = [panel for panel in own if sheet and _name(panel) == sheet]
    _log("Hay %d timelines y %d se llaman '%s': tab propio %s"
         % (len(timelines), len(same), sequence.name(), sheet if own else "desconocido, no se cierra"))
    return own


def close_for_refresh(playback_stopped=False, only=None, timeline=""):
    """Cierra solo las vistas de media antes de openInTimeline; no toca clips.

    playback_stopped: True si quien llama ya corrió stop_all_viewers(), para no
    buscar los visores dos veces.
    only: secuencia. Cierra solo su tab, porque cada uno se lleva al cerrarse el
    visor y el timeline de la suya. Sin ella los cierra todos, como quiere el
    cambio de timeline, que deja abierto solo el nuevo.
    timeline: objectName del timeline de only, para distinguirlo de otro homonimo.
    """
    global _kept
    _start_log("Media Spreadsheet: cierre previo al refresh")
    if not playback_stopped:
        stop_all_viewers(_log)
    panels = _panels()
    if only is None:
        _sheet_of.clear()
    else:
        found = panels
        panels = _closable(found, only, timeline)
        _sheet_of.pop(timeline, None)
        _kept = set(map(_name, found)), len(panels)
    for panel in panels:
        if is_widget_alive(panel) and not panel.close():
            _log("ERROR: no se pudo cerrar un tab de Media Spreadsheet")
            raise RuntimeError("No se pudo cerrar un tab de Media Spreadsheet")
    if panels:
        # close() difiere la destrucción: sin este paso Foundry puede reciclar
        # un tab obsoleto en vez de crear el del timeline nuevo.
        QtCore.QCoreApplication.sendPostedEvents(None, QtCore.QEvent.DeferredDelete)
    _log("Tabs anteriores cerrados: %s" % len(panels))
    return len(panels)


def _born(panels):
    """Los tabs que aparecieron despues del ultimo close_for_refresh(only=...)."""
    return [panel for panel in panels if _name(panel) not in _kept[0]] if _kept else []


def refresh(sequence=None, only_own=False, timeline=""):
    """
    Al final del refresh, repone la vista si Hiero no la creó y aplica reglas.

    only_own: hay tabs de otras secuencias que quedan abiertos. No cuentan como el
    de esta, y no se les tocan las columnas.
    timeline: objectName del timeline recien abierto, para anotar cual es su tab.
    """
    global _kept
    sequence = sequence if sequence is not None else hiero.ui.activeSequence()
    window = None
    panels = _panels()
    if only_own and panels and sequence is not None:
        own = _born(panels) or _titled(panels, sequence)
        # Si ningun titulo es el de un timeline, no sirven para distinguir: se sigue
        # como siempre, en vez de sumar un tab en cada refresh.
        titles = {_title(timeline) for timeline in find_host_windows(TIMELINE)} if not own else ()
        if _kept and _kept[1] and not _born(panels):
            panels = []  # se cerro el suyo y no nacio otro: los que hay son ajenos
        elif own or any(_title(panel) in titles for panel in panels):
            panels = own
    if not panels and sequence is not None:
        spreadsheet = hiero.ui.openInSpreadsheet(sequence)
        # Retener el padre mientras se ajustan sus hijos Qt.
        window = spreadsheet.window()
        panels = _panels()
        if only_own:
            panels = _born(panels) or _titled(panels, sequence) or panels
    if only_own:
        born = _born(panels)
        if timeline and len(born) == 1 and _name(born[0]):
            _sheet_of[timeline] = _name(born[0])
        _kept = None
    return apply(panels=panels)


def _spreadsheets(panels=None):
    matches = []
    for panel in _panels() if panels is None else panels:
        for view in without_gc(panel.findChildren, QtWidgets.QTreeView):
            if not is_widget_alive(view) or not view.metaObject().className().endswith("SpreadsheetTreeView"):
                continue
            model = view.model()
            if not is_widget_alive(model):
                continue
            names = [str(model.headerData(i, QtCore.Qt.Horizontal) or "")
                     for i in range(model.columnCount())]
            if {"Status", "Clip", "Clip Media"}.issubset(names):
                # Al liberar el wrapper del padre, PySide invalida los wrappers
                # de sus hijos. Retener ambos durante todo el ajuste.
                matches.append((view, names, panel))
    return matches


def apply(order=_DEFAULT_ORDER, widths=None, hide=None, show=_DEFAULT_ORDER,
          panels=None):
    """Aplica preferencias a los Media Spreadsheets abiertos; no toca el proyecto.

    order coloca esos nombres primero; el resto conserva su orden relativo.
    widths es un dict de nombre a pixeles o "auto"; None usa los sugeridos.
    hide/show cambian solo las columnas nombradas; hide=None usa las ocultas
    por defecto si existen. hide=() no oculta ninguna columna.
    panels: resultado reciente de _panels(), para no buscar de nuevo.
    Las filas se ordenan siempre por Clip ascendente, con el criterio del host.
    """
    started = time.perf_counter()
    _start_log("Media Spreadsheet: inicio")
    widths = _DEFAULT_WIDTHS if widths is None else widths
    hide_defaults = hide is None
    order = tuple(order)
    hide = _DEFAULT_HIDDEN if hide_defaults else tuple(hide)
    show = tuple(show)
    try:
        if len(order) != len(set(order)) or set(hide) & set(show):
            raise ValueError("Hay columnas duplicadas o presentes tanto en hide como en show")
        if any(size != "auto" and (not isinstance(size, int) or size <= 0)
               for size in widths.values()):
            raise ValueError('Los anchos deben ser enteros positivos o "auto"')
        matches = _spreadsheets(panels)
        if not matches:
            _log("Sin Media Spreadsheet abierto: no hay columnas que ajustar")
            return 0
        requested = set(order) | set(widths) | set(show)
        if not hide_defaults:
            requested |= set(hide)
        prepared = [(view, {name: logical for logical, name in enumerate(names)})
                    for view, names, _panel in matches]
        for _view, columns in prepared:
            missing = requested - columns.keys()
            if missing:
                raise ValueError("Columnas no encontradas: %s" % ", ".join(sorted(missing)))
        states = [(view, view.header().saveState(), view.updatesEnabled(),
                   view.header().resizeContentsPrecision(), view.isSortingEnabled())
                  for view, _columns in prepared]
        try:
            for view, _state, was_enabled, _precision, _sorting in states:
                if was_enabled:
                    view.setUpdatesEnabled(False)
            for view, columns in prepared:
                header = view.header()
                for name in show:
                    logical = columns[name]
                    if view.isColumnHidden(logical):
                        view.setColumnHidden(logical, False)
                for visual, name in enumerate(order):
                    current = header.visualIndex(columns[name])
                    if current != visual:
                        header.moveSection(current, visual)
                hidden_present = tuple(name for name in hide if name in columns)
                for name in hidden_present:
                    logical = columns[name]
                    if not view.isColumnHidden(logical):
                        view.setColumnHidden(logical, True)
                # Qt mide todas las filas para no omitir un nombre largo fuera de pantalla.
                if "auto" in widths.values() and header.resizeContentsPrecision() != -1:
                    header.setResizeContentsPrecision(-1)
                for name, size in widths.items():
                    logical = columns[name]
                    if size == "auto":
                        view.resizeColumnToContents(logical)
                    elif header.sectionSize(logical) != size:
                        header.resizeSection(logical, size)
                if not view.isSortingEnabled():
                    view.setSortingEnabled(True)
                view.sortByColumn(columns["Clip"], QtCore.Qt.AscendingOrder)
                view.horizontalScrollBar().setValue(view.horizontalScrollBar().minimum())
                _log("Vista ajustada: filas=Clip ascendente orden=%s anchos=%s ocultas=%s visibles=%s"
                     % (order, widths, hidden_present, show))
        except Exception:
            for view, state, _was_enabled, _precision, sorting in states:
                view.header().restoreState(state)
                if view.isSortingEnabled() != sorting:
                    view.setSortingEnabled(sorting)
            raise
        finally:
            for view, _state, was_enabled, precision, _sorting in states:
                if view.header().resizeContentsPrecision() != precision:
                    view.header().setResizeContentsPrecision(precision)
                if was_enabled:
                    view.setUpdatesEnabled(True)
        _log("Duración total: %.3f ms" % ((time.perf_counter() - started) * 1000))
        return len(matches)
    except Exception:
        _log("ERROR:\n" + traceback.format_exc())
        raise
