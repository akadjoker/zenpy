# Whitted ray tracer: V3 with operators, spheres/planes/boxes through a base class, recursive reflection and
# refraction, shadows, a BVH over the spheres, ASCII output and per-row checksums.
# Same output in CPython and zen. RT_W / RT_H change the size.
import math
import os


class V3:
    def __init__(self, x, y, z):
        self.x = x
        self.y = y
        self.z = z

    def __add__(self, o):
        return V3(self.x + o.x, self.y + o.y, self.z + o.z)

    def __sub__(self, o):
        return V3(self.x - o.x, self.y - o.y, self.z - o.z)

    def __mul__(self, k):
        return V3(self.x * k, self.y * k, self.z * k)

    def __rmul__(self, k):
        return V3(self.x * k, self.y * k, self.z * k)

    def __neg__(self):
        return V3(-self.x, -self.y, -self.z)

    def dot(self, o):
        return self.x * o.x + self.y * o.y + self.z * o.z

    def cross(self, o):
        return V3(self.y * o.z - self.z * o.y, self.z * o.x - self.x * o.z, self.x * o.y - self.y * o.x)

    def hadamard(self, o):
        return V3(self.x * o.x, self.y * o.y, self.z * o.z)

    def length(self):
        return math.sqrt(self.dot(self))

    def norm(self):
        l = self.length()
        if l == 0:
            return V3(0.0, 0.0, 0.0)
        return self * (1.0 / l)


class Ray:
    def __init__(self, o, d):
        self.o = o
        self.d = d

    def at(self, t):
        return self.o + self.d * t


class Material:
    def __init__(self, color, diffuse, reflect, refract, ior, checker):
        self.color = color
        self.diffuse = diffuse
        self.reflect = reflect
        self.refract = refract
        self.ior = ior
        self.checker = checker


class Hit:
    def __init__(self, t, p, n, mat, obj):
        self.t = t
        self.p = p
        self.n = n
        self.mat = mat
        self.obj = obj


class Shape:
    def __init__(self, mat, name):
        self.mat = mat
        self.name = name
        self.tests = 0

    def intersect(self, ray, tmax):
        return None

    def bounds(self):
        return None


class Sphere(Shape):
    def __init__(self, c, r, mat, name):
        Shape.__init__(self, mat, name)
        self.c = c
        self.r = r

    def intersect(self, ray, tmax):
        self.tests += 1
        oc = ray.o - self.c
        b = oc.dot(ray.d)
        c = oc.dot(oc) - self.r * self.r
        disc = b * b - c
        if disc < 0:
            return None
        s = math.sqrt(disc)
        t = -b - s
        if t < 1e-4:
            t = -b + s
            if t < 1e-4:
                return None
        if t >= tmax:
            return None
        p = ray.at(t)
        return Hit(t, p, (p - self.c) * (1.0 / self.r), self.mat, self)

    def bounds(self):
        r = V3(self.r, self.r, self.r)
        return [self.c - r, self.c + r]


class Plane(Shape):
    def __init__(self, n, d, mat, name):
        Shape.__init__(self, mat, name)
        self.n = n
        self.d = d

    def intersect(self, ray, tmax):
        self.tests += 1
        den = self.n.dot(ray.d)
        if abs(den) < 1e-9:
            return None
        t = (self.d - self.n.dot(ray.o)) / den
        if t < 1e-4 or t >= tmax:
            return None
        n = self.n
        if den > 0:
            n = -n
        return Hit(t, ray.at(t), n, self.mat, self)


class Box(Shape):
    def __init__(self, lo, hi, mat, name):
        Shape.__init__(self, mat, name)
        self.lo = lo
        self.hi = hi

    def intersect(self, ray, tmax):
        self.tests += 1
        tmin = 1e-4
        tfar = tmax
        axis = -1
        sign = 1.0
        lo = [self.lo.x, self.lo.y, self.lo.z]
        hi = [self.hi.x, self.hi.y, self.hi.z]
        o = [ray.o.x, ray.o.y, ray.o.z]
        d = [ray.d.x, ray.d.y, ray.d.z]
        for a in range(3):
            if abs(d[a]) < 1e-12:
                if o[a] < lo[a] or o[a] > hi[a]:
                    return None
                continue
            inv = 1.0 / d[a]
            t0 = (lo[a] - o[a]) * inv
            t1 = (hi[a] - o[a]) * inv
            s = -1.0
            if t0 > t1:
                t0, t1 = t1, t0
                s = 1.0
            if t0 > tmin:
                tmin = t0
                axis = a
                sign = s
            if t1 < tfar:
                tfar = t1
            if tmin > tfar:
                return None
        if axis < 0:
            return None
        n = [0.0, 0.0, 0.0]
        n[axis] = sign
        return Hit(tmin, ray.at(tmin), V3(n[0], n[1], n[2]), self.mat, self)

    def bounds(self):
        return [self.lo, self.hi]


