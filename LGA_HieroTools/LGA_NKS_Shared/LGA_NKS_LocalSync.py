# -*- coding: utf-8 -*-
"""
____________________________________________________________________

  LGA_NKS_LocalSync v1.03 | Lega

  Que la base local de ShotSync esté al día antes de leerla.

  El pack no le pregunta al servidor: compara contra la base que deja la app en
  esta PC. Si la app lleva un rato cerrada, esa base está vieja y un Pull dice
  que no hay cambios cuando sí los hay.

  La regla:
    1. Si se trabaja con ShotSync y su base pasó el límite, se le pide un sync a
       ShotSync (`sync.run`), en un hilo aparte y sin abrir la app.
    2. Si no se pudo, o tarda de más, y nadie eligió la app a mano, en studio se
       usa la más al día de las dos bases. El Projects Panel dice cuál, de cuándo
       es y qué hacer.
    3. Si la persona eligió con el botón, se respeta: sólo se avisa.

  Qué tan al día está una base sale del último sync que anotó la app adentro
  (tabla `sync_status`). La fecha del archivo no sirve: lo nuevo puede quedar
  días en el -wal, y abrir la base ya la cambia.

  La lectura automática cambia de app en un único momento y en el hilo de la
  interfaz (_apply). Las consultas de get_backend_mode() sólo miran el resultado,
  y una operación ya empezada termina con la app con la que empezó
  (project_scope() de LGA_NKS_ProjectBackend).

  v1.03: En client, con las dos apps en la PC, el aviso sale sólo si algún proyecto
         de la lista depende de ShotSync, y lo nombra. A quien usa ShotSync también
         en studio le dice de qué lado falta ingresar. Si ShotSync es anterior a la
         1.12, en client no se la llama ni se la abre: el aviso lo dice, sin botón.
  v1.02: ShotSync se abre con el lado también en `--context`.
  v1.01: A una ShotSync anterior a la 1.11 se le pregunta cada vez: la respuesta
         dice si perdió la sesión, y abierta sin sesión no se actualiza.

  v1.00: Versión inicial.
____________________________________________________________________
"""

import os
import sqlite3
import subprocess
import sys
import threading
import time
import traceback
import types
from collections import deque, namedtuple
from datetime import datetime
from pathlib import Path

try:
    import LGA_NKS_ContextProfile as _ctx
    from LGA_NKS_PipeSyncEvents import is_app_open
    from LGA_NKS_PipeSyncPaths import get_pipesync_db_path
    from LGA_NKS_ProjectBackend import client_apps, shotsync_projects
    from LGA_NKS_ShotSyncCli import (
        CLIENT_NEEDS_UPDATE,
        CLIENT_NEEDS_UPDATE_TEXT,
        ShotSyncCliError,
        client_needs_update,
        find_shotsync_for_data,
        sync_local_db,
    )
except ImportError:
    from LGA_NKS_Shared import LGA_NKS_ContextProfile as _ctx
    from LGA_NKS_Shared.LGA_NKS_PipeSyncEvents import is_app_open
    from LGA_NKS_Shared.LGA_NKS_PipeSyncPaths import get_pipesync_db_path
    from LGA_NKS_Shared.LGA_NKS_ProjectBackend import client_apps, shotsync_projects
    from LGA_NKS_Shared.LGA_NKS_ShotSyncCli import (
        CLIENT_NEEDS_UPDATE,
        CLIENT_NEEDS_UPDATE_TEXT,
        ShotSyncCliError,
        client_needs_update,
        find_shotsync_for_data,
        sync_local_db,
    )

PIPESYNC = _ctx.BACKEND_PIPESYNC
SHOTSYNC = _ctx.BACKEND_SHOTSYNC

# Hasta cuándo sirve la base sin pedir un sync. Al abrir o refrescar el Projects
# Panel alcanza con 5 minutos; un Pull compara estados, y ahí un minuto se nota.
PANEL_MAX_AGE_SEC = 5 * 60.0
PULL_MAX_AGE_SEC = 60.0
# Lo que se espera un sync antes de seguir con lo que haya. El sync no se corta.
WAIT_SEC = 20.0
# Si la última vez ShotSync no contestó, lo más probable es que siga sin red.
_WAIT_AGAIN_SEC = 5.0
_NO_ANSWER = frozenset(("network", "timeout"))

