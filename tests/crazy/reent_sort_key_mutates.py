# expect: out|ValueError|RuntimeError
xs = [5, 3, 1, 4, 2]
def k(x):
    xs.append(x)
    return x
try:
    xs.sort(key=k)
    print(len(xs) >= 5)
except ValueError:
    print("ValueError")
