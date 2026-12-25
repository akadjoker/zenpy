# Several names for one value in a class body. Expected values from CPython.
class State:
    IDLE, RUN, DONE = range(3)
    low = high = 5
    a = b = c = [1]
    x, y = "ab"
    total = RUN + DONE + high

    def next(self, s):
        return State.RUN if s == State.IDLE else self.DONE


assert (State.IDLE, State.RUN, State.DONE) == (0, 1, 2) and State.low == State.high == 5
assert State.a is State.b and State.a is State.c and State.x + State.y == "ab" and State.total == 8
s = State()
s.low = 1
assert s.low == 1 and s.high == 5 and State.low == 5 and s.next(0) == 1 and s.next(1) == 2 and s.y == "b"


class Child(State):
    RUN, EXTRA = 7, 8


assert Child.RUN == 7 and Child.EXTRA == 8 and Child.IDLE == 0 and State.RUN == 1


def inside():
    class Local:
        p, q = {"k": 1}, (2, 3)
    z = [Local.p["k"], Local.q]
    return z


assert inside() == [1, (2, 3)]
try:
    class Wrong:
        m, n = 1, 2, 3
    assert False
except ValueError as e:
    assert str(e) == "too many values to unpack (expected 2)"
print("ok")
