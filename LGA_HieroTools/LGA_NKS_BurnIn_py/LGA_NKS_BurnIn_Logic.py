"""
____________________________________________________________________

  LGA_NKS_BurnIn_Logic v1.19 | Lega

  Config, comparaciones y log del soft effect LGA_BurnIn. Lo que se
  dibuja lo arma LGA_NKS_BurnIn_Fast; bi_ok() queda para los puntos
  rojos del panel. Un error devuelve ok=1.0 y se loguea una sola vez.

  La config se resuelve en LGA_NKS_BurnIn_Config y se cachea por
  proyecto; el modulo de registro invalida el cache en los eventos de
  load/save de proyecto.

  v1.19: Nada de aca corre mientras se dibuja. Salen los textos de los
         campos, la medicion con Qt, el estado por cuadro, los mensajes de
         los fondos y el mapa bi_pm: los reemplaza LGA_NKS_BurnIn_Fast.
  v1.18: El campo cspace ya no recorre el bin en cada corte. Cada
         recorrido deja en memoria un envoltorio de Python por item que
         NKS no libera (3.103 objetos en un proyecto de 2.652 clips), y se
         hacia uno por cada clip nuevo en el visor y otro cada 3 s. Los
         clips se guardan por nombre (_find_project_clip): un recorrido por
         proyecto, y el colorspace se le vuelve a pedir al mismo clip. Un
         nombre nuevo (import, otra version tras un Pull) recorre una vez
         mas; uno que no esta en el bin, a lo sumo una vez por minuto.
  v1.17: Menos trabajo en el hilo principal y padding parejo. Mapa de
         fondos para TCL (panel_map_text, knob bi_pm): frame, tc, res,
         fps, date y custom ya no llaman a python desde sus mensajes. El
         fondo mide la tinta del texto (_measure_ink) y el texto se ubica
         con field_geo('tx'), asi el padding visible es el pedido a los
         cuatro lados. _GLYPH_DY 2 -> 0,5 (re-medido). res, fps y date se
         miden con los digitos normalizados; el frame 0 ya no se esconde.
  v1.16: Prender un track traba menos. Memo de la ultima llamada en
         _frame_state (_fast): dentro de la rafaga de un render solo se
         relee el cuadro que llega y bi_rev; formato, mapa y firma se
         validan cada _FAST_TTL. Metadata del Input sin argumento de tiempo
         y formato con un solo format(). Medido al prender un track en un
         proyecto real: 22-36 us por llamada pasan a 5-8 us.
  v1.15: Frame y TC equivocados en el primer cuadro de un plano. El estado
         se guardaba por (efecto, frame) y fuera del render el frame no es
         el del cuadro que tiene el Input: la clave pasa a ser el cuadro
         que llega (_stream_id: archivo + frame de la media). El TC contra
         aPlate va por frame del timeline y por version de los items de
         aPlate (_plate_version), asi una edicion se ve a los 3 s. Varias
         resoluciones validas (_res_targets/_res_matches). El estado sin
         cuadro va a su propia clave (_NO_STREAM) y se guarda. Formato
         leido del Input1, firma con getValue() e input/frame solo para
         video de un archivo (_SEQ_EXTS): mas baratos.
  v1.14: El texto se mide con LGA Inter Tab (TEXT_FAMILY, Inter con
         digitos tabulares): el fondo de frame/tc ya no cambia de ancho
         ni queda vacio de un lado.
  v1.13: Registro de tiempos [Perf]: cabecera de sesion, contadores del
         render en _frame_state (calculo separado en _compute_state) y
         resumen cada ~2 s que escribe el vigia del registro.
  v1.12: Fondos sin BlinkScript: el estado por frame suma "shapes"
         (paneles y franjas Band, las de los costados recortadas entre
         arriba y abajo) y shape_msg()/shape_geo() dan el mensaje en la
         fuente LGA Shapes y la caja de cada Text2 de fondo.
  v1.11: TC en rojo si no coincide con el del clip de aPlate en ese
         frame (_plate_tc_frames, items de aPlate cacheados 3 s). Sin
         timecode en la metadata o sin aPlate en el frame, no compara.
  v1.10: Performance. Un estado por frame (_frame_state): toda la
         metadata en UNA lectura del Input, textos medidos y geometria
         calculados una vez, y cada expresion del gizmo (cajas de los
         Text2, params del kernel, mensajes y colores) lee de ese estado.
         Antes cada una pedia su metadata y rehacia el layout. La config
         ya no mira el disco en cada llamada (mtime cada 2 s).
  v1.09: Mascara del viewer: el layout se calcula dentro del area visible
         (mask_inset_px, knob bi_mask_aspect) y el aspect entra en la
         firma del cache de geometria.
  v1.08: Panel con mapa. field_geo() calcula en render la geometria de
         cada campo (x, y, w, h) desde el mapa del knob bi_layout
         (LGA_NKS_BurnIn_Layout.compute): los paneles del kernel y las
         cajas de los Text2 leen lo mismo. Bandas del modo Band
         (field_geo('_band', t/b/l/r)). Campos nuevos: track (por API,
         el del clip de arriba bajo el frame), date (fecha de
         modificacion del archivo, input/mtime) y codec (compresion EXR
         con nivel DWA, o el codec de la media). Labels opcionales
         (bi_labels). Tamano de letra global (bi_size, fraccion del alto
         del formato). Cache de geometria por (efecto, frame, estado).
  v1.07: panel_geo('w') por API (texto vacio: sin stream) devuelve el
         ultimo ancho medido en render para ese campo (_last_width), asi
         el pivote de rotacion y el ancla 3x3 del panel tienen ancho.
  v1.06: _font_path() valida que el path de getFonts exista antes de
         usarlo (getFonts puede traer paths relativos rotos si el ":"
         de la unidad partio NUKE_FONT_PATH; medido) y cae al TTF del
         repo.
  v1.05: panel_geo() suma el comp 'cx' (centro horizontal del panel):
         es el pivote de la rotacion por campo, compartido entre el
         kernel (bind de ax) y el texto (apply_rotation del Blink).
  v1.04: 8 campos (agrega custom1/custom2, texto libre del usuario) y
         tamano POR CAMPO (bi_<f>_size en %): _font_px(parent, field) mide
         con el px efectivo (scale global x size del campo). PANEL_ANCHOR
         cubre los custom (center).
  v1.03: El ancho del panel se mide con las metricas AFM de Nuke
         (plugins/fonts/UtopiaRegular.afm), no con QFontMetrics: en NKS
         Qt sustituye "Utopia" por otra fuente mas ancha e inflaba el
         panel. Digitos normalizados solo en frame/tc (a '0'); el resto
         se mide exacto. Colorspace con cache TTL (un cambio manual no
         dispara evento; sin TTL nunca se refrescaba).
  v1.02: panel_geo(): geometria de los paneles medida del texto real
         (QFontMetrics, digitos normalizados a 8) con anclas por campo.
         Fix medido en NKS: hiero/project llega vacio en el stream del
         timeline; el nombre del proyecto ahora cae a la secuencia
         activa o al unico proyecto abierto.
  v1.01: Frame y TC como campos separados, campo colorspace (por API
         con cache) y registro de llamadas en el log para diagnostico.
  v1.00: Version inicial. Campos res (rojo condicional, solo EXR),
         fps (rojo condicional), frametc y clip.
____________________________________________________________________
"""

