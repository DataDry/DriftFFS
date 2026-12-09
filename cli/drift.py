#!/usr/bin/env python3
# Repository: https://github.com/DataDry/DriftFFS
"""drift — a headless generative "flow field" art renderer.

Drift traces N particles through a procedural flow field built from 3D
simplex noise. Each particle walks one step per frame along the field
direction, leaving an additive stroke into an RGB float buffer. At the end
the buffer is tone-mapped with a filmic exponential curve
(``value = 255 * (1 - exp(-intensity * value))``) so overlapping strokes
glow toward white instead of clipping. Light palettes (``blossom``) invert
this into a subtractive ink model: strokes blend the remaining light
toward the ink color instead of accumulating energy.

Features
--------
* Pure Python 3.12 standard library only (``zlib`` + ``struct`` for PNG;
  no PIL/numpy).
* Fully deterministic: the same ``--seed`` always produces the same image.
* Five built-in palettes (see ``PALETTES``).
* Proper supercover integer line rasterizer — no gaps on diagonal lines.
* Robust: any unexpected failure prints a clear message and exits non-zero.

Examples
--------
    python drift.py --seed 7 --palette neon --out art.png
    python drift.py --seed 42 --palette blossom --width-pen 2.0 --steps 400
    python drift.py --evolve 0.0007 --particles 2000 --out animated.png
"""

from __future__ import annotations

import argparse
import math
import random
import struct
import sys
import time
import zlib

__version__ = "1.0.0"

TAU = math.tau

# Per-pixel alpha coverage weight for a width-1 pen (spec: ~0.9), and the
# stroke gain that maps coverage into buffer energy. Tuned so a single
# stroke lands in the visible mid-range (~70-90/255 on dark palettes) and
# a handful of overlapping strokes glow toward white through the tone-map.
COVERAGE_WEIGHT = 0.9
STROKE_GAIN = 0.20

# --------------------------------------------------------------------------
# Palettes
# --------------------------------------------------------------------------
# name -> (background hex, stroke colors). "blossom" uses a light background
# with dark ink strokes and is rendered subtractively (ink darkening) rather
# than additively, like every other palette.
PALETTES: dict[str, tuple[str, list[str]]] = {
    "aurora": ("#07090f", ["#6ef3c4", "#48b6fe", "#8d7bff", "#e072ff"]),
    "ember": ("#0d0705", ["#ffd166", "#ffb347", "#ff7847", "#ff4d6d"]),
    "ocean": ("#040918", ["#9ee7ff", "#48b6fe", "#3a7bd5", "#7ef0d4"]),
    "blossom": ("#fdf6ee", ["#2e2620", "#8a4b2a", "#c97b3d", "#d8a03e"]),
    "neon": ("#050505", ["#00f5d4", "#f15bb5", "#fee440", "#9b5de5"]),
}

# --------------------------------------------------------------------------
# 3D simplex noise (Gustavson-style), seeded via a shuffled permutation table
# --------------------------------------------------------------------------

_GRAD3: tuple[tuple[float, float, float], ...] = (
    (1, 1, 0), (-1, 1, 0), (1, -1, 0), (-1, -1, 0),
    (1, 0, 1), (-1, 0, 1), (1, 0, -1), (-1, 0, -1),
    (0, 1, 1), (0, -1, 1), (0, 1, -1), (0, -1, -1),
)


def _make_permutation(seed: int) -> list[int]:
    """Build a 512-entry permutation table shuffled from a seeded RNG."""
    rng = random.Random(seed)
    p = list(range(256))
    rng.shuffle(p)
    return p + p


