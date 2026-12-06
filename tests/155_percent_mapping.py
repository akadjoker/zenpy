d = {"a": 1, "name": "bob", "f": 2.5}
assert "%(a)s" % d == "1"
assert "%(name)s has %(a)d and %(f).2f" % d == "bob has 1 and 2.50"
assert "%(name)-6s|" % d == "bob   |"
assert "100%% %(a)s" % d == "100% 1"
try:
    "%(zz)s" % d
    assert False
except KeyError:
    pass
print("ok")
