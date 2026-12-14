#!/usr/bin/env python3
"""
____________________________________________________________________

  LGA_EXR_Convert v1.02 | Lega

  Portable EXR conversion tool for DWAA-oriented workflows.

  v1.02: Un EXR convertido a DWAA/DWAB queda con el nivel anotado en el
         atributo dwaCompressionLevel. exrmetrics comprime con ese nivel
         pero no lo escribe, y NKS mostraba "DWAA" sin el 45.
  v1.01: Cada EXR convertido queda con el atributo de texto
         compressionName (lo escribe Nuke al renderizar) diciendo su
         compresion real. Antes se copiaba el del original y NKS seguia
         mostrando "PIZ Wavelet" en un EXR ya pasado a DWAA.
____________________________________________________________________
"""

from __future__ import annotations

import argparse
import atexit
import concurrent.futures
import json
import logging
import os
import queue
import subprocess
import sys
import time
import dataclasses
import re
from dataclasses import dataclass
from logging.handlers import QueueHandler, QueueListener
from pathlib import Path
from typing import Any


BASE_DIR = Path(__file__).resolve().parent
SHARED_DIR = BASE_DIR
OPENEXR_DIR = SHARED_DIR / "OpenEXR_Win"
OIIO_DIR = SHARED_DIR / "OIIO_Win"
OCIO_AP0_AP1_CONFIG = SHARED_DIR / "OCIO" / "aces_ap0_ap1.ocio"
EXRMETRICS = OPENEXR_DIR / "exrmetrics.exe"
OIIOTOOL = OIIO_DIR / "oiiotool.exe"

# ── Logging (Sistema A — append por invocación, un separador por run) ─────────
DEBUG = True
DEBUG_LOG = True

_script_start_time: float | None = None
_debug_log_listener: QueueListener | None = None
_exr_logger: logging.Logger | None = None


class _RelativeTimeFormatter(logging.Formatter):
    def format(self, record: logging.LogRecord) -> str:
        global _script_start_time
        if _script_start_time is None:
            _script_start_time = record.created
        record.relative_time = f"{record.created - _script_start_time:.3f}s"
        return super().format(record)


def _setup_logging() -> None:
    global _debug_log_listener, _exr_logger, _script_start_time
    _script_start_time = time.time()
    log_path = BASE_DIR.parent / "logs" / "debugPy_EXRConvert.log"
    log_path.parent.mkdir(parents=True, exist_ok=True)

    with open(log_path, "a", encoding="utf-8") as f:
        f.write(f"\n--- EXRConvert run: {time.strftime('%Y-%m-%d %H:%M:%S')} ---\n")

    _exr_logger = logging.getLogger("exrconvert_logger")
    _exr_logger.setLevel(logging.DEBUG)
    _exr_logger.propagate = False
    _exr_logger.handlers.clear()

    file_handler = logging.FileHandler(log_path, encoding="utf-8")
    file_handler.setLevel(logging.DEBUG)
    file_handler.setFormatter(_RelativeTimeFormatter("[%(relative_time)s] %(message)s"))

    log_queue: queue.Queue = queue.Queue()
    _exr_logger.addHandler(QueueHandler(log_queue))
    _debug_log_listener = QueueListener(log_queue, file_handler, respect_handler_level=True)
    _debug_log_listener.daemon = True
    _debug_log_listener.start()


def _cleanup_logging() -> None:
    global _debug_log_listener
    if _debug_log_listener:
        try:
            _debug_log_listener.stop()
        except Exception:
            pass


def debug_print(*message: object, level: str = "info") -> None:
    if not (DEBUG and DEBUG_LOG and _exr_logger):
        return
    msg = " ".join(str(a) for a in message)
    {"debug": _exr_logger.debug, "warning": _exr_logger.warning, "error": _exr_logger.error}.get(level, _exr_logger.info)(msg)


_setup_logging()
atexit.register(_cleanup_logging)
# ── fin logging ───────────────────────────────────────────────────────────────


