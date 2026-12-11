# Bug 170: print(*xs) did not compile ("'*' unpacking works in a call ... not inside a list"). Each item of a starred
# argument is one value of the print, separators included; the same output as python3 (run both and diff).
xs = [1, 2, 3]
print(*xs)
print(0, *xs)
print(*xs, 9)
print(*[], sep="-")
print("a", *[], "b", sep="-")
print(*xs, sep=", ", end="!\n")
print(*"hey")
def sq(n):
    for i in range(n):
        yield i * i
print(*sq(4))
print(*{"k": 1, "j": 2})
def f():
    ys = ["p", "q"]
    for i in range(2):
        print(i, *ys, i)
f()
print(*xs, *xs)
print()
