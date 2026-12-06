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

assert kind(method_on_none) == "AttributeError"
assert kind(method_on_int) == "AttributeError"
assert kind(undefined_call_with_keyword) == "NameError"
assert kind(not_callable_with_keyword) == "TypeError"
assert kind(too_few) == "TypeError"
assert kind(too_many) == "TypeError"
assert kind(sorted_no_args) == "TypeError"
assert undefined_last_in_try() == "caught"
