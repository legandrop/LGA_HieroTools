"""
____________________________________________________________________

  LGA_NKS_FixColorspaces v1.29 | Lega

  Corrige el color transform de los clips del timeline activo.

  Si el proyecto tiene color management configurado en PipeSync (Project
  Settings tab, clave `color_management` del envelope - ver
  LGA_NKS_ColorManagement_Config) Y esta habilitado, resuelve el token que le
  corresponde a cada track de plate/publish contra el config OCIO activo del
  clip y le aplica el resultado. Si el proyecto NO esta managed, o no hay
  secuencia activa, o no se puede resolver el proyecto, corre el camino
  VIEJO: recorre TODOS los clips del bin (project.clips()) y a los que
  tengan colorspace 'rec709' o 'gamma2.2' en el knob del Read les pone
  'Output - Rec.709'.

  Camino MANAGED (proyecto con color_management.enabled=true):
    1. Proyecto del timeline activo: primer clip con media de la secuencia
       activa, extract_project_name_from_path() y fallback a
       extract_project_name() (ver LGA_NKS_Flow_NamingUtils, mismo patron
       de llamada que LGA_NKS_Flow_TripleCheck.collect_timeline).
    2. Por cada VideoTrack de hiero.ui.activeSequence().videoTracks():
         - nombre termina en "plate" (case-insensitive)     -> token 'plates'
         - nombre esta en TASK_EXR_TRACKS (LGA_NKS_GetClip, hoy ["_comp_",
           "_roto_", "_cleanup_", "_cg_"], case-insensitive) -> token
           'exr_publish'
         - "editref" en el nombre (EditRef, EditRefClean, Edit Ref) -> solo
           los videos (ver abajo); lo demas no se toca
         - cualquier otro track                               -> NO SE TOCA
       Excepcion: un clip de video (.mp4, .mov) en cualquiera de esos tracks va
       al Rec.709 de display del config, no al token del track: es material de
       display, no un plate de camara (resolve_video_ocio_name).
    3. El colorspace vive en el CLIP del bin (trackItem.source()), no en el
       TrackItem. Un mismo clip visto bajo dos reglas distintas (por ejemplo
       aparece en un track de plate Y en uno de publish) queda en
       CONFLICTO y no se toca: primero se agrupan TODOS los clips por regla,
       recien despues se aplica, asi un clip con dos reglas distintas se
       detecta antes de tocar nada.
    4. El token se resuelve a un nombre real de colorspace con
       resolve_ocio_name(token, clip.getAvailableOcioColourTransforms()). Si
       esa lista falla, se usa la de otro clip del proyecto (mismo config
       OCIO). Si no resuelve, o ningun clip da lista, el clip se reporta como
       'sin transform disponible' y no se toca.
    5. Si clip.sourceMediaColourTransform() ya es ese nombre, se saltea (no
       se reescribe). Si no, se aplica con setSourceMediaColourTransform().
    6. Lo mismo para las DEMAS versiones ya cargadas del BinItem de cada clip
       (cada Version es otro Clip con su propio colorspace), sin escanear disco
       y sin cambiar la version activa.
    7. Al final se escribe al .log un resumen: corregidos, ya-estaban-bien,
       en-conflicto, sin-transform-disponible, con el nombre del clip y el
       track en cada caso.

  CONTRATO DE EJECUCION: el modulo NO ejecuta nada al importarse (sin
  side-effect de nivel de modulo) y expone main(). LGA_NKS_Edit_Panel.py
  carga el script con exec_module() y despues llama a module.main() si
  existe: si ademas quedara una llamada suelta a nivel de modulo, el
  trabajo correria DOS VECES. Por eso los imports de hiero.core/hiero.ui, y
  el de TASK_EXR_TRACKS (que a su vez importa hiero.core), estan DIFERIDOS
  adentro de las funciones que los usan: este archivo se puede importar en
  un proceso sin Nuke/Hiero sin que explote y sin que haga nada.

  v1.29: Un clip que ya tiene el transform que se resolvio para otro con la misma
         regla no vuelve a pedir la lista de OCIO (~0,1 a 0,5 ms por clip).
  v1.28: Ya no crashea NKS al terminar el Flow Pull en un timeline con clips
         zombie. pasar_mxf_a_video_range() recorria las versiones de TODOS los
         BinItems del timeline, y sobre uno huerfano `items()` lee un puntero
         nulo (access violation, sin excepcion atajable). _bin_item_seguro()
         ahora descarta los huerfanos con parentBin()/project(); protege
         tambien al camino managed.
  v1.27: Los MXF. En los dos caminos, y tambien al terminar el Flow Pull,
         pasar_mxf_a_video_range() pone en Video Range (knob dataRange del
         Read) y en Rec.709 de display todos los MXF de la secuencia activa y
         las versiones MXF ya cargadas de sus BinItems: NKS los abre en Full
         Range y se ven lavados. En el camino managed un MXF cuenta como video
         salvo en un track de plates (puede ser de camara): uno de review puesto
         en `_comp_` quedaba en ACES2065-1. En plates recibe el rango pero no el
         colorspace.
  v1.26: Los tracks EditRef (EditRefClean, "Edit Ref") tambien se revisan: sus
         mp4 y mov van a Rec.709; lo que no es video ahi sigue sin tocarse. El
         mismo video en aPlate y en EditRef ya no cuenta como conflicto.
  v1.25: Los clips de video (.mp4, .mov) del camino managed van a Rec.709 de
         display ('Output - Rec.709' en ACES 1.x) en lugar del token del track:
         un EditRef en mp4 puesto en aPlate quedaba en ACEScg. Tambien en las
         demas versiones del BinItem (una version de otro tipo que la visible se
         resuelve aparte) y en el clip de COMPARE.
  v1.24: El camino managed corrige tambien las demas versiones ya cargadas del
         BinItem de cada clip, no solo la visible: al pasar a otra version el
         clip volvia al colorspace que traia. Sin escanear disco y sin tocar la
         version activa (medido: ~5 ms por version, 250 versiones ~1.3 s). Suma
         `aplicar_a_track_item_si_managed()`, que usa Compare Versions para el
         clip de COMPARE con la misma deteccion y la misma resolucion. Y si
         `getAvailableOcioColourTransforms()` de un clip falla ('Could not get
         colour transform.', pasa en clips en compositing_linear), el token se
         resuelve contra la lista de otro clip del proyecto (una vez por corrida)
         y se setea directo; esos seteos se releen 300 ms despues (salvo que el
         proyecto ya se haya cerrado) y el resultado se agrega al .log.
  v1.23: Los resumenes (corregidos, ya bien, en conflicto, sin transform) dejan
         de imprimirse en la consola y van solo al .log. El Flow Pull corre esto
         al terminar cada pull y llenaba la consola con decenas de lineas por
         proyecto. Los avisos de ERROR siguen saliendo por consola.
  v1.22: El camino managed se extrae a `run_if_color_managed()`, que ahora
         comparten el boton del Edit Panel y el Flow Pull -que lo dispara al
         terminar, porque cada bump de version cambia el clip a otra Version,
         que es otro Clip con su propio color transform-. NO abre grupo de undo:
         lo abre el llamador, que es la convencion del repo, y los dos llamadores
         ya vienen dentro de uno. `main()` pasa a delegar en ella y solo decide el
         fallback al camino viejo. `_volcar_log()` pasa a `volcar_log()`, publica,
         porque ahora la llama otro modulo. Sin cambios para el boton.
  v1.21: Dos huecos de robustez que salieron en la auditoria. El camino
         VIEJO ya no toca clips que pertenecen a un proyecto color managed:
         `hiero.core.projects()` devuelve todos los proyectos abiertos, asi
         que apretar el boton con un proyecto no managed activo le pisaba el
         colorspace al managed que estuviera abierto al lado. Y el camino
         MANAGED pasa a atrapar sus propias excepciones e informarlas por
         consola: antes cualquier fallo no contemplado se lo tragaba
         execute_external_script() del panel y el boton no hacia nada, sin
         aviso. No cae al camino viejo ante el error, a proposito.
  v1.20: Reescritura completa. Agrega el camino MANAGED (color management
         por proyecto via LGA_NKS_ColorManagement_Config + resolve_ocio_name)
         para proyectos con `color_management.enabled=true`; el camino viejo
         (rec709/gamma2.2 -> Output - Rec.709 sobre todos los clips del bin)
         se conserva intacto para el resto de los proyectos. Pasa a exponer
         main() y saca la llamada de nivel de modulo (antes corria por
         side-effect al importarse).
  v1.10: Detecta clips con colorspace "rec709" o "gamma2.2" y cambia su
         color transform a "Output - Rec.709" (busca en todos los clips del
         proyecto).
____________________________________________________________________

"""

