"""
____________________________________________________________________

  LGA_NKS_GcPause v1.00 | Lega

  Pausa el recolector de Python mientras trabaja un hilo propio.

  Python junta basura en el hilo que justo pide memoria: si es uno de
  trabajo, destruye ahi objetos de la interfaz, y eso puede cerrar Nuke
  Studio. Con dos hilos a la vez (un Push y un Create v000) el recolector
  vuelve recien cuando terminaron los dos, en cualquier orden.

  Importarlo siempre como LGA_NKS_Shared.LGA_NKS_GcPause y no recargarlo:
  la cuenta es una sola para todas las tools. Solo desde el hilo principal.

  v1.00: Version inicial.

  Usado por runtime activo:
  - LGA_NKS_Flow_Rev_Panel_py/LGA_NKS_Flow_Push.py
  - LGA_NKS_Flow_Rev_Panel_py/LGA_NKS_Flow_Shot_info.py
  - LGA_NKS_Edit_Panel_py/LGA_NKS_CreateV000.py
____________________________________________________________________
"""

import gc

_holds = []
_was_enabled = False


def pause_gc():
    """Pausa el recolector. Devuelve la funcion que suelta esta pausa; repetirla no hace nada."""
    global _was_enabled
    if not _holds:
        _was_enabled = gc.isenabled()
    hold = object()
    _holds.append(hold)
    gc.disable()

    def resume():
        if hold in _holds:
            _holds.remove(hold)
            if not _holds and _was_enabled:
                gc.enable()

    return resume
