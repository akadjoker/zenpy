import math
import os

# Soft bodies and 3D physics, headless: XPBD in 2D (pressure blobs, lattice crates, a rope, ground polyline, pegs,
# body against body), and in 3D (cloth with bending, wind and tearing, a tetrahedral jelly that keeps its volume,
# rigid boxes with quaternions and impulses, a chain of ball joints). Same output in CPython and zen.

FRAMES = int(os.getenv("SOFT_FRAMES") or "240")
EVERY = int(os.getenv("SOFT_EVERY") or "40")


def fmt(x):
    # -0.0 and 0.0 print the same; tiny values are noise of the last bit in neither interpreter, but keep it readable
    if x == 0.0:
        return "0.000000"
    return "%.6f" % x


# ------------------------------------------------------------------ 2D vectors

class V2:
    def __init__(self, x, y):
        self.x = x
        self.y = y

    def __add__(self, o):
        return V2(self.x + o.x, self.y + o.y)

    def __sub__(self, o):
        return V2(self.x - o.x, self.y - o.y)

    def __mul__(self, s):
        return V2(self.x * s, self.y * s)

    def __rmul__(self, s):
        return V2(self.x * s, self.y * s)

    def __truediv__(self, s):
        return V2(self.x / s, self.y / s)

    def __neg__(self):
        return V2(-self.x, -self.y)

    def __eq__(self, o):
        return isinstance(o, V2) and self.x == o.x and self.y == o.y

    def __hash__(self):
        return hash((self.x, self.y))

    def __repr__(self):
        return "V2(%s, %s)" % (fmt(self.x), fmt(self.y))

    def dot(self, o):
        return self.x * o.x + self.y * o.y

    def cross(self, o):
        return self.x * o.y - self.y * o.x

    def length(self):
        return math.sqrt(self.x * self.x + self.y * self.y)

    def length_sq(self):
        return self.x * self.x + self.y * self.y

    def perp(self):
        return V2(-self.y, self.x)


ZERO2 = V2(0.0, 0.0)

BLOB = "blob"
CRATE = "crate"
ROPE = "rope"


class Body2:
    def __init__(self, kind, first):
        self.kind = kind
        self.first = first
        self.count = 0
        self.outline = []
        self.rest_area = 0.0
        self.pressure = 1.0
        self.area_compliance = 0.0
        self.box = [0.0, 0.0, 0.0, 0.0]
        self.friction = -1.0


