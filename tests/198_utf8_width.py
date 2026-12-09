# Widths count characters (as f-strings already did); %c of a code point is that character; title() keeps
# an accented word whole. Also: a string returned from a call and then grown with s = s + x (the debug
# alias scan used to see the callee's dead registers and abort the ASAN / stress builds).
s = "ação"
assert "[%6s]" % s == "[  ação]" and "[%-6s]" % s == "[ação  ]" and "[%.2s]" % s == "[aç]"
assert "[%6.2s|%-5.1s]" % (s, "é!") == "[    aç|é    ]" and "[%10s]" % "abc" == "[       abc]"
assert "[" + s.rjust(6) + "]" == "[  ação]" and s.ljust(6, "*") == "ação**"
assert s.center(8) == "  ação  " and s.center(7) == "  ação " and "é".zfill(3) == "00é"
assert "[%6s]" % s == "[{:>6}]".format(s) == f"[{s:>6}]"
assert "%c" % 233 == chr(233) and "%c" % 8364 == "€" and "[%3c]" % 65 == "[  A]" and "[%-3c]" % "é" == "[é  ]"
assert "ação".title() == "Ação" and "café bom-dia x2y".title() == "Café Bom-Dia X2Y"
def err(v):
    try:
        return "%c" % v
    except Exception as e:
        return type(e).__name__
assert err(-1) == "OverflowError" and err(0x110000) == "OverflowError" and err("ab") == "TypeError" and err(1.5) == "TypeError"

def show(neg):
    a = 1; b = 2; c = 3; d = 4; e = 5; f = 6
    return "[" + ("^" if neg else "") + "c-d" + "]"
def gen():
    text = show(False)
    text = text + "$"
    return text
def caller():
    x = gen()
    y = [1, [2, [3, [4, [5, [6, [7, [8, [9, [10, [11, [12, [13, [14, [15, [16, [17, [18, [19, [20]]]]]]]]]]]]]]]]]]]]
    return x
assert caller() == "[c-d]$"
print("ok")
