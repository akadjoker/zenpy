# str.center splits an odd padding as CPython does: the extra fill goes left when the width is odd.
# (The format spec '^' always puts it on the right.)
got = []
for w in range(5, 10):
    got.append([s.center(w, "*") for s in ["a", "ab", "abc", ""]])
assert got[0] == ["**a**", "**ab*", "*abc*", "*****"], got[0]
assert got[1] == ["**a***", "**ab**", "*abc**", "******"], got[1]
assert got[2] == ["***a***", "***ab**", "**abc**", "*******"], got[2]
assert got[3] == ["***a****", "***ab***", "**abc***", "********"], got[3]
assert got[4] == ["****a****", "****ab***", "***abc***", "*********"], got[4]
assert "alpha|beta".center(13) == "  alpha|beta " and "abc".center(2) == "abc"
assert f"{'ab':^7}|{'ab':*^6}|{'a':^4}" == "  ab   |**ab**| a  "
assert "-5".zfill(5) == "-0005" and "ab".ljust(5, "-") == "ab---" and "ab".rjust(4, ".") == "..ab"
print("ok")
