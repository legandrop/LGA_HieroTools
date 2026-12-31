"""
____________________________________________________________________

  LGA_NKS_Timeline_Refresh_Wrap v1.51 | Lega

  Wrapper que ejecuta una secuencia de scripts para refrescar el timeline manteniendo el nivel de zoom original:

  1. Elimina tracks con tag icon 'icons:NukeVFX.png' del timeline activo
  2. Extiende los efectos de BurnIn hasta el último clip visible con imagen
  3. Captura el estado actual del timeline (zoom y scroll)
  4. Limpia el cache de reproducción (deshabilitado por el momento)
  5. Refresca el timeline
  6. Ajusta el tamaño de la ventana
  7. Scrollea al track superior
  8. Restaura el estado original (dos intentos) usando los valores exactos del slider y scrollbar

  v1.51: El viewer y el timeline viejos se cierran solo si se abrio uno nuevo, y nunca
         uno con el nombre del nuevo. Si el viewer activo no muestra el timeline
         activo (el de un clip, por ejemplo) avisa y no toca nada. Durante otro
         cambio de timeline se ignora.
  v1.50: Las busquedas de widgets de Hiero pausan el recolector de Python
         (without_gc): si corria en el medio podia cerrar Nuke Studio.
  v1.49: Sin ningun viewer abierto avisa y no toca nada: currentViewer() creaba uno
         vacio, el timeline no se reabria y se cerraba el que estaba. El congelado
         pasa a LGA_NKS_TimelineChange.
  v1.48: Las esperas fijas (230 ms) pasan a esperar que la vista se asiente, con el
         mismo tope. Se va el analisis previo al cierre, que solo escribia en el
         log, y la ventana principal no repinta durante el refresh.
  v1.47: El Media Spreadsheet se cierra desde LGA_NKS_Timeline_Refresh, con el
         viewer ya leido: cerrarlo antes impedia reabrir el timeline.
  v1.46: Se frena la reproduccion antes de empezar: cerrar el Media Spreadsheet
         con un visor reproduciendo congelaba NKS unos 20 segundos.
  v1.45: _stop_previous_listener() en setup_debug_logging() guardando el
         QueueListener en logger._lga_queue_listener.
  v1.44: Cierra spreadsheets antes de reconstruir el timeline y aplica al final
         el orden, anchos, ocultamiento y orden por Clip del módulo compartido.
  v1.43: Se deja de barrer QApplication.allWidgets() a pelo. Esa lista trae wrappers
         de widgets que Qt ya destruyo del lado C++, y leerles el metaObject() lee
         el heap. Ahora se itera con iter_live_widgets() y se revalida con
         is_widget_alive() antes de cada deleteLater().
  v1.42: Sistema A de logging — solo archivo, sin consola. Wirea set_debug_handler en
         PreCleanup y ScrollToTopTrack para que usen el mismo logger.
  v1.41: Agregado pre-cleanup del timeline antes del refresh.
         Elimina tracks con tag icon 'icons:NukeVFX.png' y extiende BurnIn hasta el último clip visible.
  v1.40: Implementado cierre simultáneo de viewers + timelines para mantener equilibrio delicado de Hiero
____________________________________________________________________
"""

import hiero.core
import hiero.ui
import os
import importlib.util
import logging
import queue
from logging.handlers import QueueHandler, QueueListener
from LGA_NKS_Shared import LGA_NKS_MediaSpreadsheetColumns as spreadsheet_columns
from LGA_NKS_Shared.LGA_NKS_StopPlayback import stop_all_viewers
from LGA_NKS_Shared.LGA_NKS_TimelineChange import in_progress, timeline_change
from LGA_NKS_Shared.LGA_QtAdapter_HieroTools import (
    QtWidgets,
    QtCore,
    is_widget_alive,
    without_gc,
)
from LGA_NKS_Shared.LGA_NKS_HostWindows import VIEWER, find_host_windows, open_viewers
import time

DEBUG = True
DEBUG_CONSOLE = False
DEBUG_LOG = True

script_start_time = None
debug_log_listener = None


class RelativeTimeFormatter(logging.Formatter):
    def format(self, record):
        global script_start_time
        if script_start_time is None:
            script_start_time = record.created
        record.relative_time = f"{record.created - script_start_time:.3f}s"
        return super().format(record)


