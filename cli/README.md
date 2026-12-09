# drift

A headless generative **flow field** art renderer in a single Python file.
Particles drift through a seeded 3D simplex-noise field, leaving additive
strokes that are tone-mapped at the end with a filmic curve
(`255 * (1 - exp(-intensity * value))`) so overlapping trails glow toward
white. Output is a plain 8-bit RGB PNG.

## Requirements

None beyond **Python 3.12** — standard library only (`zlib`, `struct`,
`math`, `random`, `argparse`). No PIL, no numpy, no installs.

## Usage

```
python drift.py [options]
```

Run `python drift.py --help` for the full option list.

## Examples

```bash
# Default-ish wallpaper render
python drift.py --seed 1234 --width 1920 --height 1080 --particles 1200 --steps 220 --out wallpaper.png

# Neon palette, denser field
python drift.py --seed 42 --palette neon --particles 2000 --steps 300 --out neon.png

# Light "ink on paper" look (subtractive blossom palette)
python drift.py --palette blossom --width-pen 2.2 --steps 400 --out ink.png

# Slowly evolving field over time
python drift.py --evolve 0.0008 --particles 1500 --steps 260 --out evolving.png
```

The same `--seed` always reproduces the exact same image.

## Parameters

| Flag | Default | Description |
|------|---------|-------------|
| `--seed` | `1337` | Deterministic RNG seed (noise table + particle spawns). |
| `--width` | `1280` | Image width in pixels. |
| `--height` | `720` | Image height in pixels. |
| `--particles` | `800` | Number of flow particles. |
| `--steps` | `180` | Steps per particle (trail length). Particles respawn after 240 steps or when leaving the canvas. |
| `--speed` | `2.0` | Pixels moved per step. |
| `--scale` | `0.0016` | Noise scale; larger values give tighter curls. |
| `--evolve` | `0.0` | Time evolution of the field per step; `0` = static field. |
| `--width-pen` | `1.4` | Stroke pen width in pixels (`>1` draws a soft disc splat). |
| `--intensity` | `2.2` | Tone-map intensity; higher = brighter, more glowing trails. |
| `--supersample` | `2` | Internal render scale (1–4). Strokes are drawn into an ss× larger buffer and the energy is box-averaged back down before tone-mapping — anti-aliased thin strokes. Set to `1` for ~1.5× faster, slightly crisper (aliased) output. |
| `--palette` | `aurora` | One of `aurora`, `ember`, `ocean`, `blossom`, `neon`. |
| `--out` | `drift.png` | Output PNG path. |

## Palettes

| Name | Background | Strokes | Style |
|------|------------|---------|-------|
| `aurora` | `#07090f` | teal / blue / violet / magenta | additive glow |
| `ember` | `#0d0705` | yellow / orange / red | additive glow |
| `ocean` | `#040918` | icy blue tones | additive glow |
| `blossom` | `#fdf6ee` | dark inks | subtractive ink on light paper |
| `neon` | `#050505` | cyan / pink / yellow / purple | additive glow |

## Notes

- Progress is reported on stderr (a status line roughly every 2 seconds of
  work); the image itself renders fully headless.
- On a normal laptop, 1920×1080 @ 1200 particles @ 220 steps takes on the
  order of a minute in pure Python.