import os
import sys
import traceback
from pathlib import Path

DEBUG = False

LOG_PATH = os.path.join(
    os.path.dirname(os.path.abspath(__file__)),
    "logs",
    "DebugPy_LGA_NKS_FixColorspaces.log",
)

_LOG_LINES = []


def debug_print(*message):
    """Acumula para el .log y, si DEBUG, ademas escribe en la consola."""
    linea = " ".join(str(m) for m in message)
    _LOG_LINES.append(linea)
    if DEBUG:
        print(linea)


def volcar_log():
    """Escribe el log de la corrida, pisando el anterior. Nunca rompe la tool."""
    try:
        os.makedirs(os.path.dirname(LOG_PATH), exist_ok=True)
        with open(LOG_PATH, "w", encoding="utf-8", newline="\n") as handle:
            handle.write("\n".join(_LOG_LINES) + "\n")
    except Exception:
        pass
    del _LOG_LINES[:]


# ============================
# Imports de modulos hermanos (Shared)
# ============================
#
# LGA_NKS_ColorManagement_Config y LGA_NKS_Flow_NamingUtils son PYTHON PURO
# (sin import de hiero/nuke a nivel de modulo), asi que se importan aca
# arriba sin romper la carga de este archivo fuera de Nuke.
#
# LGA_NKS_GetClip, en cambio, hace `import hiero.core` a nivel de modulo: si
# se importara aca arriba, cargar ESTE archivo fuera de Nuke fallaria por
# transitividad aunque este archivo no toque hiero directo. Por eso
# TASK_EXR_TRACKS se importa RECIEN adentro de _get_task_exr_tracks(), que
# solo se llama desde el camino managed (dentro de Hiero).

_SHARED_DIR = Path(__file__).resolve().parent.parent / "LGA_NKS_Shared"
if _SHARED_DIR.exists() and str(_SHARED_DIR) not in sys.path:
    sys.path.insert(0, str(_SHARED_DIR))

from LGA_NKS_ColorManagement_Config import (  # noqa: E402
    es_archivo_de_video,
    get_color_management,
    is_color_managed,
    resolve_ocio_name,
    resolve_video_ocio_name,
)
from LGA_NKS_Flow_NamingUtils import (  # noqa: E402
    clean_base_name,
    extract_project_name,
    extract_project_name_from_path,
)


def _get_task_exr_tracks():
    """
    Import DIFERIDO de TASK_EXR_TRACKS.

    LGA_NKS_GetClip hace `import hiero.core` a nivel de modulo, asi que
    importarlo fuera de Nuke/Hiero explota. Se posterga hasta el momento en
    que hace falta de verdad: adentro del camino managed, que solo corre
    llamado desde el panel, adentro de Hiero.
    """
    from LGA_NKS_GetClip import TASK_EXR_TRACKS

    return TASK_EXR_TRACKS


# ============================
# Camino VIEJO (proyectos sin color management)
# ============================

COLORSPACE_INVALIDO = ("rec709", "gamma2.2")
COLORSPACE_CORRECTO = "Output - Rec.709"


def extraer_colorspace_desde_read(clip):
    """Intenta obtener el valor del knob 'colorspace' del nodo Read."""
    try:
        read_node = clip.readNode()
        if read_node and "colorspace" in read_node.knobs():
            return read_node["colorspace"].value()
    except Exception:
        pass
    return None


def _ruta_media(clip):
    """Ruta del primer archivo de la media del clip, o "" si no se puede leer."""
    try:
        media = clip.mediaSource()
        fileinfos = media.fileinfos() if media else None
        return fileinfos[0].filename() if fileinfos else ""
    except Exception:
        return ""


def _es_video(clip, mxf_es_video=False):
    """
    True si la media del clip es un archivo de video (mp4, mov). Con
    `mxf_es_video`, un .mxf tambien cuenta (ver _mxf_es_video_en_track).
    """
    ruta = _ruta_media(clip)
    if mxf_es_video and ruta.lower().endswith(".mxf"):
        return True
    return es_archivo_de_video(ruta)


def _mxf_es_video_en_track(track_token):
    """
    Un MXF es video de display (DNxHR de review: Rec.709) salvo en un track de
    plates, donde puede ser material de camara (ARRIRAW, X-OCN) y sigue el token
    del track. POR QUE: un MXF de review puesto en `_comp_` tomaba la regla de
    los EXR publicados y quedaba en ACES2065-1.
    """
    return track_token != "plates"


def _project_name_de_clip(clip):
    """
    Nombre canonico del proyecto al que pertenece un clip, sacado de la RUTA
    de su media (VFX-<PROYECTO>), no del nombre del .hrox.

    Devuelve "" si no se puede resolver.
    """
    file_path = _ruta_media(clip)
    if not file_path:
        return ""
    return extract_project_name_from_path(file_path) or ""


def buscar_y_cambiar_clips_rec709_en_todos(proyecto, corregidos, saltados_managed):
    """Recorre todos los clips del proyecto y corrige los que tengan colorspace 'rec709' o 'gamma2.2'."""
    for clip in proyecto.clips():
        # 🔴 Un clip que pertenece a un proyecto CON color management NO se toca por este
        # camino, aunque el proyecto activo no sea el suyo.
        #
        # `hiero.core.projects()` devuelve TODOS los proyectos abiertos, y en Nuke Studio es
        # normal tener dos. Antes eso era inofensivo: todos recibian el mismo tratamiento.
        # Ahora no: apretar el boton con un proyecto NO managed activo barria tambien el bin
        # del managed que estuviera abierto al lado y le pisaria el colorspace de sus plates
        # con Output - Rec.709, sin aviso y sin pasar por la deteccion de conflictos, que
        # solo corre del lado managed. El filtro va por CLIP y no por proyecto porque el
        # nombre canonico sale de la ruta del media, no del nombre del .hrox.
        clip_project = _project_name_de_clip(clip)
        if clip_project and is_color_managed(clip_project):
            saltados_managed.add(clip_project)
            debug_print(
                "[legacy] {0} pertenece a {1}, que esta color managed: no se toca.".format(
                    clip.name(), clip_project
                )
            )
            continue

        colorspace = extraer_colorspace_desde_read(clip)
        if colorspace and colorspace.lower() in COLORSPACE_INVALIDO:
            try:
                clip.setSourceMediaColourTransform(COLORSPACE_CORRECTO)
                path = clip.mediaSource().firstpath()
                corregidos.append((clip.name(), path, colorspace))
                debug_print(
                    "[legacy] {0}: {1} -> {2}".format(
                        clip.name(), colorspace, COLORSPACE_CORRECTO
                    )
                )
            except Exception as e:
                print("Error al cambiar el colorspace de {0}: {1}".format(clip.name(), e))
                debug_print("[legacy][ERROR] {0}: {1}".format(clip.name(), e))


