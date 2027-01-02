"""
____________________________________________________________________

  LGA_NKS_BurnIn_Fast v1.00 | Lega

  Lo que dibuja LGA BurnIn: tres Text2 (fondos, texto y texto en rojo)
  para lo de abajo y tres para lo de arriba; los costados girados
  prenden tres mas por lado. Cada uno tiene un solo mensaje. El mensaje lo arma el motor TCL (LGA_NKS_BurnIn_Fast.tcl) una
  vez por cuadro, sin llamar a python.

  Este modulo corre solo cuando cambia algo: aplica() escribe la
  configuracion en el interprete TCL de Nuke y los valores fijos en los
  Text2; tablas() hace lo mismo con el colorspace, el track y el TC de
  aPlate de cada clip de la secuencia, que no viajan en la metadata.
  Si falta la fuente, el .tcl o el .json queda un ERROR en el log.

  v1.00: Version inicial. Reemplaza 26 Text2 y unas 100 expresiones, la
         mayoria [python].
____________________________________________________________________
"""

import hashlib
import json
import math
import os
import re

import LGA_NKS_BurnIn_Layout as bi_layout

DIR = os.path.dirname(os.path.abspath(__file__))
METRICS = os.path.join(DIR, "LGA_NKS_BurnIn_Fast.json")
TCL = os.path.join(DIR, "LGA_NKS_BurnIn_Fast.tcl")
TEXT_FAMILY = "LGA BurnIn Text"
BACK_FAMILY = "LGA BurnIn Back"
STYLES = ("Regular", "SemiBold", "Bold")
LAYERS = ("Back", "Text", "Red")
# Bloques de renglones, cada uno con sus tres Text2: el principal, los dos costados girados y el de arriba. La GPU que gasta
# un Text2 depende del area de su bloque: lo de arriba va aparte para no cubrir el cuadro entero.
LIENZOS = ("", "_L", "_R", "_T")
# La caja del texto baja esto (en tamanos de letra) para que la linea de base caiga donde va (calibrado en el visor).
BASE_FS = 0.2

# Partes de una tabla: colorspace, track y TC de aPlate.
PARTES = ("cs", "tk", "pl")
# tablas: {secuencia: nombre de su tabla}; datos: {tabla: sus partes}; activa: la ultima secuencia pedida;
# clips: (secuencia, sus clips con el colorspace leido, sus tracks con el nombre leido).
_state = {"tcl": False, "tablas": {}, "datos": {}, "activa": "", "clips": ("", [], []), "n": 0}
_PM = re.compile(r"[0-9a-f]{10}\.([0-9a-f]{10})")


def _error(key, message):
    import LGA_NKS_BurnIn_Logic as bi_logic

    bi_logic._log_error_once("fast:" + key, message)


def tq(v):
    """Un valor como UNA palabra TCL, sin que TCL interprete nada."""
    s = str(v)
    if s == "":
        return '""'
    return "".join(c if c.isalnum() else "\\u%04x" % ord(c) if ord(c) < 0x10000 else c for c in s)


def tl(items):
    return "{" + " ".join(items) + "}"


def _num(v):
    return repr(round(float(v), 5))


def asegura_tcl():
    """Registra el motor y las medidas de la fuente, una vez por sesion. False (y ERROR en el log) si no se puede."""
    if _state["tcl"]:
        return True
    try:
        import nuke

        with open(TCL, encoding="utf-8") as f:
            motor = f.read()
        with open(METRICS, encoding="utf-8") as f:
            medidas = json.load(f)["m"]
        nuke.tcl(motor)
        for i, st in enumerate(STYLES):
            nuke.tcl("array set ::lga_ba {%s}" % " ".join("%d,%s {%d %d %d}" % ((i, u) + tuple(m)) for u, m in medidas[st].items()))
    except Exception as exc:
        _error("motor", "el BurnIn no se va a dibujar: no se pudo cargar el motor ({} / {}): {}".format(
            os.path.basename(TCL), os.path.basename(METRICS), exc))
        return False
    _state["tcl"] = True
    _revisa_fuentes()
    return True


