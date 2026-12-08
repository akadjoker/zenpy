# A slice end (or step) that is an expression with a subscript or attribute in it used to leave a
# temporary register behind, so GETSLICE read the step from the wrong register (silent wrong value).
def h(xs, d):
    e = 0
    return xs[0:e + d[2]]
def f(xs, d):
    e = 0
    return xs[0:e + d[0]]
class O:
    def __init__(self):
        self.v = 2
def k(xs, o):
    e = 1
    return xs[0:e + o.v]
xs = [10, 20, 30, 40, 50, 60]
assert h(xs, [0, 0, 6]) == [10, 20, 30, 40, 50, 60]
assert f(xs, [3]) == [10, 20, 30]
assert k(xs, O()) == [10, 20, 30]
s = "abcdefgh"
t = [3]
assert s[1:1 + t[0]] == "bcd" and s[1:-t[0]] == "bcde"
assert s[t[0] + 0:t[0] * 2:1 + t[0] - 2] == "df"
n = list(range(20))
d = {"a": 3, "b": 2}
assert n[d["a"] - 1:d["a"] * 4:d["b"] + 0] == [2, 4, 6, 8, 10]
assert n[::d["b"] * 2] == [0, 4, 8, 12, 16] and n[-d["a"]:] == [17, 18, 19]
assert [n[i:i + d["b"]] for i in range(0, 6, d["b"])] == [[0, 1], [2, 3], [4, 5]]
print("ok")