# Las dos apps sincronizan cada 15 minutos: con menos de dos vueltas de
# diferencia están igual de al día, y gana ShotSync.
_AHEAD_SEC = 30 * 60.0
# Tras un fallo, los refrescos que no pidió nadie no insisten por este rato.
_RETRY_SEC = 60.0
_DB_TIMEOUT_SEC = 2.0

# Lo último que se supo de las bases de un contexto. `error` es "" si la de
# ShotSync quedó al día; si no, el código de ShotSync (o "no_projects"), con su
# texto en `detail`. Las horas son segundos desde 1970, o None si esa base no
# existe o no tiene proyectos.
LocalData = namedtuple("LocalData", "context error detail shotsync_at pipesync_at")


class Notice(namedtuple("Notice", "sentences actions")):
    """El aviso para la persona. `actions` son los botones que corresponden:
    "open_shotsync", "use_pipesync" o "use_shotsync"."""

    @property
    def text(self):
        return " ".join(self.sentences)


_REASON_STILL_UPDATING = "ShotSync is still updating."
_REASONS = {
    "not_signed_in": "You are not signed in to ShotSync.",
    "device_pending": "This computer is not approved in ShotSync yet.",
    "network": "ShotSync could not be reached.",
    "timeout": "ShotSync is taking too long to update.",
    "app_outdated": "ShotSync needs a restart to update.",
    "sync_busy": _REASON_STILL_UPDATING,
    "unknown_command": "Open ShotSync to update its data.",
    "binary_not_found": "ShotSync is not installed on this computer.",
    CLIENT_NEEDS_UPDATE: CLIENT_NEEDS_UPDATE_TEXT,
    "no_projects": "Your ShotSync account has no projects yet.",
}
_REASON_DEFAULT = "ShotSync could not be updated."
# Lo que se arregla abriendo la app.
_FIXED_IN_THE_APP = frozenset(
    ("not_signed_in", "device_pending", "app_outdated", "unknown_command", "no_projects")
)
_MONTHS = "Jan Feb Mar Apr May Jun Jul Aug Sep Oct Nov Dec".split()


# Este módulo se carga con dos nombres (con y sin el paquete adelante) y Python
# tiene dos copias: lo que se sabe vive en un único lugar del proceso.
def _shared_state():
    state = sys.modules.get(_ctx.LOCAL_SYNC_STATE)
    if state is None:
        state = types.ModuleType(_ctx.LOCAL_SYNC_STATE)
        # De a un sync por contexto: el que llega segundo espera ese resultado.
        state.locks = {mode: threading.Lock() for mode in (_ctx.MODE_STUDIO, _ctx.MODE_CLIENT)}
        state.attempts = {}  # contexto -> (hora, código, texto) del último intento
        state.data = {}  # contexto -> LocalData
        state.no_answer = set()  # contextos en los que ShotSync no contestó la última vez
        state.use_pipesync = False  # lo mira ContextProfile
        state.updating = []  # un contexto por cada sync en marcha
        state.listeners = {}  # clave -> callback(contexto)
        state.results = deque()
        state.bridge = None
        state.opened_for = None  # contexto en el que se abrió ShotSync desde el aviso
        state = sys.modules.setdefault(_ctx.LOCAL_SYNC_STATE, state)
    return state


_state = _shared_state()


# ---------------------------------------------------------------------------
# De cuándo es cada base
# ---------------------------------------------------------------------------


def _epoch(text):
    """Segundos desde 1970 de una fecha ISO. Con `Z` es UTC; sin zona, la hora local."""
    try:
        # Antes de Python 3.11 fromisoformat no acepta la `Z`.
        return datetime.fromisoformat(str(text).strip().replace("Z", "+00:00")).timestamp()
    except ValueError:
        return None