def corregir_clips_con_colorspace_rec709():
    """Camino viejo: recorre TODOS los clips del bin de cada proyecto abierto."""
    import hiero.core

    proyectos = hiero.core.projects()
    if not proyectos:
        debug_print("[legacy] No hay proyectos abiertos.")
        return

    corregidos = []
    saltados_managed = set()

    for proyecto in proyectos:
        debug_print("[legacy] Explorando proyecto: {0}".format(proyecto.name()))
        buscar_y_cambiar_clips_rec709_en_todos(proyecto, corregidos, saltados_managed)

    if corregidos:
        debug_print("Clips corregidos con nuevo colorspace:")
        for nombre, ruta, cs in corregidos:
            debug_print(" - {0}: {1} -> {2} ({3})".format(nombre, cs, COLORSPACE_CORRECTO, ruta))
    else:
        debug_print("No se encontraron clips con colorspace 'rec709' o 'gamma2.2'.")

    if saltados_managed:
        debug_print(
            "Se saltearon los clips de estos proyectos, que tienen color management: {0}".format(
                ", ".join(sorted(saltados_managed))
            )
        )


# ============================
# Camino MANAGED (color management por proyecto)
# ============================


def _resolve_active_project_name(seq):
    """
    Nombre del proyecto del timeline activo: primer clip con media de la
    secuencia, resuelto con NamingUtils (ruta primero, filename despues).
    Mismo patron de llamada que LGA_NKS_Flow_TripleCheck.collect_timeline.

    Devuelve "" si no se pudo resolver (secuencia vacia, o ningun clip con
    media localizable).
    """
    import hiero.core

    for track in seq.videoTracks():
        for item in track:
            if isinstance(item, hiero.core.EffectTrackItem):
                continue
            try:
                source = item.source()
                media = source.mediaSource() if source else None
                fileinfos = media.fileinfos() if media else None
                file_path = fileinfos[0].filename() if fileinfos else ""
            except Exception:
                file_path = ""

            if not file_path:
                continue

            project_name = extract_project_name_from_path(file_path)
            if project_name:
                debug_print("[managed] Proyecto (desde ruta): {0}".format(project_name))
                return project_name

            base_name = clean_base_name(os.path.basename(file_path))
            project_name = extract_project_name(base_name)
            if project_name:
                debug_print(
                    "[managed] Proyecto (fallback filename): {0}".format(project_name)
                )
                return project_name

    return ""


def _clasificar_track(track_name, exr_tracks):
    """
    Devuelve el token ('plates' | 'exr_publish' | 'editref') que le corresponde
    a un track por su nombre, o None si el track no se toca.

    'editref' no es una clave de color_management: en esos tracks solo se tocan
    los videos (ver _regla_de_clip). Se detecta como en LGA_import_shots
    ("editref" en el nombre: EditRef, EditRefClean), ignorando ademas espacios y
    guiones para que "Edit Ref" tambien entre.
    """
    nombre = (track_name or "").strip()
    if not nombre:
        return None
    if nombre.lower().endswith("plate"):
        return "plates"
    if nombre.lower() in [t.lower() for t in exr_tracks]:
        return "exr_publish"
    if "editref" in "".join(c for c in nombre.lower() if c.isalnum()):
        return "editref"
    return None


# Regla de los clips de video (mp4, mov): Rec.709 de display, este en el track
# que este. No es una clave de color_management; el nombre real lo resuelve
# _resolver_en_lista, que para un video ignora el token.
REGLA_VIDEO = "video"


def _regla_de_clip(clip, track_token):
    """
    Regla que le toca a un clip segun su track: un video va a REGLA_VIDEO en
    cualquier track con token; en un track 'editref' lo que no es video no se
    toca (None); el resto sigue el token del track.
    """
    if not track_token:
        return None
    if _es_video(clip, _mxf_es_video_en_track(track_token)):
        return REGLA_VIDEO
    if track_token == "editref":
        return None
    return track_token


def _token_de_regla(cm_config, regla):
    """Token a resolver para una regla: el del proyecto, o REGLA_VIDEO tal cual."""
    if regla == REGLA_VIDEO:
        return REGLA_VIDEO
    return cm_config.get(regla) if regla else None


def _clip_key(clip):
    """
    Clave estable para agrupar el MISMO clip visto desde distintos
    TrackItems.

    `id(clip)` no sirve: cada trackItem.source() puede devolver un wrapper de
    Python nuevo para el mismo Clip nativo (ver el helper _guid() de
    LGA_NKS_ApplyAMF.py, que existe por el mismo motivo: "comparar identidad
    entre dos barridos distintos"). guid() es estable entre llamadas; si no
    esta disponible, se cae a id() como ultimo recurso (en el peor caso, dos
    referencias al mismo clip nativo se tratan como clips distintos y no
    detectan un conflicto real, pero no rompe).
    """
    try:
        return clip.guid()
    except Exception:
        return id(clip)


def _nombre_clip_seguro(clip):
    try:
        return clip.name()
    except Exception:
        return "<clip>"


def _pendiente(clip, nombre_real):
    """Item para `programar_verificacion`: con el guid del proyecto, para no leer
    clips de un proyecto que se cerro mientras se esperaba."""
    try:
        guid = clip.project().guid()
    except Exception:
        guid = None
    return (clip, nombre_real, _nombre_clip_seguro(clip), guid)


def _clips_por_regla(seq, exr_tracks):
    """
    Agrupa, por regla (ver _regla_de_clip), los clips que le corresponden a
    cada una.

    Devuelve (asignaciones, conflictos):
      - asignaciones: {clip_key: (regla, clip, track_name)} para clips con
        UNA sola regla.
      - conflictos: [(clip, [(regla, track_name), ...])] para clips que
        matchean mas de una regla.

    Un video tiene siempre la regla REGLA_VIDEO, asi que el mismo mp4 en aPlate
    y en EditRef no es un conflicto.

    Se agrupa TODO antes de aplicar nada, porque el colorspace vive en el
    Clip del bin y no en el TrackItem: si un mismo clip aparece bajo dos
    tracks con reglas distintas, aplicar la primera que se encuentre lo
    dejaria con el token equivocado segun el orden de iteracion.
    """
    import hiero.core

    por_clip = {}  # clip_key -> {"clip": clip, "reglas": {(token, track_name), ...}}

    for track in seq.videoTracks():
        token = _clasificar_track(track.name(), exr_tracks)
        if not token:
            continue

        for item in track:
            if isinstance(item, hiero.core.EffectTrackItem):
                continue
            try:
                clip = item.source()
            except Exception:
                clip = None
            if clip is None:
                continue
            regla = _regla_de_clip(clip, token)
            if not regla:
                continue

            key = _clip_key(clip)
            entry = por_clip.setdefault(key, {"clip": clip, "reglas": set()})
            entry["reglas"].add((regla, track.name()))

    asignaciones = {}
    conflictos = []
    for key, entry in por_clip.items():
        tokens = set(token for token, _track_name in entry["reglas"])
        if len(tokens) > 1:
            conflictos.append((entry["clip"], sorted(entry["reglas"])))
            continue
        token, track_name = next(iter(entry["reglas"]))
        asignaciones[key] = (token, entry["clip"], track_name)

    return asignaciones, conflictos


