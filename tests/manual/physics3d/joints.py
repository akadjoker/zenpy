# joints.py: juntas por impulsos. Esferica (com cone), dobradica (limites e motor), deslizante (limites) e mola.
import math
from vmath import Vec3, Quat, mat3_diag, mat3_skew, vec_from_list, quat_from_list
from solver import tangent_mass

BETA = 0.2


def angular_mass(a, b, u):
    k = u.dot(a.inv_inertia_world * u) + u.dot(b.inv_inertia_world * u)
    if k <= 1e-12:
        return 0.0
    return 1.0 / k


def apply_angular(a, b, imp):
    a.apply_angular_impulse(-imp)
    b.apply_angular_impulse(imp)


def rel_angvel(a, b):
    return b.angvel - a.angvel


class AngularRow:
    # uma linha angular escalar com impulso acumulado e limites
    def __init__(self):
        self.axis = Vec3()
        self.mass = 0.0
        self.target = 0.0
        self.acc = 0.0
        self.lo = -1e30
        self.hi = 1e30
        self.active = False

    def setup(self, a, b, axis, target, lo, hi):
        self.axis = axis
        self.mass = angular_mass(a, b, axis)
        self.target = target
        self.lo = lo
        self.hi = hi
        self.active = True

    def warm(self, a, b):
        if self.active and self.acc != 0.0:
            apply_angular(a, b, self.axis * self.acc)

    def solve(self, a, b):
        if not self.active:
            return
        rel = self.axis.dot(rel_angvel(a, b))
        lam = (self.target - rel) * self.mass
        old = self.acc
        self.acc = max(self.lo, min(self.hi, old + lam))
        lam = self.acc - old
        apply_angular(a, b, self.axis * lam)


class Joint:
    next_serial = 0

    def __init__(self, kind, a, b):
        self.kind = kind
        self.a = a
        self.b = b
        self.id = -1
        self.collide = False

    def bodies(self):
        return [self.a, self.b]

    def prepare(self, dt):
        pass

    def warm_start(self):
        pass

    def solve(self):
        pass

    def base_dict(self):
        return {"kind": self.kind, "id": self.id, "a": self.a.id, "b": self.b.id, "collide": self.collide}

    def describe(self):
        return f"{self.kind} {self.a.id}-{self.b.id}"


class PointPart:
    # o ponto comum de duas ancoras (3 linhas resolvidas juntas com a inversa 3x3)
    def __init__(self, a, b, pivot):
        self.local_a = a.tf.inv_apply(pivot)
        self.local_b = b.tf.inv_apply(pivot)
        self.acc = Vec3()
        self.ra = Vec3()
        self.rb = Vec3()
        self.mass = None
        self.bias = Vec3()

    def prepare(self, a, b, dt):
        self.ra = a.rot.rotate(self.local_a)
        self.rb = b.rot.rotate(self.local_b)
        m = a.inv_mass + b.inv_mass
        k = mat3_diag(m, m, m)
        if a.inv_mass > 0.0:
            sa = mat3_skew(self.ra)
            k = k - sa * a.inv_inertia_world * sa
        if b.inv_mass > 0.0:
            sb = mat3_skew(self.rb)
            k = k - sb * b.inv_inertia_world * sb
        self.mass = k.inverse()
        err = (b.pos + self.rb) - (a.pos + self.ra)
        self.bias = err * (BETA / dt)

    def warm(self, a, b):
        a.apply_impulse(-self.acc, self.ra)
        b.apply_impulse(self.acc, self.rb)

    def solve(self, a, b):
        cdot = b.vel + b.angvel.cross(self.rb) - a.vel - a.angvel.cross(self.ra)
        imp = self.mass * (-(cdot + self.bias))
        self.acc = self.acc + imp
        a.apply_impulse(-imp, self.ra)
        b.apply_impulse(imp, self.rb)

    def error(self, a, b):
        return ((b.pos + b.rot.rotate(self.local_b)) - (a.pos + a.rot.rotate(self.local_a))).length()

    def to_dict(self):
        return {"la": self.local_a.as_list(), "lb": self.local_b.as_list(), "acc": self.acc.as_list()}

    def load(self, d):
        self.local_a = vec_from_list(d["la"])
        self.local_b = vec_from_list(d["lb"])
        self.acc = vec_from_list(d["acc"])


