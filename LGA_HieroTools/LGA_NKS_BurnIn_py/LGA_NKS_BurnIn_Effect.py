"""
____________________________________________________________________

  LGA_NKS_BurnIn_Effect v1.13 | Lega

  Puente entre los knobs del soft effect LGA_BurnIn y lo que dibuja
  (LGA_NKS_BurnIn_Fast). setup() es el onCreate del gizmo (en su Dot
  interno). schedule_update() junta los pedidos del panel y del
  knobChanged en una sola actualizacion por ciclo de eventos.

  v1.13: El efecto son tres Text2 con valores literales: update_now() los
         escribe con Fast.aplica(). Salen apply_font, apply_layout,
         apply_rotation y apply_panel_map. El formato se busca primero en
         la secuencia activa, sin recorrer las demas, y fuera de Hiero sale
         de la imagen de entrada, al conectarla y antes de cada render.
  v1.12: apply_panel_map() escribe el mapa de fondos (bi_pm) que leen en
         TCL los mensajes de frame, tc, res, fps, date y custom; lo llama
         apply_layout() y solo escribe si cambio.
  v1.11: apply_font() pone LGA Inter Tab (TEXT_FAMILY de la logica) en
         vez de Inter: digitos tabulares, fondo de frame/tc de ancho fijo.
  v1.10: Registro de tiempos [Perf]: update_now() y setup() anotan cuanto
         tardan (fuente, layout, nudge) y marcan la ultima actividad.
  v1.09: Sin BlinkScript (antes LGA_NKS_BurnIn_Blink). Los fondos son
         Text2 con la fuente LGA Shapes del pack (Panel_<Campo> y
         Band_<T/B/L/R>): no dependen de la GPU. Sale todo lo del kernel
         (compilar, atar params, centinela). apply_font() pone tambien la
         fuente de formas (bi_shape_font) y apply_rotation() gira el fondo
         con el mismo blob que su texto. setup() acepta el gizmo o un
         nodo interno.
  v1.08: Performance. Centinela del kernel v0.08 (param kver: recompila
         instancias viejas). nudge() escribe UN knob (bi_rev, que el
         kernel y las cajas de los Text2 leen); el toque de opacidad que
         ensucia los Text2 queda solo para cuando apply_rotation cambio de
         verdad algun blob, y apply_rotation ya no reescribe blobs ni
         pivotes iguales. schedule_update/update_now: actualizacion
         agrupada; mientras corre, el knobChanged ignora los writes propios
         (is_busy).
  v1.07: Mascara del viewer: viewer_mask_aspect() lee la mascara visible
         (estilo Half o Full, cualquier aspect) y apply_mask() la escribe
         en bi_mask_aspect; el pivote de los costados girados la suma.
  v1.06: Panel con mapa. Once campos (FIELDS sale del modulo de layout).
         x/y/w/h de cada panel se atan a field_geo() de la logica (la
         misma geometria que las cajas de los Text2), las franjas del
         modo Band (band_t/b/l/r) y el formato (fmt_w/fmt_h = width /
         height del nodo). apply_layout() traduce el mapa (bi_layout) y
         el modo de fondo a los knobs on/bg/rot de cada campo. La
         rotacion ya no mide nada: los campos de un costado girado rotan
         alrededor de un pivote FIJO por costado (Layout.compute), que
         solo depende del formato, del tamano y del padding.
         _timeline_format() busca la secuencia que contiene el efecto y
         descarta formatos 0x0 (una secuencia vacia activa dejaba el
         pivote en 9.6, 9.6 y los costados fuera del cuadro).
  v1.05: Auditoria de la rotacion. (a) apply_rotation NO pisa el pivote
         de un campo rotado cuando no puede medirlo: en el onCreate el
         Input todavia no tiene stream y bi_text() devuelve '' (medido
         en el log), asi que panel_geo('w') daba 0 y el pivote de los
         campos left/right caia en el borde en vez del centro (los
         center no dependen del ancho: por eso "algunos si, otros no").
         Lo mismo si el formato del timeline no se puede resolver: ya no
         cae a los 640x480 del gizmo. (b) _bind_params re-ata los params
         cuya expresion no es la esperada (instancias viejas quedaban
         con el bind de v1.03 o sin ax/ay/rot). (c) _compile_kernel
         recompila si el kernel cargado no tiene los params de rotacion.
  v1.04: El pivote pasa a knobs literales del gizmo (bi_<f>_ax/ay),
         escritos por apply_rotation y leidos por el kernel: UNA sola
         fuente para texto y fondo (antes cada uno lo calculaba por su
         lado y podian divergir). Radio default de esquinas 11.
  v1.03: Rotacion por campo CABLEADA: apply_rotation() escribe el
         literal en animation_layers[10] del grupo "root transform" de
         cada Text2 (con el grupo seleccionado), pivote = centro del
         panel, mismo pivote bindeado a ax/ay del kernel (texto y
         fondo giran juntos). _timeline_format() para el formato real
         (por API el gizmo reporta 640x480). VALIDADO en NKS (90/270).
  v1.02: 8 campos (agrega custom1/custom2), alto del panel por campo
         (_h_expr, depende del size), y apply_font() que setea el peso
         de Inter (Regular/SemiBold/Bold) en el bi_font invisible.
  v1.01: Los paneles abrazan al texto: w y x medidos por python
         (panel_geo de la logica, con cache) y h/y por expresion
         compartida con los box de los Text2.
  v1.00: Version inicial.
____________________________________________________________________
"""

