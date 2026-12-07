# The .out is zen's: past 64 bits it raises where CPython has big ints (and no unicode digits, json 1e400).
for s in ["9" * 40, "-9223372036854775808", "9223372036854775807", "9223372036854775808", "--5", "+-5", "- 5", " 12 ", "1_000", "1__0", "_1", "1_", "0x10", "12\x00", "-0", "+7", "", " ", "0b", "٣"]:
    try:
        print(repr(s), int(s))
    except (ValueError, OverflowError) as e:
        print(repr(s), type(e).__name__)
for s, b in (("ff", 16), ("0xff", 16), ("0xff", 0), ("0o17", 0), ("0b11", 0), ("010", 0), ("0", 0), ("00", 0), ("z", 36), ("Z", 36), ("10", 2), ("12", 2), ("0x", 16), ("7fffffffffffffff", 16), ("8000000000000000", 16), ("-8000000000000000", 16)):
    try:
        print(s, b, int(s, b))
    except (ValueError, OverflowError) as e:
        print(s, b, type(e).__name__)
for b in (1, 37, -1, 100):
    try:
        print(int("5", b))
    except ValueError:
        print("base", b)
