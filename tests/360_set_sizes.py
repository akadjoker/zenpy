# Sets of very different sizes: the short one is walked. The expected lines come from CPython 3.12.
LINES = []


def out(*values):
    LINES.extend(" ".join([str(v) for v in values]).split("\n"))


import random

random.seed(3)
for n, m in ((0, 0), (3, 60), (60, 3), (20, 20), (1, 1), (60, 0), (0, 60)):
    for r in range(2):
        a = {random.randrange(40) for _ in range(n)}
        b = {random.choice([random.randrange(40), str(random.randrange(9)), (r, 1)]) for _ in range(m)}
        if r == 1:
            b = b | a
        for name in ("difference", "intersection", "union", "symmetric_difference"):
            out(name, sorted(getattr(a, name)(b), key=repr), sorted(getattr(b, name)(a), key=repr))
        out(a.isdisjoint(b), b.isdisjoint(a), a.issubset(b), b.issubset(a), a.issuperset(b), b.issuperset(a), a.isdisjoint(list(b)))
        for name in ("difference_update", "intersection_update", "update", "symmetric_difference_update"):
            for x, y in ((set(a), b), (set(b), a)):
                y0 = len(y)
                getattr(x, name)(y)
                out(name, sorted(x, key=repr), len(x), len(y) == y0)
                x.add("new")
                x.discard(3)
                out(len(x), "new" in x)
s = set(range(50))
s.difference_update(s)
out(s, len(s))
s = set(range(50))
s.difference_update({1, 2}, [3, 4], range(40))
out(sorted(s))

