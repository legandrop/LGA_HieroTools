"""
____________________________________________________________________

  LGA_NKS_TimelineMemory v1.10 | Lega

  Memoria de vista por timeline para el Projects Panel.

  El switch de secuencia destruye el viewer y el timeline viejos, y con
  ellos el zoom, el scroll y el playhead. Este modulo los guarda justo
  antes de destruirlos y los vuelve a aplicar cuando se reabre la misma
  secuencia. Tambien recuerda el ultimo timeline de cada contexto
  (studio / client), para que el toggle vuelva a donde se estaba.

  Tres JSON en logs/, que ningun repo versiona porque guardan nombres reales
  de proyectos:
    - ProjectsPanel_TimelineViews.json: vista de cada timeline. PERSISTENTE,
      con clave proyecto sin version + secuencia: todas las versiones de un
      proyecto comparten la vista de cada timeline.
    - ProjectsPanel_LastTimelines.json: ultimo timeline de cada proyecto.
      Persistente, misma clave de proyecto.
    - ProjectsPanel_TimelineMemory_<PID>.json: ultimo timeline de cada
      contexto (studio / client) para el toggle. Dura la sesion de NKS.

  Lo que se guarda por timeline:
    - zoom: el slider del contenedor horizontal del TimelineView
    - scroll horizontal
    - playhead
  NO se guardan: el scroll vertical (cada switch vuelve al top track) ni
  gain/gamma/saturation (siguen pasando de un timeline al siguiente).

  Log propio: logs/DebugPy_TimelineMemory.log. NO se reinicia en cada
  switch (el log del panel si), asi que conserva la historia completa de la
  sesion: que se guardo al salir de cada timeline y que se restauro al
  volver, con el valor pedido y el que quedo.

  v1.10: Las busquedas de widgets de Hiero pausan el recolector de Python
         (without_gc): si corria en el medio podia cerrar Nuke Studio.
  v1.09: capture_active() no pide el viewer si no hay ninguno abierto:
         currentViewer() crea uno vacio.
  v1.08: Un playhead invalido no se guarda ni se restaura: el de un viewer vacio
         (-2**63) quedaba en el JSON y volvia en cada cambio. Al leer, el
         invalido vale como no guardado, y el proximo guardado sana el archivo.
         Al guardar no pisa al bueno que hubiera. Nuevo has_playhead().
  v1.07: El timeline de un contexto tiene que ser de un proyecto de su raiz. Si se
         pasaba a client sin nada de client abierto, el de studio quedaba en
         pantalla y al salir se anotaba como el ultimo de client.
  v1.06: carry_over() lleva la vista, y en un rename tambien el ultimo timeline,
         al nombre nuevo: todo esta guardado por nombre de secuencia y sin esto
         Rename y Duplicate Timeline perdian el zoom y el playhead.
         capture_active() saltea un timeline que ya no esta en su proyecto.
  v1.05: La vista de cada timeline pasa a ser persistente entre sesiones de NKS
         (ProjectsPanel_TimelineViews.json) y se comparte entre las versiones
         del proyecto. Antes duraba la sesion y era por archivo .hrox: al abrir
         un timeline nuevo el playhead quedaba lejos del contenido. El log propio
         se reinicia por PID en su primera linea, no por el JSON de sesion.
  v1.04: Ultimo timeline por proyecto, persistente entre sesiones de NKS
         (ProjectsPanel_LastTimelines.json): la clave es la carpeta del .hrox
         + el nombre base sin version, asi vale para cualquier version. Lo usa
         el Projects Panel para elegir a que timeline ir al abrir un proyecto.
  v1.03: El scroll vertical deja de guardarse y restaurarse: el switch siempre
         lleva el timeline al track superior, como el boton Top Track.
  v1.02: El zoom se reintenta en el lugar hasta que el slider acepta el
         valor: recien abierto el timeline, su rango todavia no esta armado y
         el valor quedaba recortado (629 pedido, 187 aplicado). Nuevo
         has_view() para que el switch sepa si hay vista que aplicar.
  v1.01: Nada se guardaba: leer el slider tiraba "Internal C++ object
         (QSlider) already deleted" y esa excepcion cortaba el guardado
         entero, playhead incluido. Ahora cada dato se lee por separado,
         los wrappers muertos se descartan con is_widget_alive() antes de
         usarlos (primero children(), como las tools viejas; findChildren()
         de respaldo) y cada paso queda en el log propio.
  v1.00: Version inicial.
____________________________________________________________________
"""

