# Tuples are lists in zen: printed with brackets.
def g(n):
    for i in range(n):
        yield i
print(list(zip(g(3), g(10))))
print(list(enumerate(g(3), 5)))
