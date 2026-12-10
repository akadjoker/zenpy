# J40 step 8d: methods run inline inside methods run inline (normalized -> length -> dot). Each case leaves from
# the innermost one, so every frame of the chain has to be made, or changes what the chain was compiled for.
import math


class V:
    def __init__(self, x, y, z):
        self.x = x
        self.y = y
        self.z = z

    def __add__(self, o):
        return V(self.x + o.x, self.y + o.y, self.z + o.z)

    def __sub__(self, o):
        return V(self.x - o.x, self.y - o.y, self.z - o.z)

    def __truediv__(self, k):
        return V(self.x / k, self.y / k, self.z / k)

    def dot(self, o):
        return self.x * o.x + self.y * o.y + self.z * o.z

    def length(self):
        return math.sqrt(self.dot(self))

    def normalized(self):
        ln = self.length()
        if ln < 1e-12:
            return V(0.0, 0.0, 0.0)
        return self / ln

    def inv_len(self):
        return 1.0 / self.length()

    def far(self, o):
        return (self - o).length()


class W:
    """dot without z: a W reaching V's chain leaves from the innermost method"""

    def __init__(self, x, y):
        self.x = x
        self.y = y


def show(v):
    return "%.6f %.6f %.6f" % (v.x, v.y, v.z)


# plain chain, many times
def chain(n):
    t = 0.0
    acc = V(0.0, 0.0, 0.0)
    for i in range(n):
        a = V(1.0 + i, 2.0, 3.0 - i)
        t += a.length()
        acc = acc + a.normalized()
    return t, acc


t, acc = chain(300)
print("chain %.6f" % t, show(acc))


# the innermost method divides by zero: the error comes from inside three frames
def zero(n):
    out = []
    for i in range(n):
        v = V(float(i % 3), 0.0, 0.0)
        try:
            out.append(v.inv_len())
        except ZeroDivisionError as e:
            out.append("zero")
    return out


r = zero(60)
print("zero", r[:4], r.count("zero"))


# an argument without z reaches dot from far (V - W): AttributeError from two frames in
def mixed(n):
    out = 0
    for i in range(n):
        a = V(1.0 * i, 1.0, 1.0)
        b = V(0.5, 0.5, 0.5) if i % 7 else W(0.5, 0.5)
        try:
            out += int(a.far(b) * 100)
        except AttributeError:
            out += 1000000
    return out


print("mixed", mixed(200))


# the receiver's class changes in the middle of the loop: the inline chain is left at its first check
class V2(V):
    def length(self):
        return 42.0


def swap(n):
    t = 0.0
    for i in range(n):
        v = V(3.0, 4.0, 0.0) if i < n // 2 else V2(3.0, 4.0, 0.0)
        t += v.normalized().x
    return t


print("swap %.6f" % swap(400))


# near zero length: the other branch of normalized
def tiny(n):
    s = 0.0
    for i in range(n):
        v = V(1e-14 if i % 2 else 1.0, 0.0, 0.0)
        s += v.normalized().x
    return s


print("tiny %.6f" % tiny(300))
