# -*- coding: utf-8 -*-
"""
____________________________________________________________________

  LGA_NKS_Projects_Panel v2.61 | Lega

  Panel de Proyectos LGA integrado para Hiero con recarga inteligente.
  - Escanea proyectos en AltTPath (PipeSync) o la raiz de T: como fallback.
  - Permite abrir proyectos y secuencias (cross-project) sin perder ajustes de viewer.
  - Incluye botón de reimport/redock para aplicar cambios al vuelo.
  - Toggle pill Studio/Client (arriba de la lista, a la izquierda) visible para lega@wanka.tv.

  v2.61: En client, el aviso de datos viejos sale solo si algun proyecto de la
         lista depende de ShotSync.
  v2.60: Al abrir y al refrescar pone al dia la base local de ShotSync, sin
         frenar la interfaz, y avisa arriba de la lista si se esta leyendo una
         base que no lo esta. El toggle PipeSync | ShotSync sale solo si en la
         PC estan las dos.
  v2.59: Los textos de colores nombran la app de cada proyecto y no siempre
         PipeSync.
  v2.58: duplicate_sequence() y rename_sequence(), desde el menu contextual de
         un timeline. finish_sequence_copy() repone lo que Sequence.copy()
         pierde (links de efectos, anotaciones). El nombre se cambia en el
         BinItem: con Sequence.setName() el bin se queda con el viejo.
  v2.57: Toggle PipeSync | ShotSync usa custom tooltips, oculta el control en
         client sin textos de contexto ni QSS inline, guarda is_widget_alive,
         avisa en ingles y evita doble notificacion en set_context_mode().
  v2.56: close_project() limpia con deleteLater() + DeferredDelete los
         TimelineEditor, Viewer y SpreadsheetView del proyecto antes de
         cerrarlo cuando no hay otro timeline abierto al que switchear,
         evitando retencion de TrackItems y secuencia zombi sin crashear NKS.
  v2.55: El header ya no lleva la barra invertida suelta despues de T:, que
         Python marcaba como secuencia de escape invalida al compilar.
  v2.54: open_project_conversion() (antes _convert_dropped_project) abre el
         dialogo de copia Nuke 16 tambien desde el menu de un proyecto, y
         reveal_project_folder() abre su carpeta con el explorador default.
  v2.53: Si el proyecto recien abierto no tiene timelines, la post-apertura
         avisa con un cartel en vez de solo anotarlo en el log: el click
         parecia no hacer nada.
  v2.52: delete_sequence() borra un timeline desde el menu contextual de su
         fila, con confirmacion y en un undo. Borrar un timeline abierto tira
         NKS 16, asi que antes se cierra su tab con el switch; si no se puede,
         avisa y no borra.
  v2.51: Save incremental y Upload to Wasabi desde la fila del proyecto.
         save_incremental() guarda con saveAs() como v+1 y pregunta si en
         disco ya hay una version mayor. upload_project() lanza FileManager
         S3 con --upload-file y --notify-completion, y un timer lee los
         marcadores de logs/upload_project_done/ para mostrar ok o error.
  v2.50: El drop de .hrox ofrece guardar una copia compatible con NKS 16,
         sin importarla como media ni exigir un timeline activo.
  v2.49: El switch Studio/Client escribe siempre en el INI de cambio local
         (get_override_ini_path), no en el primero que exista: en un paquete
         client ese es la marca del build, adentro del pack.
  v2.48: after_project_open() acepta on_done, que se llama al terminar la
         post-apertura (con o sin switch). Lo usa LGA_NKS_RemoteNav para
         navegar al shot recien cuando el proyecto quedo listo.
  v2.47: El error de hueco corto del preview se reduce a una frase para que no
         ocupe una segunda línea en la fila de acciones.
  v2.46: El toggle Studio/Client toma el estilo PILL compartido, igual que el
         switch de placement del preview de importacion.
  v2.45: El preview usa un eje continuo, selector de track en su tabla y clip
         nuevo rojo con nombre real para representar cada placement sin huecos.
  v2.44: El preview dibuja color real, playhead y proyeccion por opcion; el
         modal conserva la secuencia capturada sin consultar activeSequence.
  v2.43: El ripple del drop reutiliza push_clips_right de Import Shot, que abre
         espacio desde el clip real, y el preview muestra clips por track.
  v2.42: El drop analiza el hueco real desde el playhead. Si no cabe, abre un
         preview para elegir track y colocar en el hueco, insertar con ripple
         global o importar al final; el ripple excluye BurnIn y lo extiende.
  v2.41: El drop acepta MOV, MXF, JPG, PNG y EXR ademas de MP4. Para las
         imagenes, Hiero detecta automaticamente si el archivo representa una
         secuencia; el log deja el rango detectado para diagnosticarlo.
  v2.40: El panel acepta un unico MP4 local arrastrado. Si hay una secuencia,
         track y playhead validos y el track esta libre desde ese frame, lo
         importa al bin raiz y lo coloca desde el playhead. Los demas casos
         quedan bloqueados hasta que exista el preview de resolucion.

  v2.39: Organize Project y Clean Project pasan del Edit Panel a la barra
         lateral de este panel. Los scripts se cargan desde Projects_Panel_py
         y conservan sus tooltips en castellano.
  v2.38: Colapsar y cerrar proyectos. collapsed_projects recuerda los
         colapsados a traves del rearmado de la lista. close_project() pregunta
         con modifiedSinceLastSave() antes de cerrar (project.close() descarta
         en silencio), y si era el proyecto activo va al ultimo timeline de otro
         abierto. El panel escucha kAfterProjectClose para refrescarse aunque
         el cierre venga de File > Close.
  v2.37: La ventana principal no repinta desde el click en el proyecto hasta el
         final de la post-apertura (FREEZE_DURING_PROJECT_OPEN): antes se veia
         el timeline que abre Hiero y los restos del proyecto anterior.
  v2.36: Post-apertura de proyecto (after_project_open). Al abrir un proyecto
         desde el panel se espera a que Hiero restaure su timeline y se corre el
         switch completo hacia el ultimo timeline usado en ese proyecto (en
         cualquier version), o al que abrio Hiero. Antes quedaban timelines de
         mas, sin top track ni LUT.
  v2.35: El toggle larga un solo escaneo. El segundo, a los 150 ms, era trabajo
         doble: con los escaneos numerados solo se aplicaba el ultimo.
  v2.34: El toggle vuelve a largar el escaneo ANTES del switch, en paralelo, y
         ScanManager difiere el display si termina con la UI congelada. En
         v2.33 el escaneo esperaba al switch y la lista llegaba ~0.2s tarde.
         El aviso a los paneles sigue yendo despues del switch.
  v2.33: El toggle Studio/Client hace el switch de timeline ANTES del rescan y
         del aviso a los paneles. El switch congela el repintado de la ventana
         principal, y el rescan terminaba en ese lapso: el panel y el timeline
         quedaban sin dibujar hasta que NKS perdia y recuperaba el foco.
  v2.32: El toggle Studio/Client vuelve al ultimo timeline usado en el contexto
         de destino. Antes de cambiar guarda el timeline activo como el ultimo
         del contexto que se deja (LGA_NKS_TimelineMemory); despues, si el de
         destino tiene uno guardado y su proyecto sigue abierto, cambia a esa
         secuencia con su zoom, scroll y playhead. Si no, el timeline queda
         donde estaba.
  v2.31: La seccion Track names se repuebla en cada apertura de Settings,
         igual que los colores. La vista se arma una sola vez y el toggle
         Studio/Client cambia el scope de tasks en caliente, asi que despues
         de un switch mostraba las tasks del contexto viejo.
  v2.30: La vista de Settings suma la seccion read-only "Track names", con
         los nombres de track que el pack espera para cada task del
         contexto activo. Es informativa: la convencion vive en el codigo
         (LGA_NKS_TaskScope) y no se edita desde la UI. Sirve para que un
         artista al que una tool no le encuentra el clip vea con que
         nombres se lo busca. Vive en LGA_NKS_TrackNames_Section, que no
         importa hiero -asi el harness la captura sin levantar NKS-, usa el
         modulo de estilo del pack, y esta blindada: si falla, la vista de
         Settings sigue andando.

  v2.29: Los carteles de aviso pasan al helper LGA_NKS_MessageBox con el
         estilo del pack.

  v2.28: ensure_min_luminance() se movio a LGA_NKS_StyleUtils, porque el
         Assignee y el Flow Rev Panel necesitan la operacion inversa (techo) sobre
         los mismos colores de Flow. Aca queda solo la constante del piso.

  v2.27: Piso de luminancia para los colores de proyecto (ensure_min_luminance).
         Los colores de Flow son identitarios, no de texto, y los oscuros no se
         leian contra el panel. Se aclaran solo lo necesario, respetando el tono.

  v2.26: Los colores de proyecto salen de la DB de PipeSync del contexto activo.
         Se elimino la seccion [Colors] del .ini y la edicion de colores del panel
         de settings, que ahora los muestra read-only.

  v2.25: El switch de contexto avisa a los demas paneles por LGA_NKS_ContextSwitch
         y el login de PipeSync normal pasa a leerse memoizado (se resolvia dos
         veces en el arranque: el panel y el UIManager).

  v2.24: Reemplazado el botón de switch por un toggle pill Client/Studio alineado a la derecha
         de la línea de proyectos encontrados. Nuevos métodos set_context_mode() (cambio directo
         sin popup) y _refresh_context_toggle() (estilo activo/inactivo). Se eliminó el botón viejo.
  v2.23: Agregado botón de switch Studio/Client: lee login de PipeSync normal y muestra botón
         debajo de refresh solo para lega@wanka.tv, permitiendo cambiar entre contextos studio/client
         con persistencia en INI y ENV. Se migró lógica de UIManager para inicializar dependencias
         correctamente. Se agregó debug logging detallado en _get_normal_pipesync_login().
  v2.22: Migrado al sistema de logging a archivo con flags de debug compartidas para Projects Panel
  v2.21: Mejorada lógica de versiones: búsqueda en anteúltimo bloque y priorización de sufijos (_Mac)
         Las versiones ahora se detectan correctamente cuando están en bloques anteriores
         Ejemplo: v40_Mac > v40 (prioriza sufijos), v040_Mac detecta v040 correctamente
  v2.20: Display formateado: PROYECTO (vXXX), emojis ▼▶, sin _SUP_
____________________________________________________________________
"""

import hiero.ui
import hiero.core
import os
import importlib
import importlib.util
import sys
import configparser
import subprocess
import time
from pathlib import Path
from LGA_NKS_Shared.LGA_QtAdapter_HieroTools import QtWidgets, QtGui, QtCore, Qt, is_widget_alive, iter_live_widgets
from LGA_NKS_Shared.LGA_UI_Style_HieroTools import Color, Style
from LGA_NKS_Shared.LGA_UI_CustomTooltip_HieroTools import set_custom_tooltip
from LGA_NKS_Shared import LGA_NKS_LocalSync as local_sync
from LGA_NKS_Shared.LGA_NKS_ContextProfile import (
    BACKEND_PIPESYNC,
    BACKEND_SHOTSYNC,
    can_choose_backend,
    get_backend_label,
    get_backend_mode,
    get_context_mode,
    find_context_ini,
    get_override_ini_path,
    normalize_backend_mode,
    write_backend_mode,
)
from LGA_NKS_Shared.LGA_NKS_ContextSwitch import (
    SWITCH_USER_LOGIN,
    get_normal_login,
    notify as notify_context_change,
    notify_backend_change,
)
from LGA_NKS_Shared.LGA_NKS_ProjectBackend import resolve_project_backend
from LGA_NKS_Shared.LGA_NKS_ShotSyncCli import invalidate_session_cache
from LGA_NKS_Shared.LGA_NKS_ColorManagement_Config import (
    refresh_cache as refresh_color_management_cache,
)
from LGA_NKS_Shared.LGA_NKS_Vendors_Config import refresh_vendors_cache
from LGA_NKS_Shared.LGA_NKS_Project_Colors_Config import (
    get_project_colors_db_path,
    load_project_colors as load_project_colors_from_db,
)
from LGA_NKS_Shared.LGA_NKS_MessageBox import show_warning, ask_save_discard_cancel, ask_question
from LGA_NKS_Shared.LGA_NKS_TrackStack import finish_sequence_copy, warn_lost_links
from LGA_NKS_Projects_Panel_py import LGA_NKS_TimelineMemory as timeline_memory
from LGA_NKS_Projects_Panel_py import LGA_NKS_ProjectRowActions as row_actions
from LGA_NKS_Edit_Panel_py import LGA_import_shots_timeline as timeline_mod
from LGA_NKS_Projects_Panel_py.LGA_NKS_ProjectMediaPreview import (
    ProjectMediaPreviewDialog,
)
from LGA_NKS_Projects_Panel_py.LGA_NKS_ProjectDrop_Dialog import ProjectConversionDialog
from LGA_NKS_Projects_Panel_py.LGA_NKS_TimelineName_Dialog import ask_timeline_name
from LGA_NKS_Projects_Panel_py.LGA_NKS_ProjectsPanel_Logging import (
    DEBUG,
    DEBUG_CONSOLE,
    DEBUG_LOG,
    debug_print,
    print_debug_messages,
)
try:
    from LGA_NKS_Projects_Panel_py.LGA_NKS_TrackNames_Section import (
        build_track_names_section,
        populate_track_names_section,
    )
except Exception:  # pragma: no cover - la seccion es informativa
    build_track_names_section = None
    populate_track_names_section = None

# Importar funciones de utilidad de estilos
sys.path.insert(0, os.path.join(os.path.dirname(__file__), "LGA_NKS_Shared"))
from LGA_NKS_Shared.LGA_NKS_StyleUtils import (
    calculate_dynamic_border,
    calculate_dynamic_hover,
    ensure_min_luminance,
)

# Variable global para controlar si se debe crear panel automáticamente
# Se usa en smart reload para evitar creación duplicada
AUTO_CREATE_PANEL = True

