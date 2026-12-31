"""
____________________________________________________________________

  LGA_NKS_TimelineChange v1.00 | Lega

  Marca que hay un cambio de timeline en curso, con la ventana principal
  congelada. El cambio procesa eventos con el viewer y el timeline a medio
  cerrar: lo que corre por timer o por red mira window_frozen() y espera.

  v1.00: Version inicial, con el congelado que tenian por separado
         LGA_Projects_Panel_SwitchSequence y LGA_NKS_Timeline_Refresh_Wrap.
____________________________________________________________________
"""

from contextlib import contextmanager

_depth = 0


@contextmanager
def timeline_change(log=None, freeze=True):
    """
    Congela la ventana principal mientras dura el bloque.

    Un cambio puede correr adentro de otro (el de afuera procesa eventos): solo
    el de mas afuera descongela. Y descongela siempre, aunque la ventana ya
    viniera congelada, para que un congelado perdido no quede para siempre.
    """
    global _depth
    log = log or (lambda _text: None)
    _depth += 1
    try:
        if freeze:
            _set_updates(False, log)
        yield
    finally:
        _depth -= 1
        if freeze and not _depth:
            _set_updates(True, log)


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


def window_frozen():
    """True durante un cambio de timeline o la apertura de un proyecto desde el panel."""
    try:
        import hiero.ui

        return not hiero.ui.mainWindow().updatesEnabled()
    except Exception:
        return False
