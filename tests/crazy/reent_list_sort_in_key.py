# expect: out|ValueError|RuntimeError
xs = [3, 1, 2]
def k(x):
    xs.sort()
    return x
try:
    xs.sort(key=k)
    print(xs)
except ValueError:
    print("ValueError")
