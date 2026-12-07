for s, b in [("z", 36), ("10", 1), ("10", 37), ("10", -1), ("0x10", 16), ("0b", 2), ("", 10), (" 5 ", 10)]:
    try:
        print(int(s, b))
    except ValueError:
        print("ValueError")
