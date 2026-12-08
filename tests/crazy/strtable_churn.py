# Interned strings dying and coming back across collections: the string table drops dead strings during the sweep
# (backward-shift deletion), so lookups after many removals in the same clusters must still find every live string.


def churn():
    # enough short-lived strings to run several collections (Zen's threshold is a few MB)
    junk = [str(i) + "x" for i in range(20000)]
    return len(junk)


keep = {}
for rnd in range(30):
    tmp = {}
    for i in range(2000):
        tmp["k" + str(i * 7 + rnd)] = i
    for i in range(0, 2000, 97):
        keep["k" + str(i * 7 + rnd)] = rnd
    tmp = None
    churn()
total = 0
for rnd in range(30):
    for i in range(0, 2000, 97):
        total += keep.get("k" + str(i * 7 + rnd), -1000)
print(len(keep), total)
names = ["n%d" % i for i in range(5000)]
d = {}
for n in names:
    d[n] = len(n)
names = None
churn()
print(sum(d["n%d" % i] for i in range(5000)), d.get("n5000", "missing"))
