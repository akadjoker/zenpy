# expect: before this function defines it
# A nested function reads its enclosing function's variables when it runs, in
# Python; zenpy binds them when the def is compiled, so a variable assigned
# after the nested def would silently be a global.  It is an error, not a quiet None.
def outer():
    def inner():
        return y
    y = 5
    return inner()

outer()
