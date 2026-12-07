chk = 0

def mix(v):
    global chk
    chk = (chk * 31 + v) % 1000003

def H(x):
    if x is None:
        return 7
    if x is True or x is False:
        return 1 if x else 0
    if isinstance(x, int):
        return x % 1000003
    if isinstance(x, float):
        return int(x * 1000) % 1000003
    if isinstance(x, str):
        t = 0
        for i in range(len(x)):
            t = (t * 33 + ord(x[i]) + i) % 1000003
        return t
    if isinstance(x, (list, tuple)):
        t = 11
        for e in x:
            t = (t * 31 + H(e)) % 1000003
        return t
    if isinstance(x, dict):
        t = 13
        for k in sorted(x.keys()):
            t = (t * 31 + H(k) * 7 + H(x[k])) % 1000003
        return t
    return 3

def P(tag, v):
    h = H(v)
    mix(h)
    print(tag, h)

import math

class AppError(Exception):
    pass

def f1():
    v2 = [-x for x in range(5)]
    return [abs(x - 5) for x in range(3)]

def rec3(n):
    return 1 if n <= 1 else (n % 5 + rec3(n - 1) + rec3(n - 2)) % 100003

P('rec', rec3(2))
v4 = ((set([23]) - ({4, 1, 10, 2} & {5, 18, 19, 6, 19})) - (({10, 13, 19} - {16, 8, 17}) - ({9, 19} | {4, 12, 8, 14, 10})))
v5 = str(4)
v6 = f"{(math.sqrt(abs(2.25) % 10000.0)):.2f}"
v7 = ('k-v'.join([f"{(84):>6}", 'yy'[::-1]])).lower()
v8 = ((float(-14) + ((0.1 % 100.0) * (0.5 % 100.0))) + float((13 % 100003)))
v9 = (v7[::-1]).lower().lower()
try:
    P('idx', ([21])[-9])
except IndexError as e10:
    print('caught', type(e10).__name__)
    c11 = 0
    while c11 < 3:
        c11 += 1
        v12 = (c11 + 64)
        v13 = v9
        v14 = ((len(v4) / 10) % 1000.0)
except Exception as e15:
    print('other')
for i16, w17 in sorted({'key': 38}.items()):
    try:
        P('att', None.name)
    except AttributeError as e18:
        print('caught', type(e18).__name__)
    except Exception as e19:
        print('other')
    else:
        print('noerr')
    finally:
        print('fin')
    v20 = set([x * 2 for x in list(reversed([35, 3])) if x != 3])
    v21 = {'key': 16, 'a': 21, 'dd': 11}
    v4 = ((({7, 6, 18} | {11, 18, 7}) | (v4 - {10})) & ({x % 5 for x in [39, 11, 7, 19, 48, 17]} | v4))
try:
    P('int', int('4.5'))
except ValueError as e22:
    print('caught', type(e22).__name__)
    v23 = dict(dict({'key': 35}))
except Exception as e24:
    print('other')
P('L53h', v8)
for i25 in range(0):
    if ((-12 in [-9, 43, -5, 44, 13]) or (i25 in v4)):
        v26 = {'c': 14, 'z1': 26}
        if (i25 in {x % 5 for x in [4, -9, 12, 1, 56]}):
            break
v27 = (int((v8 / (abs(v8) + 1.0)) % 1000.0) + abs(23))
v28 = dict({'z1': 16, 'key': 45, 'b': 49, 'dd': 22})
v28.pop('a', v27)
print('L62', v7)
P('L62h', v7)
P('L64h', v28)
print('L65', v28)
P('L65h', v28)
v27 = (len(([35, 27, 56] * 0)) - len(list(map(len, 'gamma'.split()))))
v29 = {9, 9, 0, 5}
v30 = (repr(v6) * 3)
try:
    P('idx', ([-x for x in range(4)])[5])
except IndexError as e31:
    print('caught', type().__name__)
except Exception as e32:
    print('other')
P('L76h', v9)
v33 = len(list(reversed(list(v28.values()))))
print('L78', v9)
P('L78h', v9)
v34 = True
v35 = (((v33 % 100003) / 5) % 1000.0)
try:
    P('att', None.append)
except AttributeError as e36:
    print('caught', type(e36).__name__)
    v37 = v5
else:
    print('noerr')
v38 = sorted(list(map(len, (str(v27)).split())), key=lambda x: (x % 3, -x))
P('L90h', v28)
v34 = True
v28['a'] = f"{(v27):>6}".find('Hello')
print('L93', v5)
P('L93h', v5)
try:
    z39 = v28.get('a', v27) % 3 - 1
    P('div', 10 // z39)
except ZeroDivisionError as e40:
    print('caught', type(e40).__name__)
v35 -= (abs(0.5) - float(v27))
v35 = v35 % 100000.0
if v38:
    v38.pop(-1)
v41 = {'a': 28, 'c': 50, 'b': 25}
for i42 in [x // 2 for x in range(6)]:
    v38.extend(sorted([5, 31]))
    v38 = v38[-30:]
    v27 ^= 'Hello'[::-1].find('Hello')
    c43 = 0
    while c43 < 6:
        c43 += 1
        v44 = ('Hello'.strip()).title()[::-1]
        v38.insert(100, (i42 >> (abs(i42) & 7)))
        v38 = v38[-30:]
P('L115h', v28)
v27 %= 7
P('L117h', v9)
c45 = 0
while c45 < 4:
    c45 += 1
    v29.add(len(v5.lower()) % 30)
print('L122', v30)
P('L122h', v30)
v27 &= (sum([20, 6, 16]) if (True or v34) else c45)
v41.setdefault('c', 0)
v41['c'] += (v27 % 7) ** 0
P('end_v4', sorted(v4))
P('end_v5', v5)
P('end_v6', v6)
P('end_v7', v7)
P('end_v8', v8)
P('end_v9', v9)
P('end_v27', v27)
P('end_v28', v28)
P('end_v29', sorted(v29))
P('end_v30', v30)
P('end_v33', v33)
P('end_v34', v34)
P('end_v35', v35)
P('end_v38', v38)
P('end_v41', v41)
P('end_c45', c45)
print('CHK', chk)
