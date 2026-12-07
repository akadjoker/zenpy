# chr(255) is two bytes in zen (UTF-8 strings).
for v in [0, 127, -1, 0x110000]:
    try:
        print(len(chr(v)))
    except (ValueError, OverflowError) as e:
        print(type(e).__name__)
for s in ["", "ab"]:
    try:
        print(ord(s))
    except TypeError:
        print("TypeError")
