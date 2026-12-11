# shapes.py: as formas de colisao. Cada forma vive no seu espaco local, com o centro de massa na origem.
import math
from vmath import Vec3, Mat3, mat3_diag, vec_from_list

EPS = 1e-9


class Shape:
    def __init__(self, kind):
        self.kind = kind
        self.margin = 0.0

    def support_local(self, d):
        raise NotImplementedError("support_local")

    def support(self, tf, d):
        return tf.apply(self.support_local(tf.inv_rotate(d)))

    def compute_aabb(self, tf):
        # caixa envolvente em mundo a partir de seis suportes
        ex = Vec3(1.0, 0.0, 0.0)
        ey = Vec3(0.0, 1.0, 0.0)
        ez = Vec3(0.0, 0.0, 1.0)
        hx = self.support(tf, ex).x
        lx = self.support(tf, -ex).x
        hy = self.support(tf, ey).y
        ly = self.support(tf, -ey).y
        hz = self.support(tf, ez).z
        lz = self.support(tf, -ez).z
        return [Vec3(lx, ly, lz), Vec3(hx, hy, hz)]

    def mass_props(self, density):
        return [0.0, Mat3([0.0] * 9)]

    def faces_local(self):
        return None

    def is_poly(self):
        return False

    def bounding_radius(self):
        return 0.0

    def raycast_local(self, o, d, maxt):
        return None

    def signed_distance_local(self, p):
        return [1e30, Vec3(0.0, 1.0, 0.0)]

    def to_dict(self):
        return {"kind": self.kind}

    def describe(self):
        return self.kind


class Sphere(Shape):
    def __init__(self, radius):
        super().__init__("sphere")
        self.radius = radius

    def support_local(self, d):
        return d.normalized() * self.radius

    def support(self, tf, d):
        return tf.pos + d.normalized() * self.radius

    def compute_aabb(self, tf):
        r = Vec3(self.radius, self.radius, self.radius)
        return [tf.pos - r, tf.pos + r]

    def bounding_radius(self):
        return self.radius

    def mass_props(self, density):
        r = self.radius
        m = density * 4.0 / 3.0 * math.pi * r * r * r
        i = 0.4 * m * r * r
        return [m, mat3_diag(i, i, i)]

    def raycast_local(self, o, d, maxt):
        b = o.dot(d)
        c = o.dot(o) - self.radius * self.radius
        if c > 0.0 and b > 0.0:
            return None
        disc = b * b - c
        if disc < 0.0:
            return None
        t = -b - math.sqrt(disc)
        if t < 0.0 or t > maxt:
            return None
        return [t, (o + d * t).normalized()]

    def signed_distance_local(self, p):
        l = p.length()
        if l < EPS:
            return [-self.radius, Vec3(0.0, 1.0, 0.0)]
        return [l - self.radius, p * (1.0 / l)]

    def to_dict(self):
        return {"kind": "sphere", "radius": self.radius}

    def describe(self):
        return f"sphere r={self.radius:.3f}"


class PolyShape(Shape):
    # forma com faces planas: caixa, invólucro, triângulo
    def __init__(self, kind):
        super().__init__(kind)
        self.verts = []
        self.faces = []      # [normal, [vertices em ordem ccw vista de fora], d]

    def is_poly(self):
        return True

    def faces_local(self):
        return self.faces

    def support_local(self, d):
        best = self.verts[0]
        bd = best.dot(d)
        for v in self.verts:
            t = v.dot(d)
            if t > bd:
                bd = t
                best = v
        return best

    def bounding_radius(self):
        r = 0.0
        for v in self.verts:
            l = v.length()
            if l > r:
                r = l
        return r

    def raycast_local(self, o, d, maxt):
        tmin = 0.0
        tmax = maxt
        normal = None
        for f in self.faces:
            n = f[0]
            denom = n.dot(d)
            dist = f[2] - n.dot(o)
            if abs(denom) < EPS:
                if dist < 0.0:
                    return None
                continue
            t = dist / denom
            if denom < 0.0:
                if t > tmin:
                    tmin = t
                    normal = n
            else:
                if t < tmax:
                    tmax = t
            if tmin > tmax:
                return None
        if normal is None:
            return None
        return [tmin, normal]

    def signed_distance_local(self, p):
        best = -1e30
        bn = None
        for f in self.faces:
            s = f[0].dot(p) - f[2]
            if s > best:
                best = s
                bn = f[0]
        return [best, bn]


