import bisect
from bisect import bisect_left, bisect_right, insort, insort_left

a = [1, 2, 2, 2, 5]
for x in [0, 1, 2, 3, 5, 9, 2.5]:
    print(bisect_left(a, x), bisect_right(a, x), bisect.bisect(a, x), end="; ")
print()
print(bisect_left([], 1), bisect_left(a, 2, 2), bisect_left(a, 2, 0, 1), bisect_right(a, 2, 4), bisect_left(a, 9, 0, -1))
b = []
for x in [5, 1, 4, 1, 3]:
    insort(b, x)
insort_left(b, 1.0)
bisect.insort_right(b, True)
print(b)
pairs = [[1, "a"], [3, "c"]]
insort(pairs, [2, "b"])
bisect.insort(pairs, [3, "z"], key=lambda p: p[0])
insort_left(pairs, [1, "first"], key=lambda p: p[0])
print(pairs)
print(bisect_left(pairs, 3, key=lambda p: p[0]), bisect_right(pairs, 3, key=lambda p: p[0]))
print(bisect_left(range(100), 37), bisect_left("acegi", "d"), bisect_left(["é", "ü"], "ó"))
try:
    bisect_left(a, 1, -1)
except ValueError as e:
    print(e)
try:
    bisect_left(a, "x")
except TypeError as e:
    print(e)
try:
    bisect_left(a, 1, 0, 99)
    bisect_left(a, 9, 0, 99)
except IndexError:
    print("IndexError")
