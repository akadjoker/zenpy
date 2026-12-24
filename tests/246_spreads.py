# J62 B4: * and ** anywhere; dict | dict.
def f(*a, **k):
    return [list(a), k]


a, b, d = [1, 2], (3, 4), {"x": 1}
assert f(*a, 3) == [[1, 2, 3], {}]
assert f(*a, *b) == [[1, 2, 3, 4], {}]
assert f(1, *a, 4, z=5) == [[1, 1, 2, 4], {"z": 5}]
assert f(*a, 9, **d, y=2) == [[1, 2, 9], {"x": 1, "y": 2}]
assert f(**d, **{"q": 3}) == [[], {"x": 1, "q": 3}]
assert [*a, 3] == [1, 2, 3] and [0, *a, *b] == [0, 1, 2, 3, 4]
assert list((*a, *b)) == [1, 2, 3, 4]
assert {*a, 2, 7} == {1, 2, 7}
assert {**d, "y": 2} == {"x": 1, "y": 2} and {"x": 0, **d} == {"x": 1} and {**d, "x": 5} == {"x": 5}
assert [*range(3), *"ab", *(i for i in a)] == [0, 1, 2, "a", "b", 1, 2]
print(*a, *b, sep="-")
assert {"a": 1, "b": 2} | {"b": 3} == {"a": 1, "b": 3}
m = {"a": 1}
same = m
m |= {"c": 2}
assert same == {"a": 1, "c": 2}
print("ok")
