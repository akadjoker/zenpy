# expect: line 6, in inner
def outer():
    inner()

def inner():
    raise ValueError("deep")

try:
    outer()
except KeyError:
    pass
