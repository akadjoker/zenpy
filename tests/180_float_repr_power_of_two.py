# repr of a float is the shortest text that reads back, also just above a power of two, where the nearest 16 digits
# do not and the next ones up do (zenpy printed 17).
import json

assert repr(2.0 ** -44) == "5.684341886080802e-14"
assert str(2.0 ** -24) == "5.960464477539063e-08"
assert repr(-(2.0 ** -44)) == "-5.684341886080802e-14"
assert f"{2.0 ** -44}" == "5.684341886080802e-14"
assert json.dumps([2.0 ** -44]) == "[5.684341886080802e-14]"
assert repr(2.0 ** -1017) == "7.120236347223045e-307"
for e in range(-1074, 1024):
    x = 2.0 ** e
    assert float(repr(x)) == x and float(repr(-x)) == -x
assert repr(0.1) == "0.1" and repr(1e22) == "1e+22" and repr(2.0 ** 90) == "1.2379400392853803e+27"
print("ok")
