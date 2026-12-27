# SPDX-License-Identifier: GPL-3.0-or-later
"""A home city's camera file (.cam, 198 bytes): read, and written again from an original.

Measured on the game's own files: "CM", uint32 192 (the bytes after the first 6), uint32 6, then
floats: at 10 the eye (x, y, z, in the game's units, y up), at 22 where it looks, at 34 its up, at
46 its right (unit vectors, right = up x look:
the game's axes are left-handed), at 102 the vertical field of view in radians, at 110
the eye's height again. The rest (the zoom range, the pitch limits...) is kept as it is.
"""
import math
import struct

SIZE = 198
EYE, LOOK, UP, RIGHT, FOV, HEIGHT = 10, 22, 34, 46, 102, 110


def read(data):
    """{"eye", "look", "up", "right", "fov"} of a .cam file; ValueError when it is not one."""
    if len(data) != SIZE or data[:2] != b"CM" or struct.unpack_from("<I", data, 2)[0] != SIZE - 6:
        raise ValueError("not a home city camera file")
    v = {k: struct.unpack_from("<3f", data, at) for k, at in
         (("eye", EYE), ("look", LOOK), ("up", UP), ("right", RIGHT))}
    return {"eye": v["eye"], "look": v["look"], "up": v["up"], "right": v["right"],
            "fov": struct.unpack_from("<f", data, FOV)[0]}


def _unit(v):
    n = math.sqrt(sum(c * c for c in v))
    if n < 1e-9:
        raise ValueError("the camera has no direction")
    return tuple(c / n for c in v)


def _cross(a, b):
    return (a[1] * b[2] - a[2] * b[1], a[2] * b[0] - a[0] * b[2], a[0] * b[1] - a[1] * b[0])


def write_like(original, eye, target, fov=None):
    """The bytes of `original` looking from `eye` at the point `target`, level, everything else kept."""
    read(original)
    look = _unit(tuple(t - e for t, e in zip(target, eye)))
    right = _unit(_cross((0.0, 1.0, 0.0), look))
    up = _cross(look, right)
    out = bytearray(original)
    for at, v in ((EYE, eye), (LOOK, look), (UP, up), (RIGHT, right)):
        struct.pack_into("<3f", out, at, *v)
    if fov:
        struct.pack_into("<f", out, FOV, fov)
    struct.pack_into("<f", out, HEIGHT, eye[1])
    return bytes(out)