import json
import os
import time

import hiero.core
import hiero.ui
from LGA_NKS_Shared.LGA_QtAdapter_HieroTools import (
    QtWidgets, QtCore, is_widget_alive, without_gc,
)
from LGA_NKS_Shared.LGA_NKS_HostWindows import open_viewers
from LGA_NKS_Shared.LGA_NKS_ViewerColor import valid_frame
from LGA_NKS_Projects_Panel_py.LGA_NKS_ProjectsPanel_Logging import debug_print

_LOGS_DIR = os.path.join(
    os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "logs"
)
# Un archivo por proceso: con dos NKS abiertos a la vez, un JSON compartido
# haria que cada sesion descarte y pise la memoria de la otra.
_MEMORY_PATH = os.path.join(_LOGS_DIR, f"ProjectsPanel_TimelineMemory_{os.getpid()}.json")
_LOG_PATH = os.path.join(_LOGS_DIR, "DebugPy_TimelineMemory.log")
# Ultimo timeline de cada proyecto. A diferencia de la memoria de vista, este
# archivo NO es por sesion: sobrevive a reabrir NKS. Vive en logs/ porque guarda
# nombres reales de proyectos y esa carpeta no se versiona en ningun repo.
_LAST_SEQUENCES_PATH = os.path.join(_LOGS_DIR, "ProjectsPanel_LastTimelines.json")
# Vista de cada timeline (zoom, scroll horizontal, playhead). Persistente como el
# anterior y con la misma clave de proyecto sin version, mas el nombre de la
# secuencia: todas las versiones de un proyecto comparten la vista de cada timeline.
_VIEWS_PATH = os.path.join(_LOGS_DIR, "ProjectsPanel_TimelineViews.json")

# Intentos de aplicar el zoom procesando eventos entre cada uno. Con el timeline
# recien abierto el slider todavia no tiene su rango final y recorta el valor.
ZOOM_SETTLE_TRIES = 8


# =========================
#          LOG
# =========================


