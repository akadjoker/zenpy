# J62 C: the str methods an ordinary script uses: startswith with a tuple, start and end; removeprefix, casefold, translate,
# expandtabs, is...(), methods taken from the type.
s = "hello world"
print(s.startswith(("hey", "hell")), s.startswith("world", 6), s.startswith("lo", 3, 5), s.startswith("lo", 3, 4))
print("rug_red".startswith(("marks", "rug")), "rug_red".endswith(("blue", "red")), "rug_red".endswith(("rug", "x"), 0, 3),
      "rug_red".startswith(("red", "x"), 4), "rug_red".endswith(("red", "x"), 0, 5))
print(s.endswith(("ld", "x")), s.endswith("hello", 0, 5), s.endswith("o", None, -3), s.startswith(()))
print("".startswith(""), "abc".startswith("", 3), "abc".startswith("", 4), "abc".endswith("", 4), "a".endswith("", 0, 9))
print(s.find("o"), s.find("o", 5), s.find("o", 5, 7), s.find("o", -4), s.find("", 11), s.find("", 12), s.find("l", 0, -9))
print(s.rfind("o"), s.rfind("o", 0, 7), s.rfind("", 0, 4), s.rfind("zz"), s.rfind("hello world!"))
print(s.index("w"), s.rindex("l"), s.index("l", 4), s.rindex("l", 0, 9))
print(s.count("o"), s.count("l", 3), s.count("l", 3, 9), s.count(""), "".count(""), s.count("", 20), "aaaa".count("aa"))

print("test_name".removeprefix("test_"), "a.py".removesuffix(".py"), "abc".removeprefix("x"), "abc".removesuffix(""))
print("MiXeD".casefold(), "a\tbc\td".expandtabs(4), repr("\tx".expandtabs()), "a\n\tb".expandtabs(2), "a\tb".expandtabs(tabsize=3))
print("abc".isidentifier(), "1abc".isidentifier(), "_a1".isidentifier(), "".isidentifier(), "a b".isidentifier())
print("Hello World".istitle(), "Hello world".istitle(), "".istitle(), "A1b".istitle(), "123".isnumeric(), "12a".isdecimal())
print("abc".isascii(), "\u00e9".isascii(), "".isascii(), "a b".isprintable(), "a\n".isprintable(), "".isprintable())

table = str.maketrans("abc", "xyz", "-")
print("a-b-c-d".translate(table), "\u00e9a".translate(str.maketrans({"\u00e9": "e", "a": None})))
print("abc".translate({97: "AA", 98: 66}), "abc".translate(str.maketrans({"a": "1", 98: "2"})))
print("{a}-{b:>3}".format_map({"a": 1, "b": 2}))

print(str.lower("ABC"), str.join("-", ["a", "b"]), str.startswith("abc", "ab"), str.removeprefix("abc", "a"))

print(list.index([3, 4, 5], 4), int.bit_length(255), str.replace("aXbX", "X", "-", 1))
print(len("h\u00e9".encode("utf-8")), len("abc".encode()))


def message(f):
    try:
        f()
    except Exception as e:
        return type(e).__name__ + ": " + str(e)
    return "no error"


print(message(lambda: s.index("zz")))
print(message(lambda: s.startswith(5)))
print(message(lambda: s.endswith(("a", 5))))
print(message(lambda: s.nothing()))
print(message(lambda: s.find(5)))
print(message(lambda: str.lower(5)))
print(message(lambda: str.maketrans("ab", "c")))
