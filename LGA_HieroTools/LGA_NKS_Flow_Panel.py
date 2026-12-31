"""
____________________________________________________________________

  LGA_NKS_Flow_Panel v2.74 | Lega

  Panel Rev Status con herramientas de review que interactuan con las tasks de
  Flow Production Tracking descargadas previamente con LGA_NKS_Flow_Downloader.
  Actualizado para ser compatible con ambos sistemas de nomenclatura:
  - PROYECTO_SEQ_SHOT_DESC1_DESC2 (5 bloques con descripción)
  - PROYECTO_SEQ_SHOT (3 bloques simplificado)

  v2.74: El color del Push y Clear Tag se aplican solo si el proyecto sigue abierto, y
         solo a los clips del click que siguen en ese timeline.
  v2.73: Mientras Push hace su chequeo previo, el boton dice "Checking..." y los de
         estado quedan apagados. Un segundo click no lanza otro Push. Clear Tag usa
         los clips del click y sigue corriendo al final.
  v2.72: El undo del Pull lo abre el Pull, cuando hay algo para aplicar.
  v2.71: El boton Pull Status dice en que anda el Pull: Reading... y Applying...
  v2.70: Clear Tag carga su script una vez por click y no una por clip.
  v2.69: El undo del Pull, de Clear Tag y del color del Push se abre en el proyecto
         del timeline (LGA_NKS_ActiveProject) y no en projects()[0].
  v2.68: Antes del Pull se mira la app de cada proyecto del timeline.
         El panel pasa a llamarse Rev Status y su boton, Pull Status.
  v2.67: Flow Pull pone al dia la base local de ShotSync antes de comparar
         (pull_when_updated), con el boton en espera y la interfaz libre.
  v2.66: Los prerequisitos de Pull y Push los chequea cada uno, que sabe de
         que app es cada clip. El panel los chequeaba antes, de mas.
  v2.65: _stop_previous_listener() en setup_debug_logging() guardando el
         QueueListener en logger._lga_queue_listener.
  v2.64: Shot Info (y Shift+T) abre la ventana unica de
         LGA_NKS_ShotInfoOnReview: al costado, reemplaza a la abierta y no
         toma el foco.
  v2.63: Todos los botones de estado tienen tooltip, una linea corta por
         gesto: Click, Shift+Click (solo estados con nota) y, en Rev Dir y
         contexto studio, Ctrl+Alt+Click. Los textos salen de PUSH_TOOLTIPS.
         Se corrige el mojibake de los tooltips de Review Pic y Shot Info.
  v2.62: Ctrl+Alt+Click en Rev Dir escribe la Submission Note del slate de
         entrega (Flow_Push submission_mode). Solo en contexto studio; el
         boton lleva el tooltip que lo explica.
  v2.61: La etiqueta visible pasa de Flow Rev a Flow Review para describir un
         unico flujo de review conectado con Flow.
  v2.60: La etiqueta visible pasa de Flow a Flow Rev y la carpeta privada pasa
         a LGA_NKS_Flow_Rev_Panel_py. Se conservan modulo, clase y objectName
         para mantener compatibles los docks y layouts guardados.
  v2.59: Los carteles de aviso pasan al helper LGA_NKS_MessageBox con el
         estilo del pack.

  v2.58: Techo de luminancia al FONDO de los botones de estado
         (MAX_STATUS_BG_LUMINANCE). El texto es claro y los estados mas
         brillantes lo dejaban ilegible. No se toca el `color` que va al clip
         del timeline: ese sigue siendo el color real del estado.

  v2.57: El estado final `apr` pasa a mostrarse "Delivery Apr": se llamaba
         "Delivery OK", casi identico al "OK for Delivery" del primero de la
         cola. La cola queda pubsh -> check -> apr. Arreglado el clear tag de
         Rev Dir, que comparaba contra "Rev_Dir" y nunca matcheaba.

  v2.56: Se elimina el boton Rev Dir Den. Los botones toman el ORDEN del
         sg_status_list de Flow (revjav antes que revjua) y check pasa a llamarse
         "Delivery Checked", como en Flow.

  v2.55: Los botones de estado salen de LGA_NKS_Flow_Status_Config y se filtran
         por contexto: en Client desaparecen los cuatro reviewers que projb no
         tiene y aparece Rev Prod. Suma OK for Delivery y renombra Approved ->
         Delivery OK y Delivery Ok -> Delivered, como se llaman en Flow.

  v2.54: Despues de un Push exitoso, avisa a ventanas abiertas del Pull para
         actualizar la fila del shot si esta visible en la tabla.
  v2.53: Corrige el QColor del boton Rev Juano para que el Push pinte el clip
         con el mismo #7F4B69 que usa Flow Pull.
  v2.52: Agregado Rev Charly a la lista de botones
  v2.51: Agregado logging a archivo con switches de debug
  v2.50: Actualizado para usar scroll bar cuando es necesario
  v2.49: Actualizado para usar estilos dinámicos con bordes y hover para todos los botones
         Agregado tooltip dinámico para todos los botones
         Optimizado espaciado del layout y dimensiones de botones para mejor UX
  v2.48: Actualizado para usar método centralizado de selección de clips (LGA_NKS_GetClip).
         Ahora usa el Método 2 híbrido (playhead primero, luego selección como fallback)
         para obtener clips del track TRACK_comp_EXR. Soporta selecciones múltiples.
____________________________________________________________________
"""

