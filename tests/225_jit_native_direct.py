# Natives called straight from compiled code (CALLGLOBAL with a native, one result): the native checked on every
# call (a global rebound to another native or a function goes the general way), errors raised inside it,
# natives that allocate (the GC paused around them), and one that returns no value


def conv_loop(n):
    t = 0.0
    for i in range(n):
        t += conv(i)
    return t


def my_conv(x):
    return x * 2


def set_conv(f):
    global conv
    conv = f


def rebind(n):
    # conv changes in the middle of the compiled loop (set_conv runs in the interpreter): float -> int -> a script
    # function -> float
    t = 0.0
    for i in range(n):
        if i == n // 4:
            set_conv(int)
        if i == n // 2:
            set_conv(my_conv)
        if i == 3 * n // 4:
            set_conv(float)
        t += conv(i)
    return t


def caught(n):
    # int() raises for some strings: caught in the loop, the count goes on
    bad = 0
    t = 0
    words = ["12", "x", "7", "", "40"]
    for i in range(n):
        try:
            t += int(words[i % 5])
        except ValueError:
            bad += 1
    return [t, bad]


def strings(n):
    # str() allocates: the GC may be due after the call
    total = 0
    last = ""
    for i in range(n):
        s = str(i * 7)
        total += len(s)
        last = s
    return [total, last]


def mixed(n):
    t = 0
    for i in range(n):
        t += abs(i - n // 2) + round(i / 3) + ord(chr(65 + i % 26))
        q = divmod(i, 7)
        t += q[0] - q[1]
    return t


def nothing(n):
    k = 0
    for i in range(n):
        r = print_none(i)
        if r is None:
            k += 1
    return k


def print_none(i):
    if i < 0:
        print("never")
    return None


def raises_out(n):
    # a native raising with nothing to catch it in this function: the caller catches it
    t = 0
    for i in range(n):
        t += int("x" if i == n - 3 else "1")
    return t


conv = float
print(conv_loop(2000))
print(rebind(2000))
print(conv_loop(100))
conv = my_conv
print(conv_loop(100))
conv = abs
print(conv_loop(100))
conv = float
print(caught(2000))
print(strings(5000))
print(mixed(3000))
print(nothing(1000))
try:
    print(raises_out(500))
except ValueError as e:
    print("ValueError caught")