@dataclass(frozen=True)
class ConvertOptions:
    compression: str = "dwaa"
    dwa_level: int = 60
    resize: str | None = None
    resize_filter: str | None = None
    ocio_config: str | None = None
    ocio_src: str | None = None
    ocio_dst: str | None = None
    pixel_aspect_ratio: float | None = None
    channels: str = "all"
    workers: int = 6
    exrmetrics_threads: int = 6
    engine: str = "auto"
    overwrite: bool = False
    dry_run: bool = False
    hdr_resize: bool = False  # ✅✅ Opción A — cambiar a True para activar rangecompress + highlightcomp=1 + rangeexpand (probado OK con AP0)
    ocio_round_trip: bool = True  # ✅✅ Opción B — AP0→ACEScg→resize:highlightcomp=1→AP0 sin rangecompress (en prueba)


@dataclass(frozen=True)
class FrameTask:
    src: Path
    dst: Path


# ── Timeout adaptativo por frame ──────────────────────────────────────────────
# Un oiiotool/exrmetrics colgado en un frame bloquearia toda la cola para siempre.
# Para evitarlo se mide el tiempo tipico de los primeros frames OK y se fija un
# timeout = max(piso, tipico * multiplicador). Si un frame supera ese timeout se
# mata el proceso, se reintenta, y si agota los reintentos se marca como error.
FRAME_TIMEOUT_WARMUP_SAMPLE = 5      # frames OK (1er intento) para fijar el baseline
FRAME_TIMEOUT_MULTIPLIER = 20.0     # timeout = tiempo_tipico * multiplicador
FRAME_TIMEOUT_MIN = 15.0            # piso del timeout adaptativo (segundos)
FRAME_TIMEOUT_WARMUP = 120.0        # timeout usado hasta tener baseline (segundos)
FRAME_MAX_RETRIES = 3               # reintentos adicionales tras timeout/fallo


def tool_env(tool_dir: Path) -> dict[str, str]:
    env = os.environ.copy()
    env["PATH"] = str(tool_dir) + os.pathsep + env.get("PATH", "")
    return env


def run_command(args: list[str], env: dict[str, str], timeout: int | None = None) -> subprocess.CompletedProcess[str]:
    return subprocess.run(
        args,
        stdout=subprocess.PIPE,
        stderr=subprocess.PIPE,
        text=True,
        check=False,
        timeout=timeout,
        env=env,
    )


def parse_resize(value: Any) -> tuple[str | None, str | None]:
    if value is None:
        return None, None
    if isinstance(value, str):
        return value, None
    if isinstance(value, dict):
        width = value.get("width")
        height = value.get("height")
        if width and height:
            return f"{int(width)}x{int(height)}", value.get("filter")
        geometry = value.get("geometry")
        if geometry:
            return str(geometry), value.get("filter")
    raise ValueError("resize must be null, a geometry string, or an object with width/height")


def resolve_relative_path(value: str | None, base: Path) -> str | None:
    if not value:
        return None
    path = Path(value)
    if path.is_absolute():
        return str(path)
    return str(base / path)


def resolve_task_path(value: str, base: Path) -> Path:
    path = Path(value)
    if path.is_absolute():
        return path
    return base / path


def load_manifest(path: Path, cli: argparse.Namespace) -> tuple[list[FrameTask], ConvertOptions]:
    data = json.loads(path.read_text(encoding="utf-8-sig"))
    manifest_dir = path.resolve().parent
    resize, resize_filter = parse_resize(data.get("resize"))
    ocio = data.get("ocio") or {}

    tasks = []
    for item in data.get("tasks", []):
        src = item.get("src")
        dst = item.get("dst")
        if not src or not dst:
            raise ValueError("Each manifest task must contain src and dst")
        tasks.append(FrameTask(resolve_task_path(src, manifest_dir), resolve_task_path(dst, manifest_dir)))

    if not tasks:
        raise ValueError("Manifest has no tasks")

    options = ConvertOptions(
        compression=cli.compression or data.get("compression", "dwaa"),
        dwa_level=cli.dwa_level if cli.dwa_level is not None else int(data.get("dwa_level", 60)),
        resize=cli.resize or resize,
        resize_filter=cli.resize_filter or resize_filter,
        ocio_config=resolve_relative_path(cli.ocio_config or ocio.get("config"), SHARED_DIR),
        ocio_src=cli.ocio_src or ocio.get("src_colorspace"),
        ocio_dst=cli.ocio_dst or ocio.get("dst_colorspace"),
        pixel_aspect_ratio=(
            cli.pixel_aspect_ratio
            if cli.pixel_aspect_ratio is not None
            else data.get("pixel_aspect_ratio")
        ),
        channels=cli.channels or data.get("channels", "all"),
        workers=cli.workers or int(data.get("workers", 6)),
        exrmetrics_threads=cli.exrmetrics_threads or int(data.get("exrmetrics_threads", 6)),
        engine=cli.engine or data.get("engine", "auto"),
        overwrite=bool(cli.overwrite or data.get("overwrite", False)),
        dry_run=bool(cli.dry_run or data.get("dry_run", False)),
        hdr_resize=bool(cli.hdr_resize or data.get("hdr_resize", False)),
        ocio_round_trip=bool(cli.ocio_round_trip or data.get("ocio_round_trip", False)),
    )
    return tasks, options


