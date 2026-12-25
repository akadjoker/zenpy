# INT64_MIN // -1 and INT64_MIN % -1 are C++ UB (the CPU raises SIGFPE).
# They must not crash. CPython gives 2**63, which does not fit an int64:
# ZenPy raises OverflowError (J37; it used to wrap to INT64_MIN). The
# remainder is exactly 0.
m = -9223372036854775808
mx = 9223372036854775807
one = -1

def overflows(f):
    try:
        f()
    except OverflowError:
        return True
    return False

assert overflows(lambda: m // -1)
assert m % -1 == 0           # CPython: 0
assert overflows(lambda: m // one)
assert m % one == 0

def ifloordiv():
    q = m
    q //= one                # augmented forms take the same opcode
assert overflows(ifloordiv)
r = m
r %= one
assert r == 0

assert overflows(lambda: divmod(m, -1))    # CPython: (2**63, 0)
assert overflows(lambda: divmod(m, one))

# The neighbours of the trap stay exact.
assert mx // -1 == -mx
assert mx % -1 == 0
assert (m + 1) // -1 == mx
assert (m + 1) % -1 == 0
assert m // 1 == m
assert m % 1 == 0
assert m // 2 == -4611686018427387904
assert m % 2 == 0
assert m // mx == -2          # floor of -1.00000000000000000011
assert m % mx == mx - 1

# Ordinary floor semantics are unchanged by the -1 guard.
assert 7 // -1 == -7
assert -7 // -1 == 7
assert 0 // -1 == 0
assert 7 % -1 == 0
assert -7 % -1 == 0
assert -7 // 2 == -4
assert -7 % 2 == 1
assert 7 // -2 == -4
assert 7 % -2 == -1
assert divmod(-7, 2) == [-4, 1] or divmod(-7, 2) == (-4, 1)
assert divmod(7, -2)[0] == -4 and divmod(7, -2)[1] == -1
assert divmod(7, -1)[0] == -7 and divmod(7, -1)[1] == 0

# 2**63 does not fit an int, its negative does.
assert -2**63 == -9223372036854775807 - 1
assert overflows(lambda: 2**63)

print("int64 edges OK")
