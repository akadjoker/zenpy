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

def f1(a0, a1, a2):
    v2 = dict(zip(['a', 'z1', 'c'], [-x for x in range(2)]))
    P('L8h', a1)
    v3 = v2.get('key', a1)
    return (sorted([26, 11, -6, 24, 48, 26], reverse=True) + [x // 2 for x in [27, 34] if x > 10])

def f4(a0, a1):
    for i5 in list(reversed([x + 3 for x in [16, -7, 27] if x % 3 != 1])):
        v6 = list(dict({k: -len(k) for k in ['dd', 'c']}).values())
        rm7 = ((i5 % 100003) % 100003)
        if rm7 in v6:
            v6.remove(rm7)
    P('L18h', a1)
    return [57, 8, 40]

def f8(a0, a1, a2):
    v9 = f1(f"{(int(2.25 % 1000.0))}:{({'a': 12, 'z1': 16}.get('b', 61))}", (len('beta') % 100003), len('one two'.join(['Hello', 'delta'])))
    v10 = ('k-v' * 3)
    v11 = {13, 9, 8, 5, 3}
    return ((7 // 2) / -3)

def f12():
    v13 = ('alpha'.lower()).upper().replace('l', '')
    return ((-78) >> (len([-7, 19, 12, 20, 41, -4]) & 7))

def mk14(step):
    n = 0
    def inc(k=1):
        nonlocal n
        n += step * k
        return n
    return inc

cl15 = mk14(2)
cl15()
P('clo', [cl15(), cl15(3)])
v16 = {'b': 11, 'a': 28, 'key': 4}
v17 = (str((28 // 10)) if (repr('Hello') == f"{(71):>6}") else f"{(len('yy')):>6}")
v18 = min(max((113 % 7), ((72 & 1023) << (82 & 7))), 68)
v19 = {2}
v16 = {a: b for a, b in v16.items() if b % 2 == 0}
for i20 in range(9):
    c21 = 0
    while c21 < 1:
        c21 += 1
        P('L51h', v16)
        v22 = 'zeta_1'.join([v17, ('gamma'.join([v17, 'WORLD']) if False else v17.strip())])
        v23 = repr(f"{(30)}:{(len([30, 55]))}")
    v24 = (v17.strip() * 2).title()
P('L55h', v16)
print('L56', v17)
P('L56h', v17)
print('L58', v17)
P('L58h', v17)
for i25 in range(7):
    v26 = dict(zip(['z1', 'c', 'a'], (([-2, 40, 6, 15])[:3] * 2)))
    if (v18 != f12()):
        for kk in list(v26.keys()):
            v26[kk] = v26[kk] % 1000 + 1
        v27 = (abs((v18 + v18)) - sum([x + 2 for x in [58, 34, -7, -3, 8] if x % 2 == 0]))
    else:
        v28 = [25, -4, 47, 17]
        v29 = ((float(i25) > (100.5 - 2.25)) or (int(1.5 % 1000.0) % 2 == 0))
        v30 = len([abs(x - 5) for x in [x + 9 for x in [1, 33] if x % 2 == 0] if x % 2 == 0])
        if v28:
            ix31 = sum([x % 7 for x in [17] if x > 10]) % len(v28)
            v28[ix31] = (56 if ('zeta_1' != 'alpha') else sum(list(v28)))
for i32 in range(9):
    v18 |= int((-0.5 % 1000.0) % 1000.0)
v33 = ((f"{(v18)}:{(37)}" + 'WORLD'.upper()) + (repr(v17)).lower())
P('L76h', v33)
for i34 in range(0):
    v19 = v19 - (v19 | v19)
    v16['b'] = ((i34 + 59) if True else (24 % 100003))
    v35 = set(sorted(v19))
v33 += v33.title()
v33 = v33[-40:]
v36 = list(range(-3, 17, 1))
print('L84', v16)
P('L84h', v16)
c37 = 0
while c37 < 2:
    c37 += 1
    v38 = (v33 + str(((v18 % 10007) * (v18 % 10007))))
    v39 = v19
P('L91h', v16)
c40 = 0
while c40 < 2:
    c40 += 1
    v33 += ((v17 * 0) + v17)
    v33 = v33[-40:]
    if ((-19 != 70) and True):
        v16['dd'] = c40
        if 'b' in v16:
            del v16['b']
        if 'a' in v16:
            del v16['a']
    elif (c37 % 2 == 0):
        v41 = min((((-3.75 / (abs(100.5) + 1.0)) % 100.0) * ((10.0 + -3.75) % 100.0)), ((-3.75 % 100.0) * ((100.5 / (abs(0.1) + 1.0)) % 100.0)))
        v33 += v17
        v33 = v33[-40:]
        v36 += [(((v18 & 1023) << (-12 & 7)) % 100003)]
        v36 = v36[-30:]
    else:
        v42 = (-4 != len((v19 - v19)))
        print('L111', v16)
        P('L111h', v16)
    v36.append(len((v19 | {2})))
    v36 = v36[-30:]
print('L115', v16)
P('L115h', v16)
if ((False and True) and (v18 in {1, 9, 9})):
    v16 = {'c': 6, 'key': 14, 'b': -4, 'dd': 34}
    if v36:
        v36.pop(-1)
    v43 = 'k-v'.title()
elif ((0 % -1) % 2 == 0):
    c44 = 0
    while c44 < 3:
        c44 += 1
        print('L126', v16)
        P('L126h', v16)
    v45 = (repr(v33)).lower()
for i46 in list(v36):
    v16 = {a: b for a, b in v16.items() if b % 2 == 0}
    v16 = {'c': 38, 'a': 19}
    v19 |= (v19 - v19)
v18 %= -3
for i47, w48 in zip(list(reversed(sorted(list(v36), key=lambda x: (x % 3, -x)))), sorted(sorted(list(v36)), reverse=True)):
    try:
        P('int', int('x1'))
    except ValueError as e49:
        print('caught', type().__name__)
    else:
        print('noerr')
    v50 = v33.replace(' ', 'XY')
    for i51 in range(0):
        v19 = set((sorted(list(v36)))[-2:2])
        v52 = ((abs(((2 & 1023) << (i51 & 7))) % 10007) * (((c40 >> (78 & 7)) % 7) ** 0 % 10007))
        P('L145h', v17)
    v53 = list(dict(zip(['b', 'z1', 'a'], sorted(v19))).values())
v54 = abs((((c37 % 10007) * (c40 % 10007)) >> ((c37 % 7) ** 0 & 7)))
v36 = (list(reversed(sorted(list(reversed(list(v36)))))))[-30:]
P('L149h', v54)
try:
    P('key', (dict(v16))['c'])
except KeyError as e55:
    print('caught', type(e55).__name__)
v36.append(sum(sorted(list(v36), reverse=True)))
v36 = v36[-30:]
if ('b' in {'b': 17}):
    v33 += v33
    v33 = v33[-40:]
    v54 //= 2
    try:
        P('att', None.name)
    except AttributeError as e56:
        print('caught', type(e56).__name__)
    except Exception as e57:
        print('other')
    else:
        print('noerr')
    P('L168h', c37)
c58 = 0
while c58 < 1:
    c58 += 1
    try:
        P('int', int('4.5'))
    except ValueError as e59:
        print('caught', type(e59).__name__)
    finally:
        print('fin')
    v36 += [(v17.find(v33) - len(v17))]
    v36 = v36[-30:]
    for i60 in (('beta' * 1)[-2:-2]):
        print('L181', sorted(v19))
        P('L181h', sorted(v19))
        if v36:
            v36.pop()
v19 = v19 | ({x % 5 for x in list(v36)} & (v19 & v19))
if v36:
    v36.pop()
print('L188', sorted(v19))
P('L188h', sorted(v19))
try:
    z61 = f12() % 3 - 1
    P('div', 10 // z61)
except ZeroDivisionError as e62:
    print('caught', type(e62).__name__)
print('L195', v17)
P('L195h', v17)
v19 = v19 - v19
v63 = True
P('L199h', c40)
v36 += [c40]
v36 = v36[-30:]
try:
    P('key', (dict(v16))['c'])
except KeyError as e64:
    print('caught', type(e64).__name__)
    v19 = v19 - (v19 | v19)
except Exception as e65:
    print('other')
else:
    print('noerr')
v16['z1'] = v16.get('z1', 0) + 1
for i66 in range(9):
    v67 = ((v17.replace('l', '')).strip() + f"{(len(list(v36))):>6}")
    for i68 in (f"{((-0.5 / (abs(0.5) + 1.0))):.2f}"):
        if v63:
            break
    v69 = f"{(v54)}:{(int((1.5 - 0.5) % 1000.0))}"
    if ('b' in dict(zip(['b', 'dd', 'key'], list(v36)))):
        v70 = len((({19, 12, 12} | v19) - set([6, 47, 28, 21, -7])))
        if v36:
            del v36[len((v19 & v19)) % len(v36)]
c71 = 0
while c71 < 2:
    c71 += 1
    v72 = v33.strip()
    c73 = 0
    while c73 < 1:
        c73 += 1
        v19 |= {x % 5 for x in list(v36)}
        v36.sort(key=lambda x: (x % 4, x))
        P('L231h', c40)
        v74 = ((f12() >> (((v18 % 10007) * (11 % 10007)) & 7)) // 5)
    v75 = v72
    v16['c'] = len(list(map(len, v72.split())))
v63 = False
P('L236h', v18)
P('end_v16', v16)
P('end_v17', v17)
P('end_v18', v18)
P('end_v19', sorted(v19))
P('end_v33', v33)
P('end_v36', v36)
P('end_c37', c37)
P('end_c40', c40)
P('end_v54', v54)
P('end_c58', c58)
P('end_v63', v63)
P('end_c71', c71)
print('CHK', chk)
