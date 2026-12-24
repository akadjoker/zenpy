# J60: the modules in C++: collections.deque, copy, base64, hashlib, zlib (checksums). Runs the same under python3.
import base64
import copy
import hashlib
import sys
import zlib
from collections import deque


CPYTHON = hasattr(sys, "getrefcount")  # its bytes are another type; in zenpy they are a str


def text(data):
    return data.decode("latin-1") if CPYTHON else data


def raw(s):
    return s.encode() if CPYTHON else s


d = deque([1, 2, 3], maxlen=3)
d.append(4)
assert list(d) == [2, 3, 4] and d.maxlen == 3 and len(d) == 3
d.appendleft(9)
assert list(d) == [9, 2, 3] and d.pop() == 3 and d.popleft() == 9 and d[0] == 2 and d[-1] == 2
q = deque()
for i in range(100):
    q.append(i)
    if i % 3 == 0:
        q.popleft()
assert len(q) == 66 and q[0] == 34 and q[-1] == 99 and 50 in q and 5 not in q
q.rotate(2)
assert q[0] == 98 and q[1] == 99 and q[2] == 34
q.extendleft([1, 2])
assert q[0] == 2 and q.index(34) == 4 and q.count(98) == 1
assert repr(deque("ab", 5)) == "deque(['a', 'b'], maxlen=5)"
try:
    deque().pop()
    assert False
except IndexError as e:
    assert str(e) == "pop from an empty deque"
try:
    for x in q:
        q.append(x)
    assert False
except RuntimeError as e:
    assert str(e) == "deque mutated during iteration"


class Node:
    def __init__(self, name):
        self.name = name
        self.links = []


a, b = Node("a"), Node("b")
a.links.append(b)
b.links.append(a)
c = copy.deepcopy(a)
assert c is not a and c.links[0].name == "b" and c.links[0].links[0] is c and c.links[0] is not b
s = copy.copy(a)
assert s is not a and s.links is a.links and s.name == "a"
rows = [[1, 2], {"k": [3]}]
other = copy.deepcopy([rows, rows])
assert other[0] is other[1] and other[0] is not rows and other[0] == rows

assert text(base64.b64encode(raw("Hello, zen!"))) == "SGVsbG8sIHplbiE="
assert text(base64.b64decode("SGVsbG8sIHplbiE=")) == "Hello, zen!"
assert text(base64.urlsafe_b64encode(base64.b64decode("+//+"))) == "-__-"
assert text(base64.b32encode(raw("zen"))) == "PJSW4==="

assert hashlib.md5(raw("")).hexdigest() == "d41d8cd98f00b204e9800998ecf8427e"
assert hashlib.sha1(raw("abc")).hexdigest() == "a9993e364706816aba3e25717850c26c9cd0d89d"
h = hashlib.sha256()
h.update(raw("a"))
k = h.copy()
h.update(raw("bc"))
assert h.hexdigest() == "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"
assert k.hexdigest() == hashlib.new("sha256", raw("a")).hexdigest() and h.digest_size == 32 and h.name == "sha256"
assert hashlib.sha512(raw("a" * 200)).hexdigest()[:16] == "4b11459c33f52a22"
assert zlib.crc32(raw("123456789")) == 3421780262 and zlib.adler32(raw("Wikipedia")) == 300286872
assert zlib.crc32(raw("6789"), zlib.crc32(raw("12345"))) == 3421780262
print("ok")
