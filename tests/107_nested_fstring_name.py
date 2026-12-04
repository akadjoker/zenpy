# A nested function that names a global inside an f-string: the name's text lives in a
# temporary buffer of the f-string parser, so the compiler must keep its own copy of it
# (under ASAN this was a stack-use-after-return).
GLOBAL_NAME = "g"
OTHER = 2

def outer():
    def inner():
        return f"{GLOBAL_NAME}-{OTHER}"
    def inner2():
        return f"{OTHER}{GLOBAL_NAME}"
    return inner() + "|" + inner2()
assert outer() == "g-2|2g"
print("ok")
