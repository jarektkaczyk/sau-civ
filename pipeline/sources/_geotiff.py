"""Whole-file GeoTIFF reader (standard library): tiled or striped, 8/16/32-bit integers, 32/64-bit floats,
no compression, LZW or Deflate, predictor 1 or 2. For the small rasters of the gridded sources (GHSL tiles,
other small rasters). Returns one band as a list of rows of floats (array('d'))."""

from __future__ import annotations

import struct
import zlib
from array import array

from ._raster import (
    TAG_COMPRESSION, TAG_HEIGHT, TAG_PIXEL_SCALE, TAG_PREDICTOR, TAG_TIEPOINT, TAG_TILE_COUNTS, TAG_TILE_H,
    TAG_TILE_OFFSETS, TAG_TILE_W, TAG_WIDTH, ifd_int, lzw_decode, read_ifds, tiff_header,
)

TAG_BPS, TAG_ROWS_PER_STRIP, TAG_STRIP_OFFSETS, TAG_STRIP_COUNTS = 258, 278, 273, 279
TAG_SAMPLE_FORMAT, TAG_NODATA = 339, 42113


def _decompress(data: bytes, comp: int) -> bytes:
    if comp == 1:
        return data
    if comp == 5:
        return lzw_decode(data)
    if comp in (8, 32946):
        return zlib.decompress(data)
    raise ValueError(f"unsupported TIFF compression {comp}")


def _code(bits: int, fmt: int) -> str:
    if fmt == 3:
        return {32: "f", 64: "d"}[bits]
    signed = fmt == 2
    return {8: "b" if signed else "B", 16: "h" if signed else "H", 32: "i" if signed else "I"}[bits]


def read_geotiff(data: bytes, window: tuple[int, int, int, int] | None = None) -> dict:
    """{width, height, rows, nodata, origin: (x, y) of the top-left corner or None, scale: (sx, sy) or None}.

    `rows` is a list of array('d') rows, north first. With `window` = (col0, col1, row0, row1) (pixels, end
    exclusive) only the tiles or strips that touch it are decoded and `rows`, `width`, `height` and `origin` describe
    the window."""
    endian, big, first = tiff_header(data[:16])
    ifd = read_ifds(data, 0, endian, big, first, limit=1)[0]
    w, h = ifd_int(ifd, TAG_WIDTH), ifd_int(ifd, TAG_HEIGHT)
    bits = ifd_int(ifd, TAG_BPS, 8)
    fmt = ifd_int(ifd, TAG_SAMPLE_FORMAT, 1)
    comp, pred = ifd_int(ifd, TAG_COMPRESSION, 1), ifd_int(ifd, TAG_PREDICTOR, 1)
    code = _code(bits, fmt)
    size = bits // 8
    c0, c1, r0, r1 = window if window else (0, w, 0, h)
    c0, r0, c1, r1 = max(0, c0), max(0, r0), min(w, c1), min(h, r1)
    rows = {}

    def unpack(raw: bytes, width: int, nrows: int):
        if pred == 2:
            out = bytearray()
            vals = array(code)
            vals.frombytes(raw[: width * nrows * size])
            if endian == ">":
                vals.byteswap()
            for r in range(nrows):
                acc = 0
                seg = vals[r * width:(r + 1) * width]
                for k in range(len(seg)):
                    acc += seg[k]
                    seg[k] = acc & ((1 << bits) - 1) if fmt != 3 else acc
                    if fmt == 1:
                        seg[k] = acc & ((1 << bits) - 1)
                vals[r * width:(r + 1) * width] = seg
            return vals
        vals = array(code)
        vals.frombytes(raw[: width * nrows * size])
        if endian == ">":
            vals.byteswap()
        return vals

    if TAG_TILE_W in ifd:
        tw, th = ifd_int(ifd, TAG_TILE_W), ifd_int(ifd, TAG_TILE_H)
        across = -(-w // tw)
        for k, (o, n) in enumerate(zip(ifd[TAG_TILE_OFFSETS], ifd[TAG_TILE_COUNTS])):
            tr, tc = divmod(k, across)
            if (tr + 1) * th <= r0 or tr * th >= r1 or (tc + 1) * tw <= c0 or tc * tw >= c1:
                continue
            raw = _decompress(data[o:o + n], comp) if n else bytes(tw * th * size)
            if len(raw) < tw * th * size:
                raw += bytes(tw * th * size - len(raw))
            vals = unpack(raw, tw, th)
            for y in range(th):
                gy = tr * th + y
                if gy >= r1:
                    break
                if gy < r0:
                    continue
                x0 = tc * tw
                x1 = min(w, x0 + tw)
                row = rows.setdefault(gy, array("d", bytes(8 * (c1 - c0))))
                a, b = max(x0, c0), min(x1, c1)
                if a < b:
                    row[a - c0:b - c0] = array("d", vals[y * tw + (a - x0):y * tw + (b - x0)])
    else:
        rps = ifd_int(ifd, TAG_ROWS_PER_STRIP, h)
        for k, (o, n) in enumerate(zip(ifd[TAG_STRIP_OFFSETS], ifd[TAG_STRIP_COUNTS])):
            nr = min(rps, h - k * rps)
            if (k + 1) * rps <= r0 or k * rps >= r1:
                continue
            raw = _decompress(data[o:o + n], comp)
            vals = unpack(raw, w, nr)
            for y in range(nr):
                gy = k * rps + y
                if r0 <= gy < r1:
                    rows[gy] = array("d", vals[y * w + c0:y * w + c1])
    nodata = ifd.get(TAG_NODATA)
    try:
        nodata = float(nodata) if nodata is not None else None
    except (TypeError, ValueError):
        nodata = None
    tie, scale = ifd.get(TAG_TIEPOINT), ifd.get(TAG_PIXEL_SCALE)
    out_rows = [rows.get(r) or array("d", bytes(8 * (c1 - c0))) for r in range(r0, r1)]
    sc = (scale[0], scale[1]) if scale else None
    origin = (tie[3] + c0 * sc[0], tie[4] - r0 * sc[1]) if tie and sc else None
    return {"width": c1 - c0, "height": r1 - r0, "rows": out_rows, "nodata": nodata, "origin": origin, "scale": sc}