class BallJoint(Joint):
    def __init__(self, a, b, pivot, twist_axis=None, cone=None):
        super().__init__("ball", a, b)
        self.point = PointPart(a, b, pivot)
        self.cone = cone
        ax = twist_axis if twist_axis is not None else Vec3(0.0, 1.0, 0.0)
        self.axis_a = a.rot.inv_rotate(ax)
        self.axis_b = b.rot.inv_rotate(ax)
        self.swing = AngularRow()

    def prepare(self, dt):
        a = self.a
        b = self.b
        self.point.prepare(a, b, dt)
        self.swing.active = False
        if self.cone is not None:
            axa = a.rot.rotate(self.axis_a)
            axb = b.rot.rotate(self.axis_b)
            c = max(-1.0, min(1.0, axa.dot(axb)))
            angle = math.acos(c)
            if angle > self.cone:
                n = axa.cross(axb)
                if n.length2() > 1e-12:
                    n = n.normalized()
                    self.swing.setup(a, b, n, -BETA / dt * (angle - self.cone), -1e30, 0.0)
        if not self.swing.active:
            self.swing.acc = 0.0

    def warm_start(self):
        self.point.warm(self.a, self.b)
        self.swing.warm(self.a, self.b)

    def solve(self):
        self.swing.solve(self.a, self.b)
        self.point.solve(self.a, self.b)

    def to_dict(self):
        d = self.base_dict()
        d["point"] = self.point.to_dict()
        d["cone"] = self.cone
        d["axa"] = self.axis_a.as_list()
        d["axb"] = self.axis_b.as_list()
        d["swing"] = self.swing.acc
        return d

    def load(self, d):
        self.point.load(d["point"])
        self.axis_a = vec_from_list(d["axa"])
        self.axis_b = vec_from_list(d["axb"])
        self.swing.acc = d["swing"]