def _read_base(db_path):
    """(hora del último sync bueno, si tiene proyectos) de una base local."""
    if not os.path.isfile(str(db_path)):
        return None, False
    # Sólo lectura, pero nunca `immutable`: con la app abierta, lo último está en
    # el -wal y así no se vería.
    uri = Path(db_path).resolve().as_uri() + "?mode=ro"
    conn = sqlite3.connect(uri, uri=True, timeout=_DB_TIMEOUT_SEC)
    try:
        last = conn.execute(
            "SELECT MAX(end_time) FROM sync_status"
            " WHERE sync_type = 'flow_to_local' AND status = 'success'"
        ).fetchone()[0]
        has_projects = conn.execute("SELECT EXISTS (SELECT 1 FROM projects)").fetchone()[0]
    except sqlite3.OperationalError as exc:
        if "no such table" not in str(exc):
            raise
        return None, False  # app recién instalada, sin su primer sync
    finally:
        conn.close()
    return _epoch(last), bool(has_projects)


def _is_fresh(synced_at, max_age_sec):
    return synced_at is not None and time.time() - synced_at <= max_age_sec


def _is_ahead(one, other):
    """True si `one` está más al día que `other` por más de dos vueltas de sync."""
    return one is not None and (other is None or one - other > _AHEAD_SEC)


def uses_shotsync(context=None):
    """True si en este contexto se trabaja con ShotSync.

    Sigue siendo True mientras se lee la base de PipeSync porque ShotSync no se
    pudo poner al día: es lo que hay que seguir intentando.
    """
    if (context or _ctx.get_context_mode()) == _ctx.MODE_CLIENT:
        return client_apps()[SHOTSYNC].installed
    return (_ctx.get_chosen_backend() or _ctx.get_preferred_backend()) == SHOTSYNC


def needs_update(target, max_age_sec):
    """True si antes de leer con esa app conviene ponerla al día. No frena la interfaz."""
    if target.backend != SHOTSYNC:
        return False
    try:
        synced_at = _read_base(get_pipesync_db_path(mode=target.mode, backend=SHOTSYNC))[0]
    except sqlite3.Error:
        return False
    return not _is_fresh(synced_at, max_age_sec)


# ---------------------------------------------------------------------------
# Poner al día (fuera del hilo de la interfaz)
# ---------------------------------------------------------------------------


def _bring_up_to_date(context, max_age_sec, by_user, on_start):
    """Deja al día la base de ShotSync. Devuelve (código, texto), vacíos si quedó al día."""
    before = _state.attempts.get(context)
    with _state.locks[context]:
        db_path = get_pipesync_db_path(mode=context, backend=SHOTSYNC)
        if _is_fresh(_read_base(db_path)[0], max_age_sec):
            return "", ""
        if client_needs_update(context):
            return CLIENT_NEEDS_UPDATE, ""
        last = _state.attempts.get(context)
        if last is not None and last[1]:
            # Falló mientras se esperaba el turno, o recién y esto no lo pidió nadie.
            recent = time.monotonic() - last[0] < _RETRY_SEC
            if last is not before or (recent and not by_user):
                return last[1:]
        on_start()
        code, detail = "", ""
        try:
            sync_local_db(context=context)
        except ShotSyncCliError as exc:
            code, detail = exc.error_code or "sync_failed", str(exc)
        _state.attempts[context] = (time.monotonic(), code, detail)
        return code, detail


def _collect(context, with_shotsync, max_age_sec, by_user=False, on_start=lambda: None):
    """Pone al día ShotSync si hace falta y mira cómo quedaron las dos bases."""
    code, detail = "", ""
    if with_shotsync:
        code, detail = _bring_up_to_date(context, max_age_sec, by_user, on_start)
        if code == "unknown_command" and is_app_open(context, SHOTSYNC):
            # Hasta la 1.10 no se le puede pedir, pero abierta se actualiza sola
            # apenas cambia algo: una hora vieja quiere decir que no cambió nada.
            # Sin la sesión iniciada no pasa por acá: contesta "not_signed_in".
            code = ""
    return _look(context, with_shotsync, code, detail)


