# 2D rigid-body physics engine, written as ordinary Python.
# The same file runs under CPython and zen; the printed state must match line for line.
import math
import os


# ---------------------------------------------------------------- vectors

class Vec2:
    def __init__(self, x=0.0, y=0.0):
        self.x = x
        self.y = y

    def __add__(self, o):
        return Vec2(self.x + o.x, self.y + o.y)

    def __sub__(self, o):
        return Vec2(self.x - o.x, self.y - o.y)

    def __mul__(self, s):
        return Vec2(self.x * s, self.y * s)

    def __rmul__(self, s):
        return Vec2(self.x * s, self.y * s)

    def __truediv__(self, s):
        return Vec2(self.x / s, self.y / s)

    def __neg__(self):
        return Vec2(-self.x, -self.y)

    def __eq__(self, o):
        return isinstance(o, Vec2) and self.x == o.x and self.y == o.y

    def __repr__(self):
        return f"Vec2({self.x:.4f}, {self.y:.4f})"

    def dot(self, o):
        return self.x * o.x + self.y * o.y

    def cross(self, o):
        return self.x * o.y - self.y * o.x

    def cross_s(self, s):
        # v x s
        return Vec2(s * self.y, -s * self.x)

    def len_sq(self):
        return self.x * self.x + self.y * self.y

    def length(self):
        return math.sqrt(self.len_sq())

    def normalized(self):
        l = self.length()
        if l < 1e-12:
            return Vec2(0.0, 0.0)
        return Vec2(self.x / l, self.y / l)

    def perp(self):
        return Vec2(-self.y, self.x)

    def copy(self):
        return Vec2(self.x, self.y)


def scross(s, v):
    # s x v
    return Vec2(-s * v.y, s * v.x)


def clamp(v, lo, hi):
    return max(lo, min(hi, v))


class Mat2:
    def __init__(self, angle=0.0):
        self.set(angle)

    def set(self, angle):
        c = math.cos(angle)
        s = math.sin(angle)
        self.m00, self.m01 = c, -s
        self.m10, self.m11 = s, c

    def mul(self, v):
        return Vec2(self.m00 * v.x + self.m01 * v.y, self.m10 * v.x + self.m11 * v.y)

    def mul_t(self, v):
        return Vec2(self.m00 * v.x + self.m10 * v.y, self.m01 * v.x + self.m11 * v.y)

    def transpose(self):
        t = Mat2()
        t.m00, t.m01, t.m10, t.m11 = self.m00, self.m10, self.m01, self.m11
        return t


# ---------------------------------------------------------------- random

class Rng:
    def __init__(self, seed):
        self.state = seed & 0xFFFFFFFF

    def next_u32(self):
        # xorshift32
        x = self.state
        x ^= (x << 13) & 0xFFFFFFFF
        x ^= x >> 17
        x ^= (x << 5) & 0xFFFFFFFF
        self.state = x & 0xFFFFFFFF
        return self.state

    def uniform(self, lo, hi):
        return lo + (hi - lo) * (self.next_u32() / 4294967296.0)

    def randint(self, lo, hi):
        return lo + self.next_u32() % (hi - lo + 1)

    def choice(self, seq):
        return seq[self.next_u32() % len(seq)]


# ---------------------------------------------------------------- shapes

class Shape:
    kind = "shape"

    def compute_mass(self, density):
        raise NotImplementedError

    def aabb(self, body):
        raise NotImplementedError


class Circle(Shape):
    kind = "circle"

    def __init__(self, radius):
        self.radius = radius

    def compute_mass(self, density):
        mass = math.pi * self.radius ** 2 * density
        inertia = mass * self.radius * self.radius * 0.5
        return mass, inertia

    def aabb(self, body):
        r = self.radius
        p = body.position
        return (p.x - r, p.y - r, p.x + r, p.y + r)