class BVHNode:
    def __init__(self, lo, hi, left, right, shape):
        self.lo = lo
        self.hi = hi
        self.left = left
        self.right = right
        self.shape = shape


def box_hit(lo, hi, ray, tmax):
    tmin = 0.0
    for a in range(3):
        if a == 0:
            o = ray.o.x
            d = ray.d.x
            l = lo.x
            h = hi.x
        elif a == 1:
            o = ray.o.y
            d = ray.d.y
            l = lo.y
            h = hi.y
        else:
            o = ray.o.z
            d = ray.d.z
            l = lo.z
            h = hi.z
        if abs(d) < 1e-12:
            if o < l or o > h:
                return False
            continue
        inv = 1.0 / d
        t0 = (l - o) * inv
        t1 = (h - o) * inv
        if t0 > t1:
            t0, t1 = t1, t0
        if t0 > tmin:
            tmin = t0
        if t1 < tmax:
            tmax = t1
        if tmin > tmax:
            return False
    return True


def vmin(a, b):
    return V3(min(a.x, b.x), min(a.y, b.y), min(a.z, b.z))


def vmax(a, b):
    return V3(max(a.x, b.x), max(a.y, b.y), max(a.z, b.z))


def center_key(axis):
    def key(s):
        b = s.bounds()
        c = (b[0] + b[1]) * 0.5
        if axis == 0:
            return c.x
        if axis == 1:
            return c.y
        return c.z
    return key


def build_bvh(shapes, depth):
    if len(shapes) == 1:
        b = shapes[0].bounds()
        return BVHNode(b[0], b[1], None, None, shapes[0])
    lo = shapes[0].bounds()[0]
    hi = shapes[0].bounds()[1]
    for s in shapes[1:]:
        b = s.bounds()
        lo = vmin(lo, b[0])
        hi = vmax(hi, b[1])
    ext = hi - lo
    axis = 0
    if ext.y > ext.x and ext.y >= ext.z:
        axis = 1
    elif ext.z > ext.x and ext.z > ext.y:
        axis = 2
    ss = sorted(shapes, key=center_key(axis))
    mid = len(ss) // 2
    return BVHNode(lo, hi, build_bvh(ss[:mid], depth + 1), build_bvh(ss[mid:], depth + 1), None)


def bvh_intersect(node, ray, tmax, stats):
    stats[0] += 1
    if not box_hit(node.lo, node.hi, ray, tmax):
        return None
    if node.shape is not None:
        return node.shape.intersect(ray, tmax)
    best = bvh_intersect(node.left, ray, tmax, stats)
    if best is not None:
        tmax = best.t
    h = bvh_intersect(node.right, ray, tmax, stats)
    if h is not None:
        return h
    return best


class Scene:
    def __init__(self):
        self.unbounded = []
        self.bounded = []
        self.bvh = None
        self.lights = []
        self.stats = [0, 0, 0]

    def finish(self):
        self.bvh = build_bvh(self.bounded, 0)

    def intersect(self, ray, tmax):
        best = None
        for s in self.unbounded:
            h = s.intersect(ray, tmax)
            if h is not None:
                best = h
                tmax = h.t
        h = bvh_intersect(self.bvh, ray, tmax, self.stats)
        if h is not None:
            return h
        return best


def checker_color(mat, p):
    if not mat.checker:
        return mat.color
    k = int(math.floor(p.x * 0.5)) + int(math.floor(p.z * 0.5))
    if k % 2 == 0:
        return mat.color
    return mat.color * 0.3


def reflect(d, n):
    return d - n * (2.0 * d.dot(n))


def refract(d, n, eta):
    cosi = -d.dot(n)
    k = 1.0 - eta * eta * (1.0 - cosi * cosi)
    if k < 0:
        return None
    return d * eta + n * (eta * cosi - math.sqrt(k))


