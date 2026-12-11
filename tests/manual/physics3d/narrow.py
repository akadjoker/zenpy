# narrow.py: GJK (distancia e intersecao), EPA, casos rapidos, recorte de faces e raycast contra as formas.
import math
from vmath import Vec3, Transform
from shapes import Sphere, Box, Capsule, Heightfield, Triangle

CONTACT_MARGIN = 0.02
GJK_ITERS = 48
EPA_ITERS = 48


class Stats:
    def __init__(self):
        self.gjk_calls = 0
        self.gjk_iters = 0
        self.epa_calls = 0
        self.epa_fail = 0
        self.fast_calls = 0
        self.clip_calls = 0

    def reset(self):
        self.gjk_calls = 0
        self.gjk_iters = 0
        self.epa_calls = 0
        self.epa_fail = 0
        self.fast_calls = 0
        self.clip_calls = 0


STATS = Stats()


class SupportPoint:
    def __init__(self, w, a, b):
        self.w = w
        self.a = a
        self.b = b


def minkowski_support(sa, ta, sb, tb, d):
    pa = sa.support(ta, d)
    pb = sb.support(tb, -d)
    return SupportPoint(pa - pb, pa, pb)


def closest_segment(s):
    a = s[0].w
    b = s[1].w
    ab = b - a
    den = ab.length2()
    if den < 1e-18:
        return [a, [s[0]], [1.0]]
    t = -a.dot(ab) / den
    if t <= 0.0:
        return [a, [s[0]], [1.0]]
    if t >= 1.0:
        return [b, [s[1]], [1.0]]
    return [a + ab * t, [s[0], s[1]], [1.0 - t, t]]


def closest_triangle(s):
    # ponto do triangulo mais perto da origem (Ericson 5.1.5 com p = 0), com os pesos
    a = s[0].w
    b = s[1].w
    c = s[2].w
    ab = b - a
    ac = c - a
    ap = -a
    d1 = ab.dot(ap)
    d2 = ac.dot(ap)
    if d1 <= 0.0 and d2 <= 0.0:
        return [a, [s[0]], [1.0]]
    bp = -b
    d3 = ab.dot(bp)
    d4 = ac.dot(bp)
    if d3 >= 0.0 and d4 <= d3:
        return [b, [s[1]], [1.0]]
    vc = d1 * d4 - d3 * d2
    if vc <= 0.0 and d1 >= 0.0 and d3 <= 0.0:
        t = d1 / (d1 - d3)
        return [a + ab * t, [s[0], s[1]], [1.0 - t, t]]
    cp = -c
    d5 = ab.dot(cp)
    d6 = ac.dot(cp)
    if d6 >= 0.0 and d5 <= d6:
        return [c, [s[2]], [1.0]]
    vb = d5 * d2 - d1 * d6
    if vb <= 0.0 and d2 >= 0.0 and d6 <= 0.0:
        t = d2 / (d2 - d6)
        return [a + ac * t, [s[0], s[2]], [1.0 - t, t]]
    va = d3 * d6 - d5 * d4
    if va <= 0.0 and (d4 - d3) >= 0.0 and (d5 - d6) >= 0.0:
        t = (d4 - d3) / ((d4 - d3) + (d5 - d6))
        return [b + (c - b) * t, [s[1], s[2]], [1.0 - t, t]]
    den = va + vb + vc
    if abs(den) < 1e-30:
        return [a, [s[0]], [1.0]]
    den = 1.0 / den
    v = vb * den
    w = vc * den
    return [a + ab * v + ac * w, [s[0], s[1], s[2]], [1.0 - v - w, v, w]]


def origin_outside_face(a, b, c, d):
    # a origem esta do lado oposto a d em relacao ao plano abc?
    n = (b - a).cross(c - a)
    sa = n.dot(-a)
    sd = n.dot(d - a)
    return sa * sd < 0.0


