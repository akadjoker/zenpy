# vmath.py: Vec3, Quat, Mat3 e Transform para o motor physics3d.
import math


class Vec3:
    def __init__(self, x=0.0, y=0.0, z=0.0):
        self.x = x
        self.y = y
        self.z = z

    def __add__(self, o):
        return Vec3(self.x + o.x, self.y + o.y, self.z + o.z)

    def __sub__(self, o):
        return Vec3(self.x - o.x, self.y - o.y, self.z - o.z)

    def __mul__(self, s):
        return Vec3(self.x * s, self.y * s, self.z * s)

    def __rmul__(self, s):
        return Vec3(self.x * s, self.y * s, self.z * s)

    def __truediv__(self, s):
        inv = 1.0 / s
        return Vec3(self.x * inv, self.y * inv, self.z * inv)

    def __neg__(self):
        return Vec3(-self.x, -self.y, -self.z)

    def __getitem__(self, i):
        if i == 0:
            return self.x
        if i == 1:
            return self.y
        if i == 2:
            return self.z
        raise IndexError("Vec3 index out of range")

    def __eq__(self, o):
        if not isinstance(o, Vec3):
            return False
        return self.x == o.x and self.y == o.y and self.z == o.z

    def __hash__(self):
        return hash((self.x, self.y, self.z))

    def __repr__(self):
        return f"Vec3({self.x:.4f}, {self.y:.4f}, {self.z:.4f})"

    def dot(self, o):
        return self.x * o.x + self.y * o.y + self.z * o.z

    def cross(self, o):
        return Vec3(self.y * o.z - self.z * o.y, self.z * o.x - self.x * o.z, self.x * o.y - self.y * o.x)

    def mul(self, o):
        return Vec3(self.x * o.x, self.y * o.y, self.z * o.z)

    def length2(self):
        return self.x * self.x + self.y * self.y + self.z * self.z

    def length(self):
        return math.sqrt(self.x * self.x + self.y * self.y + self.z * self.z)

    def normalized(self):
        l = self.length()
        if l < 1e-12:
            return Vec3(0.0, 0.0, 0.0)
        inv = 1.0 / l
        return Vec3(self.x * inv, self.y * inv, self.z * inv)

    def copy(self):
        return Vec3(self.x, self.y, self.z)

    def as_list(self):
        return [self.x, self.y, self.z]

    def min_with(self, o):
        return Vec3(min(self.x, o.x), min(self.y, o.y), min(self.z, o.z))

    def max_with(self, o):
        return Vec3(max(self.x, o.x), max(self.y, o.y), max(self.z, o.z))

    def abs_vec(self):
        return Vec3(abs(self.x), abs(self.y), abs(self.z))

    def any_perpendicular(self):
        # um vetor unitario perpendicular (para as tangentes do atrito)
        if abs(self.x) > 0.57735:
            return Vec3(self.y, -self.x, 0.0).normalized()
        return Vec3(0.0, self.z, -self.y).normalized()


def vec_from_list(xs):
    return Vec3(xs[0], xs[1], xs[2])


ZERO = Vec3(0.0, 0.0, 0.0)
UP = Vec3(0.0, 1.0, 0.0)


class Quat:
    def __init__(self, w=1.0, x=0.0, y=0.0, z=0.0):
        self.w = w
        self.x = x
        self.y = y
        self.z = z

    def __mul__(self, o):
        return Quat(self.w * o.w - self.x * o.x - self.y * o.y - self.z * o.z,
                    self.w * o.x + self.x * o.w + self.y * o.z - self.z * o.y,
                    self.w * o.y - self.x * o.z + self.y * o.w + self.z * o.x,
                    self.w * o.z + self.x * o.y - self.y * o.x + self.z * o.w)

    def __eq__(self, o):
        if not isinstance(o, Quat):
            return False
        return self.w == o.w and self.x == o.x and self.y == o.y and self.z == o.z

    def __hash__(self):
        return hash((self.w, self.x, self.y, self.z))

    def __neg__(self):
        return Quat(-self.w, -self.x, -self.y, -self.z)

    def conj(self):
        return Quat(self.w, -self.x, -self.y, -self.z)

    def length(self):
        return math.sqrt(self.w * self.w + self.x * self.x + self.y * self.y + self.z * self.z)

    def normalized(self):
        l = self.length()
        if l < 1e-12:
            return Quat(1.0, 0.0, 0.0, 0.0)
        inv = 1.0 / l
        return Quat(self.w * inv, self.x * inv, self.y * inv, self.z * inv)

    def rotate(self, v):
        # v + 2w(q x v) + 2 q x (q x v)
        qx = self.x
        qy = self.y
        qz = self.z
        tx = 2.0 * (qy * v.z - qz * v.y)
        ty = 2.0 * (qz * v.x - qx * v.z)
        tz = 2.0 * (qx * v.y - qy * v.x)
        return Vec3(v.x + self.w * tx + (qy * tz - qz * ty),
                    v.y + self.w * ty + (qz * tx - qx * tz),
                    v.z + self.w * tz + (qx * ty - qy * tx))

    def inv_rotate(self, v):
        return self.conj().rotate(v)

    def integrate(self, w, dt):
        # q' = q + 0.5 dt (w,0) q
        h = 0.5 * dt
        dq = Quat(0.0, w.x * h, w.y * h, w.z * h) * self
        return Quat(self.w + dq.w, self.x + dq.x, self.y + dq.y, self.z + dq.z).normalized()

    def to_mat3(self):
        w = self.w
        x = self.x
        y = self.y
        z = self.z
        return Mat3([1.0 - 2.0 * (y * y + z * z), 2.0 * (x * y - w * z), 2.0 * (x * z + w * y),
                     2.0 * (x * y + w * z), 1.0 - 2.0 * (x * x + z * z), 2.0 * (y * z - w * x),
                     2.0 * (x * z - w * y), 2.0 * (y * z + w * x), 1.0 - 2.0 * (x * x + y * y)])

    def vector_part(self):
        return Vec3(self.x, self.y, self.z)

    def as_list(self):
        return [self.w, self.x, self.y, self.z]


