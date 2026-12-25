# J61: hashlib over 1 MB and over short texts, base64 both ways
import base64
import hashlib

big = ("0123456789abcdef" * 65536).encode()
out = [f(big).hexdigest()[:8] for f in (hashlib.md5, hashlib.sha1, hashlib.sha256, hashlib.sha512)]
for i in range(4000):
    h = hashlib.sha256()
    h.update(("piece %d" % i).encode())
    out[i % 4] = h.hexdigest()[:8]
code = base64.b64encode(big)
print(out, len(code), base64.b64decode(code) == big)
