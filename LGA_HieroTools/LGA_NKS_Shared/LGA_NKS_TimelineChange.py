"""
____________________________________________________________________

  LGA_NKS_TimelineChange v1.03 | Lega

  Marca que hay un cambio de timeline en curso, con la ventana principal
  congelada. El cambio procesa eventos con el viewer y el timeline a medio
  cerrar: lo que corre por timer o por red mira window_frozen() y espera.

  v1.03: same_sequence(), para quien vuelve de una espera y mira si el timeline
         sigue siendo el suyo.
  v1.02: Si alguno de los cambios anidados congelo, el de mas afuera descongela.
  v1.01: run_after() guarda el ultimo pedido que llego durante un cambio y lo corre
         cuando termina.
  v1.00: Version inicial, con el congelado que tenian por separado
         LGA_Projects_Panel_SwitchSequence y LGA_NKS_Timeline_Refresh_Wrap.
____________________________________________________________________
"""

from contextlib import contextmanager

# Tope para quien se reagenda hasta que termine el cambio.
MAX_WAIT_S = 30

_depth = 0
_froze = False
_after = None


@contextmanager
def timeline_change(log=None, freeze=True):
    """
    Congela la ventana principal mientras dura el bloque.

    Un cambio puede correr adentro de otro (el de afuera procesa eventos): solo
    el de mas afuera descongela. Y descongela siempre, aunque la ventana ya
    viniera congelada, para que un congelado perdido no quede para siempre.
    """
    global _depth, _froze
    log = log or (lambda _text: None)
    _depth += 1
    try:
        if freeze:
            _froze = True
            _set_updates(False, log)
        yield
    finally:
        _depth -= 1
        if not _depth:
            if _froze:
                _froze = False
                _set_updates(True, log)
            _schedule_after(log)


def run_after(callback):
    """Corre `callback` cuando termine el cambio en curso. Gana el ultimo pedido."""
    global _after
    _after = callback


def _schedule_after(log):
    """Diferido: quien abrio el cambio todavia puede tener trabajo por terminar."""
    global _after
    callback, _after = _after, None
    if callback is None:
        return
    try:
        from LGA_NKS_Shared.LGA_QtAdapter_HieroTools import QtCore

        QtCore.QTimer.singleShot(0, callback)
    except Exception as e:
        log(f"No se pudo programar el pedido pendiente: {e}")


def _set_updates(enabled, log):
    try:
        import hiero.ui

        window = hiero.ui.mainWindow()
        window.setUpdatesEnabled(enabled)
        if enabled:
            window.update()
    except Exception as e:
        log(f"No se pudo {'reactivar' if enabled else 'congelar'} el repintado: {e}")


def in_progress():
    """True dentro de un timeline_change()."""
    return _depth > 0


def same_sequence(one, other):
    """
    True si son la misma secuencia: el mismo objeto, o igual nombre y proyecto,
    que es como la busca el cambio de timeline. False si no se puede saber.
    """
    if one is None or other is None:
        return False
    try:
        return bool(one == other or (
            one.name() == other.name() and one.project() == other.project()))
    except Exception:
        return False


def window_frozen():
    """True durante un cambio de timeline o la apertura de un proyecto desde el panel."""
    try:
        import hiero.ui

        return not hiero.ui.mainWindow().updatesEnabled()
    except Exception:
        return False