def make_face(n, vs):
    return [n, vs, n.dot(vs[0])]


class Box(PolyShape):
    def __init__(self, hx, hy, hz):
        super().__init__("box")
        self.half = Vec3(hx, hy, hz)
        v = []
        for i in range(8):
            v.append(Vec3(hx if i & 1 else -hx, hy if i & 2 else -hy, hz if i & 4 else -hz))
        self.verts = v
        # faces ccw vistas de fora
        self.faces = [
            make_face(Vec3(1.0, 0.0, 0.0), [v[1], v[3], v[7], v[5]]),
            make_face(Vec3(-1.0, 0.0, 0.0), [v[0], v[4], v[6], v[2]]),
            make_face(Vec3(0.0, 1.0, 0.0), [v[2], v[6], v[7], v[3]]),
            make_face(Vec3(0.0, -1.0, 0.0), [v[0], v[1], v[5], v[4]]),
            make_face(Vec3(0.0, 0.0, 1.0), [v[4], v[5], v[7], v[6]]),
            make_face(Vec3(0.0, 0.0, -1.0), [v[0], v[2], v[3], v[1]]),
        ]

    def support_local(self, d):
        h = self.half
        return Vec3(h.x if d.x >= 0.0 else -h.x, h.y if d.y >= 0.0 else -h.y, h.z if d.z >= 0.0 else -h.z)

    def mass_props(self, density):
        h = self.half
        m = density * 8.0 * h.x * h.y * h.z
        return [m, mat3_diag(m / 3.0 * (h.y * h.y + h.z * h.z), m / 3.0 * (h.x * h.x + h.z * h.z),
                             m / 3.0 * (h.x * h.x + h.y * h.y))]

    def signed_distance_local(self, p):
        h = self.half
        qx = abs(p.x) - h.x
        qy = abs(p.y) - h.y
        qz = abs(p.z) - h.z
        if qx > 0.0 or qy > 0.0 or qz > 0.0:
            ox = max(qx, 0.0)
            oy = max(qy, 0.0)
            oz = max(qz, 0.0)
            out = Vec3(ox if p.x >= 0.0 else -ox, oy if p.y >= 0.0 else -oy, oz if p.z >= 0.0 else -oz)
            l = out.length()
            if l > EPS:
                return [l, out * (1.0 / l)]
        return PolyShape.signed_distance_local(self, p)

    def to_dict(self):
        return {"kind": "box", "half": self.half.as_list()}

    def describe(self):
        h = self.half
        return f"box {h.x:.3f}x{h.y:.3f}x{h.z:.3f}"


class Capsule(Shape):
    # segmento de (0,-h,0) a (0,h,0) com raio r
    def __init__(self, radius, half_height):
        super().__init__("capsule")
        self.radius = radius
        self.half_height = half_height

    def support_local(self, d):
        n = d.normalized() * self.radius
        if d.y >= 0.0:
            return Vec3(n.x, n.y + self.half_height, n.z)
        return Vec3(n.x, n.y - self.half_height, n.z)

    def bounding_radius(self):
        return self.radius + self.half_height

    def segment(self, tf):
        a = Vec3(0.0, self.half_height, 0.0)
        return [tf.apply(-a), tf.apply(a)]

    def mass_props(self, density):
        r = self.radius
        h = self.half_height * 2.0
        mc = density * math.pi * r * r * h
        ms = density * 4.0 / 3.0 * math.pi * r * r * r
        iy = mc * r * r * 0.5 + ms * 0.4 * r * r
        ix = mc * (r * r * 0.25 + h * h / 12.0) + ms * (0.4 * r * r + h * h * 0.25 + 0.375 * r * h)
        return [mc + ms, mat3_diag(ix, iy, ix)]

    def closest_on_axis(self, p):
        y = max(-self.half_height, min(self.half_height, p.y))
        return Vec3(0.0, y, 0.0)

    def signed_distance_local(self, p):
        c = self.closest_on_axis(p)
        dv = p - c
        l = dv.length()
        if l < EPS:
            return [-self.radius, Vec3(1.0, 0.0, 0.0)]
        return [l - self.radius, dv * (1.0 / l)]

    def raycast_local(self, o, d, maxt):
        # cilindro infinito e as duas esferas, fica a menor
        best = None
        r = self.radius
        a = d.x * d.x + d.z * d.z
        if a > EPS:
            b = o.x * d.x + o.z * d.z
            c = o.x * o.x + o.z * o.z - r * r
            disc = b * b - a * c
            if disc >= 0.0:
                t = (-b - math.sqrt(disc)) / a
                if t >= 0.0 and t <= maxt:
                    y = o.y + d.y * t
                    if abs(y) <= self.half_height:
                        p = o + d * t
                        best = [t, Vec3(p.x, 0.0, p.z).normalized()]
        for sgn in [-1.0, 1.0]:
            cen = Vec3(0.0, sgn * self.half_height, 0.0)
            oc = o - cen
            b = oc.dot(d)
            c = oc.dot(oc) - r * r
            disc = b * b - c
            if disc >= 0.0:
                t = -b - math.sqrt(disc)
                if t >= 0.0 and t <= maxt and (best is None or t < best[0]):
                    best = [t, (oc + d * t).normalized()]
        return best

    def to_dict(self):
        return {"kind": "capsule", "radius": self.radius, "half_height": self.half_height}

    def describe(self):
        return f"capsule r={self.radius:.3f} h={self.half_height:.3f}"


