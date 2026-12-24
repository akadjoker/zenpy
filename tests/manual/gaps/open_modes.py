with open("t2.txt", "w") as f:
    print("x", file=f)
    f.writelines(["y\n"])
with open("t2.txt", encoding="utf-8") as f:
    print(repr(f.read()))
