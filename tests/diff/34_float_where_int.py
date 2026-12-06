def raises(fn, kind):
    try:
        fn()
    except kind:
        return True
    return False

print(raises(lambda: 2.5 | 1, TypeError) and raises(lambda: 7.9 ^ 1, TypeError) and raises(lambda: 3 & 1.0, TypeError))
print(raises(lambda: None | 1, TypeError) and raises(lambda: "a" & 1, TypeError))
print((6 | 1) == 7 and (6 & 3) == 2 and (6 ^ 3) == 5 and (True | 2) == 3)
print(({1, 2} | {2, 3}) == {1, 2, 3} and ({1, 2} & {2, 3}) == {2} and ({1, 2} ^ {2, 3}) == {1, 3})

nan = float("nan")
inf = float("inf")
print(raises(lambda: int(nan), ValueError))
print(raises(lambda: int(inf), OverflowError) and raises(lambda: int(-inf), OverflowError))
print(int(2.9) == 2 and int(-2.9) == -2 and int(1e15) == 1000000000000000 and int(True) == 1)

n = 5
print(raises(lambda: list(range(n / 2)), TypeError) and raises(lambda: list(range(2.9)), TypeError))
print(raises(lambda: list(range(0, 5.0)), TypeError) and raises(lambda: list(range("3")), TypeError))
print(list(range(n // 2)) == [0, 1] and list(range(True, 3)) == [1, 2] and list(range(0, 6, 2)) == [0, 2, 4])

def loop(k):
    out = []
    for i in range(k):
        out.append(i)
    return out
print(raises(lambda: loop(n / 2), TypeError) and loop(3) == [0, 1, 2])

xs = [1, 2, 3, 4]
print(raises(lambda: xs.pop(1.5), TypeError) and raises(lambda: xs.pop("1"), TypeError))
print(xs == [1, 2, 3, 4] and xs.pop() == 4 and xs.pop(0) == 1 and xs.pop(-1) == 3 and xs == [2])
