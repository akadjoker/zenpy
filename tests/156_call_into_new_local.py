# `x = f(...)` with a global callee: the callee is loaded in a temporary or in the new local itself, never copied
def helper(a, b):
    return a * 10 + b

def run(n):
    r = helper(n, 1)
    s = int(float(n) + 0.5)
    t = helper(helper(n, 2), s)
    u = len([r, s, t])
    return r, s, t, u

assert run(3) == (31, 3, 323, 3)

def shadow(helper):
    k = helper(2, 3)
    return k

assert shadow(lambda a, b: a + b) == 5

xs = [1, 2, 3, 4]
q = eval("len(xs)")
assert q == 4
b, c = 1, eval("len(xs)")
assert (b, c) == (1, 4)
print("ok")
