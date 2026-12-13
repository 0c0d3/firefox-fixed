#!/usr/bin/env python3
"""Minimal pure-Python PNG reader + #0a2540 pixel analysis.

Only used to inspect the headless Firefox screenshots (8-bit RGBA, non
interlaced). No third-party dependencies.
"""

import struct
import sys
import zlib


def read_png(path):
    data = open(path, "rb").read()
    assert data[:8] == b"\x89PNG\r\n\x1a\n", "not a PNG"
    pos = 8
    idat = b""
    width = height = depth = color = None
    while pos < len(data):
        (length,) = struct.unpack(">I", data[pos : pos + 4])
        kind = data[pos + 4 : pos + 8]
        chunk = data[pos + 8 : pos + 8 + length]
        pos += 12 + length
        if kind == b"IHDR":
            width, height, depth, color, comp, filt, inter = struct.unpack(
                ">IIBBBBB", chunk
            )
            assert depth == 8 and inter == 0, (depth, inter)
        elif kind == b"IDAT":
            idat += chunk
        elif kind == b"IEND":
            break
    channels = {0: 1, 2: 3, 4: 2, 6: 4}[color]
    bpp = channels
    stride = width * bpp
    raw = zlib.decompress(idat)
    out = bytearray()
    prev = bytearray(stride)
    i = 0
    for _ in range(height):
        f = raw[i]
        i += 1
        line = bytearray(raw[i : i + stride])
        i += stride
        if f == 1:
            for x in range(bpp, stride):
                line[x] = (line[x] + line[x - bpp]) & 255
        elif f == 2:
            for x in range(stride):
                line[x] = (line[x] + prev[x]) & 255
        elif f == 3:
            for x in range(stride):
                left = line[x - bpp] if x >= bpp else 0
                line[x] = (line[x] + ((left + prev[x]) >> 1)) & 255
        elif f == 4:
            for x in range(stride):
                a = line[x - bpp] if x >= bpp else 0
                b = prev[x]
                c = prev[x - bpp] if x >= bpp else 0
                p = a + b - c
                pa, pb, pc = abs(p - a), abs(p - b), abs(p - c)
                pr = a if pa <= pb and pa <= pc else (b if pb <= pc else c)
                line[x] = (line[x] + pr) & 255
        out += line
        prev = line
    return width, height, channels, bytes(out)


def main(path):
    width, height, channels, pixels = read_png(path)
    targets = {"#0a2540": (10, 37, 64), "#ffffff": (255, 255, 255)}
    print(f"{path}: {width}x{height} channels={channels}")
    for name, rgb in targets.items():
        xs, ys, count = [], [], 0
        for y in range(height):
            row = y * width * channels
            for x in range(width):
                off = row + x * channels
                if (
                    pixels[off] == rgb[0]
                    and pixels[off + 1] == rgb[1]
                    and pixels[off + 2] == rgb[2]
                ):
                    count += 1
                    xs.append(x)
                    ys.append(y)
        if count:
            print(
                f"  {name}: {count} px, bbox x={min(xs)}..{max(xs)} "
                f"y={min(ys)}..{max(ys)}"
            )
        else:
            print(f"  {name}: 0 px")


if __name__ == "__main__":
    main(sys.argv[1])