import LGA_NKS_BurnIn_Fast as bi_fast

def _log(message):
    try:
        import LGA_NKS_BurnIn_Logic as bi_logic

        bi_logic._log("[Effect] " + message)
    except Exception:
        pass


def _gizmo_of(node):
    """Grupo LGA_BurnIn que contiene a un nodo interno, o None."""
    try:
        import nuke

        full = node.fullName()
        if "." in full:
            return nuke.toNode(full.rsplit(".", 1)[0])
    except Exception:
        pass
    return None


def _is_gizmo(node):
    """True si el nodo es el propio LGA_BurnIn (tiene el mapa)."""
    try:
        return "bi_layout" in node.knobs()
    except Exception:
        return False


# ── Formato del timeline ──────────────────────────────────────────────────────


def _has_effect(seq, name):
    for track in seq.videoTracks():
        for sub in track.subTrackItems():
            for item in sub:
                try:
                    if item.node().name() == name:
                        return True
                except Exception:
                    continue
    return False


def _owner_sequences(gizmo, active):
    """Secuencias que contienen un efecto con el nombre de este nodo. El
    nombre (LGA_BurnIn1...) se repite entre secuencias: si la activa lo tiene,
    es esa y no se miran las demas; si no, todas las que lo tengan."""
    found = []
    try:
        name = gizmo.name()
        if active is not None and _has_effect(active, name):
            return [active]
        import hiero.core

        for project in hiero.core.projects():
            found.extend(seq for seq in project.sequences() if _has_effect(seq, name))
    except Exception:
        pass
    return found


def _seq_format(seq):
    try:
        fmt = seq.format()
        w, h = float(fmt.width()), float(fmt.height())
        return (w, h) if w > 0 and h > 0 else None
    except Exception:
        return None


def _timeline_format(gizmo):
    """(width, height) del formato del timeline del efecto, o None.

    Orden: la secuencia activa si contiene el efecto; si no, la primera que
    lo contenga; si no, la activa. Una secuencia sin formato (0x0, medido en
    una secuencia vacia) no cuenta. Como el nombre se repite, la primera puede
    no ser la suya: al activarse cada secuencia el registro vuelve a aplicar
    sus efectos con el formato de ella.

    OJO: gizmo.width()/height() por API devuelve el formato default (640x480),
    NO el del stream (medido): no se usa."""
    try:
        import hiero.ui

        active = hiero.ui.activeSequence()
    except Exception:
        active = None
    ordered = _owner_sequences(gizmo, active)
    if active is not None and active not in ordered:
        ordered.append(active)
    for seq in ordered:
        fmt = _seq_format(seq)
        if fmt is not None:
            return fmt
    return None


def _input_format(gizmo):
    """Formato de la imagen que entra: el unico que hay fuera de Hiero."""
    try:
        source = gizmo.input(0) or gizmo.node("Input1")
        fmt = source.format()
        w, h = float(fmt.width()), float(fmt.height())
        return (w, h) if w > 0 and h > 0 else None
    except Exception:
        return None