def closest_tetra(s):
    best = None
    faces = [[0, 1, 2, 3], [0, 3, 1, 2], [0, 2, 3, 1], [1, 3, 2, 0]]
    for f in faces:
        if origin_outside_face(s[f[0]].w, s[f[1]].w, s[f[2]].w, s[f[3]].w):
            r = closest_triangle([s[f[0]], s[f[1]], s[f[2]]])
            if best is None or r[0].length2() < best[0].length2():
                best = r
    if best is None:
        return [Vec3(0.0, 0.0, 0.0), s, [0.25, 0.25, 0.25, 0.25]]
    return best


class GJKResult:
    def __init__(self):
        self.intersect = False
        self.distance = 0.0
        self.pa = None
        self.pb = None
        self.normal = None      # de A para B
        self.simplex = []


def gjk(sa, ta, sb, tb):
    STATS.gjk_calls += 1
    res = GJKResult()
    d = tb.pos - ta.pos
    if d.length2() < 1e-12:
        d = Vec3(1.0, 0.0, 0.0)
    p = minkowski_support(sa, ta, sb, tb, -d)
    simplex = [p]
    v = p.w
    weights = [1.0]
    for it in range(GJK_ITERS):
        STATS.gjk_iters += 1
        vl2 = v.length2()
        if vl2 < 1e-14:
            res.intersect = True
            break
        p = minkowski_support(sa, ta, sb, tb, -v)
        if vl2 - v.dot(p.w) <= 1e-10 * vl2 + 1e-14:
            break
        dup = False
        for q in simplex:
            if (q.w - p.w).length2() < 1e-16:
                dup = True
        if dup:
            break
        simplex.append(p)
        n = len(simplex)
        if n == 2:
            r = closest_segment(simplex)
        elif n == 3:
            r = closest_triangle(simplex)
        else:
            r = closest_tetra(simplex)
        nv = r[0]
        if nv.length2() >= vl2 and n < 4:
            # sem progresso numerico: fica o anterior
            simplex.pop()
            break
        v = nv
        simplex = r[1]
        weights = r[2]
        if len(simplex) == 4:
            res.intersect = True
            break
    res.simplex = simplex
    if res.intersect:
        return res
    pa = Vec3()
    pb = Vec3()
    for i in range(len(simplex)):
        pa = pa + simplex[i].a * weights[i]
        pb = pb + simplex[i].b * weights[i]
    res.pa = pa
    res.pb = pb
    res.distance = v.length()
    if res.distance > 1e-9:
        res.normal = v * (-1.0 / res.distance)
    else:
        res.intersect = True
    return res


AXES = [Vec3(1.0, 0.0, 0.0), Vec3(-1.0, 0.0, 0.0), Vec3(0.0, 1.0, 0.0), Vec3(0.0, -1.0, 0.0),
        Vec3(0.0, 0.0, 1.0), Vec3(0.0, 0.0, -1.0)]


def blow_up(simplex, sa, ta, sb, tb):
    # completa o simplex ate um tetraedro nao degenerado
    pts = list(simplex)
    for ax in AXES:
        if len(pts) >= 4:
            break
        p = minkowski_support(sa, ta, sb, tb, ax)
        if len(pts) == 1:
            ok = (p.w - pts[0].w).length2() > 1e-12
        elif len(pts) == 2:
            ok = (pts[1].w - pts[0].w).cross(p.w - pts[0].w).length2() > 1e-14
        else:
            n = (pts[1].w - pts[0].w).cross(pts[2].w - pts[0].w)
            ok = abs(n.dot(p.w - pts[0].w)) > 1e-10
        if ok:
            pts.append(p)
    if len(pts) == 3:
        n = (pts[1].w - pts[0].w).cross(pts[2].w - pts[0].w)
        for sgn in [1.0, -1.0]:
            p = minkowski_support(sa, ta, sb, tb, n * sgn)
            if abs(n.dot(p.w - pts[0].w)) > 1e-10:
                pts.append(p)
                break
    return pts