class ListaTransformsDeRespaldo(object):
    """
    Lista de transforms OCIO del PROYECTO, sacada del primer clip que la devuelva.
    Se busca una sola vez por corrida, y solo si algun clip la necesita.

    POR QUE: `clip.getAvailableOcioColourTransforms()` tira 'Could not get colour
    transform.' en algunos clips. En un show real fallo en TODOS los que estaban en
    `compositing_linear` (43 plates y comps visibles) y en EditRefs en
    `Output - Rec.709`, y esos clips quedaban como 'sin transform' sin arreglarse,
    justo los que habia que arreglar. El set directo sobre esos mismos clips SI
    funciona. Como el config OCIO es del proyecto, la lista de cualquier otro clip
    del proyecto es la misma: se resuelve contra esa y se setea directo.
    """

    def __init__(self, seq):
        self._seq = seq
        self._lista = None
        self._buscada = False
        self.origen = None
        self.intentos = 0

    @property
    def buscada(self):
        return self._buscada

    def _candidatos(self):
        import hiero.core

        # Primero los clips del timeline (lo mas probable es que alguno responda),
        # despues todos los del bin del proyecto.
        for track in self._seq.videoTracks():
            for item in track:
                if isinstance(item, hiero.core.EffectTrackItem):
                    continue
                try:
                    yield item.source()
                except Exception:
                    continue
        try:
            for clip in self._seq.project().clips():
                yield clip
        except Exception:
            return

    def obtener(self):
        if not self._buscada:
            self._buscada = True
            for clip in self._candidatos():
                self.intentos += 1
                try:
                    lista = clip.getAvailableOcioColourTransforms()
                except Exception:
                    continue
                if lista:
                    self._lista = list(lista)
                    self.origen = _nombre_clip_seguro(clip)
                    debug_print(
                        "[managed] Lista de transforms de respaldo: de {0} ({1} intentos, "
                        "{2} nombres)".format(self.origen, self.intentos, len(self._lista))
                    )
                    break
            if self._lista is None:
                debug_print(
                    "[managed][ERROR] Ningun clip del proyecto devolvio la lista de "
                    "transforms OCIO ({0} intentos)".format(self.intentos)
                )
        return self._lista


def _resolver_en_lista(clip, wanted_token, lista):
    """
    Un video (mp4, mov) va al Rec.709 de display del config, sin importar el
    token de su track: es material de display, no un plate de camara. Un EditRef
    en mp4 que quedo en un track de plates terminaba en ACEScg. Un MXF llega aca
    como video solo con wanted_token == REGLA_VIDEO (lo decide _regla_de_clip
    con su track).
    """
    if wanted_token == REGLA_VIDEO or _es_video(clip):
        return resolve_video_ocio_name(lista)
    return resolve_ocio_name(wanted_token, lista)


def resolver_nombre_para_clip(clip, wanted_token, respaldo=None):
    """
    Resuelve un token neutro contra el config OCIO activo del clip. Si el clip es
    un video (mp4, mov), resuelve Rec.709 en lugar del token (_resolver_en_lista).

    Devuelve (nombre_real, error, via_respaldo):
      - nombre_real: None si no resolvio o si no hubo lista contra la cual resolver.
      - error: la excepcion de `getAvailableOcioColourTransforms()` del clip, si
        fallo Y no hubo respaldo que la reemplace.
      - via_respaldo: True si se resolvio contra la lista de OTRO clip del proyecto
        (ver ListaTransformsDeRespaldo). En ese caso el set conviene verificarlo
        despues (`programar_verificacion`).
    """
    try:
        disponibles = clip.getAvailableOcioColourTransforms()
    except Exception as e:
        lista = respaldo.obtener() if respaldo is not None else None
        if not lista:
            return None, e, False
        return _resolver_en_lista(clip, wanted_token, lista), None, True
    return _resolver_en_lista(clip, wanted_token, disponibles), None, False


# Cuanto esperar para releer lo seteado. El set es diferido (lo aplica el event
# loop de NKS); 300 ms sobra y no se nota.
VERIFICACION_MS = 300


def _verificar_seteos(pendientes):
    """
    Relee los clips seteados por la lista de respaldo y AGREGA el resultado al
    .log de la corrida (que ya se volco). Si alguno no quedo, avisa por consola.
    """
    lineas = []
    fallidos = 0
    # Si el usuario cerro el proyecto en los 300 ms de espera, sus clips ya no
    # existen: no se leen. Se compara por guid, que es lo unico estable.
    try:
        import hiero.core

        abiertos = {p.guid() for p in hiero.core.projects()}
    except Exception:
        abiertos = None
    sin_verificar = 0
    for clip, esperado, etiqueta, guid_proyecto in pendientes:
        if abiertos is not None and guid_proyecto not in abiertos:
            lineas.append(" - SIN VERIFICAR {0}: el proyecto ya no esta abierto".format(etiqueta))
            sin_verificar += 1
            continue
        try:
            actual = clip.sourceMediaColourTransform()
        except Exception as e:
            actual = "<error al leer: {0}>".format(e)
        if actual == esperado:
            lineas.append(" - OK {0}: {1}".format(etiqueta, actual))
        else:
            fallidos += 1
            lineas.append(" - NO QUEDO {0}: se pidio {1}, quedo {2}".format(etiqueta, esperado, actual))
    encabezado = "[verificacion] Seteos por lista de respaldo: {0} OK, {1} no quedaron, {2} sin verificar.".format(
        len(pendientes) - fallidos - sin_verificar, fallidos, sin_verificar
    )
    try:
        with open(LOG_PATH, "a", encoding="utf-8", newline="\n") as handle:
            handle.write("\n".join([encabezado] + lineas) + "\n")
    except Exception:
        pass
    if fallidos:
        print(
            "Fix Colorspaces: {0} clips no tomaron el colorspace. Detalle en "
            "logs/DebugPy_LGA_NKS_FixColorspaces.log".format(fallidos)
        )


def programar_verificacion(pendientes):
    """
    Agenda `_verificar_seteos` para despues de que NKS aplique los sets.

    No se puede verificar en la misma corrida: `setSourceMediaColourTransform()` es
    diferido y releer enseguida devuelve el valor viejo (medido).
    """
    if not pendientes:
        return
    try:
        from LGA_NKS_Shared.LGA_QtAdapter_HieroTools import QtCore
    except Exception as e:
        debug_print("[managed] Sin QtCore, no se verifican los seteos: {0}".format(e))
        return
    copia = list(pendientes)
    QtCore.QTimer.singleShot(VERIFICACION_MS, lambda: _verificar_seteos(copia))


def _transform_actual(clip):
    try:
        return clip.sourceMediaColourTransform()
    except Exception:
        return None


