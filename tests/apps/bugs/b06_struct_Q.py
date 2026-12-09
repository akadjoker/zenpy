import struct
print(struct.unpack("<Q", struct.pack("<Q", 10 ** 15))[0])
