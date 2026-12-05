def check(n, text):
    assert str(n) == text, str(n) + " != " + text
    assert f"{n}" == text
    assert str([n]) == "[" + text + "]"
    assert repr(n) == text
    assert ",".join([str(n), str(n)]) == text + "," + text


check(0, "0")
check(7, "7")
check(-1, "-1")
check(10, "10")
check(-10, "-10")
check(100000, "100000")
check(2147483647, "2147483647")
check(-2147483648, "-2147483648")
check(4294967296, "4294967296")
check(9223372036854775807, "9223372036854775807")
check(-9223372036854775807, "-9223372036854775807")
check(-9223372036854775807 - 1, "-9223372036854775808")

p = 1
for i in range(18):
    p *= 10
    assert str(p) == "1" + "0" * (i + 1)
    assert str(p - 1) == "9" * (i + 1)
    assert str(-p) == "-1" + "0" * (i + 1)

assert str(True) == "True" and str(1.5) == "1.5" and str(None) == "None"
assert str({1: -2}) == "{1: -2}"
assert str(7) is not None
print("ok")
