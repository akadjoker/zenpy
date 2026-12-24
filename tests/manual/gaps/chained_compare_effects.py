def f(x):
    print("f", x)
    return x
print(f(1) < f(2) < f(3))
print(f(3) < f(2) < f(1))
a = [1]
print(0 < a.pop() < 2, a)
print(1 < 2 > 0, 1 == 1 in [True], (1 == 1) in [True], not 1 in [1])
