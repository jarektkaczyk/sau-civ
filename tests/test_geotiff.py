"""The standard-library GeoTIFF reader: striped and tiled files, windows, float and integer samples."""

import struct
import unittest

from pipeline.sources._geotiff import read_geotiff


def tiff(width, height, values, fmt="f", bits=32, sample_format=3, tile=None):
    """A little-endian classic TIFF, uncompressed, one band; tile=(tw, th) makes it tiled."""
    data = b""
    if tile:
        tw, th = tile
        across, down = -(-width // tw), -(-height // th)
        tiles = []
        for tr in range(down):
            for tc in range(across):
                px = []
                for y in range(th):
                    for x in range(tw):
                        gx, gy = tc * tw + x, tr * th + y
                        px.append(values[gy * width + gx] if gx < width and gy < height else 0)
                tiles.append(struct.pack("<" + fmt * len(px), *px))
        data = b"".join(tiles)
        counts = [len(t) for t in tiles]
    else:
        data = struct.pack("<" + fmt * len(values), *values)
        counts = [len(data)]
    entries = []

    def add(tag, typ, count, value):
        entries.append((tag, typ, count, value))

    base = 8
    offsets = []
    off = base
    for c in counts:
        offsets.append(off)
        off += c
    table_at = off
    extra = b""
    # offsets and counts arrays are stored after the image data
    off_arr_at = table_at + 0
    extra += struct.pack("<%dI" % len(offsets), *offsets)
    cnt_arr_at = table_at + len(extra)
    extra += struct.pack("<%dI" % len(counts), *counts)
    scale_at = table_at + len(extra)
    extra += struct.pack("<3d", 0.5, 0.5, 0.0)
    tie_at = table_at + len(extra)
    extra += struct.pack("<6d", 0, 0, 0, 10.0, 20.0, 0)
    add(256, 4, 1, width)
    add(257, 4, 1, height)
    add(258, 3, 1, bits)
    add(259, 3, 1, 1)
    add(262, 3, 1, 1)
    if tile:
        add(322, 4, 1, tile[0])
        add(323, 4, 1, tile[1])
        add(324, 4, len(offsets), off_arr_at if len(offsets) > 1 else offsets[0])
        add(325, 4, len(counts), cnt_arr_at if len(counts) > 1 else counts[0])
    else:
        add(273, 4, 1, offsets[0])
        add(278, 4, 1, height)
        add(279, 4, 1, counts[0])
    add(339, 3, 1, sample_format)
    add(33550, 12, 3, scale_at)
    add(33922, 12, 6, tie_at)
    entries.sort()
    ifd_at = table_at + len(extra)
    ifd = struct.pack("<H", len(entries))
    for tag, typ, count, value in entries:
        ifd += struct.pack("<HHII", tag, typ, count, value)
    ifd += struct.pack("<I", 0)
    return b"II" + struct.pack("<HI", 42, ifd_at) + data + extra + ifd


class GeoTiffTest(unittest.TestCase):
    def test_striped_float(self):
        vals = [float(k) for k in range(12)]
        t = read_geotiff(tiff(4, 3, vals))
        self.assertEqual((t["width"], t["height"]), (4, 3))
        self.assertEqual(list(t["rows"][1]), [4.0, 5.0, 6.0, 7.0])
        self.assertEqual(t["origin"], (10.0, 20.0))
        self.assertEqual(t["scale"], (0.5, 0.5))

    def test_window_on_striped(self):
        vals = [float(k) for k in range(12)]
        t = read_geotiff(tiff(4, 3, vals), window=(1, 3, 1, 3))
        self.assertEqual([list(r) for r in t["rows"]], [[5.0, 6.0], [9.0, 10.0]])
        self.assertEqual(t["origin"], (10.5, 19.5))

    def test_tiled_uint16_with_window(self):
        w, h = 5, 4
        vals = list(range(w * h))
        raw = tiff(w, h, vals, fmt="H", bits=16, sample_format=1, tile=(2, 2))
        full = read_geotiff(raw)
        self.assertEqual([list(r) for r in full["rows"]], [vals[r * w:(r + 1) * w] for r in range(h)])
        part = read_geotiff(raw, window=(3, 5, 2, 4))
        self.assertEqual([list(r) for r in part["rows"]], [[13, 14], [18, 19]])


if __name__ == "__main__":
    unittest.main()
