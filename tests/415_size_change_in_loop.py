# A dict or a set that changes its size while a `for` walks it: the next step raises, as in CPython.
def run(name, walk, make):
    seen = []
    d = make()
    try:
        walk(d, seen)
        print(name, "no error", seen, d)
    except RuntimeError as e:
        print(name, "RuntimeError:", e, seen, d)


def small():
    return {"a": 1, "b": 2, "c": 3}


def one():
    return {"a": 1}


def full():
    return {i: i for i in range(16)}


def holes():
    d = {i: i for i in range(8)}
    for i in (0, 3, 4, 7):
        del d[i]
    return d


def delete(d, k):
    del d[k]


def pop(d, k):
    d.pop(k)


def popitem(d, k):
    d.popitem()


def new(d, k):
    d["new"] = 1


def default(d, k):
    d.setdefault("other", []).append(1)


def update(d, k):
    d.update({"x": 1, "y": 2})


def clear(d, k):
    d.clear()


def rename(d, k):
    d[str(k) + "_"] = d.pop(k)


def refill(d, k):
    n = len(d)
    d.clear()
    for i in range(n + 1):
        d[i + 100] = i


def same(d, k):
    d[k] = 5


def nothing(d, k):
    d.pop("missing", None)


def there_and_back(d, k):
    d["temp"] = 1
    del d["temp"]


def keys(change):
    def walk(d, seen):
        for k in d:
            seen.append(k)
            change(d, k)
    return walk


def of_keys(change):
    def walk(d, seen):
        for k in d.keys():
            seen.append(k)
            change(d, k)
    return walk


def items(change):
    def walk(d, seen):
        for k, v in d.items():
            seen.append((k, v))
            change(d, k)
    return walk


def pairs(change):
    def walk(d, seen):
        for p in d.items():
            seen.append(p)
            change(d, p[0])
    return walk


def values(change):
    def walk(d, seen):
        for v in d.values():
            seen.append(v)
            change(d, next(iter(d)))
    return walk


def comprehension(change):
    def walk(d, seen):
        [(seen.append(k), change(d, k)) for k, v in d.items()]
    return walk


def generator(change):
    def walk(d, seen):
        for k in (k for k in d):
            seen.append(k)
            change(d, k)
    return walk


def by_iter(change):
    def walk(d, seen):
        for k in iter(d):
            seen.append(k)
            change(d, k)
    return walk


def by_enumerate(change):
    def walk(d, seen):
        for i, k in enumerate(d):
            seen.append(k)
            change(d, k)
    return walk


def by_map(change):
    def walk(d, seen):
        for k in map(lambda k: k, d):
            seen.append(k)
            change(d, k)
    return walk


for how in (keys, of_keys, items, pairs, values, comprehension, generator, by_iter, by_enumerate, by_map):
    for change in (delete, pop, popitem, new, default, update, clear, refill, same, nothing):
        for make in (small, one, full, holes):
            run(how.__name__ + " " + change.__name__ + " " + make.__name__, how(change), make)
def last_to_end(d, k):
    if len(d) > 1 and k != list(d)[-1]:
        v = d.pop(list(d)[-1])
        d["last"] = v


def next_to_end(d, k):
    names = list(d)
    if k == names[0] and len(d) > 1:
        d[names[1]] = d.pop(names[1])


for how in (keys, of_keys, items, values, by_iter, by_enumerate, by_map):
    for change in (last_to_end, next_to_end):
        run(how.__name__ + " " + change.__name__, how(change), small)
for how in (keys, of_keys, items):
    run(how.__name__ + " there_and_back", how(there_and_back), one)
for how in (of_keys, items):
    run(how.__name__ + " rename", how(rename), small)


# the change after the last item counts too, and leaving the loop first is no error
d = {"a": 1, "b": 2}
for k in d:
    del d[k]
    break
print(d)


# the dict of a module and of an attribute
d = small()
try:
    for k, v in d.items():
        del d[k]
except RuntimeError as e:
    print(e, d)


class Box:
    def __init__(self):
        self.d = small()

    def walk(self, how):
        try:
            for x in getattr(self.d, how)():
                self.d["new"] = 1
        except RuntimeError:
            pass
        for v in self.d.values():
            self.d.clear()


try:
    Box().walk("keys")
except RuntimeError as e:
    print(e)


def first(d):
    for k, v in d.items():
        d["more"] = 1
        return k, v


print(first({1: 2}), first({}))

d = small()
for k, v in d.items():
    if k == "a":
        d["c"] = 30
    print(k, v)
for v in d.values():
    print(v)
else:
    print("else")
for a, x in d.items():
    for b, y in d.items():
        print(a, b, x * y)
print([v for v in {}.values()], [p for p in {}.items()], list(d.items()), list(d.values()))
kept = list(d.items())
d.clear()
print(kept, d)

it = iter({1: 1, 2: 2})
print(next(it), next(it), next(it, "end"), next(it, "end"))
d = small()
it = iter(d)
d["later"] = 1
try:
    print(next(it))
except RuntimeError as e:
    print("RuntimeError:", e)


# sets
def change_set(name, change):
    for size in (1, 4, 16):
        s = set(range(size))
        n = 0
        try:
            for x in s:
                n += 1
                change(s, x)
            print(name, "no error", n, len(s))
        except RuntimeError as e:
            print(name, "RuntimeError:", e, n, len(s))


change_set("add", lambda s, x: s.add(100 + x))
change_set("add the same", lambda s, x: s.add(x))
change_set("discard", lambda s, x: s.discard(x))
change_set("discard nothing", lambda s, x: s.discard(-1))
change_set("remove", lambda s, x: s.remove(x))
change_set("pop", lambda s, x: s.pop())
change_set("clear", lambda s, x: s.clear())
change_set("update", lambda s, x: s.update([7000, 8000]))
s = {1, 2, 3}
for x in s:
    s.discard(x)
    break
print(len(s))
