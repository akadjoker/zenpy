# Globals written from compiled code (SETGLOBAL, and the GETGLOBAL_AUG / SETGLOBAL_AUG pair of `g += x`): ints,
# floats, strings (shared as the interpreter marks them), objects; a global function rebound inside the compiled
# loop (the call's check reads the global again); a global that is None


class Box:
    def __init__(self, v):
        self.v = v


count = 0
total = 0.0
text = ""
last = None
nothing = None


def ints(n):
    global count
    for i in range(n):
        count += i % 7
    return count


def floats(n):
    global total
    for i in range(n):
        total = total + i * 0.5
    return total


def strings(n):
    # `text += ...` may append in place: a local that kept an older text must not change
    global text
    keep = ""
    for i in range(n):
        if i == 10:
            keep = text
        text += "ab"
    return [len(text), keep, len(keep)]


def string_alias(n):
    # a string read from a global into a local, then the global grown: the local keeps its text
    global text
    text = "x"
    out = 0
    for i in range(n):
        old = text
        text += "y"
        out += len(old)
    return [out, len(text)]


def grow_text():
    global text
    text += "y"


def string_other_frame(n):
    # the local read the global; the callee grows the global (no alias in its own frame): the local keeps its text
    global text
    text = "x" + str(n)
    out = 0
    for i in range(n):
        old = text
        grow_text()
        out += len(old)
    return [out, len(text)]


def string_stored(n):
    # a new local string (grown once: it has room to append in place) stored in the global, then grown in the
    # local: the global keeps the old text
    global text
    t = 0
    for i in range(n):
        s = "k" + str(i)
        s += "q"
        text = s
        s += "zz"
        t += len(text) + len(s)
    return [t, text]


def objects(n):
    global last
    t = 0
    for i in range(n):
        last = Box(i)
        t += last.v
    return [t, last.v]


def double(x):
    return x * 2


def triple(x):
    return x * 3


op = double


def rebind(n):
    # op changes inside the compiled loop itself
    global op
    t = 0
    for i in range(n):
        if i == n // 2:
            op = triple
        t += op(i)
    op = double
    return t


def reads_none(n):
    k = 0
    for i in range(n):
        if nothing is None:
            k += 1
    return k


def counter_step():
    global count
    count = count + 1


def calls_writer(n):
    # the global is written by a callee, read here after each call
    global count
    count = 0
    t = 0
    for i in range(n):
        counter_step()
        t += count
    return t


print(ints(3000))
print(floats(3000))
print(strings(500))
print(string_alias(300))
print(string_other_frame(300))
print(string_stored(300))
print(objects(2000))
print(rebind(2000))
print(reads_none(1000))
print(calls_writer(2000))
print(count, total, len(text), last.v, op(5))