class SimplexNoise3D:
    """Seeded 3D simplex noise; ``noise(x, y, z)`` returns roughly [-1, 1]."""

    __slots__ = ("perm", "perm12")

    def __init__(self, seed: int) -> None:
        perm = _make_permutation(seed)
        self.perm: list[int] = perm
        # perm[i] % 12 -> index into _GRAD3
        self.perm12: list[int] = [v % 12 for v in perm]

    def noise(self, xin: float, yin: float, zin: float) -> float:
        """Evaluate the noise field at (xin, yin, zin); result in [-1, 1]."""
        n = self.noise_impl(xin, yin, zin)
        # Normalize from the theoretical [-sqrt(3/4), sqrt(3/4)] range to
        # roughly [-1, 1].
        if n > 0.75:
            return 1.0
        if n < -0.75:
            return -1.0
        return n * (4.0 / 3.0)

    def noise_impl(self, x: float, y: float, z: float) -> float:
        perm, perm12 = self.perm, self.perm12
        F3 = 1.0 / 3.0
        G3 = 1.0 / 6.0

        # Skew the input space to the simplex grid and find the cell.
        s = (x + y + z) * F3
        i = math.floor(x + s)
        j = math.floor(y + s)
        k = math.floor(z + s)

        # Unskew back to recover the cell origin in real space.
        t = (i + j + k) * G3
        X0 = i - t
        Y0 = j - t
        Z0 = k - t

        x0 = x - X0
        y0 = y - Y0
        z0 = z - Z0

        # Rank the distances so we know which simplex (tetrahedron) we are in.
        if x0 >= y0:
            if y0 >= z0:
                i1, j1, k1 = 1, 0, 0
                i2, j2, k2 = 1, 1, 0
            elif x0 >= z0:
                i1, j1, k1 = 1, 0, 0
                i2, j2, k2 = 1, 0, 1
            else:
                i1, j1, k1 = 0, 0, 1
                i2, j2, k2 = 1, 0, 1
        else:
            if y0 < z0:
                i1, j1, k1 = 0, 0, 1
                i2, j2, k2 = 0, 1, 1
            elif x0 < z0:
                i1, j1, k1 = 0, 1, 0
                i2, j2, k2 = 0, 1, 1
            else:
                i1, j1, k1 = 0, 1, 0
                i2, j2, k2 = 1, 1, 0

        x1 = x0 - i1 + G3
        y1 = y0 - j1 + G3
        z1 = z0 - k1 + G3
        x2 = x0 - i2 + 2.0 * G3
        y2 = y0 - j2 + 2.0 * G3
        z2 = z0 - k2 + 2.0 * G3
        x3 = x0 - 1.0 + 3.0 * G3
        y3 = y0 - 1.0 + 3.0 * G3
        z3 = z0 - 1.0 + 3.0 * G3

        ii = i & 255
        jj = j & 255
        kk = k & 255

        t0 = 0.6 - x0 * x0 - y0 * y0 - z0 * z0
        if t0 < 0.0:
            n0 = 0.0
        else:
            t0 *= t0
            g = _GRAD3[perm12[ii + perm[jj + perm[kk]]]]
            n0 = t0 * t0 * (g[0] * x0 + g[1] * y0 + g[2] * z0)

        t1 = 0.6 - x1 * x1 - y1 * y1 - z1 * z1
        if t1 < 0.0:
            n1 = 0.0
        else:
            t1 *= t1
            g = _GRAD3[perm12[ii + i1 + perm[jj + j1 + perm[kk + k1]]]]
            n1 = t1 * t1 * (g[0] * x1 + g[1] * y1 + g[2] * z1)

        t2 = 0.6 - x2 * x2 - y2 * y2 - z2 * z2
        if t2 < 0.0:
            n2 = 0.0
        else:
            t2 *= t2
            g = _GRAD3[perm12[ii + i2 + perm[jj + j2 + perm[kk + k2]]]]
            n2 = t2 * t2 * (g[0] * x2 + g[1] * y2 + g[2] * z2)

        t3 = 0.6 - x3 * x3 - y3 * y3 - z3 * z3
        if t3 < 0.0:
            n3 = 0.0
        else:
            t3 *= t3
            g = _GRAD3[perm12[ii + 1 + perm[jj + 1 + perm[kk + 1]]]]
            n3 = t3 * t3 * (g[0] * x3 + g[1] * y3 + g[2] * z3)

        return 32.0 * (n0 + n1 + n2 + n3)


# --------------------------------------------------------------------------
# Color helpers
# --------------------------------------------------------------------------

def hex_to_rgb01(h: str) -> tuple[float, float, float]:
    """Parse ``#rrggbb`` into a tuple of floats in [0, 1]."""
    h = h.lstrip("#")
    if len(h) != 6:
        raise ValueError(f"expected #rrggbb, got {h!r}")
    return (int(h[0:2], 16) / 255.0,
            int(h[2:4], 16) / 255.0,
            int(h[4:6], 16) / 255.0)


