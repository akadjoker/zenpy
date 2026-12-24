def f():
    f.count += 1
f.count = 0
f()
print(f.count)
