xs = [1, 2, 3]
def f(x):
    xs.append(x)
    return x * 2
print(list(map(f, xs))[:3])
ys = [1, 2, 3, 4]
print(list(filter(lambda y: ys.pop() > 0 if ys else False, ys)))
