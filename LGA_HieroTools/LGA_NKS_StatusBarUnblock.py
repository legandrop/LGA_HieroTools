"""
____________________________________________________________________

  LGA_NKS_StatusBarUnblock v1.01 | Lega

  Saca del hilo de la interfaz la consulta al frame server que la barra de
  estado de Hiero/NKS hace una vez por segundo.

  La barra (hiero/ui/FnStatusBar.py, del host) corre updateStatusBar() cada
  1000 ms en el hilo principal, y adentro llama a
  frameServerInstance.isRunning(0.25): abre una conexion nueva al frame
  server, le pide el estado y ESPERA la respuesta hasta 250 ms. Cuando el
  frame server contesta lento la interfaz se frena hasta un cuarto de cada
  segundo, y si dejo de contestar se frena asi siempre, hasta reiniciarlo.

  Que hace este modulo: le cambia a la barra SU referencia al frame server
  (hiero.ui.mainStatusBar.frameServerInstance) por un intermediario que
  contesta isRunning() al instante con lo ultimo que se supo y renueva ese
  dato en un hilo propio, de a una consulta por vez. Todo lo demas que la
  barra le pide (renderQueue, stop, start) llega al frame server real.
  No toca el modulo del host, ni el timer de la barra, ni el frame server
  que usan los renders y los exports.

  - Lo ultimo que se supo no vence. El intermediario informa "anda" sin
    haberlo comprobado SOLO mientras todavia no hay ninguna respuesta:
    recien instalado, y despues de que la barra reinicia el frame server
    (stop() y start() por el intermediario olvidan el dato). Un "no se
    llega" vencido que pasaba a "anda" escondia el boton de reiniciar con
    el frame server caido, despues de cada pausa larga de la interfaz.
  - "No se llega" sin haberlo comprobado pide las dos cosas: 5 s y 5 ticks
    de la barra sin respuesta del hilo propio. Con una sola, una pausa larga
    del hilo de la interfaz (abrir un proyecto) mostraria el boton por error.
  - stop() y start() esperan a que termine la consulta en curso (como mucho
    su espera mas medio segundo) y no dejan arrancar otra mientras corren:
    el frame server real nunca ve una consulta propia en el medio de un
    reinicio. La respuesta de una consulta de antes del reinicio se descarta.
  - Sin barra de estado, o con una que no tiene la forma esperada, no cambia
    nada y lo anota. restore() deja la barra como estaba y espera al hilo
    propio; kShutdown lo llama.
  - LGA_HIEROTOOLS_STATUSBAR_UNBLOCK=0 en el entorno lo apaga (sirve para
    comparar con y sin).
  - El log (logs/DebugPy_StatusBarUnblock.log) se pisa en cada sesion con
    ventana y lleva el pid en cada linea: si hay dos Nuke Studio abiertos,
    el segundo borra lo del primero y las lineas de los dos se distinguen
    por el pid. Anota la instalacion, el primer pedido de la barra, cuando
    el frame server deja de contestar o vuelve, y un resumen por minuto de
    las respuestas lentas. LGA_HIEROTOOLS_STATUSBAR_LOG lo manda a otro
    archivo: lo usan las instancias de prueba para no pisar el de trabajo.

  Medido y por que: docs/Docu_Fuga_Handles.md, "Tercera causa".

  v1.01: Lo ultimo que se supo ya no vence a los 3 s: vencido pasaba a
         "anda" y con el frame server caido la barra mostraba OK. stop() y
         start() esperan a la consulta en curso y olvidan el dato. El aviso
         de cierre ya no se puede perder. restore() espera al hilo propio.
         El log lleva el pid, puede ir a otro archivo, y anota cuando no
         encuentra la barra, el primer pedido y el error de una consulta.
         Apagado por entorno saca un intermediario ya puesto. __delattr__.
  v1.00: Primera version.
____________________________________________________________________
"""

import os
import threading
import time
import traceback

import hiero.core

from LGA_NKS_Shared.LGA_QtAdapter_HieroTools import QtCore, QtWidgets

ENV_SWITCH = "LGA_HIEROTOOLS_STATUSBAR_UNBLOCK"
ENV_LOG = "LGA_HIEROTOOLS_STATUSBAR_LOG"

