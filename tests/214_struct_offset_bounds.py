# Bug 59: struct.unpack_from / pack_into with an offset near 2^31 (or past 2^32) wrapped in a 32-bit int, passed the
# bounds check and read or wrote far outside the buffer (SIGSEGV). Each one is an error, as in CPython.
import struct
buf = struct.pack("ii", 1, 2)
print(struct.unpack_from("i", buf, 0)[0], struct.unpack_from("i", buf, 4)[0])
for off in [5, 8, -9, 2147483644, 2147483645, 2147483647, 4294967296, 4294967297, 9223372036854775807]:
    try:
        struct.unpack_from("i", buf, off)
        print(off, "unpack_from read")
    except Exception:
        print(off, "unpack_from error")
for off in [8, 2147483645, 2147483647, 4294967297, 9223372036854775807]:
    try:
        struct.pack_into("i", buf, off, 7)
        print(off, "pack_into wrote")
    except Exception:
        print(off, "pack_into error")
