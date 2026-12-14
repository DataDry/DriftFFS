# Drift — Flow Field Studio

Generative flow-field art in two flavors that share the same algorithm:

| | What | Where |
|---|---|---|
| 🎨 **Studio** | Interactive, zero-dependency web app. Tweak, animate, export PNGs. | `index.html` — just open it in a browser |
| ⌨️ **CLI** | Headless batch renderer for wallpapers, pure Python stdlib. | `cli/drift.py` |

**Try it live:** [driftffs.datadry.net](https://driftffs.datadry.net) · [GitHub Pages mirror](https://datadry.github.io/DriftFFS)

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
  while all UI is hidden (`H`), and an optional **FPS limit** (cap 15–240):
  artwork speed is time-based, so the cap changes smoothness and power draw —
  never how fast the piece flows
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

### Embedding in an `<iframe>`

Drift can run as a pure artwork view inside an iframe:

```html
<iframe src="https://datadry.github.io/DriftFFS/#seed=1337&embed=1"
        style="width:100%;height:480px;border:0" title="Drift flow-field art"></iframe>
```

- `#embed=1` forces the embed view (all chrome hidden); `#embed=0` forces the full UI even inside a frame.
- Inside an iframe the embed view turns on automatically — `#embed=0` is the escape hatch.
- Hotkeys are off in the embed view by default, so a stray keypress can't surprise visitors; `#keys=1` re-enables them inside the frame, `#keys=0` disables them everywhere.
- The restore hint is suppressed in the embed view, and `pushState` keeps both flags in the hash, so shared links preserve the mode.
- Neither hosting host sends `X-Frame-Options`, so embedding works from any origin.

**Screenshot vs Render 2×** — Screenshot saves the live canvas exactly as
displayed. Render 2× replays the live simulation step-for-step — same seed,
same noise field, same respawn stream, and the exact per-step field time
recorded while live — into a canvas at double pixel density.

- **devicePixelRatio = 2** (most modern laptops): the render is
  **bit-identical** to a screenshot — same pixels, everything the same. This
  holds whether the field is evolving or frozen, because the replay uses the
  recorded per-step times instead of a re-estimated clock.
- **Other pixel scales** (e.g. DPR 1): bit-identity across different
  resolutions is mathematically impossible. The render is the same artwork
  sampled 2× finer — same composition, smoother strokes.
- The two used to diverge (the offline path simulated in the wrong coordinate
  space and its fade rect inherited the last stroke's shadow, washing the
  canvas). Both are fixed; the defaults are configured so the identical case
  above holds out of the box.

While all UI is hidden, the only visible element is the *Press H to restore*
hint at the bottom: it fades in half a second after hiding, stays readable for
about four seconds, then leaves for good — hiding the UI means hidden. A thin
accent bar along its bottom edge drains across those seven seconds, so you can
see exactly when it will go away.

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

## Hosting

The studio is one self-contained HTML file, so it runs from `file://`, any static
host, or GitHub Pages with zero build step. It currently lives in two places that
stay in sync (the workflow redeploys on every push to `main`):

- **Primary:** <https://driftffs.datadry.net> — self-hosted.
- **Mirror:** <https://datadry.github.io/DriftFFS> — GitHub Pages, deployed by
  the bundled `.github/workflows/pages.yml` (`index.html` + `samples/` bundle).

To set the mirror up on a fork: push to `main`, then **Settings → Pages →
Source: GitHub Actions**. Prefer no Actions? Point Pages at branch `main`,
folder `/ (root)` instead — `index.html` already lives at the root.

Because the whole composition state lives in the URL hash, any artwork you tweak
is shareable as a direct link to the hosted site (`Copy link` button).