def _in_hiero():
    try:
        import nuke

        return bool(nuke.env["studio"] or nuke.env["hiero"])
    except Exception:
        return False


def apply(gizmo, fmt=None, table=None, force=False, parts=()):
    """Lleva los knobs del gizmo a lo que dibuja. True si hubo que volver a dibujar. Sin formato conocido va en UHD
    hasta que se active su secuencia o, fuera de Hiero, hasta que se conecte la entrada."""
    fmt = fmt or _timeline_format(gizmo) or (None if _in_hiero() else _input_format(gizmo)) or (3840.0, 2160.0)
    return bi_fast.aplica(gizmo, fmt, table, force, parts)


_script_hooks = [False]


def _apply_script(*_args):
    """Los efectos de un script (un export, NukeX) toman el formato y el proyecto de su entrada: al cargarlo, antes de cada
    render y al conectarlos. Dentro de Nuke Studio no encuentra los del timeline (no estan en el node graph)."""
    try:
        import nuke

        for node in nuke.allNodes("LGA_BurnIn", recurseGroups=True):
            update_now(node, _input_format(node), force=False, what="script")
    except Exception as exc:
        _log("ERROR aplicando los efectos del script: {}".format(exc))


def _on_input_change():
    """knobChanged de Nuke: en el onCreate todavia no hay entrada."""
    try:
        import nuke

        if nuke.thisKnob().name() == "inputChange":
            node = nuke.thisNode()
            update_now(node, _input_format(node), force=False, what="entrada")
    except Exception as exc:
        _log("ERROR al conectar la entrada: {}".format(exc))


def _report_errors():
    """Despues de cada render de un script: nadie mas mira los errores del motor fuera de Hiero."""
    error = bi_fast.error_del_motor()
    if error:
        import sys

        print("[LGA_BurnIn] ERROR: {}".format(error), file=sys.stderr)


def _ensure_script_hooks():
    if _script_hooks[0]:
        return
    import nuke

    nuke.addBeforeRender(_apply_script)
    if not _in_hiero():
        nuke.addAfterRender(_report_errors)
        nuke.addOnScriptLoad(_apply_script)
        nuke.addKnobChanged(_on_input_change, nodeClass="LGA_BurnIn")
    _script_hooks[0] = True


# ── Actualizacion agrupada ────────────────────────────────────────────────────
#
# Cada setValue en un knob del gizmo invalida el cache del viewer y NKS vuelve
# a renderizar los frames cacheados alrededor del playhead. Todo pedido
# (knobChanged, panel, mascara, tablas) se anota en _pending y se resuelve UNA
# vez por efecto al volver al loop de eventos; mientras corre, el knobChanged
# ignora los writes propios (_busy).

_busy = [False]
_pending = {}
_timer_holder = []


def is_busy():
    return _busy[0]


def schedule_update(gizmo):
    """Pide una actualizacion del efecto, agrupada con todas las que lleguen
    en el mismo ciclo de eventos."""
    if gizmo is None:
        return
    try:
        _pending[gizmo.fullName()] = gizmo
    except Exception:
        return
    if _timer_holder and _timer_holder[0].isActive():
        return
    try:
        from LGA_NKS_Shared.LGA_QtAdapter_HieroTools import QtCore

        if not _timer_holder:
            timer = QtCore.QTimer()
            timer.setSingleShot(True)
            timer.setInterval(0)
            timer.timeout.connect(_flush_pending)
            _timer_holder.append(timer)
        _timer_holder[0].start()
    except Exception:
        _flush_pending()


def _flush_pending():
    items = list(_pending.values())
    _pending.clear()
    for gizmo in items:
        update_now(gizmo)


def update_now(gizmo, fmt=None, force=True, what="actualizacion", table=None, parts=()):
    """Aplica los knobs y ensucia el efecto con un solo write (bi_pm o bi_rev,
    que estan en los mensajes). Con force=False no lo ensucia si no cambio
    nada. Los writes de aca no re-entran al knobChanged. True si hubo que
    volver a dibujar."""
    if gizmo is None:
        return False
    import time

    was_busy, _busy[0] = _busy[0], True
    t0 = time.perf_counter()
    redraw = False
    try:
        redraw = apply(gizmo, fmt, table, force, parts)
    except Exception as exc:
        _log("ERROR en {}: {}".format(what, exc))
    finally:
        _busy[0] = was_busy
    if redraw:
        _perf_update(what, gizmo, t0)
    return redraw


