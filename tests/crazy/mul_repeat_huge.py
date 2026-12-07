for f in (lambda: "ab" * (2 ** 62), lambda: [1, 2] * (2 ** 62), lambda: "a" * (2 ** 40), lambda: (0,) * (2 ** 61)):
    try:
        print(len(f()))
    except (MemoryError, OverflowError):
        print("MemoryError")
print("a" * -5, [1] * -1, "a" * 0)
