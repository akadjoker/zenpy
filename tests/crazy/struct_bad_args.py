# The .out is zen's: past 64 bits it raises where CPython has big ints (and no unicode digits, json 1e400).
import struct
def good():
    return struct.pack("<i", 7)
tests = [
    lambda: struct.pack("<i"),
    lambda: struct.pack("<i", 1, 2),
    lambda: struct.pack("<i", "x"),
    lambda: struct.pack("<Z", 1),
    lambda: struct.unpack("<i", struct.pack("<h", 1)),
    lambda: struct.unpack("<i", struct.pack("<ib", 1, 2)),
    lambda: struct.unpack_from("<i", good(), 2),
    lambda: struct.unpack_from("<i", good(), -10),
    lambda: struct.pack("<999999999999i", 1),
    lambda: struct.calcsize("<99999999999999999999i"),
    lambda: struct.pack("<-1i", 1),
    lambda: struct.calcsize("<2000000000q"),
    lambda: struct.unpack("<i"),
    lambda: struct.calcsize(),
    lambda: struct.unpack(5, 5),
    lambda: struct.pack(None, 1),
]
for i, t in enumerate(tests):
    try:
        t()
        print(i, "ok")
    except Exception:
        print(i, "error")
