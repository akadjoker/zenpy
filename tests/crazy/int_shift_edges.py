for s in (0, 1, 62, 63, 64, 65, 100, 1000):
    try:
        print(s, 1 >> s, -1 >> s, 5 >> s)
    except (ValueError, OverflowError) as e:
        print(s, type(e).__name__)
for s in (-1, -64):
    try:
        print(1 << s)
    except ValueError:
        print("neg shift", s)
    try:
        print(1 >> s)
    except ValueError:
        print("neg rshift", s)
