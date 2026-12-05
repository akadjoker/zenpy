# J24, native objects freed by the GC: struct buffers, random.Random generators,
# json round trips, os.listdir and Signal, kept in lists, dicts, closures and
# class attributes, freed in any order, over many collections.
import json
import os
import random
import struct
from random import Random


class Keep:
    def __init__(self, i):
        self.rng = Random(i)
        self.buf = struct.pack("<iHd", i, i % 100, i / 8)
        self.doc = json.loads(json.dumps({"i": i, "l": [str(i)] * 3, "n": {"x": [i, None, True]}}))

    def check(self, i):
        a, b, c = struct.unpack("<iHd", self.buf)
        assert a == i and b == i % 100 and c == i / 8
        assert self.doc["i"] == i and self.doc["l"][2] == str(i)
        assert self.doc["n"]["x"][0] == i and self.doc["n"]["x"][2] == True


def stream(seed):
    r = Random(seed)
    def next_value():
        return r.randrange(1000000)
    return next_value


# the same seed gives the same stream whatever the collector does in between
expected = [stream(7)() for i in range(1)]
keeps = {}
streams = []
methods = []
for i in range(3000):
    k = Keep(i)
    if i % 25 == 0:
        keeps[i] = k
        streams.append([i, stream(7)])
        methods.append(Random(i).random)    # only the bound method keeps it alive
    if i % 250 == 249:
        del keeps[i - 249]
        streams.pop(len(streams) // 2)
        methods.pop(0)
    junk = [str(j) for j in range(30)]

for i in keeps:
    keeps[i].check(i)
assert len(keeps) == 108 and len(streams) == 108 and len(methods) == 108
for seed, s in streams:
    assert s() == expected[0]
total = 0.0
for m in methods:
    total += m()
assert 0.0 < total < 108.0

random.seed(42)
a = [random.randint(0, 99) for i in range(20)]
for i in range(500):
    junk = [Random(i) for j in range(10)]
random.seed(42)
assert a == [random.randint(0, 99) for i in range(20)]

# --- os.listdir builds its list with the collector running ---
DIR = "_zen_121_dir"
if not os.path.exists(DIR):
    os.mkdir(DIR)
for i in range(120):
    with open(os.path.join(DIR, "f%03d" % i), "w") as f:
        f.write("x")
firsts = []
for i in range(100):
    names = os.listdir(DIR)
    assert len(names) == 120
    firsts.append(sorted(names)[0])
    junk = [str(j) for j in range(100)]
assert firsts.count("f000") == 100
for n in os.listdir(DIR):
    os.remove(os.path.join(DIR, n))
os.remove(DIR)

# --- Signal keeps its listeners alive ---
sig = Signal()
got = []
def listener(i):
    def on(x):
        got.append(x + i)
    return on
for i in range(300):
    sig.connect(listener(i))
    junk = [0] * 100
sig.emit(1)
assert len(got) == 300 and sum(got) == 45150
sig = None
collect()
print("ok")