def tasks_from_cli(cli: argparse.Namespace) -> tuple[list[FrameTask], ConvertOptions]:
    if not cli.input or not cli.output:
        raise ValueError("Use --manifest, or provide --input and --output")

    resize, resize_filter = parse_resize(cli.resize)
    tasks = [FrameTask(Path(cli.input), Path(cli.output))]
    options = ConvertOptions(
        compression=cli.compression or "dwaa",
        dwa_level=cli.dwa_level if cli.dwa_level is not None else 60,
        resize=resize,
        resize_filter=cli.resize_filter or resize_filter,
        ocio_config=resolve_relative_path(cli.ocio_config, SHARED_DIR),
        ocio_src=cli.ocio_src,
        ocio_dst=cli.ocio_dst,
        pixel_aspect_ratio=cli.pixel_aspect_ratio,
        channels=cli.channels or "all",
        workers=cli.workers or 6,
        exrmetrics_threads=cli.exrmetrics_threads or 6,
        engine=cli.engine or "auto",
        overwrite=cli.overwrite,
        dry_run=cli.dry_run,
        hdr_resize=bool(cli.hdr_resize),
        ocio_round_trip=bool(cli.ocio_round_trip),
    )
    return tasks, options


def select_engine(options: ConvertOptions) -> str:
    if options.engine != "auto":
        return options.engine
    if options.resize or options.ocio_config or options.ocio_src or options.ocio_dst or options.pixel_aspect_ratio or options.channels != "all":
        return "oiiotool"
    if options.compression.lower() == "dwaa":
        return "exrmetrics"
    return "oiiotool"


def validate_tools(engine: str, options: ConvertOptions) -> None:
    if options.channels not in {"all", "rgb"}:
        raise ValueError("channels must be 'all' or 'rgb'")
    if engine == "exrmetrics" and (
        options.resize
        or options.ocio_config
        or options.ocio_src
        or options.ocio_dst
        or options.pixel_aspect_ratio
        or options.channels != "all"
    ):
        raise ValueError("exrmetrics only supports pure recompress with channels='all'")
    if engine == "exrmetrics" and not EXRMETRICS.exists():
        raise FileNotFoundError(f"Missing exrmetrics: {EXRMETRICS}")
    if engine == "oiiotool" and not OIIOTOOL.exists():
        raise FileNotFoundError(f"Missing oiiotool: {OIIOTOOL}")


def build_exrmetrics_command(task: FrameTask, options: ConvertOptions) -> tuple[list[str], dict[str, str]]:
    args = [
        str(EXRMETRICS),
        "--convert",
        "-m",
        "-t",
        str(options.exrmetrics_threads),
        "-z",
        options.compression,
        "-l",
        str(options.dwa_level),
        str(task.src),
        "-o",
        str(task.dst),
    ]
    return args, tool_env(EXRMETRICS.parent)