class HingeJoint(Joint):
    def __init__(self, a, b, pivot, axis, lo=None, hi=None):
        super().__init__("hinge", a, b)
        self.point = PointPart(a, b, pivot)
        ax = axis.normalized()
        perp = ax.any_perpendicular()
        self.axis_a = a.rot.inv_rotate(ax)
        self.axis_b = b.rot.inv_rotate(ax)
        self.ref_a = a.rot.inv_rotate(perp)
        self.ref_b = b.rot.inv_rotate(perp)
        self.lo = lo
        self.hi = hi
        self.motor_on = False
        self.motor_speed = 0.0
        self.motor_max = 0.0
        self.max_motor_torque = 0.0
        self.align1 = AngularRow()
        self.align2 = AngularRow()
        self.limit = AngularRow()
        self.motor = AngularRow()
        self.angle = 0.0

    def set_motor(self, speed, max_torque):
        self.motor_on = True
        self.motor_speed = speed
        self.max_motor_torque = max_torque

    def current_angle(self):
        a = self.a
        b = self.b
        axa = a.rot.rotate(self.axis_a)
        ra = a.rot.rotate(self.ref_a)
        rb = b.rot.rotate(self.ref_b)
        return math.atan2(ra.cross(rb).dot(axa), ra.dot(rb))

    def prepare(self, dt):
        a = self.a
        b = self.b
        self.point.prepare(a, b, dt)
        axa = a.rot.rotate(self.axis_a)
        axb = b.rot.rotate(self.axis_b)
        u1 = axa.any_perpendicular()
        u2 = axa.cross(u1)
        err = axa.cross(axb)
        k = BETA / dt
        self.align1.setup(a, b, u1, -k * err.dot(u1), -1e30, 1e30)
        self.align2.setup(a, b, u2, -k * err.dot(u2), -1e30, 1e30)
        self.angle = self.current_angle()
        self.limit.active = False
        if self.lo is not None and self.angle < self.lo:
            self.limit.setup(a, b, axa, k * (self.lo - self.angle), 0.0, 1e30)
        elif self.hi is not None and self.angle > self.hi:
            self.limit.setup(a, b, axa, -k * (self.angle - self.hi), -1e30, 0.0)
        if not self.limit.active:
            self.limit.acc = 0.0
        if self.motor_on:
            mx = self.max_motor_torque * dt
            self.motor.setup(a, b, axa, self.motor_speed, -mx, mx)
        else:
            self.motor.active = False
            self.motor.acc = 0.0

    def warm_start(self):
        a = self.a
        b = self.b
        self.point.warm(a, b)
        self.align1.warm(a, b)
        self.align2.warm(a, b)
        self.limit.warm(a, b)
        self.motor.warm(a, b)

    def solve(self):
        a = self.a
        b = self.b
        self.motor.solve(a, b)
        self.limit.solve(a, b)
        self.align1.solve(a, b)
        self.align2.solve(a, b)
        self.point.solve(a, b)

    def to_dict(self):
        d = self.base_dict()
        d["point"] = self.point.to_dict()
        d["axes"] = [self.axis_a.as_list(), self.axis_b.as_list(), self.ref_a.as_list(), self.ref_b.as_list()]
        d["lo"] = self.lo
        d["hi"] = self.hi
        d["motor"] = [self.motor_on, self.motor_speed, self.max_motor_torque]
        d["acc"] = [self.align1.acc, self.align2.acc, self.limit.acc, self.motor.acc]
        return d

    def load(self, d):
        self.point.load(d["point"])
        ax = d["axes"]
        self.axis_a = vec_from_list(ax[0])
        self.axis_b = vec_from_list(ax[1])
        self.ref_a = vec_from_list(ax[2])
        self.ref_b = vec_from_list(ax[3])
        mo = d["motor"]
        self.motor_on = mo[0]
        self.motor_speed = mo[1]
        self.max_motor_torque = mo[2]
        acc = d["acc"]
        self.align1.acc = acc[0]
        self.align2.acc = acc[1]
        self.limit.acc = acc[2]
        self.motor.acc = acc[3]


class LinearRow:
    # uma linha linear escalar no ponto pb de B, com o braco de A ate la
    def __init__(self):
        self.dir = Vec3()
        self.ra = Vec3()
        self.rb = Vec3()
        self.mass = 0.0
        self.target = 0.0
        self.acc = 0.0
        self.lo = -1e30
        self.hi = 1e30
        self.active = False

    def setup(self, a, b, d, ra, rb, target, lo, hi):
        self.dir = d
        self.ra = ra
        self.rb = rb
        self.mass = tangent_mass(a, b, ra, rb, d)
        self.target = target
        self.lo = lo
        self.hi = hi
        self.active = True

    def warm(self, a, b):
        if self.active and self.acc != 0.0:
            imp = self.dir * self.acc
            a.apply_impulse(-imp, self.ra)
            b.apply_impulse(imp, self.rb)

    def solve(self, a, b):
        if not self.active:
            return
        dv = b.vel + b.angvel.cross(self.rb) - a.vel - a.angvel.cross(self.ra)
        lam = (self.target - dv.dot(self.dir)) * self.mass
        old = self.acc
        self.acc = max(self.lo, min(self.hi, old + lam))
        lam = self.acc - old
        imp = self.dir * lam
        a.apply_impulse(-imp, self.ra)
        b.apply_impulse(imp, self.rb)


