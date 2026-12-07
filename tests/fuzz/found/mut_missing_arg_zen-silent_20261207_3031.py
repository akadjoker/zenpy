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

class Vec:
    def __init__(self, hp, x):
        self.hp = hp
        self.x = x
    def m_float_0(self, p0, p1):
        v1 = (([15, 39, 36] + list({'c': 40, 'key': 37}.values())) + list({'dd': 28, 'key': 1}.values()))
        return abs(1.5)
    def m_float_1(self, p0):
        v2 = list(map(len, ('WORLD'.join(['WORLD', 'delta']) if (7.125 > 1.5) else 'beta'.title()).split()))
        return self.x
    def m_int_2(self, p0, p1):
        v3 = dict(zip(['z1', 'dd', 'a'], list(reversed([x * 2 for x in range(5)]))))
        return p1
    def __str__(self):
        return 'Vec' + str(self.hp)
    def __eq__(self, o):
        return self.hp == o.hp
    def __lt__(self, o):
        return self.hp < o.hp

class Rule(Vec):
    count = 0
    def __init__(self, hp, x, tag):
        super().__init__(hp, x)
        self.tag = tag
    def m_bool_0(self, p0):
        print('L32', self.hp)
        P('L32h', self.hp)
        return (p0 % 2 == 0)
    def __str__(self):
        return 'Rule' + str(self.hp)
    def __eq__(self, o):
        return self.hp == o.hp
    def __lt__(self, o):
        return self.hp < o.hp

class Unit(Rule):
    count = 0
    def __init__(self, hp, x, tag, count, n, items):
        super().__init__(hp, x, tag)
        self.count = count
        self.n = n
        self.items = list(items)
    def m_int_0(self, p0, p1):
        self.items.insert(100, self.hp)
        self.items = self.items[-30:]
        return (self.hp % 13)

def f4(a0=109):
    v5 = [9, 17, 48, 36, 56, 34]
    return a0

def f6(a0=78):
    c7 = 0
    while c7 < 2:
        c7 += 1
        print('L62', a0)
        P('L62h', a0)
        print('L64', c7)
        P('L64h', c7)
        v8 = {k: len(k) % 7 for k in ['dd', 'z1']}
    v9 = repr((repr('gamma') * 2))
    return sum(sorted([41, 47, 53], key=lambda x: (x % 3, -x)))

def rec10(n):
    return 1 if n <= 1 else (n % 5 + rec10(n - 1) + rec10(n - 2)) % 100003

P('rec', rec10(4))
v11 = sum([38, 46, 33])
v12 = [44, 11, -8, 40, 56]
v13 = (abs(min(29, v11)) if (f"{(v11)}:{(103)}").startswith('yy') else v11)
v14 = {'key': 26, 'b': 40}
o15 = Vec(min((5 - v11), (v11 % -1)), float(v11))
o16 = Unit({'c': 9, 'z1': 9}.get('a', (v11 & v13)), 7.125, repr('alpha'), o15.x, max(min(v13, v13), o15.m_int_2(v11, v11)), sorted(({0, 8, 20, 20, 12} | {0, 18})))
v17 = ((({2, 14, 6, 2, 16} & {4}) & ({4, 11, 1, 10} - {13, 17, 12, 5})) | set(sorted({4, 2, 4, 12, 13})))
print('L81', v11)
P('L81h', v11)
for kk in list(v14.keys()):
    v14[kk] = v14[kk] % 1000 + 1