import hiero.ui
import hiero.core
import sys
import os
import re
import builtins
import logging
import queue
import time
from logging.handlers import QueueHandler, QueueListener
from pathlib import Path
from LGA_NKS_Shared.LGA_QtAdapter_HieroTools import (
    QtWidgets,
    QtGui,
    QtCore,
    is_widget_alive,
)
from LGA_NKS_Shared import LGA_NKS_LocalSync as local_sync
from LGA_NKS_Shared.LGA_NKS_ActiveProject import active_project, clips_by_guid, is_open
from LGA_NKS_Shared.LGA_NKS_ContextProfile import get_context_mode
from LGA_NKS_Shared.LGA_NKS_ContextSwitch import subscribe as subscribe_context_change
from LGA_NKS_Shared.LGA_NKS_Flow_Status_Config import get_push_buttons, is_note_capable
from LGA_NKS_Shared.LGA_NKS_MessageBox import show_warning, show_error
from LGA_NKS_Shared.LGA_NKS_ProjectBackend import resolve_timeline_targets
from LGA_NKS_Shared.LGA_NKS_Slate_Config import (
    SLATE_CONTEXT_MODE,
    SUBMISSION_BUTTON_LABEL,
    TOOLTIPS as SLATE_TOOLTIPS,
)

# Importar utilidades de naming
sys.path.append(str(Path(__file__).parent / "LGA_NKS_Shared"))
from LGA_NKS_Flow_NamingUtils import clean_base_name

# Importar funciones de utilidad de estilos
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "LGA_NKS_Shared"))
from LGA_NKS_Shared.LGA_NKS_StyleUtils import (
    calculate_dynamic_border,
    calculate_dynamic_hover,
    create_tooltip_stylesheet,
    ensure_max_luminance,
)


# Techo de luminancia (0-255) para el FONDO de los botones de estado.
#
# El texto de los botones es #d8d8d8, casi blanco, asi que un fondo muy claro lo
# vuelve ilegible. Los colores vienen de Flow, elegidos para identificar el
# estado y no pensando en que llevan texto claro encima.
#
# OJO: se topea solo el `style` (el fondo del boton). El `color` del mismo
# boton es el QColor que se le pone al clip en el timeline con setColor(), y
# ese tiene que seguir siendo el color real del estado: si se topeara tambien,
# cambiarian los colores de los clips del timeline, que no es el problema que
# se esta arreglando.
#
# Mismo valor y misma funcion que el Assignee Panel, que tiene el mismo caso.
MAX_STATUS_BG_LUMINANCE = 135


# Textos de los tooltips, aparte de los widgets para la futura version bilingue.
# Formato de los demas paneles: una linea por gesto ("Click: ...").
PUSH_TOOLTIPS = {
    "fpt_pull": (
        "Click: trae el estado y la última versión de todos los shots del timeline\n"
        "Shift+Click: solo del shot seleccionado"
    ),
    "review_pic": (
        "Crea un snapshot del viewer y lo guarda con su número de frame para "
        "mandarlo junto con los comentarios"
    ),
    "shot_info": (
        "Muestra la información del shot y los comentarios de las versiones de "
        "la task comp (Shift+T)"
    ),
    "status_click": "Click: cambia el estado de la task",
    "status_shift": "Shift+Click: elegir la versión de la nota",
}


def status_button_tooltip(code, show_submission):
    """Tooltip de un boton de estado: una linea corta por gesto que acepta."""
    lines = [PUSH_TOOLTIPS["status_click"]]
    # Shift+Click solo cambia algo en los estados que piden nota; en el resto
    # hace lo mismo que el Click y no se anuncia.
    if is_note_capable(code):
        lines.append(PUSH_TOOLTIPS["status_shift"])
    if show_submission:
        lines.append(SLATE_TOOLTIPS["rev_dir"])
    return "\n".join(lines)


# Variable global para activar o desactivar los prints
DEBUG = True
DEBUG_CONSOLE = False
DEBUG_LOG = True

script_start_time = None
debug_log_listener = None


class RelativeTimeFormatter(logging.Formatter):
    """Formatter que incluye tiempo relativo desde el inicio del script."""

    def format(self, record):
        global script_start_time
        if script_start_time is None:
            script_start_time = record.created
        relative_time = record.created - script_start_time
        record.relative_time = f"{relative_time:.3f}s"
        return super().format(record)


