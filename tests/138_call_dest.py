import math

def g(x):
    return x + 1

def boom(x):
    raise ValueError("boom " + str(x))

def forms(n):
    out = []
    b = 3.7
    b = int(b)
    out.append(b)
    b = max(b, n)
    out.append(b)
    c = max(0, min(4, n))
    out.append(c)
    c = g(c)
    out.append(c)
    d = int(math.floor(n * 1.5))
    out.append(d)
    d = g(g(d))
    out.append(d)
    e = (g if n > 2 else str)(n)
    out.append(e)
    return out

for n in range(6):
    print(forms(n))

def keeps_old_value():
    x = 10
    try:
        x = boom(x)
    except ValueError as err:
        print("kept", x, err)
    y = 5
    def peek():
        return y
    y = g(y)
    print(peek(), y)
    try:
        y = int(boom(y))
    except ValueError:
        pass
    print(peek(), y)

keeps_old_value()

def loop_dest():
    total = 0
    last = None
    for i in range(5):
        last = g(i)
        total = total + max(last, 2)
        if i == 3:
            try:
                last = boom(i)
            except ValueError:
                pass
    return total, last

t, l = loop_dest()
print(t, l)

def cond_callee(flag):
    f = None
    r = (f or g)(1)
    s = (g if flag else str)(7)
    return r, s

for flag in (True, False):
    r, s = cond_callee(flag)
    print(r, s)
