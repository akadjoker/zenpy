s = "a"
def f():
    s += "b"
    return s
try:
    print(f(), s)
except UnboundLocalError:
    print("UnboundLocalError")
