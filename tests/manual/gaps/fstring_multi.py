x = 5
print(f"{x if x > 1 else 0} {[i for i in range(x)]} {x!r} {x:>{x}} {(lambda: x)()} {'y' * 2} {x > 1 and 'y'}")