def _revisa_fuentes():
    """ERROR en el log si Nuke no tiene las fuentes del efecto: sin ellas dibuja otra letra o nada."""
    try:
        import nuke

        hay = set((str(f[0]), str(f[1])) for f in nuke.getFonts() if len(f) >= 2)
    except Exception as exc:
        _error("fuentes", "no se pudo leer la lista de fuentes de Nuke: {}".format(exc))
        return False
    faltan = [f for f in [(BACK_FAMILY, "Regular")] + [(TEXT_FAMILY, s) for s in STYLES] if f not in hay]
    if faltan:
        _error("fuentes", "Nuke no tiene {}: el BurnIn sale vacio o con otra letra. Van en LGA_NKS_Shared/fonts y Nuke las "
               "lee al arrancar".format(", ".join("%s %s" % f for f in faltan)))
    return not faltan


def grilla(D, p, varias, denso, h, medio):
    """(n, k): el alto D entre la primera y la ultima linea se parte en n pasos y cada linea ocupa k.
    Asi un solo interlineado sirve para lo de arriba y lo de abajo."""
    if not varias and not denso:
        return 2, 2
    mejor = None
    for k in (2, 4, 6, 8):
        n = max(2, int(round(D * k / p / 2.0)) * 2) if medio else max(1, int(round(D * k / p)))
        if denso and D / n > h:
            continue
        err = abs(D / n * k - p)
        if mejor is None or err < mejor[0] - 0.15:
            mejor = (err, n, k)
        if err <= 0.35:
            break
    return mejor[1], mejor[2]


def _slot(vk, hk, ancla, borde, lineas):
    return tl([vk, hk, _num(ancla), borde, tl(tl(linea) for linea in lineas)])


def config(arr, W, H, look):
    """Todo lo fijo, en px del formato. look: size (fraccion), pad, radius, mode, labels, style, custom1/2, mask,
    res [(w, h)], ext, fps (None = el del timeline)."""
    fs = float(max(8, int(round(look["size"] * H))))
    pad, mode = float(look["pad"]), int(look["mode"])
    h = bi_layout.line_height(fs, pad)
    m, g, vg = bi_layout.MARGIN_FRAC * H, bi_layout.GAP_FS * fs, bi_layout.LINE_GAP_FS * fs
    p = h + vg
    ix, iy = bi_layout.mask_inset(look["mask"], W, H)
    girado = arr.get("sides") == "rotated"
    # todo apoyado en px enteros: con la linea de base en una fraccion, Nuke redondea cada letra por su lado y el renglon ondula
    base = float(round(iy + m))
    D = round(H - iy - m - h) - base
    anclas = {"l": ix + m, "r": W - ix - m, "c": W / 2.0}
    main, lados, varias, lateral = [], {"ml": None, "mr": None}, False, False
    for s in bi_layout.SLOTS:
        lineas = arr["slots"][s]
        if not lineas:
            continue
        if s in lados:
            borde = s[1]
            if girado:
                lados[s] = lineas
                continue
            vk, hk, lateral = "m", s[1], True
        else:
            vk, hk, borde = s[0], s[1], s[0]
        varias = varias or len(lineas) > 1
        main.append((vk, hk, anclas[hk], borde, lineas))
    denso = mode == 1 and any(arr["slots"][s] for s in lados)
    nada = (tl(["1", "1", tl([])]), dict(on=False, n=1, paso=p, base=base, blob=None))
    bloques = []
    if main and not denso and not lateral:
        # Lo de abajo y lo de arriba, cada uno en su bloque y con el interlineado exacto. En Band, medio paso por renglon
        # para que la franja no deje huecos.
        k = 2 if mode == 1 else 1
        for borde in "bt":
            slots = [x for x in main if x[3] == borde]
            if slots:
                n = (max(len(x[4]) for x in slots) - 1) * k
                y = base if borde == "b" else float(round(base + D - n * p / k))
                bloques.append((tl([str(n), str(k), tl(_slot(*x) for x in slots)]), dict(on=True, n=n, paso=p / k, base=y, blob=None)))
    else:
        # Con campos derechos en los costados, o franjas en los costados, es un solo bloque con una grilla comun.
        n, k = grilla(D, p, varias, denso, h, lateral)
        bloques.append((tl([str(n), str(k), tl(_slot(*x) for x in main)]),
                        dict(on=bool(main) or mode == 1, n=n, paso=D / n, base=base, blob=None)))
    partido = len(bloques) == 2
    lienzos, geo = [bloques[0][0]], [bloques[0][1]]
    for s, rot in (("ml", 90.0), ("mr", 270.0)):
        lin = lados[s] or []
        N = max(1, len(lin) - 1)
        lienzos.append(tl([str(N), "1", tl([_slot("t", "c", W / 2.0, s[1], lin)] if lin else [])]))
        piv = bi_layout.side_pivot(s[1], W, H, h, ix)
        geo.append(dict(on=bool(lin), n=N, paso=p, base=float(round(H / 2.0 - h / 2.0 - N * p)), blob=(piv[0], piv[1], rot)))
    arriba = bloques[1] if partido else nada
    lienzos.append(arriba[0])
    geo.append(arriba[1])
    rad = max(0.0, min(float(look["radius"]), h / 2.0))
    hb = int(round(h))
    c = {
        "fs": str(int(fs)), "hb": str(hb), "ov": str(int(math.ceil(61 * hb / 2048.0))),
        "h": _num(h), "pad": _num(pad), "g": _num(g), "vg": _num(vg), "p": _num(p), "m": _num(m),
        "W": _num(W), "ix": _num(ix), "iy": _num(iy),
        "st": str(STYLES.index(look["style"])), "modo": str(mode), "girado": str(int(girado)), "partido": str(int(partido)),
        "cap": str(min(100, int(round(rad * 200.0 / h)))),
        "lf": tq("Frame: " if look["labels"] else ""),
        "lt": tq("TC: " if look["labels"] else ""),
        "lk": tq("Track: " if look["labels"] else ""),
        "custom1": tq(look["custom1"]), "custom2": tq(look["custom2"]),
        "res": tl("%dx%d" % r for r in sorted(look["res"])),
        "ext": tl(tq(e) for e in look["ext"]),
        "fps": tq("" if look["fps"] is None else "%g" % look["fps"]),
        "lienzos": tl(lienzos),
    }
    return c, geo, dict(fs=fs, h=float(hb), H=float(H), W=float(W))


