# exception types, raise ... from, messages of NameError, KeyError, ValueError (bug 13)
def show(fn):
    try:
        fn()
        print("no error")
    except Exception as e:
        print(type(e).__name__, "|", e)
def n1(): return nome_que_nao_existe + 1
show(n1)
def n2(): return outro_nome
show(n2)
def n3():
    funcao_que_nao_existe(1)
show(n3)
def k1(): return {}["falta"]
show(k1)
def k2(): return {"a": 1}[5]
show(k2)
def k3():
    d = {}
    d["x"] += 1
show(k3)
def k4(): {}.pop("zz")
show(k4)
def k5():
    d = {}
    del d["no"]
show(k5)
def k6(): set().remove(3)
show(k6)
def v1(): int("abc")
show(v1)
def v2(): float("x1")
show(v2)
def v3(): [1, 2].remove(9)
show(v3)
def v4(): [1, 2].index(9)
show(v4)
def v5():
    a, b = [1]
show(v5)
def v6():
    a, b = [1, 2, 3]
show(v6)
def v7(): "abc".index("z")
show(v7)
def v8(): chr(-1)
show(v8)
def v9(): range(1, 2, 0)
show(v9)
def v10(): max([])
show(v10)
def v11(): min([])
show(v11)
def v12(): int("1.5")
show(v12)
def t1(): return 1 + "a"
show(t1)
def t2(): return "a" + 1
show(t2)
def t3(): return len(5)
show(t3)
def t4(): return None[0]
show(t4)
def t5(): return [1]["a"]
show(t5)
def t6(): return 5()
show(t6)
def t7(): return -"a"
show(t7)
def t8(): return {[1]: 2}
show(t8)
def t9(): return [1] < 2
show(t9)
def t10():
    for x in 5: pass
show(t10)
def t11(): return int(None)
show(t11)
def t12(): return "abc"[10]
show(t12)
def t13(): return [1, 2][-3]
show(t13)
def a1(): return (1).foo
show(a1)
class E: pass
def a2(): return E().foo
show(a2)
def a3(): E().bar()
show(a3)
def a4(): return E.nothing
show(a4)
def z1(): return 1 % 0
show(z1)
def z2(): return 1.0 / 0
show(z2)
def z3(): return 1 // 0
show(z3)
def z4(): return divmod(1, 0)
show(z4)
def z5(): return 0 ** -1
show(z5)
def r1(): assert 1 == 2, "nope"
show(r1)
def r2(): assert False
show(r2)
def r3(): raise NotImplementedError
show(r3)
def r4(): raise ValueError("a", 2)
show(r4)
def r5(): raise KeyError("k")
show(r5)
def r6(): raise Exception()
show(r6)
def r7():
    try:
        int("q")
    except ValueError as e:
        raise RuntimeError("wrapped") from e
show(r7)
def r8():
    try:
        raise ValueError("orig")
    except ValueError as e:
        try:
            raise RuntimeError("new") from e
        except RuntimeError as r:
            print(r.__cause__)
show(r8)
def r9():
    try:
        raise ValueError("x")
    except ValueError:
        raise
show(r9)
def r10(): raise RuntimeError("r") from None
show(r10)
class MyError(Exception): pass
def m1(): raise MyError("custom")
show(m1)
class Code(Exception):
    def __init__(self, code):
        super().__init__("code %d" % code)
        self.code = code
try:
    raise Code(7)
except Code as e:
    print(e, e.code, e.args[0])
class Sub(KeyError): pass
try:
    raise Sub("s")
except LookupError as e:
    print(type(e).__name__, e)
try:
    [][0]
except LookupError as e:
    print(type(e).__name__)
try:
    1 / 0
except ArithmeticError as e:
    print(type(e).__name__)
e1 = ValueError("m")
print(e1, repr(e1), e1.args[0], str(e1))
print(str(KeyError("k")), str(ValueError()), str(Exception(1, 2)) == "(1, 2)")
print(repr(KeyError("k")))
print(isinstance(e1, Exception), isinstance(e1, ValueError), issubclass(ValueError, Exception))
try:
    raise StopIteration
except StopIteration:
    print("stop")
try:
    raise SystemExit(3)
except Exception:
    print("exception")
except BaseException as e:
    print("base", type(e).__name__)
try:
    raise OSError("os")
except FileNotFoundError:
    print("fnf")
except OSError:
    print("os")
try:
    open("/nonexistent/x")
except FileNotFoundError as e:
    print("FileNotFoundError")
def closed_read():
    f = open("/tmp/_zen_diff23.txt", "w")
    f.write("x")
    f.close()
    f.read()
show(lambda: closed_read())
def closed_write():
    f = open("/tmp/_zen_diff23.txt", "w")
    f.close()
    f.write("y")
try:
    closed_write()
except ValueError:
    print("ValueError")
except RuntimeError:
    print("RuntimeError")
def recur(): recur()
try:
    recur()
except RecursionError:
    print("recursion")
x = [1]
try:
    x[9] = 1
except IndexError as e:
    print(e)
try:
    undefined_at_module_level
except NameError:
    print("NameError")
def ub():
    print(later)
    later = 1
try:
    ub()
except NameError as e:
    print(type(e).__name__)
