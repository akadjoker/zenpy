total = 0
def f():
    total += 5
try:
    f()
except UnboundLocalError:
    pass
print(total)
