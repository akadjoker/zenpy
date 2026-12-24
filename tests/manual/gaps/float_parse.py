for v in ("1e3", "nan", " -Infinity ", "1_0.5", "abc", ""):
    try:
        print(float(v))
    except ValueError:
        print("ValueError")