class Soft2:
    def __init__(self):
        self.pos = []
        self.prev = []
        self.vel = []
        self.w = []
        self.owner = []
        self.ca = []
        self.cb = []
        self.crest = []
        self.ccomp = []
        self.bodies = []
        self.ground = []
        self.pegs = []
        self.gravity = V2(0.0, -9.81)
        self.substeps = 8
        self.radius = 0.06
        self.friction = 0.5
        self.body_friction = 0.2
        self.contacts = 0
        self.body_contacts = 0

    def particle(self, p, w, owner):
        self.pos.append(p)
        self.prev.append(p)
        self.vel.append(ZERO2)
        self.w.append(w)
        self.owner.append(owner)
        return len(self.pos) - 1

    def link(self, a, b, compliance):
        self.ca.append(a)
        self.cb.append(b)
        self.crest.append((self.pos[a] - self.pos[b]).length())
        self.ccomp.append(compliance)

    def area(self, b):
        a = 0.0
        o = b.outline
        n = len(o)
        for k in range(n):
            a += self.pos[o[k]].cross(self.pos[o[(k + 1) % n]])
        return a * 0.5

    def blob(self, c, r, n, mass, pressure):
        b = Body2(BLOB, len(self.pos))
        bid = len(self.bodies)
        w = n / mass
        for k in range(n):
            a = k * 2.0 * math.pi / n
            self.particle(c + V2(math.cos(a), math.sin(a)) * r, w, bid)
        b.count = n
        b.outline = [b.first + k for k in range(n)]
        for k in range(n):
            self.link(b.first + k, b.first + (k + 1) % n, 0.0)
            self.link(b.first + k, b.first + (k + 2) % n, 0.0005)
        b.pressure = pressure
        b.area_compliance = 0.0001
        self.bodies.append(b)
        b.rest_area = self.area(b)
        return b

    def crate(self, lo, cols, rows, size, mass):
        b = Body2(CRATE, len(self.pos))
        bid = len(self.bodies)
        w = (cols + 1) * (rows + 1) / mass
        for j in range(rows + 1):
            for i in range(cols + 1):
                self.particle(lo + V2(i * size, j * size), w, bid)
        b.count = (cols + 1) * (rows + 1)

        def at(i, j):
            return b.first + j * (cols + 1) + i

        for j in range(rows + 1):
            for i in range(cols + 1):
                if i < cols:
                    self.link(at(i, j), at(i + 1, j), 0.0)
                if j < rows:
                    self.link(at(i, j), at(i, j + 1), 0.0)
                if i < cols and j < rows:
                    self.link(at(i, j), at(i + 1, j + 1), 0.00001)
                    self.link(at(i + 1, j), at(i, j + 1), 0.00001)
        outline = [at(i, 0) for i in range(cols + 1)]
        outline += [at(cols, j) for j in range(1, rows + 1)]
        outline += [at(i, rows) for i in range(cols - 1, -1, -1)]
        outline += [at(0, j) for j in range(rows - 1, 0, -1)]
        b.outline = outline
        b.pressure = 0.0
        b.friction = 0.8
        self.bodies.append(b)
        b.rest_area = self.area(b)
        return b

    def rope(self, a, b_end, n, mass, pin_first):
        b = Body2(ROPE, len(self.pos))
        bid = len(self.bodies)
        w = n / mass
        for k in range(n):
            t = k / (n - 1.0)
            self.particle(a + (b_end - a) * t, 0.0 if (pin_first and k == 0) else w, bid)
        b.count = n
        for k in range(n - 1):
            self.link(b.first + k, b.first + k + 1, 0.0)
        b.pressure = 0.0
        self.bodies.append(b)
        return b

    def step(self, dt):
        self.contacts = 0
        self.body_contacts = 0
        h = dt / self.substeps
        ih2 = 1.0 / (h * h)
        n = len(self.pos)
        for s in range(self.substeps):
            for i in range(n):
                if self.w[i] == 0.0:
                    continue
                self.vel[i] = (self.vel[i] + self.gravity * h) * 0.9995
                self.prev[i] = self.pos[i]
                self.pos[i] = self.pos[i] + self.vel[i] * h
            for k in range(len(self.ca)):
                a = self.ca[k]
                b = self.cb[k]
                w = self.w[a] + self.w[b]
                if w == 0.0:
                    continue
                d = self.pos[a] - self.pos[b]
                ln = d.length()
                if ln < 1e-9:
                    continue
                corr = -(ln - self.crest[k]) / (w + self.ccomp[k] * ih2)
                nn = d / ln
                self.pos[a] = self.pos[a] + nn * (corr * self.w[a])
                self.pos[b] = self.pos[b] - nn * (corr * self.w[b])
            for body in self.bodies:
                if body.pressure > 0.0:
                    self.keep_area(body, ih2)
            self.collide_world()
            self.collide_bodies()
            inv = 1.0 / h
            for i in range(n):
                if self.w[i] > 0.0:
                    self.vel[i] = (self.pos[i] - self.prev[i]) * inv

    def keep_area(self, b, ih2):
        o = b.outline
        n = len(o)
        grads = []
        wsum = 0.0
        for k in range(n):
            g = (self.pos[o[(k + 1) % n]] - self.pos[o[(k + n - 1) % n]]).perp() * -0.5
            grads.append(g)
            wsum += self.w[o[k]] * g.length_sq()
        if wsum == 0.0:
            return
        c = self.area(b) - b.rest_area * b.pressure
        s = -c / (wsum + b.area_compliance * ih2)
        for k in range(n):
            self.pos[o[k]] = self.pos[o[k]] + grads[k] * (s * self.w[o[k]])

    def collide_world(self):
        r = self.radius
        for i in range(len(self.pos)):
            if self.w[i] == 0.0:
                continue
            p = self.pos[i]
            ow = self.owner[i]
            fr = self.bodies[ow].friction if ow >= 0 and self.bodies[ow].friction >= 0.0 else self.friction
            for k in range(len(self.ground) - 1):
                a = self.ground[k]
                b = self.ground[k + 1]
                if p.x < min(a.x, b.x) - 1.0 or p.x > max(a.x, b.x) + 1.0:
                    continue
                ab = b - a
                t = (p - a).dot(ab) / ab.length_sq()
                if t < 0.0 or t > 1.0:
                    continue
                q = a + ab * t
                nrm = ab.perp() / ab.length()
                d = (p - q).dot(nrm)
                if d >= r or d < -0.5:
                    continue
                p = p + nrm * (r - d)
                self.contacts += 1
                moved = p - self.prev[i]
                tang = moved - nrm * moved.dot(nrm)
                p = p - tang * fr
            for peg in self.pegs:
                c = peg[0]
                R = peg[1]
                d = p - c
                ln = d.length()
                if ln >= R + r or ln < 1e-9:
                    continue
                p = c + d * ((R + r) / ln)
                self.contacts += 1
            if p.x < -12.0:
                p = V2(-12.0, p.y)
            elif p.x > 12.0:
                p = V2(12.0, p.y)
            self.pos[i] = p

    def bounds(self, b):
        o = b.outline
        x0 = y0 = 1e30
        x1 = y1 = -1e30
        for k in o:
            p = self.pos[k]
            x0 = min(x0, p.x)
            y0 = min(y0, p.y)
            x1 = max(x1, p.x)
            y1 = max(y1, p.y)
        b.box = [x0, y0, x1, y1]

    def inside(self, o, p):
        hit = False
        n = len(o)
        j = n - 1
        for i in range(n):
            a = self.pos[o[i]]
            b = self.pos[o[j]]
            if (a.y > p.y) != (b.y > p.y):
                x = (b.x - a.x) * (p.y - a.y) / (b.y - a.y) + a.x
                if p.x < x:
                    hit = not hit
            j = i
        return hit

    def push_out(self, o, i):
        """move particle i out of the outline o through the nearest edge; the edge moves back by its share"""
        p = self.pos[i]
        best = 1e30
        best_k = -1
        best_t = 0.0
        best_q = p
        n = len(o)
        for k in range(n):
            a = self.pos[o[k]]
            b = self.pos[o[(k + 1) % n]]
            ab = b - a
            ll = ab.length_sq()
            t = 0.0 if ll == 0.0 else max(0.0, min(1.0, (p - a).dot(ab) / ll))
            q = a + ab * t
            d = (p - q).length_sq()
            if d < best:
                best = d
                best_k = k
                best_t = t
                best_q = q
        if best_k < 0:
            return
        ia = o[best_k]
        ib = o[(best_k + 1) % n]
        wa = self.w[ia] * (1.0 - best_t)
        wb = self.w[ib] * best_t
        wp = self.w[i]
        tot = wp + wa + wb
        if tot == 0.0:
            return
        delta = best_q - p
        self.pos[i] = p + delta * (wp / tot)
        self.pos[ia] = self.pos[ia] - delta * (wa / tot)
        self.pos[ib] = self.pos[ib] - delta * (wb / tot)
        moved = self.pos[i] - self.prev[i]
        self.pos[i] = self.pos[i] - moved * self.body_friction * 0.1
        self.body_contacts += 1

    def collide_bodies(self):
        solids = [b for b in self.bodies if b.outline]
        for b in solids:
            self.bounds(b)
        for bi in range(len(self.bodies)):
            body = self.bodies[bi]
            for other in solids:
                if other is body:
                    continue
                x0, y0, x1, y1 = other.box
                for i in range(body.first, body.first + body.count):
                    p = self.pos[i]
                    if p.x < x0 or p.x > x1 or p.y < y0 or p.y > y1:
                        continue
                    if self.inside(other.outline, p):
                        self.push_out(other.outline, i)

    def centre(self, b):
        c = ZERO2
        for i in range(b.first, b.first + b.count):
            c = c + self.pos[i]
        return c / b.count

    def energy(self):
        e = 0.0
        for i in range(len(self.pos)):
            if self.w[i] > 0.0:
                m = 1.0 / self.w[i]
                e += 0.5 * m * self.vel[i].length_sq() + m * 9.81 * self.pos[i].y
        return e


