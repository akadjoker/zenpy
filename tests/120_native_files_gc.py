# J24, native objects freed by the GC: files closed by `with` while an exception
# is leaving, reads and writes on a closed file, and open files kept in lists,
# dicts, closures and class attributes, then dropped in any order.
import os

PATH = "_zen_120.txt"
w = open(PATH, "w")
w.write("hello zen")
w.close()
w.close()                                   # twice is fine

# --- a closed file raises on use ---
def raises(f):
    try:
        f()
    except Exception:
        return True
    return False

f = open(PATH)
f.close()
assert raises(lambda: f.read())
assert raises(lambda: f.readlines())
assert raises(lambda: f.write("z"))

# --- `with` closes on every way out ---
seen = []

def leave(how):
    for i in range(2):
        try:
            with open(PATH) as a:
                seen.append(a)
                with open(PATH) as b:
                    seen.append(b)
                    if how == 0:
                        raise ValueError("boom")
                    if how == 1:
                        return i
                    if how == 2:
                        break
                    if how == 3:
                        continue
                    [][1]
        except (ValueError, IndexError):
            pass
        finally:
            seen.append(None)
    return -1

for n in range(60):
    leave(n % 5)
closed = 0
for h in seen:
    if h is not None:
        assert raises(lambda: h.read())
        closed += 1
assert closed > 100
seen = []

# --- open files held by lists, dicts, closures and class attributes ---
class Holder:
    def __init__(self, f):
        self.f = f

    def size(self):
        return len(self.f.readlines())

def reader(i):
    f = open(PATH)
    def get():
        return f.read(i % 5 + 1)
    return get

kept = []
table = {}
holders = []
total = 0
for i in range(3000):
    get = reader(i)
    h = Holder(open(PATH))
    x = open(PATH)                          # never closed, dropped at once
    if i % 20 == 0:
        kept.append(get)
        table[i] = [open(PATH), h]
        holders.append(h)
    if i % 200 == 199:
        # drop in an order that is not the order of creation
        kept.pop(len(kept) // 2)
        del table[i - 199]
        holders.pop(0)
    total += len(h.f.read())
    junk = [0] * 500
assert total == 3000 * 9
assert len(kept) == 135 and len(table) == 135 and len(holders) == 135
assert sum(len(g()) for g in kept) > 0
assert sum(len(v[0].read()) for v in table.values()) == 135 * 9
assert sum(h.size() for h in holders) <= 135

kept = None
table = None
holders = None
collect()

# --- write, close through `with`, read back, many times ---
for i in range(1500):
    with open(PATH, "w") as f:
        f.write(str(i))
    with open(PATH) as f:
        assert int(f.read()) == i

os.remove(PATH)
print("ok")
