# J59: a large live heap (400 000 objects, lists and dicts among them) while short-lived objects are made and dropped
class Node:
    def __init__(self, k, left, right):
        self.k = k
        self.left = left
        self.right = right
class V:
    def __init__(self, x, y):
        self.x = x
        self.y = y
    def add(self, o):
        return V(self.x + o.x, self.y + o.y)
def build(n):
    keep = []
    prev = None
    for i in range(n):
        a = Node(i, prev, None)
        if i % 8 == 0:
            a.right = [i, i + 1, i + 2]
        if i % 64 == 0:
            a.right = {"id": i}
        prev = a if i % 100 else None
        keep.append(a)
    return keep
def run():
    keep = build(350000)
    one = V(1, 0.5)
    p = V(0, 0.0)
    t = 0
    for i in range(6000000):
        p = p.add(one)
        if i % 16 == 0:
            keep[(i * 31) % 350000].left = Node(i, None, None)
    for n in keep:
        t += n.k
    return t, p.x, p.y
print(run())