class Polygon(Shape):
    kind = "polygon"

    def __init__(self, vertices):
        # vertices are given counter-clockwise; recentre on the centroid
        self.vertices = [v.copy() for v in vertices]
        self.normals = []
        self._recentre()
        n = len(self.vertices)
        for i in range(n):
            a = self.vertices[i]
            b = self.vertices[(i + 1) % n]
            edge = b - a
            assert edge.len_sq() > 1e-12, "degenerate edge"
            self.normals.append(Vec2(edge.y, -edge.x).normalized())

    def _area_centroid(self):
        area = 0.0
        c = Vec2()
        ref = self.vertices[0]
        for i in range(1, len(self.vertices) - 1):
            e1 = self.vertices[i] - ref
            e2 = self.vertices[i + 1] - ref
            tri = 0.5 * e1.cross(e2)
            area += tri
            c += (e1 + e2) * (tri / 3.0)
        c = ref + c / area
        return area, c

    def _recentre(self):
        _, c = self._area_centroid()
        self.vertices = [v - c for v in self.vertices]

    def compute_mass(self, density):
        area = 0.0
        inertia = 0.0
        k = 1.0 / 3.0
        n = len(self.vertices)
        for i in range(n):
            p1 = self.vertices[i]
            p2 = self.vertices[(i + 1) % n]
            d = p1.cross(p2)
            tri = 0.5 * d
            area += tri
            ix = p1.x * p1.x + p2.x * p1.x + p2.x * p2.x
            iy = p1.y * p1.y + p2.y * p1.y + p2.y * p2.y
            inertia += 0.25 * k * d * (ix + iy)
        return density * area, density * inertia

    def support(self, d):
        best = None
        best_proj = -math.inf
        for v in self.vertices:
            p = v.dot(d)
            if p > best_proj:
                best_proj = p
                best = v
        return best

    def aabb(self, body):
        xs = []
        ys = []
        for v in self.vertices:
            w = body.u.mul(v) + body.position
            xs.append(w.x)
            ys.append(w.y)
        return (min(xs), min(ys), max(xs), max(ys))


def box(hw, hh):
    return Polygon([Vec2(-hw, -hh), Vec2(hw, -hh), Vec2(hw, hh), Vec2(-hw, hh)])


def regular(n, radius, rot=0.0):
    pts = []
    for i in range(n):
        a = rot + 2.0 * math.pi * i / n
        pts.append(Vec2(math.cos(a) * radius, math.sin(a) * radius))
    return Polygon(pts)


# ---------------------------------------------------------------- bodies

_next_body_id = 0


class Body:
    def __init__(self, shape, x, y, density=1.0):
        global _next_body_id
        self.id = _next_body_id
        _next_body_id += 1
        self.shape = shape
        self.position = Vec2(x, y)
        self.velocity = Vec2()
        self.force = Vec2()
        self.angle = 0.0
        self.angular_velocity = 0.0
        self.torque = 0.0
        self.u = Mat2(0.0)
        self.restitution = 0.2
        self.static_friction = 0.5
        self.dynamic_friction = 0.3
        self.sleeping = False
        self.sleep_time = 0.0
        mass, inertia = shape.compute_mass(density)
        self.set_mass(mass, inertia)

    def set_mass(self, mass, inertia):
        self.mass = mass
        self.inv_mass = 1.0 / mass if mass > 0.0 else 0.0
        self.inertia = inertia
        self.inv_inertia = 1.0 / inertia if inertia > 0.0 else 0.0
        self.is_static = self.inv_mass == 0.0

    def set_static(self):
        self.set_mass(0.0, 0.0)
        return self

    def set_orient(self, angle):
        self.angle = angle
        self.u.set(angle)

    def apply_impulse(self, impulse, contact):
        self.velocity += impulse * self.inv_mass
        self.angular_velocity += self.inv_inertia * contact.cross(impulse)

    def wake(self):
        self.sleeping = False
        self.sleep_time = 0.0

    def __repr__(self):
        return "Body#%d(%s %r a=%.4f)" % (self.id, self.shape.kind, self.position, self.angle)


# ---------------------------------------------------------------- collision