def scene2d():
    s = Soft2()
    s.ground = [V2(-12.0, 2.0), V2(-6.0, 0.0), V2(0.0, -0.5), V2(5.0, 0.0), V2(12.0, 3.0)]
    s.pegs = [[V2(-2.0, 3.0), 0.4], [V2(2.5, 4.0), 0.3]]
    s.blob(V2(-3.0, 6.0), 1.0, 16, 2.0, 1.0)
    s.blob(V2(-1.2, 9.0), 0.7, 12, 1.0, 1.2)
    s.blob(V2(1.0, 7.0), 0.8, 14, 1.5, 0.9)
    s.crate(V2(2.0, 1.5), 3, 2, 0.4, 3.0)
    s.crate(V2(-5.5, 4.0), 2, 2, 0.5, 2.0)
    s.rope(V2(6.0, 8.0), V2(9.0, 8.0), 12, 0.6, True)
    return s


def report2d(frame, s):
    out = ["2d %d contacts %d body %d energy %s" % (frame, s.contacts, s.body_contacts, fmt(s.energy()))]
    for k in range(len(s.bodies)):
        b = s.bodies[k]
        c = s.centre(b)
        extra = ""
        if b.outline:
            extra = " area %s/%s" % (fmt(s.area(b)), fmt(b.rest_area))
        out.append("  %s%d at %r%s" % (b.kind, k, c, extra))
    return out