def _same_plane(f, n, d):
    return f[0].dot(n) > 1.0 - 1e-6 and abs(f[2] - d) < 1e-6


class ConvexHull(PolyShape):
    def __init__(self, points):
        super().__init__("hull")
        self.source = [p.copy() for p in points]
        # pontos repetidos saem por igualdade exata (Vec3 tem __eq__ e __hash__)
        pts = []
        seen = set()
        for p in points:
            if p in seen:
                continue
            seen.add(p)
            pts.append(p)
        self.duplicates = len(points) - len(pts)
        planes = self.find_planes(pts)
        faces = self.build_faces(pts, planes)
        # centro de massa e volume por tetraedros a partir de um ponto interior
        inner = Vec3()
        used = self.face_vertices(faces)
        for v in used:
            inner = inner + v
        inner = inner * (1.0 / len(used))
        vol = 0.0
        cen = Vec3()
        for f in faces:
            vs = f[1]
            for i in range(1, len(vs) - 1):
                a = vs[0] - inner
                b = vs[i] - inner
                c = vs[i + 1] - inner
                v6 = a.dot(b.cross(c))
                vol += v6
                cen = cen + (a + b + c) * (v6 * 0.25)
        self.volume = vol / 6.0
        com = inner + cen * (1.0 / vol)
        shifted = [p - com for p in used]
        self.verts = shifted
        self.faces = self.build_faces(shifted, self.find_planes(shifted))
        self.offset = com

    def find_planes(self, pts):
        planes = []
        n_pts = len(pts)
        for i in range(n_pts):
            for j in range(i + 1, n_pts):
                for k in range(j + 1, n_pts):
                    n = (pts[j] - pts[i]).cross(pts[k] - pts[i])
                    l = n.length()
                    if l < 1e-9:
                        continue
                    n = n * (1.0 / l)
                    d = n.dot(pts[i])
                    above = 0
                    below = 0
                    for p in pts:
                        s = n.dot(p) - d
                        if s > 1e-7:
                            above += 1
                        elif s < -1e-7:
                            below += 1
                    if above > 0 and below > 0:
                        continue
                    if above > 0:
                        n = -n
                        d = -d
                    known = False
                    for f in planes:
                        if _same_plane(f, n, d):
                            known = True
                            break
                    if not known:
                        planes.append([n, None, d])
        return planes

    def build_faces(self, pts, planes):
        faces = []
        for pl in planes:
            n = pl[0]
            d = pl[2]
            on = [p for p in pts if abs(n.dot(p) - d) < 1e-7]
            c = Vec3()
            for p in on:
                c = c + p
            c = c * (1.0 / len(on))
            u = n.any_perpendicular()
            v = n.cross(u)
            keyed = []
            for p in on:
                q = p - c
                keyed.append([math.atan2(v.dot(q), u.dot(q)), p])
            keyed.sort(key=lambda kv: kv[0])
            faces.append(make_face(n, [kv[1] for kv in keyed]))
        return faces

    def face_vertices(self, faces):
        out = []
        for f in faces:
            for p in f[1]:
                seen = False
                for q in out:
                    if (p - q).length2() < 1e-14:
                        seen = True
                        break
                if not seen:
                    out.append(p)
        return out

    def mass_props(self, density):
        # tensor de inercia pela covariancia de cada tetraedro (origem no centro de massa)
        cov = Mat3([0.0] * 9)
        canon = Mat3([2.0, 1.0, 1.0, 1.0, 2.0, 1.0, 1.0, 1.0, 2.0]) * (1.0 / 120.0)
        mass = 0.0
        for f in self.faces:
            vs = f[1]
            for i in range(1, len(vs) - 1):
                a = vs[0]
                b = vs[i]
                c = vs[i + 1]
                cols = Mat3([a.x, b.x, c.x, a.y, b.y, c.y, a.z, b.z, c.z])
                det = cols.det()
                cov = cov + cols * canon * cols.transpose() * det
                mass += det / 6.0
        mass *= density
        cov = cov * density
        tr = cov.at(0, 0) + cov.at(1, 1) + cov.at(2, 2)
        inertia = mat3_diag(tr, tr, tr) - cov
        return [mass, inertia]

    def to_dict(self):
        return {"kind": "hull", "points": [p.as_list() for p in self.source]}

    def describe(self):
        i = self.mass_props(1.0)[1]
        return (f"hull v={len(self.verts)} f={len(self.faces)} dup={self.duplicates} vol={self.volume:.4f} "
                f"I=({i[0].x:.6f},{i[1].y:.6f},{i[2].z:.6f})")