class Manifold:
    __slots__ = ("a", "b", "normal", "penetration", "contacts", "e", "sf", "df")

    def __init__(self, a, b):
        self.a = a
        self.b = b
        self.normal = Vec2()
        self.penetration = 0.0
        self.contacts = []

    def solve(self):
        dispatch[(self.a.shape.kind, self.b.shape.kind)](self, self.a, self.b)
        return len(self.contacts) > 0

    def initialize(self, gravity, dt):
        a, b = self.a, self.b
        self.e = min(a.restitution, b.restitution)
        self.sf = math.sqrt(a.static_friction * b.static_friction)
        self.df = math.sqrt(a.dynamic_friction * b.dynamic_friction)
        for c in self.contacts:
            ra = c - a.position
            rb = c - b.position
            rv = b.velocity + scross(b.angular_velocity, rb) - a.velocity - scross(a.angular_velocity, ra)
            # resting contact: no bounce
            if rv.len_sq() < (gravity * dt).len_sq() + 1e-4:
                self.e = 0.0

    def apply_impulse(self):
        a, b = self.a, self.b
        if a.inv_mass + b.inv_mass == 0.0:
            a.velocity = Vec2()
            b.velocity = Vec2()
            return
        count = len(self.contacts)
        for c in self.contacts:
            ra = c - a.position
            rb = c - b.position
            rv = b.velocity + scross(b.angular_velocity, rb) - a.velocity - scross(a.angular_velocity, ra)
            vn = rv.dot(self.normal)
            if vn > 0:
                return
            ran = ra.cross(self.normal)
            rbn = rb.cross(self.normal)
            inv_sum = a.inv_mass + b.inv_mass + ran ** 2 * a.inv_inertia + rbn ** 2 * b.inv_inertia
            j = -(1.0 + self.e) * vn / inv_sum / count
            impulse = self.normal * j
            a.apply_impulse(-impulse, ra)
            b.apply_impulse(impulse, rb)

            # friction
            rv = b.velocity + scross(b.angular_velocity, rb) - a.velocity - scross(a.angular_velocity, ra)
            t = (rv - self.normal * rv.dot(self.normal)).normalized()
            jt = -rv.dot(t) / inv_sum / count
            if abs(jt) < 1e-9:
                return
            if abs(jt) < j * self.sf:
                t_impulse = t * jt
            else:
                t_impulse = t * (-j * self.df)
            a.apply_impulse(-t_impulse, ra)
            b.apply_impulse(t_impulse, rb)

    def positional_correction(self):
        slop = 0.05
        percent = 0.4
        a, b = self.a, self.b
        corr = max(self.penetration - slop, 0.0) / (a.inv_mass + b.inv_mass) * percent
        correction = self.normal * corr
        a.position -= correction * a.inv_mass
        b.position += correction * b.inv_mass


def circle_circle(m, a, b):
    n = b.position - a.position
    r = a.shape.radius + b.shape.radius
    dist_sq = n.len_sq()
    if dist_sq >= r * r:
        return
    dist = math.sqrt(dist_sq)
    if dist == 0.0:
        m.penetration = a.shape.radius
        m.normal = Vec2(1.0, 0.0)
        m.contacts = [a.position.copy()]
    else:
        m.penetration = r - dist
        m.normal = n / dist
        m.contacts = [m.normal * a.shape.radius + a.position]


def polygon_circle(m, a, b):
    poly, circ = a.shape, b.shape
    m.contacts = []
    center = a.u.mul_t(b.position - a.position)
    separation = -math.inf
    face = 0
    for i, (v, nrm) in enumerate(zip(poly.vertices, poly.normals)):
        s = nrm.dot(center - v)
        if s > circ.radius:
            return
        if s > separation:
            separation = s
            face = i
    v1 = poly.vertices[face]
    v2 = poly.vertices[(face + 1) % len(poly.vertices)]
    if separation < 1e-9:
        m.normal = -a.u.mul(poly.normals[face])
        m.contacts = [m.normal * circ.radius + b.position]
        m.penetration = circ.radius
        return
    d1 = (center - v1).dot(v2 - v1)
    d2 = (center - v2).dot(v1 - v2)
    m.penetration = circ.radius - separation
    if d1 <= 0.0 or d2 <= 0.0:
        corner = v1 if d1 <= 0.0 else v2
        if (center - corner).len_sq() > circ.radius ** 2:
            return
        n = a.u.mul(corner - center).normalized()
        m.normal = n
        m.contacts = [a.u.mul(corner) + a.position]
    else:
        n = poly.normals[face]
        if (center - v1).dot(n) > circ.radius:
            return
        m.normal = -a.u.mul(n)
        m.contacts = [m.normal * circ.radius + b.position]


