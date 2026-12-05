# A closure over a local first assigned inside a try or a with must see what the variable holds later,
# also after an exception: the handler must not close its upvalue.

class Manager:
    def __enter__(self):
        return self

    def __exit__(self, a, b, c):
        return False

def in_try():
    try:
        x = 1
        def g():
            return x
        raise ValueError("a")
    except ValueError:
        x = 2
    assert g() == 2, g()

def in_with():
    try:
        with Manager():
            y = 1
            def g():
                return y
            raise ValueError("a")
    except ValueError:
        y = 2
    assert g() == 2, g()

def in_except_with_finally():
    try:
        try:
            raise KeyError("k")
        except KeyError:
            z = 1
            def g():
                return z
            raise ValueError("v")
        finally:
            pass
    except ValueError:
        z = 2
    assert g() == 2, g()

def loop_in_try():
    try:
        for i in range(2):
            a = i
        b = 5
        def g():
            return a * 10 + b
        raise ValueError("x")
    except ValueError:
        a = 7
        b = 8
    assert g() == 78, g()

def try_in_loop():
    out = []
    for i in range(3):
        t = max(i, 2, 3, 4, 5)
        try:
            if i == 0:
                first = "keep"
                def g():
                    return first
            raise ValueError(str(i))
        except ValueError as e:
            out.append(str(e))
    first = "changed"
    assert g() == "changed", g()
    assert out == ["0", "1", "2"], out

def one_line_clauses():
    try: q = 1
    except ValueError: r = 2
    else: s = 3
    finally: u = 4
    def g():
        return q + s + u
    q = 10
    assert g() == 17, g()

def clause_names():
    try:
        raise ValueError("boom")
    except ValueError as e:
        k = 1
        def g():
            return k
        def message():
            return str(e)
        assert message() == "boom"
    k = 2
    assert g() == 2, g()

def after_the_try():
    for n in range(2):
        try:
            v = n
        except ValueError:
            pass
        w = abs(-n - 50)
    assert v == 1 and w == 51

in_try()
in_with()
in_except_with_finally()
loop_in_try()
try_in_loop()
one_line_clauses()
clause_names()
after_the_try()
print("ok")