def build_oiiotool_command(task: FrameTask, options: ConvertOptions) -> tuple[list[str], dict[str, str]]:
    compression = options.compression
    if compression.lower() in {"dwaa", "dwab"}:
        compression = f"{compression}:quality={options.dwa_level}"

    args = [str(OIIOTOOL)]
    if options.ocio_round_trip and options.resize:
        args.extend(["--colorconfig", str(OCIO_AP0_AP1_CONFIG)])
    elif options.ocio_config:
        args.extend(["--colorconfig", options.ocio_config])

    args.append(str(task.src))

    if options.channels == "rgb":
        args.extend(["--ch", "R,G,B"])

    if options.resize:
        if options.ocio_round_trip:
            args.extend(["--colorconvert", "ACES - ACES2065-1", "ACES - ACEScg"])
        if options.hdr_resize:
            args.append("--rangecompress")
        resize = options.resize
        filter_part = f":filter={options.resize_filter}" if options.resize_filter else ":filter=lanczos3"
        if options.hdr_resize or options.ocio_round_trip:
            resize = f"{resize}{filter_part}:highlightcomp=1"
        elif options.resize_filter:
            resize = f"{resize}:filter={options.resize_filter}"
        args.extend(["--resize", resize])
        if options.hdr_resize:
            args.append("--rangeexpand")
        if options.ocio_round_trip:
            args.extend(["--colorconvert", "ACES - ACEScg", "ACES - ACES2065-1"])

    if options.ocio_src and options.ocio_dst:
        args.extend(["--colorconvert", options.ocio_src, options.ocio_dst])
    elif options.ocio_src or options.ocio_dst:
        raise ValueError("OCIO conversion requires both ocio src and ocio dst colorspaces")

    if options.pixel_aspect_ratio is not None:
        args.extend(["--attrib:type=float", "PixelAspectRatio", str(options.pixel_aspect_ratio)])

    args.extend(["--compression", compression, "--nosoftwareattrib", "-o", str(task.dst)])
    return args, tool_env(OIIOTOOL.parent)


_compression_name_module: Any = None


def _fix_compression_name(dst: Path, options: ConvertOptions) -> None:
    """Deja el texto `compressionName` del EXR recien escrito diciendo su compresion real,
    y el nivel DWA anotado en `dwaCompressionLevel` (exrmetrics no lo escribe, y sin
    el NKS muestra "DWAA" a secas en vez de "DWAA 45").

    Nuke escribe ese atributo de texto al renderizar y la recompresion lo copia tal
    cual: un comp pasado de PIZ a DWAA seguia diciendo "PIZ Wavelet" en NKS. Solo se
    reescribe el header (ver LGA_EXR_CompressionName.py). Nunca hace fallar el frame:
    el EXR ya esta bien convertido; si el arreglo no se puede hacer queda el aviso en
    el log.
    """
    global _compression_name_module
    try:
        if _compression_name_module is None:
            # Carga por ruta: este script corre aislado (-I) y su carpeta no esta en sys.path.
            import importlib.util

            spec = importlib.util.spec_from_file_location(
                "LGA_EXR_CompressionName", str(BASE_DIR / "LGA_EXR_CompressionName.py")
            )
            module = importlib.util.module_from_spec(spec)
            spec.loader.exec_module(module)
            _compression_name_module = module
        dwa_level = options.dwa_level if options.compression.lower() in {"dwaa", "dwab"} else None
        _compression_name_module.fix_file(dst, retries=10, dwa_level=dwa_level)
    except Exception as exc:
        debug_print(f"[compressionName] {dst.name}: no se pudo corregir ({exc})", level="warning")


