# Zen `zlib` Library Reference

Import with: `import zlib`

Python's `zlib` for reading: the two checksums and `decompress`. **There is no `compress`**.

| Function | Description |
|----------|-------------|
| `crc32(data, value=0)` | the CRC-32 of zip, gzip and PNG |
| `adler32(data, value=1)` | the Adler-32 of zlib streams |
| `decompress(data, wbits=15, bufsize=0)` | the data unpacked and checked, in a `str`. `wbits=31` is for gzip, `47` for zlib or gzip, `-15` for raw deflate |
| `error` | what `decompress` raises for damaged data or data that ends too soon |

The data is a `str` (which holds any byte in zen) or a `Uint8Array`. The result is a whole number from 0 to 4294967295.
Give the last result as `value` to go on with the next piece of data:

```python
import zlib

crc = 0
for block in blocks:
    crc = zlib.crc32(block, crc)
print("%08x" % crc)
```

`decompress` takes only the first stream of the data, checks every bound and holds the memory limit of the VM. For some kinds
of damage the text of the error differs from Python's, a wrong `wbits` is a `ValueError`, and `bufsize` does nothing. Not there:
`compress`, `compressobj`, `decompressobj`.

Python wants `bytes`, and refuses a `str`. Only the low 32 bits of `value` count, as in Python.

These find damage by accident, not changes made on purpose. For that use `hashlib.sha256`.
