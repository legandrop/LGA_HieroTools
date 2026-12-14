#!/usr/bin/env python3
"""
____________________________________________________________________

  LGA_EXR_CompressionName v1.00 | Lega

  Corrige el atributo de texto `compressionName` de un EXR para que diga
  la compresion que el archivo tiene de verdad.

  Por que existe: Nuke, al renderizar, escribe en el header un atributo
  de TEXTO `compressionName` ("PIZ Wavelet (32 scanlines)"), aparte del
  atributo real `compression`. Recomprimir el EXR cambia `compression`
  pero copia ese texto tal cual, y NKS muestra el texto (burn-in,
  metadata media.exr.compressionName): un EXR ya convertido a DWAA sigue
  diciendo PIZ. Los plates de camara no traen ese atributo, por eso con
  ellos no pasa.

  Como lo hace: reescribe SOLO el header. Los pixeles comprimidos se
  copian byte a byte (no se decodifica ni se recomprime nada, asi que no
  hay perdida), y la tabla de offsets se corre lo que cambio el largo
  del header. Escribe a un temporal al lado y recien al final reemplaza
  el archivo, de forma atomica.

  Solo libreria estandar: lo carga LGA_EXR_Convert.py, que corre con el
  Python del pack en modo aislado.

  Uso suelto (repara una carpeta ya convertida):
      python.exe -I LGA_EXR_CompressionName.py <carpeta> [<carpeta> ...]

  v1.00: Version inicial.
____________________________________________________________________
"""

from __future__ import annotations

import os
import struct
import sys
import time
from pathlib import Path

EXR_MAGIC = 20000630
_FLAG_MULTIPART = 0x1000
ATTR_NAME = b"compressionName"
_TMP_SUFFIX = ".lga_hdr_tmp"

# Valor del atributo `compression` (un byte) -> texto que escribe Nuke para esa compresion.
NUKE_COMPRESSION_NAMES = {
    0: "none",
    1: "RLE",
    2: "Zip (1 scanline)",
    3: "Zip (16 scanlines)",
    4: "PIZ Wavelet (32 scanlines)",
    5: "PXR24 (lossy)",
    6: "B44",
    7: "B44A",
    8: "DWAA",
    9: "DWAB",
}


class ExrHeaderError(Exception):
    """El archivo no se pudo interpretar: no se lo toca."""


def _read_cstring(buf: bytes, pos: int) -> tuple[bytes, int]:
    end = buf.index(b"\x00", pos)
    return buf[pos:end], end + 1


def _parse_header(buf: bytes) -> tuple[int, dict]:
    """Devuelve (fin_del_header, atributos). atributos: nombre -> (tipo, inicio, fin) del valor.

    `inicio` apunta al int32 del tamano, `fin` al byte siguiente al valor.
    """
    if len(buf) < 8:
        raise ExrHeaderError("archivo demasiado corto")
    magic, version = struct.unpack_from("<iI", buf, 0)
    if magic != EXR_MAGIC:
        raise ExrHeaderError("no es un EXR")
    if version & _FLAG_MULTIPART:
        raise ExrHeaderError("EXR multiparte: no soportado")
    pos = 8
    attrs = {}
    while True:
        if pos >= len(buf):
            raise ExrHeaderError("header mas largo que lo leido")
        if buf[pos] == 0:
            return pos + 1, attrs
        name, pos = _read_cstring(buf, pos)
        type_name, pos = _read_cstring(buf, pos)
        size_pos = pos
        (size,) = struct.unpack_from("<i", buf, pos)
        pos += 4 + size
        if size < 0 or pos > len(buf):
            raise ExrHeaderError("atributo fuera de rango: %r" % name)
        attrs[name] = (type_name, size_pos, pos)


def _read_head(path: Path, limit: int = 1 << 20) -> bytes:
    """Lee el arranque del archivo. Un header de EXR entra muy holgado en 1 MB."""
    with open(path, "rb") as fh:
        return fh.read(limit)


def inspect(path) -> tuple[str | None, str | None]:
    """(texto de compressionName o None si no lo tiene, texto correcto segun `compression`)."""
    buf = _read_head(Path(path))
    _end, attrs = _parse_header(buf)
    if b"compression" not in attrs:
        raise ExrHeaderError("sin atributo compression")
    _t, size_pos, _e = attrs[b"compression"]
    expected = NUKE_COMPRESSION_NAMES.get(buf[size_pos + 4])
    current = None
    if ATTR_NAME in attrs:
        type_name, size_pos, value_end = attrs[ATTR_NAME]
        if type_name == b"string":
            current = buf[size_pos + 4:value_end].decode("latin-1")
    return current, expected


