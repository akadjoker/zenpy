def kind(fn):
    try:
        fn()
    except Exception as e:
        return type(e).__name__
    return "none"

def method_on_none():
    x = None
    x.foo()

def method_on_int():
    x = 5
    x.foo()

def undefined_call_with_keyword():
    nofn(1, k=2)

def not_callable_with_keyword():
    x = 5
    x(k=2)

def too_few():
    def f(a, b):
        return a + b
    f(1)

def too_many():
    def f(a):
        return a
    f(1, 2)

def sorted_no_args():
    sorted()

def undefined_last_in_try():
    try:
        z = qq
    except NameError:
        return "caught"
    return z

for fn in (method_on_none, method_on_int, undefined_call_with_keyword, not_callable_with_keyword, too_few, too_many, sorted_no_args):
    print(kind(fn))
print(undefined_last_in_try())
