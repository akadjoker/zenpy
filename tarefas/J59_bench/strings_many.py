# J59: many short-lived strings (concat, format, split, join, dict keys that become interned) and a table that stays
def run(rounds):
    words = {}
    total = 0
    for r in range(rounds):
        line = ""
        for i in range(40):
            line = line + "k" + str((i * 7 + r) % 997) + " "
        for w in line.split(" "):
            key = w.upper()
            words[key] = words.get(key, 0) + 1
            total += len(key + "-" + w)
        for i in range(20):
            name = f"tmp{r}_{i}"
            d = {}
            d[name] = i
            total += d[name] + len(name)
    return total, len(words)
print(run(12000))
