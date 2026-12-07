def f(n):
    t = 0
    for i in range(n):
        t += i * 2
    return t
xs = [f(k) for k in range(5)]
print(xs, {"a": 1}["a"], "s" + str(len(xs)))