def fix_file(path, retries: int = 0, retry_wait: float = 0.5) -> str:
    """Deja `compressionName` diciendo la compresion real.

    Devuelve "fixed", "ok" (ya estaba bien) o "absent" (el EXR no trae el atributo:
    no se agrega, NKS lo deduce solo). Levanta ExrHeaderError si no se puede
    interpretar, y OSError si no se puede reemplazar (archivo tomado): en los dos
    casos el archivo original queda intacto.
    """
    path = Path(path)
    buf = _read_head(path)
    header_end, attrs = _parse_header(buf)
    if ATTR_NAME not in attrs:
        return "absent"
    type_name, size_pos, value_end = attrs[ATTR_NAME]
    if type_name != b"string":
        return "absent"
    if b"compression" not in attrs:
        raise ExrHeaderError("sin atributo compression")
    expected = NUKE_COMPRESSION_NAMES.get(buf[attrs[b"compression"][1] + 4])
    if expected is None:
        raise ExrHeaderError("compresion desconocida")
    current = buf[size_pos + 4:value_end]
    new_value = expected.encode("latin-1")
    if current == new_value:
        return "ok"

    file_size = path.stat().st_size
    delta = len(new_value) - len(current)
    new_header = buf[:size_pos] + struct.pack("<i", len(new_value)) + new_value + buf[value_end:header_end]

    tmp = path.with_name(path.name + _TMP_SUFFIX)
    try:
        with open(path, "rb") as src, open(tmp, "wb") as dst:
            # Tabla de offsets: empieza donde termina el header y termina donde
            # arranca el primer chunk, que es el offset mas chico de la tabla.
            src.seek(header_end)
            offsets = []
            first_chunk = None
            pos = header_end
            while first_chunk is None or pos < first_chunk:
                raw = src.read(8)
                if len(raw) != 8:
                    raise ExrHeaderError("tabla de offsets cortada")
                (offset,) = struct.unpack("<Q", raw)
                if offset <= header_end or offset >= file_size:
                    raise ExrHeaderError("offset invalido (archivo incompleto?)")
                offsets.append(offset)
                first_chunk = offset if first_chunk is None else min(first_chunk, offset)
                pos += 8
            if pos != first_chunk:
                raise ExrHeaderError("la tabla de offsets no termina en el primer chunk")

            dst.write(new_header)
            dst.write(struct.pack("<%dQ" % len(offsets), *[o + delta for o in offsets]))
            # El resto (los pixeles comprimidos) va byte a byte.
            while True:
                block = src.read(8 << 20)
                if not block:
                    break
                dst.write(block)
            dst.flush()
            os.fsync(dst.fileno())
        if tmp.stat().st_size != file_size + delta:
            raise ExrHeaderError("el temporal no tiene el tamano esperado")
        check_current, check_expected = inspect(tmp)
        if check_current != expected or check_expected != expected:
            raise ExrHeaderError("el temporal no quedo con el atributo esperado")

        attempt = 0
        while True:
            try:
                os.replace(str(tmp), str(path))  # atomico: o el viejo o el nuevo
                break
            except PermissionError:
                attempt += 1
                if attempt > retries:
                    raise
                time.sleep(retry_wait)
    finally:
        try:
            if tmp.exists():
                tmp.unlink()
        except OSError:
            pass
    return "fixed"


def fix_folder(folder, retries: int = 20) -> dict:
    """Corrige todos los *.exr de una carpeta. Devuelve conteos y los fallos con su motivo."""
    result = {"fixed": 0, "ok": 0, "absent": 0, "failed": []}
    for path in sorted(Path(folder).glob("*.exr")):
        try:
            result[fix_file(path, retries=retries)] += 1
        except (ExrHeaderError, OSError) as exc:
            result["failed"].append((path.name, str(exc)))
    return result


def main(argv=None) -> int:
    folders = list(sys.argv[1:] if argv is None else argv)
    if not folders:
        print("uso: LGA_EXR_CompressionName.py <carpeta> [<carpeta> ...]")
        return 2
    exit_code = 0
    for folder in folders:
        result = fix_folder(folder)
        print("%s | corregidos=%d ya_bien=%d sin_atributo=%d fallaron=%d" % (
            folder, result["fixed"], result["ok"], result["absent"], len(result["failed"])))
        for name, reason in result["failed"][:10]:
            print("  FALLO %s: %s" % (name, reason))
        if result["failed"]:
            exit_code = 1
    return exit_code


if __name__ == "__main__":
    raise SystemExit(main())
