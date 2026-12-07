# The bytes forms CPython prints are compared as lists of numbers.
import struct
def nums(buf):
    return [buf[i] for i in range(len(buf))]
print(nums(struct.pack("<q", -9223372036854775807 - 1)), nums(struct.pack("<Q", 0)))
print(struct.unpack("<q", struct.pack("<q", 9223372036854775807))[0])
for fmt, v in (("<b", 128), ("<b", -129), ("<B", -1), ("<B", 256), ("<h", 40000), ("<H", -1), ("<i", 2 ** 31), ("<I", -1), ("<I", 2 ** 32)):
    try:
        print(fmt, v, nums(struct.pack(fmt, v)))
    except Exception:
        print(fmt, v, "error")
print(struct.calcsize("<iqh"), struct.calcsize("@iqh") >= 14)
