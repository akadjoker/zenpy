def f():
    i = 7
    a = [[i for i in range(2)] for _ in range(2)]
    return i, a
print(f()[0], f()[1])
