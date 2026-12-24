d = {"a": None}
print(d.get("a", 5), d.get("b", 5), d.setdefault("a", 5), d.pop("z", 7), "a" in d)
try:
    d.pop("z")
except KeyError:
    print("KeyError")