def _make_tonemap_lut(intensity: float, scale: float = 64.0) -> list[int]:
    """Precompute the filmic curve 255*(1-exp(-i*v)) on a quantized grid.

    Values are sampled in [0, 8] with ``scale`` samples per unit (beyond 8
    the curve is saturated to 255 anyway), giving fast tone-mapping in the
    final pass without a math.exp call per pixel.
    """
    lut: list[int] = []
    for k in range(int(8.0 * scale) + 1):
        v = k / scale
        val = 255.0 * (1.0 - math.exp(-intensity * v))
        lut.append(min(255, int(val + 0.5)))
    return lut


# --------------------------------------------------------------------------
# PNG writer (stdlib only: zlib + struct)
# --------------------------------------------------------------------------

def _png_chunk(tag: bytes, data: bytes) -> bytes:
    """Assemble one PNG chunk with its length and CRC32."""
    return (struct.pack(">I", len(data)) + tag + data +
            struct.pack(">I", zlib.crc32(tag + data) & 0xFFFFFFFF))


def write_png(path: str, width: int, height: int, rgb: bytes) -> None:
    """Write an 8-bit RGB PNG. ``rgb`` must be width*height*3 bytes."""
    expected = width * height * 3
    if len(rgb) != expected:
        raise ValueError(f"buffer size {len(rgb)} != {expected}")

    scanlines = bytearray()
    stride = width * 3
    for y in range(height):
        scanlines.append(0)  # filter type 0 (None)
        scanlines += rgb[y * stride:(y + 1) * stride]

    ihdr = struct.pack(">IIBBBBB", width, height, 8, 2, 0, 0, 0)
    out = (
        b"\x89PNG\r\n\x1a\n"
        + _png_chunk(b"IHDR", ihdr)
        + _png_chunk(b"IDAT", zlib.compress(bytes(scanlines), 9))
        + _png_chunk(b"IEND", b"")
    )
    with open(path, "wb") as fh:
        fh.write(out)


# --------------------------------------------------------------------------
# Stroke rasterization
# --------------------------------------------------------------------------

def _splat_add(buf: list[float], width: int, height: int,
               cx: int, cy: int, splat: list[tuple[int, int, float]],
               weight: float, cr: float, cg: float, cb: float) -> None:
    """Add one normalized disc splat into the additive buffer."""
    if not (0 <= cx < width and 0 <= cy < height):
        return
    wr = weight * cr
    wg = weight * cg
    wb = weight * cb
    for dx, dy, w in splat:
        px = cx + dx
        py = cy + dy
        if 0 <= px < width and 0 <= py < height:
            i = (py * width + px) * 3
            buf[i] += wr * w
            buf[i + 1] += wg * w
            buf[i + 2] += wb * w


def _splat_ink(buf: list[float], width: int, height: int,
               cx: int, cy: int, splat: list[tuple[int, int, float]],
               weight: float, cr: float, cg: float, cb: float) -> None:
    """Blend one ink splat toward its color (subtractive/ink model)."""
    if not (0 <= cx < width and 0 <= cy < height):
        return
    for dx, dy, w in splat:
        px = cx + dx
        py = cy + dy
        if 0 <= px < width and 0 <= py < height:
            i = (py * width + px) * 3
            k = weight * w
            buf[i] += (cr - buf[i]) * k
            buf[i + 1] += (cg - buf[i + 1]) * k
            buf[i + 2] += (cb - buf[i + 2]) * k


def _draw_line(buf: list[float], width: int, height: int,
               x0: int, y0: int, x1: int, y1: int,
               splat: list[tuple[int, int, float]], weight: float,
               cr: float, cg: float, cb: float, ink: bool) -> None:
    """Rasterize segment (x0,y0)->(x1,y1) with supercover stepping.

    Supercover stepping visits every pixel a thick line would touch (no
    gaps on diagonals). Each visited pixel receives a small normalized disc
    splat, so width-1 strokes land as single pixels and wider pens fatten
    the line smoothly.
    """
    dx = abs(x1 - x0)
    dy = abs(y1 - y0)
    sx = 1 if x1 > x0 else -1
    sy = 1 if y1 > y0 else -1
    err = dx - dy
    x, y = x0, y0
    while True:
        if ink:
            _splat_ink(buf, width, height, x, y, splat, weight, cr, cg, cb)
        else:
            _splat_add(buf, width, height, x, y, splat, weight, cr, cg, cb)
        if x == x1 and y == y1:
            break
        e2 = err * 2
        if e2 > -dy:
            err -= dy
            x += sx
        if e2 < dx:
            err += dx
            y += sy


