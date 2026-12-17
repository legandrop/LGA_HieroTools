"""
____________________________________________________________________

  LGA_NKS_ProcessStats v1.00 | Lega

  Devuelve un texto corto con la cantidad de handles del proceso de NKS
  y la de hilos de Python vivos, para escribirlo en el log de una tool
  al empezar y al terminar.

  Existe para rastrear una fuga: medido desde afuera el 2026-12-17, NKS
  17.0v4 sumaba miles de handles de tipo Semaphore con cada Pull, Push y
  Convert to DWAA, y no los soltaba. Comparar el antes y el despues de
  cada corrida en su log dice cual de las tres deja cosas abiertas.

  Nunca levanta una excepcion: si algo falla devuelve "handles=?".
  Detalle: docs/Docu_Fuga_Handles.md

  v1.00: Version inicial.
____________________________________________________________________
"""

import sys
import threading


def process_handle_count():
    """Handles del proceso actual (kernel32.GetProcessHandleCount), o None."""
    if not sys.platform.startswith("win"):
        return None
    try:
        import ctypes
        from ctypes import wintypes

        # Instancia propia de kernel32: declarar argtypes en ctypes.windll.kernel32
        # se lo cambiaria a cualquier otro codigo de NKS que use la misma funcion.
        # Sin argtypes el pseudo-handle -1 de 64 bits da OverflowError.
        kernel32 = ctypes.WinDLL("kernel32", use_last_error=True)
        get_current = kernel32.GetCurrentProcess
        get_current.restype = wintypes.HANDLE
        get_current.argtypes = []
        get_count = kernel32.GetProcessHandleCount
        get_count.restype = wintypes.BOOL
        get_count.argtypes = [wintypes.HANDLE, ctypes.POINTER(wintypes.DWORD)]
        count = wintypes.DWORD(0)
        if get_count(get_current(), ctypes.byref(count)):
            return int(count.value)
    except Exception:
        pass
    return None


def process_stats():
    """Texto para el log: 'handles=N hilos_python=M'. Nunca falla."""
    try:
        handles = process_handle_count()
        try:
            threads = threading.active_count()
        except Exception:
            threads = "?"
        return "handles=%s hilos_python=%s" % (handles if handles is not None else "?", threads)
    except Exception:
        return "handles=?"
