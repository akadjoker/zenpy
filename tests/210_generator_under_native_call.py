# A generator resumed while a native call is on the stack (a base-class call `A.m(self)`, sorted's key, ...) ran on
# its own fiber against the native's stop depth: its first `return` from a helper left execute() with the generator
# still running ("a generator cannot consume itself", or a generator cut short). Values from CPython.
def check(got, want):
    if got != want:
        raise Exception("got " + repr(got) + ", want " + repr(want))

class W:
    def wrap(self, x):
        return x % 7

    def nb(self, r):
        for i in range(r):
            yield self.wrap(i * 3)

class A:
    def choose(self, w):
        return list(w.nb(4))

    def loop(self, w):
        out = []
        for v in w.nb(5):
            out.append(v)
        return out

class B(A):
    def choose(self, w):
        return A.choose(self, w)

    def loop(self, w):
        return A.loop(self, w)

w = W()
check(B().choose(w), [0, 3, 6, 2])
check(B().loop(w), [0, 3, 6, 2, 5])
check(sorted([3, 1, 2], key=lambda k: sum(w.nb(k))), [1, 2, 3])
check([sum(w.nb(k)) for k in range(5)], [0, 0, 3, 9, 11])

def inner(n):
    for i in range(n):
        yield B().choose(w)[i]

check(list(inner(4)), [0, 3, 6, 2])
check(sorted([4, 2], key=lambda k: sum(inner(k))), [2, 4])
print("ok")