import os
import time

import LGA_NKS_BurnIn_Config as bi_config
import LGA_NKS_BurnIn_Layout as bi_layout

DEBUG = False  # Consola apagada por default; el .log se escribe siempre.

_LOG_DIR = os.path.join(os.path.dirname(os.path.abspath(__file__)), "logs")
_LOG_PATH = os.path.join(_LOG_DIR, "DebugPy_LGA_NKS_BurnIn.log")
_MAX_LOGGED_ERRORS = 20

_log_started = False
_logged_error_keys = set()

# Cache de config: {project_name: config_dict}. Se invalida entero cuando
# cambia el mtime del BurnIn.json o cuando el registro avisa un evento de
# proyecto (load/save/close).
_config_cache = {}
_config_file_mtime = None


# ── Debug con archivo (convencion del pack) ───────────────────────────────────


def _log(message):
    """Escribe SIEMPRE al .log (pisado por sesion); consola solo si DEBUG."""
    global _log_started
    try:
        os.makedirs(_LOG_DIR, exist_ok=True)
        mode = "a" if _log_started else "w"
        with open(_LOG_PATH, mode, newline="\n", encoding="utf-8") as f:
            f.write("[{}] {}\n".format(time.strftime("%H:%M:%S"), message))
        _log_started = True
    except Exception:
        pass
    if DEBUG:
        print("[LGA_BurnIn] {}".format(message))