def shade(scene, ray, depth):
    scene.stats[1] += 1
    h = scene.intersect(ray, 1e30)
    if h is None:
        t = 0.5 * (ray.d.y + 1.0)
        return V3(0.6, 0.7, 0.9) * t + V3(1.0, 1.0, 1.0) * (1.0 - t)
    mat = h.mat
    base = checker_color(mat, h.p)
    col = base * 0.08
    for light in scene.lights:
        lp = light[0]
        lc = light[1]
        tol = lp - h.p
        dist = tol.length()
        ldir = tol * (1.0 / dist)
        ndl = h.n.dot(ldir)
        if ndl <= 0:
            continue
        scene.stats[2] += 1
        sh = scene.intersect(Ray(h.p + h.n * 1e-3, ldir), dist)
        if sh is not None:
            continue
        col = col + base.hadamard(lc) * (mat.diffuse * ndl)
        hv = (ldir - ray.d).norm()
        spec = h.n.dot(hv)
        if spec > 0:
            col = col + lc * (0.4 * spec ** 32)
    if depth >= 4:
        return col
    if mat.reflect > 0:
        rd = reflect(ray.d, h.n).norm()
        col = col + shade(scene, Ray(h.p + h.n * 1e-3, rd), depth + 1) * mat.reflect
    if mat.refract > 0:
        n = h.n
        eta = 1.0 / mat.ior
        if ray.d.dot(n) > 0:
            n = -n
            eta = mat.ior
        td = refract(ray.d, n, eta)
        if td is None:
            col = col + shade(scene, Ray(h.p + n * 1e-3, reflect(ray.d, n).norm()), depth + 1) * mat.refract
        else:
            col = col + shade(scene, Ray(h.p - n * 1e-3, td.norm()), depth + 1) * mat.refract
    return col


def lcg(state):
    return (state * 1103515245 + 12345) & 0x7FFFFFFF


def build_scene():
    sc = Scene()
    floor = Material(V3(0.9, 0.9, 0.9), 0.9, 0.1, 0.0, 1.0, True)
    sc.unbounded.append(Plane(V3(0.0, 1.0, 0.0), -1.0, floor, "floor"))
    glass = Material(V3(1.0, 1.0, 1.0), 0.1, 0.1, 0.8, 1.5, False)
    mirror = Material(V3(0.9, 0.9, 0.9), 0.2, 0.7, 0.0, 1.0, False)
    sc.bounded.append(Sphere(V3(0.0, 0.0, 5.0), 1.0, glass, "glass"))
    sc.bounded.append(Sphere(V3(2.2, 0.2, 6.5), 1.2, mirror, "mirror"))
    sc.bounded.append(Box(V3(-3.2, -1.0, 5.5), V3(-1.8, 0.6, 7.0), Material(V3(0.8, 0.3, 0.2), 0.8, 0.0, 0.0, 1.0, False), "box"))
    seed = 7
    for i in range(14):
        seed = lcg(seed)
        x = (seed % 1000) / 100.0 - 5.0
        seed = lcg(seed)
        z = (seed % 1000) / 120.0 + 7.0
        seed = lcg(seed)
        r = 0.2 + (seed % 100) / 250.0
        seed = lcg(seed)
        c = V3((seed % 7) / 7.0 + 0.1, ((seed >> 4) % 5) / 5.0 + 0.1, ((seed >> 8) % 3) / 3.0 + 0.2)
        sc.bounded.append(Sphere(V3(x, -1.0 + r, z), r, Material(c, 0.9, 0.05 * (i % 3), 0.0, 1.0, False), "s%d" % i))
    sc.lights.append([V3(-4.0, 6.0, 0.0), V3(0.8, 0.8, 0.7)])
    sc.lights.append([V3(5.0, 4.0, 2.0), V3(0.3, 0.3, 0.5)])
    sc.finish()
    return sc


RAMP = " .:-=+*#%@"


def render(sc, w, h):
    eye = V3(0.0, 0.6, -1.0)
    look = V3(0.0, 0.0, 6.0)
    fwd = (look - eye).norm()
    right = fwd.cross(V3(0.0, 1.0, 0.0)).norm()
    up = right.cross(fwd)
    total = V3(0.0, 0.0, 0.0)
    lines = []
    sums = []
    for j in range(h):
        row = []
        rs = 0
        for i in range(w):
            u = (i + 0.5) / w * 2.0 - 1.0
            v = 1.0 - (j + 0.5) / h * 2.0
            d = (fwd + right * (u * 1.3) + up * (v * 0.8)).norm()
            c = shade(sc, Ray(eye, d), 0)
            total = total + c
            lum = 0.2126 * c.x + 0.7152 * c.y + 0.0722 * c.z
            k = int(lum * 9.0)
            if k < 0:
                k = 0
            if k > 9:
                k = 9
            row.append(RAMP[k])
            rs = (rs * 31 + int(lum * 1000.0)) % 1000000007
        lines.append("".join(row))
        sums.append(rs)
    return lines, sums, total


def main():
    w = int((os.getenv("RT_W") or "72"))
    h = int((os.getenv("RT_H") or "30"))
    sc = build_scene()
    lines, sums, total = render(sc, w, h)
    for l in lines:
        print(l)
    print("rows", sums[:6], sums[-3:])
    print("total %.4f %.4f %.4f" % (total.x, total.y, total.z))
    print("stats", sc.stats)
    tests = []
    for s in sc.unbounded + sc.bounded:
        tests.append("%s=%d" % (s.name, s.tests))
    print(" ".join(tests))


main()
