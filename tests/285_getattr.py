# __getattr__(name): asked for an attribute only when there is none; hasattr and getattr with a default


class Proxy:
    kind = "proxy"

    def __init__(self, target):
        self._target = target
        self.asked = []

    def __getattr__(self, name):
        if name.startswith("no_"):
            raise AttributeError(name)
        self.asked.append(name)
        return getattr(self._target, name)

    @property
    def size(self):
        return len(self._target)

    @property
    def broken(self):
        raise AttributeError("not yet")


p = Proxy("a b")
assert p.upper() == "A B" and p.split() == ["a", "b"]
assert p.replace("a", "c") == "c b" and p.size == 3 and p.kind == "proxy"
assert p.asked == ["upper", "split", "replace"]
f = p.title
assert f() == "A B"
assert hasattr(p, "lower") and hasattr(p, "size") and hasattr(p, "kind")
assert not hasattr(p, "no_way") and getattr(p, "no_way", 7) == 7 and getattr(p, "kind", 7) == "proxy"
assert not hasattr(p, "zzz")
try:
    p.no_way
    assert False
except AttributeError as e:
    assert str(e) == "no_way"
try:
    getattr(p, "no_way")
    assert False
except AttributeError as e:
    assert str(e) == "no_way"


class Quiet:
    @property
    def broken(self):
        raise AttributeError("not yet")

    @property
    def wrong(self):
        return 1 // 0


q = Quiet()
assert not hasattr(q, "broken") and getattr(q, "broken", 3) == 3
try:
    hasattr(q, "wrong")
    assert False
except ZeroDivisionError:
    pass


class Config:
    def __init__(self, **values):
        self.values = values

    def __getattr__(self, name):
        try:
            return self.values[name]
        except KeyError:
            raise AttributeError(f"no setting {name!r}") from None


c = Config(host="here", port=80)
total = 0
for i in range(50):
    total += c.port
assert total == 4000 and c.host == "here"
assert [getattr(c, n, None) for n in ("host", "path", "port")] == ["here", None, 80]


class Late(Config):
    def fill(self, x):
        if x:
            self.path = x
        return self.path


assert Late(path="default").fill(None) == "default" and Late().fill("set") == "set"


class Lazy:
    def __getattr__(self, name):
        value = name * 2
        setattr(self, name, value)
        return value


z = Lazy()
assert z.ab == "abab" and z.ab == "abab" and "ab" in z.__dict__


class Calls:
    def __getattr__(self, name):
        def call(*args, **kwargs):
            return name, args, kwargs
        return call


assert Calls().anything(1, k=2) == ("anything", (1,), {"k": 2})
print("ok")