class Triangle(PolyShape):
    # um triangulo do terreno, em coordenadas do mundo, com faces nos dois lados
    def __init__(self, a, b, c):
        super().__init__("triangle")
        self.verts = [a, b, c]
        n = (b - a).cross(c - a).normalized()
        self.normal = n
        self.faces = [make_face(n, [a, b, c]), make_face(-n, [a, c, b])]

    def closest_point(self, p):
        # Ericson, 5.1.5
        a = self.verts[0]
        b = self.verts[1]
        c = self.verts[2]
        ab = b - a
        ac = c - a
        ap = p - a
        d1 = ab.dot(ap)
        d2 = ac.dot(ap)
        if d1 <= 0.0 and d2 <= 0.0:
            return a
        bp = p - b
        d3 = ab.dot(bp)
        d4 = ac.dot(bp)
        if d3 >= 0.0 and d4 <= d3:
            return b
        vc = d1 * d4 - d3 * d2
        if vc <= 0.0 and d1 >= 0.0 and d3 <= 0.0:
            return a + ab * (d1 / (d1 - d3))
        cp = p - c
        d5 = ab.dot(cp)
        d6 = ac.dot(cp)
        if d6 >= 0.0 and d5 <= d6:
            return c
        vb = d5 * d2 - d1 * d6
        if vb <= 0.0 and d2 >= 0.0 and d6 <= 0.0:
            return a + ac * (d2 / (d2 - d6))
        va = d3 * d6 - d5 * d4
        if va <= 0.0 and (d4 - d3) >= 0.0 and (d5 - d6) >= 0.0:
            return b + (c - b) * ((d4 - d3) / ((d4 - d3) + (d5 - d6)))
        denom = 1.0 / (va + vb + vc)
        return a + ab * (vb * denom) + ac * (vc * denom)

    def raycast_local(self, o, d, maxt):
        # Moller-Trumbore
        a = self.verts[0]
        e1 = self.verts[1] - a
        e2 = self.verts[2] - a
        pv = d.cross(e2)
        det = e1.dot(pv)
        if abs(det) < 1e-12:
            return None
        inv = 1.0 / det
        tv = o - a
        u = tv.dot(pv) * inv
        if u < 0.0 or u > 1.0:
            return None
        qv = tv.cross(e1)
        v = d.dot(qv) * inv
        if v < 0.0 or u + v > 1.0:
            return None
        t = e2.dot(qv) * inv
        if t < 0.0 or t > maxt:
            return None
        n = self.normal if self.normal.dot(d) < 0.0 else -self.normal
        return [t, n]


