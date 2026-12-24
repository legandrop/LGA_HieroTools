"""
____________________________________________________________________

  LGA_NKS_SendToShotPlayer v1.00 | Lega

  Manda el timeline a Shot Player: los mismos clips, con los mismos
  cortes, tracks, velocidades, encuadre y color que en Nuke Studio.

  Que se manda:
      2 o mas clips seleccionados   esos clips
      0 o 1 clip seleccionado       la secuencia entera
      Shift+Click                   solo lo seleccionado, aunque sea uno
  Con un clip va la secuencia entera porque Nuke Studio selecciona solo
  el clip que queda bajo el playhead: esa seleccion no es un pedido.

  Los soft effects viajan con su clip:
      Transform, Mirror y el resize del clip   una matriz por clip (o por
                                               cuadro, si esta animado)
      OCIOCDLTransform, OCIOFileTransform,     la cadena de color del
      OCIOColorSpace, Grade                    clip, en orden
  Lo que Shot Player no sabe hacer se avisa al abrir, clip por clip.

  Shot Player se instala aparte. Su ubicacion sale del registro
  compartido de apps LGA (ver LGA_NKS_FrameRev.py), y tiene que
  publicar la capacidad CAPABILITY. El pedido es un JSON temporal que
  Shot Player borra al leerlo; el formato es suyo y esta en su
  docs/Doc_Player_Open_Timeline.md.

  Detalle: docs/Docu_SendToShotPlayer.md

  v1.00: Version inicial.
____________________________________________________________________
"""

import json
import math
import os
import re
import subprocess
import sys
import tempfile
import time

DEBUG = False

APP_NAME = "LGA Shot Player"
CAPABILITY = "open-timeline-v1"
SCHEMA = "open-timeline-v1"
# Ejecutable de prueba, en lugar del instalado (desarrollo).
OVERRIDE_ENV = "LGA_SHOT_PLAYER_EXE"

_HIEROTOOLS_DIR = os.path.dirname(os.path.dirname(os.path.abspath(__file__)))
LOG_PATH = os.path.join(_HIEROTOOLS_DIR, "logs", "DebugPy_LGA_NKS_SendToShotPlayer.log")

_LOG_LINES = []

IDENTITY = (1.0, 0.0, 0.0, 0.0, 1.0, 0.0)
VIDEO_EXTENSIONS = (".mov", ".mp4", ".mxf", ".m4v", ".avi", ".mkv", ".webm")


def debug_print(*message):
    """Acumula para el .log y, si DEBUG, ademas escribe en la consola."""
    linea = " ".join(str(m) for m in message)
    _LOG_LINES.append(linea)
    if DEBUG:
        print(linea)


