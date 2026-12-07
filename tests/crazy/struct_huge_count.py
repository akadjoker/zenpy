# expect: any
import struct
try:
    print(len(struct.pack("<1000000000s", b"a")))
except Exception as e:
    print("error")