def registra(c):
    """Guarda la configuracion en TCL con un nombre que sale de su contenido y lo devuelve."""
    import nuke

    texto = " ".join("%s %s" % kv for kv in sorted(c.items()))
    ident = _nombre(texto)
    if not _existe("::lga_bc_%s(fs)" % ident):
        # ponytail: no se borran las que ya nadie usa (~1 KB cada una, una por cambio de look).
        nuke.tcl("array set ::lga_bc_%s {%s}" % (ident, texto))
    return ident


def _nombre(texto):
    return hashlib.md5(texto.encode("utf-8")).hexdigest()[:10]


def _existe(variable):
    import nuke

    return str(nuke.tcl("info exists " + variable)) == "1"


# ── Tablas del timeline: colorspace y track por clip, TC de aPlate por tramo ──


def clave(seq):
    """Identidad de una secuencia: su guid (el objeto Python cambia en cada llamada) y la ruta del proyecto, porque dos
    versiones de un mismo proyecto comparten los guid."""
    try:
        base = str(seq.guid())
    except Exception:
        return str(id(seq))
    try:
        proj = seq.project()
        return "%s|%s" % (proj.path() or proj.guid(), base)
    except Exception:
        return base


def _cspace(clip):
    try:
        return str(clip.sourceMediaColourTransform() or "")
    except Exception:
        return ""


