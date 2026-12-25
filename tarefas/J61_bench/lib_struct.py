# J61: struct both ways, the math of a small geometry program, json dumps of small things, exceptions caught
import json
import math
import struct

total = 0
for i in range(40000):
    a, b, c = struct.unpack("<HIf", struct.pack("<HIf", i & 0xFFFF, i * 7, i / 2))
    total += a + b + int(c)
for i in range(1, 60000):
    total += math.floor(math.hypot(i, 3) + math.sqrt(i) + math.atan2(i, 5) * 10) + math.gcd(i, 360)
for i in range(6000):
    total += len(json.dumps({"id": i, "tags": ["a", "b"], "x": i / 4}))
for i in range(30000):
    try:
        if i % 2:
            raise ValueError("odd")
        total += {}["missing"]
    except (ValueError, KeyError) as e:
        total += len(str(e))
print(total)
