# A __hash__ that raises inside a native (dict(pairs)) left a flag set: the next dict operation ended the program,
# with exit code 0 and nothing printed.
class A:
    def __hash__(self):
        raise KeyError("h")
a = A()
try:
    s = dict([(a, 1)])
except KeyError:
    print("caught dict()")
d = {"k": 1}
print(d.get("k"))
print("k" in d)
d["j"] = 2
print(sorted(d.keys()))
print("end")