def lee_tablas(seq):
    """((colorspace, tracks, aplate), clips, [(track, nombre)]) de la secuencia. De arriba hacia abajo, con los tracks apagados incluidos.
    Un clip que esta en un solo track va sin posiciones: moverlo no cambia nada."""
    cs, tk, pl, clips, tracks = {}, {}, {}, [], []
    for t in reversed(list(seq.videoTracks())):
        nombre = t.name()
        tracks.append((t, nombre))
        ref = nombre.lower() == "aplate"
        for it in t.items():
            try:
                src = it.source()
                clip = src.name()
                a, z = int(it.timelineIn()), int(it.timelineOut())
            except Exception:
                continue
            tk.setdefault(clip, []).append((nombre, a, z))
            color = _cspace(src)
            cs.setdefault(clip, color)
            clips.append((a, z, src, color))
            if not ref:
                continue
            try:
                e = (a, z, int(src.timecodeStart()) + int(it.sourceIn()), float(it.playbackSpeed() or 1.0))
            except Exception:
                continue
            for b in range(a // 64, z // 64 + 1):
                pl.setdefault(b, []).append(e)
    for clip, v in tk.items():
        if len({e[0] for e in v}) == 1:
            tk[clip] = [(v[0][0], "", "")]
    return (cs, tk, pl), clips, tracks


def _abierto(k):
    """True si el proyecto de esa clave sigue abierto (o si no se puede saber)."""
    try:
        import hiero.core

        return any(k.startswith("%s|" % (p.path() or p.guid())) for p in hiero.core.projects())
    except Exception:
        return True


def _bautiza(k, pedida):
    """Nombre de la tabla de una secuencia: el que ya llevan sus efectos, salvo que sea de otra secuencia abierta (un
    efecto pegado, dos versiones del proyecto). «Guardar como» cambia la clave y no el nombre."""
    duenas = {v: c for c, v in _state["tablas"].items()}
    nombre, i = pedida or _nombre(k), 0
    while nombre in duenas:
        if nombre == pedida and not _abierto(duenas[nombre]):
            del _state["tablas"][duenas[nombre]]
            break
        nombre, i = _nombre("%s#%d" % (k, i)), i + 1
    _state["tablas"][k] = nombre
    return nombre


def tablas(seq, releer=True, pedida=""):
    """(nombre de la tabla de la secuencia, partes que cambiaron). Los efectos llevan el nombre en bi_pm y es fijo: una
    edicion cambia la tabla, no el nombre. Con releer, o si no la habia, la lee. pedida: la que ya nombra su efecto."""
    if seq is None or not asegura_tcl():
        return "", ()
    import nuke

    k = _state["activa"] = clave(seq)
    nombre = _state["tablas"].get(k) or _bautiza(k, pedida)
    vieja = _state["datos"].get(nombre)
    if vieja and not releer:
        return nombre, ()
    datos, clips, tracks = lee_tablas(seq)
    _state["clips"] = (k, clips, tracks)
    cambio = tuple(p for i, p in enumerate(PARTES) if vieja is None or vieja[i] != datos[i])
    if cambio:
        textos = (
            ("lga_bcs", lambda v: tq(v)),
            ("lga_btk", lambda v: tl(tl([tq(n), tq(a), tq(z)]) for n, a, z in v)),
            ("lga_bp", lambda v: tl(tl(str(x) for x in e) for e in v)),
        )
        for p, (arr, texto), parte in zip(PARTES, textos, datos):
            if p in cambio:
                nuke.tcl("array unset ::%s_%s; array set ::%s_%s {%s}" % (
                    arr, nombre, arr, nombre, " ".join("%s %s" % (tq(a), texto(v)) for a, v in parte.items())))
        nuke.tcl("set ::lga_bt(%s) 1; array unset ::lga_bm k" % nombre)
        _state["datos"][nombre] = datos
    return nombre, cambio


def suelta_cerrados():
    """Al cerrar un proyecto: no quedan en memoria ni sus clips ni sus tablas."""
    _state["clips"] = ("", [], [])
    for k, nombre in list(_state["tablas"].items()):
        if _abierto(k):
            continue
        del _state["tablas"][k]
        if _state["datos"].pop(nombre, None):
            import nuke

            nuke.tcl("; ".join("array unset ::%s_%s" % (a, nombre) for a in ("lga_bcs", "lga_btk", "lga_bp")) +
                     "; array unset ::lga_bt %s; array unset ::lga_bf %s,*" % (nombre, nombre))


def cambio_sin_aviso(frame):
    """True si paso algo que Nuke no avisa: un track con otro nombre o un clip bajo ese frame con otro colorspace; o si
    no estan a mano los clips de la secuencia activa. Pregunta a los objetos guardados: recorrer la secuencia crearia
    envoltorios nuevos cada vez (Docu_Fuga_Handles.md)."""
    if not _state["activa"] or frame is None:
        return False
    duena, clips, tracks = _state["clips"]
    if duena != _state["activa"]:
        return True
    try:
        if any(t.name() != nombre for t, nombre in tracks):
            return True
    except Exception:
        return True  # un track que ya no existe: se vuelve a leer la secuencia
    return any(a <= frame <= z and _cspace(src) != color for a, z, src, color in clips)


def _cuenta():
    import nuke

    try:
        return int(nuke.tcl("set ::lga_bm(n)") or 0)
    except Exception:
        return 0


def error_del_motor():
    """Anota en el log el error del motor, si hubo, y lo devuelve."""
    if not _state["tcl"]:
        return ""
    import nuke

    error = str(nuke.tcl("set ::lga_bm(err)") or "")
    if error:
        nuke.tcl("set ::lga_bm(err) {}")
        _error("tcl:" + error[:60], "el motor no pudo armar un dato: {}".format(error))
    return error


def novedades():
    """(cuadros armados desde la ultima vez, hay un efecto sin su configuracion o su tabla)."""
    if not _state["tcl"]:
        return 0, False
    import nuke

    n = _cuenta()
    hechos, _state["n"] = n - _state["n"], n
    error_del_motor()
    sin = str(nuke.tcl("set ::lga_bm(sin)") or "0") == "1"
    if sin:
        nuke.tcl("set ::lga_bm(sin) 0")
    return hechos, sin


# ── Puente con el gizmo ───────────────────────────────────────────────────────


def _v(g, n, d):
    try:
        return g[n].value()
    except Exception:
        return d


def look_de(g, W, H):
    import LGA_NKS_BurnIn_Config as bi_config
    import LGA_NKS_BurnIn_Logic as bi_logic

    cfg = bi_logic.get_config(bi_logic._project_name(g))
    use_tl, sizes = bi_logic._res_targets(cfg)
    res = set(sizes) | ({(int(W), int(H))} if use_tl else set())
    return {
        "size": bi_logic._size_fraction(g),
        "pad": _v(g, "bi_text_pad", 28.0),
        "radius": _v(g, "bi_bg_radius", 0.0),
        "mode": int(g["bi_bg_mode"].getValue()),
        "labels": bool(_v(g, "bi_labels", False)),
        "style": bi_logic._weight_style(g),
        "custom1": g["bi_custom1_text"].getText(),
        "custom2": g["bi_custom2_text"].getText(),
        "mask": _v(g, "bi_mask_aspect", 0.0),
        "res": res,
        "ext": [str(e).lstrip(".").lower() for e in cfg.get("compare_res_exts", [])],
        "fps": bi_config.parse_fps(cfg.get("fps_target")),
    }


def _pon(n, knob, val):
    """Escribe un knob interno solo si cambia: cada escritura vuelve a dibujar los cuadros guardados."""
    k = n[knob]
    viejo = k.value()
    if isinstance(val, (tuple, list)):
        igual = isinstance(viejo, (tuple, list)) and len(viejo) == len(val) and all(abs(a - b) < 1e-5 for a, b in zip(viejo, val))
    elif isinstance(val, float):
        igual = not isinstance(viejo, (tuple, list)) and abs(viejo - val) < 1e-5
    else:
        igual = viejo == val
    if igual:
        return False
    k.setValue(val)
    return True


def _pon_fuente(n, familia, estilo):
    k = n["font"]
    partes = [p.strip(" {}") for p in str(k.toScript()).split(" : ")]
    if partes[:2] == [familia, estilo]:
        return False
    k.setValue(familia, estilo)
    return True


def blob_nums(text):
    """Numeros de animation_layers, redondeados (toScript escribe '1024' donde el literal propio dice '1024.0')."""
    out = []
    for tok in str(text or "").replace("{", " ").replace("}", " ").split():
        try:
            out.append(round(float(tok), 3))
        except ValueError:
            out.append(tok)
    return out


def _pon_giro(n, blob):
    """El giro va como literal en el grupo "root transform" del Text2, que tiene que estar seleccionado
    (Docu_SoftEffects_Aprendizajes.md)."""
    texto = "{1 11 %r %r 0 0 1 1 0 0 %r 0}" % tuple(round(x, 4) for x in blob)
    if blob_nums(n["animation_layers"].toScript()) == blob_nums(texto):
        return False
    n["group_animations"].fromScript('{0} imported: 0 selected: 0 items: "root transform"')
    n["animation_layers"].fromScript(texto)
    return True


def tabla_de(g):
    """Tabla que ya nombra el efecto, o "" (recien creado o guardado con el gizmo anterior)."""
    m = _PM.fullmatch(g["bi_pm"].getText() or "")
    return m.group(1) if m else ""


def _quedo_viejo(pm, rev, partes):
    """True si algo dibujado con ese mensaje saldria distinto ahora: faltaba su configuracion o cambio una respuesta de
    la tabla que se uso."""
    import nuke

    q = "%s|%d" % (pm, rev)
    return _existe("::lga_bx(%s)" % q) or (
        bool(partes) and str(nuke.tcl("lga_bi_revisa %s {%s}" % (q, " ".join(partes)))) == "1")


def aplica(g, fmt, tabla=None, forzar=False, partes=()):
    """Lleva los knobs del gizmo a la configuracion TCL y a los Text2 internos. fmt: (ancho, alto). tabla: la de su
    secuencia; None deja la que tiene. partes: las que cambiaron de esa tabla. True si hubo que volver a dibujar."""
    if not asegura_tcl():
        return False
    import LGA_NKS_BurnIn_Logic as bi_logic

    arr = bi_layout.active(bi_layout.parse(bi_logic.layout_text(g)))
    look = look_de(g, *fmt)
    c, geo, d = config(arr, fmt[0], fmt[1], look)
    # bi_pm ("config.tabla") era el mapa de fondos del gizmo anterior: se reusa para que un proyecto guardado con este
    # gizmo no lleve un knob que una version vieja no conoce.
    if tabla is None:
        tabla = tabla_de(g)
    pm = registra(c) + ("." + tabla if tabla else "")
    cambio = False
    col = [float(g["bi_color"].value(i)) for i in range(4)]
    bg = [float(g["bi_bg_color"].value(i)) for i in range(3)]
    for j, suf in enumerate(LIENZOS):
        q = geo[j]
        for capa in LAYERS:
            n = g.node("BI_" + capa + suf)
            back = capa == "Back"
            on = q["on"] and not (back and (look["mode"] == 2 or (look["mode"] == 1 and q["blob"])))
            pasos = [_pon(n, "disable", not on)]
            if on:
                tam = d["h"] if back else d["fs"]
                # El fondo apoya en la caja; el texto, en px enteros para que Nuke no redondee cada letra por su lado.
                y = q["base"] - 0.5 if back else float(round(q["base"] + look["pad"] - BASE_FS * d["fs"]))
                pasos += [
                    _pon(n, "global_font_scale", tam / 100.0),
                    _pon(n, "leading", q["paso"] / tam - 1.0),
                    _pon(n, "box", (0.0, y, d["W"] * 3.0, y + d["H"])),
                    _pon_fuente(n, *((BACK_FAMILY, "Regular") if back else (TEXT_FAMILY, look["style"]))),
                    _pon(n, "opacity", float(_v(g, "bi_bg_opacity" if back else "bi_opacity", 1.0))),
                    _pon(n, "color", bg + [1.0] if back else ([col[0], 0.0, 0.0, col[3]] if capa == "Red" else col)),
                ]
                if not back:
                    pasos += [
                        _pon(n, "enable_shadows", look["mode"] == 2),
                        _pon(n, "shadow_distance", d["H"] / 720.0),
                        _pon(n, "shadow_softness", d["H"] / 540.0),
                    ]
                if q["blob"]:
                    pasos.append(_pon_giro(n, q["blob"]))
            cambio = any(pasos) or cambio
    # bi_pm y bi_rev estan en los mensajes: con escribir uno alcanza para que Nuke vuelva a dibujar. Salvo al volver a
    # una configuracion de antes: Nuke puede tener esos cuadros guardados, con datos anteriores a una edicion.
    rev = int(g["bi_rev"].value())
    otro = g["bi_pm"].getText() != pm
    if otro:
        g["bi_pm"].setValue(pm)
        if not _quedo_viejo(pm, rev, PARTES):
            return True
    if otro or cambio or forzar or _quedo_viejo(pm, rev, partes):
        g["bi_rev"].setValue((rev + 1.0) % 100000.0)
        return True
    return False