def convert_one(
    task: FrameTask,
    options: ConvertOptions,
    engine: str,
    timeout: float | None = None,
    max_retries: int = 0,
) -> dict[str, Any]:
    started = time.perf_counter()
    if not task.src.exists():
        return frame_result(task, engine, [], 0, started, "source does not exist")
    if task.dst.exists() and not options.overwrite and not options.dry_run:
        return frame_result(task, engine, [], 0, started, "output exists; use overwrite")

    args, env = (
        build_exrmetrics_command(task, options)
        if engine == "exrmetrics"
        else build_oiiotool_command(task, options)
    )

    if options.dry_run:
        return frame_result(task, engine, args, 0, started, None, dry_run=True)

    task.dst.parent.mkdir(parents=True, exist_ok=True)

    total_attempts = max(1, int(max_retries) + 1)
    timeout_int = int(timeout) if timeout and timeout > 0 else None
    last_proc: subprocess.CompletedProcess[str] | None = None
    last_error: str | None = None
    timed_out = False
    attempt = 0

    while attempt < total_attempts:
        attempt += 1
        try:
            # subprocess.run mata el hijo automaticamente al vencer el timeout.
            proc = run_command(args, env=env, timeout=timeout_int)
        except subprocess.TimeoutExpired:
            timed_out = True
            last_proc = None
            last_error = f"timeout tras {timeout_int}s"
            debug_print(
                f"[timeout] {task.src.name}: proceso {engine} matado tras "
                f"{timeout_int}s (intento {attempt}/{total_attempts})",
                level="warning",
            )
            continue

        timed_out = False
        last_proc = proc
        error = (
            None
            if proc.returncode == 0 and task.dst.exists()
            else (proc.stderr or proc.stdout or "conversion failed")
        )
        if error is None:
            _fix_compression_name(task.dst, options)
            return frame_result(
                task, engine, args, proc.returncode, started, None,
                stdout=proc.stdout, stderr=proc.stderr, attempts=attempt,
            )
        last_error = error
        if attempt < total_attempts:
            debug_print(
                f"[retry] {task.src.name}: intento {attempt}/{total_attempts} "
                f"fallo ({str(error).strip()[:120]}), reintentando",
                level="warning",
            )

    if timed_out:
        final_error = (
            f"Frame colgado: '{task.src.name}' supero el timeout de "
            f"{timeout_int}s en los {total_attempts} intentos."
        )
    else:
        final_error = (
            f"Frame con error: '{task.src.name}' fallo en los "
            f"{total_attempts} intentos. {(last_error or 'conversion failed').strip()[:200]}"
        )
    return frame_result(
        task, engine, args,
        last_proc.returncode if last_proc else -1,
        started, final_error,
        stdout=last_proc.stdout if last_proc else "",
        stderr=last_proc.stderr if last_proc else "",
        attempts=attempt, timed_out=timed_out,
    )


def frame_result(
    task: FrameTask,
    engine: str,
    command: list[str],
    returncode: int,
    started: float,
    error: str | None,
    stdout: str = "",
    stderr: str = "",
    dry_run: bool = False,
    attempts: int = 1,
    timed_out: bool = False,
) -> dict[str, Any]:
    elapsed = time.perf_counter() - started
    return {
        "src": str(task.src),
        "dst": str(task.dst),
        "engine": engine,
        "returncode": returncode,
        "ok": error is None,
        "error": error,
        "elapsed_seconds": elapsed,
        "output_exists": task.dst.exists(),
        "output_bytes": task.dst.stat().st_size if task.dst.exists() else 0,
        "command": command,
        "stdout_tail": stdout[-2000:],
        "stderr_tail": stderr[-2000:],
        "dry_run": dry_run,
        "attempts": attempts,
        "timed_out": timed_out,
    }


_AP0_RX = 0.7347
_AP0_RY = 0.2653
_AP0_TOLERANCE = 0.01


def _detect_ap0(frame_path: Path) -> bool:
    """Detecta si un frame EXR está en AP0 (ACES2065-1) leyendo sus chromaticities."""
    try:
        result = run_command(
            [str(OIIOTOOL), "--info", "-v", str(frame_path)],
            env=tool_env(OIIO_DIR),
            timeout=10,
        )
        output = result.stdout + result.stderr
        if "acesImageContainerFlag" in output:
            debug_print("AP0 detectado via acesImageContainerFlag:", frame_path.name)
            return True
        m = re.search(r"chromaticities[:\s]+([\d. eE+-]+)", output)
        if m:
            vals = [float(v) for v in m.group(1).split()]
            if len(vals) >= 2:
                is_ap0 = abs(vals[0] - _AP0_RX) < _AP0_TOLERANCE and abs(vals[1] - _AP0_RY) < _AP0_TOLERANCE
                debug_print(f"chromaticities Rx={vals[0]:.4f} Ry={vals[1]:.4f} → {'AP0' if is_ap0 else 'no AP0'} ({frame_path.name})")
                return is_ap0
        debug_print("no se encontraron chromaticities en:", frame_path.name)
    except Exception as e:
        debug_print("_detect_ap0 error:", e, level="warning")
    return False


