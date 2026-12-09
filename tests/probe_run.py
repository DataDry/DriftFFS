"""Instrument drift's splat path on the exact sample run to find where deposits go."""
import sys
sys.path.insert(0, "cli")
import drift

args = drift.build_parser().parse_args([
    "--seed", "1337", "--out", r"C:\Users\Aleksey\AppData\Local\Temp\opencode\probe_full.png",
])

stats = {"calls": 0, "in": 0, "out": 0, "samples": [], "max_energy": 0.0}
orig = drift._splat_add

def wrapped(buf, w, h, cx, cy, splat, weight, cr, cg, cb):
    stats["calls"] += 1
    if 0 <= cx < w and 0 <= cy < h:
        stats["in"] += 1
    else:
        stats["out"] += 1
    if len(stats["samples"]) < 6:
        stats["samples"].append((cx, cy, w, h, round(weight, 3)))
    if "buf" not in stats:
        stats["buf"] = buf
    orig(buf, w, h, cx, cy, splat, weight, cr, cg, cb)

drift._splat_add = wrapped
drift.render(args)
buf = stats["buf"]
print("splat calls:", stats["calls"], "in-bounds:", stats["in"], "out-of-bounds:", stats["out"])
print("first (cx, cy, w, h, weight):", stats["samples"])
nz = sum(1 for v in buf if v > 0.001)
print("buffer pixels with energy>0.001:", nz, "of", len(buf) // 3)
print("max channel energy:", max(buf))
top = sorted(range(len(buf)), key=buf.__getitem__, reverse=True)[:6]
print("top energies:", [round(buf[i], 3) for i in top])