# Flag para controlar si mostrar el botón de reimport
REIMPORT_BUTTON = True
# El login habilitado para el switch vive en LGA_NKS_ContextSwitch, que es lo que
# consultan los demas paneles para decidir si conectarse al bus de contexto.
SWITCH_ALLOWED_LOGIN = SWITCH_USER_LOGIN

# Post-apertura de proyecto. Medido con explore_project_open_timelines: Hiero
# abre el timeline guardado ~0.16s despues de kAfterProjectLoad y despues no
# cambia nada. Se espera a que la secuencia activa sea del proyecto nuevo y se
# mantenga POST_OPEN_STABLE_MS; si no llega en POST_OPEN_TIMEOUT_MS, se sigue igual.
POST_OPEN_POLL_MS = 50
POST_OPEN_STABLE_MS = 150
POST_OPEN_TIMEOUT_MS = 3000

# Congela el repintado de la ventana principal desde el click en el proyecto
# hasta el final de la post-apertura. Sin esto se ve el timeline que abre Hiero
# y los restos del proyecto anterior antes de que arranque el switch.
FREEZE_DURING_PROJECT_OPEN = True

# Cada cuanto se mira la carpeta de marcadores mientras hay subidas a Wasabi.
# El timer corre solo con subidas pendientes.
UPLOAD_POLL_MS = 1000
# Carpeta del wrapper de FileManager S3 en macOS (fm_cli_mac.sh)
FILEMANAGERS3_SCRIPT_DIR = os.path.join(os.path.dirname(__file__), "LGA_NKS_Flow_S3_Panel_py")

# Primer grupo de formatos para el drop de media. Las secuencias JPG/PNG/EXR
# no se arman a mano: hiero.core.Clip reconoce la secuencia desde cualquiera
# de sus frames, igual que Import Shot.
_DROP_MEDIA_EXTENSIONS = {".mp4", ".mov", ".mxf", ".jpg", ".png", ".exr"}
_DROP_IMAGE_EXTENSIONS = {".jpg", ".png", ".exr"}

# Textos de tooltip del panel en castellano (preparados para i18n).
TOOLTIPS = {
    "ctx_client": "Contexto Client. Cada proyecto usa la app que lo tiene",
    "ctx_studio": "Contexto Studio",
    "backend_pipesync": "Usar PipeSync (Flow / ShotGrid)",
    "backend_shotsync": "Usar ShotSync (ShotReview)",
    "project_color": "Color de {name} en {app}: {color}",
}

# Opciones de intervalo de auto-refresh (minutos)
AUTO_REFRESH_OPTIONS = {
    "never": 0,
    "5min": 5,
    "10min": 10,
    "15min": 15,
    "30min": 30,
    "1h": 60,
    "2h": 120,
}

# Colores de proyecto, tomados de la DB de PipeSync del contexto activo.
# No hay copia local: si PipeSync no sincronizo, el panel usa el color por defecto.
PROJECT_COLORS = {}


def load_project_colors():
    """Carga los colores de proyectos desde la pipesync_stats.db del contexto activo"""
    global PROJECT_COLORS
    PROJECT_COLORS.clear()
    debug_print("🔧 Iniciando carga de colores desde PipeSync...")

    try:
        db_path = get_project_colors_db_path()
        debug_print(f"📁 DB de PipeSync: {db_path}")
        debug_print(f"📁 DB existe: {os.path.exists(db_path)}")

        PROJECT_COLORS.update(load_project_colors_from_db())

        debug_print(f"📊 Total colores cargados: {len(PROJECT_COLORS)}")
        debug_print(f"📋 Colores cargados: {sorted(PROJECT_COLORS.keys())}")
        if not PROJECT_COLORS:
            debug_print(
                "⚠️ Sin colores: PipeSync no sincronizo este contexto o la DB no tiene "
                "project_settings_cache. Los proyectos se muestran con el color por defecto."
            )

    except Exception as e:
        debug_print(f"💥 Error al cargar colores desde PipeSync: {e}")
        import traceback
        debug_print(f"Traceback: {traceback.format_exc()}")


# Piso de luminancia para que el color del proyecto se lea como texto sobre el
# panel oscuro. Los colores salen de Flow pensados como color identitario del
# proyecto, no como color de texto, asi que los oscuros quedaban ilegibles.
# La funcion vive en StyleUtils porque el Assignee y el Flow Rev Panel usan la
# operacion inversa (techo) sobre los colores de usuario.
MIN_TEXT_LUMINANCE = 150


def get_brighter_color(base_color):
    """Devuelve un color más brillante para hover basado en el color base"""
    if not base_color.startswith('#') or len(base_color) != 7:
        return "#FFFFFF"  # Color por defecto si el formato es inválido

    try:
        # Convertir de hex a RGB
        r = int(base_color[1:3], 16)
        g = int(base_color[3:5], 16)
        b = int(base_color[5:7], 16)

        # Aumentar el brillo (mezclar con blanco)
        factor = 0.4  # Cuánto brillo añadir (0.0 = sin cambio, 1.0 = blanco puro)
        r = min(255, int(r + (255 - r) * factor))
        g = min(255, int(g + (255 - g) * factor))
        b = min(255, int(b + (255 - b) * factor))

        # Convertir de vuelta a hex
        return f"#{r:02X}{g:02X}{b:02X}"

    except ValueError:
        return "#FFFFFF"  # Color por defecto si hay error


def get_project_colors(project_name):
    """Devuelve los colores (base, hover) para un proyecto específico"""
    project_name_upper = project_name.upper()  # Buscar en mayúsculas
    debug_print(f"🎨 get_project_colors() llamado para: '{project_name}' (buscando como: '{project_name_upper}')")
    debug_print(f"📋 PROJECT_COLORS disponibles: {sorted(PROJECT_COLORS.keys())}")

    if project_name_upper in PROJECT_COLORS:
        color_flow = PROJECT_COLORS[project_name_upper]
        # El color de Flow es el color identitario del proyecto, no un color de
        # texto: si es muy oscuro no se lee contra el panel. Se aclara solo lo
        # necesario y respetando el tono.
        base_color = ensure_min_luminance(color_flow, MIN_TEXT_LUMINANCE)
        if base_color != color_flow:
            debug_print(
                f"🎨 '{project_name}' aclarado por legibilidad: {color_flow} -> {base_color}"
            )
        hover_color = get_brighter_color(base_color)
        debug_print(f"✅ Proyecto '{project_name}' encontrado - Base: {base_color}, Hover: {hover_color}")
        return base_color, hover_color
    else:
        # Color por defecto: el proyecto no esta en la DB de PipeSync o no tiene color
        debug_print(f"⚪ Proyecto '{project_name}' sin color en PipeSync - Usando color por defecto")
        return "#cccccc", "#ffffff"


# Buscar y añadir la ruta del módulo de escaneo al sys.path
projects_panel_path = None

# Método 1: carpeta LGA_NKS_Projects_Panel_py junto a este script
try:
    script_dir = Path(__file__).resolve().parent
    candidate = script_dir / "LGA_NKS_Projects_Panel_py"
    if (candidate / "LGA_Projects_Panel_ScanProjects.py").exists():
        projects_panel_path = candidate
except Exception:
    pass

# Método 2: Buscar en sys.path y subcarpetas LGA_*
if projects_panel_path is None:
    for path_str in sys.path:
        try:
            path = Path(path_str)
            if (path / "LGA_Projects_Panel_ScanProjects.py").exists():
                projects_panel_path = path
                break
            if path.exists():
                for subdir in path.iterdir():
                    if subdir.is_dir() and subdir.name.startswith("LGA_"):
                        if (subdir / "LGA_Projects_Panel_ScanProjects.py").exists():
                            projects_panel_path = subdir
                            break
                if projects_panel_path:
                    break
        except Exception:
            continue

# Método 3: rutas estándar en .nuke
if projects_panel_path is None:
    standard_paths = [
        Path.home() / ".nuke" / "Python" / "Startup" / "LGA_NKS_Projects_Panel_py",
        Path(os.path.expanduser("~")) / ".nuke" / "Python" / "Startup" / "LGA_NKS_Projects_Panel_py",
    ]
    for test_path in standard_paths:
        if (test_path / "LGA_Projects_Panel_ScanProjects.py").exists():
            projects_panel_path = test_path
            break

# Añadir al sys.path si se encontró
if projects_panel_path and projects_panel_path.exists():
    if str(projects_panel_path) not in sys.path:
        sys.path.insert(0, str(projects_panel_path))

# Importar funciones del módulo de escaneo
try:
    from LGA_Projects_Panel_ScanProjects import (
        scan_projects_on_disk,
        get_open_projects_info,
        is_project_open,
        get_project_sequences,
        get_projects_with_newer_versions,
    )
except ImportError as e:
    raise ImportError(
        f"No se pudo importar LGA_Projects_Panel_ScanProjects: {e}. Buscado en: {projects_panel_path}"
    )

# Importar función de cambio de secuencia V3 híbrida
try:
    import importlib

    import LGA_Projects_Panel_SwitchSequence

    importlib.reload(LGA_Projects_Panel_SwitchSequence)
    from LGA_Projects_Panel_SwitchSequence import switch_to_sequence_hybrid as switch_to_sequence

    debug_print("✅ Módulo LGA_Projects_Panel_SwitchSequence recargado exitosamente")
except ImportError as e:
    raise ImportError(f"No se pudo importar LGA_Projects_Panel_SwitchSequence: {e}")

# Importar módulo ProjectItem
try:
    from LGA_NKS_Projects_Panel_py.LGA_NKS_ProjectItem import (
        ProjectItem,
        initialize_dependencies,
        STATE_BUSY,
        STATE_ERROR,
        STATE_IDLE,
        STATE_OK,
    )
    # Inicializar dependencias del módulo ProjectItem
    initialize_dependencies(get_project_colors, debug_print, switch_to_sequence)
    debug_print("✅ Módulo LGA_NKS_ProjectItem importado exitosamente")
except ImportError as e:
    debug_print(f"❌ Error importando LGA_NKS_ProjectItem: {e}")
    raise

# Importar módulo Workers
try:
    from LGA_NKS_Projects_Panel_py.LGA_NKS_Workers import WorkerSignals, ScanWorker, initialize_dependencies as initialize_workers_dependencies
    # Inicializar dependencias del módulo Workers
    initialize_workers_dependencies(scan_projects_on_disk, get_open_projects_info, debug_print)
    debug_print("✅ Módulo LGA_NKS_Workers importado exitosamente")
except ImportError as e:
    debug_print(f"❌ Error importando LGA_NKS_Workers: {e}")
    raise

# Importar módulo UIManager
try:
    from LGA_NKS_Projects_Panel_py.LGA_NKS_UIManager import UIManager, initialize_ui_dependencies
    # Inicializar dependencias del módulo UI
    initialize_ui_dependencies(
        REIMPORT_BUTTON,
        switch_login=SWITCH_ALLOWED_LOGIN,
        get_context_fn=get_context_mode,
        find_ini_fn=find_context_ini,
        get_login_fn=get_normal_login
    )
    debug_print("✅ Módulo LGA_NKS_UIManager importado exitosamente")
except ImportError as e:
    debug_print(f"❌ Error importando LGA_NKS_UIManager: {e}")
    raise

# Importar módulo ScanManager
try:
    from LGA_NKS_Projects_Panel_py.LGA_NKS_ScanManager import ScanManager, initialize_scan_dependencies
    # Inicializar dependencias del módulo ScanManager
    initialize_scan_dependencies(ScanWorker, debug_print, print_debug_messages)
    debug_print("✅ Módulo LGA_NKS_ScanManager importado exitosamente")
except ImportError as e:
    debug_print(f"❌ Error importando LGA_NKS_ScanManager: {e}")
    raise

# Importar módulo ProjectHandler
try:
    from LGA_NKS_Projects_Panel_py.LGA_NKS_ProjectHandler import ProjectHandler, initialize_project_dependencies
    # Inicializar dependencias del módulo ProjectHandler
    initialize_project_dependencies(ProjectItem, is_project_open, get_project_sequences, debug_print)
    debug_print("✅ Módulo LGA_NKS_ProjectHandler importado exitosamente")
except ImportError as e:
    debug_print(f"❌ Error importando LGA_NKS_ProjectHandler: {e}")
    raise


def _install_project_close_listener(panel):
    """
    Refresca el panel cuando se cierra un proyecto por CUALQUIER via (la x del
    panel, File > Close, un script). Antes el panel no se enteraba y seguia
    mostrando el proyecto abierto con sus secuencias.

    Se registra una sola vez por proceso: el handler anterior queda guardado en
    hiero.core y se desregistra antes, porque el reimport del panel recarga este
    modulo y sin eso se acumularian handlers apuntando a paneles destruidos.
    """
    import weakref

    from hiero.core import events

    panel_ref = weakref.ref(panel)

    def _on_project_close(event):
        target = panel_ref()
        if target is None or not is_widget_alive(target):
            return
        if QtCore.QCoreApplication.closingDown():
            return  # NKS cerrando: no largar escaneos en hilos
        QtCore.QTimer.singleShot(0, target.start_scan)

    previous = getattr(hiero.core, "_lga_projects_panel_close_handler", None)
    if previous is not None:
        try:
            events.unregisterInterest(events.EventType.kAfterProjectClose, previous)
        except Exception:
            pass
    events.registerInterest(events.EventType.kAfterProjectClose, _on_project_close)
    hiero.core._lga_projects_panel_close_handler = _on_project_close


