# Zen `zlib` Library Reference

Import with: `import zlib`

The two checksums of Python's `zlib`. **There is no compression**: `compress` and `decompress` are not there.

| Function | Description |
|----------|-------------|
| `crc32(data, value=0)` | the CRC-32 of zip, gzip and PNG |
| `adler32(data, value=1)` | the Adler-32 of zlib streams |

The data is a `str` (which holds any byte in zen) or a `Uint8Array`. The result is a whole number from 0 to 4294967295.
Give the last result as `value` to go on with the next piece of data:

```python
import zlib

crc = 0
for block in blocks:
    crc = zlib.crc32(block, crc)
print("%08x" % crc)
```

Python wants `bytes`, and refuses a `str`. Only the low 32 bits of `value` count, as in Python.

These find damage by accident, not changes made on purpose. For that use `hashlib.sha256`.
