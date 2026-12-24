x: int = 1
y: "list" = [x]
def f(a: int, *b: str, **c: int) -> "C": return a
print(f(x), y)
