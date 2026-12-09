# A bool with a format spec is its int (format(True, ">5") is "    1"); %d/%x/%f of a non-number is a TypeError.
assert format(True, ">5") == "    1" and "{:>3}".format(False) == "  0" and f"{True:5}" == "    1"
assert f"{True:x}" == "1" and f"{False:.2f}" == "0.00" and f"{True}" == "True" and "{}".format(False) == "False"
def err(f, v):
    try:
        return f % v
    except TypeError as e:
        return str(e)
assert err("%d", "12") == "%d format: a real number is required, not str"
assert err("%x", 1.5) == "%x format: an integer is required, not float"
assert err("%f", "x") == "must be real number, not str"
assert err("%d", None) == "%d format: a real number is required, not NoneType"
assert "%d %f %x %.1f %d" % (True, False, True, 2, 3.9) == "1 0.000000 1 2.0 3"
print("ok")