def aplicar_nombre_a_clip(clip, nombre_real):
    """
    Pone `nombre_real` como color transform del clip, salvo que ya lo tenga.

    Devuelve (estado, actual) con estado 'ya_bien', 'corregido' o 'error'.

    🔴 El seteo NO se ve en el momento: `sourceMediaColourTransform()` sigue
    devolviendo el valor viejo hasta que NKS vuelve al event loop (medido con
    +Building_Blocks/explore_fixcolor_versions.py). No releer para verificar
    dentro de la misma corrida: siempre daria "no se aplico".
    """
    actual = _transform_actual(clip)
    if actual == nombre_real:
        return "ya_bien", actual
    try:
        clip.setSourceMediaColourTransform(nombre_real)
    except Exception as e:
        debug_print(
            "[managed][ERROR] No se pudo setear {0}: {1}".format(_nombre_clip_seguro(clip), e)
        )
        return "error", actual
    return "corregido", actual


def _bin_item_seguro(clip):
    """
    BinItem del clip, o None si no hay o si quedo HUERFANO (clip zombie).

    🔴 Sobre un BinItem huerfano, `items()` y `activeItem()` CRASHEAN NKS (access
    violation, lectura de NULL en studio-16.0.4.dll): no tiran una excepcion que se
    pueda atajar. Un timeline con zombies tiraba NKS al terminar cada Flow Pull
    (medido: 153 zombies en una secuencia; crash en el primero). Por eso se
    descartan antes con las dos unicas llamadas seguras, `parentBin()` y
    `project()`, igual que `es_zombie()` de LGA_NKS_FixZombieClips.py. Ver
    docs/Docu_Clips_Zombie.md.
    """
    try:
        bin_item = clip.binItem()
    except Exception:
        return None
    if bin_item is None:
        return None
    try:
        bin_item.parentBin()
        if bin_item.project() is None:
            return None
    except Exception:
        return None
    return bin_item


def _bin_key(bin_item):
    try:
        return bin_item.guid()
    except Exception:
        return id(bin_item)


def corregir_versiones_del_bin_item(
    bin_item,
    nombre_real,
    ya_procesados,
    track_name,
    versiones_corregidas,
    pendientes=None,
    clip_visible=None,
    wanted_token=None,
    respaldo=None,
    track_token=None,
):
    """
    Aplica `nombre_real` a TODAS las versiones ya cargadas en el BinItem, no solo
    a la que muestra el timeline.

    POR QUE: cada `Version` de un BinItem es OTRO Clip, con su propio color
    transform. Corrigiendo solo la visible, al pasar a otra version (Alt+flecha o
    el selector de versiones) el clip vuelve al espacio que traia.

    - Solo las versiones que YA estan en el BinItem (`binItem.items()`): no se
      escanea disco. Escanear (VersionScanner) es lo caro y no es trabajo de este
      boton.
    - NO se cambia la version activa: el colorspace seteado en una version no
      activa persiste y se ve al activarla (medido).
    - El nombre real se resolvio una vez contra el clip visible: todas las
      versiones del BinItem viven en el mismo proyecto, o sea en el mismo config
      OCIO. Resolverlo por version costaria ~1 ms cada una sin cambiar nada.
    - `ya_procesados`: claves de clips ya tratados (los visibles de otros
      TrackItems), para no tocarlos dos veces.
    - `pendientes`: si viene, cada version seteada se agrega para verificarla
      despues (se usa cuando el nombre salio de la lista de respaldo).
    - `clip_visible` (+ `wanted_token`, `respaldo`): si viene, una version de
      OTRO tipo que la visible (video contra secuencia, ej. un EditRef en mp4 y
      su v02 en EXR) no hereda `nombre_real`: se resuelve aparte, una vez por
      tipo. Un video va a Rec.709; lo que no es video sigue `wanted_token`, que
      es el token del TRACK (None en un EditRef: esas versiones no se tocan).
    - `track_token`: token del track ('plates', 'exr_publish', 'editref'). Decide
      si una version MXF cuenta como video (ver _mxf_es_video_en_track).

    Costo medido: ~0.1 ms por version en Python mas ~5 ms por version que NKS
    procesa despues, al volver al event loop. No lee media: cuesta lo mismo con
    EXR de red de 10 MB que con archivos locales de 7 KB. 250 versiones ~ 1.3 s.
    """
    try:
        versiones = list(bin_item.items())
    except Exception as e:
        debug_print(
            "[managed][ERROR] No se pudieron leer las versiones de un BinItem: {0}".format(e)
        )
        return
    por_tipo = clip_visible is not None
    mxf_video = _mxf_es_video_en_track(track_token)
    nombres_por_tipo = {_es_video(clip_visible, mxf_video): nombre_real} if por_tipo else {}
    for version in versiones:
        try:
            clip_version = version.item()
        except Exception:
            clip_version = None
        if clip_version is None:
            continue
        key = _clip_key(clip_version)
        if key in ya_procesados:
            continue
        ya_procesados.add(key)
        nombre_version = nombre_real
        if por_tipo:
            tipo = _es_video(clip_version, mxf_video)
            if tipo not in nombres_por_tipo:
                nombres_por_tipo[tipo] = (
                    resolver_nombre_para_clip(
                        clip_version, REGLA_VIDEO if tipo else wanted_token, respaldo
                    )[0]
                    if tipo or wanted_token
                    else None
                )
            nombre_version = nombres_por_tipo[tipo]
            if not nombre_version:
                debug_print(
                    "[managed] version {0}: sin transform para su tipo, no se toca".format(
                        _nombre_clip_seguro(clip_version)
                    )
                )
                continue
        estado, actual = aplicar_nombre_a_clip(clip_version, nombre_version)
        if estado == "corregido":
            versiones_corregidas.append(
                (_nombre_clip_seguro(clip_version), track_name, actual, nombre_version)
            )
            if pendientes is not None:
                pendientes.append(_pendiente(clip_version, nombre_version))