def _log_error_once(key, message):
    """Loguea un error una sola vez por key para no inundar el log por frame."""
    if key in _logged_error_keys or len(_logged_error_keys) >= _MAX_LOGGED_ERRORS:
        return
    _logged_error_keys.add(key)
    _log("ERROR {}: {}".format(key, message))


# ── Registro de tiempos ([Perf]) ──────────────────────────────────────────────
#
# Existe para diagnosticar maquinas donde el efecto anda lento (un usuario con
# una RTX 3080 tenia todo trabado). Siempre prendido y barato: el motor TCL
# cuenta los cuadros que arma y el vigia del registro (LGA_NKS_BurnIn.py)
# escribe el total cada ~2 s, nunca una linea por frame. El vigia tambien
# anota cuando el hilo principal estuvo trabado y cual fue la ultima actividad
# del efecto (perf_mark). Formato de las lineas: Docu_LGA_BurnIn.md.

_perf = {"since": time.time(), "last": ""}


def perf_log(message):
    _log("[Perf] " + message)


def perf_mark(what):
    """Anota la ultima actividad del efecto; se nombra si el hilo se traba."""
    _perf["last"] = "{} ({})".format(what, time.strftime("%H:%M:%S"))


def perf_last():
    return _perf["last"] or "ninguna"


def perf_flush():
    """Anota los cuadros armados desde el ultimo resumen y los errores del
    motor. True si se dibujo un efecto que no tenia su configuracion."""
    import LGA_NKS_BurnIn_Fast as bi_fast

    frames, missing = bi_fast.novedades()
    now = time.time()
    if frames:
        perf_log("render {:.1f} s: {} cuadros armados".format(now - _perf["since"], frames))
    _perf["since"] = now
    return missing


def perf_header():
    """Primera linea de la sesion: con que se corre (para comparar maquinas)."""
    try:
        import nuke

        host = nuke.NUKE_VERSION_STRING
    except Exception:
        host = "?"
    version = "?"
    try:
        vpath = os.path.join(os.path.dirname(os.path.dirname(os.path.abspath(__file__))), "VERSION")
        with open(vpath, encoding="utf-8") as f:
            version = f.read().strip()
    except Exception:
        pass
    import platform

    perf_log(
        "sesion: NKS {}, HieroTools {}, {} {}, {} nucleos, pid {}".format(
            host, version, platform.system(), platform.release(), os.cpu_count(), os.getpid()
        )
    )


# ── Config cacheada ───────────────────────────────────────────────────────────


def invalidate_cache():
    """Vacia los caches. Lo llama el registro en eventos de proyecto."""
    _config_cache.clear()
    _logged_error_keys.clear()
    _log("Cache de config invalidado")


def _file_mtime():
    try:
        return os.path.getmtime(bi_config.get_settings_path())
    except OSError:
        return None


# El mtime del BurnIn.json se mira a lo sumo cada _MTIME_EVERY segundos: es una
# llamada al disco.
_MTIME_EVERY = 2.0
_mtime_checked_at = [0.0]


def _read_project_tag_json(project_name):
    """JSON del tag LGA_BurnIn_Settings del proyecto, via el modulo de tag."""
    try:
        import LGA_NKS_BurnIn_ProjectTag as bi_tag

        return bi_tag.read_config_json(bi_tag.find_project(project_name))
    except ImportError:
        return None
    except Exception as exc:
        _log_error_once("tag:" + str(project_name), str(exc))
        return None


def get_config(project_name):
    """Config efectiva para un proyecto, cacheada."""
    global _config_file_mtime
    now = time.time()
    if now - _mtime_checked_at[0] >= _MTIME_EVERY:
        _mtime_checked_at[0] = now
        mtime = _file_mtime()
        if mtime != _config_file_mtime:
            _config_file_mtime = mtime
            _config_cache.clear()

    key = project_name or ""
    cfg = _config_cache.get(key)
    if cfg is not None:
        return cfg

    user_data, error = bi_config.load_user_file()
    if error:
        _log_error_once("config_file", error)
    tag_json = _read_project_tag_json(project_name) if project_name else None
    cfg, warnings = bi_config.resolve(user_data, project_name, tag_json)
    for warning in warnings:
        _log_error_once("config_warn:" + warning[:40], warning)
    _config_cache[key] = cfg
    _log(
        "Config resuelta para '{}' (tag del proyecto: {})".format(
            key, "si" if tag_json else "no"
        )
    )
    return cfg