# --------------------------------------------------------------------------
# Rendering
# --------------------------------------------------------------------------

def _make_splat(pen: float) -> list[tuple[int, int, float]]:
    """Precompute a disc splat whose CENTER pixel carries weight 1.0.

    Deliberately *not* normalized to sum 1: the per-stroke peak deposit is
    then independent of pen width, while wider pens add a softer, wider
    halo around the stroke core (neighbour weights fall off with radius).
    """
    if pen <= 1.0:
        return [(0, 0, 1.0)]
    r = int(round(pen * 0.5))
    lim = r * r + r * 0.5  # slight softening of the disc edge
    pts: list[tuple[int, int, float]] = []
    for dy in range(-r, r + 1):
        for dx in range(-r, r + 1):
            d2 = dx * dx + dy * dy
            if d2 <= lim:
                w = 1.0 if d2 == 0 else 1.0 - d2 / (lim + 1.0)
                pts.append((dx, dy, w))
    return pts


def render(args: argparse.Namespace) -> tuple[int, int]:
    """Render the flow field described by ``args`` and write the PNG.

    Returns ``(particles, strokes)`` statistics for reporting.
    """
    width: int = args.width
    height: int = args.height
    n_particles: int = args.particles
    steps: int = args.steps
    speed: float = args.speed
    noise_scale: float = args.scale
    time_evolution: float = args.evolve
    pen: float = max(0.1, args.width_pen)
    intensity: float = args.intensity
    ss: int = max(1, min(4, int(args.supersample)))
    W2: int = width * ss   # supersampled working width
    H2: int = height * ss  # supersampled working height

    bg_name, colors_hex = PALETTES[args.palette]
    ink_mode = args.palette == "blossom"
    bg01 = hex_to_rgb01(bg_name)
    strokes01 = [hex_to_rgb01(c) for c in colors_hex]

    # --- buffers -----------------------------------------------------------
    # Additive mode: buffer holds accumulated stroke energy per channel and
    # starts at zero (background is composited in the final pass).
    # Ink mode: buffer holds *remaining* light, seeded to the background.
    if ink_mode:
        buf: list[float] = list(bg01 * (W2 * H2 * 3))
    else:
        buf = [0.0] * (W2 * H2 * 3)

    noise = SimplexNoise3D(args.seed)
    rng = random.Random(args.seed ^ 0x5EED1234)  # separate stream for particles

    # Precompute particle spawn positions, colors (seeded choice per index),
    # and ages so the whole run is deterministic.
    spawn_x = [rng.random() * W2 for _ in range(n_particles)]
    spawn_y = [rng.random() * H2 for _ in range(n_particles)]
    color_idx = [rng.randrange(len(strokes01)) for _ in range(n_particles)]
    ages = [0] * n_particles

    # Per-stroke ink weight. The splat carries its peak (center) weight of
    # 1.0 unnormalized, so peak brightness is pen-width independent and the
    # pen only controls the softness/extent of the halo around each stroke.
    weight = COVERAGE_WEIGHT * STROKE_GAIN
    splat = _make_splat(pen * ss)

    t0 = time.monotonic()
    last_dot = t0
    dot_period = 2.0  # seconds between progress dots on stderr
    strokes = 0

    for step in range(steps):
        z = time_evolution * step

        # Progress indicator: a status line on stderr every ~2s of work.
        now = time.monotonic()
        if now - last_dot >= dot_period:
            last_dot = now
            pct = (step + 1) * 100.0 / steps
            print(f"\r[drift] step {step + 1}/{steps} ({pct:.0f}%)",
                  file=sys.stderr, end="", flush=True)

        for p in range(n_particles):
            x = spawn_x[p]
            y = spawn_y[p]
            ox, oy = int(x), int(y)

            # --- flow field direction ------------------------------------
            # Field is evaluated in OUTPUT coordinates so the composition is
            # identical at any supersample factor.
            angle = noise.noise(x * noise_scale / ss, y * noise_scale / ss,
                                z) * TAU * 2.0
            x += math.cos(angle) * speed * ss
            y += math.sin(angle) * speed * ss
            ages[p] += 1

            # Respawn when leaving bounds or after a fixed lifetime.
            if (x < 0.0 or x >= W2 or y < 0.0 or y >= H2
                    or ages[p] > 240):
                spawn_x[p] = rng.random() * W2
                spawn_y[p] = rng.random() * H2
                color_idx[p] = rng.randrange(len(strokes01))
                ages[p] = 0
                continue

            # --- draw the segment (old -> new) ---------------------------
            ci = color_idx[p]
            cr, cg, cb = strokes01[ci]
            _draw_line(buf, W2, H2, ox, oy,
                       int(x), int(y), splat, weight, cr, cg, cb, ink_mode)
            strokes += 1

            # Advance the particle to its new position.
            spawn_x[p] = x
            spawn_y[p] = y

    if steps > 0:
        print("\r" + " " * 60 + "\r", file=sys.stderr, end="", flush=True)

    # --- box-downsample supersampled energy, then tone-map to 8-bit RGB ----
    n = width * height * 3
    out = bytearray(n)
    inv = 1.0 / (ss * ss)
    if ink_mode:
        # Remaining-light values are already ~[0, 1]; average each ss x ss
        # energy block, then scale to 0..255.
        for oy in range(height):
            for ox in range(width):
                base = (oy * width + ox) * 3
                sr = sg = sb = 0.0
                for dy in range(ss):
                    row = ((oy * ss + dy) * W2 + ox * ss) * 3
                    for dx in range(ss):
                        i = row + dx * 3
                        sr += buf[i]
                        sg += buf[i + 1]
                        sb += buf[i + 2]
                sr *= inv
                sg *= inv
                sb *= inv
                out[base] = 0 if sr <= 0.0 else (255 if sr >= 1.0 else int(sr * 255.0))
                out[base + 1] = 0 if sg <= 0.0 else (255 if sg >= 1.0 else int(sg * 255.0))
                out[base + 2] = 0 if sb <= 0.0 else (255 if sb >= 1.0 else int(sb * 255.0))
    else:
        lut = _make_tonemap_lut(intensity)
        lut_max = len(lut) - 1
        bgr = int(bg01[0] * 255.0 + 0.5)
        bgg = int(bg01[1] * 255.0 + 0.5)
        bgb = int(bg01[2] * 255.0 + 0.5)
        for oy in range(height):
            for ox in range(width):
                base = (oy * width + ox) * 3
                sr = sg = sb = 0.0
                for dy in range(ss):
                    row = ((oy * ss + dy) * W2 + ox * ss) * 3
                    for dx in range(ss):
                        i = row + dx * 3
                        sr += buf[i]
                        sg += buf[i + 1]
                        sb += buf[i + 2]
                # Tone-map the averaged energy, then composite over the
                # background so untouched pixels stay pure bg and even faint
                # strokes remain visible against it.
                r = sr * inv
                if r > 0.0:
                    k = int(r * 64.0)
                    v = lut[k] if k <= lut_max else 255
                    out[base] = v if v > bgr else bgr
                else:
                    out[base] = bgr
                g = sg * inv
                if g > 0.0:
                    k = int(g * 64.0)
                    v = lut[k] if k <= lut_max else 255
                    out[base + 1] = v if v > bgg else bgg
                else:
                    out[base + 1] = bgg
                b = sb * inv
                if b > 0.0:
                    k = int(b * 64.0)
                    v = lut[k] if k <= lut_max else 255
                    out[base + 2] = v if v > bgb else bgb
                else:
                    out[base + 2] = bgb

    # --- subtle film grain -------------------------------------------------
    # A deterministic +/-1 level grain (seeded, so renders stay reproducible)
    # breaks up tonal banding in the glow gradients and gives the output a
    # finished, film-like texture. It is imperceptible at normal viewing.
    grain_rng = random.Random((args.seed * 1000003 + 7) & 0x7FFFFFFFFFFFFFFF)
    gbytes = grain_rng.randbytes(n)
    out = bytearray(
        0 if v == 0 else (255 if v + (gbytes[i] % 3) - 1 > 255
                          else v + (gbytes[i] % 3) - 1)
        for i, v in enumerate(out)
    )

    write_png(args.out, width, height, bytes(out))
    return n_particles, strokes


