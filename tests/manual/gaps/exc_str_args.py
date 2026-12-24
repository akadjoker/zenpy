try:
    raise KeyError("k")
except KeyError as e:
    print(e, e.args[0], repr(e))
try:
    raise ValueError("a", 2)
except ValueError as e:
    print(e, repr(e))
try:
    raise Exception
except Exception as e:
    print(repr(e), str(e) == "")
