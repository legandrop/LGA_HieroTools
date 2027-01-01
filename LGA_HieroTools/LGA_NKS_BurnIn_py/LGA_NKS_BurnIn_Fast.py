"""
____________________________________________________________________

  LGA_NKS_BurnIn_Fast v1.00 | Lega

  Lo que dibuja LGA BurnIn: tres Text2 (fondos, texto y texto en rojo;
  los costados girados prenden tres mas por lado) con un solo mensaje
  cada uno. El mensaje lo arma el motor TCL (LGA_NKS_BurnIn_Fast.tcl) una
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

import LGA_NKS_BurnIn_Layout as bi_layout

DIR = os.path.dirname(os.path.abspath(__file__))
METRICS = os.path.join(DIR, "LGA_NKS_BurnIn_Fast.json")
TCL = os.path.join(DIR, "LGA_NKS_BurnIn_Fast.tcl")
TEXT_FAMILY = "LGA BurnIn Text"
BACK_FAMILY = "LGA BurnIn Back"
STYLES = ("Regular", "SemiBold", "Bold")
LAYERS = ("Back", "Text", "Red")
LIENZOS = ("", "_L", "_R")
# La caja del texto baja esto (en tamanos de letra) para que la linea de base caiga donde va (calibrado en el visor).
BASE_FS = 0.2

_state = {"tcl": False, "ids": set(), "tablas": {}, "clave": "", "clips": ("", []), "n": 0}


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
    bordes = {x[0] for x in main}
    if varias and not denso and len(bordes) == 1 and not lateral:
        # Todo cuelga de un solo borde: el interlineado es el exacto, sin repartir el alto del cuadro.
        n, k, paso = max(len(x[4]) for x in main) - 1, 1, p
        if "t" in bordes:
            base = float(round(base + D - n * p))
    else:
        n, k = grilla(D, p, varias, denso, h, lateral)
        paso = D / n
    lienzos = [tl([str(n), str(k), tl(_slot(*x) for x in main)])]
    geo = [dict(on=bool(main) or mode == 1, n=n, paso=paso, base=base, blob=None)]
    for s, rot in (("ml", 90.0), ("mr", 270.0)):
        lin = lados[s] or []
        N = max(1, len(lin) - 1)
        lienzos.append(tl([str(N), "1", tl([_slot("t", "c", W / 2.0, s[1], lin)] if lin else [])]))
        piv = bi_layout.side_pivot(s[1], W, H, h, ix)
        geo.append(dict(on=bool(lin), n=N, paso=p, base=float(round(H / 2.0 - h / 2.0 - N * p)), blob=(piv[0], piv[1], rot)))
    rad = max(0.0, min(float(look["radius"]), h / 2.0))
    hb = int(round(h))
    c = {
        "fs": str(int(fs)), "hb": str(hb), "ov": str(int(math.ceil(61 * hb / 2048.0))),
        "h": _num(h), "pad": _num(pad), "g": _num(g), "vg": _num(vg), "p": _num(p), "m": _num(m),
        "W": _num(W), "ix": _num(ix), "iy": _num(iy),
        "st": str(STYLES.index(look["style"])), "modo": str(mode), "girado": str(int(girado)),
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
    """Guarda la configuracion en TCL con un nombre que sale de su contenido. Devuelve (nombre, si es nueva)."""
    import nuke

    texto = " ".join("%s %s" % kv for kv in sorted(c.items()))
    ident = hashlib.md5(texto.encode("utf-8")).hexdigest()[:10]
    nueva = ident not in _state["ids"]
    if nueva:
        # ponytail: no se borran las que ya nadie usa (~1 KB cada una, una por cambio de look).
        nuke.tcl("array set ::lga_bc_%s {%s}" % (ident, texto))
        _state["ids"].add(ident)
    return ident, nueva


# ── Tablas del timeline: colorspace y track por clip, TC de aPlate por tramo ──


def clave(seq):
    """Nombre de la tabla de una secuencia (guid: el objeto Python cambia en cada llamada)."""
    try:
        base = str(seq.guid())
    except Exception:
        base = str(id(seq))
    return hashlib.md5(base.encode("utf-8")).hexdigest()[:10]


def _cspace(clip):
    try:
        return str(clip.sourceMediaColourTransform() or "")
    except Exception:
        return ""


def lee_tablas(seq):
    """((colorspace, tracks, aplate), clips) de la secuencia. De arriba hacia abajo, con los tracks apagados incluidos."""
    cs, tk, pl, clips = {}, {}, {}, []
    for t in reversed(list(seq.videoTracks())):
        nombre = t.name()
        ref = nombre.lower() == "aplate"
        for it in t.items():
            try:
                src = it.source()
                clip = src.name()
                a, z = int(it.timelineIn()), int(it.timelineOut())
            except Exception:
                continue
            tk.setdefault(clip, []).append((nombre, a, z))
            if clip not in cs:
                cs[clip] = _cspace(src)
            clips.append((a, z, clip, src))
            if not ref:
                continue
            try:
                e = (a, z, int(src.timecodeStart()) + int(it.sourceIn()), float(it.playbackSpeed() or 1.0))
            except Exception:
                continue
            for b in range(a // 64, z // 64 + 1):
                pl.setdefault(b, []).append(e)
    return (cs, tk, pl), clips


def tablas(seq, releer=True):
    """Deja activa la tabla de la secuencia; con releer (o si no la habia) la rehace. True si hay que volver a dibujar."""
    if seq is None or not asegura_tcl():
        return False
    import nuke

    k = clave(seq)
    cambio = False
    if releer or k not in _state["tablas"]:
        nueva, clips = lee_tablas(seq)
        _state["clips"] = (k, clips)
        if nueva != _state["tablas"].get(k):
            cs, tk, pl = nueva

            def arma(n, pares):
                nuke.tcl("array unset ::%s_%s; array set ::%s_%s {%s}" % (n, k, n, k, " ".join("%s %s" % p for p in pares)))

            arma("lga_bcs", ((tq(a), tq(b)) for a, b in cs.items()))
            arma("lga_btk", ((tq(a), tl(tl([tq(n), str(i), str(o)]) for n, i, o in v)) for a, v in tk.items()))
            arma("lga_bp", ((str(b), tl(tl(str(x) for x in e) for e in v)) for b, v in pl.items()))
            _state["tablas"][k] = nueva
            cambio = True
    if k != _state["clave"]:
        # Si algo se dibujo desde la ultima mirada pudo salir con la tabla de la otra secuencia.
        cambio = cambio or _cuenta() != _state["n"]
        nuke.tcl("set ::lga_bk " + k)
        _state["clave"] = k
    if cambio:
        nuke.tcl("array unset ::lga_bm k")
    return cambio


def suelta_clips():
    """Al cerrar un proyecto: no quedan clips suyos en memoria. La tabla son textos y se vuelve a leer."""
    _state["clips"] = ("", [])


def cambio_colorspace(frame):
    """True si algun clip bajo ese frame cambio de colorspace (Nuke no avisa) o si la tabla activa no tiene sus clips
    a mano. Mira solo los clips de ese frame."""
    tabla = _state["tablas"].get(_state["clave"])
    if not tabla or frame is None:
        return False
    duena, clips = _state["clips"]
    if duena != _state["clave"]:
        return True
    return any(a <= frame <= z and _cspace(src) != tabla[0].get(clip) for a, z, clip, src in clips)


def _cuenta():
    import nuke

    try:
        return int(nuke.tcl("set ::lga_bm(n)") or 0)
    except Exception:
        return 0


def novedades():
    """(cuadros armados desde la ultima vez, hay un efecto sin configuracion). Anota en el log el error del motor, si hubo."""
    if not _state["tcl"]:
        return 0, False
    import nuke

    n = _cuenta()
    hechos, _state["n"] = n - _state["n"], n
    error = nuke.tcl("set ::lga_bm(err)")
    if error:
        nuke.tcl("set ::lga_bm(err) {}")
        _error("tcl:" + str(error)[:60], "el motor no pudo armar un cuadro: {}".format(error))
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

    cfg = bi_logic.get_config(bi_logic._project_name(g, {}))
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


def aplica(g, fmt):
    """Lleva los knobs del gizmo a la configuracion TCL y a los Text2 internos. fmt: (ancho, alto). True si cambio algo."""
    if not asegura_tcl():
        return False
    import LGA_NKS_BurnIn_Logic as bi_logic

    arr = bi_layout.active(bi_layout.parse(bi_logic.layout_text(g)))
    look = look_de(g, *fmt)
    c, geo, d = config(arr, fmt[0], fmt[1], look)
    ident, nueva = registra(c)
    # bi_pm era el mapa de fondos del gizmo anterior: se reusa para que un proyecto guardado con este gizmo no lleve un
    # knob que una version vieja no conoce.
    # Una configuracion nueva obliga a dibujar aunque el knob ya la nombre: es un proyecto recien abierto.
    cambio = nueva
    if g["bi_pm"].getText() != ident:
        g["bi_pm"].setValue(ident)
        cambio = True
    col = [float(g["bi_color"].value(i)) for i in range(4)]
    bg = [float(g["bi_bg_color"].value(i)) for i in range(3)]
    for j, suf in enumerate(LIENZOS):
        q = geo[j]
        for capa in LAYERS:
            n = g.node("BI_" + capa + suf)
            back = capa == "Back"
            on = q["on"] and not (back and (look["mode"] == 2 or (look["mode"] == 1 and j)))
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
    return cambio
