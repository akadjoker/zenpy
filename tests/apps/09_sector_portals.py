# Sector/portal renderer (Build-engine style): sectors with floor/ceiling heights,
# walls that are either solid or portals to a neighbour sector, per-column
# ytop/ybot clipping, near-plane clipping, a render queue of (sector, x0, x1),
# player movement across sectors with step-up and gravity. Original map.
# Headless: prints ASCII previews and FNV checksums.
import math

W = 80
H = 50
HFOV = 0.73 * H
VFOV = 0.2 * H
EYE = 6.0
DUCK = 2.5
HEAD = 1.0
KNEE = 2.0

class Wall:
    def __init__(self, x0, y0, x1, y1, nb):
        self.x0 = x0
        self.y0 = y0
        self.x1 = x1
        self.y1 = y1
        self.nb = nb

class Sector:
    def __init__(self, sid, floor, ceil, pts, nbs):
        self.id = sid
        self.floor = floor
        self.ceil = ceil
        self.walls = []
        n = len(pts)
        for i in range(n):
            a = pts[i]
            b = pts[(i + 1) % n]
            self.walls.append(Wall(a[0], a[1], b[0], b[1], nbs[i]))

# counter-clockwise polygons; nbs[i] = sector behind edge i (-1 = solid)
SECTORS = [
    Sector(0, 0.0, 20.0, [[0, 0], [16, 0], [16, 8], [16, 16], [0, 16]], [-1, 1, 2, -1, -1]),
    Sector(1, 2.0, 18.0, [[16, 0], [28, 0], [28, 8], [16, 8]], [-1, 3, -1, 0]),
    Sector(2, -2.0, 24.0, [[16, 8], [28, 8], [28, 20], [16, 20], [16, 16]], [-1, 4, -1, -1, 0]),
    Sector(3, 4.0, 14.0, [[28, 0], [40, 0], [40, 8], [28, 8]], [-1, -1, 4, 1]),
    Sector(4, 1.0, 30.0, [[28, 8], [40, 8], [40, 20], [28, 20]], [3, -1, -1, 2]),
]

def vxs(x0, y0, x1, y1):
    return x0 * y1 - x1 * y0

def side(px, py, x0, y0, x1, y1):
    return vxs(x1 - x0, y1 - y0, px - x0, py - y0)

def inside(sec, px, py):
    for w in sec.walls:
        if side(px, py, w.x0, w.y0, w.x1, w.y1) < 0:
            return False
    return True

def intersect(x1, y1, x2, y2, x3, y3, x4, y4):
    d = vxs(x1 - x2, y1 - y2, x3 - x4, y3 - y4)
    a = vxs(x1, y1, x2, y2)
    b = vxs(x3, y3, x4, y4)
    return [vxs(a, x1 - x2, b, x3 - x4) / d, vxs(a, y1 - y2, b, y3 - y4) / d]

def clampf(a, lo, hi):
    return min(max(a, lo), hi)

class Player:
    def __init__(self):
        self.x = 4.0
        self.y = 4.0
        self.z = EYE
        self.vz = 0.0
        self.angle = 0.3
        self.yaw = 0.0
        self.sector = 0

def shade(kind, z, sid):
    base = [40, 90, 140, 200, 240][kind]
    v = base - int(z * 6) + sid * 3
    return max(0, min(255, v))

