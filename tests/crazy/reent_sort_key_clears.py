# expect: out|ValueError|RuntimeError
xs = list(range(50))
def k(x):
    xs.clear()
    return -x
try:
    xs.sort(key=k)
except ValueError:
    print("ValueError")
print(len(xs) in (0, 50))
