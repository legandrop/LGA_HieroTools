"""
____________________________________________________________________

  LGA_NKS_ViewerColor v1.01 | Lega

  Gain, gamma, saturation y cuadro de un viewer, para pasarlos al que lo reemplaza.
  Lo usan el cambio de timeline del Projects Panel, su memoria de vista y TL Refresh.

  v1.01: valid_frame() descarta el cuadro que da un viewer vacio.
  v1.00: Version inicial, sacada de LGA_Projects_Panel_SwitchSequence.
____________________________________________________________________
"""


def valid_frame(value):
    """
    `value` si es un cuadro de timeline usable; si no, None.

    Un viewer vacio devuelve -2**63 en time(). No hay cuadros negativos
    legitimos: el host rechaza los items con tiempo negativo, y el timecode
    inicial no corre a viewer.time(), que cuenta desde 0.
    """
    if isinstance(value, int) and not isinstance(value, bool) and 0 <= value < 2 ** 31:
        return value
    return None


def get_viewer_color(viewer):
    """Captura gain/gamma/saturation, o None si no se pueden leer."""
    if not viewer:
        return None
    try:
        return {
            "gain": viewer.gain(),
            "gamma": viewer.gamma(),
            "saturation": viewer.saturation(),
        }
    except Exception:
        return None


def apply_viewer_color(viewer, state):
    """Aplica lo que devolvio get_viewer_color()."""
    if not viewer or not state:
        return
    try:
        viewer.setGain(state["gain"])
        viewer.setGamma(state["gamma"])
        viewer.setSaturation(state["saturation"])
    except Exception:
        pass