# ── Acceso a metadata del stream ──────────────────────────────────────────────


def _meta(parent, key, frame=None):
    """Una key de metadata del input del gizmo (el stream visible)."""
    try:
        input_node = parent.node("Input1")
        if input_node is None:
            return None
        if frame is None:
            return input_node.metadata(key)
        return input_node.metadata(key, frame)
    except Exception as exc:
        _log_error_once("meta:" + key, str(exc))
        return None


def _project_name(parent, meta=None):
    """Nombre del proyecto del clip visible.

    MEDIDO en NKS 16: la key hiero/project llega VACIA en el stream del
    gizmo en el timeline (aunque el preset del BurnIn nativo la liste),
    asi que hay cadena de fallbacks: metadata -> secuencia activa ->
    unico proyecto de usuario abierto.
    """
    name = meta.get("hiero/project") if meta is not None else _meta(parent, "hiero/project")
    if name:
        return name
    try:
        import hiero.ui

        seq = hiero.ui.activeSequence()
        if seq is not None:
            return seq.project().name()
    except Exception:
        pass
    try:
        import hiero.core

        projs = hiero.core.projects()
        if len(projs) == 1:
            return projs[0].name()
    except Exception:
        pass
    return None


def _res_targets(cfg):
    """(usa_timeline, {(w, h)}) de res_target, parseado una vez por config
    (la config esta cacheada: el parseo queda guardado en ella)."""
    parsed = cfg.get("_res_parsed")
    if parsed is None:
        use_tl, sizes, bad = bi_config.parse_res_targets(cfg.get("res_target"))
        if bad:
            _log_error_once("res_target", "resoluciones que no se entienden: {}".format(bad))
        parsed = (use_tl, sizes)
        cfg["_res_parsed"] = parsed
    return parsed


def _res_matches(parent, cfg, clip):
    """True si la resolucion del clip es CUALQUIERA de las validas."""
    use_tl, sizes = _res_targets(cfg)
    if clip in sizes:
        return True
    if not use_tl:
        return False
    try:
        return clip == (int(parent.width()), int(parent.height()))
    except Exception as exc:
        _log_error_once("target_res", str(exc))
        return True


# TC contra aPlate: el TC del clip visible se pinta rojo si no coincide con el
# del clip del track aPlate en el mismo frame (un comp renderizado con otro
# rango que el plate). Aca solo para el punto rojo del panel; lo que se dibuja
# usa la tabla de LGA_NKS_BurnIn_Fast. Items cacheados con TTL corto:
# (in, out, frame de media del in, velocidad).
REF_TRACK = "aplate"
_plate_cache = {"t": 0.0, "spans": None}
_TRACK_TTL = 3.0


def _tc_to_frames(tc, fps):
    """'HH:MM:SS:FF' (o con ';') a frames. None si no se puede."""
    try:
        parts = [int(p) for p in str(tc).replace(";", ":").split(":")]
        if len(parts) != 4 or not fps:
            return None
        base = int(round(float(fps)))
        h, m, s, f = parts
        return ((h * 60 + m) * 60 + s) * base + f
    except (TypeError, ValueError):
        return None


def _plate_spans():
    now = time.time()
    if _plate_cache["spans"] is not None and (now - _plate_cache["t"]) < _TRACK_TTL:
        return _plate_cache["spans"]
    spans = []
    try:
        import hiero.ui

        seq = hiero.ui.activeSequence()
        for track in (seq.videoTracks() if seq is not None else []):
            if track.name().lower() != REF_TRACK:
                continue
            for item in track.items():
                try:
                    src = item.source()
                    start = int(src.timecodeStart()) + int(item.sourceIn())
                    spans.append((item.timelineIn(), item.timelineOut(), start,
                                  float(item.playbackSpeed() or 1.0)))
                except Exception:
                    continue
    except Exception as exc:
        _log_error_once("plate_spans", str(exc))
    _plate_cache["spans"] = spans
    _plate_cache["t"] = now
    return spans


