s = "abc"
for f in (lambda: s.ljust(2 ** 62), lambda: s.center(2 ** 40), lambda: s.zfill(2 ** 62), lambda: "{:>4611686018427387904}".format(1), lambda: s.expandtabs(2 ** 40) if hasattr(s, "expandtabs") else s * (2 ** 62)):
    try:
        print(len(f()))
    except (MemoryError, OverflowError, ValueError):
        print("error")
print(s.ljust(-5), s.rjust(5, "*"))
