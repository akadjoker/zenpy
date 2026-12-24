import hashlib
import zlib

import sys
PY = hasattr(sys, "getrefcount")       # zen has no bytes: a str holds any byte there
TABLE = ("\x00\x01\x02\x03\x04\x05\x06\x07\x08\x09\x0a\x0b\x0c\x0d\x0e\x0f"
         "\x10\x11\x12\x13\x14\x15\x16\x17\x18\x19\x1a\x1b\x1c\x1d\x1e\x1f"
         "\x20\x21\x22\x23\x24\x25\x26\x27\x28\x29\x2a\x2b\x2c\x2d\x2e\x2f"
         "\x30\x31\x32\x33\x34\x35\x36\x37\x38\x39\x3a\x3b\x3c\x3d\x3e\x3f"
         "\x40\x41\x42\x43\x44\x45\x46\x47\x48\x49\x4a\x4b\x4c\x4d\x4e\x4f"
         "\x50\x51\x52\x53\x54\x55\x56\x57\x58\x59\x5a\x5b\x5c\x5d\x5e\x5f"
         "\x60\x61\x62\x63\x64\x65\x66\x67\x68\x69\x6a\x6b\x6c\x6d\x6e\x6f"
         "\x70\x71\x72\x73\x74\x75\x76\x77\x78\x79\x7a\x7b\x7c\x7d\x7e\x7f"
         "\x80\x81\x82\x83\x84\x85\x86\x87\x88\x89\x8a\x8b\x8c\x8d\x8e\x8f"
         "\x90\x91\x92\x93\x94\x95\x96\x97\x98\x99\x9a\x9b\x9c\x9d\x9e\x9f"
         "\xa0\xa1\xa2\xa3\xa4\xa5\xa6\xa7\xa8\xa9\xaa\xab\xac\xad\xae\xaf"
         "\xb0\xb1\xb2\xb3\xb4\xb5\xb6\xb7\xb8\xb9\xba\xbb\xbc\xbd\xbe\xbf"
         "\xc0\xc1\xc2\xc3\xc4\xc5\xc6\xc7\xc8\xc9\xca\xcb\xcc\xcd\xce\xcf"
         "\xd0\xd1\xd2\xd3\xd4\xd5\xd6\xd7\xd8\xd9\xda\xdb\xdc\xdd\xde\xdf"
         "\xe0\xe1\xe2\xe3\xe4\xe5\xe6\xe7\xe8\xe9\xea\xeb\xec\xed\xee\xef"
         "\xf0\xf1\xf2\xf3\xf4\xf5\xf6\xf7\xf8\xf9\xfa\xfb\xfc\xfd\xfe\xff")


def raw(s):
    return s.encode("latin-1") if PY else s


def text(x):
    return x.decode("latin-1") if PY else x


def shown(x):
    x = text(x)
    return "".join(["%02x" % TABLE.index(c) for c in x])


def show(name, f):
    try:
        print(name, f())
    except Exception as e:
        print(name, type(e).__name__, e)


NAMES = ["md5", "sha1", "sha256", "sha512"]

# the vectors of RFC 1321 and FIPS 180: nothing, "abc", 448 and 896 bits, a million of "a"
LONG = "abcdbcdecdefdefgefghfghighijhijkijkljklmklmnlmnomnopnopq"
LONGER = ("abcdefghbcdefghicdefghijdefghijkefghijklfghijklmghijklmn"
          "hijklmnoijklmnopjklmnopqklmnopqrlmnopqrsmnopqrstnopqrstu")
