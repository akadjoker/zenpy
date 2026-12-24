for v in ("1.5", "", "0x1f", "1__0", " 12\n", "+3"):
    try:
        print(int(v))
    except ValueError:
        print("ValueError")