def _look(context, with_shotsync, code, detail=""):
    """Cómo están las dos bases en este momento, con lo que contestó ShotSync."""
    shotsync_at, shotsync_projects = _read_base(
        get_pipesync_db_path(mode=context, backend=SHOTSYNC)
    )
    pipesync_at, pipesync_projects = None, False
    if context == _ctx.MODE_STUDIO:
        pipesync_at, pipesync_projects = _read_base(
            get_pipesync_db_path(mode=context, backend=PIPESYNC)
        )
    if with_shotsync and not code and not shotsync_projects:
        code = "no_projects"
    return LocalData(
        context,
        code,
        detail,
        shotsync_at if shotsync_projects else None,
        pipesync_at if pipesync_projects else None,
    )


# ---------------------------------------------------------------------------
# Aplicar el resultado (en el hilo de la interfaz)
# ---------------------------------------------------------------------------


def _apply(data):
    """Toma lo que se supo. Acá, y sólo acá, cambia de app la lectura automática."""
    before = _ctx.get_configured_backend_mode()
    _state.data[data.context] = data
    if data.error in _NO_ANSWER:
        _state.no_answer.add(data.context)
    else:
        _state.no_answer.discard(data.context)
    if data.context == _ctx.MODE_STUDIO:
        _state.use_pipesync = bool(data.error) and _is_ahead(data.pipesync_at, data.shotsync_at)
    after = _ctx.get_configured_backend_mode()
    if after != before and _ctx.get_context_mode() == _ctx.MODE_STUDIO:
        from LGA_NKS_Shared.LGA_NKS_ContextSwitch import notify_backend_change

        notify_backend_change(after)


def _tell_listeners(context):
    for callback in list(_state.listeners.values()):
        try:
            callback(context)
        except Exception:
            pass  # un panel cerrado no puede cortarles el aviso a los demás


def on_update(key, callback):
    """`callback(contexto)` cada vez que empieza o termina un sync, en el hilo de la interfaz.

    La clave reemplaza al callback anterior: un panel que se recarga no suma otro.
    """
    _state.listeners[key] = callback


def known(context):
    """Lo último que se supo de las bases de ese contexto (LocalData), o None."""
    return _state.data.get(context)


def is_updating(context=None):
    """True mientras ShotSync está sincronizando por pedido de este módulo."""
    return (context or _ctx.get_context_mode()) in _state.updating


def _get_bridge():
    """La vuelta al hilo de la interfaz. Se crea ahí, la primera vez que hace falta."""
    if _state.bridge is None:
        from LGA_NKS_Shared.LGA_QtAdapter_HieroTools import QtCore

        class _Bridge(QtCore.QObject):
            arrived = QtCore.Signal()

            def __init__(self):
                super(_Bridge, self).__init__()
                self.arrived.connect(self.run_results, QtCore.Qt.QueuedConnection)

            @QtCore.Slot()
            def run_results(self):
                while _state.results:
                    function = _state.results.popleft()
                    try:
                        function()
                    except Exception:
                        traceback.print_exc()  # que uno falle no traba a los demás

        _state.bridge = _Bridge()
    return _state.bridge


def _wait_sec(context):
    return _WAIT_AGAIN_SEC if context in _state.no_answer else WAIT_SEC


