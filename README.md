# Drift — Flow Field Studio

Generative flow-field art in two flavors that share the same algorithm:

| | What | Where |
|---|---|---|
| 🎨 **Studio** | Interactive, zero-dependency web app. Tweak, animate, export PNGs. | `index.html` — just open it in a browser |
| ⌨️ **CLI** | Headless batch renderer for wallpapers, pure Python stdlib. | `cli/drift.py` |

![default aurora render](samples/default-aurora.png)

*Samples: `default-aurora.png` · `ember.png` · `blossom-ink.png` · `neon.png` — all seed `1337`, fully reproducible.*

## How it works

Particles drift through a seeded 3D simplex-noise field, leaving colored trails
that fade into the background. The same seed always reproduces the same artwork —
the web app even encodes the full state in the URL, so **links are shareable art**.

## Studio (`index.html`)

Double-click the file, or serve it:

```powershell
npx serve .        # or: python -m http.server
```

### Controls

- **Scene** — 5 palettes (keys `1`–`5`) and 6 curated presets (Aurora, Ember, Monsoon, Ink, Circuit, Silk)
- **Motion** — particles, speed, noise scale, curl, field evolution
- **Stroke** — line width, trail fade, glow, animate on/off
- **Display** — FPS counter on/off, plus an opt-in to keep the counter visible
  while all UI is hidden (`H`)
- **Actions** — regenerate, *Surprise me*, pause, copy link, **Screenshot**
  (exactly what's on screen, screen resolution), **Render 2× PNG** (deterministic
  re-render of the same seed at double resolution — a fresh artwork render, not
  a screenshot, so expect different pixels but identical composition)

### Keyboard

| Key | Action | Key | Action |
|---|---|---|---|
| `Space` | pause / resume | `E` | screenshot |
| `R` | new seed | `1`–`5` | palettes |
| `S` | surprise me | `H` | hide all UI |
| `P` | toggle controls panel | | |

On desktop everything is keyboard-driven: `P` toggles the controls panel and
`H` hides all UI. The hide/show-controls button in the top bar appears **only on
touch devices** (no keyboard), where it is the only way to collapse the panel.

**Screenshot vs Render 2×** — Screenshot saves the live canvas exactly as
displayed. Render 2× re-runs the same seed deterministically at double
resolution. With animation off (and matching pixel scale) the two agree
pixel-for-pixel; with animation on, the replay follows the live average frame
time, so it reproduces the composition rather than the exact instant on screen.
While all UI is hidden, the only visible element is the small *Press H to
restore* hint at the bottom — it never fades, so it can always be read.

### Performance & safety notes

- Single `requestAnimationFrame` loop; **hard-stops when the tab is hidden** — zero background CPU/GPU.
- Particle count capped at 3000, devicePixelRatio capped at 2×.
- No leaks: listeners/timers are created once, toasts self-clear, resize is debounced.
- Glow uses canvas `shadowBlur` — the only expensive effect; toggle it off on slow machines.

## CLI (`cli/drift.py`)

Python 3.12+, **standard library only** (no PIL, no numpy). See [`cli/README.md`](cli/README.md) for the full parameter table.

```powershell
# wallpaper
python cli\drift.py --seed 1234 --width 1920 --height 1080 --particles 1200 --steps 220 --out wallpaper.png

# ink-on-paper look
python cli\drift.py --palette blossom --steps 300 --out ink.png
```

Renders are fast: ~3.5 s at 1280×720 defaults (2× supersampling), a minute or two
worst case at 1080p with heavy settings (single core, pure Python). Use
`--supersample 1` for a ~1.5× speedup at the cost of aliased thin strokes.

## Tests

```powershell
node tests\smoke.test.cjs
```

Boots the studio headlessly (stubbed DOM) and exercises every interactive path:
frames, palettes, presets, sliders, toggles, all keyboard shortcuts, buttons, and
the Render-2× offline renderer.

## Hosting on GitHub Pages

The studio is one self-contained HTML file, so it runs from `file://`, any static
host, or GitHub Pages with zero build step.

1. Push this repo to GitHub (default branch `main`).
2. Enable Pages once: **Settings → Pages → Source: GitHub Actions**.
3. The included workflow (`.github/workflows/pages.yml`) assembles a clean bundle
   (`index.html` + `samples/`) and deploys it on every push to `main`.
   Your site: `https://<user>.github.io/<repo>/`.

Prefer no Actions? Point Pages at branch `main`, folder `/ (root)` instead —
`index.html` already lives at the root.

Because the whole composition state lives in the URL hash, any artwork you tweak
is shareable as a direct link to the hosted site (`Copy link` button).