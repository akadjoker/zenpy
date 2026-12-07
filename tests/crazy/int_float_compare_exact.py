# int against float is exact, as in CPython: 2**63-1 < 2.0**63
a = 9223372036854775807
f = float(a)
print(f == a, a < f, a <= f, f > a, f < a, a == f, a != f)
print(2**53 + 1 == float(2**53 + 1), 2**53 + 1 > float(2**53), 3 < 3.5, 3 <= 3.0, 3 == 3.0, -3 > -3.5)
n = float("nan")
print(1 < n, 1 > n, 1 == n, n == n, sorted([3, 2.5, 1, 9223372036854775807, 9.3e18]))
xs = [2**62 + 1]
print(xs[0] < 4611686018427387904.0, xs[0] > 4611686018427387904.0, 1 < 1.5, True < 1.5, 2 > 1.5)