def run_tasks(tasks: list[FrameTask], options: ConvertOptions) -> dict[str, Any]:
    debug_print("=== run_tasks:", len(tasks), "frames | resize:", options.resize or "none", "| compression:", options.compression)

    # Siempre que haya resize, activar hdr_resize automáticamente.
    # La detección por color space (AP0 via chromaticities) no es confiable:
    # Nuke escribe chromaticities AP0 en todos los EXR independientemente del espacio real.
    # rangecompress + highlightcomp es seguro en cualquier material lineal HDR.
    if options.resize and not options.hdr_resize and not options.ocio_round_trip:
        options = dataclasses.replace(options, hdr_resize=True)
        debug_print("AUTO hdr_resize=ON: resize activo (aplica siempre)")
    elif options.hdr_resize and options.resize:
        debug_print("hdr_resize=ON (manual)")
    elif options.ocio_round_trip and options.resize:
        debug_print("ocio_round_trip=ON (manual)")

    engine = select_engine(options)
    validate_tools(engine, options)
    debug_print("engine:", engine, "| workers:", options.workers)
    started = time.perf_counter()

    results: list[dict[str, Any]] = []
    in_flight: dict[concurrent.futures.Future, FrameTask] = {}
    total_frames = len(tasks)
    next_idx = 0
    max_workers = max(1, int(options.workers))

    # Estado del timeout adaptativo: hasta tener baseline se usa FRAME_TIMEOUT_WARMUP.
    warmup_samples: list[float] = []
    adaptive_timeout: float | None = None
    debug_print(
        f"timeout adaptativo: warmup={FRAME_TIMEOUT_WARMUP:.0f}s hasta medir "
        f"{FRAME_TIMEOUT_WARMUP_SAMPLE} frames OK, luego "
        f"max({FRAME_TIMEOUT_MIN:.0f}s, tipico x{FRAME_TIMEOUT_MULTIPLIER:.0f}) "
        f"| reintentos por frame={FRAME_MAX_RETRIES}"
    )

    with concurrent.futures.ThreadPoolExecutor(max_workers=max_workers) as executor:
        while len(results) < total_frames:
            while next_idx < total_frames and len(in_flight) < max_workers:
                task = tasks[next_idx]
                next_idx += 1
                frame_timeout = (
                    adaptive_timeout if adaptive_timeout is not None else FRAME_TIMEOUT_WARMUP
                )
                future = executor.submit(
                    convert_one, task, options, engine, frame_timeout, FRAME_MAX_RETRIES
                )
                in_flight[future] = task

            done, _pending = concurrent.futures.wait(
                list(in_flight.keys()),
                return_when=concurrent.futures.FIRST_COMPLETED,
            )
            for future in done:
                task = in_flight.pop(future)
                try:
                    res = future.result()
                except Exception as exc:
                    res = frame_result(task, engine, [], -1, time.perf_counter(), str(exc))
                results.append(res)

                # Baseline del timeout adaptativo: solo frames OK al primer intento.
                if adaptive_timeout is None and res.get("ok") and int(res.get("attempts", 1)) == 1:
                    warmup_samples.append(float(res.get("elapsed_seconds") or 0.0))
                    if len(warmup_samples) >= FRAME_TIMEOUT_WARMUP_SAMPLE:
                        ordered = sorted(warmup_samples)
                        typical = ordered[len(ordered) // 2]
                        adaptive_timeout = max(FRAME_TIMEOUT_MIN, typical * FRAME_TIMEOUT_MULTIPLIER)
                        debug_print(
                            f"timeout adaptativo fijado: tipico={typical:.2f}s -> "
                            f"timeout={adaptive_timeout:.0f}s (muestra={len(warmup_samples)} frames)"
                        )

                if not res.get("ok"):
                    fname = Path(res.get("src", "")).name
                    if res.get("timed_out"):
                        debug_print(f"frame colgado definitivamente: {fname}", level="error")
                    else:
                        debug_print(f"frame con error definitivo: {fname}", level="error")

    results.sort(key=lambda item: item["src"].lower())
    elapsed = time.perf_counter() - started
    ok_count = sum(1 for item in results if item["ok"])
    debug_print(f"done: {ok_count}/{len(results)} OK en {elapsed:.1f}s ({len(results)/elapsed:.1f} fps)")
    failed_items = [item for item in results if not item.get("ok")]
    first_error = failed_items[0].get("error") if failed_items else None
    if first_error and len(failed_items) > 1:
        first_error = f"{first_error} (+{len(failed_items) - 1} frame(s) mas con error)"
    return {
        "ok": ok_count == len(results),
        "error": first_error,
        "engine": engine,
        "workers": options.workers,
        "frame_count": len(results),
        "ok_count": ok_count,
        "failed_count": len(results) - ok_count,
        "elapsed_seconds": elapsed,
        "fps": len(results) / elapsed if elapsed else 0,
        "options": {
            "compression": options.compression,
            "dwa_level": options.dwa_level,
            "resize": options.resize,
            "resize_filter": options.resize_filter,
            "hdr_resize": options.hdr_resize,
            "ocio_round_trip": options.ocio_round_trip,
            "ocio_config": options.ocio_config,
            "ocio_src": options.ocio_src,
            "ocio_dst": options.ocio_dst,
            "pixel_aspect_ratio": options.pixel_aspect_ratio,
            "channels": options.channels,
            "exrmetrics_threads": options.exrmetrics_threads,
            "overwrite": options.overwrite,
            "dry_run": options.dry_run,
        },
        "results": results,
    }


def parse_args(argv: list[str]) -> argparse.Namespace:
    parser = argparse.ArgumentParser(description="Convert EXR frames to DWAA/DWAB/other EXR compression.")
    parser.add_argument("--manifest", type=Path, help="JSON manifest with tasks and options.")
    parser.add_argument("--input", help="Single input EXR path when not using manifest.")
    parser.add_argument("--output", help="Single output EXR path when not using manifest.")
    parser.add_argument("--compression", help="Output compression. Default: dwaa.")
    parser.add_argument("--dwa-level", type=int, help="DWA quality level. Default: 60.")
    parser.add_argument("--resize", help="Resize geometry, for example 3840x2160 or 50%%.")
    parser.add_argument("--resize-filter", help="OIIO resize filter, for example lanczos3.")
    parser.add_argument("--ocio-config", help="OCIO config.ocio path.")
    parser.add_argument("--ocio-src", help="Source colorspace for --colorconvert.")
    parser.add_argument("--ocio-dst", help="Destination colorspace for --colorconvert.")
    parser.add_argument("--pixel-aspect-ratio", type=float, help="Set output EXR PixelAspectRatio metadata.")
    parser.add_argument("--channels", choices=["all", "rgb"], help="Output channel policy. Default: all.")
    parser.add_argument("--workers", type=int, help="Parallel frame workers. Default: 6.")
    parser.add_argument("--exrmetrics-threads", type=int, help="Threads per exrmetrics process. Default: 6.")
    parser.add_argument("--engine", choices=["auto", "exrmetrics", "oiiotool"], help="Conversion backend.")
    parser.add_argument("--overwrite", action="store_true", help="Overwrite existing outputs.")
    parser.add_argument("--dry-run", action="store_true", help="Print planned work without converting.")
    parser.add_argument("--hdr-resize", action="store_true", help="HDR-safe resize: rangecompress → resize:highlightcomp=1 → rangeexpand. Evita ringing negativo en AP0/HDR.")
    parser.add_argument("--ocio-round-trip", action="store_true", help="OCIO round-trip resize: AP0→ACEScg→resize:highlightcomp=1→AP0. Alternativa a hdr-resize sin rangecompress.")
    parser.add_argument("--log-json", type=Path, help="Optional path for full JSON report.")
    return parser.parse_args(argv)


def main(argv: list[str] | None = None) -> int:
    args = parse_args(argv or sys.argv[1:])
    try:
        tasks, options = load_manifest(args.manifest, args) if args.manifest else tasks_from_cli(args)
        report = run_tasks(tasks, options)
        payload = json.dumps(report, indent=2)
        print(payload)
        if args.log_json:
            args.log_json.parent.mkdir(parents=True, exist_ok=True)
            args.log_json.write_text(payload + "\n", encoding="utf-8")
        return 0 if report["ok"] else 2
    except Exception as exc:
        print(json.dumps({"ok": False, "error": str(exc)}, indent=2), file=sys.stderr)
        return 1


if __name__ == "__main__":
    raise SystemExit(main())
