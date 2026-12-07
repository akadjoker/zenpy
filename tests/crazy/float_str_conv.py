for s in ["1.5abc", "1.5", " 2.5 ", "nan", "-nan", "inf", "-Infinity", "1e500", "-1e500", "0x1p3", "1.5\x00z", "", "  ", "1e", ".5", "5.", "+.5e-3"]:
    try:
        print(repr(s), float(s))
    except ValueError:
        print(repr(s), "ValueError")
