x = "global"
def f(flag):
    if flag:
        x = "local"
    return x
try:
    print(f(True), f(False))
except UnboundLocalError:
    print("UnboundLocalError")
