# from the dungeon pack (dungeon_tiles.py): tiles made pixel by pixel, a hash noise, a normal and a shade per pixel
import math

LIGHT = [-0.45, -0.55, 0.70]
RAMP = [0x1d1620, 0x30252f, 0x463942, 0x605054, 0x7f6d6a]

def norm(x, y, z):
    l = math.sqrt(x * x + y * y + z * z)
    return [x / l, y / l, z / l]

def dot(n):
    return n[0] * LIGHT[0] + n[1] * LIGHT[1] + n[2] * LIGHT[2]

def hash3(i, j, s):
    h = (i * 73856093) ^ (j * 19349663) ^ (s * 83492791)
    h = (h ^ (h >> 13)) & 0x7fffffff
    return (h % 1000) / 1000.0

def noise(x, y, s):
    i = int(math.floor(x))
    j = int(math.floor(y))
    fx = x - i
    fy = y - j
    fx = fx * fx * (3 - 2 * fx)
    fy = fy * fy * (3 - 2 * fy)
    a = hash3(i, j, s)
    b = hash3(i + 1, j, s)
    c = hash3(i, j + 1, s)
    d = hash3(i + 1, j + 1, s)
    return (a + (b - a) * fx) * (1 - fy) + (c + (d - c) * fx) * fy

def fbm(x, y, octaves, s):
    v = 0.0
    amp = 0.5
    for o in range(octaves):
        v += noise(x, y, s + o) * amp
        x *= 2.0
        y *= 2.0
        amp *= 0.5
    return v

class Tile:
    def __init__(self):
        self.col = {}
        self.nrm = []

    def px(self, x, y, color, n):
        self.col[y * 16 + x] = color
        self.nrm.append((int((n[0] * 0.5 + 0.5) * 255) << 16) | (int((-n[1] * 0.5 + 0.5) * 255) << 8) | int((n[2] * 0.5 + 0.5) * 255))

def floor_tile(seed):
    t = Tile()
    for y in range(16):
        for x in range(16):
            h0 = fbm(x / 5.0, y / 5.0, 2, seed)
            nx = -(fbm((x + 1) / 5.0, y / 5.0, 2, seed) - h0) * 0.8
            ny = -(fbm(x / 5.0, (y + 1) / 5.0, 2, seed) - h0) * 0.8
            n = norm(nx, ny, 1)
            v = 1.6 + dot(n) * 1.4 + fbm(x / 4.5, y / 4.5, 2, seed + 9) * 0.85
            i = int(math.floor(v + 0.5))
            t.px(x, y, RAMP[max(0, min(len(RAMP) - 1, i))], n)
    return t

def run():
    check = 0
    for k in range(400):
        t = floor_tile(k * 13)
        for i in range(256):
            check = (check * 31 + t.col[i] + t.nrm[i]) % 1000000007
    print(check)

run()
