# from the vfx pack (vfx.py): effect frames as a field of light, painted into levels
import math

BAYER = [0, 8, 2, 10, 12, 4, 14, 6, 3, 11, 1, 9, 15, 7, 13, 5]

class Field:
    def __init__(self, w, h):
        self.w = w
        self.h = h
        self.v = [0.0] * (w * h)

    def vmax(self, x, y, val):
        if x < 0 or y < 0 or x >= self.w or y >= self.h:
            return
        i = y * self.w + x
        if val > self.v[i]:
            self.v[i] = val

def clamp(v, lo, hi):
    return lo if v < lo else (hi if v > hi else v)

def disc(fld, cx, cy, r, val, core=0.5):
    m = int(r) + 2
    for y in range(int(cy) - m, int(cy) + m + 1):
        for x in range(int(cx) - m, int(cx) + m + 1):
            dx = x + 0.5 - cx
            dy = y + 0.5 - cy
            d = math.sqrt(dx * dx + dy * dy) / max(0.01, r)
            if d < 1:
                k = 1.0 if d < core else 1.0 - 0.75 * (d - core) / (1 - core)
                fld.vmax(x, y, val * k)

def seg(fld, x0, y0, x1, y1, r0, r1, v0, v1):
    r = max(r0, r1) + 1
    dx = x1 - x0
    dy = y1 - y0
    ll = dx * dx + dy * dy
    for y in range(int(min(y0, y1) - r) - 1, int(max(y0, y1) + r) + 2):
        for x in range(int(min(x0, x1) - r) - 1, int(max(x0, x1) + r) + 2):
            px = x + 0.5 - x0
            py = y + 0.5 - y0
            t = 0.0
            if ll > 0.0001:
                t = clamp((px * dx + py * dy) / ll, 0.0, 1.0)
            ex = px - dx * t
            ey = py - dy * t
            rr = r0 + (r1 - r0) * t
            if rr <= 0:
                continue
            d = math.sqrt(ex * ex + ey * ey) / rr
            if d < 1:
                fld.vmax(x, y, (v0 + (v1 - v0) * t) * (1 - 0.45 * d * d))

def levels(fld, cuts, dither):
    w = fld.w
    h = fld.h
    lv = []
    for y in range(h):
        for x in range(w):
            v = fld.v[y * w + x]
            if v < cuts[0]:
                lv.append(-1)
                continue
            vd = v + ((BAYER[(y % 4) * 4 + x % 4] + 0.5) / 16 - 0.5) * dither
            k = 0
            for j in range(len(cuts)):
                if vd >= cuts[j]:
                    k = j
            lv.append(k)
    out = lv[:]
    for y in range(h):
        for x in range(w):
            i = y * w + x
            if lv[i] < 0:
                continue
            alone = True
            for oy in [-1, 0, 1]:
                for ox in [-1, 0, 1]:
                    if (ox != 0 or oy != 0) and 0 <= x + ox < w and 0 <= y + oy < h and lv[i + oy * w + ox] >= 0:
                        alone = False
            if alone:
                out[i] = -1
    return out

def run():
    check = 0
    for frame in range(200):
        f = Field(64, 64)
        t = (frame % 60) / 60.0
        disc(f, 32, 32, 6 + 20 * t, 1.0 - 0.5 * t)
        for k in range(8):
            a = k * 0.785398 + t * 3.0
            seg(f, 32, 32, 32 + math.cos(a) * 28, 32 + math.sin(a) * 28, 4, 1, 0.9, 0.2)
        lv = levels(f, [0.12, 0.3, 0.5, 0.72, 0.9], 0.18)
        for v in lv:
            check = (check * 31 + v + 2) % 1000000007
    print(check)

run()