REFRESH_TIMEOUT_S = 1.0   # lo que espera el hilo propio; es el default del host para isServerRunning()
SLOW_REPLY_S = 0.1        # una respuesta mas lenta que esto entra en el resumen del log
SUMMARY_EVERY_S = 60.0
UNANSWERED_S = 5.0        # un pedido que nadie contesto en este tiempo...
UNANSWERED_TICKS = 5      # ...y en esta cantidad de ticks de la barra cuenta como "no se llega"
IDLE_MARGIN_S = 0.5       # margen sobre la espera de la consulta para darla por terminada
GUARDED = ("stop", "start")   # lo que la barra llama al reiniciar el frame server

START_RETRIES = 60
START_RETRY_MS = 500

DEBUG = False

_TOOLS_DIR = os.path.dirname(os.path.abspath(__file__))


def _log_path():
    """El log de la sesion. ENV_LOG lo manda a otro archivo."""
    override = (os.environ.get(ENV_LOG) or "").strip()
    if override:
        return override
    return os.path.join(_TOOLS_DIR, "logs", "DebugPy_StatusBarUnblock.log")


LOG_PATH = _log_path()


def debug_print(*message):
    """Log de SESION, con el pid en cada linea: dos sesiones abiertas escriben en el mismo archivo."""
    linea = "[{0}] [pid {1}] {2}".format(time.strftime("%H:%M:%S"), os.getpid(), " ".join(str(m) for m in message))
    if DEBUG:
        print(linea)
    try:
        os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
        with open(LOG_PATH, "a", encoding="utf-8", newline="\n") as handle:
            handle.write(linea + "\n")
    except Exception:
        pass


def _host_name():
    try:
        return str(hiero.core.env.get("VersionString") or "")
    except Exception:
        return ""


def _reset_log():
    try:
        os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
        with open(LOG_PATH, "w", encoding="utf-8", newline="\n") as handle:
            handle.write(
                "Fecha: {0} | pid {1} | {2}\n".format(
                    time.strftime("%Y-%m-%d %H:%M:%S"), os.getpid(), _host_name() or "host sin nombre"
                )
            )
    except Exception:
        pass


