n = 0
def f():
    n += 1
    return n
try:
    print(f())
except (UnboundLocalError, NameError):
    print("UnboundLocalError")