def circle_polygon(m, a, b):
    polygon_circle(m, b, a)
    m.normal = -m.normal


def axis_least_penetration(A, B):
    best_distance = -math.inf
    best_index = 0
    pa, pb = A.shape, B.shape
    for i in range(len(pa.vertices)):
        nw = A.u.mul(pa.normals[i])
        n = B.u.mul_t(nw)
        s = pb.support(-n)
        v = B.u.mul_t(A.u.mul(pa.vertices[i]) + A.position - B.position)
        d = n.dot(s - v)
        if d > best_distance:
            best_distance = d
            best_index = i
    return best_distance, best_index


def find_incident_face(ref, inc, ref_index):
    ref_normal = inc.u.mul_t(ref.u.mul(ref.shape.normals[ref_index]))
    normals = inc.shape.normals
    incident = min(range(len(normals)), key=lambda i: ref_normal.dot(normals[i]))
    verts = inc.shape.vertices
    v1 = inc.u.mul(verts[incident]) + inc.position
    v2 = inc.u.mul(verts[(incident + 1) % len(verts)]) + inc.position
    return [v1, v2]


def clip(n, c, face):
    out = []
    d1 = n.dot(face[0]) - c
    d2 = n.dot(face[1]) - c
    if d1 <= 0.0:
        out.append(face[0])
    if d2 <= 0.0:
        out.append(face[1])
    if d1 * d2 < 0.0:
        alpha = d1 / (d1 - d2)
        out.append(face[0] + (face[1] - face[0]) * alpha)
    return out


def bias_greater_than(a, b):
    return a >= b * 0.95 + a * 0.01


def polygon_polygon(m, A, B):
    m.contacts = []
    pen_a, face_a = axis_least_penetration(A, B)
    if pen_a >= 0.0:
        return
    pen_b, face_b = axis_least_penetration(B, A)
    if pen_b >= 0.0:
        return
    if bias_greater_than(pen_a, pen_b):
        ref, inc, ref_index, flip = A, B, face_a, False
    else:
        ref, inc, ref_index, flip = B, A, face_b, True
    incident = find_incident_face(ref, inc, ref_index)
    verts = ref.shape.vertices
    v1 = ref.u.mul(verts[ref_index]) + ref.position
    v2 = ref.u.mul(verts[(ref_index + 1) % len(verts)]) + ref.position
    side = (v2 - v1).normalized()
    ref_normal = Vec2(side.y, -side.x)
    ref_c = ref_normal.dot(v1)
    neg_side = -side.dot(v1)
    pos_side = side.dot(v2)
    incident = clip(-side, neg_side, incident)
    if len(incident) < 2:
        return
    incident = clip(side, pos_side, incident)
    if len(incident) < 2:
        return
    m.normal = -ref_normal if flip else ref_normal
    contacts = []
    total = 0.0
    for p in incident:
        sep = ref_normal.dot(p) - ref_c
        if sep <= 0.0:
            contacts.append(p)
            total += -sep
    if not contacts:
        return
    m.contacts = contacts
    m.penetration = total / len(contacts)


dispatch = {
    ("circle", "circle"): circle_circle,
    ("circle", "polygon"): circle_polygon,
    ("polygon", "circle"): polygon_circle,
    ("polygon", "polygon"): polygon_polygon,
}


# ---------------------------------------------------------------- joints

class DistanceJoint:
    def __init__(self, a, b, length=None, stiffness=1.0):
        self.a = a
        self.b = b
        self.length = (b.position - a.position).length() if length is None else length
        self.stiffness = stiffness
        self.broken = False

    def solve(self, dt):
        if self.broken:
            return
        a, b = self.a, self.b
        d = b.position - a.position
        dist = d.length()
        if dist < 1e-9:
            return
        n = d / dist
        stretch = dist - self.length
        if stretch > self.length * 3.0:
            self.broken = True
            return
        rel = (b.velocity - a.velocity).dot(n)
        w = a.inv_mass + b.inv_mass
        if w == 0.0:
            return
        lam = -(rel + self.stiffness * stretch / dt * 0.2) / w
        imp = n * lam
        a.velocity -= imp * a.inv_mass
        b.velocity += imp * b.inv_mass


