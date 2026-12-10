# "%" formatting: plain %d writes the digits directly, and the result is a fresh string (not interned) that is
# still equal to, and finds, the same text built any other way
def check(got, want):
    if got != want:
        raise Exception("got " + repr(got) + ", want " + repr(want))

check("%d" % 0, "0")
check("%d|%i|%u" % (-7, 42, -3), "-7|42|-3")
check("%d" % 9223372036854775807, "9223372036854775807")
check("%d" % -9223372036854775807, "-9223372036854775807")
check("%d %d" % (True, False), "1 0")
check("%d" % 3.9, "3")
check("%d" % -3.9, "-3")
check("[%d]" % 5, "[5]")
check("%5d|%-5d|%05d|%+d|%.3d" % (7, 7, 7, 7, 7), "    7|7    |00007|+7|007")
check("%x %o %X" % (255, 8, 255), "ff 10 FF")
check("%s-%d-%s" % ("a", 1, "b"), "a-1-b")
check("%d%%" % 50, "50%")

args = []
for i in range(17):
    args.append(i)
fmt = "%d," * 17
check(fmt % tuple(args), "0,1,2,3,4,5,6,7,8,9,10,11,12,13,14,15,16,")

d = {}
for i in range(5):
    d["k%d" % i] = i
check(d["k3"], 3)
check("k4" in d, True)
check(("k%d" % 2) == "k" + "2", True)
check({"x%s" % "y"} == {"xy"}, True)


class P:
    def __init__(self):
        self.f1 = 10


p = P()
check(getattr(p, "f%d" % 1), 10)
setattr(p, "g%d" % 2, 6)
check(p.g2, 6)
check(hasattr(p, "f%d" % 1), True)
check(len("a b c".split()), 3)
check("a b c".split()[1] == "b", True)
check({"a b".split()[0]: 1}["a"], 1)
print("ok")
