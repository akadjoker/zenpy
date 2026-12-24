import base64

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
        print(name, shown(f()))
    except Exception as e:
        kind = type(e).__name__
        print(name, "ValueError" if kind == "Error" else kind, e)     # binascii.Error is a ValueError


def code(x):
    print(text(base64.b64encode(raw(x))), text(base64.urlsafe_b64encode(raw(x))), text(base64.b32encode(raw(x))),
          text(base64.b16encode(raw(x))))


# RFC 4648, section 10
for word in ["", "f", "fo", "foo", "foob", "fooba", "foobar"]:
    code(word)
code("\x00")
code("\x00\x00\x00")
code("\xff\xfe\xfd\xfb\xef\xbe")
code(TABLE)
print(shown(base64.b64decode(base64.b64encode(raw(TABLE)))) == shown(raw(TABLE)))
print(text(base64.b64encode(raw("\xff\xef\xbe"), raw("-_"))), text(base64.b64encode(raw("\xff\xef\xbe"), altchars=raw(".!"))))

cases = ["", "=", "==", "====", "YQ==", "YQ=", "YQ", "Y", "YWJj", "YWJj=", "YWJj==", "YWJjY", "YWJjZA", "YWJjZA==", "Y===",
         "YQ==x", "YQ==YQ==", "Y=Q=", "YQ=a=", "YWI=", "YWI==", "YWI=x", "AAAAA=", "\n", "YQ==\n", "=YQ=", "YQ=\n=", "Y Q = =",
         "Y\nW\nJ\nj", "__-8", "//+8", "-_+/", "Y!Q=="]
for s in cases:
    show("b64 " + repr(s), lambda: base64.b64decode(s))
    show("strict", lambda: base64.b64decode(s, validate=True))
    show("alt", lambda: base64.b64decode(s, "-_"))
    show("alt strict", lambda: base64.b64decode(s, "-_", True))
    show("urlsafe", lambda: base64.urlsafe_b64decode(s))
cases = ["", "a", "A", "AB", "0f", "0F", "0G", "ME======", "me======", "ME==", "MFRGG===", "MFRGGZDF", "========", "M=======",
         "MF======", "MFR=====", "MFRG====", "MFRGGZ==", "MFRGGZD=", "M1RGG===", "ME======ME======", "ME====A=",
         "MFRGGZDFMFRGG===", "M0======", "M1======", "DEADbeef", "\n"]
for s in cases:
    show("b32 " + repr(s), lambda: base64.b32decode(s))
    show("fold", lambda: base64.b32decode(s, True))
    show("map", lambda: base64.b32decode(s, casefold=True, map01="l"))
    show("b16", lambda: base64.b16decode(s))
    show("fold", lambda: base64.b16decode(s, casefold=True))
show("map I", lambda: base64.b32decode("M1======", map01=raw("I")))
show("map L", lambda: base64.b32decode("M1======", map01="L"))

show("int", lambda: base64.b64encode(5))
show("int", lambda: base64.b64decode(5))
show("None", lambda: base64.b32decode(None))
show("int", lambda: base64.b16encode(1.5))
show("int", lambda: base64.b32encode(5))
show("none", lambda: base64.b64encode())
show("none", lambda: base64.b64decode())
show("four", lambda: base64.b64decode("YQ==", None, True, 1))
show("two", lambda: base64.b32encode(raw("a"), 1))
show("keyword", lambda: base64.b16decode("AA", x=1))
show("not ASCII", lambda: base64.b64decode("YQ==\xe9"))
show("not ASCII", lambda: base64.b16decode("\xe9"))