# ---------------------------------------------------------------- broadphase

class SpatialHash:
    def __init__(self, cell):
        self.cell = cell
        self.cells = {}

    def clear(self):
        self.cells.clear()

    def insert(self, index, box):
        c = self.cell
        x0, y0 = int(math.floor(box[0] / c)), int(math.floor(box[1] / c))
        x1, y1 = int(math.floor(box[2] / c)), int(math.floor(box[3] / c))
        for cx in range(x0, x1 + 1):
            for cy in range(y0, y1 + 1):
                self.cells.setdefault((cx, cy), []).append(index)

    def pairs(self):
        seen = set()
        for key in sorted(self.cells):
            bucket = self.cells[key]
            for i in range(len(bucket)):
                for j in range(i + 1, len(bucket)):
                    p = (bucket[i], bucket[j]) if bucket[i] < bucket[j] else (bucket[j], bucket[i])
                    if p not in seen:
                        seen.add(p)
                        yield p


def overlap(a, b):
    return not (a[2] < b[0] or b[2] < a[0] or a[3] < b[1] or b[3] < a[1])


# ---------------------------------------------------------------- world

class World:
    def __init__(self, gravity=Vec2(0.0, -9.8), iterations=8):
        self.gravity = gravity
        self.iterations = iterations
        self.bodies = []
        self.joints = []
        self.contacts = []
        self.grid = SpatialHash(2.0)
        self.stats = {"pairs": 0, "manifolds": 0, "contacts": 0, "sleeping": 0}
        self.step_count = 0

    def add(self, body):
        self.bodies.append(body)
        return body

    def broadphase(self):
        self.grid.clear()
        boxes = [b.shape.aabb(b) for b in self.bodies]
        for i, box in enumerate(boxes):
            self.grid.insert(i, box)
        out = []
        for i, j in self.grid.pairs():
            a, b = self.bodies[i], self.bodies[j]
            if a.is_static and b.is_static:
                continue
            if (a.sleeping or a.is_static) and (b.sleeping or b.is_static):
                continue
            if overlap(boxes[i], boxes[j]):
                out.append((i, j))
        out.sort()
        return out

    def integrate_forces(self, b, dt):
        if b.is_static or b.sleeping:
            return
        b.velocity += (b.force * b.inv_mass + self.gravity) * (dt / 2.0)
        b.angular_velocity += b.torque * b.inv_inertia * (dt / 2.0)

    def integrate_velocity(self, b, dt):
        if b.is_static or b.sleeping:
            return
        b.position += b.velocity * dt
        b.set_orient(b.angle + b.angular_velocity * dt)
        self.integrate_forces(b, dt)

    def update_sleep(self, b, dt):
        if b.is_static:
            return
        if b.velocity.len_sq() < 0.0025 and abs(b.angular_velocity) < 0.05:
            b.sleep_time += dt
            if b.sleep_time > 1.0:
                b.sleeping = True
                b.velocity = Vec2()
                b.angular_velocity = 0.0
        else:
            b.wake()

    def step(self, dt):
        self.contacts = []
        pairs = self.broadphase()
        self.stats["pairs"] += len(pairs)
        for i, j in pairs:
            m = Manifold(self.bodies[i], self.bodies[j])
            if m.solve():
                self.contacts.append(m)
                if m.a.sleeping and not m.b.sleeping and not m.b.is_static:
                    m.a.wake()
                if m.b.sleeping and not m.a.sleeping and not m.a.is_static:
                    m.b.wake()
        self.stats["manifolds"] += len(self.contacts)
        self.stats["contacts"] += sum(len(m.contacts) for m in self.contacts)

        for b in self.bodies:
            self.integrate_forces(b, dt)
        for m in self.contacts:
            m.initialize(self.gravity, dt)
        for _ in range(self.iterations):
            for m in self.contacts:
                m.apply_impulse()
            for jn in self.joints:
                jn.solve(dt)
        for b in self.bodies:
            self.integrate_velocity(b, dt)
        for m in self.contacts:
            m.positional_correction()
        for b in self.bodies:
            b.force = Vec2()
            b.torque = 0.0
            self.update_sleep(b, dt)
        self.stats["sleeping"] = len([b for b in self.bodies if b.sleeping])
        self.step_count += 1

    def energy(self):
        ke = 0.0
        pe = 0.0
        for b in self.bodies:
            if b.is_static:
                continue
            ke += 0.5 * b.mass * b.velocity.len_sq() + 0.5 * b.inertia * b.angular_velocity ** 2
            pe += b.mass * -self.gravity.y * b.position.y
        return ke, pe

    def checksum(self):
        h = 0
        for b in self.bodies:
            for v in (b.position.x, b.position.y, b.angle):
                h = (h * 31 + int(round(v * 1000))) % 1000000007
        return h


