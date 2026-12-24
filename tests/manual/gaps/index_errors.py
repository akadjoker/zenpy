xs = [1]
for i in (1, -2, 5):
    try:
        print(xs[i])
    except IndexError:
        print("IndexError")
try:
    print("ab"[5])
except IndexError:
    print("IndexError")