class ProjectsPanel(QtWidgets.QWidget):
    """Panel final integrado: escaneo, apertura y cambio de secuencias"""

    def __init__(self):
        super(ProjectsPanel, self).__init__()

        self.setObjectName("com.lega.ProjectsPanel")
        self.setWindowTitle("Projects")
        self.setAttribute(Qt.WA_DeleteOnClose, False)

        # Cargar configuración de colores
        debug_print("🏗️ Inicializando ProjectsPanel - cargando colores...")
        load_project_colors()
        debug_print("✅ Carga de colores completada")

        # Estado
        self.proyectos_encontrados = []
        self._listed_context = None  # de que contexto es esa lista (ScanManager)
        self.proyectos_abiertos = {}
        self.project_items = {}
        self.content_stack = None
        self.projects_container = None
        self.settings_widget = None
        self.track_names_container = None
        self.settings_list_layout = None
        self.settings_rows = []
        self.settings_timer_dropdown = None
        self.auto_refresh_timer = QtCore.QTimer(self)
        self.auto_refresh_timer.timeout.connect(self._on_auto_refresh_timeout)
        self.ctx_client_btn = None
        self.ctx_studio_btn = None
        self.normal_pipesync_login = self._get_normal_pipesync_login()
        # Proyectos abiertos que el usuario colapso (por nombre_base). Estado del
        # panel: sobrevive al rearmado de la lista, no a reabrir NKS.
        self.collapsed_projects = set()
        # Subidas a Wasabi lanzadas desde la fila, por nombre_base. Viven en el
        # panel y no en la fila porque la lista se rearma mientras suben.
        self._uploads = {}
        self._upload_poll_timer = QtCore.QTimer(self)
        self._upload_poll_timer.setInterval(UPLOAD_POLL_MS)
        self._upload_poll_timer.timeout.connect(self._poll_upload_markers)
        # Filas a iluminar al rearmarse despues de un Save incremental
        self._flash_after_save = {}
        self._drop_has_supported_media = False
        self._drop_overlay = None
        self._project_conversion_dialog = None
        self._closing_project_keys = set()
        self._info_text = ""

        UIManager.setup_ui(self)
        UIManager.setup_connections(self)
        local_sync.on_update("projects_panel", self._on_local_data_updated)
        self.setAcceptDrops(True)
        self._create_media_drop_overlay()
        try:
            _install_project_close_listener(self)
        except Exception as e:
            debug_print(f"No se pudo registrar el aviso de cierre de proyecto: {e}")

        # Aplicar intervalo de auto-refresh desde .ini
        interval_key = self._load_auto_refresh_interval()
        self._apply_auto_refresh_interval(interval_key)

        # Delay antes de iniciar escaneo para que Qt esté completamente inicializado
        QtCore.QTimer.singleShot(500, self.start_scan)  # 500ms delay

    # =========================
    #       DROP DE MEDIA
    # =========================
    def _create_media_drop_overlay(self):
        """Crea el cartel de drop que se muestra solo para media valida."""
        overlay = QtWidgets.QWidget(self)
        overlay.setObjectName("ProjectMediaDropOverlay")
        overlay.setAttribute(Qt.WA_StyledBackground, True)
        overlay.setAttribute(Qt.WA_TransparentForMouseEvents, True)
        overlay.setStyleSheet(
            "\n".join(
                (
                    Style.WINDOW,
                    "QWidget#ProjectMediaDropOverlay {"
                    " background-color: %s; border: 2px dashed %s; border-radius: 8px;"
                    "} QLabel#ProjectMediaDropOverlayLabel {"
                    " background: transparent; border: none; color: %s;"
                    "}"
                    % (Color.ACCENT_DISABLED, Color.ACCENT, Color.TEXT_STRONG),
                )
            )
        )

        layout = QtWidgets.QVBoxLayout(overlay)
        label = QtWidgets.QLabel("Drop media to import at the playhead", overlay)
        label.setObjectName("ProjectMediaDropOverlayLabel")
        label.setAlignment(Qt.AlignCenter)
        layout.addWidget(label)

        overlay.setGeometry(self.rect())
        overlay.hide()
        self._drop_overlay = overlay

    def _set_media_drop_overlay_visible(self, visible):
        if self._drop_overlay is None:
            return
        if visible:
            self._drop_overlay.setGeometry(self.rect())
            self._drop_overlay.raise_()
            self._drop_overlay.show()
        else:
            self._drop_overlay.hide()

    @staticmethod
    def _single_media_from_mime(mime_data):
        """Devuelve un único archivo local con una extensión soportada."""
        if mime_data is None or not mime_data.hasUrls():
            return None

        paths = []
        for url in mime_data.urls():
            if not url.isLocalFile():
                continue
            path = url.toLocalFile()
            if (
                os.path.isfile(path)
                and os.path.splitext(path)[1].lower() in (_DROP_MEDIA_EXTENSIONS | {'.hrox'})
            ):
                paths.append(path)

        return paths[0] if len(paths) == 1 and len(mime_data.urls()) == 1 else None

    def dragEnterEvent(self, event):
        media_path = self._single_media_from_mime(event.mimeData())
        self._drop_has_supported_media = media_path is not None
        if self._drop_has_supported_media:
            overlay_label = self._drop_overlay.findChild(QtWidgets.QLabel, 'ProjectMediaDropOverlayLabel')
            if overlay_label is not None:
                overlay_label.setText(
                    'Drop project to save a Nuke 16 copy'
                    if os.path.splitext(media_path)[1].lower() == '.hrox'
                    else 'Drop media to import at the playhead'
                )
            event.acceptProposedAction()
            self._set_media_drop_overlay_visible(True)
        else:
            event.ignore()

    def dragMoveEvent(self, event):
        if self._drop_has_supported_media:
            event.acceptProposedAction()
        else:
            event.ignore()

    def dragLeaveEvent(self, event):
        self._drop_has_supported_media = False
        self._set_media_drop_overlay_visible(False)
        event.accept()

    def dropEvent(self, event):
        self._drop_has_supported_media = False
        self._set_media_drop_overlay_visible(False)
        media_path = self._single_media_from_mime(event.mimeData())
        if media_path is None:
            debug_print("[Drop] Se espera un unico archivo local de media o proyecto soportado.")
            event.ignore()
            return

        event.acceptProposedAction()
        # Un modal dentro de dropEvent puede dejar el loop nativo de Windows
        # abierto. Se difiere toda la operacion al siguiente ciclo de Qt.
        QtCore.QTimer.singleShot(
            0,
            lambda path=media_path: (
                self._handle_dropped_file(path) if is_widget_alive(self) else None
            ),
        )

    def _handle_dropped_file(self, path):
        if os.path.splitext(path)[1].lower() == '.hrox':
            self.open_project_conversion(path)
        else:
            self._import_dropped_media(path)

    def open_project_conversion(self, path):
        """Dialogo de copia Nuke 16: desde el drop de un .hrox o el menu de un proyecto."""
        dialog = self._project_conversion_dialog
        if dialog is not None and is_widget_alive(dialog):
            dialog.raise_()
            dialog.activateWindow()
            return
        dialog = ProjectConversionDialog(path, parent=self)
        self._project_conversion_dialog = dialog
        dialog.saved.connect(self._on_project_copy_saved)
        dialog.finished.connect(self._on_project_conversion_finished)
        dialog.open()

    def _on_project_copy_saved(self, path):
        debug_print('[Conversion] Copia compatible guardada: %s' % path)
        self.start_scan()

    def reveal_project_folder(self, path):
        """Abre la carpeta del .hrox con el explorador por default del sistema."""
        folder = os.path.dirname(path)
        if not os.path.isdir(folder):
            show_warning(self, "Reveal project", f"Couldn't find the folder:\n{folder}")
            return
        debug_print(f"[Reveal] {folder}")
        try:
            # La carpeta y no el archivo: os.startfile sobre el .hrox abriria NKS.
            if sys.platform == "darwin":
                subprocess.Popen(["open", folder])
            elif os.name == "nt":
                os.startfile(folder)
            else:
                subprocess.Popen(["xdg-open", folder])
        except Exception as e:
            show_warning(self, "Reveal project", f"Couldn't open the folder:\n{e}")

    def _on_project_conversion_finished(self, _result):
        dialog = self._project_conversion_dialog
        self._project_conversion_dialog = None
        if dialog is not None and is_widget_alive(dialog):
            dialog.deleteLater()

    def resizeEvent(self, event):
        super(ProjectsPanel, self).resizeEvent(event)
        if self._drop_overlay is not None:
            self._drop_overlay.setGeometry(self.rect())

    @staticmethod
    def _current_playhead_time():
        """Lee el playhead del viewer actual, con el fallback del player."""
        viewer = hiero.ui.currentViewer()
        if viewer is None:
            return None
        try:
            return int(viewer.time())
        except Exception:
            try:
                return int(viewer.player().time())
            except Exception:
                return None

    @staticmethod
    def _selected_video_track(sequence, timeline_editor):
        """Resuelve el track seleccionado desde selección directa de track o clip."""
        tracks = list(sequence.videoTracks())
        try:
            selection = list(timeline_editor.selection() or [])
        except Exception:
            selection = []

        for item in selection:
            if isinstance(item, hiero.core.TrackBase) and item in tracks:
                return item
            try:
                parent_track = item.parentTrack()
            except Exception:
                parent_track = None
            if parent_track in tracks:
                return parent_track

        # No usar selectedRow() como indice de videoTracks(): la vista puede
        # incluir tracks de audio y no se midio aun una correspondencia 1:1.
        # Es preferible pedir al usuario una seleccion explicita que colocar
        # media en otro track. La sonda de esta feature deja el dato para una
        # ampliacion posterior.
        debug_print("[Drop media] No hay un track de video seleccionado explicitamente.")
        return None

    @staticmethod
    def _is_burnin_track(track):
        """Identifica BurnIn sin depender de la instancia concreta del track."""
        try:
            return track.name().lower().strip().replace(" ", "").replace("_", "") == "burnin"
        except Exception:
            return False

    @staticmethod
    def _real_track_items(track):
        """TrackItems reales; los EffectTrackItems se leen por subtrack aparte."""
        try:
            return [
                item
                for item in list(track.items() or [])
                if not isinstance(item, hiero.core.EffectTrackItem)
            ]
        except Exception:
            return []

    @classmethod
    def _all_edit_tracks(cls, sequence):
        """Video y audio editables, excluyendo el overlay de BurnIn."""
        tracks = []
        for collection in (sequence.videoTracks(), sequence.audioTracks()):
            for track in list(collection or []):
                if not cls._is_burnin_track(track):
                    tracks.append(track)
        return tracks

    @classmethod
    def _track_entries_for_preview(cls, sequence):
        """Tracks de video con etiqueta unica aunque Hiero repita nombres."""
        entries = []
        video_tracks = list(sequence.videoTracks() or [])
        occurrences = {}
        for index, track in enumerate(video_tracks):
            if cls._is_burnin_track(track):
                continue
            try:
                name = track.name()
            except Exception:
                name = "Video track"
            occurrences[name] = occurrences.get(name, 0) + 1
            entries.append({"track": track, "name": name, "index": index})

        totals = {}
        for entry in entries:
            totals[entry["name"]] = totals.get(entry["name"], 0) + 1
        seen = {}
        for entry in entries:
            name = entry["name"]
            seen[name] = seen.get(name, 0) + 1
            suffix = " (%d)" % seen[name] if totals[name] > 1 else ""
            entry["label"] = "%s%s" % (name, suffix)
        return list(reversed(entries))

    @classmethod
    def _audio_entries_for_preview(cls, sequence):
        """Tracks de audio solo para explicar el alcance del ripple."""
        entries = []
        audio_tracks = list(sequence.audioTracks() or [])
        totals = {}
        for track in audio_tracks:
            if cls._is_burnin_track(track):
                continue
            try:
                name = track.name()
            except Exception:
                name = "Audio track"
            totals[name] = totals.get(name, 0) + 1
            entries.append({"track": track, "name": name})
        seen = {}
        for entry in entries:
            name = entry["name"]
            seen[name] = seen.get(name, 0) + 1
            suffix = " (%d)" % seen[name] if totals[name] > 1 else ""
            entry["label"] = "Audio · %s%s" % (name, suffix)
        return list(reversed(entries))

    @classmethod
    def _track_has_free_interval(cls, track, first_frame, duration):
        """True si [first_frame, first_frame + duration - 1] no pisa un clip."""
        last_frame = first_frame + duration - 1
        for item in cls._real_track_items(track):
            try:
                if int(item.timelineIn()) <= last_frame and int(item.timelineOut()) >= first_frame:
                    return False
            except Exception:
                return False
        return True

    @classmethod
    def _last_timeline_frame(cls, sequence):
        """Ultimo frame de clips reales de video y audio, sin contar BurnIn."""
        last_frame = None
        for track in cls._all_edit_tracks(sequence):
            for item in cls._real_track_items(track):
                try:
                    value = int(item.timelineOut())
                except Exception:
                    continue
                last_frame = value if last_frame is None else max(last_frame, value)
        return last_frame

    @classmethod
    def _import_shot_ripple_items(cls, sequence, playhead):
        """Replica la seleccion de push_clips_right antes de alterar el timeline."""
        items = []
        for track in list(sequence.videoTracks() or []):
            if cls._is_burnin_track(track):
                continue
            for item in cls._real_track_items(track):
                try:
                    if int(item.timelineOut()) >= playhead:
                        items.append(item)
                except Exception:
                    continue
        return items

    @staticmethod
    def _timeline_item_color(item):
        """Lee el color de BinItem que Hiero muestra en el timeline."""
        try:
            color = item.source().binItem().color()
            if color is not None and color.isValid():
                return color.name()
        except Exception:
            pass
        return Color.SURFACE_RAISED

    @staticmethod
    def _tracks_match(first, second):
        """Compara wrappers de Hiero sin asumir identidad Python persistente."""
        if first is second:
            return True
        if first is None or second is None:
            return False
        try:
            return bool(first == second)
        except Exception:
            return False

    @classmethod
    def _preview_item(cls, item, shift_frames=0, is_new=False, name=None, duration=None):
        """Normaliza un clip para la tabla grafica sin tocar la API de Hiero."""
        if is_new:
            timeline_in = 0
            timeline_out = max(0, int(duration or 1) - 1)
        else:
            timeline_in = int(item.timelineIn())
            timeline_out = int(item.timelineOut())
        return {
            "name": name if name is not None else item.name(),
            "preview_in": timeline_in + shift_frames,
            "preview_out": timeline_out + shift_frames,
            "shift_frames": shift_frames,
            "is_new": is_new,
            "color": Color.ACCENT if is_new else cls._timeline_item_color(item),
        }

    @classmethod
    def _preview_timeline_rows(
        cls, sequence, target_track, playhead, duration, mode, media_name="New media"
    ):
        """Construye el timeline proyectado continuo con el mismo ripple de Import Shot."""
        rows = []
        ripple_items = cls._import_shot_ripple_items(sequence, playhead)
        effective_insert_frame = min(
            (int(item.timelineIn()) for item in ripple_items), default=playhead
        )
        end_frame = cls._last_timeline_frame(sequence)
        end_insert_frame = 0 if end_frame is None else end_frame + 1
        preview_entries = [
            dict(entry, selectable=True)
            for entry in cls._track_entries_for_preview(sequence)
        ]
        preview_entries.extend(
            dict(entry, selectable=False)
            for entry in cls._audio_entries_for_preview(sequence)
        )
        visual_ripple = mode == "ripple" and target_track is not None
        insert_frame = effective_insert_frame if visual_ripple else playhead
        for entry in preview_entries:
            track = entry["track"]
            clips = []
            for item in cls._real_track_items(track):
                try:
                    int(item.timelineOut())
                except Exception:
                    continue
                shift = duration if visual_ripple and int(item.timelineOut()) >= playhead else 0
                clips.append(cls._preview_item(item, shift))
            if cls._tracks_match(track, target_track):
                new_item = cls._preview_item(
                    None,
                    is_new=True,
                    name="%s · %df" % (media_name, duration),
                    duration=duration,
                )
                new_item["color"] = Color.ERROR_TEXT
                if mode == "end":
                    new_item["preview_in"] = end_insert_frame
                    new_item["preview_out"] = end_insert_frame + duration - 1
                else:
                    new_item["preview_in"] = insert_frame
                    new_item["preview_out"] = insert_frame + duration - 1
                clips.append(new_item)
            clips.sort(key=lambda clip: (clip["preview_in"], clip["preview_out"]))
            rows.append(
                {
                    "track": entry["label"],
                    "track_ref": track,
                    "selectable": entry["selectable"],
                    "color": Color.ACCENT_TRACK if track is target_track else Color.SURFACE_RAISED,
                    "clips": clips,
                }
            )
        return rows

    def _analyze_media_insert(
        self, sequence, target_track, playhead, duration, mode, media_name="New media"
    ):
        """Plan puro de UI; se vuelve a calcular inmediatamente antes del Undo."""
        rows = self._preview_timeline_rows(
            sequence, target_track, playhead, duration, mode, media_name
        )
        if target_track is None:
            return {
                "valid": False,
                "message": "Choose a video track to preview the insertion.",
                "action_label": "Import media",
                "rows": rows,
                "playhead": playhead,
            }
        if mode == "gap":
            if self._track_has_free_interval(target_track, playhead, duration):
                return {
                    "valid": True,
                    "message": "The media fits in the selected gap. No clips will move.",
                    "action_label": "Import media",
                    "rows": rows,
                    "playhead": playhead,
                }
            return {
                "valid": False,
                "message": "The selected gap is too short.",
                "action_label": "Import media",
                "rows": rows,
                "playhead": playhead,
            }

        if mode == "end":
            end_frame = self._last_timeline_frame(sequence)
            insert_frame = 0 if end_frame is None else end_frame + 1
            return {
                "valid": True,
                "message": "The media will start at frame %d. No clips will move." % insert_frame,
                "action_label": "Import at timeline end",
                "rows": rows,
                "playhead": playhead,
            }

        ripple_items = self._import_shot_ripple_items(sequence, playhead)
        effective_insert_frame = min(
            (int(item.timelineIn()) for item in ripple_items), default=playhead
        )
        return {
            "valid": True,
            "message": "The media will open %d frames of space at the playhead. %d video clip(s) will shift right and the media will start at frame %d."
            % (duration, len(ripple_items), effective_insert_frame),
            "action_label": "Import and shift timeline",
            "rows": rows,
            "playhead": playhead,
        }

    def _warn_drop_import(self, text):
        debug_print("[Drop media] %s" % text, level="warning")
        show_warning(self, "Import media", text)

    @staticmethod
    def _detected_drop_media_kind(clip, extension):
        """Describe la media que Hiero detectó al crear el Clip."""
        if extension not in _DROP_IMAGE_EXTENSIONS:
            return "video"

        try:
            media_source = clip.mediaSource()
            duration = int(media_source.duration())
            file_infos = list(media_source.fileinfos() or [])
            frame_ranges = [
                (int(info.startFrame()), int(info.endFrame())) for info in file_infos
            ]
            if duration > 1 or any(first != last for first, last in frame_ranges):
                return "image sequence"
        except Exception as exc:
            debug_print(
                "[Drop media] No se pudo clasificar la imagen detectada: %s" % exc,
                level="warning",
            )
        return "single image"

    @staticmethod
    def _log_detected_drop_media(clip, extension, media_path):
        """Registra el rango que Hiero detectó; no vuelve a escanear el disco."""
        kind = ProjectsPanel._detected_drop_media_kind(clip, extension)
        try:
            media_source = clip.mediaSource()
            duration = int(media_source.duration())
            file_infos = list(media_source.fileinfos() or [])
            ranges = [
                "%s-%s" % (int(info.startFrame()), int(info.endFrame()))
                for info in file_infos
            ]
            range_text = ", ".join(ranges) if ranges else "sin FileInfo"
            debug_print(
                "[Drop media] Detectado %s | '%s' | duracion=%d | rango=%s"
                % (kind, media_path, duration, range_text)
            )
        except Exception as exc:
            debug_print(
                "[Drop media] No se pudo leer el rango detectado para '%s': %s"
                % (media_path, exc),
                level="warning",
            )
        return kind

    def _import_media_at(self, sequence, timeline_editor, target_track, media_path, playhead, duration, mode):
        """Ejecuta un plan ya revalidado dentro de un unico Undo de proyecto."""
        extension = os.path.splitext(media_path)[1].lower()
        clip_name = os.path.splitext(os.path.basename(media_path))[0]
        project = sequence.project()
        if project is None:
            raise RuntimeError("Couldn't resolve the project for the active timeline.")

        if mode == "end":
            end_frame = self._last_timeline_frame(sequence)
            insert_frame = 0 if end_frame is None else end_frame + 1
        else:
            insert_frame = playhead

        # Crear y validar la media ANTES de tocar el timeline. Si esto falla,
        # no hay movimiento ni BinItem que cancelar.
        clip = hiero.core.Clip(str(media_path))
        clip.setName(clip_name)
        actual_duration = int(clip.mediaSource().duration())
        if actual_duration != duration or actual_duration <= 0:
            raise RuntimeError("The media duration changed before it was imported.")
        project.beginUndo("Import media: %s" % clip_name)
        try:
            project.clipsBin().addItem(hiero.core.BinItem(clip))
            if mode == "ripple":
                # Mismo helper, orden y punto efectivo que Import Shot. El helper
                # desplaza desde el borde real del clip y devuelve donde encaja.
                timeline_mod.set_debug_print(debug_print)
                _moved, insert_frame = timeline_mod.push_clips_right(
                    sequence, playhead, duration
                )

            # No llamar clip.rescan(): crea otra entrada Undo aunque este dentro
            # de beginUndo. Clip() detecta secuencias desde cualquier frame.
            media_kind = self._log_detected_drop_media(clip, extension, media_path)

            track_item = target_track.addTrackItem(clip, insert_frame)
            track_item.setName(clip_name)
            track_item.setTimes(
                insert_frame,
                insert_frame + duration - 1,
                0,
                duration - 1,
            )
            track_item.setVersionLinkedToBin(True)

            if mode == "ripple":
                timeline_mod.stretch_burnin(sequence)
        except Exception:
            # cancelUndo revierte el grupo abierto; endUndo solamente lo cierra
            # y dejaria un ripple parcial si falla una operacion posterior.
            try:
                project.cancelUndo()
            except Exception as cancel_exc:
                debug_print(
                    "[Drop media] No se pudo cancelar el Undo tras un fallo: %s"
                    % cancel_exc,
                    level="error",
                )
            raise
        else:
            project.endUndo()

        timeline_editor.setSelection([track_item])
        debug_print(
            "[Drop media] %s importado '%s' | modo=%s | track='%s' | tl=%d-%d"
            % (
                media_kind,
                media_path,
                mode,
                target_track.name(),
                insert_frame,
                insert_frame + duration - 1,
            )
        )

    def _show_media_insert_preview(
        self, sequence, timeline_editor, media_path, playhead, duration, selected_track
    ):
        """Muestra las opciones y revalida el plan antes de modificar el proyecto."""
        dialog = ProjectMediaPreviewDialog(
            os.path.basename(media_path),
            duration,
            playhead,
            self._track_entries_for_preview(sequence),
            lambda track, mode: self._analyze_media_insert(
                sequence,
                track,
                playhead,
                duration,
                mode,
                os.path.splitext(os.path.basename(media_path))[0],
            ),
            selected_track=selected_track,
            initial_mode="ripple",
            parent=self,
        )
        if dialog.exec() != QtWidgets.QDialog.Accepted or not dialog.result_data:
            debug_print("[Drop media] Preview cancelado.")
            return
        target_track = dialog.result_data["track"]
        mode = dialog.result_data["mode"]
        # Un QDialog modal deja activeSequence() en None aunque el mismo
        # timeline siga abierto. Import Shot opera sobre la secuencia capturada;
        # hacemos lo mismo y revalidamos el plan contra ese objeto vivo.
        debug_print(
            "[Drop media] Preview confirmado | modo=%s | track='%s' | playhead=%d | duracion=%d"
            % (mode, target_track.name(), playhead, duration)
        )
        plan = self._analyze_media_insert(
            sequence,
            target_track,
            playhead,
            duration,
            mode,
            os.path.splitext(os.path.basename(media_path))[0],
        )
        if not plan.get("valid"):
            self._warn_drop_import("The timeline changed. Review the updated preview.")
            return
        self._import_media_at(
            sequence,
            timeline_editor,
            target_track,
            media_path,
            playhead,
            duration,
            mode,
        )

    def _import_dropped_media(self, media_path):
        """Analiza el drop y usa import directo o preview segun el riesgo."""
        if not os.path.isfile(media_path):
            self._warn_drop_import("The dropped media is no longer available.")
            return

        extension = os.path.splitext(media_path)[1].lower()
        if extension not in _DROP_MEDIA_EXTENSIONS:
            self._warn_drop_import("This media format is not supported yet.")
            return

        sequence = hiero.ui.activeSequence()
        if sequence is None:
            self._warn_drop_import("Open a timeline before dropping media.")
            return

        timeline_editor = hiero.ui.getTimelineEditor(sequence)
        if timeline_editor is None:
            self._warn_drop_import("Couldn't access the active timeline editor.")
            return

        playhead = self._current_playhead_time()
        if playhead is None:
            self._warn_drop_import("Couldn't read the active playhead.")
            return

        try:
            probe_clip = hiero.core.Clip(str(media_path))
            duration = int(probe_clip.mediaSource().duration())
            if duration <= 0:
                raise RuntimeError("Hiero reported an invalid media duration.")
            self._log_detected_drop_media(probe_clip, extension, media_path)
            target_track = self._selected_video_track(sequence, timeline_editor)
            debug_print(
                "[Drop media] Contexto | playhead=%d | duracion=%d | track=%s"
                % (
                    playhead,
                    duration,
                    target_track.name() if target_track is not None else "<sin seleccionar>",
                )
            )
            if target_track is not None and self._track_has_free_interval(
                target_track, playhead, duration
            ):
                debug_print("[Drop media] Insercion directa: hueco suficiente.")
                self._import_media_at(
                    sequence,
                    timeline_editor,
                    target_track,
                    media_path,
                    playhead,
                    duration,
                    "gap",
                )
                return
            debug_print("[Drop media] Abriendo preview: falta track o el hueco no alcanza.")
            self._show_media_insert_preview(
                sequence,
                timeline_editor,
                media_path,
                playhead,
                duration,
                target_track,
            )
        except Exception as exc:
            self._warn_drop_import("Couldn't import the media.\n\n%s" % exc)


    def _get_normal_pipesync_login(self):
        # Memoizado en LGA_NKS_ContextSwitch: leerlo implica desencriptar
        # config.secure y antes se hacia una vez aca y otra en el UIManager.
        result = get_normal_login()
        debug_print(f"Login de PipeSync normal: '{result}'")
        return result

    def _get_context_ini_path(self):
        # Siempre el INI de cambio local, nunca el primero que exista: en un
        # paquete client el unico que hay es la marca del build, adentro del
        # pack, y el switch no tiene que escribir ahi.
        return Path(get_override_ini_path())

    def _refresh_context_toggle(self):
        """Actualiza el estilo del toggle pill segun el contexto activo."""
        if not hasattr(self, "ctx_client_btn") or self.ctx_client_btn is None:
            return
        current_mode = get_context_mode()
        if current_mode == "client":
            self.ctx_client_btn.setStyleSheet(Style.PILL_ACTIVE)
            self.ctx_studio_btn.setStyleSheet(Style.PILL_INACTIVE)
        else:
            self.ctx_studio_btn.setStyleSheet(Style.PILL_ACTIVE)
            self.ctx_client_btn.setStyleSheet(Style.PILL_INACTIVE)
        set_custom_tooltip(self.ctx_client_btn, TOOLTIPS["ctx_client"])
        set_custom_tooltip(self.ctx_studio_btn, TOOLTIPS["ctx_studio"])
        self._refresh_backend_toggle()

    def _on_backend_pipesync_clicked(self):
        self.set_backend_mode(BACKEND_PIPESYNC)

    def _on_backend_shotsync_clicked(self):
        self.set_backend_mode(BACKEND_SHOTSYNC)

    def _refresh_backend_toggle(self):
        """Actualiza el estilo y visibilidad del toggle PipeSync | ShotSync."""
        container = getattr(self, "backend_toggle_widget", None)
        pipesync_btn = getattr(self, "backend_pipesync_btn", None)
        shotsync_btn = getattr(self, "backend_shotsync_btn", None)
        if pipesync_btn is None or shotsync_btn is None:
            return
        if not is_widget_alive(pipesync_btn) or not is_widget_alive(shotsync_btn):
            return
        current_mode = get_context_mode()
        current_backend = get_backend_mode()

        try:
            if current_mode == "client":
                if container is not None and is_widget_alive(container):
                    container.setVisible(False)
                pipesync_btn.setStyleSheet(Style.PILL_INACTIVE)
                pipesync_btn.setEnabled(False)
                pipesync_btn.setCursor(QtCore.Qt.ArrowCursor)
                shotsync_btn.setStyleSheet(Style.PILL_INACTIVE)
                shotsync_btn.setEnabled(False)
                shotsync_btn.setCursor(QtCore.Qt.ArrowCursor)
                return

            if container is not None and is_widget_alive(container):
                # Con una sola de las dos en la PC no hay nada que elegir.
                container.setVisible(can_choose_backend())
            shotsync_btn.setEnabled(True)
            shotsync_btn.setCursor(QtCore.Qt.PointingHandCursor)
            pipesync_btn.setEnabled(True)
            pipesync_btn.setCursor(QtCore.Qt.PointingHandCursor)

            if current_backend == BACKEND_SHOTSYNC:
                shotsync_btn.setStyleSheet(Style.PILL_ACTIVE)
                pipesync_btn.setStyleSheet(Style.PILL_INACTIVE)
            else:
                pipesync_btn.setStyleSheet(Style.PILL_ACTIVE)
                shotsync_btn.setStyleSheet(Style.PILL_INACTIVE)

            set_custom_tooltip(pipesync_btn, TOOLTIPS["backend_pipesync"])
            set_custom_tooltip(shotsync_btn, TOOLTIPS["backend_shotsync"])
        except RuntimeError:
            return

    def _write_backend_mode(self, backend):
        ini_path = write_backend_mode(backend, ini_path=self._get_context_ini_path())
        os.environ["LGA_HIEROTOOLS_CONTEXT_INI"] = str(ini_path)
        debug_print(f"Backend actualizado a '{backend or 'automatico'}' en {ini_path}")
        return ini_path

    def set_backend_mode(self, backend):
        """Cambia el backend entre PipeSync y ShotSync si el contexto lo permite.

        Con "" deja de estar elegido a mano y vuelve a ser el automatico.
        """
        if get_context_mode() == "client":
            self._refresh_backend_toggle()
            debug_print("En client no se elige: cada proyecto usa la app que lo tiene")
            return

        if backend and normalize_backend_mode(backend) == get_backend_mode():
            self._refresh_backend_toggle()
            return

        try:
            self._write_backend_mode(backend)
            invalidate_session_cache()
            refresh_color_management_cache()
            refresh_vendors_cache()
            load_project_colors()
            self._reload_after_context_switch()
            self._refresh_backend_toggle()
            notify_backend_change(get_backend_mode())
            debug_print(f"Backend: '{backend or 'automatico'}', se usa {get_backend_mode()}")
        except Exception as e:
            debug_print(f"Error al cambiar backend: {e}")
            self._refresh_backend_toggle()
            show_warning(
                self, "Backend switch error", f"Could not switch backend:\n{e}"
            )

    def _write_context_mode(self, mode):
        ini_path = self._get_context_ini_path()
        ini_path.parent.mkdir(parents=True, exist_ok=True)

        parser = configparser.ConfigParser()
        if ini_path.exists():
            parser.read(str(ini_path), encoding="utf-8")
        if not parser.has_section("Context"):
            parser.add_section("Context")
        parser.set("Context", "mode", mode)

        with open(ini_path, "w", encoding="utf-8") as ini_file:
            parser.write(ini_file)

        os.environ["LGA_HIEROTOOLS_CONTEXT_INI"] = str(ini_path)
        os.environ["PIPESYNC_CONTEXT"] = mode
        debug_print(f"Contexto actualizado a '{mode}' en {ini_path}")
        return ini_path

    def _reload_after_context_switch(self):
        # Un solo escaneo. Hasta v2.34 se largaba un segundo a los 150 ms; con
        # los escaneos numerados solo contaba el ultimo, asi que era trabajo doble.
        self.start_scan()

    def set_context_mode(self, mode):
        """Cambia el contexto al modo indicado (studio|client) si difiere del actual."""
        new_mode = "client" if mode == "client" else "studio"
        current_mode = get_context_mode()
        if new_mode == current_mode:
            return
        # Antes de tocar nada: el timeline activo es el ultimo del contexto que se deja.
        try:
            timeline_memory.remember_context(current_mode)
        except Exception as e:
            debug_print(f"Error guardando el timeline del contexto '{current_mode}': {e}")
        previous_backend = get_backend_mode()
        try:
            self._write_context_mode(new_mode)
            invalidate_session_cache()
            refresh_color_management_cache()
            refresh_vendors_cache()
            # El escaneo corre en otro hilo y arranca ya, en paralelo con el switch.
            # Si termina con la UI congelada, ScanManager difiere el display.
            self._reload_after_context_switch()
            self._refresh_context_toggle()
            new_backend = get_backend_mode()
            backend_changed_to = new_backend if new_backend != previous_backend else None
            debug_print(f"Contexto cambiado a '{new_mode}' desde toggle")
            # Diferido: el toggle se repinta antes del switch, que tarda medio segundo.
            QtCore.QTimer.singleShot(
                0,
                lambda m=new_mode, b=backend_changed_to: self._finish_context_switch(
                    m, backend_changed_to=b
                ),
            )
        except Exception as e:
            debug_print(f"Error al cambiar contexto: {e}")
            self._refresh_context_toggle()
            show_warning(
                self, "Error al cambiar contexto", f"No se pudo cambiar el contexto:\n{e}"
            )

    # =========================
    #     POST-APERTURA
    # =========================
    def begin_project_open(self):
        """Congela el repintado antes de openProject. Lo levanta end_project_open()."""
        if not FREEZE_DURING_PROJECT_OPEN:
            return
        try:
            hiero.ui.mainWindow().setUpdatesEnabled(False)
            debug_print("[Post-apertura] Repintado congelado desde el click")
        except Exception as e:
            debug_print(f"[Post-apertura] No se pudo congelar el repintado: {e}")

    def end_project_open(self):
        """Levanta el congelado de begin_project_open(). Idempotente."""
        try:
            window = hiero.ui.mainWindow()
            if not window.updatesEnabled():
                window.setUpdatesEnabled(True)
                window.update()
                debug_print("[Post-apertura] Repintado reactivado")
        except Exception as e:
            debug_print(f"[Post-apertura] Error reactivando el repintado: {e}")

    def after_project_open(self, project, on_done=None):
        """
        Deja un proyecto recien abierto como si se hubiera llegado con el switch:
        su ultimo timeline (o el que abrio Hiero), top track, LUT y sin restos
        del proyecto anterior. Espera a que Hiero termine de restaurar su
        timeline, porque limpiar antes lo haria reaparecer encima.

        on_done: se llama sin argumentos cuando la post-apertura termino, haya
        hecho el switch o no, ya con el repintado reactivado. Es para quien
        necesita seguir trabajando sobre el proyecto (LGA_NKS_RemoteNav).
        """
        if project is None:
            self.end_project_open()
            self._call_post_open_done(on_done)
            return
        self._post_open = {
            "project": project,
            "start": time.time(),
            "last": None,
            "since": None,
            "on_done": on_done,
        }
        QtCore.QTimer.singleShot(POST_OPEN_POLL_MS, self._poll_post_open)

    def _poll_post_open(self):
        state = getattr(self, "_post_open", None)
        if not state:
            return
        project = state["project"]
        now = time.time()
        try:
            seq = hiero.ui.activeSequence()
            current = seq.name() if seq and seq.project() == project else None
        except Exception:
            current = None
        if current != state["last"]:
            state["last"], state["since"] = current, now
        elapsed_ms = (now - state["start"]) * 1000
        stable = current is not None and (now - state["since"]) * 1000 >= POST_OPEN_STABLE_MS
        if not stable and elapsed_ms < POST_OPEN_TIMEOUT_MS:
            QtCore.QTimer.singleShot(POST_OPEN_POLL_MS, self._poll_post_open)
            return
        self._post_open = None
        self._finish_project_open(project, current, elapsed_ms)
        self._call_post_open_done(state.get("on_done"))

    @staticmethod
    def _call_post_open_done(on_done):
        """Llama al on_done de after_project_open sin dejar que un error lo rompa."""
        if on_done is None:
            return
        try:
            on_done()
        except Exception as e:
            debug_print(f"[Post-apertura] Error en on_done: {e}")

    def _finish_project_open(self, project, active_name, elapsed_ms):
        """Elige el timeline de destino y corre el switch completo."""
        try:
            target, origin = timeline_memory.recall_last_sequence(project), "ultimo usado"
            if not target:
                target, origin = active_name, "el que abrio Hiero"
            if not target:
                sequences = project.sequences()
                target, origin = (sequences[0].name(), "primera secuencia") if sequences else (None, "")
            if not target:
                debug_print(f"[Post-apertura] {project.name()} no tiene secuencias")
                # Sin aviso el click parece no hacer nada: el proyecto abre y no se ve.
                # Diferido para que salga con el repintado ya reactivado y sin
                # frenar el on_done de quien abrio el proyecto.
                name = project.name()
                QtCore.QTimer.singleShot(
                    0,
                    lambda: show_warning(
                        self, "Open project", f"{name} opened, but it has no timelines to show."
                    ),
                )
                return
            switch_to_sequence(target, target_project=project, force_cleanup=True)
            # El switch reinicia el log: esta linea queda como primera traza visible.
            debug_print(
                f"[Post-apertura] {project.name()}: '{target}' ({origin}) | "
                f"Hiero listo en {elapsed_ms:.0f} ms (activa al terminar la espera: {active_name})"
            )
        except Exception as e:
            debug_print(f"[Post-apertura] Error: {e}")
        finally:
            # El switch ya reactiva el repintado al terminar; esto cubre los
            # caminos sin switch (sin secuencias, error) para no dejar NKS congelado.
            self.end_project_open()

    # =========================
    #   COLAPSAR Y CERRAR
    # =========================
    def set_project_collapsed(self, nombre_base, collapsed):
        if collapsed:
            self.collapsed_projects.add(nombre_base)
        else:
            self.collapsed_projects.discard(nombre_base)

    def close_project(self, project):
        """
        Cierra un proyecto desde la x del panel.

        project.close() desde Python NO pregunta ni guarda: descarta los cambios
        en silencio (medido con explore_project_close). Por eso se pregunta aca,
        con modifiedSinceLastSave(); si esa llamada falla, se pregunta igual.
        """
        try:
            proj_guid = project.guid() if hasattr(project, "guid") else None
        except Exception:
            proj_guid = None
        close_key = proj_guid if proj_guid is not None else id(project)
        if close_key in self._closing_project_keys:
            return
        self._closing_project_keys.add(close_key)

        try:
            try:
                name, path = project.name(), project.path()
            except Exception as e:
                debug_print(f"[Cerrar] Proyecto invalido: {e}")
                return

            modified = None
            try:
                modified = bool(project.modifiedSinceLastSave())
            except Exception as e:
                debug_print(f"[Cerrar] modifiedSinceLastSave() fallo: {e}")
            debug_print(f"[Cerrar] {name}: modifiedSinceLastSave={modified}")

            if modified is not False:
                text = (
                    f"{name} has unsaved changes. Save them before closing?"
                    if modified
                    else f"Couldn't check if {name} has unsaved changes. Save before closing?"
                )
                answer = ask_save_discard_cancel(self, "Close project", text)
                debug_print(f"[Cerrar] Respuesta: {answer}")
                if answer == "cancel":
                    return
                if answer == "save":
                    try:
                        project.save()
                    except Exception as e:
                        show_warning(self, "Close project", f"Couldn't save {name}:\n{e}")
                        return

            try:
                open_projects = list(hiero.core.projects())
            except Exception:
                open_projects = []
            still_open = any(
                (p is project) or (proj_guid is not None and hasattr(p, "guid") and p.guid() == proj_guid)
                for p in open_projects
            )
            if open_projects and not still_open:
                debug_print(f"[Cerrar] {name} ya fue cerrado durante el dialogo")
                return

            try:
                active = hiero.ui.activeSequence()
                was_active = False
                if active is not None:
                    a_proj = active.project()
                    if a_proj is project:
                        was_active = True
                    elif proj_guid is not None and a_proj is not None and hasattr(a_proj, "guid"):
                        was_active = (a_proj.guid() == proj_guid)
            except Exception:
                was_active = False

            has_other_open = self._has_other_open_project_target(project)
            has_other_panel_target = (
                self._has_other_open_project_in_panel(path) if was_active else False
            )
            if not (was_active and has_other_panel_target):
                self._cleanup_project_ui_before_close(
                    project, clean_all_if_last=(was_active and not has_other_open)
                )

            try:
                project.close()
            except Exception as e:
                show_warning(self, "Close project", f"Couldn't close {name}:\n{e}")
                return
            debug_print(f"[Cerrar] {name} cerrado | era el del timeline activo: {was_active}")

            if was_active and has_other_panel_target:
                self._go_to_other_open_project(path)
            self.start_scan()
        finally:
            self._closing_project_keys.discard(close_key)

    def _has_other_open_project_in_panel(self, closed_path):
        """True si otro proyecto del panel tiene una secuencia destino para switchear."""
        for item in self.project_items.values():
            project = item.project_info.get("proyecto_abierto")
            if not item.is_open or project is None:
                continue
            try:
                if project.path() == closed_path:
                    continue
                target = timeline_memory.recall_last_sequence(project)
                if not target:
                    sequences = project.sequences()
                    target = sequences[0].name() if sequences else None
                if target:
                    return True
            except Exception:
                continue
        return False

    def _has_other_open_project_target(self, closed_project):
        """True si queda otro proyecto abierto en Hiero con al menos una secuencia."""
        try:
            closed_guid = closed_project.guid() if hasattr(closed_project, "guid") else None
        except Exception:
            closed_guid = None
        try:
            open_projects = list(hiero.core.projects())
        except Exception:
            open_projects = []
        for project in open_projects:
            if project is None or project is closed_project:
                continue
            try:
                if closed_guid is not None and hasattr(project, "guid"):
                    if project.guid() == closed_guid:
                        continue
                if project.sequences():
                    return True
            except Exception:
                continue
        return False

    def _cleanup_project_ui_before_close(self, project, clean_all_if_last=False):
        """Limpia TimelineEditor, Viewer y SpreadsheetView del proyecto antes de close().

        Usa deleteLater() + DeferredDelete (sin w.close() previo ni removeItem,
        que crashean NKS17), evitando que quede una secuencia zombi reteniendo
        miles de TrackItems cuando se cierra el ultimo proyecto abierto.
        """
        try:
            proj_guid = project.guid() if hasattr(project, "guid") else None
        except Exception:
            proj_guid = None
        try:
            proj_seq_guids = {
                s.guid() for s in project.sequences() if hasattr(s, "guid")
            }
        except Exception:
            proj_seq_guids = set()

        def _belongs_to_project(seq):
            if seq is None:
                return False
            try:
                s_proj = seq.project()
                if s_proj is not None:
                    if proj_guid is not None and hasattr(s_proj, "guid"):
                        return s_proj.guid() == proj_guid
                    return s_proj == project
            except Exception:
                pass
            try:
                if hasattr(seq, "guid") and seq.guid() in proj_seq_guids:
                    return True
            except Exception:
                pass
            return False

        scheduled = 0
        for w in list(iter_live_widgets()):
            if not is_widget_alive(w):
                continue
            try:
                cls = w.metaObject().className()
            except Exception:
                continue
            should_delete = False
            if "TimelineEditor" in cls:
                try:
                    w_seq = w.sequence() if hasattr(w, "sequence") else None
                except Exception:
                    w_seq = None
                should_delete = clean_all_if_last or _belongs_to_project(w_seq)
            elif cls == "Foundry::Storm::UI::Viewer":
                try:
                    objn = w.objectName() or ""
                except Exception:
                    objn = ""
                if "contactsheet" in objn.lower():
                    continue
                try:
                    player = w.player() if hasattr(w, "player") else None
                    v_seq = player.sequence() if player is not None else None
                except Exception:
                    v_seq = None
                should_delete = clean_all_if_last or _belongs_to_project(v_seq)
            elif "SpreadsheetView" in cls:
                try:
                    s_seq = w.sequence() if hasattr(w, "sequence") else None
                except Exception:
                    s_seq = None
                if s_seq is not None:
                    should_delete = clean_all_if_last or _belongs_to_project(s_seq)
                elif clean_all_if_last:
                    should_delete = True

            if should_delete:
                try:
                    w.deleteLater()
                    scheduled += 1
                except Exception:
                    pass

        if scheduled:
            try:
                QtCore.QCoreApplication.sendPostedEvents(
                    None, QtCore.QEvent.DeferredDelete
                )
                QtCore.QCoreApplication.processEvents()
            except Exception:
                pass
            debug_print(
                f"[Cerrar] Limpieza UI previa al cierre: {scheduled} widget(s) liberados"
            )

    def _go_to_other_open_project(self, closed_path):
        """Tras cerrar el proyecto activo, va al ultimo timeline de otro abierto del panel."""
        for item in self.project_items.values():
            project = item.project_info.get("proyecto_abierto")
            if not item.is_open or project is None:
                continue
            try:
                if project.path() == closed_path:
                    continue
                target = timeline_memory.recall_last_sequence(project)
                if not target:
                    sequences = project.sequences()
                    target = sequences[0].name() if sequences else None
            except Exception:
                continue  # el objeto puede ser del proyecto recien cerrado
            if target:
                switch_to_sequence(target, target_project=project, force_cleanup=True)
                debug_print(f"[Cerrar] Vuelta a '{target}' de {project.name()}")
                return
        debug_print("[Cerrar] No hay otro proyecto abierto en el panel: sin timeline")

    # =========================
    #   DUPLICAR, RENOMBRAR Y BORRAR TIMELINE
    # =========================
    def _find_timeline(self, project, sequence_name, sequence, title):
        """(nombre del proyecto, secuencia, BinItem), o None avisando si no aparece."""
        if project is None:
            return None
        try:
            project_name = project.name()
        except Exception as e:
            debug_print(f"[Timeline] {title}: proyecto invalido: {e}")
            return None
        if sequence is None:
            sequence = self._find_sequence(project, sequence_name)
        bin_item = self._sequence_bin_item(project, sequence) if sequence is not None else None
        debug_print(
            f"[Timeline] {title}: {project_name} / {sequence_name} | "
            f"secuencia={sequence is not None} | bin_item={bin_item is not None}"
        )
        if bin_item is None:
            show_warning(self, title, f"Couldn't find {sequence_name} in the {project_name} bin.")
            return None
        return project_name, sequence, bin_item

    def duplicate_sequence(self, project, sequence_name, sequence=None):
        """
        Copia un timeline en su mismo bin, con el nombre que elija el usuario.

        El timeline abierto no cambia. La copia se termina de armar ANTES de
        sumarla al bin: si algo falla, el proyecto queda como estaba.
        """
        title = "Duplicate timeline"
        found = self._find_timeline(project, sequence_name, sequence, title)
        if found is None:
            return
        _project_name, sequence, bin_item = found
        taken = [s.name() for s in project.sequences()]
        new_name = ask_timeline_name(
            self, title, sequence_name, row_actions.suggest_copy_name(sequence_name, taken),
            taken, "Duplicate",
        )
        if not new_name:
            debug_print("[Timeline] Duplicate cancelado")
            return
        timeline_memory.capture_active()
        try:
            project.beginUndo(f"Duplicate Timeline {sequence_name}")
            try:
                copy = sequence.copy()
                copy.setName(new_name)
                lost = finish_sequence_copy(sequence, copy, log=debug_print)
                bin_item.parentBin().addItem(hiero.core.BinItem(copy))
            finally:
                project.endUndo()
        except Exception as e:
            debug_print(f"[Timeline] Duplicate fallo: {e}", level="error")
            show_warning(self, title, f"Couldn't duplicate {sequence_name}:\n{e}")
            return
        timeline_memory.carry_over(project, sequence_name, new_name)
        debug_print(f"[Timeline] {sequence_name} duplicado como {new_name}")
        self.start_scan()
        warn_lost_links(lost, title)

    def rename_sequence(self, project, sequence_name, sequence=None):
        """
        Cambia el nombre de un timeline, este abierto o no.

        Se renombra el BinItem, que arrastra a la secuencia, a su pestaña y a
        su visor. Al reves no: con Sequence.setName() el bin conserva el viejo.
        """
        title = "Rename timeline"
        found = self._find_timeline(project, sequence_name, sequence, title)
        if found is None:
            return
        _project_name, sequence, bin_item = found
        taken = [s.name() for s in project.sequences() if s.name() != sequence_name]
        new_name = ask_timeline_name(self, title, sequence_name, sequence_name, taken, "Rename")
        if not new_name or new_name == sequence_name:
            debug_print("[Timeline] Rename cancelado o sin cambios")
            return
        timeline_memory.capture_active()
        try:
            project.beginUndo(f"Rename Timeline {sequence_name}")
            try:
                bin_item.setName(new_name)
                if sequence.name() != new_name:  # el bin ya se llamaba asi
                    sequence.setName(new_name)
            finally:
                project.endUndo()
        except Exception as e:
            debug_print(f"[Timeline] Rename fallo: {e}", level="error")
            show_warning(self, title, f"Couldn't rename {sequence_name}:\n{e}")
            return
        timeline_memory.carry_over(project, sequence_name, new_name, renamed=True)
        debug_print(f"[Timeline] {sequence_name} renombrado a {new_name}")
        self.start_scan()

    def delete_sequence(self, project, sequence_name, sequence=None):
        """
        Borra un timeline desde el clic derecho de su fila.

        Pregunta siempre. Borrar un timeline ABIERTO tira NKS 16 (medido con
        explore_delete_timeline: access violation apenas se procesan eventos),
        asi que primero se cierra su tab con el switch, que cierra todos los
        timelines y visores menos el destino:
          - si es el activo, se cambia a otro (el ultimo usado del proyecto,
            otro del proyecto, o el de otro proyecto abierto);
          - si esta en una tab de fondo, se re-switchea al activo.
        Si igual queda abierto, no se borra. El borrado va dentro de
        beginUndo/endUndo para que Ctrl+Z lo devuelva.
        """
        found = self._find_timeline(project, sequence_name, sequence, "Delete timeline")
        if found is None:
            return
        project_name, sequence, bin_item = found

        text = f"Delete the timeline {sequence_name} from {project_name}?\n\nYou can undo it with Ctrl+Z."
        if not ask_question(self, "Delete timeline", text, yes_text="Delete", no_text="Cancel"):
            debug_print("[BorrarTimeline] Cancelado")
            return

        try:
            active = hiero.ui.activeSequence()
            was_active = bool(active and active.name() == sequence_name and active.project() == project)
        except Exception:
            active, was_active = None, False
        if was_active:
            self._leave_sequence(project, sequence_name)
        elif active is not None and self._has_open_tab(sequence_name):
            debug_print(f"[BorrarTimeline] {sequence_name} tiene una tab de fondo: re-switch a '{active.name()}'")
            switch_to_sequence(active.name(), target_project=active.project(), force_cleanup=True)
        if self._has_open_tab(sequence_name):
            debug_print(f"[BorrarTimeline] {sequence_name} sigue abierto: no se borra")
            show_warning(
                self, "Delete timeline",
                f"{sequence_name} is still open in a timeline tab. Open another timeline and try again.",
            )
            return

        try:
            project.beginUndo(f"Delete Timeline {sequence_name}")
            try:
                bin_item.parentBin().removeItem(bin_item)
            finally:
                project.endUndo()
        except Exception as e:
            debug_print(f"[BorrarTimeline] removeItem fallo: {e}")
            show_warning(self, "Delete timeline", f"Couldn't delete {sequence_name}:\n{e}")
            return
        debug_print(f"[BorrarTimeline] {sequence_name} borrado | era el activo: {was_active}")
        self.start_scan()

    def _find_sequence(self, project, sequence_name):
        try:
            for seq in project.sequences():
                if seq.name() == sequence_name:
                    return seq
        except Exception as e:
            debug_print(f"[BorrarTimeline] No se pudieron leer las secuencias: {e}")
        return None

    def _sequence_bin_item(self, project, sequence):
        """BinItem que contiene la secuencia: se borra el item, no la secuencia."""
        try:
            item = sequence.binItem()
            if item is not None:
                return item
        except Exception:
            pass
        # Respaldo: recorrer el bin buscando el item cuya version activa es esta
        pending = [project.clipsBin()]
        while pending:
            current = pending.pop()
            for child in current.items():
                if isinstance(child, hiero.core.Bin):
                    pending.append(child)
                    continue
                try:
                    if child.activeItem() == sequence:
                        return child
                except Exception:
                    continue
        return None

    def _has_open_tab(self, sequence_name):
        """
        Hay un timeline o visor con ese titulo. Por titulo y no con
        getTimelineEditor(seq): medido, devuelve el editor activo para
        cualquier secuencia, aunque no este abierta.
        """
        for widget in iter_live_widgets():
            try:
                class_name = widget.metaObject().className()
                if ("TimelineEditor" in class_name or "Foundry::Storm::UI::Viewer" in class_name) \
                        and widget.windowTitle() == sequence_name:
                    return True
            except Exception:
                continue
        return False

    def _leave_sequence(self, project, sequence_name):
        """Antes de borrar el timeline activo, va a otro para que su tab se cierre."""
        target = timeline_memory.recall_last_sequence(project)
        if target == sequence_name:
            target = None
        if not target:
            try:
                others = [s.name() for s in project.sequences() if s.name() != sequence_name]
            except Exception:
                others = []
            target = others[0] if others else None
        if target:
            debug_print(f"[BorrarTimeline] Se deja el activo: vuelta a '{target}'")
            switch_to_sequence(target, target_project=project, force_cleanup=True)
            return
        try:
            path = project.path()
        except Exception:
            path = ""
        self._go_to_other_open_project(path)

    # =========================
    #   SAVE INCREMENTAL
    # =========================
    def save_incremental(self, project, item):
        """
        Guarda el proyecto abierto como version +1 (v012 -> v013), como File >
        Save As con el numero subido.

        Si en disco ya hay una version mayor (la guardo otro, o hay una v014
        suelta), pregunta si guardar como la mas alta +1: nunca pisa un archivo.
        """
        try:
            name, path = project.name(), project.path()
        except Exception as e:
            debug_print(f"[SaveIncremental] Proyecto invalido: {e}")
            return

        plan = row_actions.plan_incremental_save(path)
        debug_print(f"[SaveIncremental] {name} | path={path} | plan={plan}")
        if not plan["ok"]:
            show_warning(self, "Save incremental", plan["error"])
            return

        target, label = plan["next_path"], plan["next_label"]
        if plan["conflict"]:
            if os.path.exists(plan["next_path"]):
                reason = f"{os.path.basename(plan['next_path'])} already exists on disk."
            else:
                reason = f"There is already a newer version on disk ({plan['highest_label']})."
            text = f"{reason}\n\nSave {name} as {plan['free_label']} instead?"
            if not ask_question(
                self, "Save incremental", text,
                yes_text=f"Save as {plan['free_label']}", no_text="Cancel",
            ):
                debug_print("[SaveIncremental] Cancelado por conflicto de version")
                return
            target, label = plan["free_path"], plan["free_label"]

        if os.path.exists(target):  # carrera: aparecio entre el plan y ahora
            show_warning(self, "Save incremental", f"{os.path.basename(target)} already exists.")
            return

        try:
            project.saveAs(target)
        except Exception as e:
            debug_print(f"[SaveIncremental] saveAs fallo: {e}")
            show_warning(self, "Save incremental", f"Couldn't save {os.path.basename(target)}:\n{e}")
            return

        # Lo pedido contra lo que quedo: la API de saveAs esta poco documentada.
        # Foundry anota que con kProjectSaveDontChangeProjectPath deja el path
        # vacio; sin flags deberia quedar apuntando al archivo nuevo.
        try:
            after_path, after_name = project.path(), project.name()
        except Exception:
            after_path, after_name = "", ""
        debug_print(
            f"[SaveIncremental] pedido={target} | existe={os.path.exists(target)} "
            f"| path despues={after_path} | name despues={after_name}"
        )
        if not os.path.exists(target):
            show_warning(self, "Save incremental", f"{os.path.basename(target)} wasn't written to disk.")
            return
        if row_actions.normalize_path(after_path) != row_actions.normalize_path(target):
            try:
                project.setPath(target)
                debug_print(f"[SaveIncremental] path corregido a {target}")
            except Exception as e:
                debug_print(f"[SaveIncremental] setPath fallo: {e}")

        self._flash_after_save[item.project_key()] = time.time()
        self.start_scan()

    def take_flash_after_save(self, key):
        """La fila rearmada pregunta si tiene que iluminar su version (una sola vez)."""
        started = self._flash_after_save.pop(key, None)
        return bool(started and time.time() - started < 15)

    # =========================
    #   UPLOAD TO WASABI
    # =========================
    def upload_state_for(self, key):
        """(estado, mensaje, archivo) de la subida de una fila, para pintarla al rearmarse."""
        entry = self._uploads.get(key)
        if not entry:
            return STATE_IDLE, "", ""
        return entry["state"], entry.get("message", ""), entry.get("file", "")

    def _set_upload_state(self, key, state, message="", file_name=""):
        entry = self._uploads.get(key)
        if state in (STATE_IDLE, STATE_OK):
            # El check lo sostiene la fila; el panel ya no tiene nada pendiente
            self._uploads.pop(key, None)
        elif entry is not None:
            entry["state"], entry["message"] = state, message
        item = self.project_items.get(key)
        if item is not None:
            item.set_upload_state(state, message, file_name or (entry or {}).get("file", ""))

    def upload_project(self, project, item):
        """
        Sube el .hrox abierto a su espejo en Wasabi con FileManager S3
        (--upload-file). FileManager S3 hace la subida, muestra el progreso en
        su Activity y pregunta si el archivo ya existe; al terminar deja un
        marcador .json que este panel lee para mostrar ok o error en la fila.
        """
        key = item.project_key()
        if self._uploads.get(key, {}).get("state") == STATE_BUSY:
            return  # ya esta subiendo: el click no lanza otra
        try:
            name, path = project.name(), project.path()
        except Exception as e:
            debug_print(f"[Upload] Proyecto invalido: {e}")
            return
        if not path or not os.path.isfile(path):
            show_warning(self, "Upload to Wasabi", f"{name} has no saved file on disk to upload.")
            return

        modified = None
        try:
            modified = bool(project.modifiedSinceLastSave())
        except Exception as e:
            debug_print(f"[Upload] modifiedSinceLastSave() fallo: {e}")
        if modified:
            answer = ask_save_discard_cancel(
                self, "Upload to Wasabi",
                f"{name} has unsaved changes. The upload sends the file saved on disk.\n\n"
                "Save before uploading?",
                save_text="Save and upload", discard_text="Upload saved file",
            )
            debug_print(f"[Upload] Cambios sin guardar | respuesta: {answer}")
            if answer == "cancel":
                return
            if answer == "save":
                try:
                    project.save()
                except Exception as e:
                    show_warning(self, "Upload to Wasabi", f"Couldn't save {name}:\n{e}")
                    return

        file_name = os.path.basename(path)
        notify_dir = row_actions.get_notify_dir()
        try:
            os.makedirs(notify_dir, exist_ok=True)
            from LGA_NKS_Shared.LGA_NKS_FileManagerS3Launcher import (
                build_filemanagers3_command,
                resolve_context_mode,
            )
            cmd = build_filemanagers3_command(
                row_actions.build_upload_args(path, notify_dir),
                desarrollo=True,
                script_dir=FILEMANAGERS3_SCRIPT_DIR,
                context_mode=resolve_context_mode(),
            )
            debug_print(f"[Upload] Ejecutando: {cmd}")
            subprocess.Popen(cmd, shell=False)
        except Exception as e:
            debug_print(f"[Upload] No se pudo lanzar FileManager S3: {e}")
            self._uploads[key] = {"path": "", "file": file_name, "state": STATE_ERROR,
                                  "message": "", "started": time.time()}
            self._set_upload_state(key, STATE_ERROR, f"FileManager S3 couldn't be started ({e})", file_name)
            return

        self._uploads[key] = {
            "path": row_actions.normalize_path(path),
            "file": file_name,
            "state": STATE_BUSY,
            "message": "",
            "started": time.time(),
        }
        self._set_upload_state(key, STATE_BUSY, file_name=file_name)
        if not self._upload_poll_timer.isActive():
            self._upload_poll_timer.start()

    def _poll_upload_markers(self):
        """Lee los marcadores de FileManager S3 y pasa cada fila a ok o error."""
        pending = {k: v for k, v in self._uploads.items() if v.get("state") == STATE_BUSY}
        if not pending:
            self._upload_poll_timer.stop()
            return

        for marker_path, data in row_actions.read_markers(row_actions.get_notify_dir()):
            paths = row_actions.marker_paths(data)
            key = next((k for k, v in pending.items() if v["path"] in paths), None)
            if key is None:
                # Ilegible, o de una subida que este panel ya no espera
                if data is None or row_actions.marker_age_seconds(marker_path) > row_actions.ORPHAN_MARKER_TTL_SECONDS:
                    row_actions.safe_remove(marker_path)
                continue
            row_actions.safe_remove(marker_path)
            pending.pop(key, None)
            success, message = row_actions.marker_result(data)
            debug_print(f"[Upload] Marcador {os.path.basename(marker_path)} | {key} | ok={success} | {message}")
            if success:
                self._set_upload_state(key, STATE_OK)
            elif row_actions.is_cancel_marker(data):
                self._set_upload_state(key, STATE_IDLE)
            else:
                self._set_upload_state(key, STATE_ERROR, message)

        now = time.time()
        for key, entry in pending.items():
            if now - entry["started"] > row_actions.UPLOAD_TIMEOUT_SECONDS:
                debug_print(f"[Upload] Sin marcador tras {row_actions.UPLOAD_TIMEOUT_SECONDS}s: {key}")
                self._set_upload_state(key, STATE_IDLE)

    def _finish_context_switch(self, mode, backend_changed_to=None):
        """
        Segunda mitad del toggle: el switch de timeline y, despues, el aviso.

        El switch congela el repintado de la ventana principal y procesa eventos
        adentro. Todo lo que rearme UI en ese lapso queda sin dibujar hasta que
        NKS pierde y recupera el foco. Por eso el aviso a los paneles suscriptos
        va despues, y el escaneo propio (ya largado) difiere su display.
        """
        self._return_to_context_timeline(mode)
        try:
            # Recien despues de que el INI quedo escrito: los paneles suscriptos
            # releen el contexto y tienen que ver el valor nuevo, no el viejo.
            notify_context_change(mode)
        except Exception as e:
            debug_print(f"Error avisando el cambio a '{mode}': {e}")
        if backend_changed_to is not None:
            try:
                notify_backend_change(backend_changed_to)
            except Exception as e:
                debug_print(
                    f"Error avisando el cambio de backend a '{backend_changed_to}': {e}"
                )

    def _return_to_context_timeline(self, mode):
        """Vuelve al ultimo timeline usado en `mode`, si hay uno y su proyecto sigue abierto."""
        try:
            target = timeline_memory.recall_context(mode)
            if not target:
                return
            project, seq_name = target
            switch_to_sequence(seq_name, target_project=project)
            # El switch reinicia el log: esta linea queda como primera traza visible.
            debug_print(f"[Memoria] Toggle a '{mode}': vuelta a '{seq_name}' de {project.name()}")
        except Exception as e:
            debug_print(f"Error volviendo al timeline del contexto '{mode}': {e}")

    def eventFilter(self, obj, event):
        """Manejar eventos de hover para botones y labels"""
        return UIManager.eventFilter(self, obj, event)

    def start_scan(self):
        self._scan(by_user=False)

    def on_refresh_clicked(self):
        self._scan(by_user=True)

    def _scan(self, by_user):
        ScanManager.start_scan(self)
        self._restart_auto_refresh_timer()
        self._refresh_data_notice()
        # En otro hilo, y solo si la base local paso su limite.
        local_sync.request_update(local_sync.PANEL_MAX_AGE_SEC, by_user=by_user)

    def set_info_text(self, text):
        """El contador de abajo de la lista. Mientras ShotSync sincroniza, ahi se dice eso."""
        self._info_text = text
        self._refresh_info_label()

    def _refresh_info_label(self):
        self.info_label.setText(
            "Updating ShotSync..." if local_sync.is_updating() else self._info_text
        )

    def _on_local_data_updated(self, context):
        """Empezo un sync de la base local, termino o se dejo de esperar (LGA_NKS_LocalSync)."""
        if not is_widget_alive(self) or context != get_context_mode():
            return
        self._refresh_info_label()
        self._refresh_backend_toggle()
        self._refresh_data_notice()
        if local_sync.is_updating(context):
            return
        known = local_sync.known(context)
        if known is not None and known.error:
            debug_print(f"ShotSync no se pudo poner al dia: {known.error} {known.detail}")
        previous_colors = dict(PROJECT_COLORS)
        load_project_colors()
        in_settings = self.settings_widget is not None and (
            self.content_stack.currentWidget() is self.settings_widget
        )
        if PROJECT_COLORS != previous_colors and self.project_items and not in_settings:
            # Lo mismo que al terminar un escaneo: espera si un switch congelo la ventana.
            ScanManager.on_scan_finished(
                self, self.proyectos_encontrados, self.proyectos_abiertos
            )

    def _refresh_data_notice(self):
        """Muestra u oculta el aviso de que se esta leyendo una base que no esta al dia."""
        # Recien cambiado el contexto, la lista todavia es la del otro.
        listed = self.proyectos_encontrados if self._listed_context == get_context_mode() else []
        notice = local_sync.panel_notice(
            projects=[proyecto["vfx_folder"] for proyecto in listed]
        )
        if notice is not None:
            self.data_notice_label.setText("\n".join(notice.sentences))
            for action, button in self.data_notice_buttons.items():
                button.setVisible(action in notice.actions)
        self.data_notice.setVisible(notice is not None)

    def on_use_other_app_clicked(self):
        """`Use PipeSync` o `Use ShotSync` del aviso: la que se usaria sola.

        Alcanza con dejar de elegir a mano. Asi, quien pasa a PipeSync vuelve a
        ShotSync apenas se actualiza.
        """
        self.set_backend_mode("")

    def on_open_shotsync_clicked(self):
        if not local_sync.open_shotsync():
            show_warning(self, "Open ShotSync", "Could not open ShotSync on this computer.")

    def on_scan_finished(self, proyectos_encontrados, proyectos_abiertos):
        ScanManager.on_scan_finished(self, proyectos_encontrados, proyectos_abiertos)

    def on_scan_error(self, error_msg):
        ScanManager.on_scan_error(self, error_msg)

    def update_projects_display(self):
        # Diagnostico: si esto sale False, la lista se esta rearmando mientras un
        # switch de secuencia tiene congelado el repintado.
        try:
            debug_print(
                f"[Freeze] Display de proyectos con repintado de la ventana principal="
                f"{hiero.ui.mainWindow().updatesEnabled()}"
            )
        except Exception:
            pass
        # Se releen los colores en cada display para que un cambio hecho en PipeSync
        # se vea con un Refresh, sin reiniciar Hiero.
        load_project_colors()
        ProjectHandler.update_projects_display(self)
        self._refresh_data_notice()  # en client depende de que proyectos hay en la lista
        # Siempre volver a la vista principal después de actualizar
        self.show_projects_view()

    def on_project_click(self, proyecto_info):
        ProjectHandler.on_project_click(self, proyecto_info)

    def reimport_panel(self):
        """Recarga el panel usando el script externo de smart reload"""
        debug_print("🔄 BOTÓN REIMPORT PRESIONADO - Iniciando recarga del panel...")
        try:
            # 🔄 RECARGAR COLORES DESDE PIPESYNC ANTES DEL RELOAD
            debug_print("🔄 Recargando colores desde PipeSync antes del reimport...")
            load_project_colors()
            debug_print("✅ Colores recargados desde PipeSync")

            script_path = os.path.join(
                os.path.dirname(__file__), "LGA_NKS_Projects_Panel_py", "LGA_NKS_Projects_Panel_Smart_Reload.py"
            )
            if os.path.exists(script_path):
                import importlib.util

                spec = importlib.util.spec_from_file_location(
                    "LGA_NKS_Projects_Panel_Smart_Reload", script_path
                )
                module = importlib.util.module_from_spec(spec)
                spec.loader.exec_module(module)

                module.main()
                debug_print("Ejecutado LGA_NKS_Projects_Panel_Smart_Reload script.")
            else:
                debug_print(f"Script not found at path: {script_path}")
        except Exception as e:
            debug_print(f"Error durante reimportación: {e}")
            show_warning(self, "Error", f"Error durante reimportación:\n{str(e)}")

    def _run_project_tool(self, script_name, action_label):
        """Carga una accion de proyecto desde su script y ejecuta main()."""
        script_path = os.path.join(
            os.path.dirname(__file__), "LGA_NKS_Projects_Panel_py", script_name
        )
        debug_print(f"Ejecutando {action_label}: {script_path}")

        try:
            if not os.path.isfile(script_path):
                raise FileNotFoundError(script_path)

            module_name = f"lga_projects_panel_{os.path.splitext(script_name)[0]}"
            spec = importlib.util.spec_from_file_location(module_name, script_path)
            if spec is None or spec.loader is None:
                raise ImportError(f"No se pudo crear el loader para {script_name}")

            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            entry_point = getattr(module, "main", None)
            if not callable(entry_point):
                raise AttributeError(f"{script_name} no expone main()")

            entry_point()
            debug_print(f"{action_label} completado")
            return True
        except Exception as e:
            debug_print(f"Error ejecutando {action_label}: {e}")
            show_warning(
                self,
                action_label,
                f"Couldn't run {action_label}.\n\n{e}",
            )
            return False

    def organize_project(self):
        """Organiza los clips del proyecto activo en bins segun su ruta."""
        return self._run_project_tool(
            "LGA_NKS_OrganizeProject.py", "Organize Project"
        )

    def clean_project(self):
        """Elimina del proyecto activo los clips que no estan en uso."""
        return self._run_project_tool("LGA_NKS_CleanProject.py", "Clean Project")

    def on_update_project_click(self, newer_version_info):
        """Manejar el click en el botón de update para actualizar proyecto a versión más nueva"""
        ProjectHandler.on_update_project_click(self, newer_version_info)

    # =========================
    #       SETTINGS VIEW
    # =========================
    def show_settings_view(self):
        if not self.settings_widget:
            self._build_settings_view()
        else:
            # La vista se construye una sola vez, pero los colores viven en la DB de
            # PipeSync y pueden haber cambiado desde la ultima apertura.
            self._populate_settings_colors()
            # Y las tasks dependen del contexto, que el toggle cambia en caliente.
            self._refresh_track_names()
        if self.content_stack and self.settings_widget:
            self.content_stack.setCurrentWidget(self.settings_widget)
            # Actualizar la etiqueta de cuenta regresiva cada vez que se muestra settings
            self._update_next_refresh_label()

    def _refresh_track_names(self):
        """Rehace la seccion Track names con las tasks del contexto activo."""
        if populate_track_names_section is None:
            return
        try:
            populate_track_names_section(getattr(self, "track_names_container", None))
        except Exception as exc:
            debug_print(f"No se pudo refrescar la seccion Track names: {exc}")

    def show_projects_view(self):
        if self.content_stack and self.projects_container:
            self.content_stack.setCurrentWidget(self.projects_container)

    def _build_settings_view(self):
        self.settings_widget = QtWidgets.QWidget()
        layout = QtWidgets.QVBoxLayout(self.settings_widget)
        layout.setContentsMargins(10, 10, 10, 10)
        layout.setSpacing(6)  # Espaciado más pequeño entre items

        # IMPORTANTE: Configurar para que NO expanda espacios automáticamente
        self.settings_widget.setSizePolicy(QtWidgets.QSizePolicy.Preferred, QtWidgets.QSizePolicy.Fixed)

        # Auto-refresh interval (label + dropdown en fila horizontal)
        interval_row = QtWidgets.QHBoxLayout()
        interval_row.setContentsMargins(0, 0, 0, 0)
        interval_row.setSpacing(8)

        interval_label = QtWidgets.QLabel("Auto-refresh")

        # Ruta para icono SVG de flecha (triángulo sólido)
        arrow_icon_path = os.path.join(os.path.dirname(__file__), "LGA_NKS_Projects_Panel_py", "down_arrow.svg")
        arrow_icon_url = QtCore.QUrl.fromLocalFile(arrow_icon_path).toString()

        # Aplicar estilo elegante al dropdown con flecha y separador DENTRO del botón
        dropdown_stylesheet = f"""
            QComboBox {{
                background-color: #2d2d2d;
                border: 1px solid #555555;
                border-radius: 3px;
                color: #d8d8d8;
                padding: 2px 24px 2px 8px;  /* espacio derecho para separador + flecha */
                min-height: 24px;
            }}
            QComboBox:hover {{
                background-color: #3d3d3d;
                border: 1px solid #777777;
            }}
            QComboBox::drop-down {{
                border-left: 1px solid #555555; /* separador vertical interno */
                background: transparent;
                width: 20px;
                subcontrol-origin: padding;
                subcontrol-position: right center;
            }}
            QComboBox::down-arrow {{
                image: url("{arrow_icon_url}");
                width: 10px;
                height: 6px;
                margin-right: 4px;
                margin-top: 3px;
            }}
            QComboBox QAbstractItemView {{
                background-color: #2d2d2d;
                border: 1px solid #555555;
                border-radius: 3px;
                color: #d8d8d8;
                selection-background-color: #443a91;
                selection-color: #ffffff;
            }}
        """

        self.settings_timer_dropdown = QtWidgets.QComboBox()
        self.settings_timer_dropdown.setFixedWidth(95)  # Ancho suficiente para texto + flecha integrada
        self.settings_timer_dropdown.setStyleSheet(dropdown_stylesheet)
        for key in ["never", "5min", "10min", "15min", "30min", "1h", "2h"]:
            self.settings_timer_dropdown.addItem(key, key)

        # Orden correcto: label primero, luego dropdown
        interval_row.addWidget(interval_label)
        interval_row.addWidget(self.settings_timer_dropdown)
        interval_row.addStretch(1)  # Empujar elementos a la izquierda

        current_interval_key = self._load_auto_refresh_interval()
        idx = self.settings_timer_dropdown.findData(current_interval_key)
        if idx >= 0:
            self.settings_timer_dropdown.setCurrentIndex(idx)

        layout.addLayout(interval_row)

        # Línea de próximo auto-refresh
        self.next_refresh_label = QtWidgets.QLabel("Next in: --")
        self.next_refresh_label.setStyleSheet("color: #888888; font-size: 13px; margin: 0px;")
        self.next_refresh_label.setSizePolicy(QtWidgets.QSizePolicy.Preferred, QtWidgets.QSizePolicy.Fixed)
        self.next_refresh_label.setMinimumHeight(20)
        layout.addWidget(self.next_refresh_label, alignment=QtCore.Qt.AlignLeft)

        # Actualizar la etiqueta con el estado actual del timer
        self._update_next_refresh_label()

        # Línea en blanco antes del título de projects colors
        layout.addWidget(QtWidgets.QLabel(""))

        # Projects colors list. Es SOLO VISIBILIDAD: los colores salen de la DB de
        # PipeSync y se editan en su Project Settings tab, para que sean los mismos
        # en todas las maquinas.
        colors_label = QtWidgets.QLabel("Project colors")
        colors_label.setStyleSheet("font-weight: bold; font-size: 14px; color: #d8d8d8;")
        layout.addWidget(colors_label)

        colors_hint = QtWidgets.QLabel(
            "Read-only. Edit them in PipeSync or ShotSync > Project Settings."
        )
        colors_hint.setStyleSheet("color: #888888; font-size: 11px;")
        layout.addWidget(colors_hint)

        self.settings_rows = []
        self.settings_list_container = QtWidgets.QWidget()
        self.settings_list_layout = QtWidgets.QVBoxLayout(self.settings_list_container)
        self.settings_list_layout.setContentsMargins(0, 0, 0, 0)
        self.settings_list_layout.setSpacing(4)  # Reducir espacios entre filas de colores
        layout.addWidget(self.settings_list_container)

        self._populate_settings_colors()

        # Línea en blanco antes de los nombres de track
        layout.addWidget(QtWidgets.QLabel(""))

        # Seccion informativa: si falla, la vista de Settings sigue andando.
        if build_track_names_section is not None:
            try:
                self.track_names_container = build_track_names_section()
                layout.addWidget(self.track_names_container)
            except Exception as exc:
                debug_print(f"No se pudo armar la seccion Track names: {exc}")

        # Línea en blanco antes de los botones Cancel y Save
        layout.addWidget(QtWidgets.QLabel(""))

        # Save / Cancel buttons - alineados con los botones X de las filas
        # El layout padre ya tiene 10px de margen izquierdo, así que ajustamos
        # ancho real necesario: 140 + 4 + 40 + 4 + 30 - 10 = 208px
        buttons_container = QtWidgets.QHBoxLayout()
        buttons_container.setContentsMargins(40, 0, 0, 0)  # ✅✅ Margen izquierdo para alinear con botones X
        buttons_container.setSpacing(10)

        # Aplicar estilo dinámico a los botones Cancel y Save
        button_style = "#443a91"
        border_color = calculate_dynamic_border(button_style)
        hover_color = calculate_dynamic_hover(button_style)

        button_stylesheet = f"""
            QPushButton {{
                background-color: {button_style};
                border: 1px solid {border_color};
                border-radius: 3px;
                color: #d8d8d8;
                padding: 0px 0px;
                min-height: 24px;
            }}
            QPushButton:hover {{
                background-color: {hover_color};
            }}
            QPushButton:pressed {{
                background-color: {button_style}aa;
            }}
        """

        cancel_btn = QtWidgets.QPushButton("Cancel")
        save_btn = QtWidgets.QPushButton("Save")
        cancel_btn.setFixedWidth(70)
        save_btn.setFixedWidth(70)
        cancel_btn.setStyleSheet(button_stylesheet)
        save_btn.setStyleSheet(button_stylesheet)
        cancel_btn.clicked.connect(self._on_settings_cancel)
        save_btn.clicked.connect(self._on_settings_save)

        buttons_container.addWidget(cancel_btn)
        buttons_container.addWidget(save_btn)
        buttons_container.addStretch(1)  # Empujar botones a la izquierda dentro del margen

        layout.addLayout(buttons_container)

        # AÑADIR STRETCH AL FINAL PARA EVITAR ESPACIOS FLEX ENTRE ELEMENTOS
        layout.addStretch(1)

        # Insert settings widget into stack
        if self.content_stack:
            self.content_stack.addWidget(self.settings_widget)

    def _populate_settings_colors(self):
        """Rellena la lista read-only de colores con lo que hay ahora en PipeSync."""
        if not self.settings_list_layout:
            return

        for i in reversed(range(self.settings_list_layout.count())):
            item = self.settings_list_layout.itemAt(i)
            if item.widget():
                item.widget().setParent(None)
        self.settings_rows = []

        load_project_colors()

        if PROJECT_COLORS:
            for name, color in sorted(PROJECT_COLORS.items()):
                self._add_settings_row(name, color)
            return

        # Sin esto el vacio se leeria como "no hay proyectos con color asignado",
        # cuando en realidad lo que falta es el sync de la app.
        empty_label = QtWidgets.QLabel(
            f"No colors yet: {get_backend_label()} has not synced on this computer."
        )
        empty_label.setStyleSheet("color: #888888; font-style: italic; font-size: 12px;")
        empty_label.setWordWrap(True)
        self.settings_list_layout.addWidget(empty_label)

    def _add_settings_row(self, name, color):
        """Fila read-only: nombre del proyecto y su swatch de color, tal como vienen de PipeSync."""
        row_widget = QtWidgets.QWidget()
        row_layout = QtWidgets.QHBoxLayout(row_widget)
        row_layout.setContentsMargins(0, 0, 0, 0)
        row_layout.setSpacing(8)

        name_label = QtWidgets.QLabel(name)
        name_label.setFixedWidth(140)
        name_label.setStyleSheet("color: #d8d8d8; font-size: 12px;")

        swatch_border_color = calculate_dynamic_border(color)
        swatch = QtWidgets.QLabel()
        swatch.setFixedSize(16, 16)
        swatch.setStyleSheet(
            f"background-color: {color}; border: 1px solid {swatch_border_color}; border-radius: 3px;"
        )
        set_custom_tooltip(
            swatch,
            TOOLTIPS["project_color"].format(
                name=name,
                color=color,
                app=get_backend_label(resolve_project_backend(name).backend),
            ),
        )

        hex_label = QtWidgets.QLabel(color)
        hex_label.setStyleSheet("color: #888888; font-size: 11px;")

        row_layout.addWidget(name_label)
        row_layout.addWidget(swatch)
        row_layout.addWidget(hex_label)
        row_layout.addStretch(1)

        self.settings_list_layout.addWidget(row_widget)
        self.settings_rows.append({"widget": row_widget, "name": name, "color": color})

    def _on_settings_cancel(self):
        self.show_projects_view()

    def _on_settings_save(self):
        # Lo unico editable del panel de settings es el intervalo: los colores son
        # read-only y se editan en PipeSync.
        interval_key = self.settings_timer_dropdown.currentData()
        self._save_auto_refresh_interval(interval_key)

        self._apply_auto_refresh_interval(interval_key)
        self.show_projects_view()
        self.start_scan()

    # --- Auto refresh helpers ---
    def _load_auto_refresh_interval(self):
        ini_path = Path(__file__).parent / "LGA_NKS_Projects_Panel.ini"
        if not ini_path.exists():
            return "never"
        config = configparser.ConfigParser()
        config.read(ini_path, encoding="utf-8")
        return config.get("General", "AutoRefreshInterval", fallback="never")

    def _save_auto_refresh_interval(self, key):
        ini_path = Path(__file__).parent / "LGA_NKS_Projects_Panel.ini"
        config = configparser.ConfigParser()
        if ini_path.exists():
            config.read(ini_path, encoding="utf-8")
        if "General" not in config:
            config["General"] = {}
        config["General"]["AutoRefreshInterval"] = key
        with open(ini_path, "w", encoding="utf-8") as f:
            config.write(f)

    def _apply_auto_refresh_interval(self, key):
        minutes = AUTO_REFRESH_OPTIONS.get(key, 0)
        if minutes <= 0:
            self.auto_refresh_timer.stop()
            self._update_next_refresh_label()
            return
        self.auto_refresh_timer.start(minutes * 60 * 1000)
        self._update_next_refresh_label()

    def _restart_auto_refresh_timer(self):
        if self.auto_refresh_timer.isActive():
            self.auto_refresh_timer.start(self.auto_refresh_timer.interval())
        self._update_next_refresh_label()

    def _on_auto_refresh_timeout(self):
        if self.refresh_button.isEnabled():
            self.start_scan()
        self._update_next_refresh_label()

    def _update_next_refresh_label(self):
        """Actualiza la etiqueta de cuenta regresiva del auto-refresh."""
        if not hasattr(self, "next_refresh_label") or self.next_refresh_label is None:
            return
        if not self.auto_refresh_timer.isActive():
            self.next_refresh_label.setText("Next in: --")
            return
        remaining_ms = self.auto_refresh_timer.remainingTime()
        if remaining_ms < 0:
            self.next_refresh_label.setText("Next in: --")
            return
        minutes = max(1, int(round(remaining_ms / 60000.0)))
        self.next_refresh_label.setText(f"Next in: {minutes} min")


# Crear la instancia del widget y añadirlo al gestor de ventanas de Hiero
# SOLO si AUTO_CREATE_PANEL está activado (controlado por smart reload)
if AUTO_CREATE_PANEL:
    projectsPanel = ProjectsPanel()
    wm = hiero.ui.windowManager()
    wm.addWindow(projectsPanel)
