# solver.py: manifolds persistentes e o solver de impulsos sequenciais (atrito em dois eixos, restituicao, Baumgarte).
import math
from vmath import Vec3, vec_from_list
from narrow import CONTACT_MARGIN, reduce_points

BAUMGARTE = 0.2
SLOP = 0.005
RESTITUTION_THRESHOLD = 1.0
MATCH_DIST2 = 0.05 * 0.05


class ManifoldPoint:
    def __init__(self, local_a, local_b, normal, sep):
        self.local_a = local_a
        self.local_b = local_b
        self.normal = normal
        self.sep = sep
        self.pa = Vec3()
        self.pb = Vec3()
        self.acc_n = 0.0
        self.acc_t1 = 0.0
        self.acc_t2 = 0.0
        self.ra = Vec3()
        self.rb = Vec3()
        self.t1 = Vec3()
        self.t2 = Vec3()
        self.mass_n = 0.0
        self.mass_t1 = 0.0
        self.mass_t2 = 0.0
        self.target = 0.0
        self.age = 0

    def to_dict(self):
        return {"la": self.local_a.as_list(), "lb": self.local_b.as_list(), "n": self.normal.as_list(),
                "sep": self.sep, "an": self.acc_n, "a1": self.acc_t1, "a2": self.acc_t2, "age": self.age}


def point_from_dict(d):
    p = ManifoldPoint(vec_from_list(d["la"]), vec_from_list(d["lb"]), vec_from_list(d["n"]), d["sep"])
    p.acc_n = d["an"]
    p.acc_t1 = d["a1"]
    p.acc_t2 = d["a2"]
    p.age = d["age"]
    return p


class Manifold:
    def __init__(self, a, b):
        self.a = a
        self.b = b
        self.key = (a.id, b.id)
        self.points = []
        self.friction = math.sqrt(a.friction * b.friction)
        self.restitution = max(a.restitution, b.restitution)

    def touching(self):
        for p in self.points:
            if p.sep < CONTACT_MARGIN * 0.5:
                return True
        return False

    def refresh_world(self):
        ta = self.a.tf
        tb = self.b.tf
        for p in self.points:
            p.pa = ta.apply(p.local_a)
            p.pb = tb.apply(p.local_b)

    def update(self, contacts, persistent):
        ta = self.a.tf
        tb = self.b.tf
        fresh = []
        for c in contacts:
            mp = ManifoldPoint(ta.inv_apply(c.pa), tb.inv_apply(c.pb), c.normal, c.sep)
            mp.pa = c.pa
            mp.pb = c.pb
            fresh.append(mp)
        old = self.points
        if persistent:
            # os pontos antigos continuam se ainda estao perto e no sitio
            kept = []
            for p in old:
                pa = ta.apply(p.local_a)
                pb = tb.apply(p.local_b)
                sep = (pb - pa).dot(p.normal)
                if sep > CONTACT_MARGIN:
                    continue
                drift = (pb - pa) - p.normal * sep
                if drift.length2() > MATCH_DIST2:
                    continue
                if fresh and p.normal.dot(fresh[0].normal) < 0.95:
                    continue
                p.pa = pa
                p.pb = pb
                p.sep = sep
                kept.append(p)
            for f in fresh:
                best = -1
                bd = MATCH_DIST2
                for i in range(len(kept)):
                    d = (kept[i].pb - f.pb).length2()
                    if d < bd:
                        bd = d
                        best = i
                if best >= 0:
                    k = kept[best]
                    f.acc_n = k.acc_n
                    f.acc_t1 = k.acc_t1
                    f.acc_t2 = k.acc_t2
                    f.age = k.age
                    kept[best] = f
                else:
                    kept.append(f)
            self.points = reduce_points(kept)
        else:
            # um conjunto novo: herda os impulsos do ponto antigo mais perto
            for f in fresh:
                best = None
                bd = MATCH_DIST2
                for p in old:
                    d = (p.local_a - f.local_a).length2()
                    if d < bd:
                        bd = d
                        best = p
                if best is not None:
                    f.acc_n = best.acc_n
                    f.acc_t1 = best.acc_t1
                    f.acc_t2 = best.acc_t2
                    f.age = best.age
            self.points = fresh
        for p in self.points:
            p.age += 1

    def to_dict(self):
        return {"a": self.a.id, "b": self.b.id, "points": [p.to_dict() for p in self.points]}