def render(p, fb):
    ytop = [0] * W
    ybot = [H - 1] * W
    rendered = [0] * len(SECTORS)
    queue = [[p.sector, 0, W - 1]]
    head = 0
    pcos = math.cos(p.angle)
    psin = math.sin(p.angle)
    columns = 0
    portals = 0
    while head < len(queue) and head < 64:
        item = queue[head]
        head += 1
        sid = item[0]
        sx0 = item[1]
        sx1 = item[2]
        if rendered[sid] & 0x21:
            continue
        rendered[sid] += 1
        sec = SECTORS[sid]
        for w in sec.walls:
            vx1 = w.x0 - p.x
            vy1 = w.y0 - p.y
            vx2 = w.x1 - p.x
            vy2 = w.y1 - p.y
            tx1 = vx1 * psin - vy1 * pcos
            tz1 = vx1 * pcos + vy1 * psin
            tx2 = vx2 * psin - vy2 * pcos
            tz2 = vx2 * pcos + vy2 * psin
            if tz1 <= 0 and tz2 <= 0:
                continue
            if tz1 <= 0 or tz2 <= 0:
                nearz = 1e-4
                farz = 5.0
                nearside = 1e-5
                farside = 20.0
                i1 = intersect(tx1, tz1, tx2, tz2, -nearside, nearz, -farside, farz)
                i2 = intersect(tx1, tz1, tx2, tz2, nearside, nearz, farside, farz)
                if tz1 < nearz:
                    if i1[1] > 0:
                        tx1 = i1[0]
                        tz1 = i1[1]
                    else:
                        tx1 = i2[0]
                        tz1 = i2[1]
                if tz2 < nearz:
                    if i1[1] > 0:
                        tx2 = i1[0]
                        tz2 = i1[1]
                    else:
                        tx2 = i2[0]
                        tz2 = i2[1]
            xscale1 = HFOV / tz1
            yscale1 = VFOV / tz1
            x1 = W // 2 - int(tx1 * xscale1)
            xscale2 = HFOV / tz2
            yscale2 = VFOV / tz2
            x2 = W // 2 - int(tx2 * xscale2)
            if x1 >= x2 or x2 < sx0 or x1 > sx1:
                continue
            yceil = sec.ceil - p.z
            yfloor = sec.floor - p.z
            nyceil = 0.0
            nyfloor = 0.0
            nb = w.nb
            if nb >= 0:
                nyceil = SECTORS[nb].ceil - p.z
                nyfloor = SECTORS[nb].floor - p.z
            def yaw(y, z):
                return y + z * p.yaw
            y1a = H // 2 - int(yaw(yceil, tz1) * yscale1)
            y1b = H // 2 - int(yaw(yfloor, tz1) * yscale1)
            y2a = H // 2 - int(yaw(yceil, tz2) * yscale2)
            y2b = H // 2 - int(yaw(yfloor, tz2) * yscale2)
            ny1a = H // 2 - int(yaw(nyceil, tz1) * yscale1)
            ny1b = H // 2 - int(yaw(nyfloor, tz1) * yscale1)
            ny2a = H // 2 - int(yaw(nyceil, tz2) * yscale2)
            ny2b = H // 2 - int(yaw(nyfloor, tz2) * yscale2)
            beginx = max(x1, sx0)
            endx = min(x2, sx1)
            for x in range(beginx, endx + 1):
                columns += 1
                z = ((x - x1) * (tz2 - tz1) / (x2 - x1) + tz1) * 8
                ya = (x - x1) * (y2a - y1a) // (x2 - x1) + y1a
                cya = clampf(ya, ytop[x], ybot[x])
                yb = (x - x1) * (y2b - y1b) // (x2 - x1) + y1b
                cyb = clampf(yb, ytop[x], ybot[x])
                for y in range(ytop[x], cya):
                    fb[y * W + x] = shade(0, 0, sid)
                for y in range(cyb + 1, ybot[x] + 1):
                    fb[y * W + x] = shade(1, 0, sid)
                if nb >= 0:
                    nya = (x - x1) * (ny2a - ny1a) // (x2 - x1) + ny1a
                    cnya = clampf(nya, ytop[x], ybot[x])
                    nyb = (x - x1) * (ny2b - ny1b) // (x2 - x1) + ny1b
                    cnyb = clampf(nyb, ytop[x], ybot[x])
                    for y in range(cya, cnya):
                        fb[y * W + x] = shade(2, z, sid) if x != x1 and x != x2 else 0
                    ytop[x] = clampf(max(cya, cnya), ytop[x], H - 1)
                    for y in range(cnyb + 1, cyb + 1):
                        fb[y * W + x] = shade(3, z, sid) if x != x1 and x != x2 else 0
                    ybot[x] = clampf(min(cyb, cnyb), 0, ybot[x])
                else:
                    for y in range(cya, cyb + 1):
                        fb[y * W + x] = shade(4, z, sid) if x != x1 and x != x2 else 0
            if nb >= 0 and endx >= beginx and (head + 64 - len(queue)) > 0:
                queue.append([nb, beginx, endx])
                portals += 1
    return [columns, portals, len(queue)]

