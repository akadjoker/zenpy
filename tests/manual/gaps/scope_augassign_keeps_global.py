n = 0
def f():
    n += 1
    return n
try:
    print(f(), f(), n)
except UnboundLocalError:
    print("UnboundLocalError")
