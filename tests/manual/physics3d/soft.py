# soft.py: corpos moles por XPBD (geleia de tetraedros e pano), acoplados aos rigidos nos dois sentidos.
import math
from vmath import Vec3

TET_SPLIT = [[0, 1, 3, 7], [0, 3, 2, 7], [0, 2, 6, 7], [0, 6, 4, 7], [0, 4, 5, 7], [0, 5, 1, 7]]
VOL_ORDER = [[1, 3, 2], [0, 2, 3], [0, 3, 1], [0, 1, 2]]


class SoftBody:
    def __init__(self, kind):
        self.kind = kind
        self.id = -1
        self.name = ""
        self.x = []
        self.y = []
        self.z = []
        self.px = []
        self.py = []
        self.pz = []
        self.vx = []
        self.vy = []
        self.vz = []
        self.w = []
        self.dist = []           # [i, j, repouso, flexibilidade, pode_rasgar]
        self.tets = []           # [i, j, k, l, volume, flexibilidade]
        self.radius = 0.05
        self.friction = 0.4
        self.damping = 0.002
        self.tear_ratio = 0.0
        self.torn = 0
        self.self_hits = 0
        self.rigid_hits = 0
        self.self_collide = False
        self.grid_w = 0

    def add_particle(self, p, w):
        self.x.append(p.x)
        self.y.append(p.y)
        self.z.append(p.z)
        self.px.append(p.x)
        self.py.append(p.y)
        self.pz.append(p.z)
        self.vx.append(0.0)
        self.vy.append(0.0)
        self.vz.append(0.0)
        self.w.append(w)
        return len(self.x) - 1

    def count(self):
        return len(self.x)

    def position(self, i):
        return Vec3(self.x[i], self.y[i], self.z[i])

    def add_distance(self, i, j, compliance, tearable):
        dx = self.x[i] - self.x[j]
        dy = self.y[i] - self.y[j]
        dz = self.z[i] - self.z[j]
        self.dist.append([i, j, math.sqrt(dx * dx + dy * dy + dz * dz), compliance, tearable])

    def tet_volume(self, t):
        i = t[0]
        ax = self.x[t[1]] - self.x[i]
        ay = self.y[t[1]] - self.y[i]
        az = self.z[t[1]] - self.z[i]
        bx = self.x[t[2]] - self.x[i]
        by = self.y[t[2]] - self.y[i]
        bz = self.z[t[2]] - self.z[i]
        cx = self.x[t[3]] - self.x[i]
        cy = self.y[t[3]] - self.y[i]
        cz = self.z[t[3]] - self.z[i]
        return (ax * (by * cz - bz * cy) + ay * (bz * cx - bx * cz) + az * (bx * cy - by * cx)) / 6.0

    def total_volume(self):
        v = 0.0
        for t in self.tets:
            v += self.tet_volume(t)
        return v

    def aabb(self):
        return [Vec3(min(self.x) - self.radius, min(self.y) - self.radius, min(self.z) - self.radius),
                Vec3(max(self.x) + self.radius, max(self.y) + self.radius, max(self.z) + self.radius)]

    def center(self):
        n = len(self.x)
        sx = 0.0
        sy = 0.0
        sz = 0.0
        for i in range(n):
            sx += self.x[i]
            sy += self.y[i]
            sz += self.z[i]
        return Vec3(sx / n, sy / n, sz / n)

    def predict(self, h, g):
        for i in range(len(self.x)):
            self.px[i] = self.x[i]
            self.py[i] = self.y[i]
            self.pz[i] = self.z[i]
            if self.w[i] == 0.0:
                continue
            self.vx[i] += g.x * h
            self.vy[i] += g.y * h
            self.vz[i] += g.z * h
            self.x[i] += self.vx[i] * h
            self.y[i] += self.vy[i] * h
            self.z[i] += self.vz[i] * h

    def solve_distances(self, h):
        x = self.x
        y = self.y
        z = self.z
        w = self.w
        inv_h2 = 1.0 / (h * h)
        for c in self.dist:
            i = c[0]
            j = c[1]
            wsum = w[i] + w[j]
            if wsum == 0.0:
                continue
            dx = x[i] - x[j]
            dy = y[i] - y[j]
            dz = z[i] - z[j]
            l = math.sqrt(dx * dx + dy * dy + dz * dz)
            if l < 1e-9:
                continue
            alpha = c[3] * inv_h2
            s = -(l - c[2]) / (wsum + alpha) / l
            x[i] += dx * s * w[i]
            y[i] += dy * s * w[i]
            z[i] += dz * s * w[i]
            x[j] -= dx * s * w[j]
            y[j] -= dy * s * w[j]
            z[j] -= dz * s * w[j]

    def solve_volumes(self, h):
        x = self.x
        y = self.y
        z = self.z
        w = self.w
        inv_h2 = 1.0 / (h * h)
        for t in self.tets:
            grads = []
            wsum = 0.0
            for j in range(4):
                o = VOL_ORDER[j]
                a = t[o[0]]
                b = t[o[1]]
                c = t[o[2]]
                e1x = x[b] - x[a]
                e1y = y[b] - y[a]
                e1z = z[b] - z[a]
                e2x = x[c] - x[a]
                e2y = y[c] - y[a]
                e2z = z[c] - z[a]
                gx = (e1y * e2z - e1z * e2y) / 6.0
                gy = (e1z * e2x - e1x * e2z) / 6.0
                gz = (e1x * e2y - e1y * e2x) / 6.0
                grads.append([gx, gy, gz])
                wsum += w[t[j]] * (gx * gx + gy * gy + gz * gz)
            if wsum < 1e-12:
                continue
            alpha = t[5] * inv_h2
            cval = self.tet_volume(t) - t[4]
            s = -cval / (wsum + alpha)
            for j in range(4):
                p = t[j]
                g = grads[j]
                x[p] += g[0] * s * w[p]
                y[p] += g[1] * s * w[p]
                z[p] += g[2] * s * w[p]

    def tear(self):
        if self.tear_ratio <= 0.0:
            return 0
        keep = []
        n = 0
        for c in self.dist:
            if c[4]:
                dx = self.x[c[0]] - self.x[c[1]]
                dy = self.y[c[0]] - self.y[c[1]]
                dz = self.z[c[0]] - self.z[c[1]]
                if dx * dx + dy * dy + dz * dz > (c[2] * self.tear_ratio) * (c[2] * self.tear_ratio):
                    n += 1
                    continue
            keep.append(c)
        self.dist = keep
        self.torn += n
        return n

    def collide_rigid(self, bodies, h, dt):
        # empurra cada particula para fora dos rigidos e devolve o impulso contrario ao corpo
        r = self.radius
        hits = 0
        for b in bodies:
            tf = b.tf
            bb = b.shape.compute_aabb(tf)
            lo = bb[0]
            hi = bb[1]
            shape = b.shape
            for i in range(len(self.x)):
                wi = self.w[i]
                if wi == 0.0:
                    continue
                xi = self.x[i]
                yi = self.y[i]
                zi = self.z[i]
                if (xi + r < lo.x or xi - r > hi.x or yi + r < lo.y or yi - r > hi.y or zi + r < lo.z
                        or zi - r > hi.z):
                    continue
                p = Vec3(xi, yi, zi)
                sd = shape.signed_distance_local(tf.inv_apply(p))
                if sd[0] >= r:
                    continue
                pen = r - sd[0]
                n = tf.rotate(sd[1])
                arm = p - b.pos
                wb = 0.0
                if b.inv_mass > 0.0:
                    rn = arm.cross(n)
                    wb = b.inv_mass + rn.dot(b.inv_inertia_world * rn)
                lam = pen / (wi + wb)
                self.x[i] = xi + n.x * lam * wi
                self.y[i] = yi + n.y * lam * wi
                self.z[i] = zi + n.z * lam * wi
                if wb > 0.0:
                    # o corpo rigido nao se mexe nos sub-passos: o impulso reparte-se pelo passo inteiro
                    b.apply_impulse(n * (-lam / dt), arm)
                    b.wake()
                # atrito: tira parte do deslize em relacao a superficie
                vb = b.velocity_at(p) * h
                rx = (self.x[i] - self.px[i]) - vb.x
                ry = (self.y[i] - self.py[i]) - vb.y
                rz = (self.z[i] - self.pz[i]) - vb.z
                rn = rx * n.x + ry * n.y + rz * n.z
                tx = rx - n.x * rn
                ty = ry - n.y * rn
                tz = rz - n.z * rn
                self.x[i] -= tx * self.friction
                self.y[i] -= ty * self.friction
                self.z[i] -= tz * self.friction
                hits += 1
        self.rigid_hits += hits
        return hits

    def update_velocities(self, h):
        inv = 1.0 / h
        k = 1.0 - self.damping
        for i in range(len(self.x)):
            self.vx[i] = (self.x[i] - self.px[i]) * inv * k
            self.vy[i] = (self.y[i] - self.py[i]) * inv * k
            self.vz[i] = (self.z[i] - self.pz[i]) * inv * k

    def self_collision(self):
        # hash espacial com tuplos como chave; afasta particulas que nao sao vizinhas na grelha
        if not self.self_collide:
            return 0
        cell = self.radius * 2.0
        inv = 1.0 / cell
        grid = {}
        keys = []
        for i in range(len(self.x)):
            key = (int(math.floor(self.x[i] * inv)), int(math.floor(self.y[i] * inv)),
                   int(math.floor(self.z[i] * inv)))
            keys.append(key)
            if key in grid:
                grid[key].append(i)
            else:
                grid[key] = [i]
        gw = self.grid_w
        md = self.radius * 2.0
        hits = 0
        for i in range(len(self.x)):
            k = keys[i]
            ri = i // gw
            ci = i % gw
            for dx in [-1, 0, 1]:
                for dy in [-1, 0, 1]:
                    for dz in [-1, 0, 1]:
                        nk = (k[0] + dx, k[1] + dy, k[2] + dz)
                        if nk not in grid:
                            continue
                        for j in grid[nk]:
                            if j <= i:
                                continue
                            if abs(j // gw - ri) <= 2 and abs(j % gw - ci) <= 2:
                                continue
                            ex = self.x[j] - self.x[i]
                            ey = self.y[j] - self.y[i]
                            ez = self.z[j] - self.z[i]
                            d2 = ex * ex + ey * ey + ez * ez
                            if d2 >= md * md or d2 < 1e-12:
                                continue
                            d = math.sqrt(d2)
                            wsum = self.w[i] + self.w[j]
                            if wsum == 0.0:
                                continue
                            s = (md - d) / d / wsum
                            self.x[i] -= ex * s * self.w[i]
                            self.y[i] -= ey * s * self.w[i]
                            self.z[i] -= ez * s * self.w[i]
                            self.x[j] += ex * s * self.w[j]
                            self.y[j] += ey * s * self.w[j]
                            self.z[j] += ez * s * self.w[j]
                            hits += 1
        self.self_hits += hits
        return hits

    def to_dict(self):
        return {"kind": self.kind, "id": self.id, "name": self.name,
                "x": list(self.x), "y": list(self.y), "z": list(self.z),
                "vx": list(self.vx), "vy": list(self.vy), "vz": list(self.vz), "w": list(self.w),
                "dist": [list(c) for c in self.dist], "tets": [list(t) for t in self.tets],
                "radius": self.radius, "friction": self.friction, "damping": self.damping,
                "tear_ratio": self.tear_ratio, "torn": self.torn, "self_collide": self.self_collide,
                "grid_w": self.grid_w, "self_hits": self.self_hits, "rigid_hits": self.rigid_hits}


def soft_from_dict(d):
    s = SoftBody(d["kind"])
    s.id = d["id"]
    s.name = d["name"]
    s.x = list(d["x"])
    s.y = list(d["y"])
    s.z = list(d["z"])
    s.px = list(d["x"])
    s.py = list(d["y"])
    s.pz = list(d["z"])
    s.vx = list(d["vx"])
    s.vy = list(d["vy"])
    s.vz = list(d["vz"])
    s.w = list(d["w"])
    s.dist = [list(c) for c in d["dist"]]
    s.tets = [list(t) for t in d["tets"]]
    s.radius = d["radius"]
    s.friction = d["friction"]
    s.damping = d["damping"]
    s.tear_ratio = d["tear_ratio"]
    s.torn = d["torn"]
    s.self_collide = d["self_collide"]
    s.grid_w = d["grid_w"]
    s.self_hits = d["self_hits"]
    s.rigid_hits = d["rigid_hits"]
    return s


def make_jelly(origin, n, spacing, mass, compliance_edge, compliance_vol):
    s = SoftBody("jelly")
    m = n + 1
    total = m * m * m
    w = total / mass
    for k in range(m):
        for j in range(m):
            for i in range(m):
                s.add_particle(origin + Vec3(i * spacing, j * spacing, k * spacing), w)
    edges = {}
    for k in range(n):
        for j in range(n):
            for i in range(n):
                corners = []
                for c in range(8):
                    ci = i + (c & 1)
                    cj = j + ((c >> 1) & 1)
                    ck = k + ((c >> 2) & 1)
                    corners.append(ck * m * m + cj * m + ci)
                for tet in TET_SPLIT:
                    t = [corners[tet[0]], corners[tet[1]], corners[tet[2]], corners[tet[3]], 0.0, compliance_vol]
                    vol = s.tet_volume(t)
                    if vol < 0.0:
                        tmp = t[1]
                        t[1] = t[2]
                        t[2] = tmp
                        vol = -vol
                    t[4] = vol
                    s.tets.append(t)
                    for a in range(4):
                        for b in range(a + 1, 4):
                            key = (min(t[a], t[b]), max(t[a], t[b]))
                            edges[key] = True
    for key in sorted(edges):
        s.add_distance(key[0], key[1], compliance_edge, False)
    return s


def make_cloth(origin, nw, nh, spacing, mass, compliance, bend_compliance, pins, vertical=False):
    s = SoftBody("cloth")
    total = nw * nh
    w = total / mass
    for r in range(nh):
        for c in range(nw):
            idx = r * nw + c
            if vertical:
                off = Vec3(c * spacing, r * spacing, 0.0)
            else:
                off = Vec3(c * spacing, 0.0, r * spacing)
            s.add_particle(origin + off, 0.0 if idx in pins else w)
    for r in range(nh):
        for c in range(nw):
            i = r * nw + c
            if c + 1 < nw:
                s.add_distance(i, i + 1, compliance, True)
            if r + 1 < nh:
                s.add_distance(i, i + nw, compliance, True)
            if c + 1 < nw and r + 1 < nh:
                s.add_distance(i, i + nw + 1, compliance, True)
                s.add_distance(i + 1, i + nw, compliance, True)
            if c + 2 < nw:
                s.add_distance(i, i + 2, bend_compliance, True)
            if r + 2 < nh:
                s.add_distance(i, i + 2 * nw, bend_compliance, True)
    s.grid_w = nw
    s.radius = spacing * 0.35
    s.self_collide = True
    return s
