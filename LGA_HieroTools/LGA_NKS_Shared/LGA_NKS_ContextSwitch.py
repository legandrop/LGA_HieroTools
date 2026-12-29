"""
____________________________________________________________________

  LGA_NKS_ContextSwitch v1.01 | Lega

  Gate y bus del switch Studio/Client de los paneles.

  El switch existe para UN solo usuario: el que va y viene entre estudio y
  cliente en la misma PC. El resto de la
  gente tiene un contexto FIJO, definido por el zip que instalo, y nunca lo
  cambia en caliente.

  Por eso todo lo dinamico esta detras de `has_context_switch()`:

    - si el gate da False, `subscribe()` y `notify()` no hacen absolutamente
      nada. No se crea el QObject, no se conecta ninguna senal, no queda ningun
      callback vivo. El panel arma sus botones una vez en __init__ leyendo
      `get_context_mode()` y ahi termina;
    - si da True, recien ahi se instancia el bus.

  El gate se memoiza a nivel de modulo porque resolverlo implica leer y
  desencriptar `config.secure`. Projects Panel y ViewerTL ya lo resolvian cada
  uno por su cuenta; pasando por aca se hace una sola vez por sesion de Hiero.

  v1.01: El login sale de ShotSync; el perfil de PipeSync queda de respaldo.
  v1.00: Version inicial.
____________________________________________________________________

"""

# Unico login habilitado para cambiar de contexto en caliente. Se compara
# contra el login de studio (no el del contexto activo): en modo client el
# login puede ser el de la editora del cliente.
SWITCH_USER_LOGIN = "lega@wanka.tv"

# None = todavia no se resolvio. "" = se resolvio y no hay login.
_normal_login = None
_bus = None
_backend_bus = None
_backend_dispatch_connected = False
_backend_callbacks_unkeyed = []
_backend_callbacks_by_key = {}


def _read_normal_login():
    """Mail con el que se entro a ShotSync en studio, leido de su perfil local.

    No se le pregunta a la app: los paneles lo piden al abrir Hiero y esa consulta
    los haria esperar. El perfil de PipeSync es el respaldo de quien trabaja en un
    proyecto que sigue en Flow y todavia no entro a ShotSync.
    """
    try:
        try:
            from LGA_NKS_Shared import SecureConfig_Reader as reader
        except ImportError:
            import SecureConfig_Reader as reader
        login = reader.get_shotsync_login("ShotSync") or reader.get_flow_login_for_profile(
            "PipeSync"
        )
        return str(login or "").strip().lower()
    except Exception:
        return ""


def get_normal_login():
    """
    Login de studio de quien usa la PC, en minusculas, memoizado por sesion.

    Resolverlo implica leer y desencriptar `config.secure`. Sin cache lo hacian
    por separado el Projects Panel (dos veces: el panel y el UIManager) y el
    ViewerTL Panel, cada uno en su arranque.
    """
    global _normal_login
    if _normal_login is None:
        _normal_login = _read_normal_login()
    return _normal_login


def has_context_switch():
    """
    True solo para el usuario que puede alternar contexto en caliente.

    El resultado no cambia dentro de una sesion de Hiero: depende de quien entro a
    ShotSync en studio, no del contexto activo.
    """
    return get_normal_login() == SWITCH_USER_LOGIN


def _get_bus():
    """Instancia el bus la primera vez que se lo pide. Solo se llama con gate True."""
    global _bus
    if _bus is None:
        from LGA_NKS_Shared.LGA_QtAdapter_HieroTools import QtCore

        class _ContextBus(QtCore.QObject):
            # Emite el modo nuevo ya normalizado ("studio" | "client").
            contextChanged = QtCore.Signal(str)

        _bus = _ContextBus()
    return _bus


def subscribe(callback):
    """
    Conecta `callback(mode)` al cambio de contexto.

    Devuelve False y no hace nada si el usuario no tiene el switch, que es el
    caso de todos salvo uno. El caller no necesita chequear nada antes.
    """
    if not has_context_switch():
        return False
    try:
        _get_bus().contextChanged.connect(callback)
    except Exception:
        return False
    return True


def notify(mode):
    """Avisa a los paneles suscriptos. No-op si no hay switch."""
    if not has_context_switch():
        return False
    try:
        _get_bus().contextChanged.emit(str(mode))
    except Exception:
        return False
    return True


def _get_backend_bus():
    """Instancia el bus del switch de backend (PipeSync | ShotSync)."""
    global _backend_bus
    if _backend_bus is None:
        from LGA_NKS_Shared.LGA_QtAdapter_HieroTools import QtCore

        class _BackendBus(QtCore.QObject):
            backendChanged = QtCore.Signal(str)

        _backend_bus = _BackendBus()
    return _backend_bus


def _dispatch_backend_change(backend):
    targets = list(_backend_callbacks_unkeyed) + list(_backend_callbacks_by_key.values())
    for cb in targets:
        try:
            cb(backend)
        except Exception:
            pass


def _ensure_backend_dispatch():
    global _backend_dispatch_connected
    if _backend_dispatch_connected:
        return True
    try:
        _get_backend_bus().backendChanged.connect(_dispatch_backend_change)
        _backend_dispatch_connected = True
        return True
    except Exception:
        return False


def unsubscribe_backend_change(callback=None, key=None):
    """Desconecta un callback del bus de backend (opcionalmente por clave)."""
    removed = False
    if key is not None:
        prev = _backend_callbacks_by_key.get(key)
        if prev is not None and (callback is None or prev is callback):
            _backend_callbacks_by_key.pop(key, None)
            removed = True
    if callback is not None and callback in _backend_callbacks_unkeyed:
        _backend_callbacks_unkeyed[:] = [
            cb for cb in _backend_callbacks_unkeyed if cb is not callback
        ]
        removed = True
    return removed


def subscribe_backend_change(callback, key=None):
    """Conecta `callback(backend)` al cambio de backend PipeSync/ShotSync.

    Si se indica `key`, reemplaza cualquier callback anterior con esa misma
    clave para evitar duplicados o fugas al recargar un modulo/panel.
    """
    if not callable(callback):
        return False
    _ensure_backend_dispatch()
    if key is not None:
        _backend_callbacks_by_key[key] = callback
    elif callback not in _backend_callbacks_unkeyed:
        _backend_callbacks_unkeyed.append(callback)
    return True


def notify_backend_change(backend):
    """Emite el cambio de backend ('pipesync' | 'shotsync') a los suscriptores."""
    val = str(backend)
    if _ensure_backend_dispatch():
        try:
            _get_backend_bus().backendChanged.emit(val)
            return True
        except Exception:
            pass
    _dispatch_backend_change(val)
    return True
