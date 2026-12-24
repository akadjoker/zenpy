def f(p):
    match p:
        case [a, b]: return a + b
        case {"k": v}: return v
        case str() as s: return s
        case int(x) if x > 0: return "pos"
        case _: return "no"
print(f([1, 2]), f({"k": 3}), f("s"), f(5), f(-1))
