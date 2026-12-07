for op in ("//", "%", "/"):
    for a, b in ((5, 0), (5.0, 0), (5, 0.0), (0, 0)):
        try:
            if op == "//":
                r = a // b
            elif op == "%":
                r = a % b
            else:
                r = a / b
            print(op, a, b, r)
        except ZeroDivisionError:
            print(op, a, b, "ZeroDivisionError")
try:
    divmod(1, 0)
except ZeroDivisionError:
    print("divmod")