class EPAFace:
    def __init__(self, i0, i1, i2, pts):
        self.i0 = i0
        self.i1 = i1
        self.i2 = i2
        a = pts[i0].w
        n = (pts[i1].w - a).cross(pts[i2].w - a)
        l = n.length()
        self.ok = l > 1e-14
        if self.ok:
            self.normal = n * (1.0 / l)
        else:
            self.normal = Vec3(0.0, 1.0, 0.0)
        self.dist = self.normal.dot(a)


def epa(simplex, sa, ta, sb, tb):
    # devolve [normal de A para B, profundidade, pa, pb] ou None
    STATS.epa_calls += 1
    pts = blow_up(simplex, sa, ta, sb, tb)
    if len(pts) < 4:
        STATS.epa_fail += 1
        return None
    # orienta o tetraedro para fora
    n = (pts[1].w - pts[0].w).cross(pts[2].w - pts[0].w)
    if n.dot(pts[3].w - pts[0].w) > 0.0:
        t = pts[1]
        pts[1] = pts[2]
        pts[2] = t
    faces = [EPAFace(0, 1, 2, pts), EPAFace(0, 3, 1, pts), EPAFace(0, 2, 3, pts), EPAFace(1, 3, 2, pts)]
    best = None
    for it in range(EPA_ITERS):
        best = None
        for f in faces:
            if f.ok and (best is None or f.dist < best.dist):
                best = f
        if best is None:
            STATS.epa_fail += 1
            return None
        p = minkowski_support(sa, ta, sb, tb, best.normal)
        gain = p.w.dot(best.normal) - best.dist
        if gain < 1e-6:
            break
        # tira as faces que veem o ponto novo e junta o horizonte
        edges = {}
        order = []
        keep = []
        for f in faces:
            if f.normal.dot(p.w - pts[f.i0].w) > 1e-10:
                for e in [(f.i0, f.i1), (f.i1, f.i2), (f.i2, f.i0)]:
                    rev = (e[1], e[0])
                    if rev in edges:
                        edges[rev] = False
                    else:
                        edges[e] = True
                        order.append(e)
            else:
                keep.append(f)
        pts.append(p)
        ni = len(pts) - 1
        for e in order:
            if edges[e]:
                keep.append(EPAFace(e[0], e[1], ni, pts))
        faces = keep
    if best is None:
        return None
    # baricentricas da projecao da origem na face
    a = pts[best.i0]
    b = pts[best.i1]
    c = pts[best.i2]
    proj = best.normal * best.dist
    bc = barycentric(proj, a.w, b.w, c.w)
    pa = a.a * bc[0] + b.a * bc[1] + c.a * bc[2]
    pb = a.b * bc[0] + b.b * bc[1] + c.b * bc[2]
    return [best.normal, best.dist, pa, pb]


def barycentric(p, a, b, c):
    v0 = b - a
    v1 = c - a
    v2 = p - a
    d00 = v0.dot(v0)
    d01 = v0.dot(v1)
    d11 = v1.dot(v1)
    d20 = v2.dot(v0)
    d21 = v2.dot(v1)
    den = d00 * d11 - d01 * d01
    if abs(den) < 1e-30:
        return [1.0, 0.0, 0.0]
    v = (d11 * d20 - d01 * d21) / den
    w = (d00 * d21 - d01 * d20) / den
    return [1.0 - v - w, v, w]


class ContactPoint:
    # um ponto de contacto em mundo: pa em A, pb em B, normal de A para B, sep < 0 a penetrar
    def __init__(self, pa, pb, normal, sep):
        self.pa = pa
        self.pb = pb
        self.normal = normal
        self.sep = sep


def flip_points(pts):
    return [ContactPoint(p.pb, p.pa, -p.normal, p.sep) for p in pts]