def _perf_update(what, gizmo, t0):
    """Linea [Perf] de una actualizacion."""
    try:
        import time
        import LGA_NKS_BurnIn_Logic as bi_logic

        bi_logic.perf_mark("{} de {}".format(what, gizmo.name()))
        bi_logic.perf_log("{} {}: {:.1f} ms".format(what, gizmo.name(), (time.perf_counter() - t0) * 1000.0))
    except Exception:
        pass


def _aspect_from_name(name):
    """'3:2' -> 1.5, '2.35' -> 2.35; 0.0 si no se entiende."""
    try:
        text = str(name or "").strip()
        if ":" in text:
            num, den = text.split(":", 1)
            return float(num) / float(den)
        return float(text)
    except (TypeError, ValueError, ZeroDivisionError):
        return 0.0


def viewer_mask_aspect():
    """Aspect de la mascara que se ve en el viewer actual, o 0.0 sin mascara.

    Cuenta como mascara cualquier estilo que no sea None (Half, al 50%, ya
    tapa los burn-ins) con los overlays a la vista. El nombre de la mascara
    (maskOverlayName) queda puesto aunque el estilo sea None: por eso se mira
    el estilo (medido en NKS 17: '3:2' con estilo 0). Solo hilo principal."""
    try:
        import hiero.ui

        viewer = hiero.ui.currentViewer()
        if viewer is None or not viewer.overlaysShown():
            return 0.0
        style = viewer.maskOverlayStyle()
        if style == hiero.ui.Player.MaskOverlayStyle.eMaskOverlayNone:
            return 0.0
        return _aspect_from_name(viewer.maskOverlayName())
    except Exception:
        return 0.0


def apply_mask(gizmo, aspect):
    """Escribe el aspect de la mascara en el efecto y lo re-ubica dentro del
    area visible. No hace nada si ya tenia ese valor."""
    try:
        aspect = round(float(aspect), 4)
        if abs(float(gizmo["bi_mask_aspect"].value()) - aspect) < 1e-4:
            return False
    except Exception:
        return False
    was_busy, _busy[0] = _busy[0], True
    try:
        gizmo["bi_mask_aspect"].setValue(aspect)
    finally:
        _busy[0] = was_busy
    update_now(gizmo, what="mascara")
    return True


def _active_table():
    """Tabla de la secuencia activa: la de un efecto recien agregado."""
    try:
        import hiero.ui

        return bi_fast.tablas(hiero.ui.activeSequence(), releer=False)[0]
    except Exception:
        return ""  # fuera de Hiero no hay secuencia


# Lo pone el registro: pide leer las tablas. Un efecto pegado trae la de la secuencia de donde se copio.
on_setup = None


def setup(node):
    """onCreate del gizmo (lo dispara su Dot interno): mascara del viewer y
    todo lo que dibuja. Corre al agregar el efecto y al cargar un proyecto.
    Acepta el gizmo o un nodo interno."""
    try:
        gizmo = node if _is_gizmo(node) else _gizmo_of(node)
        if gizmo is None:
            return
        _ensure_script_hooks()
        # Un efecto recien agregado arranca con la mascara que ya tiene el
        # viewer (el vigia del registro solo avisa cambios).
        aspect = round(viewer_mask_aspect(), 4)
        if abs(float(gizmo["bi_mask_aspect"].value()) - aspect) > 1e-4:
            was_busy, _busy[0] = _busy[0], True
            try:
                gizmo["bi_mask_aspect"].setValue(aspect)
            finally:
                _busy[0] = was_busy
        # Uno cargado de un proyecto conserva la suya: la activa puede ser otra.
        new = not gizmo["bi_pm"].getText()
        update_now(gizmo, force=False, what="setup", table=_active_table() if new else None)
        if on_setup is not None:
            on_setup()
    except Exception as exc:
        _log("ERROR en setup: {}".format(exc))
