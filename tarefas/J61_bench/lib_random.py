# J61: random, math, struct, heapq, hashlib
import hashlib
import heapq
import math
import random
import struct

r = random.Random(7)
heap = []
total = 0.0
for i in range(20000):
    x = r.random()
    heapq.heappush(heap, x)
    total += math.sin(x) * math.sqrt(x) + r.randint(0, 9)
    if i % 2:
        heapq.heappop(heap)
for i in range(3000):
    total += struct.unpack("<if", struct.pack("<if", i, 1.5))[0]
text = "x" * 100000
print(round(total, 6), hashlib.sha256(text.encode() if hasattr(text, "encode") else text).hexdigest())
