fs = []
for i in range(3):
    fs.append(lambda: i)
print([f() for f in fs])
gs = [lambda: j for j in range(3)]
print([g() for g in gs])
def mk():
    out = []
    for k in range(3):
        def h(): return k
        out.append(h)
    return out
print([h() for h in mk()])