def sphere_sphere(a, ta, b, tb):
    STATS.fast_calls += 1
    d = tb.pos - ta.pos
    l = d.length()
    sep = l - a.radius - b.radius
    if sep > CONTACT_MARGIN:
        return []
    n = d * (1.0 / l) if l > 1e-9 else Vec3(0.0, 1.0, 0.0)
    return [ContactPoint(ta.pos + n * a.radius, tb.pos - n * b.radius, n, sep)]


def sphere_box(s, ts, b, tb):
    # a esfera e A, a caixa e B
    STATS.fast_calls += 1
    c = tb.inv_apply(ts.pos)
    h = b.half
    q = Vec3(max(-h.x, min(h.x, c.x)), max(-h.y, min(h.y, c.y)), max(-h.z, min(h.z, c.z)))
    d = c - q
    l2 = d.length2()
    if l2 > 1e-14:
        l = math.sqrt(l2)
        sep = l - s.radius
        if sep > CONTACT_MARGIN:
            return []
        nl = d * (-1.0 / l)
    else:
        # o centro esta dentro: sai pela face mais perto
        dx = h.x - abs(c.x)
        dy = h.y - abs(c.y)
        dz = h.z - abs(c.z)
        if dx <= dy and dx <= dz:
            nl = Vec3(-1.0 if c.x > 0.0 else 1.0, 0.0, 0.0)
            q = Vec3(h.x if c.x > 0.0 else -h.x, c.y, c.z)
            sep = -dx - s.radius
        elif dy <= dz:
            nl = Vec3(0.0, -1.0 if c.y > 0.0 else 1.0, 0.0)
            q = Vec3(c.x, h.y if c.y > 0.0 else -h.y, c.z)
            sep = -dy - s.radius
        else:
            nl = Vec3(0.0, 0.0, -1.0 if c.z > 0.0 else 1.0)
            q = Vec3(c.x, c.y, h.z if c.z > 0.0 else -h.z)
            sep = -dz - s.radius
    n = tb.rotate(nl)
    return [ContactPoint(ts.pos + n * s.radius, tb.apply(q), n, sep)]


def sphere_triangle(s, ts, tri):
    q = tri.closest_point(ts.pos)
    d = q - ts.pos
    l = d.length()
    sep = l - s.radius
    if sep > CONTACT_MARGIN:
        return []
    if l > 1e-9:
        n = d * (1.0 / l)
    else:
        n = -tri.normal
    return [ContactPoint(ts.pos + n * s.radius, q, n, sep)]


def world_face(tf, f):
    return [tf.rotate(f[0]), [tf.apply(v) for v in f[1]]]


def best_face(shape, tf, n, sign):
    best = None
    bd = -2.0
    for f in shape.faces_local():
        d = tf.rotate(f[0]).dot(n) * sign
        if d > bd:
            bd = d
            best = f
    return [best, bd]


def clip_polygon(poly, n, d):
    # Sutherland-Hodgman: fica a parte com n.p <= d
    out = []
    cnt = len(poly)
    if cnt == 0:
        return out
    for i in range(cnt):
        a = poly[i]
        b = poly[(i + 1) % cnt]
        da = n.dot(a) - d
        db = n.dot(b) - d
        if da <= 0.0:
            out.append(a)
        if (da < 0.0 and db > 0.0) or (da > 0.0 and db < 0.0):
            t = da / (da - db)
            out.append(a + (b - a) * t)
    return out


def clip_segment(p0, p1, n, d):
    d0 = n.dot(p0) - d
    d1 = n.dot(p1) - d
    if d0 > 0.0 and d1 > 0.0:
        return None
    if d0 > 0.0:
        p0 = p0 + (p1 - p0) * (d0 / (d0 - d1))
    elif d1 > 0.0:
        p1 = p0 + (p1 - p0) * (d0 / (d0 - d1))
    return [p0, p1]


