# A small file archiver: many files in one, with a JSON index that holds the size, the crc32 and the sha256 of each
# file, and names in base64 so any name is safe. It packs, lists, checks, takes out, and finds damage.
import base64
import hashlib
import json
import os
import random
import zlib

import sys
PY = hasattr(sys, "getrefcount")
MAGIC = "ZARC1\n"


def raw(text):
    # one byte for each character (in zen a str is bytes already)
    return text.encode("latin-1") if PY else text


def text(data):
    return data.decode("latin-1") if PY else data


def write(path, data):
    f = open(path, "wb")
    f.write(data)
    f.close()


def read(path):
    f = open(path, "rb")
    data = f.read()
    f.close()
    return data


class ArchiveError(Exception):
    pass


class Archive:
    def __init__(self):
        self.entries = []
        self.body = []
        self.size = 0
        self.by_hash = {}

    def add(self, name, data):
        digest = hashlib.sha256(data).hexdigest()
        at = self.by_hash.get(digest)
        if at is None:
            # the same content is kept once
            at = self.size
            self.by_hash[digest] = at
            self.body.append(data)
            self.size += len(data)
        self.entries.append({
            "name": text(base64.urlsafe_b64encode(raw(name))),
            "at": at,
            "size": len(data),
            "crc": zlib.crc32(data),
            "sha256": digest,
        })

    def save(self, path):
        index = raw(json.dumps({"files": self.entries, "version": 1}))
        head = "%s%d %d\n" % (MAGIC, len(index), zlib.adler32(index))
        out = raw(head) + index
        for data in self.body:
            out += data
        write(path, out)
        return len(out)


class Reader:
    def __init__(self, path):
        data = read(path)
        if text(data[:len(MAGIC)]) != MAGIC:
            raise ArchiveError("not an archive")
        start = len(MAGIC)
        end = start
        while text(data[end:end + 1]) != "\n":
            end += 1
            if end >= len(data):
                raise ArchiveError("no index")
        sizes = text(data[start:end]).split(" ")
        index = data[end + 1:end + 1 + int(sizes[0])]
        if zlib.adler32(index) != int(sizes[1]):
            raise ArchiveError("the index is damaged")
        self.files = json.loads(text(index))["files"]
        self.body = data[end + 1 + int(sizes[0]):]

    def names(self):
        return [text(base64.urlsafe_b64decode(f["name"])) for f in self.files]

    def get(self, i):
        f = self.files[i]
        data = self.body[f["at"]:f["at"] + f["size"]]
        if len(data) != f["size"]:
            raise ArchiveError("cut short: %d of %d bytes" % (len(data), f["size"]))
        return data

    def check(self):
        bad = []
        for i in range(len(self.files)):
            f = self.files[i]
            try:
                data = self.get(i)
            except ArchiveError as e:
                bad.append(self.names()[i] + ": " + str(e))
                continue
            if zlib.crc32(data) != f["crc"]:
                bad.append(self.names()[i] + ": crc32")
            elif hashlib.new("sha256", data).hexdigest() != f["sha256"]:
                bad.append(self.names()[i] + ": sha256")
        return bad


r = random.Random(60)
path = "archive_index_test.zarc"
files = [
    ["readme.txt", raw("An archive.\n" * 40)],
    ["empty", raw("")],
    ["maps/level 1.map", raw("".join([chr(r.randrange(32, 127)) for i in range(5000)]))],
    ["copy of level 1.map", None],
    ["odd/../name?*:\"<>|.bin", raw("\x00\x01\xff\xfe\r\n\x00" * 333)],
    ["x" * 100, raw("\xff")],
]
files[3][1] = files[2][1]

a = Archive()
for name, data in files:
    a.add(name, data)
print("saved", a.save(path) > a.size, a.size, len(a.body), "parts for", len(a.entries), "files")

z = Reader(path)
for name in z.names():
    print(" ", name)
for f in z.files:
    print(f["name"][:24], f["at"], f["size"], "%08x" % f["crc"], f["sha256"][:16])
print("same", [z.get(i) == files[i][1] for i in range(len(files))], z.check())

# the whole archive read in blocks gives the same sums as in one go
data = read(path)
whole = hashlib.sha256()
crc = 0
adler = 1
for i in range(0, len(data), 777):
    block = data[i:i + 777]
    whole.update(block)
    crc = zlib.crc32(block, crc)
    adler = zlib.adler32(block, adler)
print(whole.hexdigest() == hashlib.sha256(data).hexdigest(), crc == zlib.crc32(data), adler == zlib.adler32(data))


def damage(label, data):
    write(path, data)
    try:
        print(label, Reader(path).check())
    except ArchiveError as e:
        print(label, "ArchiveError:", e)


end = len(data)
damage("last byte", data[:end - 1] + raw("\x00"))
damage("in a map", data[:end - 4000] + raw("\x01") + data[end - 3999:])
damage("in the index", data[:60] + raw("!") + data[61:])
damage("cut", data[:end - 3000])
damage("other file", raw("PK\x03\x04") + data)
damage("only the start", raw(MAGIC))
os.remove(path)
