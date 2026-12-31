"""
____________________________________________________________________

  LGA_NKS_ViewerColor v1.00 | Lega

  Gain, gamma y saturation de un viewer, para pasarlos al que lo reemplaza.
  Lo usan el cambio de timeline del Projects Panel y TL Refresh.

  v1.00: Version inicial, sacada de LGA_Projects_Panel_SwitchSequence.
____________________________________________________________________
"""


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
