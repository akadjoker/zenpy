# Zen `hashlib` Library Reference

Import with: `import hashlib`

Checksums and fingerprints of data, as Python's `hashlib`: MD5, SHA-1, SHA-256 and SHA-512.

| Call | Description |
|------|-------------|
| `md5(data="")`, `sha1(data="")`, `sha256(data="")`, `sha512(data="")` | a new hash object, with the first data |
| `new(name, data="")` | the same by name (`"sha256"`, `"SHA256"`); `ValueError` for a name it does not have |
| `algorithms_available`, `algorithms_guaranteed` | sets of the names |

| On a hash object | Description |
|------------------|-------------|
| `update(data)` | add more data |
| `digest()` | the result as raw bytes, in a `str` |
| `hexdigest()` | the result as hexadecimal text |
| `copy()` | a second object with the same data so far |
| `name`, `digest_size`, `block_size` | read only |

The data is a `str` (which holds any byte in zen) or a `Uint8Array`. Python wants `bytes`, and refuses a `str`.

```python
import hashlib

h = hashlib.sha256()
f = open("level.dat", "rb")
while True:
    block = f.read(65536)
    if not block:
        break
    h.update(block)
print(h.hexdigest())
```

MD5 and SHA-1 are for checking files and for old formats. They do not protect against someone who wants two files with
the same sum. No function here is meant for passwords.

Not there: `sha224`, `sha384`, `sha3_*`, `shake_*`, `blake2*`, `pbkdf2_hmac`, `scrypt`, `file_digest`.
The argument `usedforsecurity` is accepted and does nothing.