# ------------------------------------------------------------------ 3D vectors and quaternions

class V3:
    def __init__(self, x, y, z):
        self.x = x
        self.y = y
        self.z = z

    def __add__(self, o):
        return V3(self.x + o.x, self.y + o.y, self.z + o.z)

    def __sub__(self, o):
        return V3(self.x - o.x, self.y - o.y, self.z - o.z)

    def __mul__(self, s):
        return V3(self.x * s, self.y * s, self.z * s)

    def __rmul__(self, s):
        return V3(self.x * s, self.y * s, self.z * s)

    def __truediv__(self, s):
        return V3(self.x / s, self.y / s, self.z / s)

    def __neg__(self):
        return V3(-self.x, -self.y, -self.z)

    def __repr__(self):
        return "(%s %s %s)" % (fmt(self.x), fmt(self.y), fmt(self.z))

    def dot(self, o):
        return self.x * o.x + self.y * o.y + self.z * o.z

    def cross(self, o):
        return V3(self.y * o.z - self.z * o.y, self.z * o.x - self.x * o.z, self.x * o.y - self.y * o.x)

    def length(self):
        return math.sqrt(self.dot(self))

    def normalized(self):
        ln = self.length()
        if ln < 1e-12:
            return V3(0.0, 0.0, 0.0)
        return self / ln


ZERO3 = V3(0.0, 0.0, 0.0)


class Quat:
    def __init__(self, w, x, y, z):
        self.w = w
        self.x = x
        self.y = y
        self.z = z

    def __mul__(self, o):
        return Quat(self.w * o.w - self.x * o.x - self.y * o.y - self.z * o.z,
                    self.w * o.x + self.x * o.w + self.y * o.z - self.z * o.y,
                    self.w * o.y - self.x * o.z + self.y * o.w + self.z * o.x,
                    self.w * o.z + self.x * o.y - self.y * o.x + self.z * o.w)

    def normalized(self):
        n = math.sqrt(self.w * self.w + self.x * self.x + self.y * self.y + self.z * self.z)
        return Quat(self.w / n, self.x / n, self.y / n, self.z / n)

    def conj(self):
        return Quat(self.w, -self.x, -self.y, -self.z)

    def rotate(self, v):
        q = Quat(0.0, v.x, v.y, v.z)
        r = self * q * self.conj()
        return V3(r.x, r.y, r.z)

    def integrate(self, omega, dt):
        dq = Quat(0.0, omega.x, omega.y, omega.z) * self
        return Quat(self.w + 0.5 * dt * dq.w, self.x + 0.5 * dt * dq.x, self.y + 0.5 * dt * dq.y,
                    self.z + 0.5 * dt * dq.z).normalized()


