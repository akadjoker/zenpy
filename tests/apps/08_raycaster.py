# Grid raycaster (DDA): textured walls, floor/ceiling casting, billboard sprites
# with a z-buffer, door animation and player movement with collision.
# Renders headless into a framebuffer; prints ASCII previews and checksums.
import math

W = 96
H = 60
TEX = 32

MAP = [
    "################",
    "#......#.......#",
    "#..22..#..3....#",
    "#..22..D.......#",
    "#......#...4...#",
    "###D####.......#",
    "#..............#",
    "#..5....##.##..#",
    "#.......#...#..#",
    "#..3....#...#..#",
    "#.......##D##..#",
    "#..............#",
    "#....2.....4...#",
    "#..............#",
    "#..............#",
    "################",
]
MW = len(MAP[0])
MH = len(MAP)
grid = [[0] * MW for _ in range(MH)]
doors = {}
for y in range(MH):
    for x in range(MW):
        ch = MAP[y][x]
        if ch == "#":
            grid[y][x] = 1
        elif ch == "D":
            grid[y][x] = 9
            doors[(x, y)] = 0.0
        elif ch.isdigit():
            grid[y][x] = int(ch)

def make_textures():
    texs = []
    for t in range(10):
        tex = [0] * (TEX * TEX)
        for y in range(TEX):
            for x in range(TEX):
                if t == 1:
                    brick = 1 if (y % 8 == 0 or (x + (y // 8) * 4) % 16 == 0) else 0
                    v = 60 if brick else 150 + ((x * 7 + y * 13) % 40)
                elif t == 2:
                    v = (x ^ y) * 8 % 256
                elif t == 3:
                    v = 255 if (x // 4 + y // 4) % 2 == 0 else 40
                elif t == 4:
                    dx = x - TEX // 2
                    dy = y - TEX // 2
                    v = int(127 + 127 * math.sin(math.sqrt(dx * dx + dy * dy) * 0.6))
                elif t == 5:
                    v = (x * 8) % 256
                elif t == 9:
                    v = 200 if x % 8 < 2 else 110
                else:
                    v = (y * 8) % 256
                tex[y * TEX + x] = v
        texs.append(tex)
    return texs

TEXS = make_textures()
FLOOR = [((x // 8 + y // 8) % 2) * 60 + 50 for y in range(TEX) for x in range(TEX)]
CEIL = [30 + (x * y) % 20 for y in range(TEX) for x in range(TEX)]

class Sprite:
    def __init__(self, x, y, kind):
        self.x = x
        self.y = y
        self.kind = kind
        self.dist = 0.0

SPRITES = [Sprite(3.5, 6.5, 0), Sprite(10.5, 2.5, 1), Sprite(12.5, 12.5, 0), Sprite(6.5, 11.5, 1), Sprite(10.5, 8.5, 0)]

def sprite_texel(kind, tx, ty):
    cx = tx - TEX // 2
    cy = ty - TEX // 2
    if kind == 0:
        return 230 if cx * cx + cy * cy < 120 else -1
    return 180 if abs(cx) + abs(cy) < 12 else -1

class Player:
    def __init__(self):
        self.x = 2.5
        self.y = 1.5
        self.dx = 1.0
        self.dy = 0.0
        self.px = 0.0
        self.py = 0.66
    def rotate(self, a):
        c = math.cos(a)
        s = math.sin(a)
        odx = self.dx
        self.dx = self.dx * c - self.dy * s
        self.dy = odx * s + self.dy * c
        opx = self.px
        self.px = self.px * c - self.py * s
        self.py = opx * s + self.py * c
    def move(self, step):
        nx = self.x + self.dx * step
        ny = self.y + self.dy * step
        if passable(int(nx), int(self.y)):
            self.x = nx
        if passable(int(self.x), int(ny)):
            self.y = ny

def passable(x, y):
    c = grid[y][x]
    if c == 0:
        return True
    if c == 9:
        return doors[(x, y)] > 0.9
    return False

def cast(p, fb, zbuf):
    hits = 0
    for x in range(W):
        cam = 2.0 * x / W - 1.0
        rdx = p.dx + p.px * cam
        rdy = p.dy + p.py * cam
        mx = int(p.x)
        my = int(p.y)
        ddx = abs(1.0 / rdx) if rdx != 0 else 1e30
        ddy = abs(1.0 / rdy) if rdy != 0 else 1e30
        if rdx < 0:
            sx = -1
            sdx = (p.x - mx) * ddx
        else:
            sx = 1
            sdx = (mx + 1.0 - p.x) * ddx
        if rdy < 0:
            sy = -1
            sdy = (p.y - my) * ddy
        else:
            sy = 1
            sdy = (my + 1.0 - p.y) * ddy
        side = 0
        cell = 0
        while True:
            if sdx < sdy:
                sdx += ddx
                mx += sx
                side = 0
            else:
                sdy += ddy
                my += sy
                side = 1
            cell = grid[my][mx]
            if cell == 9 and doors[(mx, my)] > 0.9:
                continue
            if cell > 0:
                break
        hits += 1
        if side == 0:
            dist = sdx - ddx
            wallx = p.y + dist * rdy
        else:
            dist = sdy - ddy
            wallx = p.x + dist * rdx
        wallx -= math.floor(wallx)
        zbuf[x] = dist
        lh = int(H / dist) if dist > 1e-6 else H * 100
        start = max(0, H // 2 - lh // 2)
        end = min(H - 1, H // 2 + lh // 2)
        tx = int(wallx * TEX)
        if (side == 0 and rdx > 0) or (side == 1 and rdy < 0):
            tx = TEX - tx - 1
        tex = TEXS[cell]
        stepf = TEX / lh
        tpos = (start - H / 2 + lh / 2) * stepf
        for y in range(start, end + 1):
            ty = int(tpos) & (TEX - 1)
            tpos += stepf
            v = tex[ty * TEX + tx]
            if side == 1:
                v = v >> 1
            fb[y * W + x] = v
    return hits

def floors(p, fb):
    for y in range(H // 2 + 1, H):
        rdx0 = p.dx - p.px
        rdy0 = p.dy - p.py
        rdx1 = p.dx + p.px
        rdy1 = p.dy + p.py
        row = y - H / 2
        rowd = (0.5 * H) / row
        fsx = rowd * (rdx1 - rdx0) / W
        fsy = rowd * (rdy1 - rdy0) / W
        fx = p.x + rowd * rdx0
        fy = p.y + rowd * rdy0
        for x in range(W):
            tx = int(TEX * (fx - math.floor(fx))) & (TEX - 1)
            ty = int(TEX * (fy - math.floor(fy))) & (TEX - 1)
            fx += fsx
            fy += fsy
            fb[y * W + x] = FLOOR[ty * TEX + tx]
            fb[(H - y - 1) * W + x] = CEIL[ty * TEX + tx]

def sprites(p, fb, zbuf):
    for s in SPRITES:
        s.dist = (p.x - s.x) ** 2 + (p.y - s.y) ** 2
    drawn = 0
    for s in sorted(SPRITES, key=lambda s: -s.dist):
        rx = s.x - p.x
        ry = s.y - p.y
        inv = 1.0 / (p.px * p.dy - p.dx * p.py)
        tx = inv * (p.dy * rx - p.dx * ry)
        ty = inv * (-p.py * rx + p.px * ry)
        if ty <= 0.1:
            continue
        sx = int((W / 2) * (1 + tx / ty))
        sh = abs(int(H / ty))
        y0 = max(0, H // 2 - sh // 2)
        y1 = min(H - 1, H // 2 + sh // 2)
        x0 = max(0, sx - sh // 2)
        x1 = min(W - 1, sx + sh // 2)
        for stripe in range(x0, x1 + 1):
            if ty >= zbuf[stripe]:
                continue
            texx = int((stripe - (sx - sh // 2)) * TEX / sh) if sh else 0
            for y in range(y0, y1 + 1):
                texy = int((y - H // 2 + sh // 2) * TEX / sh) if sh else 0
                v = sprite_texel(s.kind, texx & (TEX - 1), texy & (TEX - 1))
                if v >= 0:
                    fb[y * W + stripe] = v
                    drawn += 1
    return drawn

RAMP = " .:-=+*#%@"
def ascii(fb, every):
    lines = []
    for y in range(0, H, every * 2):
        row = []
        for x in range(0, W, every):
            row.append(RAMP[fb[y * W + x] * len(RAMP) // 256])
        lines.append("".join(row))
    return lines

def checksum(fb):
    h = 2166136261
    for v in fb:
        h = ((h ^ v) * 16777619) % 4294967296
    return h

p = Player()
script = [("f", 6), ("r", 4), ("f", 3), ("open", 0), ("f", 10), ("r", -3), ("f", 8), ("r", 6), ("f", 12), ("r", 2), ("f", 5)]
frame = 0
log = []
for cmd in script:
    kind = cmd[0]
    n = cmd[1]
    if kind == "open":
        for k in doors:
            doors[k] = 1.0
        continue
    for i in range(n):
        if kind == "f":
            p.move(0.25)
        else:
            p.rotate(0.1 if n > 0 else -0.1)
        fb = [0] * (W * H)
        zbuf = [0.0] * W
        floors(p, fb)
        hits = cast(p, fb, zbuf)
        dr = sprites(p, fb, zbuf)
        frame += 1
        log.append((frame, round(p.x, 3), round(p.y, 3), checksum(fb), dr, round(min(zbuf), 4)))
        if frame % 15 == 0:
            print("frame", frame)
            for ln in ascii(fb, 3):
                print(ln)

for e in log[::5]:
    print(" ".join([str(v) for v in e]))
print("frames", frame, "final", round(p.x, 4), round(p.y, 4), round(p.dx, 4), round(p.dy, 4))
