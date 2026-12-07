def f(n):
    return f(n + 1)
for i in range(3):
    try:
        f(0)
    except RecursionError:
        print("caught", i)
def g(n):
    return 0 if n == 0 else 1 + g(n - 1)
print(g(500))