class SliderJoint(Joint):
    def __init__(self, a, b, axis, lo, hi):
        super().__init__("slider", a, b)
        self.axis_a = a.rot.inv_rotate(axis.normalized())
        self.local_a = a.tf.inv_apply(b.pos)
        self.local_b = Vec3()
        self.q0 = a.rot.conj() * b.rot
        self.lo = lo
        self.hi = hi
        self.rows = [AngularRow(), AngularRow(), AngularRow()]
        self.perp = [LinearRow(), LinearRow()]
        self.limit = LinearRow()
        self.offset = 0.0

    def prepare(self, dt):
        a = self.a
        b = self.b
        k = BETA / dt
        qt = a.rot * self.q0
        dq = b.rot * qt.conj()
        if dq.w < 0.0:
            dq = -dq
        err = dq.vector_part() * 2.0
        axes = [Vec3(1.0, 0.0, 0.0), Vec3(0.0, 1.0, 0.0), Vec3(0.0, 0.0, 1.0)]
        for i in range(3):
            self.rows[i].setup(a, b, axes[i], -k * err.dot(axes[i]), -1e30, 1e30)
        pa = a.pos + a.rot.rotate(self.local_a)
        rb = b.rot.rotate(self.local_b)
        pb = b.pos + rb
        d = pb - pa
        ra = pb - a.pos
        ax = a.rot.rotate(self.axis_a)
        p1 = ax.any_perpendicular()
        p2 = ax.cross(p1)
        self.perp[0].setup(a, b, p1, ra, rb, -k * d.dot(p1), -1e30, 1e30)
        self.perp[1].setup(a, b, p2, ra, rb, -k * d.dot(p2), -1e30, 1e30)
        x = d.dot(ax)
        self.offset = x
        self.limit.active = False
        if x < self.lo:
            self.limit.setup(a, b, ax, ra, rb, k * (self.lo - x), 0.0, 1e30)
        elif x > self.hi:
            self.limit.setup(a, b, ax, ra, rb, -k * (x - self.hi), -1e30, 0.0)
        if not self.limit.active:
            self.limit.acc = 0.0

    def warm_start(self):
        a = self.a
        b = self.b
        for r in self.rows:
            r.warm(a, b)
        for r in self.perp:
            r.warm(a, b)
        self.limit.warm(a, b)

    def solve(self):
        a = self.a
        b = self.b
        self.limit.solve(a, b)
        for r in self.rows:
            r.solve(a, b)
        for r in self.perp:
            r.solve(a, b)

    def to_dict(self):
        d = self.base_dict()
        d["axis"] = self.axis_a.as_list()
        d["la"] = self.local_a.as_list()
        d["q0"] = self.q0.as_list()
        d["lo"] = self.lo
        d["hi"] = self.hi
        d["acc"] = [r.acc for r in self.rows] + [r.acc for r in self.perp] + [self.limit.acc]
        return d

    def load(self, d):
        self.axis_a = vec_from_list(d["axis"])
        self.local_a = vec_from_list(d["la"])
        self.q0 = quat_from_list(d["q0"])
        acc = d["acc"]
        for i in range(3):
            self.rows[i].acc = acc[i]
        self.perp[0].acc = acc[3]
        self.perp[1].acc = acc[4]
        self.limit.acc = acc[5]


class SpringJoint(Joint):
    # mola amortecida entre duas ancoras: uma forca por passo, sem iteracoes
    def __init__(self, a, b, pa, pb, rest, stiffness, damping):
        super().__init__("spring", a, b)
        self.local_a = a.tf.inv_apply(pa)
        self.local_b = b.tf.inv_apply(pb)
        self.rest = rest
        self.stiffness = stiffness
        self.damping = damping
        self.length = rest
        self.collide = True

    def prepare(self, dt):
        a = self.a
        b = self.b
        ra = a.rot.rotate(self.local_a)
        rb = b.rot.rotate(self.local_b)
        d = (b.pos + rb) - (a.pos + ra)
        l = d.length()
        self.length = l
        if l < 1e-9:
            return
        n = d * (1.0 / l)
        rel = (b.velocity_at(b.pos + rb) - a.velocity_at(a.pos + ra)).dot(n)
        f = self.stiffness * (l - self.rest) + self.damping * rel
        imp = n * (f * dt)
        a.apply_impulse(imp, ra)
        b.apply_impulse(-imp, rb)

    def to_dict(self):
        d = self.base_dict()
        d["la"] = self.local_a.as_list()
        d["lb"] = self.local_b.as_list()
        d["k"] = [self.rest, self.stiffness, self.damping]
        return d

    def load(self, d):
        self.local_a = vec_from_list(d["la"])
        self.local_b = vec_from_list(d["lb"])