def request_update(max_age_sec, context=None, on_done=None, on_start=None, by_user=False):
    """Pone al día la base local sin frenar la interfaz. Se llama desde su hilo.

    `on_start()` corre sólo si hubo que pedir un sync. `on_done()`, una única vez:
    cuando termina o cuando se dejó de esperar, ya con la app que corresponde
    leer. El sync sigue y su resultado se aplica igual. `by_user` es para lo que
    pidió la persona: insiste aunque recién haya fallado.
    """
    from LGA_NKS_Shared.LGA_QtAdapter_HieroTools import QtCore

    context = context or _ctx.get_context_mode()
    with_shotsync = uses_shotsync(context)
    bridge = _get_bridge()
    waiting = [on_done]
    running = []

    def in_ui(function):
        _state.results.append(function)
        bridge.arrived.emit()

    def release():
        callback = waiting.pop() if waiting else None
        if callback is not None:
            callback()

    def started():
        running.append(context)
        _state.updating.append(context)
        _tell_listeners(context)
        if on_start is not None and waiting:
            on_start()

    def finished(data):
        if running:
            _state.updating.remove(context)
        if data is not None:
            _apply(data)
        _tell_listeners(context)
        release()

    def work():
        data = None
        try:
            data = _collect(
                context, with_shotsync, max_age_sec, by_user, lambda: in_ui(started)
            )
        except Exception:
            pass  # una base que justo no se pudo leer: queda lo que ya se sabía
        in_ui(lambda: finished(data))

    def stop_waiting():
        if not waiting:
            return  # ya terminó
        if is_updating(context):
            try:
                _apply(_look(context, with_shotsync, "timeout"))
            except sqlite3.Error:
                pass  # queda lo que ya se sabía
            _tell_listeners(context)
        release()

    threading.Thread(target=work, name="LGA_LocalSync", daemon=True).start()
    QtCore.QTimer.singleShot(int(_wait_sec(context) * 1000), stop_waiting)


# ---------------------------------------------------------------------------
# Lo que se le dice a la persona
# ---------------------------------------------------------------------------


def when_text(epoch, now=None):
    """`12:41` si es de hoy; si no, `Dec 20, 18:10`."""
    moment = datetime.fromtimestamp(epoch)
    today = datetime.fromtimestamp(time.time() if now is None else now)
    clock = moment.strftime("%H:%M")
    if moment.date() == today.date():
        return clock
    return "%s %d, %s" % (_MONTHS[moment.month - 1], moment.day, clock)


def _names_side(context):
    """True si hay que decir de qué lado de ShotSync se habla.

    Quien la usa también en studio ya ingresó ahí: «no ingresaste» le mentiría.
    A quien trabaja sólo en client, el lado no le dice nada.
    """
    return context == _ctx.MODE_CLIENT and _ctx._has_local_shotsync_db()


def _missing_text(projects):
    """`PROJA is not in PipeSync Client.`, con tres nombres como mucho."""
    names = ", ".join(projects[:3])
    if len(projects) > 3:
        names += " and %d more" % (len(projects) - 3)
    return "%s %s not in PipeSync Client." % (names, "is" if len(projects) == 1 else "are")


def _unknown_sentences(projects, data, notice):
    """El aviso cuando un proyecto de la lista no está en ninguna de las dos apps."""
    if data.error == CLIENT_NEEDS_UPDATE:
        return _missing_text(projects), CLIENT_NEEDS_UPDATE_TEXT
    if data.error != "not_signed_in":
        return (_missing_text(projects),) + notice.sentences
    return (
        _missing_text(projects),
        "If %s in ShotSync, sign in there%s."
        % (
            "it is" if len(projects) == 1 else "they are",
            " on the Client side" if _names_side(data.context) else "",
        ),
    )


def _describe(data, backend, updating):
    """Notice de una base que no está al día, o None si no hay nada que decir."""
    chosen = _ctx.get_chosen_backend() if data.context == _ctx.MODE_STUDIO else ""
    error = data.error
    reason = _REASONS.get(error, _REASON_DEFAULT)
    names_side = _names_side(data.context)
    if names_side and error == "not_signed_in":
        reason = "Sign in to ShotSync on the Client side to update it."
    actions = ["open_shotsync"] if error in _FIXED_IN_THE_APP else []

    if backend == SHOTSYNC:
        if data.shotsync_at is None:
            lead = "ShotSync has no %s on this computer yet." % (
                "Client data" if names_side else "data"
            )
        else:
            lead = "ShotSync data is from %s." % when_text(data.shotsync_at)
        if updating:
            return Notice((lead, _REASON_STILL_UPDATING), ())
        if not error:
            return None
        if error == "unknown_command" and _is_fresh(data.shotsync_at, _AHEAD_SEC):
            return None  # recién cerrada: no es para avisar
        sentences = [lead, reason]
        if chosen and _is_ahead(data.pipesync_at, data.shotsync_at):
            sentences.append("PipeSync has newer data, from %s." % when_text(data.pipesync_at))
            actions.append("use_pipesync")
        return Notice(tuple(sentences), tuple(actions))

    if chosen == PIPESYNC:
        if data.pipesync_at is None or not _is_ahead(data.shotsync_at, data.pipesync_at):
            return None
        return Notice(
            (
                "PipeSync data is from %s." % when_text(data.pipesync_at),
                "ShotSync has newer data, from %s." % when_text(data.shotsync_at),
            ),
            ("use_shotsync",),
        )
    if error and data.pipesync_at is not None:
        return Notice(
            ("Using PipeSync data from %s." % when_text(data.pipesync_at), reason),
            tuple(actions),
        )
    return None


