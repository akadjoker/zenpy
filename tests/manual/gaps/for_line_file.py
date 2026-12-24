open("t.txt", "w").write("a\nb\n")
with open("t.txt") as f:
    for line in f:
        print(line.strip())
