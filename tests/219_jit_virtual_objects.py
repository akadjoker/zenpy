# J40 step 8d-2: objects that are never made (virtual). An instance an inline method returns stays as fields in the
# JIT's area until something needs a real one: a list, a call that is not inline, or an exit to the interpreter.
# Each case is one way that went wrong while it was written. Expected values from CPython.
import math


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

    def length_sq(self):
        return self.x * self.x + self.y * self.y

    def perp(self):
        return V2(-self.y, self.x)


class V3:
    def __init__(self, x, y, z):
        self.x = x
        self.y = y
        self.z = z

    def __add__(self, o):
        return V3(self.x + o.x, self.y + o.y, self.z + o.z)

    def __sub__(self, o):
        return V3(self.x - o.x, self.y - o.y, self.z - o.z)

    def __truediv__(self, s):
        return V3(self.x / s, self.y / s, self.z / s)

    def dot(self, o):
        return self.x * o.x + self.y * o.y + self.z * o.z

    def length(self):
        return math.sqrt(self.dot(self))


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

    def conj(self):
        return Quat(self.w, -self.x, -self.y, -self.z)

    def rotate(self, v):
        q = Quat(0.0, v.x, v.y, v.z)
        r = self * q * self.conj()
        return V3(r.x, r.y, r.z)


# `v * -0.5` on a virtual: the constant goes into a register that still held the virtual perp() result
def mulk(n):
    pos = [V2(0.0, 0.0), V2(1.0, 0.0), V2(1.0, 1.0), V2(0.0, 1.0)]
    for it in range(n):
        grads = []
        wsum = 0.0
        for k in range(4):
            g = (pos[(k + 1) % 4] - pos[(k + 3) % 4]).perp() * -0.5
            grads.append(g)
            wsum += g.length_sq()
        s = -0.001 / (wsum + 0.5)
        for k in range(4):
            pos[k] = pos[k] + grads[k] * s
    return pos


p = mulk(400)
print("mulk %.9f %.9f %.9f" % (p[0].x, p[2].y, p[3].x))


# `(a - b).perp()`: perp needs its self real, so the call is tried again with it made real; the receiver copy
# for the call has to be of the real one, not of the old value of that register
def receiver(pos, out, n):
    for k in range(n):
        p = pos[k]
        g = p - pos[k + 1]
        out[k] = g.perp()


pos = [V2(float(i), float(i * i)) for i in range(6)]
out = [None] * 5
for i in range(300):
    receiver(pos, out, 5)
print("receiver", ["%.1f %.1f" % (g.x, g.y) for g in out])


# a check failing inside a method inline in the loop (length gets an int now and then), with virtuals of the loop
# alive: the exit has to make the loop's virtuals real too, not only the method's
def exits(ps, n):
    t = 0.0
    for i in range(n):
        a = ps[i % len(ps)]
        b = ps[(i + 1) % len(ps)]
        pa = a + V3(0, 1, 0)
        pb = b - V3(0, 1, 0)
        gap = pb - pa
        dist = gap.length()
        n3 = gap / dist
        t += n3.dot(pa - a) + pb.x + pa.y
    return t


ps = [V3(float(i), 2.0 * i * i, 0.5) for i in range(7)]
ps[3] = V3(3, 18, 1)  # ints, and ps[4] too: dot() gives an int there, sqrt's float check fails
ps[4] = V3(4, 32, 1)
print("exits %.6f" % exits(ps, 3000))


# a method call that is not inline (too deep) between virtuals: what the register held before the call (a Quat)
# must not be taken as the class of what it holds after (a V3)
class Box:
    def __init__(self, k):
        self.rot = Quat(0.9, 0.1 * k, 0.2, 0.3)
        self.inv = V3(1.0 + k, 2.0, 3.0)

    def world(self, v):
        local = self.rot.conj().rotate(v)
        local = V3(local.x * self.inv.x, local.y * self.inv.y, local.z * self.inv.z)
        return self.rot.rotate(local)


def shapes(bs, n):
    t = 0.0
    for i in range(n):
        b = bs[i % len(bs)]
        r = V3(0.1, 0.2 * (i % 5), 0.3)
        w = b.world(r - V3(0.0, 0.1, 0.0))
        t += w.dot(r)
    return t


print("shapes %.6f" % shapes([Box(k) for k in range(4)], 1200))


# a virtual stored in a list and kept, another dropped, one read after the store: aliases share one object
def keep(n):
    kept = []
    s = 0.0
    for i in range(n):
        a = V2(float(i), 1.0)
        b = a + V2(0.5, 0.5)
        c = b
        if i % 100 == 0:
            kept.append(c)
        s += b.x + c.y
    return s, len(kept), kept[3] is kept[3], kept[2].x


s, nk, same, x2 = keep(1000)
print("keep %.1f %d %s %.1f" % (s, nk, same, x2))