class FrameServerStatusProxy(object):
    """Lo que la barra de estado ve en lugar del frame server.

    isRunning() contesta al instante con lo ultimo que se supo; la consulta
    real corre en un hilo propio, de a una. Cualquier otro atributo es el del
    frame server real: por eso lo propio lleva el prefijo _lga_ y no hay
    metodos con nombres comunes (un stop() propio taparia el del frame server,
    que la barra llama al reiniciarlo).

    Dos candados. _lga_lock cuida el estado y nunca se sostiene mientras se
    llama afuera. _lga_query_lock lo tiene quien esta hablando con el frame
    server real: el hilo propio durante una consulta, o el hilo de la interfaz
    durante un stop() o un start() pedidos por la barra."""

    _lga_statusbar_proxy = True

    def __init__(self, real, refresh_timeout=REFRESH_TIMEOUT_S, log=debug_print):
        self._lga_real = real
        self._lga_timeout = refresh_timeout
        self._lga_log = log
        self._lga_lock = threading.Lock()
        self._lga_query_lock = threading.Lock()
        self._lga_wake = threading.Event()
        self._lga_quit = False
        self._lga_known = False        # hay una respuesta que vale
        self._lga_running = True       # esa respuesta
        self._lga_generation = 0       # sube cuando lo que se sabia deja de valer
        self._lga_wanted = False       # hay un pedido sin consulta arrancada
        self._lga_asked_at = None      # desde cuando hay un pedido sin respuesta
        self._lga_asked_ticks = 0
        self._lga_ticks = 0            # pedidos de la barra en toda la sesion
        self._lga_thread = None
        self._lga_queries = 0
        self._lga_slow = []
        self._lga_summary_at = time.monotonic()
        self._lga_last_error = None
        self._lga_saw_bar = False
        self._lga_note_failed = False

    # -- Lo unico que se contesta aca ---------------------------------------

    def isRunning(self, timeout=1):
        """Lo ultimo que se supo, sin esperar. Deja pedida una consulta nueva.

        Mientras no hay ninguna respuesta (recien instalado, o la barra acaba
        de reiniciar el frame server) informa "anda": un "no se llega" sin
        haberlo comprobado mostraria el boton de reiniciarlo. Una respuesta ya
        recibida no vence: tras una pausa larga del hilo de la interfaz vale
        lo ultimo que se supo, y el tick siguiente trae el dato nuevo.

        Si el hilo propio no contesta un pedido en UNANSWERED_S y en
        UNANSWERED_TICKS llamadas, es "no se llega". Las dos condiciones: tras
        una pausa larga del hilo de la interfaz pasa el tiempo pero no los
        ticks, y el hilo propio pudo no haber tenido turno para contestar."""
        now = time.monotonic()
        with self._lga_lock:
            if self._lga_asked_at is None:
                self._lga_asked_at = now
                self._lga_asked_ticks = 0
            self._lga_asked_ticks += 1
            self._lga_ticks += 1
            self._lga_wanted = True
            if (now - self._lga_asked_at) >= UNANSWERED_S and self._lga_asked_ticks >= UNANSWERED_TICKS:
                value = False
            elif self._lga_known:
                value = self._lga_running
            else:
                value = True
            thread = self._lga_thread
            if not self._lga_quit and (thread is None or not thread.is_alive()):
                thread = threading.Thread(target=self._lga_loop, name="LGA_StatusBarUnblock")
                thread.daemon = True
                self._lga_thread = thread
                thread.start()
        self._lga_wake.set()
        return value

    # -- Todo lo demas es del frame server real ---------------------------

    def __getattr__(self, name):
        value = getattr(object.__getattribute__(self, "_lga_real"), name)
        if name in GUARDED and callable(value):
            return object.__getattribute__(self, "_lga_guard")(name, value)
        return value

    def __setattr__(self, name, value):
        if name.startswith("_lga_"):
            object.__setattr__(self, name, value)
        else:
            setattr(self._lga_real, name, value)

    def __delattr__(self, name):
        if name.startswith("_lga_"):
            object.__delattr__(self, name)
        else:
            delattr(self._lga_real, name)

    def _lga_guard(self, name, method):
        """stop() o start() del frame server real, sin una consulta propia en el medio.

        La barra los llama uno detras del otro al reiniciar el frame server,
        con su timer parado. Se espera a que termine la consulta en curso, se
        corre con _lga_query_lock tomado para que no arranque otra, y lo que
        se sabia se olvida antes y despues: es de antes del reinicio.

        Sin esto no se cuelga nada (medido: cortar el contexto de zmq con una
        consulta en vuelo tarda lo mismo que sin ella), pero el getStatus()
        del host deja un ERROR con traceback en la terminal."""

        def call(*args, **kwargs):
            started = time.monotonic()
            self._lga_forget()
            held = self._lga_query_lock.acquire(timeout=self._lga_timeout + IDLE_MARGIN_S)
            waited = time.monotonic() - started
            try:
                return method(*args, **kwargs)
            finally:
                self._lga_forget()
                if held:
                    self._lga_query_lock.release()
                try:
                    self._lga_log(
                        "la barra pidio {0}() del frame server: se olvida el ultimo dato hasta la proxima respuesta{1}".format(
                            name,
                            ""
                            if held
                            else " (la consulta en curso no termino en {0:.0f} ms: se siguio igual)".format(waited * 1000.0),
                        )
                    )
                except Exception:
                    pass

        call.__name__ = name
        return call

    def _lga_forget(self):
        """Lo que se sabia ya no vale, ni lo que conteste una consulta que ya arranco, ni el pedido pendiente."""
        with self._lga_lock:
            self._lga_generation += 1
            self._lga_known = False
            self._lga_wanted = False
            self._lga_asked_at = None
            self._lga_asked_ticks = 0

    # -- El hilo propio ----------------------------------------------------

    def _lga_loop(self):
        while True:
            self._lga_wake.wait()
            # clear() ANTES de mirar _lga_quit. Al reves, un cierre que llega
            # entre las dos lineas pierde su aviso: clear() se lo borra y el
            # hilo queda esperando para siempre.
            self._lga_wake.clear()
            if self._lga_quit:
                return
            with self._lga_query_lock:
                if self._lga_quit:
                    return
                with self._lga_lock:
                    wanted = self._lga_wanted
                    self._lga_wanted = False
                    generation = self._lga_generation
                if not wanted:
                    # El pedido se olvido (la barra reinicio el frame server) o ya se atendio.
                    continue
                # perf_counter: en Windows, monotonic() de este Python avanza de a ~16 ms
                # y una respuesta de 2 ms saldria anotada como 0.
                started = time.perf_counter()
                error = None
                try:
                    value = bool(self._lga_real.isRunning(self._lga_timeout))
                except Exception as exc:
                    # La barra trata una excepcion de la consulta como "no se llega".
                    value = False
                    error = "{0}: {1}".format(type(exc).__name__, exc)
                took = time.perf_counter() - started
                with self._lga_lock:
                    fresh = generation == self._lga_generation
                    first = not self._lga_known
                    previous = self._lga_running
                    if fresh:
                        self._lga_running = value
                        self._lga_known = True
                        self._lga_asked_at = None
                        self._lga_asked_ticks = 0
                    self._lga_queries += 1
                    ticks = self._lga_ticks
            if not fresh:
                continue
            try:
                self._lga_note(first, previous, value, took, error, ticks)
            except Exception:
                # Un fallo al anotar no puede matar el hilo; se deja dicho una vez.
                if not self._lga_note_failed:
                    self._lga_note_failed = True
                    try:
                        self._lga_log("Error anotando el estado (no se repite este aviso):\n" + traceback.format_exc())
                    except Exception:
                        pass

    def _lga_why(self, took, error):
        """Por que una consulta dio "no se llega", para el log."""
        ms = took * 1000.0
        if error:
            return "la consulta fallo a los {0:.0f} ms: {1}".format(ms, error)
        if took < self._lga_timeout * 0.9:
            return (
                "la consulta volvio en {0:.0f} ms, sin agotar la espera: el frame server no esta "
                "arrancado en esta sesion, o contesto que no tiene workers".format(ms)
            )
        return "la consulta agoto la espera: {0:.0f} ms".format(ms)

    def _lga_note(self, first, previous, value, took, error, ticks):
        if first or value != previous:
            if value:
                self._lga_log(
                    "frame server: {0} ({1:.0f} ms)".format("contesta" if first else "volvio a contestar", took * 1000.0)
                )
            else:
                self._lga_log("frame server: no contesta ({0})".format(self._lga_why(took, error)))
        elif error and error != self._lga_last_error:
            self._lga_log("frame server: sigue sin contestar, ahora con otro error ({0})".format(error))
        self._lga_last_error = error
        if ticks and not self._lga_saw_bar:
            self._lga_saw_bar = True
            self._lga_log("la barra de estado ya pide el estado por el intermediario")
        if value and took >= SLOW_REPLY_S:
            self._lga_slow.append(took)
        now = time.monotonic()
        if now - self._lga_summary_at >= SUMMARY_EVERY_S:
            slow = sorted(self._lga_slow)
            if slow:
                self._lga_log(
                    "respuestas lentas en el ultimo minuto: {0}, mediana {1:.0f} ms, maxima {2:.0f} ms "
                    "(con la barra original, cada una frenaba la interfaz hasta 250 ms)".format(
                        len(slow), slow[len(slow) // 2] * 1000.0, slow[-1] * 1000.0
                    )
                )
            self._lga_slow = []
            self._lga_summary_at = now

    def _lga_shutdown(self, wait_s=0.0):
        """Termina el hilo propio; el intermediario no se vuelve a usar.

        Con wait_s espera a que el hilo termine: la consulta en curso tarda
        como mucho su propia espera. Devuelve True si el hilo ya no corre."""
        self._lga_quit = True
        self._lga_wake.set()
        thread = self._lga_thread
        if thread is None or thread is threading.current_thread():
            return True
        if wait_s > 0:
            thread.join(wait_s)
        return not thread.is_alive()


def is_enabled():
    return os.environ.get(ENV_SWITCH, "").strip() != "0"


def _status_bar():
    try:
        import hiero.ui

        return getattr(hiero.ui, "mainStatusBar", None)
    except Exception:
        return None


def install():
    """Pone el intermediario en la barra de estado. Devuelve el intermediario, o None si no habia donde."""
    bar = _status_bar()
    if bar is None or getattr(bar, "isHieroPlayer", False):
        return None
    current = getattr(bar, "frameServerInstance", None)
    if current is None:
        return None
    if getattr(current, "_lga_statusbar_proxy", False):
        # El modulo se recargo: se envuelve el frame server real, no el intermediario anterior.
        real = current._lga_real
        current._lga_shutdown()
    else:
        real = current
    if not callable(getattr(real, "isRunning", None)):
        return None
    proxy = FrameServerStatusProxy(real)
    bar.frameServerInstance = proxy
    # Guardado en hiero.core para sobrevivir a un reimport y poder quitarlo.
    hiero.core._lga_statusbar_unblock = proxy
    return proxy


def _take_out(wait_s=None):
    """Saca el intermediario de la barra y termina su hilo. Devuelve (intermediario, el_hilo_termino); sin intermediario, (None, True)."""
    bar = _status_bar()
    current = getattr(bar, "frameServerInstance", None) if bar is not None else None
    if current is None or not getattr(current, "_lga_statusbar_proxy", False):
        return None, True
    bar.frameServerInstance = current._lga_real
    if wait_s is None:
        wait_s = current._lga_timeout + IDLE_MARGIN_S
    try:
        ended = current._lga_shutdown(wait_s)
    except TypeError:
        # Un intermediario de la version anterior del modulo (recargado en la misma sesion): no sabe esperar.
        current._lga_shutdown()
        ended = False
    hiero.core._lga_statusbar_unblock = None
    return current, bool(ended)


def restore(wait_s=None):
    """Deja la barra con su frame server original y espera a que termine el hilo propio.

    Devuelve True si habia un intermediario puesto. wait_s=0 no espera."""
    return _take_out(wait_s)[0] is not None


def _on_shutdown(event=None):
    """kShutdown: saca el intermediario y espera al hilo propio, para que no quede una consulta en curso cuando el host cierra el frame server."""
    try:
        proxy, ended = _take_out()
        if proxy is not None:
            debug_print(
                "kShutdown: la barra vuelve a su frame server original; el hilo propio {0}".format(
                    "termino" if ended else "sigue en una consulta y termina solo"
                )
            )
    except Exception:
        debug_print("Error en kShutdown:\n" + traceback.format_exc())


def _register_shutdown():
    """Una sola vez por sesion, aunque el modulo se recargue: el registro vive en hiero.core."""
    if getattr(hiero.core, "_lga_statusbar_unblock_shutdown", None) is not None:
        return
    hiero.core.events.registerInterest("kShutdown", _on_shutdown)
    hiero.core._lga_statusbar_unblock_shutdown = _on_shutdown


def _gui_app():
    """Un proceso con interfaz: nunca los -t ni los workers."""
    app = QtWidgets.QApplication.instance()
    return app is not None and isinstance(app, QtWidgets.QApplication)


def _main_window():
    try:
        import hiero.ui

        return hiero.ui.mainWindow()
    except Exception:
        return None


def _has_gui():
    """Solo la sesion de Hiero/NKS con ventana."""
    return _gui_app() and _main_window() is not None


def _start_deferred(attempt=0):
    # Al importar desde el startup la ventana y la barra de estado todavia
    # pueden no existir: se reintenta. El log es de la sesion con interfaz: un
    # proceso sin ella no lo toca, ni para decir que esta apagado.
    if not _gui_app():
        return
    if not is_enabled():
        _reset_log()
        try:
            removed = restore()
        except Exception:
            removed = False
            debug_print("Error quitando el intermediario:\n" + traceback.format_exc())
        debug_print(
            "apagado por {0}=0: {1}".format(
                ENV_SWITCH,
                "se quito el intermediario que estaba puesto" if removed else "la barra de estado queda como viene",
            )
        )
        return
    if _main_window() is None or _status_bar() is None:
        if attempt < START_RETRIES:
            QtCore.QTimer.singleShot(START_RETRY_MS, lambda: _start_deferred(attempt + 1))
        elif _main_window() is not None:
            _reset_log()
            debug_print(
                "no instalado: la sesion tiene ventana pero no hiero.ui.mainStatusBar despues de {0:.0f} s. "
                "La barra de estado sigue consultando al frame server en el hilo de la interfaz".format(
                    START_RETRIES * START_RETRY_MS / 1000.0
                )
            )
        return
    _reset_log()
    try:
        proxy = install()
        if proxy is None:
            debug_print(
                "no instalado: la barra de estado no consulta al frame server o no tiene la forma esperada. No se cambia nada"
            )
        else:
            _register_shutdown()
            debug_print(
                "instalado: la barra consulta al frame server ({0}) sin frenar la interfaz".format(
                    type(proxy._lga_real).__name__
                )
            )
    except Exception:
        debug_print("Error instalando:\n" + traceback.format_exc())


if QtCore.QCoreApplication.instance() is not None:
    QtCore.QTimer.singleShot(0, _start_deferred)
