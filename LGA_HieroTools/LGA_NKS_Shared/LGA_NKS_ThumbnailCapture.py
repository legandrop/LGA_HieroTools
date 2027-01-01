"""
____________________________________________________________________

  LGA_NKS_ThumbnailCapture v1.02 | Lega

  Captura imagenes del viewer sin incluir el track de burn-in y restaura
  exactamente el estado previo del timeline al terminar.

  v1.02: Lee apenas el viewer avisa que mostro el cuadro del playhead sin
         BurnIn, en vez de esperar siempre 0,5 s. Sin aviso, los mismos 0,5 s.
  v1.01: capture_viewer_snapshot(), una sola captura para Thumbnail, Slate Frame
         y Create Shot. Si el viewer reproduce, lo frena en el cuadro del
         playhead antes de leer y despues sigue: la imagen podia ser de otro
         plano. Mientras captura no se atienden clicks ni teclas.
  v1.00: Proteccion compartida para Thumbnail y Create Shot. Busca el
         VideoTrack llamado exactamente BurnIn y conserva su estado.
____________________________________________________________________
"""

import time
from contextlib import contextmanager

from LGA_NKS_Shared.LGA_NKS_StopPlayback import stop_viewer
from LGA_NKS_Shared.LGA_QtAdapter_HieroTools import QtCore


# Tope para que el viewer avise que dibujo el cuadro sin BurnIn. No avisa si no
# tiene nada que redibujar (sin track BurnIn, o ya apagado) o con el cache pausado.
SETTLE_TIMEOUT = 0.5
# Tope para que el viewer informe que volvio a reproducir.
RESUME_TIMEOUT = 0.5
# QEvent::MetaCall: por ahi Nuke rearma el viewer despues de prender o apagar un track.
_META_CALL = 43


class BurnInTrackError(RuntimeError):
    """Impide capturar si no se puede garantizar que el burn-in quede oculto."""


def _log(logger, message):
    if logger is not None:
        try:
            logger(message)
        except Exception:
            pass


def _set_track_state(track, enabled, process_events):
    """Aplica y verifica el estado; reintenta una vez tras refrescar eventos."""
    last_error = None
    for attempt in range(2):
        try:
            track.setEnabled(enabled)
        except Exception as exc:
            last_error = exc

        try:
            if bool(track.isEnabled()) == enabled:
                return
        except Exception as exc:
            last_error = exc

        if attempt == 0 and process_events is not None:
            try:
                process_events()
            except Exception as exc:
                last_error = exc

    detail = f": {last_error}" if last_error is not None else ""
    raise RuntimeError(f"el estado no cambio{detail}")


def _restore_tracks(changed_tracks, process_events, logger):
    errors = []
    for track, original_state, track_name in reversed(changed_tracks):
        try:
            _set_track_state(track, original_state, process_events)
            _log(logger, f"Track '{track_name}' restaurado a su estado original")
        except Exception as exc:
            errors.append(f"{track_name}: {exc}")

    if changed_tracks and process_events is not None:
        try:
            process_events()
        except Exception as exc:
            errors.append(f"refresh del viewer: {exc}")
    return errors


@contextmanager
def temporarily_disable_burnin_tracks(sequence, process_events=None, logger=None):
    """Deshabilita todos los tracks burn-in y restaura su estado al salir.

    La captura falla de forma explicita si encuentra un burn-in que no puede
    deshabilitar. Asi nunca se genera silenciosamente un thumbnail con overlay.
    """
    changed_tracks = []
    matched_count = 0

    try:
        tracks = list(sequence.videoTracks()) if sequence is not None else []
        track_names = []
        for track in tracks:
            track_name = track.name()
            track_names.append(str(track_name))
            if str(track_name) != "BurnIn":
                continue

            matched_count += 1
            original_state = bool(track.isEnabled())
            if not original_state:
                _log(logger, f"Track '{track_name}' ya estaba deshabilitado")
                continue

            changed_tracks.append((track, original_state, track_name))
            _set_track_state(track, False, process_events)
            _log(logger, f"Track '{track_name}' deshabilitado para el thumbnail")

        if matched_count == 0:
            names = ", ".join(track_names) if track_names else "ninguno"
            _log(logger, f"Track BurnIn no encontrado; tracks vistos: {names}")

        if changed_tracks and process_events is not None:
            process_events()
    except Exception as exc:
        restore_errors = _restore_tracks(changed_tracks, process_events, logger)
        detail = f": {'; '.join(restore_errors)}" if restore_errors else ""
        raise BurnInTrackError(
            f"No se pudo deshabilitar el track burn-in antes de capturar{detail}"
        ) from exc

    body_error = None
    try:
        yield matched_count
    except BaseException as exc:
        body_error = exc
        raise
    finally:
        restore_errors = _restore_tracks(changed_tracks, process_events, logger)
        if restore_errors:
            message = "No se pudo restaurar el track burn-in: " + "; ".join(
                restore_errors
            )
            error = BurnInTrackError(message)
            if body_error is not None:
                raise error from body_error
            raise error


