# hasattr() of the special names on the built-in types: how scripts tell a list from a number.
def f(): yield 1
class C:
    def __len__(self): return 1
values = {"int": 1, "bool": True, "float": 2.5, "str": "ab", "list": [1], "tuple": (1,), "dict": {"a": 1}, "set": {1}, "range": range(3), "None": None,
          "gen": f(), "def": f, "lambda": lambda: 1, "native": len, "method": C().__len__, "keys": {}.keys()}
for name in ("__len__", "__iter__", "__next__", "__call__", "__getitem__", "__setitem__", "__contains__", "__str__", "__hash__", "__nope__"):
    print(name, [k for k, v in values.items() if hasattr(v, name)])
print([hasattr(1, "__index__"), hasattr(1.5, "__index__"), hasattr("", "__add__"), hasattr({}, "__add__"), hasattr(1, "_"), hasattr([], ""), hasattr([], "__"), hasattr([], "__len__ __iter__")])
def flat(x): return [z for y in x for z in flat(y)] if hasattr(x, "__iter__") and not isinstance(x, str) else [x]
print(flat([1, (2, [3, "ab"]), {4: 5}, range(2)]))
