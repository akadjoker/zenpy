# Bug 134: a field that was never assigned is an AttributeError, also when it is read by index (self.x in a
# method, obj.x of a known class, the fused field + arithmetic forms). A class body value, None included, is a value.
def attr_error(fn):
    try:
        fn()
        return "no error"
    except AttributeError:
        return "AttributeError"


class Ship:
    shield = None

    def __init__(self):
        self.x = 1.0
        self.vx = 2.0

    def later(self):
        self.score = 5

    def read_score(self):
        return self.score

    def read_typo(self):
        return self.scroe

    def scaled(self, k):
        return self.speed * k

    def moved(self, dt):
        return self.speed - dt

    def step(self, dt):
        self.pos = self.pos + self.vel * dt


s = Ship()
print("score before later():", attr_error(s.read_score))
print("typo:", attr_error(s.read_typo))
print("fused mul:", attr_error(lambda: s.scaled(2)))
print("fused sub:", attr_error(lambda: s.moved(1)))
print("fused muladd:", attr_error(lambda: s.step(0.5)))
print("from outside:", attr_error(lambda: s.score))
print("class body None:", s.shield)
s.later()
print("after later():", s.read_score(), s.score)
del s.x
print("after del:", attr_error(lambda: s.x))
s.x = 3.0
print("assigned again:", s.x)


# del of a field whose class gives None: the class value shows through, as in Python; a second del raises
class A:
    k = None
    n = 4


a = A()
a.k = 3
a.n = 9
del a.k
del a.n
print("del, class None:", a.k)
print("del, class 4:", a.n)
try:
    del a.k
    print("second del: no error")
except AttributeError:
    print("second del: AttributeError")
a.k = 7
print("assigned after del:", a.k, A.k)


# a field added to one instance at run time must not turn "no class value" into a None for the others
class P:
    kind = "p"

    def __init__(self):
        self.x = 1
        self.y = 2


q = P()
q.extra = 3
b = P()
del b.y
print("del after a dynamic field:", hasattr(b, "y"), attr_error(lambda: b.y))