def _log(message, level="info"):
    """Escribe al log propio (acumulativo por sesion) y al log del panel."""
    debug_print(f"[Memoria] {message}", level=level)
    try:
        os.makedirs(_LOGS_DIR, exist_ok=True)
        mode = "a" if _log.started or _log_is_this_session() else "w"
        _log.started = True
        with open(_LOG_PATH, mode, encoding="utf-8", newline="\n") as f:
            if mode == "w":
                f.write(f"Sesion NKS PID {os.getpid()} - {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
            f.write(f"[{time.strftime('%H:%M:%S')}] {level.upper()} {message}\n")
    except Exception:
        pass


_log.started = False


def _log_is_this_session():
    """
    True si el log ya es de este proceso de NKS. El log se reinicia una vez por
    sesion: la primera linea lleva el PID, asi que un reimport del modulo sigue
    escribiendo al final en vez de pisarlo.
    """
    try:
        with open(_LOG_PATH, "r", encoding="utf-8") as f:
            return f"PID {os.getpid()} " in f.readline()
    except Exception:
        return False


# =========================
#       PERSISTENCIA
# =========================


def _empty_memory():
    # Solo el ultimo timeline de cada contexto: las vistas viven en _VIEWS_PATH.
    return {"pid": os.getpid(), "contexts": {}}


def _load():
    try:
        with open(_MEMORY_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return _empty_memory()
    except Exception as e:
        _log(f"No se pudo leer {_MEMORY_PATH}: {e}", level="warning")
        return _empty_memory()


def _save(data):
    try:
        os.makedirs(_LOGS_DIR, exist_ok=True)
        with open(_MEMORY_PATH, "w", encoding="utf-8", newline="\n") as f:
            json.dump(data, f, indent=2)
        return True
    except Exception as e:
        _log(f"No se pudo escribir {_MEMORY_PATH}: {e}", level="error")
        return False


def _load_views():
    try:
        with open(_VIEWS_PATH, "r", encoding="utf-8") as f:
            views = json.load(f)
        # Las versiones anteriores a la v1.08 guardaban el cuadro de un viewer vacio.
        for state in views.values():
            if isinstance(state, dict):
                state["playhead"] = valid_frame(state.get("playhead"))
        return views
    except FileNotFoundError:
        return {}
    except Exception as e:
        _log(f"No se pudo leer {_VIEWS_PATH}: {e}", level="warning")
        return {}


def _save_view(key, state):
    """
    Relee el archivo antes de escribir: con dos NKS abiertos, cada uno solo pisa
    las vistas que toco, no las que guardo el otro.
    """
    try:
        views = _load_views()
        views[key] = state
        os.makedirs(_LOGS_DIR, exist_ok=True)
        with open(_VIEWS_PATH, "w", encoding="utf-8", newline="\n") as f:
            json.dump(views, f, indent=2)
        return True
    except Exception as e:
        _log(f"No se pudo escribir {_VIEWS_PATH}: {e}", level="error")
        return False


def _norm_path(path):
    return os.path.normcase(os.path.normpath(path or ""))


def _sequence_key(seq):
    """
    Clave de la vista de una secuencia: proyecto SIN version + nombre de la
    secuencia. El 101 de PROJA_SUP_v032 y el de v033 comparten vista.
    """
    try:
        return f"{_project_family_key(seq.project())}::{seq.name()}"
    except Exception:
        return None


# =========================
#     CONTROLES DE VISTA
# =========================


def _live_children(parent, qt_class):
    """
    Hijos directos de `parent` del tipo pedido y VIVOS en C++.

    Devuelve (vivos, muertos). Un wrapper de PySide puede seguir apuntando a un
    widget que Hiero ya destruyo: usarlo tira "Internal C++ object already
    deleted", que es justo lo que rompia el guardado en v1.00.
    """
    alive, dead = [], 0
    try:
        candidates = without_gc(parent.children)
    except Exception:
        candidates = []
    for child in candidates:
        if not isinstance(child, qt_class):
            continue
        if is_widget_alive(child):
            alive.append(child)
        else:
            dead += 1
    if not alive:
        # Respaldo: busqueda recursiva, tambien filtrando muertos
        try:
            for child in without_gc(parent.findChildren, qt_class):
                if is_widget_alive(child):
                    alive.append(child)
                else:
                    dead += 1
        except Exception:
            pass
    return alive, dead


def _find_view_controls(timeline_editor):
    """
    Devuelve {"zoom", "scroll_h", "scroll_v"} con los widgets vivos que se
    encontraron (los que no, quedan en None) y registra cada paso en el log.

    Recorrido de LGA_NKS_Timeline_Refresh_Wrap y LGA_NKS_ScrollTo_TopTrack:
    ventana -> QSplitter -> QWidget -> QAbstractScrollArea. Hiero no expone el
    zoom del timeline por API; el slider del contenedor horizontal es el zoom.
    """
    controls = {"zoom": None, "scroll_h": None, "scroll_v": None}
    try:
        window = timeline_editor.window()
        if not is_widget_alive(window):
            _log("Controles: la ventana del timeline esta muerta", level="warning")
            return controls

        splitters, _ = _live_children(window, QtWidgets.QSplitter)
        if not splitters:
            _log(f"Controles: sin QSplitter vivo en '{window.objectName()}'", level="warning")
            return controls

        view = None
        for child in without_gc(splitters[0].children):
            if not isinstance(child, QtWidgets.QWidget) or not is_widget_alive(child):
                continue
            areas, _ = _live_children(child, QtWidgets.QAbstractScrollArea)
            if areas:
                view = areas[0]
                break
        if view is None:
            _log("Controles: sin TimelineView (QAbstractScrollArea) vivo", level="warning")
            return controls

        containers = {}
        for child in without_gc(view.children):
            if is_widget_alive(child):
                containers[child.objectName()] = child
        h_container = containers.get("qt_scrollarea_hcontainer")
        v_container = containers.get("qt_scrollarea_vcontainer")

        report = [f"ventana='{window.objectName()}'"]
        if h_container is not None:
            sliders, dead_sliders = _live_children(h_container, QtWidgets.QSlider)
            h_bars, dead_h = _live_children(h_container, QtWidgets.QScrollBar)
            controls["zoom"] = sliders[0] if sliders else None
            controls["scroll_h"] = h_bars[0] if h_bars else None
            report.append(f"sliders vivos={len(sliders)} muertos={dead_sliders}")
            report.append(f"scroll_h vivos={len(h_bars)} muertos={dead_h}")
        else:
            report.append("sin hcontainer")
        if v_container is not None:
            v_bars, dead_v = _live_children(v_container, QtWidgets.QScrollBar)
            controls["scroll_v"] = v_bars[0] if v_bars else None
            report.append(f"scroll_v vivos={len(v_bars)} muertos={dead_v}")
        else:
            report.append("sin vcontainer")
        _log("Controles: " + " | ".join(report))
    except Exception as e:
        _log(f"Controles: error recorriendo el TimelineView: {e}", level="error")
    return controls


def _read_value(widget, label):
    if widget is None:
        return None
    try:
        return widget.value()
    except Exception as e:
        _log(f"No se pudo leer {label}: {e}", level="warning")
        return None


def _write_value(widget, value, label):
    """Aplica `value` y devuelve el valor que quedo, o None si no se pudo."""
    if widget is None or value is None:
        return None
    try:
        if not is_widget_alive(widget):
            _log(f"No se aplico {label}: el widget murio", level="warning")
            return None
        widget.setValue(int(value))
        return widget.value()
    except Exception as e:
        _log(f"No se pudo aplicar {label}={value}: {e}", level="warning")
        return None


def _apply_zoom(slider, value):
    """Aplica el zoom y reintenta procesando eventos hasta que el slider lo acepta."""
    result = None
    for attempt in range(1, ZOOM_SETTLE_TRIES + 1):
        result = _write_value(slider, value, "zoom")
        QtCore.QCoreApplication.processEvents()
        if result is None or not is_widget_alive(slider):
            return result
        result = slider.value()
        if result == int(value):
            if attempt > 1:
                _log(f"Zoom {value} aceptado en el intento {attempt}")
            return result
    _log(
        f"Zoom {value} no se asento tras {ZOOM_SETTLE_TRIES} intentos: quedo {result} "
        f"(rango del slider {slider.minimum()}..{slider.maximum()})",
        level="warning",
    )
    return result


# =========================
#       API DEL PANEL
# =========================


def has_view(seq):
    """True si hay una vista guardada para `seq`."""
    key = _sequence_key(seq) if seq else None
    return bool(key and _load_views().get(key))


def has_playhead(seq):
    """True si la vista guardada de `seq` trae un playhead usable."""
    key = _sequence_key(seq) if seq else None
    state = _load_views().get(key) if key else None
    return bool(state) and state["playhead"] is not None


def capture_active(has_viewer=None):
    """
    Guarda la vista del timeline activo. Llamar ANTES de destruirlo.

    has_viewer: si hay algun viewer abierto, para no buscarlo de nuevo. Sin ninguno
    queda el playhead que hubiera.
    """
    try:
        seq = hiero.ui.activeSequence()
        # Un Ctrl+Z puede sacar del proyecto al timeline abierto: sigue en
        # pantalla, pero getTimelineEditor() sobre el cierra NKS 16 y 17.
        if seq and seq.project() is None:
            seq = None
        editor = hiero.ui.getTimelineEditor(seq) if seq else None
    except Exception as e:
        _log(f"Guardar: no se pudo leer la secuencia activa: {e}", level="error")
        return False
    key = _sequence_key(seq) if seq else None
    if not key:
        _log("Guardar: no hay secuencia activa")
        return False

    state = {"playhead": None, "zoom": None, "scroll_h": None}

    # Playhead primero y por separado: no depende de los widgets del timeline
    try:
        if has_viewer is None:
            has_viewer = bool(open_viewers())
        viewer = hiero.ui.currentViewer() if has_viewer else None
        state["playhead"] = valid_frame(viewer.time()) if viewer else None
    except Exception as e:
        _log(f"Guardar: no se pudo leer el playhead: {e}", level="warning")
    if state["playhead"] is None:
        state["playhead"] = (_load_views().get(key) or {}).get("playhead")
        _log(f"Guardar: el viewer no da un cuadro valido, queda {state['playhead']}", level="warning")

    if editor:
        controls = _find_view_controls(editor)
        # El scroll vertical no se guarda: el switch siempre vuelve al top track.
        for name in ("zoom", "scroll_h"):
            state[name] = _read_value(controls.get(name), name)
    else:
        _log(f"Guardar: '{key}' no tiene TimelineEditor", level="warning")

    if _save_view(key, state):
        _log(f"GUARDADO '{key}': {state}")
    return True


def restore_view(seq, attempt="principal"):
    """
    Aplica la vista guardada de `seq`, si la hay. Devuelve True si aplico algo.

    El zoom va primero: cambia el rango del scroll horizontal, y un scroll
    aplicado antes quedaria recortado al rango viejo.
    """
    key = _sequence_key(seq) if seq else None
    state = _load_views().get(key) if key else None
    if not state:
        _log(f"Restaurar ({attempt}): sin vista guardada para '{key}'")
        return False

    applied = {}
    editor = hiero.ui.getTimelineEditor(seq)
    controls = _find_view_controls(editor) if editor else {}
    if controls.get("zoom") is not None and state.get("zoom") is not None:
        applied["zoom"] = _apply_zoom(controls["zoom"], state["zoom"])
    applied["scroll_h"] = _write_value(controls.get("scroll_h"), state.get("scroll_h"), "scroll_h")

    try:
        viewer = hiero.ui.currentViewer()
        if viewer and state.get("playhead") is not None:
            viewer.setTime(int(state["playhead"]))
            applied["playhead"] = viewer.time()
    except Exception as e:
        _log(f"Restaurar ({attempt}): no se pudo aplicar el playhead: {e}", level="warning")

    _log(f"RESTAURADO ({attempt}) '{key}': pedido={state} | quedo={applied}")
    return True


# =========================
#  ULTIMO TIMELINE POR PROYECTO (persistente)
# =========================


def _project_family_key(project):
    """
    Clave de un proyecto que vale para TODAS sus versiones: carpeta del .hrox +
    nombre base sin version (PROJA_SUP_v032 y PROJA_SUP_v033 dan la misma).
    La carpeta separa ademas studio de client, que viven en roots distintos.
    """
    path = project.path()
    base = None
    try:
        from LGA_NKS_CheckProjectVersions import obtener_nombre_base_proyecto

        base = obtener_nombre_base_proyecto(path)
    except Exception:
        base = None
    if not base:
        stem = os.path.splitext(os.path.basename(path))[0]
        base = stem.rsplit("_v", 1)[0] if "_v" in stem.lower() else stem
    return f"{_norm_path(os.path.dirname(path))}::{str(base).lower()}"


def _load_last_sequences():
    try:
        with open(_LAST_SEQUENCES_PATH, "r", encoding="utf-8") as f:
            return json.load(f)
    except FileNotFoundError:
        return {}
    except Exception as e:
        _log(f"No se pudo leer {_LAST_SEQUENCES_PATH}: {e}", level="warning")
        return {}


def remember_last_sequence(seq):
    """Anota `seq` como el ultimo timeline usado en su proyecto (todas las versiones)."""
    try:
        key = _project_family_key(seq.project())
        data = _load_last_sequences()
        if data.get(key) == seq.name():
            return True
        data[key] = seq.name()
        os.makedirs(_LOGS_DIR, exist_ok=True)
        with open(_LAST_SEQUENCES_PATH, "w", encoding="utf-8", newline="\n") as f:
            json.dump(data, f, indent=2)
        _log(f"Ultimo timeline de '{key}': {seq.name()}")
        return True
    except Exception as e:
        _log(f"No se pudo anotar el ultimo timeline: {e}", level="warning")
        return False


def recall_last_sequence(project):
    """
    Nombre del ultimo timeline usado en el proyecto, si existe en ESTA version.
    Devuelve None si no hay nada anotado o si la secuencia no esta en el .hrox.
    """
    try:
        key = _project_family_key(project)
        name = _load_last_sequences().get(key)
        if not name:
            _log(f"Post-apertura: sin ultimo timeline anotado para '{key}'")
            return None
        if any(s.name() == name for s in project.sequences()):
            _log(f"Post-apertura: ultimo timeline de '{key}' = {name}")
            return name
        _log(f"Post-apertura: '{name}' anotado para '{key}' no existe en esta version")
    except Exception as e:
        _log(f"Post-apertura: no se pudo leer el ultimo timeline: {e}", level="warning")
    return None


def carry_over(project, old_name, new_name, renamed=False):
    """
    La vista guardada de `old_name` pasa a valer tambien para `new_name`.

    La entrada vieja no se borra: la clave no lleva la version del proyecto y
    los .hrox anteriores siguen teniendo el nombre viejo, igual que un Ctrl+Z
    del rename. Con renamed=True, el ultimo timeline del proyecto y el de cada
    contexto que apuntaban a `old_name` pasan al nombre nuevo.
    """
    try:
        family = _project_family_key(project)
        view = _load_views().get(f"{family}::{old_name}")
        if view:
            _save_view(f"{family}::{new_name}", view)
        if renamed:
            last = _load_last_sequences()
            if last.get(family) == old_name:
                last[family] = new_name
                with open(_LAST_SEQUENCES_PATH, "w", encoding="utf-8", newline="\n") as f:
                    json.dump(last, f, indent=2)
            data, path = _load(), _norm_path(project.path())
            entries = [e for e in data["contexts"].values()
                       if e.get("project_path") == path and e.get("sequence") == old_name]
            for entry in entries:
                entry["sequence"] = new_name
            if entries:
                _save(data)
        _log(f"'{old_name}' -> '{new_name}' | vista={bool(view)} | rename={renamed}")
    except Exception as e:
        _log(f"No se pudo llevar la memoria de '{old_name}' a '{new_name}': {e}", level="warning")


def _belongs_to_active_context(project_path):
    """True si ese .hrox cuelga de la raiz del contexto activo, como los de la lista."""
    from LGA_Projects_Panel_ScanProjects import get_base_scan_path, is_path_under_root

    return is_path_under_root(project_path, get_base_scan_path())


def remember_context(mode):
    """
    Guarda el timeline activo como el ultimo del contexto `mode`, con su vista.
    `mode` es el contexto activo: se llama antes de cambiarlo.
    """
    try:
        seq = hiero.ui.activeSequence()
    except Exception:
        seq = None
    if not seq:
        _log(f"Contexto '{mode}': no hay timeline activo para recordar")
        return False
    capture_active()
    if not _belongs_to_active_context(seq.project().path()):
        _log(f"Contexto '{mode}': el timeline activo es de otro contexto, no se recuerda")
        return False
    data = _load()
    data["contexts"][mode] = {
        "project_path": _norm_path(seq.project().path()),
        "sequence": seq.name(),
    }
    _save(data)
    _log(f"Contexto '{mode}' recordado: {data['contexts'][mode]}")
    return True


def recall_context(mode):
    """
    Devuelve (proyecto, nombre_secuencia) del ultimo timeline del contexto
    `mode`, o None si no hay nada guardado o ese proyecto ya no esta abierto.
    `mode` es el contexto activo: se llama despues de cambiarlo.
    """
    entry = _load()["contexts"].get(mode)
    if not entry:
        _log(f"Contexto '{mode}': nada guardado, el timeline queda donde esta")
        return None
    if not _belongs_to_active_context(entry["project_path"]):
        # Lo pudo anotar una version anterior, antes de reimportar el panel.
        _log(f"Contexto '{mode}': {entry} es de otro contexto", level="warning")
        return None

    for project in hiero.core.projects():
        try:
            if _norm_path(project.path()) != entry["project_path"]:
                continue
            if any(s.name() == entry["sequence"] for s in project.sequences()):
                _log(f"Contexto '{mode}': vuelta a {entry}")
                return project, entry["sequence"]
        except Exception:
            continue
    _log(f"Contexto '{mode}': {entry} ya no esta abierto", level="warning")
    return None
