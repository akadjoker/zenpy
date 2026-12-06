# t1 = t2 = value assigns left to right, so a later target sees the earlier ones (28, 101).
def run():
    i = 0
    l = [0, 0, 0]
    i = l[i] = 2
    assert i == 2 and l == [0, 0, 2]

    x = 0
    d = [5, 5]
    x = d[x] = 1
    assert x == 1 and d == [5, 1]

    n = o = 4
    assert n == 4 and o == 4

    class P:
        pass
    p = P()
    k = p.a = p.b = 7
    assert k == 7 and p.a == 7 and p.b == 7

    first = second = [1]
    second.append(2)
    assert first == [1, 2] and first is second

    node = P()
    node.next = None
    head = node
    head = head.next = P()
    assert head is not node and node.next is None
    return True

assert run()
i = 0
l = [0, 0, 0]
i = l[i] = 2
assert i == 2 and l == [0, 0, 2]
g = h = {}
g["k"] = 1
assert h == {"k": 1}
print("ok")
