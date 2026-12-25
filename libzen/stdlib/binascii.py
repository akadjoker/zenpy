# binascii: hexadecimal and base64 of bytes, which are str in zenpy. See docs/zenpy_small_modules.md.
from base64 import b16decode, b16encode, b64decode, b64encode
from zlib import crc32

Error = ValueError


def hexlify(data):
    return b16encode(data).lower()


def unhexlify(text):
    if len(text) % 2:
        raise ValueError("Odd-length string")
    return b16decode(text.upper())


b2a_hex = hexlify
a2b_hex = unhexlify


def b2a_base64(data, newline=True):
    return b64encode(data) + ("\n" if newline else "")


def a2b_base64(text):
    return b64decode(text)
