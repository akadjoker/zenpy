# Calls from compiled code to a global function: the frame built for the closure the global holds when compiled,
# checked on every call (a global rebound to another function), and the types of the caller's registers kept
# across the call only when no closure of the caller can change them


def fib(n):
    if n < 2:
        return n
    return fib(n - 1) + fib(n - 2)


def small(x):
    return x + 1


def big(x):
    # many registers: the frame is cleared in a loop
    a0 = x; a1 = x + 1; a2 = x + 2; a3 = x + 3; a4 = x + 4; a5 = x + 5; a6 = x + 6; a7 = x + 7
    b0 = a0 * a1; b1 = a2 * a3; b2 = a4 * a5; b3 = a6 * a7
    c0 = b0 + b1; c1 = b2 + b3; c2 = c0 - c1; c3 = c0 + c1
    d0 = c2 * 2; d1 = c3 * 3; d2 = d0 + d1; d3 = d2 % 1000
    return d3


def other(x):
    return x * 10


def call_small(n):
    t = 0
    for i in range(n):
        t += small(i)
    return t


def call_big(n):
    t = 0
    for i in range(n):
        t += big(i)
    return t


def swap():
    global small, other
    small, other = other, small


def rebind(n):
    # the global changes in the middle of the compiled loop (swap runs in the interpreter): the check sends the
    # calls to the general path, which calls the new function; swapped back at the end
    t = 0
    for i in range(n):
        if i == n // 2:
            swap()
        t += small(i)
    swap()
    return t


def floaty(n):
    # an int argument, a float later: the callee's types change under the caller
    t = 0
    for i in range(n):
        v = i if i < n // 2 else i * 0.5
        t += small(v)
    return t


def captured(n):
    # a closure of this function changes a local (an int, then a float) during the call (today the closure
    # with nonlocal is not compiled: the call leaves the compiled loop)
    k = 1
    t = 0

    def bump(x):
        nonlocal k
        if x == n // 2:
            k = 0.5
        return x

    for i in range(n):
        bump(i)
        t += k + i
        t += k * 2
    return t


def kept(n):
    # the caller's own int registers across calls (no closure here): the same values after each call
    a = 3
    b = 4
    t = 0
    for i in range(n):
        t += small(i) + a * b
        a, b = b, a
    return t


def deep(n):
    return 0 if n == 0 else 1 + deep(n - 1)


print(fib(20))
print(call_small(5000))
print(call_big(5000))
print(rebind(5000))
print(floaty(5000))
print(captured(5000))
print(kept(5000))
print(deep(500))
