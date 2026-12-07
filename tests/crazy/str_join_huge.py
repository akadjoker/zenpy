# stress-every: 20000
xs = ["ab"] * 200000
s = ",".join(xs)
print(len(s), s[:5])
print(len("".join(str(i) for i in range(100000))))
