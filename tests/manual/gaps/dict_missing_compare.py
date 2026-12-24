d = {}
try:
    d["n"] += 1
except (KeyError, TypeError) as e:
    print("err")