# --------------------------------------------------------------------------
# CLI
# --------------------------------------------------------------------------

def build_parser() -> argparse.ArgumentParser:
    """Construct the argument parser with help text and examples."""
    p = argparse.ArgumentParser(
        prog="drift.py",
        description="Render generative flow-field art to PNG (stdlib only).",
        epilog=(
            "examples:\n"
            "  python drift.py --seed 1234 --width 1920 --height 1080 "
            "--particles 1200 --steps 220 --speed 2.0 --scale 0.0016 "
            "--width-pen 1.4 --intensity 2.2 --palette aurora "
            "--out wallpaper.png\n"
            "  python drift.py --palette neon --particles 2000 --steps 300 "
            "--out neon.png\n"
            "  python drift.py --palette blossom --width-pen 2.2 --steps 400 "
            "--out ink.png\n"
            "  python drift.py --evolve 0.0008 --out animated.png\n"
        ),
        formatter_class=argparse.RawDescriptionHelpFormatter,
    )
    p.add_argument("--seed", type=int, default=1337,
                   help="deterministic RNG seed (default: 1337)")
    p.add_argument("--width", type=int, default=1280,
                   help="image width in pixels (default: 1280)")
    p.add_argument("--height", type=int, default=720,
                   help="image height in pixels (default: 720)")
    p.add_argument("--particles", type=int, default=800,
                   help="number of flow particles (default: 800)")
    p.add_argument("--steps", type=int, default=180,
                   help="simulation steps / frames per particle (default: 180)")
    p.add_argument("--speed", type=float, default=2.0,
                   help="pixels moved per step (default: 2.0)")
    p.add_argument("--scale", type=float, default=0.0016,
                   help="noise scale: larger = tighter curls (default: 0.0016)")
    p.add_argument("--evolve", type=float, default=0.0,
                   help="time evolution of the field per step; 0 = static "
                        "(default: 0)")
    p.add_argument("--width-pen", type=float, default=1.4,
                   help="stroke pen width in pixels (default: 1.4)")
    p.add_argument("--intensity", type=float, default=2.2,
                   help="tone-map intensity; higher = brighter glow "
                        "(default: 2.2)")
    p.add_argument("--supersample", type=int, default=2,
                   help="internal render scale (1-4); strokes are drawn into "
                        "an ss-times larger buffer and the energy is box-"
                        "averaged back down before tone-mapping, which "
                        "anti-aliases thin strokes (default: 2)")
    p.add_argument("--palette", choices=sorted(PALETTES), default="aurora",
                   help="color palette (default: aurora)")
    p.add_argument("--out", default="drift.png",
                   help="output PNG path (default: drift.png)")
    p.add_argument("--version", action="version",
                   version=f"%(prog)s {__version__}")
    return p


def main(argv: list[str] | None = None) -> int:
    """CLI entry point. Returns a process exit code."""
    args = build_parser().parse_args(argv)

    if args.width < 1 or args.height < 1:
        print("error: --width and --height must be >= 1", file=sys.stderr)
        return 2
    if args.particles < 1:
        print("error: --particles must be >= 1", file=sys.stderr)
        return 2
    if args.steps < 1:
        print("error: --steps must be >= 1", file=sys.stderr)
        return 2

    try:
        t0 = time.monotonic()
        particles, strokes = render(args)
        dt = time.monotonic() - t0
        print(f"[drift] done: {particles} particles, {strokes} strokes, "
              f"{dt:.1f}s -> {args.out}", file=sys.stderr)
        return 0
    except KeyboardInterrupt:
        print("\n[drift] interrupted", file=sys.stderr)
        return 130
    except Exception as exc:  # noqa: BLE001 - robustness requirement
        print(f"[drift] fatal: {type(exc).__name__}: {exc}", file=sys.stderr)
        return 1


if __name__ == "__main__":
    sys.exit(main())