KNOWN = [
    ["md5", "", "d41d8cd98f00b204e9800998ecf8427e"],
    ["md5", "abc", "900150983cd24fb0d6963f7d28e17f72"],
    ["md5", "message digest", "f96b697d7cb7938d525a2f31aaf161d0"],
    ["sha1", "abc", "a9993e364706816aba3e25717850c26c9cd0d89d"],
    ["sha1", LONG, "84983e441c3bd26ebaae4aa1f95129e5e54670f1"],
    ["sha1", "a" * 1000000, "34aa973cd4c4daa4f61eeb2bdbad27316534016f"],
    ["sha256", "abc", "ba7816bf8f01cfea414140de5dae2223b00361a396177a9cb410ff61f20015ad"],
    ["sha256", LONG, "248d6a61d20638b8e5c026930c3e6039a33ce45964ff2167f6ecedd419db06c1"],
    ["sha256", "a" * 1000000, "cdc76e5c9914fb9281a1c7e284d73e67f1809a48a497200e046d39ccc7112cd0"],
    ["sha512", "abc", "ddaf35a193617abacc417349ae20413112e6fa4e89a97ea20a9eeee64b55d39a"
                      "2192992a274fc1a836ba3c23a3feebbd454d4423643ce80e2a9ac94fa54ca49f"],
    ["sha512", LONGER, "8e959b75dae313da8cf4f72814fc143f8f7779c6eb9f7fa17299aeadb6889018"
                       "501d289e4900f7e4331b99dec4b5433ac7d329eeb6dd26545e96e55b874be909"],
    ["sha512", "a" * 1000000, "e718483d0ce769644e2e42c7bc15b4638e1f98b13b2044285632a803afa973eb"
                              "de0ff244877ea60a4cb0432ce577c31beb009c5c2c49aa2e4eadb217ad8cc09b"],
]
for name, data, want in KNOWN:
    print(name, len(data), hashlib.new(name, raw(data)).hexdigest() == want)

for name in NAMES:
    h = hashlib.new(name)
    print(h.name, h.digest_size, h.block_size, h.hexdigest())
    h.update(raw("one"))
    k = h.copy()
    first = h.hexdigest()
    h.update(raw("two"))
    k.update(raw("two"))
    print(first == hashlib.new(name, raw("one")).hexdigest(), h.hexdigest() == k.hexdigest(), h.hexdigest(), h.hexdigest())
    print(shown(h.digest()) == h.hexdigest(), len(h.digest()), h == k, name in hashlib.algorithms_guaranteed)
print(hashlib.md5(raw("a")).hexdigest(), hashlib.sha1(raw("a")).hexdigest(), hashlib.sha256(raw("a")).hexdigest())
print(hashlib.sha512(raw("a")).hexdigest())
print(hashlib.md5(raw("a"), usedforsecurity=False).hexdigest(), hashlib.new("SHA256", data=raw("a")).name,
      hashlib.new("sha-256").name, hashlib.new(name="md5").name)

# every size round the ends of a block, in one piece, in two and byte by byte
data = raw(TABLE + TABLE[::-1])
for name in NAMES:
    total = hashlib.new(name)
    for n in range(0, 300):
        one = hashlib.new(name, data[:n])
        two = hashlib.new(name)
        two.update(data[:n // 3])
        two.update(data[n // 3:n])
        if one.hexdigest() != two.hexdigest():
            print("pieces differ", name, n)
        total.update(one.digest())
    each = hashlib.new(name)
    for n in range(300):
        each.update(data[n:n + 1])
    print(name, total.hexdigest(), each.hexdigest() == hashlib.new(name, data[:300]).hexdigest())

show("unknown", lambda: hashlib.new("foo"))
show("int name", lambda: hashlib.new(5))
show("int", lambda: hashlib.md5(5))
show("None", lambda: hashlib.sha256(None))
show("two", lambda: hashlib.md5(raw("a"), raw("b")))
show("update()", lambda: hashlib.md5().update())
show("update(5)", lambda: hashlib.md5().update(5))
show("digest(1)", lambda: hashlib.md5().digest(1))
show("copy(1)", lambda: hashlib.md5().copy(1))

# ---- zlib's checksums
for f in [zlib.crc32, zlib.adler32]:
    print(f(raw("")), f(raw("a")), f(raw("123456789")), f(raw(TABLE)), f(raw(TABLE * 100)), f(raw("\xff" * 20000)))
    print(f(raw("89"), f(raw("1234567"))), f(raw(""), 12345), f(raw("a"), 0xffffffff), f(raw("a"), -1), f(raw("a"), 2**40 + 5), f(raw("a"), True))
    show("none", lambda: f())
    show("int", lambda: f(5))
    show("str start", lambda: f(raw("a"), "b"))
    show("float start", lambda: f(raw("a"), 1.0))
    show("None start", lambda: f(raw("a"), None))
    show("three", lambda: f(raw("a"), 1, 2))
