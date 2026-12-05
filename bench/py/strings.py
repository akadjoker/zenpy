# strings and concatenation
def run():
    check = 0
    for round in range(16):
        parts = []
        for i in range(50000):
            parts.append("item" + str(i % 1000) + ";")
        s = "".join(parts)
        words = s.split(";")
        count = {}
        for w in words:
            count[w] = count.get(w, 0) + 1
        acc = ""
        for i in range(20000):
            acc += "x"
        up = s.upper()
        n = up.count("ITEM7")
        t = []
        for i in range(30000):
            t.append(f"{i}:{i * i % 97}")
        j = ",".join(t)
        r = j.replace(":", "=")
        hits = 0
        for i in range(0, len(r) - 3, 11):
            if r[i:i + 2] == "=1":
                hits += 1
        check = (check * 7 + len(s) + len(count) + len(acc) + n + len(j) + hits + s.find("item999;")) % 1000000007
    print(check)

run()
