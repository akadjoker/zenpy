log = []
count = 0
def f():
    log.append(1)
    for count in range(3): pass
f()
print(log, count)
