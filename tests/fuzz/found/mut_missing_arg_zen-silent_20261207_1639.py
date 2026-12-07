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

def f1(a0, a1, a2=-9):
    c2 = 0
    while c2 < 4:
        c2 += 1
        v3 = {'a': 30}
        v4 = {x % 5 for x in list(reversed(list(map(len, ''.split()))))}
        v5 = len((([19, 9, 24, 21, -4] * 1) + sorted(v4)))
        v6 = repr('one two')
    try:
        P('int', int('4.5'))
    except ValueError as e7:
        print('caught', type(e7).__name__)
    else:
        print('noerr')
    finally:
        print('fin')
    try:
        P('idx', ([2, 30, 4])[-9])
    except IndexError as e8:
        print('caught', type(e8).__name__)
        v9 = {k: len(k) % 7 for k in ['dd', 'b']}
    finally:
        print('fin')
    return math.sin(round(-3.75 % 1000.0, 3) % 100.0)

def f10():
    if ('dd' in dict({'b': 16, 'key': 24, 'a': 38, 'z1': 27})):
        v11 = list(reversed(sorted(sorted([20, -8, 37, -1, 6], key=lambda x: (x % 3, -x)))))
    return len(list(range(-3, 20, 2)))

def f12():
    v13 = {'dd': 2, 'a': 2, 'b': -5}
    if ((6 // 2) in list(range(-1, 4, 3))):
        v13.setdefault('dd', 0)
        v13['dd'] += (90 >> (44 & 7))
        v14 = ((sorted([47, -5], key=lambda x: (x % 3, -x)) * 2) * 1)
        v15 = (set(list(v14)) | {9})
    else:
        v16 = (list(dict(zip(['c', 'a', 'z1'], [36, 1, -8])).values()) * 2)
        v16.extend(sorted(list(v16), key=lambda x: (x % 3, -x)))
        v16 = v16[-30:]
    v13 = dict(zip(['z1', 'b', 'c'], [-x for x in range(7)]))
    return 'delta'

def f17():
    v18 = sorted((({0, 5} - {18, 13}) & {x % 5 for x in [48, 56, 16, 38, 14]}))
    if ((True and False) or (13 in {3, 10, 0, 2})):
        print('L53', v18)
        P('L53h', v18)
        v19 = f10()
        v20 = (97 % 2 == 0)
    else:
        v18.append(min(69, ((97 % 10007) * (70 % 10007))))
        v18 = v18[-30:]
        v18 = (sorted(list(v18)))[-30:]
        v21 = ('yy' * 0)
        v22 = 95
    return ('Hello'.title())[2:-2]

def g23(n):
    for i in range(n):
        if i % 3:
            yield i * 3
    yield -1

P('gen', list(g23(6)))
def mk24(step):
    n = 0
    def inc(k=1):
        nonlocal n
        n += step * k
        return n
    return inc

cl25 = mk24(5)
cl25()
P('clo', [cl25(), cl25(3)])
def rec26(n):
    return 1 if n <= 1 else (n % 5 + rec26(n - 1) + rec26(n - 2)) % 100003

P('rec', rec26(13))
v27 = sorted({10, 1, 11, 5})
v28 = list(reversed(sorted([x % 7 for x in [23, 13, 52] if x % 3 != 1], key=lambda x: (x % 3, -x))))
v29 = (len(list(v28)) + ('delta'.find('beta') | sum([-8, -8, 6, -8])))
v30 = v29
v27.insert(0, (-((v30 & 1023) << (0 & 7))))
v27 = v27[-30:]
print('L93', v29)
P('L93h', v29)
v31 = 'WORLD'
try:
    raise AppError(('ab cd' if False else 'alpha'))
except AppError as e32:
    print('caught', type(e32).__name__)
    P('msg', e32.args[0])
    v33 = {'z1': -2}
else:
    print('noerr')
finally:
    print('fin')
if ((v29 >> (92 & 7)) % 2 == 0):
    if (v30 > (104 + 34)):
        v34 = {'key': 26, 'dd': 36, 'z1': 37, 'b': 16}
        v27.sort(key=lambda x: (x % 4, x))
        v30 = (v30 % 10007) * 3
        v27.extend(sorted((list(v28))[100:100]))
        v27 = v27[-30:]
    else:
        if v28:
            ix35 = v30 % len(v28)
            v28[ix35] = ({'a': 18, 'key': 50}.get('b', 2) % 100003)
        v36 = dict(dict({'c': 25, 'dd': 48, 'z1': 40}))
        v36.setdefault('key', 0)
        v36['key'] += v30
        v29 = v30
    v27 += [((v29 % 5) % 100003)]
    v27 = v27[-30:]
    v28.append(((v29 % 100003) - 18))
    v28 = v28[-30:]
elif ((v29 % 100003) in ({9, 18, 0, 20} | {20})):
    v28.sort()
    v37 = len(v31)
v38 = ({0, 16, 20, 7, 11} | {8, 12, 14, 16})
for i39 in range(9):
    v31 += ('alpha'.join(['WORLD', v31])).lower()
    v31 = v31[-40:]
    v27.extend(list(reversed(sorted([53, 52, 48, 55]))))
    v27 = v27[-30:]
    v28.sort()
    if ((False and False) and v31.startswith('a,b')):
        v40 = ('key' in dict({'b': 35, 'dd': 3, 'z1': 0}))
v41 = {'z1': 44, 'a': 7, 'c': 43, 'b': 44}
v42 = dict(zip(['b', 'a', 'c'], sorted(set(list(v27)))))
P('L139h', v29)
v27.insert(100, sum([x for x in list(v27) if x != 3]))
v27 = v27[-30:]
print('L142', v27)
P('L142h', v27)
for i43 in (list(range(-3, 14, 1)) * 1):
    v41.update(dict({k: len(k) + 5 for k in ['c', 'b', 'key', 'dd']}))
    v27.sort()
    if v28:
        v28.pop(0)
    v30 %= 2
v38.discard(f10() % 30)
print('L151', v42)
P('L151h', v42)
if ((-0.5 / (abs(-3.75) + 1.0)) > (1.5 + -3.75)):
    v42['a'] = v42.get('a', 0) + 1
v38.discard((29 + ((v30 & 1023) << (v29 & 7))) % 30)
c44 = 0
while c44 < 3:
    c44 += 1
    for i45 in sorted(sorted(list(v27)), reverse=True):
        v46 = v30
v29 ^= (((78 % 10007) * (v30 % 10007)) | (v30 >> (c44 & 7)))
if v28:
    ix47 = {'a': 2}.get('b', ((v29 & 1023) << (v30 & 7))) % len(v28)
    v28[ix47] = len((v31 + 'zeta_1'))
v38 = v38 | set([x % 7 for x in range(1)])
print('L166', v27)
P('L166h', v27)
print('L168', c44)
P('L168h', c44)
if (len(v31) in {12, 10, 12, 3}):
    for i48, w49 in sorted({k: abs(len(k) - 5) for k in ['key']}.items()):
        if (min(c44, 73) <= (v30 if True else 110)):
            continue
        print('L174', v41)
        P('L174h', v41)
        v31 += repr('delta'.upper())
        v31 = v31[-40:]
    v42['c'] = f10()
    if ((v30 <= v29) and (v30 in {17, 18, 6, 7})):
        v38 = set(sorted((list(v28))[:-2], reverse=True))
        v50 = len((list(range(0, 20, 2)))[100:-1])
        v50 |= sum(sorted([30]))
    v42['key'] = v42.get('key', 0) + 1
else:
    v51 = min(math.sqrt(abs(math.sqrt(abs(0.5) % 10000.0)) % 10000.0), (2.25 - round(0.5 % 1000.0, 3)))
print('L186', v29)
P('L186h', v29)
v38 |= v38
v52 = (13 % 100003)
if False:
    for i53, w54 in zip(list(v41.values()), (list(v27))[-2:100]):
        if v28:
            v28.pop()
        v55 = (((sum(list(v27)) - sum(list(v28))) & 1023) << (v52 & 7))
        v30 = (len('ab cd'.join([v31, 'a,b'])) % 100003)
        print('L196', sorted(v38))
        P('L196h', sorted(v38))
    if (True and v31.startswith(v31)):
        v52 = (v52 % 10007) * 2
        v56 = ((-(c44 ^ 41)) in list(map(len, (f"{(v30)}:{(v52)}").split())))
        P('L201h', v41)
        v27.sort()
    v27 = v27[-30:]
P('L204h', v28)
P('L205h', v28)
v57 = repr(v31)
c58 = 0
while c58 < 3:
    c58 += 1
    v27.sort(key=lambda x: (x % 4, x))
    v38 |= {4, 1, 3}
    c59 = 0
    while c59 < 4:
        c59 += 1
        P('L215h', c59)
v38 = v38 - (v38 | v38)
P('L217h', v41)
for i60 in (v57.replace('e', 'XY') + f"{(v29)}:{(v52)}"):
    P('L219h', v31)
    for i61, w62 in zip(sorted([60, 19], key=lambda x: (x % 3, -x)), list({'a': 15, 'key': 27, 'dd': 49, 'b': 13}.values())):
        v30 |= ((i61 % 7) ** 1 + 16)
        if (False or ('c' in v42)):
            break
    v41.setdefault('b', 0)
    v41['b'] += len({17, 7})
    for i63 in (str(v52)).title():
        if 'b' in v42:
            del v42['b']
P('L229h', c58)
v64 = ((v57.replace('a', 'XY'))[::-1] + ('Hello'.join([v57, v31]) + f"{(v52)}:{(v30)}"))
if ((-v30) in list(v41.values())):
    v65 = sorted(list(map(len, (v31.strip()).split())), key=lambda x: (x % 3, -x))
    if True:
        v27.sort()
        if v27:
            v27.pop(-1)
    elif True:
        P('L238h', v31)
    elif False:
        v42.setdefault('key', 0)
        v42['key'] += len(list(v28))
    elif ((True and True) or (v29 < c44)):
        v66 = ({x % 5 for x in sorted(v38)} & (set([-6, 34, 1]) & {x % 5 for x in list(v65)}))
    else:
        print('L245', v29)
        P('L245h', v29)
        v38 |= v38
    if ((v52 >> (c58 & 7)) in v38):
        v27.sort(key=lambda x: (x % 4, x))
        v42 = {a: b for a, b in v42.items() if b % 2 == 0}
elif (abs(100.5) < float(c58)):
    P('L252h', v31)
    for i67 in (v57.lower()):
        v41.update({k: len(k) for k in ['a', 'c']})
        v38 = v38 | (v38 - (v38 & {13, 6}))
    v38 = (set(list(map(len, 'WORLD'.split()))) - ((v38 - {18, 16, 19}) | set([16, 12, 32, -9, 29, 41])))
elif (v64.find(v31) < abs(v30)):
    v41.setdefault('b', 0)
    v41['b'] += (v29 % 7) ** 3
    v68 = v31
if v27:
    ix69 = len((v31 if False else 'a,b')) % len(v27)
    v27[ix69] = 80
v41['a'] = (v29 % 7) ** 3
v38.discard(v41.get('z1', (v29 % 7) ** 2) % 30)
c70 = 0
while c70 < 5:
    c70 += 1
    P('L269h', v64)
    v28.extend(sorted(list(v28), reverse=True))
    v28 = v28[-30:]
print('L272', v41)
P('L272h', v41)
v38 = v38 | ((v38 | v38) | (v38 | v38))
v41 = {a: b for a, b in v41.items() if b % 2 == 0}
v28.extend(list(reversed(sorted(list(v27), reverse=True))))
v28 = v28[-30:]
v71 = min(0.1, math.sin(2.25 % 100.0))
v72 = v42
for i73 in list(map(len, 'yy'.split())):
    v42.setdefault('c', 0)
    v42['c'] += abs(i73)
for i74 in range(8):
    for i75, w76 in enumerate((list(v27) * 0)):
        if (float(-11) > float(i74)):
            continue
    v52 = abs(v31.upper().find('one two'))
    c77 = 0
    while c77 < 5:
        c77 += 1
        v27 = (sorted(list(v28)))[-30:]
    v38.discard(c44 % 30)
v38 = {x % 5 for x in list(reversed(list({'z1': 11, 'c': 15}.values())))}
v38.add(max(v31.find(v31), (c58 % 100003)) % 30)
c78 = 0
while c78 < 4:
    c78 += 1
    v79 = {'dd': 33, 'z1': 47}
    v28.sort()
    v80 = (len(({13, 7, 18} | {20, 7, 5, 3, 2})) % -1)
    print('L301', c58)
    P('L301h', c58)
try:
    P('att', None.name)
except AttributeError as e81:
    print('caught', type(e81).__name__)
finally:
    print('fin')
v28.sort()
P('L310h', v29)
rm82 = int(round(-0.5 % 1000.0, 3) % 1000.0)
if rm82 in v27:
    v27.remove(rm82)
try:
    raise AppError('a,b'.join([v64, 'alpha']))
except AppError as e83:
    print('caught', type(e83).__name__)
    P('msg', e83.args[0])
finally:
    print('fin')
v38 = v38 | set(list(v42.values()))
print('L322', v30)
P('L322h', v30)
v29 = (int(v71 % 1000.0) if ((True or False) and (True and False)) else max(len(list(v28)), (v29 + v52)))
v41 = {k: -len(k) for k in ['z1', 'a', 'c']}
print('L326', v52)
P('L326h', v52)
v27.reverse()
if ('WORLD'[:3] != f"{(v30)}:{(v52)}"):
    v84 = ((list(v28) + list(v27)) + sorted(v38))[:3]
    if (math.sin(-0.5 % 100.0) > round(v71 % 1000.0, 0)):
        v31 += (v64.strip()).replace('a', '-')
        v31 = v31[-40:]
        v52 = (v52 % 10007) * 5
        v38.add(abs(abs(c70)) % 30)
    elif True:
        v84.insert(1, dict(zip(['a', 'key', 'dd'], list(v27))).get('key', len(list(v27))))
        v84 = v84[-30:]
    else:
        v85 = v31
        v29 &= (v52 - len(v31))
    for i86, w87 in zip(sorted((list(v28) * 0)), [x // 2 for x in range(3)]):
        if 'dd' in v41:
            del v41['dd']
        if False:
            break
        v88 = -6
        v41.setdefault('z1', 0)
        v41['z1'] += max(v30, i86)
else:
    v89 = (len(({5, 1} | v38)) > (v72.get('z1', v30) // 13))
    try:
        P('int', int('12'))
    except ValueError as e90:
        print('caught', type(e90).__name__)
        v28.reverse()
    except Exception as e91:
        print('other')
    v27.sort()
v57 += 'x'.join([(v64 + v31), str(c58)])
v57 = v57[-40:]
print('L362', v64)
P('L362h', v64)
try:
    raise AppError(v57.title())
except AppError as e92:
    print('caught', type().__name__)
    P('msg', e92.args[0])
finally:
    print('fin')
P('L371h', v42)
v42 = {a: b for a, b in v42.items() if len(a) > 1}
P('end_v27', v27)
P('end_v28', v28)
P('end_v29', v29)
P('end_v30', v30)
P('end_v31', v31)
P('end_v38', sorted(v38))
P('end_v41', v41)
P('end_v42', v42)
P('end_c44', c44)
P('end_v52', v52)
P('end_v57', v57)
P('end_c58', c58)
P('end_v64', v64)
P('end_c70', c70)
P('end_v71', v71)
P('end_v72', v72)
P('end_c78', c78)
print('CHK', chk)
