import math
print(5.5 % 2, -5.5 % 2, 5.5 % -2, 5 % -3, -5 % 3, -5 // 3, 5 // -3)
print(math.fmod(-5.5, 2), (-0.0) % 1, 1e300 % 7)
n = float("inf")
for a, b in ((n, 2), (2, n), (-2, n)):
    try:
        print(a % b, a // b)
    except (ValueError, ZeroDivisionError) as e:
        print(type(e).__name__)