def _plate_tc_frames(frame):
    """Frame de TC del clip de aPlate en el frame de la secuencia, o None."""
    if frame is None:
        return None
    for tin, tout, start, speed in _plate_spans():
        if tin <= frame <= tout:
            return start + int(round((frame - tin) * speed))
    return None


# ── Comparaciones ─────────────────────────────────────────────────────────────


def _ok_from(field, parent, meta, frame=None):
    """1.0 si res/fps coinciden con el objetivo del proyecto (o el TC con el
    de aPlate), 0.0 si no."""
    if field == "tc":
        mine = _tc_to_frames(meta.get("input/timecode"), meta.get("input/frame_rate"))
        ref = _plate_tc_frames(frame)
        if mine is None or ref is None:
            return 1.0
        return 0.0 if mine != ref else 1.0
    cfg = get_config(_project_name(parent, meta))
    if field == "res":
        filename = str(meta.get("input/filename") or "")
        ext = os.path.splitext(filename)[1].lstrip(".").lower()
        exts = [str(e).lstrip(".").lower() for e in cfg.get("compare_res_exts", [])]
        if ext not in exts:
            return 1.0
        try:
            clip = (int(float(meta["input/width"])), int(float(meta["input/height"])))
        except (KeyError, TypeError, ValueError):
            return 1.0
        return 1.0 if _res_matches(parent, cfg, clip) else 0.0
    if field == "fps":
        try:
            clip = float(meta["input/frame_rate"])
        except (KeyError, TypeError, ValueError):
            return 1.0
        target = bi_config.parse_fps(cfg.get("fps_target"))
        if target is None:
            try:
                v = meta.get("hiero/sequence/frame_rate")
                target = float(v) if v is not None else None
            except (TypeError, ValueError):
                target = None
        if target is not None and abs(clip - target) >= 0.001:
            return 0.0
    return 1.0


def bi_ok(field, parent, frame=None):
    """1.0 si el campo esta OK, 0.0 si no coincide: el punto rojo del panel.

    Ante cualquier duda devuelve 1.0: un burn-in roto no grita rojo."""
    try:
        return _ok_from(field, parent, _frame_meta(parent), frame)
    except Exception as exc:
        _log_error_once("ok:" + str(field), str(exc))
        return 1.0


# ── Knobs del efecto ──────────────────────────────────────────────────────────

_WEIGHT_BY_INDEX = ["Regular", "SemiBold", "Bold"]
_DEFAULT_STYLE = "SemiBold"


def _weight_style(parent):
    """Estilo de Inter del knob bi_weight (Enumeration: value() da el LABEL,
    que ES el estilo: Regular/SemiBold/Bold). Default SemiBold."""
    try:
        style = str(parent["bi_weight"].value())
        if style in _WEIGHT_BY_INDEX:
            return style
    except Exception:
        pass
    return _DEFAULT_STYLE


def _size_fraction(parent):
    """Fraccion del alto del formato que mide la letra (bi_size S/M/L)."""
    try:
        idx = int(parent["bi_size"].getValue())
    except Exception:
        idx = 1
    idx = max(0, min(len(bi_layout.SIZE_FRACTIONS) - 1, idx))
    return bi_layout.SIZE_FRACTIONS[idx][1]


def layout_text(node):
    """JSON crudo del knob bi_layout. OJO: value() de un String_Knob evalua
    los corchetes como TCL y con un JSON devuelve 'missing close-bracket'
    (medido): siempre getText()."""
    try:
        return str(node["bi_layout"].getText() or "")
    except Exception:
        return ""


def _frame_meta(parent):
    """Toda la metadata del cuadro que tiene la entrada del efecto. {} sin imagen."""
    try:
        inp = parent.node("Input1")
        return dict(inp.metadata() or {}) if inp is not None else {}
    except Exception as exc:
        _log_error_once("meta_dict", str(exc))
        return {}


def viewer_frame():
    """Frame del playhead del visor actual (para llamadas por API), o None."""
    try:
        import hiero.ui

        viewer = hiero.ui.currentViewer()
        return int(viewer.time()) if viewer is not None else None
    except Exception:
        return None


_log("Modulo de logica cargado")