def tangent_mass(body_a, body_b, ra, rb, n):
    k = body_a.inv_mass + body_b.inv_mass
    if body_a.inv_mass > 0.0:
        k += n.dot((body_a.inv_inertia_world * ra.cross(n)).cross(ra))
    if body_b.inv_mass > 0.0:
        k += n.dot((body_b.inv_inertia_world * rb.cross(n)).cross(rb))
    if k <= 1e-12:
        return 0.0
    return 1.0 / k


class ContactSolver:
    def __init__(self):
        self.manifolds = []
        self.iterations = 10

    def prepare(self, manifolds, dt):
        self.manifolds = manifolds
        inv_dt = 1.0 / dt
        for m in manifolds:
            a = m.a
            b = m.b
            for p in m.points:
                n = p.normal
                p.ra = p.pa - a.pos
                p.rb = p.pb - b.pos
                p.mass_n = tangent_mass(a, b, p.ra, p.rb, n)
                p.t1 = n.any_perpendicular()
                p.t2 = n.cross(p.t1)
                p.mass_t1 = tangent_mass(a, b, p.ra, p.rb, p.t1)
                p.mass_t2 = tangent_mass(a, b, p.ra, p.rb, p.t2)
                dv = b.velocity_at(p.pb) - a.velocity_at(p.pa)
                vn = dv.dot(n)
                if p.sep > 0.0:
                    target = -p.sep * inv_dt
                else:
                    target = BAUMGARTE * inv_dt * max(-p.sep - SLOP, 0.0)
                if vn < -RESTITUTION_THRESHOLD and m.restitution > 0.0:
                    target = max(target, -m.restitution * vn)
                p.target = target

    def warm_start(self):
        for m in self.manifolds:
            a = m.a
            b = m.b
            for p in m.points:
                imp = p.normal * p.acc_n + p.t1 * p.acc_t1 + p.t2 * p.acc_t2
                a.apply_impulse(-imp, p.ra)
                b.apply_impulse(imp, p.rb)

    def solve(self):
        for m in self.manifolds:
            a = m.a
            b = m.b
            mu = m.friction
            for p in m.points:
                # atrito nos dois eixos, limitado pelo impulso normal
                dv = b.vel + b.angvel.cross(p.rb) - a.vel - a.angvel.cross(p.ra)
                limit = mu * p.acc_n
                lam = -dv.dot(p.t1) * p.mass_t1
                old = p.acc_t1
                p.acc_t1 = max(-limit, min(limit, old + lam))
                lam = p.acc_t1 - old
                imp = p.t1 * lam
                a.apply_impulse(-imp, p.ra)
                b.apply_impulse(imp, p.rb)
                dv = b.vel + b.angvel.cross(p.rb) - a.vel - a.angvel.cross(p.ra)
                lam = -dv.dot(p.t2) * p.mass_t2
                old = p.acc_t2
                p.acc_t2 = max(-limit, min(limit, old + lam))
                lam = p.acc_t2 - old
                imp = p.t2 * lam
                a.apply_impulse(-imp, p.ra)
                b.apply_impulse(imp, p.rb)
                # normal
                dv = b.vel + b.angvel.cross(p.rb) - a.vel - a.angvel.cross(p.ra)
                vn = dv.dot(p.normal)
                lam = (p.target - vn) * p.mass_n
                old = p.acc_n
                p.acc_n = max(old + lam, 0.0)
                lam = p.acc_n - old
                imp = p.normal * lam
                a.apply_impulse(-imp, p.ra)
                b.apply_impulse(imp, p.rb)
