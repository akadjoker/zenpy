for call in (lambda: "abc".split(""), lambda: "abc".rsplit(""), lambda: "abc".split("", 1), lambda: "".split("")):
    try:
        call()
        print("no error")
    except ValueError as e:
        print("ValueError", e)
print("a,b".split(","), "a b  c".split(), "abc".split("b"), "".split(","), "".split())
