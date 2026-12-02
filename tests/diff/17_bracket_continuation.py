def f(x):
    return x * 2
def g(x):
    return x + 1
def pick(n):
    a = {"x": 1,
         "y": 2}[n]
    return a
print(pick("y"))
def call(n):
    r = {"x": f,
         "y": g}[n](3)
    return r
print(call("x"), call("y"))
def second(i):
    v = [10,
         20,
         30][i]
    return v
print(second(2))
def wrapped(n):
    return ({"x": 5,
             "y": 6})[n]
print(wrapped("x"))
if True:
    t = (lambda a,
                b: a - b)(9, 4)
    print(t)
    s = [1,

         # a comment inside
         2][0]
    print(s)
class C:
    def m(self, k):
        d = {"a": [1, 2],
             "b": [3, 4]}[k][1]
        return d
print(C().m("b"))
for i in range(2):
    print({0: "zero",
           1: "one"}[i])