def corregir_clips_con_color_management(project_name, cm_config, seq, incluir_versiones=True):
    """
    Camino managed: aplica el token que le corresponde a cada track de
    plate/publish, resolviendolo contra el config OCIO activo del clip. Con
    `incluir_versiones` corrige ademas las demas versiones ya cargadas del
    BinItem de cada clip (ver corregir_versiones_del_bin_item).
    """
    exr_tracks = _get_task_exr_tracks()
    asignaciones, conflictos = _clips_por_regla(seq, exr_tracks)

    corregidos = []
    ya_bien = []
    sin_transform = []
    versiones_corregidas = []
    con_respaldo = []
    pendientes = []
    respaldo = ListaTransformsDeRespaldo(seq)
    resueltos = {}  # regla (o REGLA_VIDEO) -> nombre real ya resuelto en esta corrida

    # Clips visibles ya tratados (o en conflicto): la pasada por versiones no los
    # vuelve a tocar.
    ya_procesados = set(asignaciones.keys())
    ya_procesados.update(_clip_key(clip) for clip, _reglas in conflictos)

    # BinItem -> tokens de TRACK de sus clips visibles. Si dos versiones del mismo
    # BinItem estan en tracks con reglas distintas, sus demas versiones no tienen
    # una regla clara y no se tocan. Va por track y no por regla: un mp4 v01 y un
    # EXR v02 del mismo BinItem en aPlate tienen reglas distintas (video, plates)
    # pero un track claro.
    tokens_por_bin = {}
    for _regla, clip, track_name in asignaciones.values():
        bin_item = _bin_item_seguro(clip)
        if bin_item is not None:
            tokens_por_bin.setdefault(_bin_key(bin_item), set()).add(
                _clasificar_track(track_name, exr_tracks)
            )
    for clip, reglas in conflictos:
        bin_item = _bin_item_seguro(clip)
        if bin_item is not None:
            tokens_por_bin.setdefault(_bin_key(bin_item), set()).update(
                _clasificar_track(n, exr_tracks) for _r, n in reglas
            )
    bins_hechos = set()

    for token, clip, track_name in asignaciones.values():
        wanted_token = _token_de_regla(cm_config, token)
        if not wanted_token:
            # El proyecto es managed pero no declaro token para esta regla
            # (ej. exr_publish vacio): no hay nada que resolver para este clip.
            debug_print(
                "[managed] {0} ({1}): sin token configurado para '{2}', se ignora".format(
                    _nombre_clip_seguro(clip), track_name, token
                )
            )
            continue

        # La lista de OCIO es del proyecto: si el clip ya tiene lo que dio otro con
        # la misma regla, pedirsela a el da lo mismo.
        regla = REGLA_VIDEO if wanted_token == REGLA_VIDEO or _es_video(clip) else wanted_token
        ya_resuelto = regla in resueltos and _transform_actual(clip) == resueltos[regla]
        if ya_resuelto:
            nombre_real, error, via_respaldo = resueltos[regla], None, False
        else:
            nombre_real, error, via_respaldo = resolver_nombre_para_clip(
                clip, wanted_token, respaldo
            )
            if nombre_real:
                resueltos[regla] = nombre_real
        if error is not None:
            sin_transform.append((_nombre_clip_seguro(clip), track_name, wanted_token))
            debug_print(
                "[managed][ERROR] {0}: no se pudieron leer los transforms disponibles ({1})".format(
                    _nombre_clip_seguro(clip), error
                )
            )
            continue
        if not nombre_real:
            sin_transform.append((_nombre_clip_seguro(clip), track_name, wanted_token))
            debug_print(
                "[managed] {0} ({1}): '{2}' no resolvio contra el config OCIO activo".format(
                    _nombre_clip_seguro(clip), track_name, wanted_token
                )
            )
            continue

        estado, actual = aplicar_nombre_a_clip(clip, nombre_real)
        if via_respaldo:
            con_respaldo.append((_nombre_clip_seguro(clip), track_name, estado))
        if estado == "ya_bien":
            ya_bien.append((_nombre_clip_seguro(clip), track_name, nombre_real))
        elif estado == "corregido":
            corregidos.append((_nombre_clip_seguro(clip), track_name, actual, nombre_real))
            if via_respaldo:
                pendientes.append(_pendiente(clip, nombre_real))
            debug_print(
                "[managed] {0} ({1}): {2} -> {3}{4}{5}".format(
                    _nombre_clip_seguro(clip),
                    track_name,
                    actual,
                    nombre_real,
                    " (video: Rec.709)" if token == REGLA_VIDEO else "",
                    " (lista de respaldo)" if via_respaldo else "",
                )
            )
        else:
            sin_transform.append((_nombre_clip_seguro(clip), track_name, wanted_token))

        if not incluir_versiones:
            continue
        bin_item = _bin_item_seguro(clip)
        if bin_item is None:
            continue
        bin_key = _bin_key(bin_item)
        if bin_key in bins_hechos:
            continue
        bins_hechos.add(bin_key)
        if len(tokens_por_bin.get(bin_key, ())) > 1:
            debug_print(
                "[managed] {0}: sus versiones estan en tracks con reglas distintas, "
                "no se tocan las demas versiones".format(_nombre_clip_seguro(clip))
            )
            continue
        nuevos = []
        corregir_versiones_del_bin_item(
            bin_item,
            nombre_real,
            ya_procesados,
            track_name,
            versiones_corregidas,
            nuevos,
            clip_visible=clip,
            wanted_token=cm_config.get(_clasificar_track(track_name, exr_tracks) or ""),
            respaldo=respaldo,
            track_token=_clasificar_track(track_name, exr_tracks),
        )
        if nuevos and ya_resuelto:
            # Solo ahora importa si la lista de este clip falla: decide si se verifica.
            via_respaldo = resolver_nombre_para_clip(clip, wanted_token, respaldo)[2]
        if via_respaldo:
            pendientes.extend(nuevos)

    _imprimir_resumen_managed(
        project_name,
        corregidos,
        ya_bien,
        conflictos,
        sin_transform,
        versiones_corregidas,
        con_respaldo,
        respaldo,
    )
    programar_verificacion(pendientes)


def _imprimir_resumen_managed(
    project_name,
    corregidos,
    ya_bien,
    conflictos,
    sin_transform,
    versiones_corregidas=(),
    con_respaldo=(),
    respaldo=None,
):
    debug_print(
        "Color management ({0}): {1} corregidos, {2} ya estaban bien, {3} en conflicto, "
        "{4} sin transform disponible, {5} versiones no visibles corregidas, "
        "{6} resueltos con la lista de respaldo.".format(
            project_name,
            len(corregidos),
            len(ya_bien),
            len(conflictos),
            len(sin_transform),
            len(versiones_corregidas),
            len(con_respaldo),
        )
    )

    if respaldo is not None and respaldo.buscada:
        if respaldo.origen:
            debug_print(
                "Lista de transforms de respaldo: de {0}. La verificacion de esos "
                "seteos se agrega al final de este log.".format(respaldo.origen)
            )
        else:
            # Caso sin salida: no hay contra que resolver el token. Se avisa tambien
            # por consola, porque si no el boton parece no hacer nada.
            mensaje = (
                "NINGUN clip del proyecto devolvio la lista de transforms OCIO "
                "({0} intentos): los clips 'sin transform' de abajo no se pudieron "
                "resolver.".format(respaldo.intentos)
            )
            debug_print(mensaje)
            print("Fix Colorspaces ({0}): {1}".format(project_name, mensaje))

    if versiones_corregidas:
        debug_print("Versiones no visibles corregidas:")
        for nombre, track_name, antes, despues in versiones_corregidas:
            debug_print(" - {0} [{1}]: {2} -> {3}".format(nombre, track_name, antes, despues))

    if corregidos:
        debug_print("Corregidos:")
        for nombre, track_name, antes, despues in corregidos:
            debug_print(" - {0} [{1}]: {2} -> {3}".format(nombre, track_name, antes, despues))

    if conflictos:
        debug_print("En conflicto (no tocados):")
        for clip, reglas in conflictos:
            nombre = _nombre_clip_seguro(clip)
            tracks = ", ".join("{0}:{1}".format(token, track_name) for token, track_name in reglas)
            debug_print(" - {0}: aparece bajo reglas distintas ({1})".format(nombre, tracks))

    if sin_transform:
        debug_print("Sin transform disponible (no tocados):")
        for nombre, track_name, token in sin_transform:
            debug_print(" - {0} [{1}]: token '{2}' no resolvio".format(nombre, track_name, token))


# ============================
# MXF a Video Range (los dos caminos)
# ============================

# Knob del Read de NKS que decide como se interpreta el rango del YUV de un MXF.
# Sus valores son exactamente estos dos (medido en NKS 17.0v4).
KNOB_DATA_RANGE = "dataRange"
DATA_RANGE_VIDEO = "Video Range"


