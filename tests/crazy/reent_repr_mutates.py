class A:
    def __repr__(self):
        xs.clear()
        return "A"
xs = [A(), A(), 3]
print(repr(xs) in ("[A, A, 3]", "[A]"), len(xs))
d = {}
class B:
    def __repr__(self):
        d.clear()
        return "B"
d[1] = B()
d[2] = B()
print(str(d)[:3] if d is not None else "")