def axis_angle(axis, angle):
    a = axis.normalized()
    s = math.sin(angle * 0.5)
    return Quat(math.cos(angle * 0.5), a.x * s, a.y * s, a.z * s)


# ------------------------------------------------------------------ 3D particles: cloth and tetrahedral jelly

class Soft3:
    def __init__(self):
        self.pos = []
        self.prev = []
        self.vel = []
        self.w = []
        self.links = []          # [a, b, rest, compliance, alive]
        self.tets = []           # [a, b, c, d, rest_volume, compliance]
        self.tris = []           # cloth triangles for wind
        self.gravity = V3(0.0, -9.81, 0.0)
        self.wind = V3(2.0, 0.0, 1.0)
        self.substeps = 6
        self.tear_ratio = 1.6
        self.torn = 0
        self.floor_hits = 0

    def particle(self, p, w):
        self.pos.append(p)
        self.prev.append(p)
        self.vel.append(ZERO3)
        self.w.append(w)
        return len(self.pos) - 1

    def link(self, a, b, compliance):
        self.links.append([a, b, (self.pos[a] - self.pos[b]).length(), compliance, True])

    def cloth(self, origin, nx, ny, size):
        first = len(self.pos)
        for j in range(ny):
            for i in range(nx):
                pinned = j == ny - 1 and (i == 0 or i == nx - 1 or i == nx // 2)
                self.particle(origin + V3(i * size, -0.0 * j, -j * size) + V3(0.0, j * size, j * size), 0.0 if pinned else 1.0)

        def at(i, j):
            return first + j * nx + i

        for j in range(ny):
            for i in range(nx):
                if i + 1 < nx:
                    self.link(at(i, j), at(i + 1, j), 0.0)
                if j + 1 < ny:
                    self.link(at(i, j), at(i, j + 1), 0.0)
                if i + 2 < nx:
                    self.link(at(i, j), at(i + 2, j), 0.01)    # bending
                if j + 2 < ny:
                    self.link(at(i, j), at(i, j + 2), 0.01)
                if i + 1 < nx and j + 1 < ny:
                    self.link(at(i, j), at(i + 1, j + 1), 0.001)
                    self.tris.append([at(i, j), at(i + 1, j), at(i, j + 1)])
                    self.tris.append([at(i + 1, j), at(i + 1, j + 1), at(i, j + 1)])
        return first

    def volume(self, t):
        p0 = self.pos[t[0]]
        return (self.pos[t[1]] - p0).cross(self.pos[t[2]] - p0).dot(self.pos[t[3]] - p0) / 6.0

    def jelly(self, c, size):
        """a cube of 8 corners and a centre, cut into tetrahedra"""
        first = len(self.pos)
        corners = []
        for k in range(8):
            corners.append(self.particle(c + V3(size * ((k & 1) * 2 - 1), size * (((k >> 1) & 1) * 2 - 1),
                                                size * (((k >> 2) & 1) * 2 - 1)) * 0.5, 2.0))
        mid = self.particle(c, 2.0)
        for i in range(8):
            for j in range(i + 1, 8):
                self.link(corners[i], corners[j], 0.0002)
            self.link(corners[i], mid, 0.0002)
        faces = [[0, 1, 3, 2], [4, 6, 7, 5], [0, 4, 5, 1], [2, 3, 7, 6], [0, 2, 6, 4], [1, 5, 7, 3]]
        for f in faces:
            a, b, cc, d = f
            for tri in ([a, b, cc], [a, cc, d]):
                t = [corners[tri[0]], corners[tri[1]], corners[tri[2]], mid, 0.0, 0.0001]
                v = self.volume(t)
                if v < 0.0:
                    t[1], t[2] = t[2], t[1]
                    v = -v
                t[4] = v
                self.tets.append(t)
        return first

    def step(self, dt):
        self.floor_hits = 0
        h = dt / self.substeps
        ih2 = 1.0 / (h * h)
        n = len(self.pos)
        for s in range(self.substeps):
            for i in range(n):
                if self.w[i] == 0.0:
                    continue
                self.vel[i] = self.vel[i] + self.gravity * h
                self.prev[i] = self.pos[i]
                self.pos[i] = self.pos[i] + self.vel[i] * h
            self.aero(h)
            for L in self.links:
                if not L[4]:
                    continue
                a = L[0]
                b = L[1]
                w = self.w[a] + self.w[b]
                if w == 0.0:
                    continue
                d = self.pos[a] - self.pos[b]
                ln = d.length()
                if ln < 1e-12:
                    continue
                corr = -(ln - L[2]) / (w + L[3] * ih2)
                nn = d / ln
                self.pos[a] = self.pos[a] + nn * (corr * self.w[a])
                self.pos[b] = self.pos[b] - nn * (corr * self.w[b])
            for t in self.tets:
                self.solve_volume(t, ih2)
            for i in range(n):
                p = self.pos[i]
                if p.y < 0.0 and self.w[i] > 0.0:
                    moved = p - self.prev[i]
                    self.pos[i] = V3(p.x - moved.x * 0.4, 0.0, p.z - moved.z * 0.4)
                    self.floor_hits += 1
            inv = 1.0 / h
            for i in range(n):
                if self.w[i] > 0.0:
                    self.vel[i] = (self.pos[i] - self.prev[i]) * inv
        self.tear()

    def solve_volume(self, t, ih2):
        p0 = self.pos[t[0]]
        p1 = self.pos[t[1]]
        p2 = self.pos[t[2]]
        p3 = self.pos[t[3]]
        grads = [(p3 - p1).cross(p2 - p1) * (1.0 / 6.0), (p2 - p0).cross(p3 - p0) * (1.0 / 6.0),
                 (p3 - p0).cross(p1 - p0) * (1.0 / 6.0), (p1 - p0).cross(p2 - p0) * (1.0 / 6.0)]
        wsum = 0.0
        for k in range(4):
            wsum += self.w[t[k]] * grads[k].dot(grads[k])
        if wsum == 0.0:
            return
        c = self.volume(t) - t[4]
        lam = -c / (wsum + t[5] * ih2)
        for k in range(4):
            self.pos[t[k]] = self.pos[t[k]] + grads[k] * (lam * self.w[t[k]])

    def aero(self, h):
        for tri in self.tris:
            a, b, c = tri
            n = (self.pos[b] - self.pos[a]).cross(self.pos[c] - self.pos[a])
            v = (self.vel[a] + self.vel[b] + self.vel[c]) / 3.0
            rel = self.wind - v
            f = n * (n.normalized().dot(rel) * 0.02 * h)
            for k in tri:
                if self.w[k] > 0.0:
                    self.vel[k] = self.vel[k] + f * self.w[k]

    def tear(self):
        for L in self.links:
            if L[4] and L[3] == 0.0:
                ln = (self.pos[L[0]] - self.pos[L[1]]).length()
                if ln > L[2] * self.tear_ratio:
                    L[4] = False
                    self.torn += 1

    def centre(self, first, count):
        c = ZERO3
        for i in range(first, first + count):
            c = c + self.pos[i]
        return c / count

    def total_volume(self):
        v = 0.0
        for t in self.tets:
            v += self.volume(t)
        return v


# ------------------------------------------------------------------ 3D rigid boxes with impulses, and a joint chain

class Box:
    def __init__(self, name, pos, half, mass):
        self.name = name
        self.pos = pos
        self.half = half
        self.vel = ZERO3
        self.omega = ZERO3
        self.rot = Quat(1.0, 0.0, 0.0, 0.0)
        self.inv_mass = 0.0 if mass == 0.0 else 1.0 / mass
        hx = half.x * 2.0
        hy = half.y * 2.0
        hz = half.z * 2.0
        if mass == 0.0:
            self.inv_inertia = V3(0.0, 0.0, 0.0)
        else:
            self.inv_inertia = V3(12.0 / (mass * (hy * hy + hz * hz)), 12.0 / (mass * (hx * hx + hz * hz)),
                                  12.0 / (mass * (hx * hx + hy * hy)))
        self.sleeping = False
        self.quiet = 0

    def world_inv_inertia(self, v):
        # R * diag(I^-1) * R^T * v
        local = self.rot.conj().rotate(v)
        local = V3(local.x * self.inv_inertia.x, local.y * self.inv_inertia.y, local.z * self.inv_inertia.z)
        return self.rot.rotate(local)

    def corners(self):
        out = []
        for k in range(8):
            c = V3(self.half.x * ((k & 1) * 2 - 1), self.half.y * (((k >> 1) & 1) * 2 - 1),
                   self.half.z * (((k >> 2) & 1) * 2 - 1))
            out.append(self.pos + self.rot.rotate(c))
        return out

    def velocity_at(self, p):
        return self.vel + self.omega.cross(p - self.pos)

    def apply_impulse(self, j, at):
        self.vel = self.vel + j * self.inv_mass
        self.omega = self.omega + self.world_inv_inertia((at - self.pos).cross(j))


class Rigid3:
    def __init__(self):
        self.boxes = []
        self.gravity = V3(0.0, -9.81, 0.0)
        self.restitution = 0.3
        self.friction = 0.5
        self.hits = 0
        self.chain = []
        self.chain_rest = 0.5

    def add(self, b):
        self.boxes.append(b)
        return b

    def step(self, dt):
        self.hits = 0
        for b in self.boxes:
            if b.inv_mass == 0.0 or b.sleeping:
                continue
            b.vel = b.vel + self.gravity * dt
            b.vel = b.vel * 0.999
            b.omega = b.omega * 0.995
        for it in range(6):
            for b in self.boxes:
                if b.inv_mass == 0.0 or b.sleeping:
                    continue
                for c in b.corners():
                    if c.y >= 0.0:
                        continue
                    self.floor_contact(b, c, it == 0)
            self.solve_chain(dt)
        for b in self.boxes:
            if b.inv_mass == 0.0 or b.sleeping:
                continue
            b.pos = b.pos + b.vel * dt
            b.rot = b.rot.integrate(b.omega, dt)
            for c in b.corners():
                if c.y < -0.01:
                    b.pos = b.pos + V3(0.0, -c.y * 0.5, 0.0)
            if b.vel.length() < 0.05 and b.omega.length() < 0.05:
                b.quiet += 1
                if b.quiet > 60:
                    b.sleeping = True
                    b.vel = ZERO3
                    b.omega = ZERO3
            else:
                b.quiet = 0

    def floor_contact(self, b, c, count):
        n = V3(0.0, 1.0, 0.0)
        r = c - b.pos
        vrel = b.velocity_at(c)
        vn = vrel.dot(n)
        if vn >= 0.0:
            return
        if count:
            self.hits += 1
        rn = r.cross(n)
        k = b.inv_mass + b.world_inv_inertia(rn).cross(r).dot(n)
        e = self.restitution if vn < -1.0 else 0.0
        jn = -(1.0 + e) * vn / k
        b.apply_impulse(n * jn, c)
        vrel = b.velocity_at(c)
        vt = vrel - n * vrel.dot(n)
        st = vt.length()
        if st < 1e-9:
            return
        t = vt / st
        rt = r.cross(t)
        kt = b.inv_mass + b.world_inv_inertia(rt).cross(r).dot(t)
        jt = -st / kt
        limit = self.friction * jn
        jt = max(-limit, min(limit, jt))
        b.apply_impulse(t * jt, c)

    def solve_chain(self, dt):
        """ball joints between the ends of consecutive links (velocity bias toward the gap)"""
        for k in range(len(self.chain) - 1):
            a = self.chain[k]
            b = self.chain[k + 1]
            pa = a.pos + a.rot.rotate(V3(0.0, -a.half.y, 0.0))
            pb = b.pos + b.rot.rotate(V3(0.0, b.half.y, 0.0))
            gap = pb - pa
            dist = gap.length()
            if dist < 1e-9:
                continue
            n = gap / dist
            ra = pa - a.pos
            rb = pb - b.pos
            va = a.velocity_at(pa)
            vb = b.velocity_at(pb)
            vn = (vb - va).dot(n)
            ka = a.inv_mass + a.world_inv_inertia(ra.cross(n)).cross(ra).dot(n)
            kb = b.inv_mass + b.world_inv_inertia(rb.cross(n)).cross(rb).dot(n)
            kk = ka + kb
            if kk == 0.0:
                continue
            bias = 0.2 * dist / dt
            j = -(vn + bias) / kk
            a.apply_impulse(n * (-j), pa)
            b.apply_impulse(n * j, pb)

    def energy(self):
        e = 0.0
        for b in self.boxes:
            if b.inv_mass == 0.0:
                continue
            m = 1.0 / b.inv_mass
            e += 0.5 * m * b.vel.dot(b.vel) + m * 9.81 * b.pos.y
        return e


def scene3d():
    soft = Soft3()
    cloth_first = soft.cloth(V3(-1.0, 3.0, 0.0), 9, 7, 0.25)
    cloth_count = len(soft.pos) - cloth_first
    jelly_first = soft.jelly(V3(2.0, 2.5, 0.5), 0.8)
    jelly_count = len(soft.pos) - jelly_first
    rig = Rigid3()
    ground_box = rig.add(Box("anchor", V3(-3.0, 4.0, 0.0), V3(0.1, 0.1, 0.1), 0.0))
    rig.chain.append(ground_box)
    for k in range(4):
        link = rig.add(Box("link%d" % k, V3(-3.0 + 0.3 * (k + 1), 3.75 - 0.5 * k, 0.0), V3(0.05, 0.25, 0.05), 0.5))
        rig.chain.append(link)
    tower = []
    for k in range(3):
        b = rig.add(Box("crate%d" % k, V3(1.0 + 0.05 * k, 0.5 + 1.05 * k, -2.0), V3(0.5, 0.5, 0.5), 2.0))
        tower.append(b)
    spin = rig.add(Box("spinner", V3(-1.5, 2.0, -3.0), V3(0.6, 0.15, 0.3), 1.0))
    spin.omega = V3(1.0, 4.0, 0.5)
    spin.vel = V3(1.5, 2.0, 0.0)
    spin.rot = axis_angle(V3(1.0, 0.0, 1.0), 0.6)
    return soft, cloth_first, cloth_count, jelly_first, jelly_count, rig


def report3d(frame, soft, cf, cc, jf, jc, rig):
    out = ["3d %d floor %d torn %d hits %d energy %s" % (frame, soft.floor_hits, soft.torn, rig.hits, fmt(rig.energy()))]
    out.append("  cloth at %r" % soft.centre(cf, cc))
    out.append("  jelly at %r volume %s" % (soft.centre(jf, jc), fmt(soft.total_volume())))
    for b in rig.boxes:
        if b.inv_mass == 0.0:
            continue
        state = "sleep" if b.sleeping else "awake"
        out.append("  %-8s %s %r q %s %s %s %s" % (b.name, state, b.pos, fmt(b.rot.w), fmt(b.rot.x), fmt(b.rot.y),
                                                  fmt(b.rot.z)))
    return out


def checksum(lines):
    h = 0
    for line in lines:
        for ch in line:
            h = (h * 131 + ord(ch)) % 2147483647
    return h


def main():
    dt = 1.0 / 60.0
    s2 = scene2d()
    soft, cf, cc, jf, jc, rig = scene3d()
    lines = []
    for frame in range(1, FRAMES + 1):
        s2.step(dt)
        soft.step(dt)
        rig.step(dt)
        if frame % EVERY == 0:
            lines += report2d(frame, s2)
            lines += report3d(frame, soft, cf, cc, jf, jc, rig)
    for line in lines:
        print(line)
    print("particles 2d %d links %d, 3d %d links %d tets %d" % (len(s2.pos), len(s2.ca), len(soft.pos), len(soft.links),
                                                                len(soft.tets)))
    print("lines %d checksum %d" % (len(lines), checksum(lines)))


main()