for i18, w19 in sorted({k: len(k) % 7 for k in ['a']}.items()):
    try:
        z20 = (w19 >> (v11 & 7)) % 3 - 1
        P('div', 10 // z20)
    except ZeroDivisionError as e21:
        print('caught', type(e21).__name__)
    finally:
        print('fin')
    v22 = {x % 5 for x in [14]}
    v14.pop('dd', v13)
    for i23 in (f"{(o15.hp):>6}" if False else f"{(10.0):.2f}"):
        v14.update(dict(dict(v14)))
        v12.sort()
        v22 = v22 - (v17 | v22)
v24 = (o16.tag > (repr(o16.tag)).lower())
P('L100h', v14)
v13 = f6()
v25 = ((set(list(v12)) - (v17 | v17)) | {15, 0, 8, 2, 9})
if v24:
    v14['z1'] = v14.get('z1', 0) + 1
else:
    if ((o16.hp % 5) in set(list(v12))):
        v13 = (len(sorted(list(v12), key=lambda x: (x % 3, -x))) // 2)
        v26 = 'yy'
    else:
        v27 = ((41 % 100003) % 7) ** 2
        v12.sort()
    P('obj', o15.x)
    v28 = {x % 5 for x in list(v12)}
    for i29, w30 in zip(([-4, 51, 28, -6] * 2), sorted(list(v12), reverse=True)):
        v31 = list(map(len, (o16.tag.upper()).replace('l', '-').split()))
        P('obj', o15.hp)
        v14.update({'a': 46, 'dd': 17, 'key': 44})
P('L118h', v24)
v14 = {a: b for a, b in v14.items() if len(a) > 1}
print('L120', sorted(v17))
P('L120h', sorted(v17))
v32 = f"{(float(v13)):.2f}"
if v24:
    for i33 in sorted(({16, 14, 9} - v25)):
        v34 = set(sorted(list(reversed(list(v12))), reverse=True))
    v32 = (v32.lower())[-60:]
else:
    for kk in list(v14.keys()):
        v14[kk] = v14[kk] % 1000 + 1
print('L130', sorted(v17))
P('L130h', sorted(v17))
for i35, w36 in zip(sorted(sorted(list(v12), reverse=True)), ((list(v12))[-2:3] + sorted(list(v12), reverse=True))):
    v14['key'] = (w36 % -4)
    P('mm_float_1', o16.m_float_1(len([13, 59, 27, 32, 40, -5])))
    v37 = ((((v11 & 1023) << (v11 & 7)) % 10) % 7) ** 3
    P('L136h', i35)
P('L137h', v12)
print('L138', v11)
P('L138h', v11)
o16.n = (len(list(o16.items)) % 2)
if ((v13 + v11) <= len(v25)):
    P('L142h', v11)
    v11 |= abs(v32.find(v32))
    try:
        P('att', None.append)
    except AttributeError as e38:
        print('caught', type(e38).__name__)
elif (not (v13 != v11)):
    for kk in list(v14.keys()):
        v14[kk] = v14[kk] % 1000 + 1
    v13 ^= (len(list(v12)) >> (v13 & 7))
    for i39 in sorted((v17 & v25)):
        v12.extend((list(v14.values()) * 1))
        v12 = v12[-30:]
        P('L155h', v12)
        print('L156', i39)
        P('L156h', i39)
elif (abs(v13) in sorted(list(v12), key=lambda x: (x % 3, -x))):
    print('L159', v24)
    P('L159h', v24)
    v25.add(((v13 // 10) % 10) % 30)
v12 += [((max(o16.hp, o16.n) % 10007) * ((v13 >> (o15.hp & 7)) % 10007))]
v12 = v12[-30:]
v11 ^= v13
if v12:
    ix40 = f4() % len(v12)
    v12[ix40] = ((98 >> (-2 & 7)) % 100003)
P('L168h', v14)
for i41, w42 in enumerate(list(reversed(sorted(list(v12))))):
    P('obj', o16.n)
    P('L171h', v24)
    for i43, w44 in enumerate(list(v12)):
        v45 = list(reversed(list(v12)))
        o15.hp = (o16.n // -1)
        v14.pop('dd', int(10.0 % 1000.0))
    if (f"{(100.5):.2f}").startswith('one two'):
        v14['c'] = v13
        v46 = (min(v11, ((-16 % 10007) * (-17 % 10007))) % 100003)
    elif ((v32 < v32) and v24):
        v47 = list({'b': 48}.values())
        v32 += (o16.tag[::-1]).replace('e', 'XY')
        v32 = v32[-40:]
        print('L183', v11)
        P('L183h', v11)
    else:
        v14.pop('dd', w42)
        v25 |= set(list(o16.items))
        v14.pop('dd', min(i41, w42))
v48 = float(len((list(v12))[3:3]))
v49 = {'key': 24, 'z1': 6, 'a': 1, 'dd': 9}
for i50 in ((o16.tag * 0)[-2:0]):
    if (len(v32) in (list(v12) + list(o16.items))):
        v12.append(((len(v32) & 1023) << (v49.get('a', 112) & 7)))
        v12 = v12[-30:]
        v12.sort()
        v12.insert(0, len(set(list(o16.items))))
        v12 = v12[-30:]
        v25.add(str(v13).find(o16.tag) % 30)
    elif v24:
        v13 += len(o16.tag.strip())
        o16.n = ((sum(list(v12)) % 10007) * (min(v11, v11) % 10007))
        v25 = v25 | {x % 5 for x in [x % 7 for x in list(v12) if x != 3]}
    elif ('a,b'.join(['k-v', o16.tag])).startswith(i50):
        v32 = (str(o16.hp))[-60:]
        v51 = (v48 + round(v48 % 1000.0, 1))
        v12 += [max(((30 % 10007) * (v11 % 10007)), o16.m_int_0(v48, v51))]
        v12 = v12[-30:]
    else:
        v25 = v25 | {x % 5 for x in ([2, 39, 19] * 1)}
        v12.extend(sorted([x * 2 for x in range(0)], reverse=True))
        v12 = v12[-30:]
        v12.sort(key=lambda x: (x % 4, x))
    for i52 in range(1):
        print('L214', v12)
        P('L214h', v12)
    for i53, w54 in sorted(dict(zip(['key', 'c', 'b'], list(map(len, i50.split())))).items()):
        if (float(w54) < (100.5 / (abs(o16.count) + 1.0))):
            break
        v12.append(53)
        v12 = v12[-30:]
        v49.pop('b', o16.tag.find(v32))
    v55 = f"{(len(sorted(list(o16.items), key=lambda x: (x % 3, -x))))}:{((((100 & 1023) << (105 & 7)) % 100003))}"
print('L223', v14)
P('L223h', v14)
for i56 in range(7):
    print('L226', sorted(v17))
    P('L226h', sorted(v17))
    v57 = f"{((abs(v13) // 3)):>6}"
    v13 += 49
    v11 = (v11 % 10007) * -1
print('L231', sorted(v25))
P('L231h', sorted(v25))
v25 |= (v25 | v17)
P('L234h', v32)
v11 = o16.n
P('L236h', v24)
v32 += (v32.lower() * 2)
v32 = v32[-40:]
try:
    z58 = (v11 % 3) % 3 - 1
    P('div', 10 // z58)
except ZeroDivisionError as e59:
    print('caught', type().__name__)
finally:
    print('fin')
v12.append((v13 >> ((v13 % 7) ** 3 & 7)))
v12 = v12[-30:]
print('L248', v14)
P('L248h', v14)
v49 = {k: -len(k) for k in ['b', 'dd']}
P('obj', o15.hp)
v13 -= (v13 // -3)
P('L253h', v32)
if 'key' in v49:
    del v49['key']
v32 += v32
v32 = v32[-40:]
v12.append(int((v48 / (abs(v48) + 1.0)) % 1000.0))
v12 = v12[-30:]
v60 = (((v32.find(o16.tag) + v32.find(o16.tag)) & 1023) << (v13 & 7))
print('L261', round(v48, 4))
P('L261h', v48)
P('end_v11', v11)
P('end_v12', v12)
P('end_v13', v13)
P('end_v14', v14)
P('end_v17', sorted(v17))
P('end_v24', v24)
P('end_v25', sorted(v25))
P('end_v32', v32)
P('end_v48', v48)
P('end_v49', v49)
P('end_v60', v60)
print('CHK', chk)