def panel_notice(context=None, projects=()):
    """El aviso del Projects Panel, o None si se está leyendo la base al día.

    `projects` son los que muestra el panel. Sólo cuentan en client con las dos
    apps en la PC: si ninguno depende de ShotSync, no hay nada que avisar.
    """
    context = context or _ctx.get_context_mode()
    data = _state.data.get(context)
    if data is None:
        return None
    if context == _ctx.MODE_CLIENT:
        # Con las dos apps cada proyecto lee la suya: el aviso es de ShotSync.
        if not uses_shotsync(context):
            return None
        notice = _describe(data, SHOTSYNC, False)
        if notice is None or not client_apps()[PIPESYNC].installed:
            return notice
        from_shotsync, unknown = shotsync_projects(projects)
        if from_shotsync:
            return notice
        # Un proyecto que no está en ninguna base puede ser de ShotSync, pero sólo
        # mientras ShotSync no haya bajado los suyos.
        if not unknown or data.shotsync_at is not None or data.error == "no_projects":
            return None
        return notice._replace(sentences=_unknown_sentences(unknown, data, notice))
    return _describe(data, _ctx.get_configured_backend_mode(), False)


def data_note(target):
    """Una línea para los resultados de un Pull si comparó contra datos viejos, o ""."""
    data = _state.data.get(target.mode) or LocalData(target.mode, "", "", None, None)
    updating = False
    if target.backend == SHOTSYNC:
        try:
            synced_at = _read_base(get_pipesync_db_path(mode=target.mode, backend=SHOTSYNC))[0]
        except sqlite3.Error:
            return ""
        if _is_fresh(synced_at, PULL_MAX_AGE_SEC):
            return ""
        data = data._replace(shotsync_at=synced_at)
        updating = is_updating(target.mode)
    notice = _describe(data, target.backend, updating)
    return notice.text if notice is not None else ""


# ---------------------------------------------------------------------------
# Abrir ShotSync desde el aviso
# ---------------------------------------------------------------------------


def open_shotsync(context=None):
    """Abre ShotSync para ingresar. Al volver a Hiero se vuelve a intentar el sync.

    Devuelve False si no se pudo abrir.
    """
    context = context or _ctx.get_context_mode()
    exe = find_shotsync_for_data(context=context)
    if not exe:
        return False
    try:
        # El lado va dos veces: hasta la 1.11 la ventana sólo mira la variable, y desde
        # la 1.12 sólo el argumento.
        subprocess.Popen(
            [exe, "--context", context], env=dict(os.environ, SHOTSYNC_CONTEXT=context)
        )
    except OSError:
        return False
    from LGA_NKS_Shared.LGA_QtAdapter_HieroTools import QtCore, QtWidgets

    if _state.opened_for is None:

        def on_state(app_state):
            pending = _state.opened_for
            if app_state != QtCore.Qt.ApplicationActive or not pending:
                return
            known = _state.data.get(pending)
            if known is not None and not known.error:
                _state.opened_for = ""  # ya quedó: no hay nada más que mirar
                return
            request_update(PANEL_MAX_AGE_SEC, context=pending, by_user=True)

        QtWidgets.QApplication.instance().applicationStateChanged.connect(on_state)
    _state.opened_for = context
    return True