def _es_mxf(clip):
    return _ruta_media(clip).lower().endswith(".mxf")


def _poner_video_range(clip):
    """
    Pone el knob dataRange del Read del clip en 'Video Range'.

    Devuelve (estado, antes) con estado 'corregido', 'ya_bien' o 'sin_knob'.

    `clip.readNode()` devuelve el Read VIVO del clip, no una copia: el valor
    escrito ahi persiste y cambia la decodificacion (medido con
    clip.thumbnail(): un DNxHR pasa de media 28.9 a 18.8 al pasar a Video
    Range). El Clip no tiene un setter propio para esto.
    """
    try:
        knob = clip.readNode().knobs().get(KNOB_DATA_RANGE)
    except Exception:
        knob = None
    if knob is None:
        return "sin_knob", None
    antes = knob.value()
    if antes == DATA_RANGE_VIDEO:
        return "ya_bien", antes
    knob.setValue(DATA_RANGE_VIDEO)
    return "corregido", antes


def pasar_mxf_a_video_range(seq=None):
    """
    Pasa a Video Range y a Rec.709 de display todos los MXF de la secuencia
    activa, en cualquier track, y las versiones MXF ya cargadas del BinItem de
    cada clip del timeline (aunque la version visible no sea MXF).

    POR QUE: los MXF de review (DNxHR) son video legal en Rec.709, pero NKS los
    abre en Full Range y se ven lavados, y en un track sin regla (por ejemplo
    `MXF`) el camino managed no les toca el colorspace. Esto no depende del color
    management del proyecto: corre igual en los dos caminos, y tambien al
    terminar el Flow Pull. Las demas versiones se tocan porque cada Version es
    otro Clip con su propio Read y su propio colorspace.

    Un MXF que aparece en un track de plates (el mismo clip, o una version de un
    BinItem que esta en plates) recibe el Video Range pero NO el colorspace:
    puede ser material de camara y su espacio lo decide el token del track.
    """
    import hiero.core
    import hiero.ui

    if seq is None:
        seq = hiero.ui.activeSequence()
    if seq is None:
        debug_print("[mxf] No hay secuencia activa.")
        return

    exr_tracks = _get_task_exr_tracks()
    clips = {}  # clip_key -> [clip, en_plates]
    del_timeline = {}  # clip_key -> [clip, en_plates], todos los clips (MXF o no)

    for track in seq.videoTracks():
        en_plates = _clasificar_track(track.name(), exr_tracks) == "plates"
        for item in track:
            if isinstance(item, hiero.core.EffectTrackItem):
                continue
            try:
                clip = item.source()
            except Exception:
                continue
            if clip is None:
                continue
            key = _clip_key(clip)
            if _es_mxf(clip):
                entrada = clips.setdefault(key, [clip, False])
                entrada[1] = entrada[1] or en_plates
            entrada = del_timeline.setdefault(key, [clip, False])
            entrada[1] = entrada[1] or en_plates

    # Un BinItem por clip unico del timeline. _bin_item_seguro() descarta los
    # huerfanos (clips zombie): sobre esos, items() crashea NKS.
    for clip, en_plates in del_timeline.values():
        bin_item = _bin_item_seguro(clip)
        if bin_item is None:
            continue
        try:
            versiones = list(bin_item.items())
        except Exception:
            continue
        for version in versiones:
            try:
                clip_version = version.item()
            except Exception:
                continue
            if clip_version is None or not _es_mxf(clip_version):
                continue
            entrada = clips.setdefault(_clip_key(clip_version), [clip_version, False])
            entrada[1] = entrada[1] or en_plates

    rango_corregidos = []
    rango_ya_bien = 0
    sin_knob = []
    cs_corregidos = []
    cs_ya_bien = 0
    cs_sin_transform = []
    en_plates_saltados = []
    pendientes = []
    respaldo = ListaTransformsDeRespaldo(seq)

    for clip, en_plates in clips.values():
        nombre = _nombre_clip_seguro(clip)
        try:
            estado, antes = _poner_video_range(clip)
        except Exception as e:
            debug_print("[mxf][ERROR] rango de {0}: {1}".format(nombre, e))
            estado, antes = "error", None
        if estado == "corregido":
            rango_corregidos.append((nombre, antes))
        elif estado == "ya_bien":
            rango_ya_bien += 1
        elif estado == "sin_knob":
            sin_knob.append(nombre)

        if en_plates:
            en_plates_saltados.append(nombre)
            continue
        nombre_real, error, via_respaldo = resolver_nombre_para_clip(clip, REGLA_VIDEO, respaldo)
        if not nombre_real:
            cs_sin_transform.append((nombre, error))
            continue
        estado_cs, antes_cs = aplicar_nombre_a_clip(clip, nombre_real)
        if estado_cs == "corregido":
            cs_corregidos.append((nombre, antes_cs, nombre_real))
            if via_respaldo:
                pendientes.append(_pendiente(clip, nombre_real))
        elif estado_cs == "ya_bien":
            cs_ya_bien += 1
        else:
            cs_sin_transform.append((nombre, "no se pudo setear"))

    debug_print(
        "MXF: {0} pasados a {1} ({2} ya estaban, {3} sin knob {4}); colorspace: "
        "{5} corregidos, {6} ya estaban, {7} sin transform, {8} en tracks de plates "
        "(no se les toca el colorspace).".format(
            len(rango_corregidos),
            DATA_RANGE_VIDEO,
            rango_ya_bien,
            len(sin_knob),
            KNOB_DATA_RANGE,
            len(cs_corregidos),
            cs_ya_bien,
            len(cs_sin_transform),
            len(en_plates_saltados),
        )
    )
    for nombre, antes in rango_corregidos:
        debug_print(" - rango {0}: {1} -> {2}".format(nombre, antes, DATA_RANGE_VIDEO))
    for nombre, antes, despues in cs_corregidos:
        debug_print(" - colorspace {0}: {1} -> {2}".format(nombre, antes, despues))
    for nombre in sin_knob:
        debug_print(" - SIN KNOB {0}".format(nombre))
    for nombre, motivo in cs_sin_transform:
        debug_print(" - SIN TRANSFORM {0}: {1}".format(nombre, motivo))
    for nombre in en_plates_saltados:
        debug_print(" - EN PLATES (colorspace sin tocar) {0}".format(nombre))
    programar_verificacion(pendientes)


# ============================
# Entry point
# ============================