def quat_axis_angle(axis, angle):
    a = axis.normalized()
    s = math.sin(angle * 0.5)
    return Quat(math.cos(angle * 0.5), a.x * s, a.y * s, a.z * s)


def quat_from_list(xs):
    return Quat(xs[0], xs[1], xs[2], xs[3])


class Mat3:
    def __init__(self, m=None):
        if m is None:
            self.m = [1.0, 0.0, 0.0, 0.0, 1.0, 0.0, 0.0, 0.0, 1.0]
        else:
            self.m = m

    def __getitem__(self, i):
        # uma linha
        m = self.m
        return Vec3(m[3 * i], m[3 * i + 1], m[3 * i + 2])

    def at(self, r, c):
        return self.m[3 * r + c]

    def __add__(self, o):
        a = self.m
        b = o.m
        return Mat3([a[i] + b[i] for i in range(9)])

    def __sub__(self, o):
        a = self.m
        b = o.m
        return Mat3([a[i] - b[i] for i in range(9)])

    def __neg__(self):
        return Mat3([-v for v in self.m])

    def __mul__(self, o):
        a = self.m
        if isinstance(o, Vec3):
            return Vec3(a[0] * o.x + a[1] * o.y + a[2] * o.z,
                        a[3] * o.x + a[4] * o.y + a[5] * o.z,
                        a[6] * o.x + a[7] * o.y + a[8] * o.z)
        if isinstance(o, Mat3):
            b = o.m
            r = []
            for i in range(3):
                for j in range(3):
                    r.append(a[3 * i] * b[j] + a[3 * i + 1] * b[3 + j] + a[3 * i + 2] * b[6 + j])
            return Mat3(r)
        return Mat3([v * o for v in a])

    def __eq__(self, o):
        if not isinstance(o, Mat3):
            return False
        return self.m == o.m

    def __hash__(self):
        return hash(tuple(self.m))

    def transpose(self):
        a = self.m
        return Mat3([a[0], a[3], a[6], a[1], a[4], a[7], a[2], a[5], a[8]])

    def det(self):
        a = self.m
        return (a[0] * (a[4] * a[8] - a[5] * a[7]) - a[1] * (a[3] * a[8] - a[5] * a[6])
                + a[2] * (a[3] * a[7] - a[4] * a[6]))

    def inverse(self):
        a = self.m
        d = self.det()
        if abs(d) < 1e-30:
            return Mat3([0.0] * 9)
        inv = 1.0 / d
        return Mat3([(a[4] * a[8] - a[5] * a[7]) * inv, (a[2] * a[7] - a[1] * a[8]) * inv,
                     (a[1] * a[5] - a[2] * a[4]) * inv,
                     (a[5] * a[6] - a[3] * a[8]) * inv, (a[0] * a[8] - a[2] * a[6]) * inv,
                     (a[2] * a[3] - a[0] * a[5]) * inv,
                     (a[3] * a[7] - a[4] * a[6]) * inv, (a[1] * a[6] - a[0] * a[7]) * inv,
                     (a[0] * a[4] - a[1] * a[3]) * inv])

    def as_list(self):
        return list(self.m)


def mat3_diag(x, y, z):
    return Mat3([x, 0.0, 0.0, 0.0, y, 0.0, 0.0, 0.0, z])


def mat3_skew(v):
    return Mat3([0.0, -v.z, v.y, v.z, 0.0, -v.x, -v.y, v.x, 0.0])


def mat3_outer(a, b):
    return Mat3([a.x * b.x, a.x * b.y, a.x * b.z, a.y * b.x, a.y * b.y, a.y * b.z, a.z * b.x, a.z * b.y, a.z * b.z])


class Transform:
    def __init__(self, pos=None, rot=None):
        self.pos = pos if pos is not None else Vec3()
        self.rot = rot if rot is not None else Quat()

    def apply(self, p):
        return self.rot.rotate(p) + self.pos

    def inv_apply(self, p):
        return self.rot.inv_rotate(p - self.pos)

    def rotate(self, v):
        return self.rot.rotate(v)

    def inv_rotate(self, v):
        return self.rot.inv_rotate(v)

    def __mul__(self, o):
        return Transform(self.apply(o.pos), (self.rot * o.rot).normalized())

    def inverse(self):
        ic = self.rot.conj()
        return Transform(ic.rotate(-self.pos), ic)


def fmt_vec(v):
    return f"{v.x:.6f},{v.y:.6f},{v.z:.6f}"


def fmt_quat(q):
    return f"{q.w:.6f},{q.x:.6f},{q.y:.6f},{q.z:.6f}"


class Hasher:
    # FNV-1a de 32 bits sobre as strings que se lhe dao
    def __init__(self):
        self.h = 2166136261
        self.count = 0

    def feed(self, s):
        h = self.h
        for ch in s:
            h = ((h ^ ord(ch)) * 16777619) & 0xFFFFFFFF
        self.h = h
        self.count += 1

    def hexdigest(self):
        return f"{self.h:08x}"