# ---------------------------------------------------------------- scene

def build_scene(seed):
    global _next_body_id
    _next_body_id = 0
    rng = Rng(seed)
    w = World()
    ground = w.add(Body(box(20.0, 0.5), 0.0, -0.5).set_static())
    ground.static_friction = 0.8
    w.add(Body(box(0.5, 10.0), -20.5, 10.0).set_static())
    w.add(Body(box(0.5, 10.0), 20.5, 10.0).set_static())
    ramp = w.add(Body(box(5.0, 0.25), -10.0, 6.0).set_static())
    ramp.set_orient(-0.35)

    # pyramid of boxes
    rows = 6
    for row in range(rows):
        for col in range(rows - row):
            x = 6.0 + (col - (rows - row) / 2.0) * 1.05 + 0.5
            y = 0.5 + row * 1.0
            b = w.add(Body(box(0.5, 0.5), x, y))
            b.static_friction, b.dynamic_friction = 0.6, 0.4

    # a rope of circles hanging from a static anchor
    anchor = w.add(Body(Circle(0.2), 0.0, 16.0).set_static())
    prev = anchor
    for k in range(8):
        link = w.add(Body(Circle(0.25), 0.6 * (k + 1), 16.0, density=0.5))
        w.joints.append(DistanceJoint(prev, link))
        prev = link

    # rain of mixed shapes
    makers = [
        lambda: Circle(rng.uniform(0.25, 0.6)),
        lambda: box(rng.uniform(0.25, 0.6), rng.uniform(0.25, 0.6)),
        lambda: regular(rng.randint(3, 7), rng.uniform(0.3, 0.7), rng.uniform(0.0, 1.0)),
    ]
    for k in range(40):
        shape = rng.choice(makers)()
        b = w.add(Body(shape, rng.uniform(-15.0, 15.0), 10.0 + k * 0.9, density=rng.uniform(0.5, 2.0)))
        b.set_orient(rng.uniform(0.0, math.pi))
        b.velocity = Vec2(rng.uniform(-2.0, 2.0), 0.0)
        b.restitution = rng.uniform(0.0, 0.5)
    return w


def report(w, frame):
    ke, pe = w.energy()
    moving = sorted([b for b in w.bodies if not b.is_static], key=lambda b: (-b.position.y, b.id))
    top = ", ".join(str(b.id) for b in moving[:5])
    print(f"frame {frame:4d} sum={w.checksum()} ke={ke:.3f} pe={pe:.3f} "
          f"manifolds={len(w.contacts)} sleeping={w.stats['sleeping']} top=[{top}]")


def main():
    w = build_scene(12345)
    kinds = {}
    for b in w.bodies:
        kinds[b.shape.kind] = kinds.get(b.shape.kind, 0) + 1
    print("bodies", len(w.bodies), sorted(kinds.items()), "joints", len(w.joints))
    dt = 1.0 / 60.0
    frames = int(os.getenv("P2D_FRAMES") or "900")  # the small level of run_real_apps.sh --small: 300
    for frame in range(1, frames + 1):
        w.step(dt)
        if frame % 30 == 0:
            report(w, frame)
    broken = [j for j in w.joints if j.broken]
    print("broken joints", len(broken))
    print("stats", w.stats)
    lowest = min(w.bodies, key=lambda b: b.position.y)
    highest = max(w.bodies, key=lambda b: b.position.y)
    print("lowest", lowest)
    print("highest", highest)
    for b in w.bodies:
        if not b.is_static:
            print(b)


main()
