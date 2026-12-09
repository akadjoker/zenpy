# str.join takes any iterable of strings, not only a list
def check(got, want):
    if got != want:
        raise Exception("got " + repr(got) + ", want " + repr(want))

check("-".join("abc"), "a-b-c")
check("".join("ãé"), "ãé")
check(",".join({"k": 1, "j": 2}), "k,j")
check("+".join(sorted({"b", "a"})), "a+b")
check("/".join(str(i) for i in range(3)), "0/1/2")
def gen():
    yield "x"
    yield "y"
check(".".join(gen()), "x.y")
check("|".join([]), "")
check("|".join(""), "")
check(" ".join(["só"]), "só")
print("ok")
