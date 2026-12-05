# nested try/except/else/finally/with, with new locals declared inside the blocks (J19)
class CM:
    def __init__(self, name, log): self.name = name; self.log = log
    def __enter__(self):
        self.log.append("in " + self.name)
        return self.name
    def __exit__(self, a, b, c):
        self.log.append("out " + self.name)
        return False
def a():
    try:
        x = 1
    except Exception:
        x = 2
    else:
        y = x + 10
    finally:
        z = 100
    w = 1000
    return [x, y, z, w]
print(a())
def b():
    try:
        raise ValueError("v")
    except ValueError as e:
        m = str(e)
        n = 5
    finally:
        p = 6
    q = 7; r = 8
    return [m, n, p, q, r]
print(b())
def c():
    log = []
    with CM("a", log) as one:
        u = one + "!"
        with CM("b", log) as two:
            v = two + "?"
        k = 3
    t = 4
    return [u, v, k, t, one, two, log]
print(c())
def d():
    log = []
    try:
        with CM("a", log) as one:
            inner = 11
            raise KeyError("gone")
    except KeyError:
        after = 22
    last = 33
    return [one, inner, after, last, log]
print(d())
def e():
    out = []
    for i in range(3):
        try:
            if i == 1:
                raise IndexError("i")
            ok = i * 2
        except IndexError:
            bad = i * 3
        finally:
            fin = i
        out.append(fin)
    return [out, ok, bad]
print(e())
def f():
    try:
        try:
            a1 = 1
            raise ValueError("inner")
        except TypeError:
            a2 = 2
        finally:
            a3 = 3
    except ValueError as err:
        a4 = str(err)
    a5 = 5
    return [a1, a3, a4, a5]
print(f())
def g():
    try:
        return "from try"
    finally:
        v = [1, 2, 3]
        print("finally", v)
print(g())
def h():
    try:
        return "try"
    finally:
        return "finally"
print(h())
def i():
    n = 0
    while n < 5:
        try:
            n += 1
            if n == 2:
                continue
            if n == 4:
                break
        finally:
            m = n * 10
            print("m", m)
    return [n, m]
print(i())
def j():
    log = []
    for k in range(3):
        with CM(str(k), log) as name:
            if k == 1:
                continue
            got = name
    return [got, log]
print(j())
def k():
    log = []
    def inner():
        with CM("r", log):
            val = 9
            return val
    return [inner(), log]
print(k())
def l():
    try:
        x = 1 / 0
    except ZeroDivisionError:
        x = -1
        y = x * 2
    return [x, y]
print(l())
def m():
    r = []
    try:
        try:
            raise KeyError("a")
        except KeyError:
            q = 1
            raise ValueError("b")
        finally:
            r.append("f1")
    except ValueError as e:
        s = str(e)
    return [r, q, s]
print(m())
def n():
    try:
        pass
    except Exception:
        never = 1
    else:
        yes = 2
    a = 3; b = 4; c = 5
    return [yes, a, b, c]
print(n())
def o():
    total = 0
    for i in range(4):
        try:
            try:
                t = [i] * 2
                if i % 2:
                    raise ValueError(i)
            finally:
                u = len(t)
        except ValueError as e:
            v = str(e)
            total += int(v) * 100
        total += u
    return total
print(o())
def p():
    try:
        raise ValueError("first")
    except ValueError:
        try:
            raise KeyError("second")
        except KeyError as k2:
            inner = str(k2)
        outer = "still"
    return [inner, outer]
print(p())
def q():
    def thrower(): raise IndexError("deep")
    def mid():
        a = 1; b = 2
        thrower()
    x = 10; y = 20
    try:
        z = 30
        mid()
    except IndexError as e:
        w = str(e)
    return [x, y, z, w]
print(q())
def r():
    res = []
    try:
        a = "A"
        for i in range(3):
            b = a + str(i)
            try:
                c = b + "c"
                if i == 2:
                    raise ValueError(c)
            except ValueError as e:
                d = "caught " + str(e)
                res.append(d)
            res.append(c)
    finally:
        res.append("end")
    return [res, a, b, c, d]
print(r())
try:
    top1 = 5
    raise ValueError("mod level")
except ValueError as e:
    top2 = str(e)
finally:
    top3 = 7
print(top1, top2, top3)
with CM("top", []) as topname:
    top4 = topname * 2
print(top4, topname)
def s():
    try:
        raise ValueError("kept")
    except ValueError as e:
        pass
    try:
        return e
    except NameError:
        return "unbound"
    except UnboundLocalError:
        return "unbound"
print(s())
def t():
    items = []
    try:
        items.append(1)
        raise RuntimeError("x")
    except (ValueError, RuntimeError) as err:
        name = type(err).__name__
    else:
        name = "none"
    finally:
        items.append(2)
    return [items, name]
print(t())
