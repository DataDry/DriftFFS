"""Pixel-level probe: decode a drift PNG (8-bit RGB, color type 2) with stdlib only."""
import sys, zlib, struct

def load(path):
    d = open(path, "rb").read()
    assert d[:8] == b"\x89PNG\r\n\x1a\n"
    pos = 8
    idat = b""
    w = h = None
    while pos < len(d):
        ln = struct.unpack(">I", d[pos:pos+4])[0]
        tag = d[pos+4:pos+8]
        data = d[pos+8:pos+8+ln]
        if tag == b"IHDR":
            w, h, bd, ct = struct.unpack(">IIBB", data[:10])
            assert bd == 8 and ct == 2, (bd, ct)
        elif tag == b"IDAT":
            idat += data
        pos += 12 + ln
    raw = zlib.decompress(idat)
    stride = w * 3
    out = bytearray(h * stride)
    prev = bytearray(stride)
    p = 0
    for y in range(h):
        f = raw[p]; p += 1
        line = bytearray(raw[p:p+stride]); p += stride
        if f == 1:
            for i in range(3, stride): line[i] = (line[i] + line[i-3]) & 255
        elif f == 2:
            for i in range(stride): line[i] = (line[i] + prev[i]) & 255
        elif f == 3:
            for i in range(stride):
                a = line[i-3] if i >= 3 else 0
                line[i] = (line[i] + ((a + prev[i]) >> 1)) & 255
        elif f == 4:
            for i in range(stride):
                a = line[i-3] if i >= 3 else 0
                b = prev[i]
                c = prev[i-3] if i >= 3 else 0
                pa, pb, pc = abs(b-c), abs(a-c), abs(a+b-2*c)
                pr = a if (pa <= pb and pa <= pc) else (b if pb <= pc else c)
                line[i] = (line[i] + pr) & 255
        out[y*stride:(y+1)*stride] = line
        prev = line
    return w, h, out

def px(out, w, x, y):
    i = (y*w + x)*3
    return out[i], out[i+1], out[i+2]

if __name__ == "__main__":
    path = sys.argv[1]
    w, h, out = load(path)
    print(f"{path}: {w}x{h}")
    print("corners:", px(out,w,0,0), px(out,w,w-1,0), px(out,w,0,h-1), px(out,w,w-1,h-1))
    print("center :", px(out,w,w//2,h//2))
    # first/last non-black column on the middle row
    row = h//2
    first = next((x for x in range(w) if px(out,w,x,row) != (0,0,0)), None)
    last = next((x for x in range(w-1,-1,-1) if px(out,w,x,row) != (0,0,0)), None)
    print(f"row {row}: first non-black x={first}, last non-black x={last}")
    # color census: how many pixels are 'colored' (channel spread > 12) vs near-white vs near-bg
    colored = white = 0
    for y in range(0, h, 3):
        for x in range(0, w, 3):
            r, g, b = px(out,w,x,y)
            mx, mn = max(r,g,b), min(r,g,b)
            if mx - mn > 12: colored += 1
            if mn > 200: white += 1
    total = (h//3)*(w//3)
    print(f"sampled {total}px: colored={colored} ({100*colored//total}%), near-white={white} ({100*white//total}%)")