def setup_debug_logging(script_name="TimelineRefreshWrap"):
    global debug_log_listener

    log_file_path = os.path.join(
        os.path.dirname(__file__), "..", "logs", f"debugPy_{script_name}.log"
    )
    os.makedirs(os.path.dirname(log_file_path), exist_ok=True)

    try:
        with open(log_file_path, "w", encoding="utf-8") as f:
            f.write(f"Fecha: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
    except Exception:
        pass

    logger = logging.getLogger(f"{script_name.lower()}_logger")
    logger.setLevel(logging.DEBUG)
    logger.propagate = False

    if logger.handlers:
        logger.handlers.clear()

    file_handler = logging.FileHandler(log_file_path, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(RelativeTimeFormatter("[%(relative_time)s] %(message)s"))

    log_queue = queue.Queue()
    queue_handler = QueueHandler(log_queue)
    queue_handler.setLevel(logging.DEBUG)
    logger.addHandler(queue_handler)

    _stop_previous_listener(logger, debug_log_listener)

    debug_log_listener = QueueListener(log_queue, file_handler, respect_handler_level=True)
    debug_log_listener.daemon = True
    debug_log_listener.start()
    logger._lga_queue_listener = debug_log_listener

    return logger


def _stop_previous_listener(logger, local_listener=None):
    """Detiene el QueueListener anterior de este logger y cierra sus handlers."""
    for listener in (getattr(logger, "_lga_queue_listener", None), local_listener):
        if listener is None:
            continue
        try:
            listener.stop()
        except Exception:
            pass
        for handler in getattr(listener, "handlers", ()) or ():
            try:
                handler.close()
            except Exception:
                pass
    try:
        logger._lga_queue_listener = None
    except Exception:
        pass


debug_logger = setup_debug_logging(script_name="TimelineRefreshWrap")


def debug_print(*message, level="info"):
    global script_start_time
    msg = " ".join(str(arg) for arg in message)

    if DEBUG and DEBUG_LOG:
        if script_start_time is None:
            script_start_time = time.time()
        if level == "debug":
            debug_logger.debug(msg)
        elif level == "warning":
            debug_logger.warning(msg)
        elif level == "error":
            debug_logger.error(msg)
        else:
            debug_logger.info(msg)

    if DEBUG and DEBUG_CONSOLE:
        if script_start_time is None:
            script_start_time = time.time()
        print(f"[{time.time() - script_start_time:.3f}s] {msg}")

def get_timeline_state(timeline_editor=None):
    """
    Obtiene el estado actual del timeline.
    Si timeline_editor es None, usa activeSequence() como fallback.
    """
    try:
        if timeline_editor is None:
            t = hiero.ui.getTimelineEditor(hiero.ui.activeSequence())
        else:
            t = timeline_editor
        if not t:
            return None
            
        # Buscar el QSplitter primero
        splitter = None
        for child in without_gc(t.window().children):
            if isinstance(child, QtWidgets.QSplitter):
                splitter = child
                break
                
        if not splitter:
            debug_print("No se pudo encontrar el QSplitter")
            return None
            
        # Buscar el TimelineView dentro del primer widget del QSplitter
        timeline_view = None
        for child in without_gc(splitter.children):
            if isinstance(child, QtWidgets.QWidget):
                for subchild in without_gc(child.children):
                    if isinstance(subchild, QtWidgets.QAbstractScrollArea):
                        timeline_view = subchild
                        break
                if timeline_view:
                    break
                    
        if not timeline_view:
            debug_print("No se pudo encontrar el TimelineView")
            return None
            
        # Buscar viewport y h_container por nombre
        viewport = None
        h_container = None
        for child in without_gc(timeline_view.children):
            if hasattr(child, 'objectName'):
                if child.objectName() == "qt_scrollarea_viewport":
                    viewport = child
                elif child.objectName() == "qt_scrollarea_hcontainer":
                    h_container = child
        
        if not all([viewport, h_container]):
            debug_print("No se pudieron encontrar todos los widgets necesarios")
            return None
            
        # Obtener scrollbar y slider
        h_scrollbar = without_gc(h_container.children)[0]  # QScrollBar
        h_slider = without_gc(h_container.children)[2]     # QSlider
        
        viewport_width = viewport.width()
        scrollbar_range = h_scrollbar.maximum() - h_scrollbar.minimum() + h_scrollbar.pageStep()
        zoom_factor = viewport_width / scrollbar_range
        
        state = {
            'scroll_value': h_scrollbar.value(),
            'scroll_min': h_scrollbar.minimum(),
            'scroll_max': h_scrollbar.maximum(),
            'page_step': h_scrollbar.pageStep(),
            'viewport_width': viewport_width,
            'zoom_factor': zoom_factor,
            'slider_value': h_slider.value() if hasattr(h_slider, 'value') else None
        }
        
        return state
            
    except Exception as e:
        debug_print(f"Error al obtener el estado del timeline: {e}")
        if DEBUG:
            import traceback
            debug_print(traceback.format_exc())
        
    return None

def restore_timeline_state(state, timeline_editor=None):
    """
    Restaura el estado del timeline usando acceso directo al scrollbar y slider.
    Si timeline_editor es None, usa activeSequence() como fallback.
    """
    try:
        if timeline_editor is None:
            t = hiero.ui.getTimelineEditor(hiero.ui.activeSequence())
        else:
            t = timeline_editor
        if not t:
            return False
            
        # Buscar el QSplitter primero
        splitter = None
        for child in without_gc(t.window().children):
            if isinstance(child, QtWidgets.QSplitter):
                splitter = child
                break
                
        if not splitter:
            debug_print("No se pudo encontrar el QSplitter")
            return False
            
        # Buscar el TimelineView dentro del primer widget del QSplitter
        timeline_view = None
        for child in without_gc(splitter.children):
            if isinstance(child, QtWidgets.QWidget):
                for subchild in without_gc(child.children):
                    if isinstance(subchild, QtWidgets.QAbstractScrollArea):
                        timeline_view = subchild
                        break
                if timeline_view:
                    break
                    
        if not timeline_view:
            debug_print("No se pudo encontrar el TimelineView")
            return False
            
        # Buscar viewport y h_container por nombre
        viewport = None
        h_container = None
        for child in without_gc(timeline_view.children):
            if hasattr(child, 'objectName'):
                if child.objectName() == "qt_scrollarea_viewport":
                    viewport = child
                elif child.objectName() == "qt_scrollarea_hcontainer":
                    h_container = child
        
        if not all([viewport, h_container]):
            debug_print("No se pudieron encontrar todos los widgets necesarios")
            return False
            
        # Obtener scrollbar y slider
        h_scrollbar = without_gc(h_container.children)[0]  # QScrollBar
        h_slider = without_gc(h_container.children)[2]     # QSlider
        
        debug_print("\nRestaurando estado del timeline...")
        debug_print(f"Usando scrollbar y slider para restaurar zoom_factor: {state['zoom_factor']}")
        
        # 1. Primero restaurar el valor del slider
        if state['slider_value'] is not None:
            debug_print(f"Restaurando valor del slider: {state['slider_value']}")
            h_slider.setValue(state['slider_value'])
            QtCore.QCoreApplication.processEvents()
            
            # Verificar estado intermedio
            intermediate_state = get_timeline_state()
            debug_print("\nEstado después de restaurar slider:")
            debug_print(intermediate_state)
        
        # 2. Luego restaurar valores del scrollbar
        debug_print("\nRestaurando valores del scrollbar...")
        h_scrollbar.setPageStep(state['page_step'])
        h_scrollbar.setMaximum(state['scroll_max'])
        h_scrollbar.setMinimum(state['scroll_min'])
        h_scrollbar.setValue(state['scroll_value'])
        
        QtCore.QCoreApplication.processEvents()
        
        # Verificar el estado final
        final_state = get_timeline_state()
        debug_print("\nEstado FINAL después de restaurar:")
        debug_print(final_state)
        
        return True
            
    except Exception as e:
        debug_print(f"Error al restaurar el estado: {e}")
        return False

def get_window_name(host_object):
    """objectName de la ventana de un viewer o un timeline de hiero.ui, o "" si no se puede leer."""
    try:
        return host_object.window().objectName() or ""
    except Exception:
        return ""


def find_and_close_old_viewers_and_timelines_safe(old_viewer_object_name=None, old_timeline_object_name=None):
    """
    Cierra viewers Y timelines viejos de forma SEGURA usando deleteLater() (no close()).
    Mantiene el EQUILIBRIO DELICADO de Hiero cerrando ambos simultáneamente.

    Estrategia basada en investigación: usar metaObject().className() y comparación de objectName.
    Documentación: "cerrar viewers + timelines JUNTOS funciona sin crash"

    Args:
        old_viewer_object_name: objectName del viewer que era activo ANTES del refresh.
        old_timeline_object_name: objectName del timeline que era activo ANTES del refresh.
                                Si se proporcionan, solo cierra los widgets específicos.
                                Si son None, cierra todos los que NO sean los actuales.
    """
    try:
        # Obtener viewers/timelines actualmente activos
        current_viewer = hiero.ui.currentViewer()
        current_viewer_obj_name = ""
        if current_viewer:
            try:
                current_window = current_viewer.window()
                if current_window and hasattr(current_window, 'objectName'):
                    current_viewer_obj_name = current_window.objectName()
            except Exception as e:
                debug_print(f"Error obteniendo current viewer objectName: {e}")

        # Obtener timeline activo
        active_seq = hiero.ui.activeSequence()
        current_timeline_obj_name = ""
        if active_seq:
            try:
                current_timeline = hiero.ui.getTimelineEditor(active_seq)
                if current_timeline:
                    current_window = current_timeline.window()
                    if current_window and hasattr(current_window, 'objectName'):
                        current_timeline_obj_name = current_window.objectName()
            except Exception as e:
                debug_print(f"Error obteniendo current timeline objectName: {e}")

        debug_print(f"\n🔍 Buscando viewers y timelines viejos para cerrar simultáneamente")
        debug_print(f"   Current viewer: {current_viewer_obj_name}")
        debug_print(f"   Current timeline: {current_timeline_obj_name}")

        # Buscar TODOS los widgets usando metaObject().className()
        from LGA_NKS_Shared.LGA_QtAdapter_HieroTools import QtWidgets
        app = QtWidgets.QApplication.instance()
        if not app:
            debug_print("No se pudo obtener la instancia de QApplication")
            return False

        # Qt filtra por nombre: no se crea un wrapper por cada widget del proceso.
        all_widgets = find_host_windows()
        old_viewers_found = 0
        old_timelines_found = 0
        old_viewers_closed = 0
        old_timelines_closed = 0

        # PRIMERA PASADA: Identificar qué cerrar (sin cerrar aún)
        widgets_to_close = []

        for widget in all_widgets:
            try:
                class_name = widget.metaObject().className() if hasattr(widget, 'metaObject') else ""
                obj_name = widget.objectName() if hasattr(widget, 'objectName') else ""

                # Filtrar widgets válidos
                if not obj_name or not obj_name.strip():
                    continue

                should_close = False
                widget_type = ""

                # Identificar VIEWERS
                if "Foundry::Storm::UI::Viewer" in class_name:
                    widget_type = "viewer"
                    if 'contactsheet' in obj_name.lower():
                        continue  # Saltar Contact Sheet

                    if old_viewer_object_name:
                        # Cerrar viewer específico identificado antes del refresh
                        should_close = (obj_name == old_viewer_object_name)
                    else:
                        # Cerrar todos viewers que NO sean currentViewer
                        should_close = (obj_name != current_viewer_obj_name)

                # Identificar TIMELINES
                elif "TimelineEditor" in class_name:
                    widget_type = "timeline"

                    if old_timeline_object_name:
                        # Cerrar timeline específico identificado antes del refresh
                        should_close = (obj_name == old_timeline_object_name)
                    else:
                        # Cerrar todos timelines que NO sean el currentTimeline
                        should_close = (obj_name != current_timeline_obj_name)

                if should_close:
                    widgets_to_close.append({
                        'widget': widget,
                        'object_name': obj_name,
                        'type': widget_type,
                        'window_title': widget.windowTitle() if hasattr(widget, 'windowTitle') else ""
                    })

                    if widget_type == "viewer":
                        old_viewers_found += 1
                    elif widget_type == "timeline":
                        old_timelines_found += 1

            except Exception as e:
                # Ignorar errores en widgets individuales
                continue

        # SEGUNDA PASADA: Cerrar simultáneamente (mantener equilibrio)
        debug_print(f"\n⚖️ CERRANDO SIMULTÁNEAMENTE para mantener equilibrio:")
        debug_print(f"   Viewers a cerrar: {old_viewers_found}")
        debug_print(f"   Timelines a cerrar: {old_timelines_found}")

        for item in widgets_to_close:
            try:
                widget = item['widget']
                # Entre las dos pasadas Qt pudo destruir el widget marcado.
                if not is_widget_alive(widget):
                    continue
                obj_name = item['object_name']
                widget_type = item['type']
                display_name = item['window_title'] or obj_name

                debug_print(f"  🗑️ Cerrando {widget_type}: {display_name} (obj: {obj_name})")

                # Usar deleteLater() - Mantiene el equilibrio del sistema
                widget.deleteLater()

                if widget_type == "viewer":
                    old_viewers_closed += 1
                elif widget_type == "timeline":
                    old_timelines_closed += 1

            except Exception as e:
                debug_print(f"  ❌ Error cerrando {item['type']} {item['object_name']}: {e}")

        # Procesar eventos para que los deleteLater() se ejecuten
        QtCore.QCoreApplication.processEvents()

        debug_print(f"\n📊 RESUMEN DEL CIERRE SIMULTÁNEO:")
        debug_print(f"   ✅ Viewers cerrados: {old_viewers_closed}/{old_viewers_found}")
        debug_print(f"   ✅ Timelines cerrados: {old_timelines_closed}/{old_timelines_found}")
        debug_print(f"   ⚖️ Equilibrio mantenido: {old_viewers_closed + old_timelines_closed} widgets cerrados juntos")

        success = (old_viewers_closed + old_timelines_closed) > 0
        if success:
            debug_print(f"   ✅ Cierre simultáneo exitoso - Equilibrio de Hiero mantenido")
        else:
            debug_print(f"   ⚠️ No se encontraron widgets para cerrar")

        return success

    except Exception as e:
        debug_print(f"❌ Error en find_and_close_old_viewers_and_timelines_safe: {e}")
        import traceback
        debug_print(traceback.format_exc())
        return False

def wait_until_settled(read, timeout, label):
    """
    Procesa eventos hasta que read() da dos veces seguidas el mismo valor.

    Reemplaza esperas fijas: timeout, en segundos, es lo que duraba cada una, asi
    que nunca espera mas que antes. None no cuenta como valor.
    """
    limit = time.perf_counter() + timeout
    previous = None
    while True:
        QtCore.QCoreApplication.processEvents()
        current = read()
        if current is not None and current == previous:
            return True
        if time.perf_counter() >= limit:
            debug_print(f"{label}: no se asento en {timeout:.3f}s")
            return False
        previous = current
        QtCore.QThread.msleep(1)


def get_refreshed_view(timeline_editor):
    """Zoom y scroll del timeline nuevo mas el viewer activo, para comparar."""
    state = get_timeline_state(timeline_editor)
    if state is None:
        return None
    try:
        viewer = hiero.ui.currentViewer()
        return state, viewer.window().objectName() if viewer else ""
    except Exception as e:
        debug_print(f"Error leyendo el viewer activo: {e}")
        return None


def import_script(script_name):
    """
    Importa un script desde la carpeta privada del panel y, si no existe,
    hace fallback a los shareds globales.
    """
    candidate_paths = [
        os.path.join(os.path.dirname(__file__), script_name + '.py'),
        os.path.join(
            os.path.dirname(os.path.dirname(__file__)),
            "LGA_NKS_Shared",
            script_name + '.py',
        ),
    ]
    for script_path in candidate_paths:
        if os.path.exists(script_path):
            spec = importlib.util.spec_from_file_location(script_name, script_path)
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            return module

    debug_print(f"Script no encontrado: {candidate_paths[0]}")
    return None

def main():
    """
    Refresca con el repintado de la ventana principal congelado, igual que el
    cambio de timeline: se ve solo el estado final.
    """
    # Antes que nada: en medio de otro cambio puede no haber viewer, y el aviso seria falso.
    if in_progress():
        debug_print("Hay un cambio de timeline en curso: se ignora")
        return
    try:
        viewers = find_host_windows(VIEWER)
    except Exception as e:
        debug_print(f"No se pudieron buscar los viewers: {e}")
        viewers = None
    if viewers is not None and not open_viewers(viewers):
        _warn("There is no viewer open. Open the timeline in a viewer and try again.")
        return
    if not active_viewer_shows_active_sequence():
        _warn("The active viewer isn't showing the active timeline. Click the timeline's viewer and try again.")
        return
    with timeline_change(debug_print):
        reopened = _refresh(viewers)
    if reopened is False:
        _warn("The timeline couldn't be reopened. The one you had is still open.")


def _warn(text):
    from LGA_NKS_Shared.LGA_NKS_MessageBox import show_warning

    debug_print(f"Aviso: {text}")
    show_warning(None, "TL Refresh", text)


def active_viewer_shows_active_sequence():
    """
    El refresh reabre la secuencia del viewer activo y cierra el timeline activo:
    si no son la misma, cerraria uno que no reabrio.
    """
    try:
        shown = hiero.ui.currentViewer().player().sequence()
        active = hiero.ui.activeSequence()
        if shown is None or active is None:
            return False
        return bool(shown == active or shown.guid() == active.guid())
    except Exception as e:
        debug_print(f"No se pudo comparar el viewer con el timeline: {e}")
        return False


def _refresh(viewers=None):
    """
    Función principal que coordina la ejecución de todos los scripts

    viewers: resultado reciente de find_host_windows(VIEWER), para no buscar de nuevo.
    Devuelve False si el timeline no se pudo reabrir; en ese caso no cierra nada.
    """
    try:
        start_total = time.time()
        stop_all_viewers(debug_print, viewers)

        # 1. Limpieza previa del timeline actual
        start_time = time.time()
        precleanup_module = import_script('LGA_NKS_Timeline_PreCleanup')
        if precleanup_module:
            if hasattr(precleanup_module, 'set_debug_handler'):
                precleanup_module.set_debug_handler(debug_print)
            try:
                precleanup_result = precleanup_module.main()
                debug_print(f"Resultado pre-cleanup: {precleanup_result}")
            except Exception as e:
                debug_print(f"Error ejecutando pre-cleanup: {e}")
        else:
            debug_print("No se pudo importar LGA_NKS_Timeline_PreCleanup.")
        debug_print(f"Tiempo ejecutando pre-cleanup: {time.time() - start_time:.3f} segundos")
        
        # 2. Capturar estado inicial
        start_time = time.time()
        original_state = get_timeline_state()
        if original_state is None:
            debug_print("No se pudo capturar el estado inicial del timeline.")
            return
        debug_print("\nEstado INICIAL:")
        debug_print(original_state)
        debug_print(f"Tiempo capturando estado inicial: {time.time() - start_time:.3f} segundos")

        # 3. Ejecutar Clear Cache Playback
        """
        start_time = time.time()
        cache_module = import_script('LGA_NKS_ClearCachePlayback')
        if cache_module:
            cache_module.main()
            QtCore.QThread.msleep(10)
            QtCore.QCoreApplication.processEvents()
        debug_print(f"Tiempo ejecutando clear cache: {time.time() - start_time:.3f} segundos")
        """

        # 4. CAPTURAR VIEWER Y TIMELINE ACTIVOS ANTES del refresh (serán los "viejos")
        old_viewer_object_name = None
        old_timeline_object_name = None

        active_viewer_before = hiero.ui.currentViewer()
        if active_viewer_before:
            try:
                old_viewer_window = active_viewer_before.window()
                if old_viewer_window and hasattr(old_viewer_window, 'objectName'):
                    old_viewer_object_name = old_viewer_window.objectName()
                    debug_print(f"📍 Viewer activo ANTES del refresh: {old_viewer_object_name}")
            except Exception as e:
                debug_print(f"⚠️ No se pudo capturar objectName del viewer activo: {e}")

        # Capturar también el timeline activo antes del refresh
        active_seq_before = hiero.ui.activeSequence()
        if active_seq_before:
            try:
                old_timeline = hiero.ui.getTimelineEditor(active_seq_before)
                if old_timeline:
                    old_timeline_window = old_timeline.window()
                    if old_timeline_window and hasattr(old_timeline_window, 'objectName'):
                        old_timeline_object_name = old_timeline_window.objectName()
                        debug_print(f"📍 Timeline activo ANTES del refresh: {old_timeline_object_name}")
            except Exception as e:
                debug_print(f"⚠️ No se pudo capturar objectName del timeline activo: {e}")

        # 5. Ejecutar refresh y obtener timeline/viewer nuevo
        start_time = time.time()
        refresh_module = import_script('LGA_NKS_Timeline_Refresh')
        new_timeline = None
        new_viewer = None
        sheets_touched = []
        if refresh_module:
            def close_sheets():
                sheets_touched.append(True)
                closed_sheets = spreadsheet_columns.close_for_refresh(playback_stopped=True)
                debug_print(f"Media Spreadsheet: tabs anteriores cerrados={closed_sheets}")

            try:
                result = refresh_module.main(before_open=close_sheets)
            except Exception as e:
                debug_print(f"❌ Error reabriendo el timeline: {e}")
                result = None
            if result and len(result) >= 2:
                new_timeline, new_viewer = result[:2]  # Solo necesitamos timeline y viewer nuevos
                debug_print(f"Timeline nuevo recibido: {hex(id(new_timeline)) if new_timeline else None}")
                debug_print(f"Viewer nuevo recibido: {hex(id(new_viewer)) if new_viewer else None}")
                if len(result) >= 4:
                    debug_print(f"Viewer viejo objectName: {result[2]}")
                    debug_print(f"Timeline viejo objectName: {result[3]}")
            if new_timeline:
                wait_until_settled(lambda: get_timeline_state(new_timeline), 0.01, "Apertura")
        debug_print(f"Tiempo ejecutando refresh timeline: {time.time() - start_time:.3f} segundos")

        # Sin timeline nuevo, el viejo es el unico que hay: no se cierra nada.
        if not new_timeline:
            debug_print("⚠️ El timeline no se reabrió: no se cierra nada")
            if sheets_touched:
                spreadsheet_columns.refresh(active_seq_before)
            return False

        start_time = time.time()
        reduce_module = import_script('LGA_NKS_Reduce_SeqWin')
        if reduce_module:
            reduce_module.main(new_timeline)  # Pasar el timeline nuevo
            wait_until_settled(lambda: get_timeline_state(new_timeline), 0.01, "Reduce")
        debug_print(f"Tiempo ejecutando reduce window: {time.time() - start_time:.3f} segundos")

        start_time = time.time()
        scroll_module = import_script('LGA_NKS_ScrollTo_TopTrack')
        if scroll_module:
            if hasattr(scroll_module, 'set_debug_handler'):
                scroll_module.set_debug_handler(debug_print)
            scroll_module.main(new_timeline)  # Pasar el timeline nuevo
            wait_until_settled(lambda: get_timeline_state(new_timeline), 0.01, "Top track")
        debug_print(f"Tiempo ejecutando scroll to top: {time.time() - start_time:.3f} segundos")

        # 4. Primer intento de restauración usando el timeline nuevo
        start_time = time.time()
        debug_print("\nPrimer intento de restauración...")
        success = restore_timeline_state(original_state, new_timeline)
        debug_print(f"Tiempo primera restauración: {time.time() - start_time:.3f} segundos")
        
        # 5. Segundo intento de restauración usando el timeline nuevo
        start_time = time.time()
        debug_print("\nSegundo intento de restauración...")
        success = restore_timeline_state(original_state, new_timeline)
        debug_print(f"Tiempo segunda restauración: {time.time() - start_time:.3f} segundos")

        # 6. Que la vista restaurada y el viewer nuevo dejen de moverse antes de cerrar
        wait_until_settled(lambda: get_refreshed_view(new_timeline), 0.2, "Vista final")

        # 7. Cerrar JUNTOS el viewer y el timeline viejos: cerrar uno solo crashea Hiero.
        # Nunca el nuevo: Hiero puede reusar la ventana o su nombre. Se compara contra
        # lo que devolvio la apertura, porque la secuencia es la misma en los dos.
        new_timeline_name = get_window_name(new_timeline)
        if old_viewer_object_name in (get_window_name(new_viewer), get_window_name(hiero.ui.currentViewer())):
            debug_print(f"El viewer nuevo se llama igual que el viejo: no se cierra ({old_viewer_object_name})")
            old_viewer_object_name = None
        if not new_timeline_name or old_timeline_object_name == new_timeline_name:
            debug_print(f"El timeline viejo no se distingue del nuevo: no se cierra ({old_timeline_object_name})")
            old_timeline_object_name = None
        if old_viewer_object_name or old_timeline_object_name:
            find_and_close_old_viewers_and_timelines_safe(
                old_viewer_object_name=old_viewer_object_name,
                old_timeline_object_name=old_timeline_object_name
            )
        else:
            debug_print("⚠️ No se identificaron widgets viejos específicos, omitiendo cierre automático")

        # El refresh y sus cierres ya terminaron: el header nuevo queda definitivo.
        adjusted_sheets = spreadsheet_columns.refresh()
        debug_print(f"Media Spreadsheet: vistas ajustadas={adjusted_sheets}")
        debug_print(f"\nTiempo total de operación: {time.time() - start_total:.3f} segundos")

    except Exception as e:
        debug_print(f"Error en Timeline Refresh Wrap: {e}")
        import traceback
        debug_print(traceback.format_exc())

if __name__ == "__main__":
    main()
