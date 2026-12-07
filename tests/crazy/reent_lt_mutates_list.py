# __lt__ appends to and pops from the list being sorted. CPython raises ValueError; zen empties the list during the
# sort as CPython does and raises only when something is left in it at the end (here the append and the pop cancel).
class A:
    def __init__(self, v):
        self.v = v
    def __lt__(self, o):
        xs.append(A(0))
        xs.pop(0)
        return self.v < o.v
xs = [A(i) for i in (5, 3, 8, 1, 9, 2)]
try:
    xs.sort()
    print([a.v for a in xs])
except ValueError:
    print("ValueError")
