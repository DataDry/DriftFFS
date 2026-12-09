"""Crop a PNG region at native resolution (stdlib only) for vision inspection."""
import sys
sys.path.insert(0, "tests")
sys.path.insert(0, "cli")
from png_probe import load
import drift

src, dst, x0, y0, cw, ch = sys.argv[1], sys.argv[2], int(sys.argv[3]), int(sys.argv[4]), int(sys.argv[5]), int(sys.argv[6])
w, h, out = load(src)
x1, y1 = min(w, x0 + cw), min(h, y0 + ch)
rows = []
for y in range(y0, y1):
    rows.append(bytes(out[(y * w + x0) * 3:(y * w + x1) * 3]))
scan = b"".join(rows)
drift.write_png(dst, x1 - x0, y1 - y0, scan)
print(f"cropped {x1-x0}x{y1-y0} from ({x0},{y0}) -> {dst}")