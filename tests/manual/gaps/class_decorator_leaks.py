def reg(x):
    print("reg", x.__name__)
    return x
@reg
class C:
    pass
def f():
    return 1
print(f())