EXPECTED = r"""
difference [] []
intersection [] []
union [] []
symmetric_difference [] []
True True True True True True True
difference_update [] 0 True
1 True
difference_update [] 0 True
1 True
intersection_update [] 0 True
1 True
intersection_update [] 0 True
1 True
update [] 0 True
1 True
update [] 0 True
1 True
symmetric_difference_update [] 0 True
1 True
symmetric_difference_update [] 0 True
1 True
difference [] []
intersection [] []
union [] []
symmetric_difference [] []
True True True True True True True
difference_update [] 0 True
1 True
difference_update [] 0 True
1 True
intersection_update [] 0 True
1 True
intersection_update [] 0 True
1 True
update [] 0 True
1 True
update [] 0 True
1 True
symmetric_difference_update [] 0 True
1 True
symmetric_difference_update [] 0 True
1 True
difference [15] ['0', '1', '2', '3', '4', '5', '7', '8', (0, 1), 0, 17, 2, 23, 24, 26, 35, 36, 39, 4, 8]
intersection [34, 37] [34, 37]
union ['0', '1', '2', '3', '4', '5', '7', '8', (0, 1), 0, 15, 17, 2, 23, 24, 26, 34, 35, 36, 37, 39, 4, 8] ['0', '1', '2', '3', '4', '5', '7', '8', (0, 1), 0, 15, 17, 2, 23, 24, 26, 34, 35, 36, 37, 39, 4, 8]
symmetric_difference ['0', '1', '2', '3', '4', '5', '7', '8', (0, 1), 0, 15, 17, 2, 23, 24, 26, 35, 36, 39, 4, 8] ['0', '1', '2', '3', '4', '5', '7', '8', (0, 1), 0, 15, 17, 2, 23, 24, 26, 35, 36, 39, 4, 8]
False False False False False False False
difference_update [15] 1 True
2 True
difference_update ['0', '1', '2', '3', '4', '5', '7', '8', (0, 1), 0, 17, 2, 23, 24, 26, 35, 36, 39, 4, 8] 20 True
21 True
intersection_update [34, 37] 2 True
3 True
intersection_update [34, 37] 2 True
3 True
update ['0', '1', '2', '3', '4', '5', '7', '8', (0, 1), 0, 15, 17, 2, 23, 24, 26, 34, 35, 36, 37, 39, 4, 8] 23 True
24 True
update ['0', '1', '2', '3', '4', '5', '7', '8', (0, 1), 0, 15, 17, 2, 23, 24, 26, 34, 35, 36, 37, 39, 4, 8] 23 True
24 True
symmetric_difference_update ['0', '1', '2', '3', '4', '5', '7', '8', (0, 1), 0, 15, 17, 2, 23, 24, 26, 35, 36, 39, 4, 8] 21 True
22 True
symmetric_difference_update ['0', '1', '2', '3', '4', '5', '7', '8', (0, 1), 0, 15, 17, 2, 23, 24, 26, 35, 36, 39, 4, 8] 21 True
22 True
difference [] ['0', '1', '2', '3', '4', '7', '8', (1, 1), 10, 14, 2, 26, 27, 3, 30, 31, 32, 34, 36, 4, 7, 8]
intersection [15, 17, 20] [15, 17, 20]
union ['0', '1', '2', '3', '4', '7', '8', (1, 1), 10, 14, 15, 17, 2, 20, 26, 27, 3, 30, 31, 32, 34, 36, 4, 7, 8] ['0', '1', '2', '3', '4', '7', '8', (1, 1), 10, 14, 15, 17, 2, 20, 26, 27, 3, 30, 31, 32, 34, 36, 4, 7, 8]
symmetric_difference ['0', '1', '2', '3', '4', '7', '8', (1, 1), 10, 14, 2, 26, 27, 3, 30, 31, 32, 34, 36, 4, 7, 8] ['0', '1', '2', '3', '4', '7', '8', (1, 1), 10, 14, 2, 26, 27, 3, 30, 31, 32, 34, 36, 4, 7, 8]
False False True False False True False
difference_update [] 0 True
1 True
difference_update ['0', '1', '2', '3', '4', '7', '8', (1, 1), 10, 14, 2, 26, 27, 3, 30, 31, 32, 34, 36, 4, 7, 8] 22 True
22 True
intersection_update [15, 17, 20] 3 True
4 True
intersection_update [15, 17, 20] 3 True
4 True
update ['0', '1', '2', '3', '4', '7', '8', (1, 1), 10, 14, 15, 17, 2, 20, 26, 27, 3, 30, 31, 32, 34, 36, 4, 7, 8] 25 True
25 True
update ['0', '1', '2', '3', '4', '7', '8', (1, 1), 10, 14, 15, 17, 2, 20, 26, 27, 3, 30, 31, 32, 34, 36, 4, 7, 8] 25 True
25 True
symmetric_difference_update ['0', '1', '2', '3', '4', '7', '8', (1, 1), 10, 14, 2, 26, 27, 3, 30, 31, 32, 34, 36, 4, 7, 8] 22 True
22 True
symmetric_difference_update ['0', '1', '2', '3', '4', '7', '8', (1, 1), 10, 14, 2, 26, 27, 3, 30, 31, 32, 34, 36, 4, 7, 8] 22 True
22 True
difference [0, 1, 11, 15, 16, 18, 19, 2, 20, 21, 23, 25, 29, 3, 30, 32, 33, 34, 36, 37, 39, 4, 5, 6, 7, 9] ['6']
intersection [24, 35] [24, 35]
union ['6', 0, 1, 11, 15, 16, 18, 19, 2, 20, 21, 23, 24, 25, 29, 3, 30, 32, 33, 34, 35, 36, 37, 39, 4, 5, 6, 7, 9] ['6', 0, 1, 11, 15, 16, 18, 19, 2, 20, 21, 23, 24, 25, 29, 3, 30, 32, 33, 34, 35, 36, 37, 39, 4, 5, 6, 7, 9]
symmetric_difference ['6', 0, 1, 11, 15, 16, 18, 19, 2, 20, 21, 23, 25, 29, 3, 30, 32, 33, 34, 36, 37, 39, 4, 5, 6, 7, 9] ['6', 0, 1, 11, 15, 16, 18, 19, 2, 20, 21, 23, 25, 29, 3, 30, 32, 33, 34, 36, 37, 39, 4, 5, 6, 7, 9]
False False False False False False False
difference_update [0, 1, 11, 15, 16, 18, 19, 2, 20, 21, 23, 25, 29, 3, 30, 32, 33, 34, 36, 37, 39, 4, 5, 6, 7, 9] 26 True
26 True
difference_update ['6'] 1 True
2 True
intersection_update [24, 35] 2 True
3 True
intersection_update [24, 35] 2 True
3 True
update ['6', 0, 1, 11, 15, 16, 18, 19, 2, 20, 21, 23, 24, 25, 29, 3, 30, 32, 33, 34, 35, 36, 37, 39, 4, 5, 6, 7, 9] 29 True
29 True
update ['6', 0, 1, 11, 15, 16, 18, 19, 2, 20, 21, 23, 24, 25, 29, 3, 30, 32, 33, 34, 35, 36, 37, 39, 4, 5, 6, 7, 9] 29 True
29 True
symmetric_difference_update ['6', 0, 1, 11, 15, 16, 18, 19, 2, 20, 21, 23, 25, 29, 3, 30, 32, 33, 34, 36, 37, 39, 4, 5, 6, 7, 9] 27 True
27 True
symmetric_difference_update ['6', 0, 1, 11, 15, 16, 18, 19, 2, 20, 21, 23, 25, 29, 3, 30, 32, 33, 34, 36, 37, 39, 4, 5, 6, 7, 9] 27 True
27 True
difference [] ['3', (1, 1)]
intersection [1, 10, 11, 12, 13, 14, 15, 17, 18, 19, 2, 20, 23, 24, 25, 26, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 4, 6, 8, 9] [1, 10, 11, 12, 13, 14, 15, 17, 18, 19, 2, 20, 23, 24, 25, 26, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 4, 6, 8, 9]
union ['3', (1, 1), 1, 10, 11, 12, 13, 14, 15, 17, 18, 19, 2, 20, 23, 24, 25, 26, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 4, 6, 8, 9] ['3', (1, 1), 1, 10, 11, 12, 13, 14, 15, 17, 18, 19, 2, 20, 23, 24, 25, 26, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 4, 6, 8, 9]
symmetric_difference ['3', (1, 1)] ['3', (1, 1)]
False False True False False True False
difference_update [] 0 True
1 True
difference_update ['3', (1, 1)] 2 True
3 True
intersection_update [1, 10, 11, 12, 13, 14, 15, 17, 18, 19, 2, 20, 23, 24, 25, 26, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 4, 6, 8, 9] 31 True
32 True
intersection_update [1, 10, 11, 12, 13, 14, 15, 17, 18, 19, 2, 20, 23, 24, 25, 26, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 4, 6, 8, 9] 31 True
32 True
update ['3', (1, 1), 1, 10, 11, 12, 13, 14, 15, 17, 18, 19, 2, 20, 23, 24, 25, 26, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 4, 6, 8, 9] 33 True
34 True
update ['3', (1, 1), 1, 10, 11, 12, 13, 14, 15, 17, 18, 19, 2, 20, 23, 24, 25, 26, 28, 29, 30, 31, 32, 33, 34, 35, 36, 37, 38, 4, 6, 8, 9] 33 True
34 True
symmetric_difference_update ['3', (1, 1)] 2 True
3 True
symmetric_difference_update ['3', (1, 1)] 2 True
3 True
difference [10, 11, 16, 18, 2, 20, 22, 27, 28, 37, 39, 5, 8] ['1', '2', '5', '7', '8', (0, 1), 21, 24, 29, 33]
intersection [7] [7]
union ['1', '2', '5', '7', '8', (0, 1), 10, 11, 16, 18, 2, 20, 21, 22, 24, 27, 28, 29, 33, 37, 39, 5, 7, 8] ['1', '2', '5', '7', '8', (0, 1), 10, 11, 16, 18, 2, 20, 21, 22, 24, 27, 28, 29, 33, 37, 39, 5, 7, 8]
symmetric_difference ['1', '2', '5', '7', '8', (0, 1), 10, 11, 16, 18, 2, 20, 21, 22, 24, 27, 28, 29, 33, 37, 39, 5, 8] ['1', '2', '5', '7', '8', (0, 1), 10, 11, 16, 18, 2, 20, 21, 22, 24, 27, 28, 29, 33, 37, 39, 5, 8]
False False False False False False False
difference_update [10, 11, 16, 18, 2, 20, 22, 27, 28, 37, 39, 5, 8] 13 True
14 True
difference_update ['1', '2', '5', '7', '8', (0, 1), 21, 24, 29, 33] 10 True
11 True
intersection_update [7] 1 True
2 True
intersection_update [7] 1 True
2 True
update ['1', '2', '5', '7', '8', (0, 1), 10, 11, 16, 18, 2, 20, 21, 22, 24, 27, 28, 29, 33, 37, 39, 5, 7, 8] 24 True
25 True
update ['1', '2', '5', '7', '8', (0, 1), 10, 11, 16, 18, 2, 20, 21, 22, 24, 27, 28, 29, 33, 37, 39, 5, 7, 8] 24 True
25 True
symmetric_difference_update ['1', '2', '5', '7', '8', (0, 1), 10, 11, 16, 18, 2, 20, 21, 22, 24, 27, 28, 29, 33, 37, 39, 5, 8] 23 True
24 True
symmetric_difference_update ['1', '2', '5', '7', '8', (0, 1), 10, 11, 16, 18, 2, 20, 21, 22, 24, 27, 28, 29, 33, 37, 39, 5, 8] 23 True
24 True
difference [] ['2', '5', '7', (1, 1), 10, 7]
intersection [11, 17, 19, 2, 22, 24, 25, 3, 30, 32, 34, 35, 36, 4, 6, 8] [11, 17, 19, 2, 22, 24, 25, 3, 30, 32, 34, 35, 36, 4, 6, 8]
union ['2', '5', '7', (1, 1), 10, 11, 17, 19, 2, 22, 24, 25, 3, 30, 32, 34, 35, 36, 4, 6, 7, 8] ['2', '5', '7', (1, 1), 10, 11, 17, 19, 2, 22, 24, 25, 3, 30, 32, 34, 35, 36, 4, 6, 7, 8]
symmetric_difference ['2', '5', '7', (1, 1), 10, 7] ['2', '5', '7', (1, 1), 10, 7]
False False True False False True False
difference_update [] 0 True
1 True
difference_update ['2', '5', '7', (1, 1), 10, 7] 6 True
7 True
intersection_update [11, 17, 19, 2, 22, 24, 25, 3, 30, 32, 34, 35, 36, 4, 6, 8] 16 True
16 True
intersection_update [11, 17, 19, 2, 22, 24, 25, 3, 30, 32, 34, 35, 36, 4, 6, 8] 16 True
16 True
update ['2', '5', '7', (1, 1), 10, 11, 17, 19, 2, 22, 24, 25, 3, 30, 32, 34, 35, 36, 4, 6, 7, 8] 22 True
22 True
update ['2', '5', '7', (1, 1), 10, 11, 17, 19, 2, 22, 24, 25, 3, 30, 32, 34, 35, 36, 4, 6, 7, 8] 22 True
22 True
symmetric_difference_update ['2', '5', '7', (1, 1), 10, 7] 6 True
7 True
symmetric_difference_update ['2', '5', '7', (1, 1), 10, 7] 6 True
7 True
difference [14] [(0, 1)]
intersection [] []
union [(0, 1), 14] [(0, 1), 14]
symmetric_difference [(0, 1), 14] [(0, 1), 14]
True True False False False False True
difference_update [14] 1 True
2 True
difference_update [(0, 1)] 1 True
2 True
intersection_update [] 0 True
1 True
intersection_update [] 0 True
1 True
update [(0, 1), 14] 2 True
3 True
update [(0, 1), 14] 2 True
3 True
symmetric_difference_update [(0, 1), 14] 2 True
3 True
symmetric_difference_update [(0, 1), 14] 2 True
3 True
difference [] [(1, 1)]
intersection [29] [29]
union [(1, 1), 29] [(1, 1), 29]
symmetric_difference [(1, 1)] [(1, 1)]
False False True False False True False
difference_update [] 0 True
1 True
difference_update [(1, 1)] 1 True
2 True
intersection_update [29] 1 True
2 True
intersection_update [29] 1 True
2 True
update [(1, 1), 29] 2 True
3 True
update [(1, 1), 29] 2 True
3 True
symmetric_difference_update [(1, 1)] 1 True
2 True
symmetric_difference_update [(1, 1)] 1 True
2 True
difference [1, 10, 11, 12, 13, 14, 18, 19, 2, 20, 21, 22, 23, 25, 26, 27, 28, 29, 3, 30, 31, 32, 34, 36, 38, 39, 4, 5, 6, 7, 8, 9] []
intersection [] []
union [1, 10, 11, 12, 13, 14, 18, 19, 2, 20, 21, 22, 23, 25, 26, 27, 28, 29, 3, 30, 31, 32, 34, 36, 38, 39, 4, 5, 6, 7, 8, 9] [1, 10, 11, 12, 13, 14, 18, 19, 2, 20, 21, 22, 23, 25, 26, 27, 28, 29, 3, 30, 31, 32, 34, 36, 38, 39, 4, 5, 6, 7, 8, 9]
symmetric_difference [1, 10, 11, 12, 13, 14, 18, 19, 2, 20, 21, 22, 23, 25, 26, 27, 28, 29, 3, 30, 31, 32, 34, 36, 38, 39, 4, 5, 6, 7, 8, 9] [1, 10, 11, 12, 13, 14, 18, 19, 2, 20, 21, 22, 23, 25, 26, 27, 28, 29, 3, 30, 31, 32, 34, 36, 38, 39, 4, 5, 6, 7, 8, 9]
True True False True True False True
difference_update [1, 10, 11, 12, 13, 14, 18, 19, 2, 20, 21, 22, 23, 25, 26, 27, 28, 29, 3, 30, 31, 32, 34, 36, 38, 39, 4, 5, 6, 7, 8, 9] 32 True
32 True
difference_update [] 0 True
1 True
intersection_update [] 0 True
1 True
intersection_update [] 0 True
1 True
update [1, 10, 11, 12, 13, 14, 18, 19, 2, 20, 21, 22, 23, 25, 26, 27, 28, 29, 3, 30, 31, 32, 34, 36, 38, 39, 4, 5, 6, 7, 8, 9] 32 True
32 True
update [1, 10, 11, 12, 13, 14, 18, 19, 2, 20, 21, 22, 23, 25, 26, 27, 28, 29, 3, 30, 31, 32, 34, 36, 38, 39, 4, 5, 6, 7, 8, 9] 32 True
32 True
symmetric_difference_update [1, 10, 11, 12, 13, 14, 18, 19, 2, 20, 21, 22, 23, 25, 26, 27, 28, 29, 3, 30, 31, 32, 34, 36, 38, 39, 4, 5, 6, 7, 8, 9] 32 True
32 True
symmetric_difference_update [1, 10, 11, 12, 13, 14, 18, 19, 2, 20, 21, 22, 23, 25, 26, 27, 28, 29, 3, 30, 31, 32, 34, 36, 38, 39, 4, 5, 6, 7, 8, 9] 32 True
32 True
difference [] []
intersection [0, 1, 10, 11, 12, 13, 14, 15, 16, 2, 20, 21, 22, 23, 24, 25, 26, 28, 29, 3, 30, 31, 32, 33, 34, 37, 38, 39, 6, 7, 8, 9] [0, 1, 10, 11, 12, 13, 14, 15, 16, 2, 20, 21, 22, 23, 24, 25, 26, 28, 29, 3, 30, 31, 32, 33, 34, 37, 38, 39, 6, 7, 8, 9]
union [0, 1, 10, 11, 12, 13, 14, 15, 16, 2, 20, 21, 22, 23, 24, 25, 26, 28, 29, 3, 30, 31, 32, 33, 34, 37, 38, 39, 6, 7, 8, 9] [0, 1, 10, 11, 12, 13, 14, 15, 16, 2, 20, 21, 22, 23, 24, 25, 26, 28, 29, 3, 30, 31, 32, 33, 34, 37, 38, 39, 6, 7, 8, 9]
symmetric_difference [] []
False False True True True True False
difference_update [] 0 True
1 True
difference_update [] 0 True
1 True
intersection_update [0, 1, 10, 11, 12, 13, 14, 15, 16, 2, 20, 21, 22, 23, 24, 25, 26, 28, 29, 3, 30, 31, 32, 33, 34, 37, 38, 39, 6, 7, 8, 9] 32 True
32 True
intersection_update [0, 1, 10, 11, 12, 13, 14, 15, 16, 2, 20, 21, 22, 23, 24, 25, 26, 28, 29, 3, 30, 31, 32, 33, 34, 37, 38, 39, 6, 7, 8, 9] 32 True
32 True
update [0, 1, 10, 11, 12, 13, 14, 15, 16, 2, 20, 21, 22, 23, 24, 25, 26, 28, 29, 3, 30, 31, 32, 33, 34, 37, 38, 39, 6, 7, 8, 9] 32 True
32 True
update [0, 1, 10, 11, 12, 13, 14, 15, 16, 2, 20, 21, 22, 23, 24, 25, 26, 28, 29, 3, 30, 31, 32, 33, 34, 37, 38, 39, 6, 7, 8, 9] 32 True
32 True
symmetric_difference_update [] 0 True
1 True
symmetric_difference_update [] 0 True
1 True
difference [] ['0', '1', '2', '3', '4', '5', '6', '7', '8', (0, 1), 1, 10, 12, 13, 14, 15, 19, 2, 20, 21, 30, 32, 35, 38, 39, 4, 5, 6, 9]
intersection [] []
union ['0', '1', '2', '3', '4', '5', '6', '7', '8', (0, 1), 1, 10, 12, 13, 14, 15, 19, 2, 20, 21, 30, 32, 35, 38, 39, 4, 5, 6, 9] ['0', '1', '2', '3', '4', '5', '6', '7', '8', (0, 1), 1, 10, 12, 13, 14, 15, 19, 2, 20, 21, 30, 32, 35, 38, 39, 4, 5, 6, 9]
symmetric_difference ['0', '1', '2', '3', '4', '5', '6', '7', '8', (0, 1), 1, 10, 12, 13, 14, 15, 19, 2, 20, 21, 30, 32, 35, 38, 39, 4, 5, 6, 9] ['0', '1', '2', '3', '4', '5', '6', '7', '8', (0, 1), 1, 10, 12, 13, 14, 15, 19, 2, 20, 21, 30, 32, 35, 38, 39, 4, 5, 6, 9]
True True True False False True True
difference_update [] 0 True
1 True
difference_update ['0', '1', '2', '3', '4', '5', '6', '7', '8', (0, 1), 1, 10, 12, 13, 14, 15, 19, 2, 20, 21, 30, 32, 35, 38, 39, 4, 5, 6, 9] 29 True
30 True
intersection_update [] 0 True
1 True
intersection_update [] 0 True
1 True
update ['0', '1', '2', '3', '4', '5', '6', '7', '8', (0, 1), 1, 10, 12, 13, 14, 15, 19, 2, 20, 21, 30, 32, 35, 38, 39, 4, 5, 6, 9] 29 True
30 True
update ['0', '1', '2', '3', '4', '5', '6', '7', '8', (0, 1), 1, 10, 12, 13, 14, 15, 19, 2, 20, 21, 30, 32, 35, 38, 39, 4, 5, 6, 9] 29 True
30 True
symmetric_difference_update ['0', '1', '2', '3', '4', '5', '6', '7', '8', (0, 1), 1, 10, 12, 13, 14, 15, 19, 2, 20, 21, 30, 32, 35, 38, 39, 4, 5, 6, 9] 29 True
30 True
symmetric_difference_update ['0', '1', '2', '3', '4', '5', '6', '7', '8', (0, 1), 1, 10, 12, 13, 14, 15, 19, 2, 20, 21, 30, 32, 35, 38, 39, 4, 5, 6, 9] 29 True
30 True
difference [] ['0', '1', '2', '3', '4', '6', '7', '8', (1, 1), 1, 10, 11, 15, 16, 18, 2, 20, 27, 28, 30, 33, 38, 39, 4]
intersection [] []
union ['0', '1', '2', '3', '4', '6', '7', '8', (1, 1), 1, 10, 11, 15, 16, 18, 2, 20, 27, 28, 30, 33, 38, 39, 4] ['0', '1', '2', '3', '4', '6', '7', '8', (1, 1), 1, 10, 11, 15, 16, 18, 2, 20, 27, 28, 30, 33, 38, 39, 4]
symmetric_difference ['0', '1', '2', '3', '4', '6', '7', '8', (1, 1), 1, 10, 11, 15, 16, 18, 2, 20, 27, 28, 30, 33, 38, 39, 4] ['0', '1', '2', '3', '4', '6', '7', '8', (1, 1), 1, 10, 11, 15, 16, 18, 2, 20, 27, 28, 30, 33, 38, 39, 4]
True True True False False True True
difference_update [] 0 True
1 True
difference_update ['0', '1', '2', '3', '4', '6', '7', '8', (1, 1), 1, 10, 11, 15, 16, 18, 2, 20, 27, 28, 30, 33, 38, 39, 4] 24 True
25 True
intersection_update [] 0 True
1 True
intersection_update [] 0 True
1 True
update ['0', '1', '2', '3', '4', '6', '7', '8', (1, 1), 1, 10, 11, 15, 16, 18, 2, 20, 27, 28, 30, 33, 38, 39, 4] 24 True
25 True
update ['0', '1', '2', '3', '4', '6', '7', '8', (1, 1), 1, 10, 11, 15, 16, 18, 2, 20, 27, 28, 30, 33, 38, 39, 4] 24 True
25 True
symmetric_difference_update ['0', '1', '2', '3', '4', '6', '7', '8', (1, 1), 1, 10, 11, 15, 16, 18, 2, 20, 27, 28, 30, 33, 38, 39, 4] 24 True
25 True
symmetric_difference_update ['0', '1', '2', '3', '4', '6', '7', '8', (1, 1), 1, 10, 11, 15, 16, 18, 2, 20, 27, 28, 30, 33, 38, 39, 4] 24 True
25 True
set() 0
[40, 41, 42, 43, 44, 45, 46, 47, 48, 49]
"""
expected = EXPECTED[1:-1].split("\n")
for i in range(min(len(LINES), len(expected))):
    assert LINES[i] == expected[i], f"line {i}: {LINES[i]!r}, not {expected[i]!r}"
assert len(LINES) == len(expected), f"{len(LINES)} lines, not {len(expected)}"
print("OK")
