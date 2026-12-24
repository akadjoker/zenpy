# J62: struct has the codes s (a string of n bytes), ? (bool) and l / L.
import struct

print(struct.calcsize("<4s?lL"), struct.calcsize(">10sH"), struct.calcsize("=l"))
data = struct.pack("<4sH?3s", "RIFF".encode(), 7, True, "a".encode())
print(len(data), [data[i] for i in range(len(data))])
tag, n, flag, name = struct.unpack("<4sH?3s", data)
print(tag.decode(), n, flag, len(name), name.decode()[0])
print(struct.unpack_from(">2l", struct.pack(">3l", 1, -2, 3), 4)[0], struct.pack("<2s", "abcd".encode())[1])


def message(f):
    try:
        f()
    except Exception as e:
        return "refused"
    return "no error"


print(message(lambda: struct.pack("4s", 5)), message(lambda: struct.pack("z", 5)))