def _volcar_log():
    """Escribe el log de la corrida, pisando el anterior. Nunca rompe la tool."""
    try:
        os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
        with open(LOG_PATH, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("Fecha: {0}\n".format(time.strftime("%Y-%m-%d %H:%M:%S")))
            handle.write("\n".join(_LOG_LINES) + "\n")
    except Exception:
        pass
    del _LOG_LINES[:]


# ------------------------------------------------------------------ matrices
#
# Una matriz es (a, b, tx, c, d, ty):  x' = a*x + b*y + tx ;  y' = c*x + d*y + ty
# En pixeles, con el origen abajo a la izquierda, como Nuke.


def multiply(m, n):
    """m * n: primero se aplica n y despues m."""
    a, b, tx, c, d, ty = m
    e, f, ux, g, h, uy = n
    return (
        a * e + b * g, a * f + b * h, a * ux + b * uy + tx,
        c * e + d * g, c * f + d * h, c * ux + d * uy + ty,
    )


def invert(m):
    """Inversa, o None si la matriz aplasta la imagen (escala 0)."""
    a, b, tx, c, d, ty = m
    det = a * d - b * c
    if abs(det) < 1e-12:
        return None
    return (
        d / det, -b / det, (b * ty - d * tx) / det,
        -c / det, a / det, (c * tx - a * ty) / det,
    )


def translation(x, y):
    return (1.0, 0.0, x, 0.0, 1.0, y)


def transform_matrix(translate, rotate, scale, skew_x, skew_y, center, skew_order="XY", inverse=False):
    """La matriz del nodo Transform de Nuke. Medida contra su knob `matrix`.

    Es translate * center * rotate * skew * scale * -center: la escala va
    primero, y skew_order XY es skewX * skewY.
    """
    angle = math.radians(rotate)
    cos, sin = math.cos(angle), math.sin(angle)
    skew_x_m = (1.0, skew_x, 0.0, 0.0, 1.0, 0.0)
    skew_y_m = (1.0, 0.0, 0.0, skew_y, 1.0, 0.0)
    skew = multiply(skew_x_m, skew_y_m) if skew_order == "XY" else multiply(skew_y_m, skew_x_m)
    result = translation(translate[0] + center[0], translate[1] + center[1])
    for step in (
        (cos, -sin, 0.0, sin, cos, 0.0),
        skew,
        (scale[0], 0.0, 0.0, 0.0, scale[1], 0.0),
        translation(-center[0], -center[1]),
    ):
        result = multiply(result, step)
    return invert(result) if inverse else result


def mirror_matrix(width, height, flip, flop):
    """flip = arriba/abajo, flop = izquierda/derecha."""
    return (
        -1.0 if flop else 1.0, 0.0, float(width) if flop else 0.0,
        0.0, -1.0 if flip else 1.0, float(height) if flip else 0.0,
    )


def reformat_matrix(source, target, resize_type, center=True, flip=False, flop=False, turn=False):
    """El Reformat del clip, de pixeles del clip a pixeles de la secuencia.

    source y target son (ancho, alto, pixel aspect).
    """
    width, height, aspect = source
    out_width, out_height, out_aspect = target
    before = IDENTITY
    if turn:
        # Un cuarto de vuelta: el ancho pasa a ser el alto.
        before = (0.0, -1.0, float(height), 1.0, 0.0, 0.0)
        width, height = height, width
    if flip or flop:
        before = multiply(mirror_matrix(width, height, flip, flop), before)
    by_width = out_width * out_aspect / (width * aspect)
    by_height = float(out_height) / height
    if resize_type == "distort":
        scale_x, scale_y = float(out_width) / width, by_height
    else:
        factor = {
            "height": by_height,
            "fit": min(by_width, by_height),
            "fill": max(by_width, by_height),
        }.get(resize_type, by_width)
        scale_x, scale_y = factor * aspect / out_aspect, factor
    offset_x = (out_width - width * scale_x) / 2.0 if center else 0.0
    offset_y = (out_height - height * scale_y) / 2.0 if center else 0.0
    return multiply((scale_x, 0.0, offset_x, 0.0, scale_y, offset_y), before)


def normalized(matrix, source, target):
    """De pixeles a proporciones: la imagen y el cuadro miden 1 x 1."""
    width, height = float(source[0]), float(source[1])
    out_width, out_height = float(target[0]), float(target[1])
    a, b, tx, c, d, ty = matrix
    return [
        a * width / out_width, b * height / out_width, tx / out_width,
        c * width / out_height, d * height / out_height, ty / out_height,
    ]


def is_default_framing(matrix, source, target):
    """El clip queda entero y centrado, que es lo que Shot Player hace solo.

    Sin matriz, el clip sigue encuadrado aunque despues se le cambie la version
    por una de otra resolucion.
    """
    default = normalized(reformat_matrix(source, target, "fit"), source, target)
    return all(abs(x - y) < 1e-5 for x, y in zip(normalized(matrix, source, target), default))


# ------------------------------------------------------------------ color


def grade_to_cdl(blackpoint, whitepoint, black, white, multiply_, add, gamma, reverse=False):
    """El Grade de Nuke como slope/offset/power. None si no tiene equivalente.

    Grade es pow(A*x + B, 1/gamma), con A = multiply*(white-black)/(whitepoint-
    blackpoint) y B = add + black - A*blackpoint: exactamente un CDL.
    """
    if reverse:
        return None
    slope, offset, power = [], [], []
    for channel in range(3):
        span = whitepoint[channel] - blackpoint[channel]
        if abs(span) < 1e-9 or gamma[channel] <= 0.0:
            return None
        gain = multiply_[channel] * (white[channel] - black[channel]) / span
        slope.append(gain)
        offset.append(add[channel] + black[channel] - gain * blackpoint[channel])
        power.append(1.0 / gamma[channel])
    return {"type": "cdl_values", "slope": slope, "offset": offset, "power": power, "saturation": 1.0}


def is_identity_cdl(transform):
    return (
        transform.get("type") == "cdl_values"
        and all(abs(v - 1.0) < 1e-7 for v in transform["slope"] + transform["power"])
        and all(abs(v) < 1e-7 for v in transform["offset"])
        and abs(transform.get("saturation", 1.0) - 1.0) < 1e-7
    )


def knob_label_space(value, choices):
    """'scene_linear' con la opcion 'scene_linear\\tscene_linear (ACES - ACEScg)' -> 'ACES - ACEScg'."""
    for choice in choices or ():
        key, _tab, label = str(choice).partition("\t")
        if key == value:
            found = re.match(re.escape(value) + r" \((.+)\)$", label)
            return found.group(1) if found else value
    return value


class ColorSpaceNames(object):
    """Pasa los roles de OCIO del proyecto a nombres de color space.

    Un rol ("default", "scene_linear") significa otra cosa en cada config, y el
    de Shot Player puede no ser el del proyecto: el nombre real no es ambiguo.
    """

    def __init__(self, config_path=""):
        self._config = None
        if config_path:
            try:
                import PyOpenColorIO

                self._config = PyOpenColorIO.Config.CreateFromFile(config_path)
            except Exception as error:
                debug_print("No se pudo leer el config OCIO del proyecto:", config_path, error)

    def resolve(self, name, choices=None):
        name = str(name or "").strip()
        if not name:
            return ""
        if self._config is not None:
            try:
                space = self._config.getColorSpace(name)
                if space is not None:
                    return space.getName()
            except Exception:
                pass
        return knob_label_space(name, choices)


# ------------------------------------------------------------------ efectos


def _value(node, name, default=None):
    try:
        return node[name].value()
    except Exception:
        return default


def _numbers(node, name, count, default, frame=None):
    """Valores de un knob numerico, siempre `count`: uno solo vale para todos."""
    try:
        knob = node[name]
        if frame is not None:
            size = getattr(knob, "arraySize", lambda: 1)()
            values = [knob.valueAt(frame, i) for i in range(max(1, min(size, count)))]
        else:
            values = knob.value()
            values = list(values) if isinstance(values, (list, tuple)) else [values]
        values = [float(v) for v in values][:count]
    except Exception:
        values = []
    if not values:
        return [float(default)] * count
    return values if len(values) == count else [values[0]] * count


def _is_animated(node, names):
    for name in names:
        try:
            if node[name].isAnimated():
                return True
        except Exception:
            continue
    return False


def _is_active(effect):
    try:
        if not effect.isEnabled():
            return False
    except Exception:
        pass
    return not _value(effect.node(), "disable", False)


TRANSFORM_KNOBS = ("translate", "rotate", "scale", "skewX", "skewY", "center")


def spatial_matrices(node, frames, size):
    """Matriz de un efecto espacial en cada cuadro. Una sola si no se mueve.

    None si el efecto no es espacial.
    """
    node_class = node.Class()
    if node_class.startswith("Mirror"):
        return [mirror_matrix(size[0], size[1], _value(node, "flip", False), _value(node, "flop", False))]
    if node_class != "Transform":
        return None
    times = frames if _is_animated(node, TRANSFORM_KNOBS) else frames[:1]
    matrices = []
    for frame in times:
        matrix = transform_matrix(
            _numbers(node, "translate", 2, 0.0, frame),
            _numbers(node, "rotate", 1, 0.0, frame)[0],
            _numbers(node, "scale", 2, 1.0, frame),
            _numbers(node, "skewX", 1, 0.0, frame)[0],
            _numbers(node, "skewY", 1, 0.0, frame)[0],
            _numbers(node, "center", 2, 0.0, frame),
            _value(node, "skew_order", "XY"),
            bool(_value(node, "invert_matrix", False)),
        )
        # Escala 0: la imagen desaparece, y una matriz sin inversa no dice donde.
        matrices.append(matrix if matrix is not None else (0.0,) * 6)
    return matrices


def color_transform(node, names, working_space):
    """(transform para el pedido, motivo por el que no se pudo).

    (None, None) si el efecto no hace nada.
    """
    node_class = node.Class()
    if abs(_numbers(node, "mix", 1, 1.0)[0] - 1.0) > 1e-6:
        if _numbers(node, "mix", 1, 1.0)[0] <= 1e-6:
            return None, None
        return None, "its mix is not 1"
    if _value(node, "maskChannelInput", "none") not in ("none", None, ""):
        return None, "it uses a mask"

    def space(knob):
        choices = None
        try:
            choices = node[knob].values()
        except Exception:
            pass
        return names.resolve(_value(node, knob, ""), choices)

    inverse = bool(_value(node, "invert", False))
    path = str(_value(node, "file", "") or "").strip()
    if node_class == "OCIOFileTransform":
        if not path:
            return None, None
        transform = {
            "type": "file", "file": path, "working_space": space("working_space"),
            "interpolation": str(_value(node, "interpolation", "linear")),
        }
        if _value(node, "cccid", ""):
            transform["cccid"] = _value(node, "cccid", "")
    elif node_class == "OCIOCDLTransform":
        if _value(node, "read_from_file", False):
            if not path:
                return None, None
            transform = {"type": "cdl", "file": path, "working_space": space("working_space")}
            if _value(node, "cccid", ""):
                transform["cccid"] = _value(node, "cccid", "")
        else:
            transform = {
                "type": "cdl_values",
                "slope": _numbers(node, "slope", 3, 1.0),
                "offset": _numbers(node, "offset", 3, 0.0),
                "power": _numbers(node, "power", 3, 1.0),
                "saturation": _numbers(node, "saturation", 1, 1.0)[0],
                "working_space": space("working_space"),
            }
    elif node_class == "OCIOColorSpace":
        source, target = space("in_colorspace"), space("out_colorspace")
        if source == target:
            return None, None
        return {"type": "colorspace", "src": source, "dst": target}, None
    elif node_class == "Grade":
        transform = grade_to_cdl(
            _numbers(node, "blackpoint", 3, 0.0), _numbers(node, "whitepoint", 3, 1.0),
            _numbers(node, "black", 3, 0.0), _numbers(node, "white", 3, 1.0),
            _numbers(node, "multiply", 3, 1.0), _numbers(node, "add", 3, 0.0),
            _numbers(node, "gamma", 3, 1.0), bool(_value(node, "reverse", False)),
        )
        if transform is None:
            return None, "its settings have no equivalent"
        transform["working_space"] = working_space
    else:
        return None, "Shot Player does not support it"
    if is_identity_cdl(transform):
        return None, None
    if inverse:
        transform["inverse"] = True
    return transform, None


COLOR_KNOBS = (
    "slope", "offset", "power", "saturation", "blackpoint", "whitepoint", "black", "white",
    "multiply", "add", "gamma", "mix",
)


# ------------------------------------------------------------------ timeline


def _overlaps(item, first, last):
    return item.timelineIn() <= last and item.timelineOut() >= first


def _is_effect(item):
    import hiero.core

    return isinstance(item, hiero.core.EffectTrackItem)


def _track_effects(track):
    """Soft effects de un track, de abajo hacia arriba."""
    effects = []
    for level, sub_track in enumerate(track.subTrackItems()):
        items = sub_track if isinstance(sub_track, (list, tuple)) else [sub_track]
        effects.extend((level, item) for item in items if _is_effect(item))
    return [item for _level, item in sorted(effects, key=lambda pair: pair[0])]


def effects_over_clip(track_item, tracks, track_index):
    """Los efectos que se ven sobre un clip, en el orden en que se aplican.

    Primero los de su track. Despues los de los tracks de arriba que esten sobre
    un hueco: ahi un efecto suelto actua sobre todo lo que tiene abajo.
    """
    first, last = track_item.timelineIn(), track_item.timelineOut()
    found = [e for e in _track_effects(tracks[track_index]) if _overlaps(e, first, last)]
    for track in tracks[track_index + 1:]:
        if not track.isEnabled():
            continue
        clips = [item for item in track.items() if item.isEnabled()]
        for effect in _track_effects(track):
            start, end = max(first, effect.timelineIn()), min(last, effect.timelineOut())
            if start <= end and not any(_overlaps(clip, start, end) for clip in clips):
                found.append(effect)
    return [effect for effect in found if _is_active(effect)]


def media_path(clip):
    """Archivo del clip: el video, o el primer cuadro de la secuencia. '' si no tiene."""
    try:
        infos = clip.mediaSource().fileinfos()
        if not infos:
            return ""
        path = infos[0].filename()
        start = int(infos[0].startFrame())
    except Exception:
        return ""
    if not path:
        return ""
    path = path.replace("\\", "/")

    def frame_number(match):
        # "%04d" y "####" llevan ceros; "%d" no.
        width = len(match.group(2)) if match.group(2) else int(match.group(1) or 1)
        return str(start).zfill(width)

    folder, _slash, name = path.rpartition("/")
    name = re.sub(r"%(\d*)d|(#+)", frame_number, name, count=1)
    return folder + "/" + name if folder else name


def source_frame(track_item, clip, path):
    """Cuadro de la fuente en la entrada del clip, como lo cuenta Shot Player.

    Una secuencia, por el numero del archivo; un video, desde 0. sourceIn() del
    clip en el timeline es siempre relativo al inicio de la fuente.
    """
    relative = float(track_item.sourceIn())
    if path.lower().endswith(VIDEO_EXTENSIONS):
        return relative
    return float(clip.sourceIn()) + relative


def _format_of(item):
    fmt = item.format()
    return (fmt.width(), fmt.height(), fmt.pixelAspect() or 1.0)


# Los unicos que acepta Nuke Studio 17 (setResizeType rechaza los demas).
RESIZE_TYPES = ("width", "height", "fit", "fill", "distort")


def _reformat_of(track_item, source, target):
    state = track_item.reformatState()
    if str(state.type()) == "disabled":
        # Tamaño original, centrado. El script que exporta Hiero no lo dice (no
        # escribe ningun nodo): medido en el visor.
        return translation((target[0] - source[0]) / 2.0, (target[1] - source[1]) / 2.0)
    return reformat_matrix(
        source, target, str(state.resizeType()), bool(state.resizeCenter()),
        bool(state.resizeFlip()), bool(state.resizeFlop()), bool(state.resizeTurn()),
    )


def _clip_level_effects(clip):
    """Efectos puestos dentro del clip, antes del resize al formato de la secuencia."""
    try:
        return [effect for effect in clip.effects() if _is_effect(effect) and _is_active(effect)]
    except Exception:
        return []


def describe_clip(track_item, tracks, track_index, target, names, working_space, shift, warnings):
    """Un clip del pedido, o None si no tiene archivo (un generador, un titulo)."""
    name = track_item.name()
    clip = track_item.source()
    path = media_path(clip)
    if not path:
        warnings.append("{0}: it has no media file and was left out.".format(name))
        return None
    first, last = int(track_item.timelineIn()), int(track_item.timelineOut())
    frames = list(range(first, last + 1))
    source = _format_of(clip)

    def warn(effect, reason):
        warnings.append("{0}: {1} was not sent, {2}.".format(name, effect.node().Class(), reason))

    looks = []
    # Una matriz por cuadro; todas iguales si nada se mueve.
    matrices = [IDENTITY] * len(frames)

    def apply_effect(effect, size, covers, timed_frames):
        node = effect.node()
        spatial = spatial_matrices(node, timed_frames, size)
        if spatial is not None:
            for index in range(len(frames)):
                if covers(frames[index]):
                    step = spatial[index] if len(spatial) > 1 else spatial[0]
                    matrices[index] = multiply(step, matrices[index])
            return
        if not all(covers(frame) for frame in (first, last)):
            warn(effect, "it does not cover the whole clip")
            return
        transform, reason = color_transform(node, names, working_space)
        if reason:
            warn(effect, reason)
        elif transform:
            looks.append(transform)
            if _is_animated(node, COLOR_KNOBS):
                warnings.append(
                    "{0}: {1} is animated and was sent with a single value.".format(name, node.Class()))

    for effect in _clip_level_effects(clip):
        if effect.node().Class() == "Transform" and _is_animated(effect.node(), TRANSFORM_KNOBS):
            # Sus keyframes cuentan cuadros del clip, no del timeline.
            warnings.append(
                "{0}: the Transform inside the clip is animated and was sent with a single value.".format(name))
        apply_effect(effect, source, lambda _frame: True, frames[:1])
    reformat = _reformat_of(track_item, source, target)
    resize = str(track_item.reformatState().resizeType())
    if resize not in RESIZE_TYPES:
        warnings.append("{0}: its resize type ({1}) is not supported, check the framing.".format(name, resize))
    matrices = [multiply(reformat, matrix) for matrix in matrices]
    for effect in effects_over_clip(track_item, tracks, track_index):
        start, end = effect.timelineIn(), effect.timelineOut()
        apply_effect(effect, target, lambda frame, a=start, b=end: a <= frame <= b, frames)

    entry = {
        "name": name,
        "source": path,
        "timeline_in": first + shift,
        "timeline_out": last + shift,
        "source_in": source_frame(track_item, clip, path),
        "speed": float(track_item.playbackSpeed()),
        "color_space": names.resolve(track_item.sourceMediaColourTransform()),
    }
    if any(matrix != matrices[0] for matrix in matrices):
        entry["placement"] = {"matrices": [normalized(m, source, target) for m in matrices]}
    elif not is_default_framing(matrices[0], source, target):
        entry["placement"] = {"matrices": [normalized(matrices[0], source, target)]}
    if looks:
        files = [os.path.basename(t["file"]) for t in looks if t.get("file")]
        entry["look"] = {"label": files[0] if files else "Nuke Studio", "transforms": looks}
    # Por el track: inTransition() del clip devuelve un objeto tambien sin transicion.
    if any(_overlaps(transition, first, last) for transition in _safe(tracks[track_index], "transitions", ())):
        warnings.append("{0}: its transition was sent as a cut.".format(name))
    debug_print("  clip", json.dumps(entry)[:600])
    return entry


def _root_working_space():
    try:
        import nuke

        return nuke.root()["workingSpaceLUT"].value()
    except Exception:
        return ""


def build_request(sequence, selected=None):
    """El pedido para Shot Player. `selected`: solo esos clips; None, la secuencia entera."""
    warnings = []
    tracks = list(sequence.videoTracks())
    target = _format_of(sequence)
    project = sequence.project()
    names = ColorSpaceNames(_safe(project, "ocioConfigPath", ""))
    # El espacio en el que actua un Grade. Los efectos OCIO llevan el suyo.
    working_space = names.resolve(_safe(project, "lutSettingWorkingSpace", "scene_linear")) or "scene_linear"
    debug_print("Secuencia:", sequence.name(), target, "| espacio de trabajo:", working_space)
    root_space = names.resolve(_root_working_space())
    if root_space and root_space != working_space:
        # Ver "Lo que costo descubrir" en docs/Docu_SendToShotPlayer.md.
        debug_print("Aviso: el Root de Nuke esta en", root_space, "- el visor de Nuke Studio muestra los looks corridos.")

    chosen = None if selected is None else set(item.guid() for item in selected)
    picked = []
    for index, track in enumerate(tracks):
        items = [item for item in track.items() if item.isEnabled() and (chosen is None or item.guid() in chosen)]
        picked.append((index, track, items))
    starts = [int(item.timelineIn()) for _index, _track, items in picked for item in items]
    if not starts:
        return None
    # Shot Player cuenta desde 1. Una seleccion arranca en su primer clip.
    shift = 1 if chosen is None else 1 - min(starts)

    out_tracks = []
    blending = False
    # En el pedido el primero es el de arriba.
    for index, track, items in reversed(picked):
        entries = [
            describe_clip(item, tracks, index, target, names, working_space, shift, warnings) for item in items
        ]
        entries = [entry for entry in entries if entry]
        if not entries:
            continue
        out_tracks.append({"name": track.name(), "visible": bool(track.isEnabled()), "clips": entries})
        blending = blending or bool(track.isEnabled() and _safe(track, "isBlendEnabled", False))
    if not out_tracks:
        return None

    request = {
        "schema": SCHEMA,
        "title": sequence.name(),
        "origin_key": "{0}|{1}".format(_safe(project, "path", "") or project.name(), sequence.guid()),
        "fps": float(sequence.framerate().toFloat()),
        "width": target[0],
        "height": target[1],
        "pixel_aspect": target[2],
        "premultiply": blending,
        "delete_manifest_on_load": True,
        "tracks": out_tracks,
        "warnings": warnings,
    }
    if chosen is None:
        # inTime() y outTime() tiran una excepcion si la secuencia no tiene in/out.
        mark_in, mark_out = _safe(sequence, "inTime", None), _safe(sequence, "outTime", None)
        if mark_in is not None and mark_out is not None:
            request["mark_in"], request["mark_out"] = int(mark_in) + shift, int(mark_out) + shift
    return request


def _safe(target, method, default):
    try:
        return getattr(target, method)()
    except Exception:
        return default


# ------------------------------------------------------------------ Shot Player


def registry_file(platform_name=None, environ=None, home=None):
    """Ruta del JSON de Shot Player en el registro compartido de apps LGA."""
    platform_name = platform_name or sys.platform
    environ = os.environ if environ is None else environ
    home = home or os.path.expanduser("~")
    if platform_name.startswith("win"):
        base = environ.get("APPDATA") or os.path.join(home, "AppData", "Roaming")
        return os.path.join(base, "LGA", APP_NAME + ".json")
    if platform_name == "darwin":
        return os.path.join(home, "Library", "Application Support", "LGA", APP_NAME + ".json")
    return os.path.join(home, ".local", "share", "LGA", APP_NAME + ".json")


def find_shot_player(json_path=None, environ=None, file_exists=os.path.isfile):
    """(ejecutable, None), o (None, mensaje en ingles para el usuario)."""
    environ = os.environ if environ is None else environ
    override = environ.get(OVERRIDE_ENV, "").strip()
    if override:
        debug_print("Ejecutable de prueba:", override)
        if file_exists(override):
            return override, None
        return None, "{0} points to a file that does not exist:\n{1}".format(OVERRIDE_ENV, override)
    json_path = json_path or registry_file()
    not_installed = (
        "Shot Player is not installed, or it has not been opened yet on this computer.\n"
        "Install it, open it once, and try again."
    )
    try:
        with open(json_path, "r", encoding="utf-8-sig") as handle:
            data = json.load(handle)
    except (OSError, ValueError) as error:
        debug_print("No se pudo leer el registro:", json_path, error)
        return None, not_installed
    if not isinstance(data, dict):
        return None, not_installed
    executable = str(data.get("executable") or "")
    debug_print("Registro:", executable, data.get("version"), data.get("capabilities"))
    if not executable or not file_exists(executable):
        return None, (
            "Shot Player is not where it was registered:\n{0}\n"
            "Open it once so it registers its current location, and try again."
        ).format(executable or "(empty)")
    if CAPABILITY not in (data.get("capabilities") or []):
        return None, (
            "Shot Player {0} cannot open timelines yet.\nUpdate Shot Player and try again."
        ).format(data.get("version") or "")
    return executable, None


def write_request(request, folder=None):
    handle, path = tempfile.mkstemp(prefix="LGA_NKS_Timeline_", suffix=".json", dir=folder)
    with os.fdopen(handle, "w", encoding="utf-8", newline="\n") as stream:
        json.dump(request, stream, ensure_ascii=False, indent=1)
    return path


def launch(executable, request_path):
    """Abre el pedido en Shot Player. None, o el mensaje de error."""
    command = [executable, "--open-timeline", request_path]
    kwargs = {"close_fds": True}
    if sys.platform.startswith("win"):
        kwargs["creationflags"] = (
            getattr(subprocess, "DETACHED_PROCESS", 0x00000008)
            | getattr(subprocess, "CREATE_NEW_PROCESS_GROUP", 0x00000200)
        )
        try:
            # Nuke Studio esta al frente y le cede el lugar: si Shot Player ya estaba
            # abierto, quien se muestra es ese proceso y no el que se lanza aca.
            import ctypes

            ctypes.windll.user32.AllowSetForegroundWindow(-1)
        except Exception as error:
            debug_print("AllowSetForegroundWindow:", error)
    debug_print("Comando:", command)
    try:
        process = subprocess.Popen(command, **kwargs)
    except OSError as error:
        return "Shot Player could not be started:\n{0}".format(error)
    debug_print("Lanzado, pid", process.pid)
    return None


# ------------------------------------------------------------------ boton


def choose_clips(selection, only_selected):
    """Los clips a mandar, o None para la secuencia entera."""
    clips = [item for item in selection if hasattr(item, "source") and not _is_effect(item)
             and _in_video_track(item)]
    if only_selected or len(clips) > 1:
        return clips
    return None


def _in_video_track(item):
    import hiero.core

    return isinstance(item.parent(), hiero.core.VideoTrack)


def send(only_selected=False):
    """Manda el timeline. None si salio bien, o el mensaje para el usuario."""
    import hiero.ui

    sequence = hiero.ui.activeSequence()
    if not sequence:
        return "Open a timeline first."
    # Antes de leer el timeline: sin Shot Player no hay nada que preparar.
    executable, error = find_shot_player()
    if error:
        return error
    editor = hiero.ui.getTimelineEditor(sequence)
    clips = choose_clips(editor.selection() if editor else (), only_selected)
    if only_selected and not clips:
        return "Select the clips to send first."
    debug_print("Clips:", "secuencia entera" if clips is None else len(clips))
    request = build_request(sequence, clips)
    if request is None:
        return "There are no enabled clips with media to send."
    if clips is None:
        viewer = hiero.ui.currentViewer()
        try:
            if viewer and viewer.player().sequence() == sequence:
                request["playhead"] = int(viewer.time()) + 1
        except Exception as error:
            debug_print("Sin playhead:", error)
    for warning in request["warnings"]:
        debug_print("Aviso:", warning)
    path = write_request(request)
    error = launch(executable, path)
    if error:
        os.remove(path)
    return error


def main(only_selected=False):
    try:
        error = send(only_selected)
        if error:
            debug_print("Error:", error)
    except Exception:
        import traceback

        debug_print(traceback.format_exc())
        error = "The timeline could not be sent. Details in:\n{0}".format(LOG_PATH)
    finally:
        _volcar_log()
    if error:
        from LGA_NKS_Shared.LGA_NKS_MessageBox import show_warning

        show_warning(None, "Shot Player", error)