class Heightfield(Shape):
    # grelha de (nx+1) x (nz+1) alturas, centrada na origem local; so estatica
    def __init__(self, nx, nz, cell, heights):
        super().__init__("heightfield")
        self.nx = nx
        self.nz = nz
        self.cell = cell
        self.heights = heights
        self.x0 = -nx * cell * 0.5
        self.z0 = -nz * cell * 0.5
        self.tri_cache = {}
        lo = 1e30
        hi = -1e30
        for h in heights:
            lo = min(lo, h)
            hi = max(hi, h)
        self.hmin = lo
        self.hmax = hi

    def height(self, i, j):
        return self.heights[j * (self.nx + 1) + i]

    def vertex(self, i, j):
        return Vec3(self.x0 + i * self.cell, self.height(i, j), self.z0 + j * self.cell)

    def compute_aabb(self, tf):
        return [tf.pos + Vec3(self.x0, self.hmin, self.z0),
                tf.pos + Vec3(-self.x0, self.hmax, -self.z0)]

    def support_local(self, d):
        return Vec3(-self.x0 if d.x >= 0.0 else self.x0, self.hmax if d.y >= 0.0 else self.hmin,
                    -self.z0 if d.z >= 0.0 else self.z0)

    def cell_range(self, lo, hi):
        i0 = int(math.floor((lo.x - self.x0) / self.cell))
        i1 = int(math.floor((hi.x - self.x0) / self.cell))
        j0 = int(math.floor((lo.z - self.z0) / self.cell))
        j1 = int(math.floor((hi.z - self.z0) / self.cell))
        return [max(i0, 0), min(i1, self.nx - 1), max(j0, 0), min(j1, self.nz - 1)]

    def triangle(self, i, j, k, tf):
        key = (i, j, k)
        if key in self.tri_cache:
            return self.tri_cache[key]
        p00 = tf.pos + self.vertex(i, j)
        p10 = tf.pos + self.vertex(i + 1, j)
        p01 = tf.pos + self.vertex(i, j + 1)
        p11 = tf.pos + self.vertex(i + 1, j + 1)
        if k == 0:
            t = Triangle(p00, p01, p11)
        else:
            t = Triangle(p00, p11, p10)
        self.tri_cache[key] = t
        return t

    def triangles_in(self, lo, hi, tf):
        # os triangulos cujas celulas tocam a caixa [lo, hi] (em mundo)
        r = self.cell_range(lo - tf.pos, hi - tf.pos)
        out = []
        if lo.y > tf.pos.y + self.hmax:
            return out
        for j in range(r[2], r[3] + 1):
            for i in range(r[0], r[1] + 1):
                for k in range(2):
                    out.append(self.triangle(i, j, k, tf))
        return out

    def surface_at(self, x, z):
        # altura e normal da superficie em (x, z) locais; None fora da grelha
        fx = (x - self.x0) / self.cell
        fz = (z - self.z0) / self.cell
        i = int(math.floor(fx))
        j = int(math.floor(fz))
        if i < 0 or j < 0 or i >= self.nx or j >= self.nz:
            return None
        u = fx - i
        v = fz - j
        h00 = self.height(i, j)
        h10 = self.height(i + 1, j)
        h01 = self.height(i, j + 1)
        h11 = self.height(i + 1, j + 1)
        c = self.cell
        if v >= u:
            # triangulo (p00, p01, p11)
            h = h00 + (h11 - h01) * u + (h01 - h00) * v
            n = Vec3(-(h11 - h01) / c, 1.0, -(h01 - h00) / c).normalized()
        else:
            h = h00 + (h10 - h00) * u + (h11 - h10) * v
            n = Vec3(-(h10 - h00) / c, 1.0, -(h11 - h10) / c).normalized()
        return [h, n]

    def signed_distance_local(self, p):
        s = self.surface_at(p.x, p.z)
        if s is None:
            return [1e30, Vec3(0.0, 1.0, 0.0)]
        # distancia vertical projetada na normal
        return [(p.y - s[0]) * s[1].y, s[1]]

    def raycast(self, tf, o, d, maxt):
        end = o + d * maxt
        lo = o.min_with(end)
        hi = o.max_with(end)
        best = None
        for t in self.triangles_in(lo, hi, tf):
            hit = t.raycast_local(o, d, maxt)
            if hit is not None and (best is None or hit[0] < best[0]):
                best = hit
        return best

    def to_dict(self):
        return {"kind": "heightfield", "nx": self.nx, "nz": self.nz, "cell": self.cell, "heights": list(self.heights)}

    def describe(self):
        return f"heightfield {self.nx}x{self.nz} cell={self.cell:.3f} h=[{self.hmin:.3f},{self.hmax:.3f}]"


def shape_from_dict(d):
    k = d["kind"]
    if k == "sphere":
        return Sphere(d["radius"])
    if k == "box":
        h = d["half"]
        return Box(h[0], h[1], h[2])
    if k == "capsule":
        return Capsule(d["radius"], d["half_height"])
    if k == "hull":
        return ConvexHull([vec_from_list(p) for p in d["points"]])
    if k == "heightfield":
        return Heightfield(d["nx"], d["nz"], d["cell"], d["heights"])
    raise ValueError("unknown shape " + str(k))