def find_sector(px, py, hint):
    if inside(SECTORS[hint], px, py):
        return hint
    for w in SECTORS[hint].walls:
        if w.nb >= 0 and inside(SECTORS[w.nb], px, py):
            return w.nb
    for s in SECTORS:
        if inside(s, px, py):
            return s.id
    return -1

def move(p, dist):
    nx = p.x + math.cos(p.angle) * dist
    ny = p.y + math.sin(p.angle) * dist
    sec = SECTORS[p.sector]
    for w in sec.walls:
        if side(nx, ny, w.x0, w.y0, w.x1, w.y1) < 0:
            if w.nb < 0:
                return False
            nbs = SECTORS[w.nb]
            hole_low = max(sec.floor, nbs.floor)
            hole_high = min(sec.ceil, nbs.ceil)
            if hole_high < p.z + HEAD or hole_low > p.z - EYE + KNEE:
                return False
    ns = find_sector(nx, ny, p.sector)
    if ns < 0:
        return False
    p.x = nx
    p.y = ny
    p.sector = ns
    return True

def gravity(p):
    sec = SECTORS[p.sector]
    target = sec.floor + EYE
    if p.z > target:
        p.vz -= 0.4
        p.z += p.vz
        if p.z < target:
            p.z = target
            p.vz = 0.0
    elif p.z < target:
        p.z = target
        p.vz = 0.0

RAMP = " .:-=+*#%@"
def ascii(fb):
    out = []
    for y in range(0, H, 4):
        out.append("".join([RAMP[fb[y * W + x] * 10 // 256] for x in range(0, W, 2)]))
    return out

def fnv(fb):
    h = 2166136261
    for v in fb:
        h = ((h ^ v) * 16777619) % 4294967296
    return h

p = Player()
WAYPOINTS = [[14, 4], [22, 4], [34, 4], [34, 14], [22, 14], [20, 18], [8, 12], [3, 3]]
frame = 0
blocked = 0
history = []
wp = 0
while wp < len(WAYPOINTS) and frame < 600:
    tx = WAYPOINTS[wp][0] + 0.5
    ty = WAYPOINTS[wp][1] + 0.5
    want = math.atan2(ty - p.y, tx - p.x)
    diff = (want - p.angle + math.pi) % (2 * math.pi) - math.pi
    if abs(diff) > 0.08:
        p.angle += 0.08 if diff > 0 else -0.08
    elif not move(p, 0.35):
        blocked += 1
        p.angle += 0.3
        move(p, 0.35)
    if (p.x - tx) ** 2 + (p.y - ty) ** 2 < 0.5:
        wp += 1
    p.yaw = clampf(0.4 * math.sin(frame * 0.05), -1.0, 1.0)
    gravity(p)
    fb = [0] * (W * H)
    stats = render(p, fb)
    frame += 1
    history.append([frame, p.sector, round(p.x, 3), round(p.y, 3), round(p.z, 3), fnv(fb)] + stats)
    if frame % 60 == 0:
        print("frame", frame, "sector", p.sector, "wp", wp)
        for ln in ascii(fb):
            print(ln)

for h in history[::12]:
    print(" ".join([str(v) for v in h]))
visited = sorted(set([h[1] for h in history]))
print("frames", frame, "waypoints", wp, "blocked", blocked, "visited", visited, "final", round(p.x, 4), round(p.y, 4), round(p.z, 4), round(p.angle, 4))