def reduce_points(pts):
    # fica com 4: o mais fundo, o mais longe dele, o que da mais area, e o que mais afasta do triangulo
    if len(pts) <= 4:
        return pts
    first = 0
    for i in range(len(pts)):
        if pts[i].sep < pts[first].sep:
            first = i
    a = pts[first].pb
    second = -1
    bd = -1.0
    for i in range(len(pts)):
        d = (pts[i].pb - a).length2()
        if d > bd:
            bd = d
            second = i
    b = pts[second].pb
    third = -1
    ba = -1.0
    for i in range(len(pts)):
        if i == first or i == second:
            continue
        ar = (pts[i].pb - a).cross(pts[i].pb - b).length2()
        if ar > ba:
            ba = ar
            third = i
    c = pts[third].pb
    fourth = -1
    bf = -1.0
    for i in range(len(pts)):
        if i == first or i == second or i == third:
            continue
        p = pts[i].pb
        s = (p - a).length2() + (p - b).length2() + (p - c).length2()
        if s > bf:
            bf = s
            fourth = i
    return [pts[first], pts[second], pts[third], pts[fourth]]


def face_clip_points(sa, ta, sb, tb, n):
    # varios pontos a partir das faces de referencia e incidente; None se o contacto e aresta-aresta
    STATS.clip_calls += 1
    fa = best_face(sa, ta, n, 1.0)
    fb = best_face(sb, tb, n, -1.0)
    if fa[1] < 0.7 and fb[1] < 0.7:
        return None
    if fa[1] >= fb[1] - 1e-3:
        ref = world_face(ta, fa[0])
        inc = world_face(tb, fb[0])
        ref_is_a = True
    else:
        ref = world_face(tb, fb[0])
        inc = world_face(ta, fa[0])
        ref_is_a = False
    nr = ref[0]
    rv = ref[1]
    poly = inc[1]
    cnt = len(rv)
    for i in range(cnt):
        e = rv[(i + 1) % cnt] - rv[i]
        side = e.cross(nr)
        sl = side.length()
        if sl < 1e-12:
            continue
        side = side * (1.0 / sl)
        poly = clip_polygon(poly, side, side.dot(rv[i]))
        if not poly:
            return []
    out = []
    r0 = rv[0]
    for p in poly:
        s = nr.dot(p - r0)
        if s > CONTACT_MARGIN:
            continue
        q = p - nr * s
        if ref_is_a:
            out.append(ContactPoint(q, p, nr, s))
        else:
            out.append(ContactPoint(p, q, -nr, s))
    return reduce_points(out)


def capsule_poly_points(cap, tc, poly, tp, n, cap_is_a):
    # capsula deitada numa face: os dois extremos do segmento recortados pela face
    # n vai da capsula para o poliedro
    seg = cap.segment(tc)
    axis = (seg[1] - seg[0]).normalized()
    if abs(axis.dot(n)) > 0.3:
        return None
    fr = best_face(poly, tp, n, -1.0)
    if fr[1] < 0.7:
        return None
    ref = world_face(tp, fr[0])
    nr = ref[0]
    rv = ref[1]
    p0 = seg[0]
    p1 = seg[1]
    cnt = len(rv)
    for i in range(cnt):
        e = rv[(i + 1) % cnt] - rv[i]
        side = e.cross(nr)
        sl = side.length()
        if sl < 1e-12:
            continue
        side = side * (1.0 / sl)
        r = clip_segment(p0, p1, side, side.dot(rv[i]))
        if r is None:
            return []
        p0 = r[0]
        p1 = r[1]
    out = []
    for p in [p0, p1]:
        s = nr.dot(p - rv[0]) - cap.radius
        if s > CONTACT_MARGIN:
            continue
        on_cap = p - nr * cap.radius
        on_poly = on_cap - nr * s
        if cap_is_a:
            out.append(ContactPoint(on_cap, on_poly, -nr, s))
        else:
            out.append(ContactPoint(on_poly, on_cap, nr, s))
    return out


