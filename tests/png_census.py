"""Categorize every pixel of a drift render: bg / dim trail / colored / white."""
import sys, collections
sys.path.insert(0, "tests")
from png_probe import load, px

path = sys.argv[1]
bg = tuple(int(sys.argv[2][i:i+2], 16) for i in (1, 3, 5)) if len(sys.argv) > 2 else (7, 9, 16)
w, h, out = load(path)
cats = collections.Counter()
spread_hist = collections.Counter()
examples = []
for y in range(h):
    for x in range(w):
        p = px(out, w, x, y)
        mx, mn = max(p), min(p)
        diff = max(p[i] - bg[i] for i in range(3))
        if mn > 200:
            cats["white"] += 1
            spread_hist[-1] += 1
        elif mx - mn > 12:
            cats["colored"] += 1
            spread_hist[mx - mn] += 1
            if len(examples) < 8:
                examples.append((x, y, p))
        elif diff > 4:
            cats["dim"] += 1
            spread_hist[mx - mn] += 1
        else:
            cats["bg"] += 1
total = w * h
print(path, f"{w}x{h}", dict(cats),
      f"pct: " + " ".join(f"{k}={100*v/total:.2f}%" for k, v in cats.items()))
print("spread hist (non-white, top):", spread_hist.most_common(10))
print("colored examples:", examples)