def run_if_color_managed(seq=None):
    """
    Corre SOLO el camino managed sobre la secuencia dada (por defecto, la activa).

    Es el punto de entrada que comparten el boton del Edit Panel y el Flow Pull,
    que lo dispara al terminar: un bump de version cambia el clip a otra `Version`,
    que en Hiero es OTRO Clip con su propio color transform, asi que despues de un
    pull los clips recien versionados vuelven al espacio que traiga el archivo.

    Si el proyecto NO esta color managed no hace NADA: no cae al camino viejo. Esa
    decision es del llamador -`main()` la toma, el pull no-, porque correr el
    barrido de rec709 sobre todos los clips del bin como efecto secundario de un
    pull seria una sorpresa desagradable.

    🔴 NO abre grupo de undo: lo abre el LLAMADOR, que es la convencion del repo
    ("El undo lo maneja el propio script, para no anidar bloques",
    LGA_NKS_Edit_Panel.py). Los dos llamadores ya vienen dentro de uno: el boton por
    `fix_colorspaces()` del Edit Panel, y el pull por `run_FPT_pull()` /
    `run_FPT_pull_with_deselect()` del Flow Rev Panel, que envuelven `FPT_Hiero()` en
    `project.beginUndo("Run External Script")`. Una version anterior de esto abria su
    propio `beginUndo` para el pull, creyendo que el pull no tenia: lo tiene, pero lo
    abre el panel, no el archivo del pull. Anidarlos fusiona los macros y el Ctrl+Z
    deja de comportarse como uno espera.

    Devuelve True si el proyecto estaba managed (haya corrido bien o haya fallado)
    y False si no lo estaba, para que el llamador decida que sigue.
    """
    import hiero.ui

    if seq is None:
        seq = hiero.ui.activeSequence()
    if seq is None:
        debug_print("[managed] No hay secuencia activa.")
        return False

    project_name = _resolve_active_project_name(seq)
    if not project_name or not is_color_managed(project_name):
        return False

    cm_config = get_color_management(project_name)
    debug_print(
        "[managed] project_name={0!r} managed=True cm_config={1!r}".format(
            project_name, cm_config
        )
    )

    # 🔴 El camino managed atrapa sus propias excepciones y NO cae al camino viejo.
    # El porque esta en el header: el panel se traga las excepciones y devuelve True
    # igual, asi que sin esto el boton no hace nada y nadie se entera; y correr el
    # barrido de rec709 sobre un proyecto managed es justo lo que hay que evitar.
    try:
        corregir_clips_con_color_management(project_name, cm_config, seq)
    except Exception as e:
        print(
            "Fix Colorspaces fallo en el proyecto color managed {0}: {1}".format(
                project_name, e
            )
        )
        print(
            "No se aplico ningun cambio. El detalle esta en "
            "logs/DebugPy_LGA_NKS_FixColorspaces.log"
        )
        debug_print("[managed][ERROR] {0}".format(traceback.format_exc()))
    return True


def aplicar_a_track_item_si_managed(track_item, track_name_regla, seq=None):
    """
    Aplica la regla de color management a UN TrackItem y a todas las versiones
    ya cargadas de su BinItem. La usa Compare Versions para el clip que pone en
    el track COMPARE.

    POR QUE EXISTE: el clip de COMPARE es un Clip nuevo (Compare lo reemplaza
    por el archivo y le baja una version), asi que entra con el colorspace por
    default del archivo y no con el que dicta el proyecto. El track COMPARE no
    matchea ninguna regla por nombre, por eso la regla sale de
    `track_name_regla`: el nombre del track del clip ORIGINAL (`_comp_` ->
    exr_publish, `*plate` -> plates). Un video (mp4, mov) va a Rec.709 y en un
    EditRef solo se tocan los videos, igual que en el boton.

    Se corrigen TODAS las versiones del BinItem y no solo la del TrackItem
    porque Compare cambia la version con `binItem.setActiveVersion()` y el
    TrackItem recien la refleja al volver al event loop: en esta misma corrida
    `track_item.source()` todavia puede ser la version anterior.

    Misma deteccion de proyecto managed y misma resolucion de token que el
    boton y el Pull. NO abre undo (lo abre el llamador) y NO vuelca el log:
    el llamador llama a `volcar_log()` en su finally, como el Pull.

    Devuelve True si el proyecto estaba managed y la regla aplicaba.
    """
    import hiero.ui

    if seq is None:
        seq = hiero.ui.activeSequence()
    if seq is None or track_item is None:
        return False

    project_name = _resolve_active_project_name(seq)
    if not project_name or not is_color_managed(project_name):
        debug_print("[compare] proyecto {0!r} no managed: no se toca".format(project_name))
        return False

    token = _clasificar_track(track_name_regla, _get_task_exr_tracks())
    cm_config = get_color_management(project_name)
    try:
        clip = track_item.source()
    except Exception:
        clip = None
    regla = _regla_de_clip(clip, token) if clip is not None else None
    wanted_token = _token_de_regla(cm_config, regla)
    if not wanted_token:
        debug_print(
            "[compare] track {0!r}: sin regla de color (token {1!r}), no se toca".format(
                track_name_regla, token
            )
        )
        return False

    try:
        respaldo = ListaTransformsDeRespaldo(seq)
        nombre_real, error, via_respaldo = resolver_nombre_para_clip(
            clip, wanted_token, respaldo
        )
        if not nombre_real:
            debug_print(
                "[compare] {0}: '{1}' no resolvio contra el config OCIO activo ({2})".format(
                    _nombre_clip_seguro(clip), wanted_token, error
                )
            )
            if respaldo.buscada and not respaldo.origen:
                print(
                    "Compare Versions: ningun clip del proyecto devolvio la lista de "
                    "transforms OCIO; el clip de COMPARE queda con su colorspace."
                )
            return True
        pendientes = []
        estado, actual = aplicar_nombre_a_clip(clip, nombre_real)
        if via_respaldo and estado == "corregido":
            pendientes.append(_pendiente(clip, nombre_real))
        debug_print(
            "[compare] {0} [{1}]: {2} -> {3} ({4}{5})".format(
                _nombre_clip_seguro(clip),
                track_name_regla,
                actual,
                nombre_real,
                estado,
                ", lista de respaldo de {0}".format(respaldo.origen) if via_respaldo else "",
            )
        )
        versiones_corregidas = []
        bin_item = _bin_item_seguro(clip)
        if bin_item is not None:
            corregir_versiones_del_bin_item(
                bin_item,
                nombre_real,
                {_clip_key(clip)},
                track_name_regla,
                versiones_corregidas,
                pendientes if via_respaldo else None,
                clip_visible=clip,
                wanted_token=cm_config.get(token or ""),
                respaldo=respaldo,
                track_token=token,
            )
        for nombre, _track, antes, despues in versiones_corregidas:
            debug_print("[compare]  version {0}: {1} -> {2}".format(nombre, antes, despues))
        programar_verificacion(pendientes)
    except Exception as e:
        print("Compare Versions: no se pudo aplicar el color management: {0}".format(e))
        debug_print("[compare][ERROR] {0}".format(traceback.format_exc()))
    return True


def main():
    """
    Punto de entrada que llama LGA_NKS_Edit_Panel.py via exec_module() +
    module.main(). Ver el CONTRATO DE EJECUCION en el header del modulo.

    Delega el camino managed en run_if_color_managed() -la misma funcion que
    dispara el Flow Pull al terminar- y decide el fallback: si el proyecto no
    esta color managed, corre el barrido viejo. Sin `undo_label` porque el panel
    ya envuelve la llamada en su propio `project.beginUndo("Fix Colorspaces")`.
    """
    try:
        if not run_if_color_managed():
            debug_print("[main] proyecto no managed, camino viejo")
            corregir_clips_con_colorspace_rec709()
        try:
            pasar_mxf_a_video_range()
        except Exception as e:
            print("Fix Colorspaces: no se pudieron pasar los MXF a Video Range: {0}".format(e))
            debug_print("[mxf][ERROR] {0}".format(traceback.format_exc()))
    finally:
        volcar_log()


# Ejecucion desde el panel: LGA_NKS_Edit_Panel.py carga este script con
# exec_module() y llama a main() si existe (ver CONTRATO DE EJECUCION mas
# arriba). NO descomentar la siguiente linea: dejarla activa hace que el
# trabajo corra DOS VECES (una por el exec_module, otra por esta llamada).
# main()
