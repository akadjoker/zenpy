def f():
    try:
        return 1
    finally:
        print("fin")
def g():
    try:
        return 1
    finally:
        return 2
def h():
    for i in range(3):
        try:
            if i == 1: continue
            if i == 2: break
        finally:
            print("f", i)
    return i
def k():
    x = [1]
    try:
        return x
    finally:
        x.append(2)
def m():
    x = 1
    try:
        return x
    finally:
        x = 2
print(f(), g(), h(), k(), m())