def convex_convex(sa, ta, sb, tb):
    # devolve [pontos, persistente]; persistente quer dizer "um ponto so: junta aos antigos"
    g = gjk(sa, ta, sb, tb)
    if not g.intersect:
        if g.distance > CONTACT_MARGIN:
            return [[], False]
        n = g.normal
        pa = g.pa
        pb = g.pb
        sep = g.distance
    else:
        e = epa(g.simplex, sa, ta, sb, tb)
        if e is None:
            return [[], False]
        n = e[0]
        sep = -e[1]
        pa = e[2]
        pb = e[3]
    if sa.is_poly() and sb.is_poly():
        pts = face_clip_points(sa, ta, sb, tb, n)
        if pts is not None:
            return [pts, False]
    elif isinstance(sa, Capsule) and sb.is_poly():
        pts = capsule_poly_points(sa, ta, sb, tb, n, True)
        if pts is not None:
            return [pts, False]
    elif isinstance(sb, Capsule) and sa.is_poly():
        pts = capsule_poly_points(sb, tb, sa, ta, -n, False)
        if pts is not None:
            return [pts, False]
    return [[ContactPoint(pa, pb, n, sep)], True]


def collide_heightfield(hf, th, other, to, hf_is_a):
    lo_hi = other.compute_aabb(to)
    m = Vec3(CONTACT_MARGIN, CONTACT_MARGIN, CONTACT_MARGIN)
    tris = hf.triangles_in(lo_hi[0] - m, lo_hi[1] + m, th)
    pts = []
    single = True
    ident = Transform()
    for tri in tris:
        if isinstance(other, Sphere):
            r = sphere_triangle(other, to, tri)
        else:
            rr = convex_convex(other, to, tri, ident)
            r = rr[0]
            if not rr[1]:
                single = False
        for p in r:
            # so contactos que empurram para cima do terreno (a normal vai da forma para o terreno)
            if p.normal.dot(tri.normal) < 0.0:
                pts.append(p)
    pts = reduce_points(pts)
    if hf_is_a:
        pts = flip_points(pts)
    return [pts, single and len(pts) <= 1]


def collide(sa, ta, sb, tb):
    if isinstance(sa, Heightfield):
        return collide_heightfield(sa, ta, sb, tb, True)
    if isinstance(sb, Heightfield):
        return collide_heightfield(sb, tb, sa, ta, False)
    if isinstance(sa, Sphere):
        if isinstance(sb, Sphere):
            return [sphere_sphere(sa, ta, sb, tb), True]
        if isinstance(sb, Box):
            return [sphere_box(sa, ta, sb, tb), True]
    elif isinstance(sb, Sphere) and isinstance(sa, Box):
        return [flip_points(sphere_box(sb, tb, sa, ta)), True]
    return convex_convex(sa, ta, sb, tb)


def overlap(sa, ta, sb, tb):
    # interseccao booleana (areas e o controlador de personagem)
    if isinstance(sb, Heightfield):
        lo_hi = sa.compute_aabb(ta)
        for tri in sb.triangles_in(lo_hi[0], lo_hi[1], tb):
            if gjk(sa, ta, tri, Transform()).intersect:
                return True
        return False
    if isinstance(sa, Sphere) and isinstance(sb, Sphere):
        r = sa.radius + sb.radius
        return (tb.pos - ta.pos).length2() <= r * r
    return gjk(sa, ta, sb, tb).intersect


def raycast_shape(shape, tf, o, d, maxt):
    # devolve [t, normal em mundo] ou None
    if isinstance(shape, Heightfield):
        return shape.raycast(tf, o, d, maxt)
    lo = tf.inv_apply(o)
    ld = tf.inv_rotate(d)
    hit = shape.raycast_local(lo, ld, maxt)
    if hit is None:
        return None
    return [hit[0], tf.rotate(hit[1])]