def setup_debug_logging(script_name="FlowPanel"):
    """Configura el logging para escribir SOLO en archivo."""
    global debug_log_listener

    log_filename = f"DebugPy_{script_name}.log"
    log_file_path = os.path.join(os.path.dirname(__file__), "logs", log_filename)

    os.makedirs(os.path.dirname(log_file_path), exist_ok=True)

    try:
        with open(log_file_path, "w", encoding="utf-8") as f:
            f.write(f"Fecha: {time.strftime('%Y-%m-%d %H:%M:%S')}\n")
    except Exception:
        pass

    logger_name = f"{script_name.lower()}_logger"
    logger = logging.getLogger(logger_name)
    logger.setLevel(logging.DEBUG)
    logger.propagate = False

    if logger.handlers:
        logger.handlers.clear()

    file_handler = logging.FileHandler(log_file_path, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    formatter = RelativeTimeFormatter("[%(relative_time)s] %(message)s")
    file_handler.setFormatter(formatter)

    log_queue = queue.Queue()
    queue_handler = QueueHandler(log_queue)
    queue_handler.setLevel(logging.DEBUG)
    logger.addHandler(queue_handler)

    _stop_previous_listener(logger, debug_log_listener)

    debug_log_listener = QueueListener(
        log_queue, file_handler, respect_handler_level=True
    )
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


debug_logger = setup_debug_logging(script_name="FlowPanel")

# Umbral de solapamiento vertical permitido antes de activar scroll
SCROLL_OVERLAP_THRESHOLD_PX = 6
# Controla visibilidad de la barra de scroll (True = visible cuando corresponde)
SCROLLBAR_VISIBLE = False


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
        relative_time = time.time() - script_start_time
        timestamped_msg = f"[{relative_time:.3f}s] {msg}"
        print(timestamped_msg)


# Clase de botón personalizada que maneja el Shift+Click y el Ctrl+Alt+Click
class CustomButton(QtWidgets.QPushButton):
    def __init__(self, text):
        super(CustomButton, self).__init__(text)
        self._custom_click_handler = None
        self._shift_click_handler = None
        self._ctrl_alt_click_handler = None

    def setCustomClickHandler(self, handler):
        self._custom_click_handler = handler

    def setShiftClickHandler(self, handler):
        self._shift_click_handler = handler

    def setCtrlAltClickHandler(self, handler):
        self._ctrl_alt_click_handler = handler

    def mousePressEvent(self, event):
        if self._custom_click_handler and self._shift_click_handler:
            modifiers = event.modifiers()
            ctrl_alt = QtCore.Qt.ControlModifier | QtCore.Qt.AltModifier
            # Ctrl+Alt va antes que Shift y exige las DOS teclas. En teclados
            # con AltGr, Qt lo reporta como Ctrl+Alt: es el mismo gesto.
            if self._ctrl_alt_click_handler and (modifiers & ctrl_alt) == ctrl_alt:
                self._ctrl_alt_click_handler()
            elif modifiers & QtCore.Qt.ShiftModifier:
                self._shift_click_handler()
            else:
                self._custom_click_handler()
        else:
            super(CustomButton, self).mousePressEvent(event)


class ColorChangeWidget(QtWidgets.QWidget):
    def __init__(self):
        super(ColorChangeWidget, self).__init__()

        self.setObjectName("com.lega.FPTPanel")
        self.setWindowTitle("Rev Status")
        debug_print("=== FlowPanel init ===")

        self.root_layout = QtWidgets.QVBoxLayout()
        self.root_layout.setContentsMargins(0, 0, 0, 0)
        self.root_layout.setSpacing(0)
        self.setLayout(self.root_layout)

        # Scroll area para evitar solapamiento vertical
        self.scroll_area = QtWidgets.QScrollArea()
        self.scroll_area.setFrameShape(QtWidgets.QFrame.NoFrame)
        self.scroll_area.setHorizontalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        self.scroll_area.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
        self.scroll_area.setWidgetResizable(True)
        self.root_layout.addWidget(self.scroll_area)

        self.scroll_widget = QtWidgets.QWidget()
        self.scroll_widget.setSizePolicy(
            QtWidgets.QSizePolicy.Expanding, QtWidgets.QSizePolicy.Preferred
        )
        self.layout = QtWidgets.QGridLayout()  # Usamos QGridLayout
        self.layout.setHorizontalSpacing(6)
        self.layout.setVerticalSpacing(3)
        self.scroll_widget.setLayout(self.layout)
        self.scroll_area.setWidget(self.scroll_widget)

        # Los botones de estado dependen del contexto: los dos sitios de Flow no
        # tienen la misma lista de statuses y empujar uno que no existe falla.
        self.context_mode = get_context_mode()
        self.buttons = self.build_buttons(self.context_mode)
        self._push_waiting = False  # un Push espera su chequeo previo
        self._push_module = None

        self.num_columns = 1  # Inicialmente una columna
        self.button_width_hint = 0
        self.create_buttons()

        # Solo se conecta para el usuario que tiene el switch Studio/Client; para
        # el resto es un no-op y no queda ningun callback vivo.
        subscribe_context_change(self.on_context_changed)

        # Conectar la senal de cambio de tamano del widget al metodo correspondiente
        self.adjust_columns_on_resize()
        self.resizeEvent = self.adjust_columns_on_resize

    def showEvent(self, event):
        super(ColorChangeWidget, self).showEvent(event)
        # Asegurar tamanos reales al mostrarse el panel
        self.adjust_columns_on_resize()
        self.update_scrollbar_policy()

    def build_buttons(self, mode):
        """
        Botones fijos + botones de estado del contexto.

        Los de estado salen de LGA_NKS_Flow_Status_Config, que es la misma fuente
        que usan el push y el conector para traducir el label a codigo de Flow.
        """
        buttons = [
            {
                "name": "Pull Status",
                "color": None,
                "style": "#1f1f1f",
                "action": "fpt_pull",
            },
            {
                "name": "Sho&t Info",
                "color": None,
                "style": "#1f1f1f",
                "action": "shot_info",
                "shortcut": "Shift+T",
            },
            {
                "name": "Review Pic",
                "color": None,
                "style": "#1f1f1f",
                "action": "review_pic",
            },  # Reemplazado Clear Tag
        ]

        for status_button in get_push_buttons(mode):
            color_hex = status_button["color"]
            buttons.append(
                {
                    "name": status_button["label"],
                    "code": status_button["code"],
                    "color": QtGui.QColor(color_hex),
                    "style": color_hex,
                    "action": "color",
                }
            )

        debug_print(
            f"build_buttons: mode={mode} status_buttons={len(buttons) - 3}"
        )
        return buttons

    def on_context_changed(self, mode):
        """Reconstruye los botones de estado al cambiar de contexto."""
        if mode == self.context_mode:
            return
        debug_print(f"Contexto cambiado: {self.context_mode} -> {mode}")
        self.context_mode = mode
        self.buttons = self.build_buttons(mode)
        # El ancho medido corresponde al set de botones anterior; recalcularlo
        # evita que un label mas corto deje columnas de mas.
        self.button_width_hint = 0
        self.create_buttons()
        self.adjust_columns_on_resize()

    def create_buttons(self):
        debug_print("=== create_buttons ===")
        while self.layout.count():
            item = self.layout.takeAt(0)
            widget = item.widget()
            if widget:
                widget.deleteLater()

        self.status_buttons = {}
        max_button_width = 0
        for index, button_info in enumerate(self.buttons):
            name = button_info["name"]
            color = button_info["color"]
            style = button_info["style"]
            action = button_info["action"]

            # Crear un botón personalizado que maneje el Shift+Click
            button = CustomButton(name)

            # Techo de brillo al fondo: el texto es claro y contra un fondo muy
            # claro no se lee. Solo se toca el fondo del boton; `color` sigue
            # siendo el color real del estado que va al clip del timeline.
            style = ensure_max_luminance(style, MAX_STATUS_BG_LUMINANCE)

            # Aplicar estilos dinámicos con bordes, hover y tooltips
            # (derivados del color ya corregido)
            border_color = calculate_dynamic_border(style)
            hover_color = calculate_dynamic_hover(style)

            button_stylesheet = f"""
                QPushButton {{
                    background-color: {style};
                    border: 1px solid {border_color};
                    border-radius: 3px;
                    color: #d8d8d8;
                    padding: 0px 0px;
                    min-height: 20px;
                }}
                QPushButton:hover {{
                    background-color: {hover_color};
                }}
                QPushButton:pressed {{
                    background-color: {style}aa;
                }}
            """

            # Estilos de tooltip: todos los botones del panel llevan tooltip.
            is_submission_button = (
                action == "color" and name == SUBMISSION_BUTTON_LABEL
            )
            has_tooltip = True

            if has_tooltip:
                # Crear un selector único para este botón usando su objectName
                button_object_name = f"button_{index}"
                button.setObjectName(button_object_name)

                # Crear stylesheet de tooltip dinámico
                tooltip_stylesheet = create_tooltip_stylesheet(style)
                # Modificar el tooltip stylesheet para usar el selector del botón
                tooltip_stylesheet = tooltip_stylesheet.replace("QToolTip", f"#{button_object_name} QToolTip")

                # Combinar estilos del botón con estilos de tooltip
                button_stylesheet += tooltip_stylesheet

            button.setStyleSheet(button_stylesheet)
            if action == "color":
                self.status_buttons[name] = button
                button.setCustomClickHandler(self.handle_color_button_click(color, name))
                button.setShiftClickHandler(
                    self.handle_color_button_shift_click(color, name)
                )
                if is_submission_button:
                    button.setCtrlAltClickHandler(
                        self.handle_submission_note_click(color, name)
                    )
                # El Ctrl+Alt+Click solo se anuncia donde funciona (studio): en
                # client el gesto avisa que no existe.
                button.setToolTip(
                    status_button_tooltip(
                        button_info.get("code", ""),
                        is_submission_button
                        and self.context_mode == SLATE_CONTEXT_MODE,
                    )
                )
            elif action == "fpt_pull":
                button.setCustomClickHandler(
                    lambda b=button: self.pull_when_updated(
                        b, lambda: self.run_FPT_pull_with_deselect(b)
                    )
                )
                button.setShiftClickHandler(
                    lambda b=button: self.pull_when_updated(b, lambda: self.run_FPT_pull(b))
                )
                button.setToolTip(PUSH_TOOLTIPS["fpt_pull"])
            elif action == "review_pic":
                button.clicked.connect(self.run_review_pic_script)
                button.setToolTip(PUSH_TOOLTIPS["review_pic"])
            elif action == "shot_info":
                button.clicked.connect(self.run_shot_info_script)
                if "shortcut" in button_info:
                    button.setShortcut(QtGui.QKeySequence(button_info["shortcut"]))
                button.setToolTip(PUSH_TOOLTIPS["shot_info"])

            max_button_width = max(max_button_width, button.sizeHint().width())
            row = index // self.num_columns
            column = index % self.num_columns
            self.layout.addWidget(button, row, column)

        if max_button_width > 0:
            self.button_width_hint = max_button_width
        debug_print(
            f"layout: buttons={len(self.buttons)} cols={self.num_columns} width_hint={self.button_width_hint}px"
        )

        num_rows = (len(self.buttons) + self.num_columns - 1) // self.num_columns
        spacer = QtWidgets.QSpacerItem(
            20, 20, QtWidgets.QSizePolicy.Minimum, QtWidgets.QSizePolicy.Expanding
        )
        self.layout.addItem(spacer, num_rows, 0, 1, self.num_columns)

        self.update_scrollbar_policy()


    def update_scrollbar_policy(self):
        content_height = self.layout.sizeHint().height()
        margins = self.layout.contentsMargins()
        content_height += margins.top() + margins.bottom()

        viewport_height = self.scroll_area.viewport().height()
        if viewport_height <= 0:
            return

        overlap = content_height - viewport_height
        if not SCROLLBAR_VISIBLE:
            self.scroll_area.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
            self.scroll_widget.setMinimumHeight(0)
            debug_print(
                f"scroll: OFF (forced) overlap={overlap}px content={content_height}px viewport={viewport_height}px"
            )
            return

        if overlap > SCROLL_OVERLAP_THRESHOLD_PX:
            self.scroll_area.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarAsNeeded)
            self.scroll_widget.setMinimumHeight(content_height)
            debug_print(
                f"scroll: ON overlap={overlap}px content={content_height}px viewport={viewport_height}px"
            )
        else:
            self.scroll_area.setVerticalScrollBarPolicy(QtCore.Qt.ScrollBarAlwaysOff)
            self.scroll_widget.setMinimumHeight(0)
            debug_print(
                f"scroll: OFF overlap={overlap}px content={content_height}px viewport={viewport_height}px"
            )

    def pull_when_updated(self, button, run_pull):
        """Corre el Pull con la base local al dia.

        Si la base de ShotSync paso su limite, primero se la pone al dia en otro
        hilo, con el boton esperando. Si no se puede o tarda de mas, el Pull
        corre igual con lo que hay y lo dice en sus resultados.
        """
        stale = [
            target
            for target in resolve_timeline_targets()
            if local_sync.needs_update(target, local_sync.PULL_MAX_AGE_SEC)
        ]
        if not stale:
            run_pull()
            return

        text = button.text()

        def waiting():
            if is_widget_alive(button):
                button.setText("Updating...")

        def ready():
            if is_widget_alive(button):
                button.setText(text)
                button.setEnabled(True)
            if is_widget_alive(self):
                run_pull()

        button.setEnabled(False)
        local_sync.request_update(
            local_sync.PULL_MAX_AGE_SEC,
            context=stale[0].mode,
            on_start=waiting,
            on_done=ready,
            by_user=True,
        )

    #### Pull
    def run_FPT_pull_with_deselect(self, button):
        """Click: el Pull de todos los clips."""
        self._run_pull(button, force_all_clips=True)

    def run_FPT_pull(self, button):
        """Shift+Click: el Pull de los clips seleccionados."""
        self._run_pull(button, force_all_clips=False)

    def _run_pull(self, button, force_all_clips):
        """Corre el Pull con el boton diciendo en que anda."""
        # Los prerequisitos y el undo son del Pull, que sabe de que proyecto es el timeline.
        label = button.text()

        def stage(text):
            """El texto del boton; "" es el suyo. Se pinta ya: el Pull no suelta la interfaz."""
            if is_widget_alive(button):
                button.setText(text or label)
                button.repaint()

        stage("Reading...")
        try:
            self._load_pull_module().FPT_Hiero(
                force_all_clips=force_all_clips, stage=stage, undo=True
            )
        except Exception as e:
            debug_print(f"Error al ejecutar el script: {e}")
        finally:
            stage("")

    def _load_pull_module(self):
        """El script del Pull, cargado de nuevo en cada click."""
        import importlib.util

        script_path = os.path.join(
            os.path.dirname(__file__), "LGA_NKS_Flow_Rev_Panel_py", "LGA_NKS_Flow_Pull.py"
        )
        spec = importlib.util.spec_from_file_location("LGA_NKS_Flow_Pull", script_path)
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        return module

    #### Shot info
    def run_shot_info_script(self):
        project = active_project()
        if project:
            project.beginUndo("Run External Script")
            try:
                # Misma ventana unica que Prev/Next Rev y el Flow Pull: al
                # costado, reemplaza a la abierta y no toma el foco.
                from LGA_NKS_Shared.LGA_NKS_ShotInfoOnReview import open_shot_info

                open_shot_info("FlowPanel")
            except Exception as e:
                debug_print(f"Error al abrir Shot Info: {e}")
            finally:
                project.endUndo()

    #### Clear Tag
    @staticmethod
    def selected_clips():
        """(guid de la secuencia, guid de cada clip seleccionado), sin los efectos."""
        seq = hiero.ui.activeSequence()
        if not seq:
            return "", []
        return seq.guid(), [
            item.guid() for item in hiero.ui.getTimelineEditor(seq).selection()
            if not isinstance(item, hiero.core.EffectTrackItem) and hasattr(item, "guid")
        ]

    def clear_tags(self, project, sequence_guid, guids):
        """Borra los tags de los clips que sigan en esa secuencia, en un undo de su proyecto."""
        import importlib.util

        if not is_open(project):
            return
        clips = clips_by_guid(project, sequence_guid, guids)
        project.beginUndo("Run External Script")
        try:
            module = None
            if clips:
                # Se carga una vez por click: el script no guarda nada entre clips.
                script_path = os.path.join(
                    os.path.dirname(__file__),
                    "LGA_NKS_Shared",
                    "LGA_NKS_Delete_ClipTags.py",
                )
                try:
                    spec = importlib.util.spec_from_file_location(
                        "LGA_H_DeleteClipTags", script_path
                    )
                    module = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(module)
                except Exception as e:
                    module = None
                    debug_print(f"No se pudo cargar {script_path}: {e}")
            for item in clips if module is not None else ():
                try:
                    module.delete_tags_from_clip(item)
                except Exception as e:
                    debug_print(
                        f"Error al ejecutar el script para el clip {item}: {e}"
                    )
        finally:
            project.endUndo()

    #### Review Pic - Copiado de ViewerPanel SnapShot
    def run_review_pic_script(self):
        try:
            script_path = os.path.join(
                    os.path.dirname(__file__), "LGA_NKS_Flow_Rev_Panel_py", "LGA_NKS_ReviewPic.py"
            )
            if os.path.exists(script_path):
                import importlib.util

                spec = importlib.util.spec_from_file_location(
                    "LGA_NKS_ReviewPic", script_path
                )
                if spec is not None and spec.loader is not None:
                    module = importlib.util.module_from_spec(spec)
                    spec.loader.exec_module(module)
                    # Llamar a la funcion principal del script
                    module.main()
                    debug_print("Ejecutado LGA_NKS_ReviewPic script.")
            else:
                debug_print(f"Script no encontrado en la ruta: {script_path}")
        except Exception as e:
            debug_print(f"Error al ejecutar el script ReviewPic: {e}")

    #### Push
    # Estados que ademas limpian los tags del clip. Decia "Rev_Dir" con guion
    # bajo pero el boton se llama "Rev Dir" con espacio, asi que nunca matcheaba
    # y Rev Dir jamas limpio tags; con Corrections si funcionaba.
    CLEAR_TAG_BUTTONS = ("Rev Dir", "Corrections")

    def set_push_waiting(self, button_name, waiting):
        """Apaga los botones de estado mientras Push espera su chequeo previo."""
        self._push_waiting = waiting
        if not is_widget_alive(self):
            return
        for name, button in self.status_buttons.items():
            if is_widget_alive(button):
                button.setText("Checking..." if waiting and name == button_name else name)
                button.setEnabled(not waiting)

    def push_waiting(self):
        """Hay un Push esperando. Cubre los botones que se rearman en el medio por un
        cambio de contexto."""
        if self._push_waiting:
            debug_print("Click ignorado: hay un Push esperando su chequeo")
        return self._push_waiting

    def push_and_clear_tags(self, color, button_name, **options):
        """Push y, en los estados que lo piden, Clear Tag al terminar, salga como salga.

        Los clips de Clear Tag son los seleccionados en el click. Si Nuke Studio se
        cierra durante la espera no se borra ningun tag.
        """
        clear = None
        if button_name in self.CLEAR_TAG_BUTTONS:
            project, selected = active_project(), self.selected_clips()
            clear = lambda: self.clear_tags(project, *selected)
        started = self.change_clip_color_and_push_status(
            color, button_name, on_end=clear, **options
        )
        if clear and not started:
            clear()

    def handle_color_button_click(self, color, button_name):
        def button_click_handler(_=None):
            if self.push_waiting():
                return
            confirmation = self.confirm_status_application(button_name)
            if confirmation:
                self.push_and_clear_tags(color, button_name)

        return button_click_handler

    def handle_color_button_shift_click(self, color, button_name):
        def button_shift_click_handler():
            if self.push_waiting():
                return
            confirmation = self.confirm_status_application(button_name)
            if confirmation:
                self.push_and_clear_tags(
                    color, button_name, flow_target_version_mode=True
                )

        return button_shift_click_handler

    def handle_submission_note_click(self, color, button_name):
        """Ctrl+Alt+Click en Rev Dir: Submission Note del slate de entrega."""

        def submission_click_handler():
            if self.push_waiting():
                return
            # Los campos del slate existen solo en el sitio studio de Flow.
            if self.context_mode != SLATE_CONTEXT_MODE:
                show_warning(
                    self,
                    "Submission Note",
                    "The delivery slate submission note only exists in the studio context.",
                )
                return
            # Los tags se limpian en el callback de exito del clip, no aca: la
            # Version se lee en background y el dialogo abre despues, asi que
            # limpiar ahora borraria tags aunque el supervisor cancele.
            self.change_clip_color_and_push_status(
                color, button_name, submission_mode=True
            )

        return submission_click_handler

    def delete_tags_from_clip(self, clip):
        """Borra los tags de un clip con el mismo script que Clear Tag."""
        script_path = os.path.join(
            os.path.dirname(__file__), "LGA_NKS_Shared", "LGA_NKS_Delete_ClipTags.py"
        )
        import importlib.util

        spec = importlib.util.spec_from_file_location("LGA_H_DeleteClipTags", script_path)
        if spec is None or spec.loader is None:
            debug_print(f"No se pudo cargar {script_path}")
            return
        module = importlib.util.module_from_spec(spec)
        spec.loader.exec_module(module)
        module.delete_tags_from_clip(clip)

    def parse_exr_name(self, exr_name):
        """
        Extrae el nombre base del archivo EXR.
        Compatible con ambos sistemas de nomenclatura.
        """
        try:
            # Guardar el nombre original para validación
            original_name = exr_name

            # Ajustar el manejo del formato del nombre del archivo EXR
            if "%04d" in exr_name:
                exr_name = exr_name.replace(
                    ".%", "_%"
                )  # Reemplazar patron para analisis

            # Verificar que tenga una versión en el nombre original ANTES de limpiar
            version_match = re.search(r"_v(\d+)", original_name)
            if not version_match:
                raise ValueError(
                    f"Nombre del archivo EXR no tiene versión válida: {original_name}"
                )

            # Usar función compartida para limpiar el nombre base
            base_name = clean_base_name(original_name)

            # Validar que tenga al menos los campos básicos (proyecto_seq_shot_task)
            parts = base_name.split("_")
            if len(parts) < 3:
                raise ValueError(
                    f"Nombre del archivo EXR no tiene el formato esperado (muy corto): {original_name}"
                )

            return base_name
        except ValueError:
            # Re-lanzar ValueError tal cual
            raise
        except Exception as e:
            debug_print(f"Error en parse_exr_name: {e}")
            raise ValueError(
                f"Nombre del archivo EXR no tiene el formato esperado: {exr_name}"
            )

    def push_task_status(
        self, button_name, base_name, update_callback=None, original_file_name=None
    ):
        try:
            # Importar y ejecutar el script de push
            script_path = os.path.join(
                os.path.dirname(__file__), "LGA_NKS_Flow_Rev_Panel_py", "LGA_NKS_Flow_Push.py"
            )
            if os.path.exists(script_path):
                try:
                    import importlib.util

                    spec = importlib.util.spec_from_file_location(
                        "LGA_NKS_Flow_Push", script_path
                    )
                    if spec is not None and spec.loader is not None:
                        module = importlib.util.module_from_spec(spec)
                        spec.loader.exec_module(module)
                        result = module.Push_Task_Status(
                            button_name, base_name, update_callback, original_file_name
                        )
                        return result  # Retornar el resultado de la operacion (True o False)
                    else:
                        debug_print(
                            f"Script no encontrado o loader no disponible en la ruta: {script_path}"
                        )
                        return False
                except Exception as e:
                    debug_print(f"Error durante la operacion de push: {e}")
                    return False
            else:
                debug_print(f"Script no encontrado en la ruta: {script_path}")
                return False
        except Exception as e:
            debug_print(f"Error durante la operacion de push: {e}")
            return False

    def change_clip_color_and_push_status(
        self,
        color,
        button_name,
        flow_target_version_mode=False,
        submission_mode=False,
        on_end=None,
    ):
        """
        Ejecuta el push usando el método centralizado. La resolución de task y la
        recopilación de clips se delegan a push_from_selected_clips (que usa el
        TaskSelectionDialog para elegir la task activa en el playhead).
        El color del clip se cambia SOLO si el push es exitoso (vía callback).
        """
        try:
            # Importar el módulo Push para usar el método centralizado. El chequeo
            # de prerequisitos lo hace Push, que sabe de que app es cada clip.
            script_path = os.path.join(
                os.path.dirname(__file__), "LGA_NKS_Flow_Rev_Panel_py", "LGA_NKS_Flow_Push.py"
            )
            if not os.path.exists(script_path):
                debug_print(f"Script no encontrado en la ruta: {script_path}")
                return

            import importlib.util

            spec = importlib.util.spec_from_file_location(
                "LGA_NKS_Flow_Push", script_path
            )
            if spec is None or spec.loader is None:
                debug_print("No se pudo cargar el módulo LGA_NKS_Flow_Push")
                return

            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)

            # Los del click: el Push termina despues y puede haber otro timeline activo.
            project, sequence = active_project(), hiero.ui.activeSequence()
            sequence_guid = sequence.guid() if sequence else ""

            # Definir callback que cambia el color SOLO después de push exitoso
            def change_color_callback(clip_guid, base_name, exr_name):
                """Callback que cambia el color del clip después de push exitoso"""
                try:
                    found = clips_by_guid(project, sequence_guid, [clip_guid])
                    if not found:
                        debug_print(f"Sin cambiar el color, el clip ya no esta abierto: {exr_name}")
                        return
                    clip = found[0]

                    def _clip_file_path(item):
                        try:
                            fileinfos = item.source().mediaSource().fileinfos()
                            if fileinfos:
                                return fileinfos[0].filename()
                        except Exception:
                            pass
                        return None

                    def _push_status_for_pull():
                        status_code = getattr(module, "status_translation", {}).get(
                            button_name
                        )
                        status_info = getattr(module, "task_status_dict", {}).get(
                            status_code, (button_name, color.name(), None)
                        )
                        status_name = status_info[0] if status_info else button_name
                        status_color = status_info[1] if status_info else color.name()
                        return status_code, status_name, status_color

                    def _notify_open_pull_windows():
                        updater = getattr(
                            builtins,
                            "_LGA_HIEROTOOLS_UPDATE_FLOW_PULL_WINDOWS_AFTER_PUSH",
                            None,
                        )
                        if not updater:
                            return
                        status_code, status_name, status_color = _push_status_for_pull()
                        updater(
                            clip=clip,
                            file_path=_clip_file_path(clip),
                            base_name=base_name,
                            exr_name=exr_name,
                            status_code=status_code,
                            status_name=status_name,
                            status_color=status_color,
                        )

                    project.beginUndo("Change Clip Color")
                    try:
                        bin_item = clip.source().binItem()
                        if bin_item:
                            active_version = bin_item.activeVersion()
                            if active_version:
                                bin_item.setColor(color)
                                _notify_open_pull_windows()
                                debug_print(
                                    f"Color cambiado para clip (después de push exitoso): {exr_name}"
                                )
                        if (
                            submission_mode
                            and button_name in self.CLEAR_TAG_BUTTONS
                        ):
                            self.delete_tags_from_clip(clip)
                    finally:
                        project.endUndo()
                except Exception as e:
                    debug_print(f"Error cambiando color del clip {exr_name}: {e}")
                    show_error(
                        self,
                        "Push Status - Local Update Error",
                        (
                            "El Push termino, pero fallo la actualizacion local del clip:\n\n"
                            f"{e}"
                        ),
                    )

            # El Push sigue despues de volver de aca, y a este modulo no lo guarda nadie mas.
            self._push_module = module
            # La task se resuelve internamente en push_from_selected_clips
            result = module.push_from_selected_clips(
                button_name,
                change_color_callback,
                flow_target_version_mode=flow_target_version_mode,
                submission_mode=submission_mode,
                on_wait=lambda waiting: self.set_push_waiting(button_name, waiting),
                on_end=on_end,
            )
            if not result:
                debug_print("Push cancelado o fallido")
            return result

        except Exception as e:
            debug_print(f"Error durante la operacion: {e}")
            import traceback

            debug_print(traceback.format_exc())

    def confirm_status_application(self, status):
        """
        La confirmación para más de 4 clips es manejada internamente por
        push_from_selected_clips (después de resolver la task activa).
        Este método siempre retorna True para no bloquear el flujo.
        """
        return True

    def adjust_columns_on_resize(self, event=None):
        viewport_width = self.scroll_area.viewport().width() if self.scroll_area else self.width()
        scroll_width = self.scroll_area.width() if self.scroll_area else self.width()
        self_width = self.width()
        panel_width = min(viewport_width, scroll_width, self_width)

        button_width = self.button_width_hint if self.button_width_hint > 0 else 120
        spacing = self.layout.horizontalSpacing()
        if spacing < 0:
            spacing = self.layout.spacing()
        margins = self.layout.contentsMargins()
        available_width = panel_width - (margins.left() + margins.right())
        min_button_spacing = max(0, spacing)

        new_num_columns = max(
            1,
            (available_width + min_button_spacing)
            // (button_width + min_button_spacing),
        )

        if new_num_columns != self.num_columns:
            self.num_columns = new_num_columns
            self.create_buttons()
        else:
            self.update_scrollbar_policy()
        debug_print(
            "resize: "
            f"panel_width={panel_width}px viewport={viewport_width}px "
            f"scroll={scroll_width}px self={self_width}px available={available_width}px "
            f"button_width={button_width}px spacing={min_button_spacing}px cols={self.num_columns}"
        )

# Crear la instancia del widget y anadirlo al gestor de ventanas de Hiero
colorChanger = ColorChangeWidget()
wm = hiero.ui.windowManager()
wm.addWindow(colorChanger)