def capture_viewer_image_without_burnin(
    sequence, capture_image, process_events=None, logger=None
):
    """Ejecuta la lectura del viewer mientras todos los burn-in estan apagados."""
    with temporarily_disable_burnin_tracks(
        sequence,
        process_events=process_events,
        logger=logger,
    ):
        return capture_image()


def pump_events():
    """Procesa eventos sin los del usuario: nadie aprieta otro boton en el medio."""
    QtCore.QCoreApplication.processEvents(QtCore.QEventLoop.ExcludeUserInputEvents)


def _hold_playhead(viewer, frame, logger):
    """Frena el viewer en `frame`, el cuadro del playhead."""
    stop_viewer(viewer, lambda text: _log(logger, text))
    # Los eventos de la espera pueden correrlo, y el clip ya se leyo antes.
    if viewer.time() != frame:
        viewer.setTime(frame)
    _log(logger, f"Reproduccion frenada en el cuadro {frame} para capturar")


def _resume(viewer, speed, logger):
    """
    Apagar un track reproduciendo solo la pausa: Nuke sigue solo. Aca igual.

    Espera a que el viewer informe que arranco (medido: ~30 ms). Un segundo click en
    cola entraria antes, lo veria quieto y capturaria sin frenarlo.
    """
    try:
        viewer.setPlaybackSpeed(speed)
        limit = time.perf_counter() + RESUME_TIMEOUT
        while not viewer.playbackSpeed() and time.perf_counter() < limit:
            pump_events()
            QtCore.QThread.msleep(1)
    except Exception as exc:
        _log(logger, f"No se pudo reanudar la reproduccion: {exc}")


class _ShownFrames:
    """Cuadros que el viewer aviso que mostro. La senal se suelta siempre al salir."""

    def __init__(self, viewer, logger):
        self._signal = getattr(viewer, "frameDisplayed", None)
        self._logger = logger
        self._frames = []

    def __enter__(self):
        if self._signal is not None:
            self._signal.connect(self._on_frame)
        return self

    def __exit__(self, *_exc):
        if self._signal is not None:
            try:
                self._signal.disconnect(self._on_frame)
            except Exception as exc:
                _log(self._logger, f"No se pudo soltar frameDisplayed: {exc}")

    def _on_frame(self, frame, *_args):
        self._frames.append(frame)

    def refresh(self):
        """Rearma el viewer, olvida lo que mostro antes de eso y procesa eventos."""
        QtCore.QCoreApplication.sendPostedEvents(None, _META_CALL)
        self._frames.clear()
        pump_events()

    def wait_for(self, frame):
        """True cuando el viewer mostro `frame`; False si no aviso en SETTLE_TIMEOUT."""
        limit = time.perf_counter() + SETTLE_TIMEOUT
        while frame not in self._frames:
            if time.perf_counter() >= limit:
                return False
            pump_events()
            QtCore.QThread.msleep(1)
        return True


def capture_viewer_snapshot(viewer, sequence, zoom_to_fill, logger=None):
    """
    Imagen del viewer en el cuadro del playhead, sin BurnIn y con zoom to fill.

    zoom_to_fill: el de cada tool; devuelve False si no pudo y se captura igual.
    """

    def capture_after_track_settles():
        if not zoom_to_fill():
            _log(logger, "No se pudo aplicar zoom to fill; se captura igualmente")
        pump_events()
        started = time.perf_counter()
        answered = shown.wait_for(frame)
        _log(logger, "Espera con el track BurnIn apagado: %.3f s%s" % (
            time.perf_counter() - started, "" if answered else ", sin aviso del viewer"))
        pump_events()
        return viewer.image()

    frame, speed = viewer.time(), viewer.playbackSpeed()
    try:
        if speed:
            _hold_playhead(viewer, frame, logger)
        with _ShownFrames(viewer, logger) as shown:
            return capture_viewer_image_without_burnin(
                sequence,
                capture_after_track_settles,
                process_events=shown.refresh,
                logger=logger,
            )
    finally:
        if speed:
            _resume(viewer, speed, logger)
