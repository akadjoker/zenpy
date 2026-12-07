def run(name, f):
    try:
        print(name, f())
    except RuntimeError as e:
        print(name, "RuntimeError", str(e).lower())

def make():
    s = set()
    for i in range(6):
        s.add(i)
    return s

def and_empty():
    s = make()
    for x in s:
        s &= set()

def sub():
    s = make()
    for x in s:
        s -= {x}

def xor():
    s = make()
    for x in s:
        s ^= {x + 50}

def remove():
    s = make()
    for x in s:
        s.remove(x)

def add_once():
    s = make()
    for x in s:
        s.add(99)

def same_size():
    s = make()
    n = 0
    for x in s:
        s |= {0}
        n += 1
    return n

run("and_empty", and_empty)
run("sub", sub)
run("xor", xor)
run("remove", remove)
run("add_once", add_once)
run("same_size", same_size)
