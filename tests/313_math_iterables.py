# J62: math.fsum, prod and dist take any iterable; fsum rounds as CPython; an argument that is no number is an error.
import math

print(math.fsum(x * 0.1 for x in range(10)), math.fsum([0.1] * 10), math.fsum(range(5)), math.fsum(()))
print(math.fsum([1e308, 1.0, -1e308]), math.fsum([1e100, 1.0, -1e100, 1e-100, 1e50, -1.0, -1e50]))
print(math.fsum([2.0 ** 53, 1.0, 2.0 ** -53]), math.fsum([2.0 ** 53, 1.0]), math.fsum({0.5, 0.25}))
print(math.prod(range(1, 11)), math.prod(x for x in (2, 0.5)), math.prod([]), math.prod([2, 3], start=10), math.prod([True, 3]))
print(math.dist((0, 0), (3, 4)), math.dist([1], range(1, 2)))


def message(f):
    try:
        f()
    except Exception as e:
        return type(e).__name__ + ": " + str(e)
    return "no error"


print(message(lambda: math.fsum(["a"])))
print(message(lambda: math.fsum(5)))
print(message(lambda: math.dist((1, 2), (1,))))
print(message(lambda: math.gcd(1.5, 2))[:9], message(lambda: math.prod(["a", 1.5]))[:9])
