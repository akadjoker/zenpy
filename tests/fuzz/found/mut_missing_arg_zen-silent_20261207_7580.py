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

def f1(a0, a1=85):
    v2 = 'zeta_1'.join([('x'.upper()).title(), ('ab cd' if True else 'beta')[::-1]])
    c3 = 0
    while c3 < 1:
        c3 += 1
        v4 = str((-(14 >> (a1 & 7))))
        v4 += (v2 * 0)[-1:-1]
        v4 = v4[-40:]
        v5 = [abs(x - 5) for x in range(4)]
        v6 = {'a': 48, 'b': 1, 'dd': 31, 'z1': -3}
    return list(map(len, v2.split()))

def rec7(n):
    return 1 if n <= 1 else (n % 5 + rec7(n - 1) + rec7(n - 2)) % 100003

P('rec', rec7(10))
v8 = ''
v9 = 'beta'
v10 = (str(((93 % 10007) * (19 % 10007)))).upper()
v11 = (not (114 % 2 == 0))
v9 += str(57)
v9 = v9[-40:]
c12 = 0
while c12 < 3:
    c12 += 1
    v13 = {k: len(k) % 7 for k in ['a', 'c']}
    v14 = sorted((f1(c12, c12))[:-1], reverse=True)
    for i15, w16 in enumerate(([x % 7 for x in range(5)] * 2)):
        v13.setdefault('c', 0)
        v13['c'] += 92
        v9 += (v9.lower() if True else v8.strip())
        v9 = v9[-40:]
        v17 = ({3, 11, 13, 12} - (({14, 4, 3, 19, 12} | {12, 16}) - set(list(v14))))
print('L39', v9)
P('L39h', v9)
v18 = {19, 4, 1, 5, 12}
print('L42', v10)
P('L42h', v10)
v19 = {'b': -3, 'z1': 12}
v20 = [44, 36, -2]
v21 = 'WORLD'
v20.sort()
v22 = (((c12 % 10007) * (v19.get('a', c12) % 10007)) % 100003)
P('L49h', v8)
v22 &= sum(([7, 58] + list(v20)))
v20 = v20[-30:]
if (True and 'delta'.startswith('alpha')):
    if (-0.5 < -3.75):
        print('L54', v11)
        P('L54h', v11)
        v23 = (repr(v10) * 2)
    else:
        v20.insert(0, ((-v22) >> (2 & 7)))
        v20 = v20[-30:]
        v24 = ({x % 5 for x in (list(v20) + list(v20))} | (set(list(v20)) - {x % 5 for x in list(v20)}))
        v22 = (v22 % 10007) * 3
    if (v11 and ('z1' in v19)):
        print('L63', v8)
        P('L63h', v8)
    elif ((c12 in {2, 1}) or v11):
        v20.reverse()
    elif ((68 >> (72 & 7)) in ({16, 16} - v18)):
        v18.add(max((c12 >> (29 & 7)), (c12 % -3)) % 30)
        v25 = v9
        print('L70', c12)
        P('L70h', c12)
        v20.extend(sorted({x % 5 for x in list(v20)}))
        v20 = v20[-30:]
else:
    v19['c'] = v19.get('c', 0) + 1
v20.sort()
if (('a' in {'b': 45, 'c': 38}) or (108 < c12 < c12)):
    v20.sort()
else:
    v18.discard(c12 % 30)
    v26 = v10
    v19 = {a: b for a, b in v19.items() if b % 2 == 0}
if v20:
    ix27 = (((v22 & 1023) << (93 & 7)) - int(-0.5 % 1000.0)) % len(v20)
    v20[ix27] = ((max(v22, c12) % 10007) * ((v22 % 10) % 10007))
print('L86', sorted(v18))
P('L86h', sorted(v18))
if v20:
    v20.pop()
v28 = v22
v21 += (v10.upper() + str(v22))
v21 = v21[-40:]
v29 = [x * 2 for x in list(v20) if x % 2 == 0]
print('L94', v29)
P('L94h', v29)
if ((v11 or False) or (v28 in list(v29))):
    v21 += repr((v21 * 3))
    v21 = v21[-40:]
    if 'key' in v19:
        del v19['key']
    for i30 in f1(len([60, 17, -3])):
        v20.sort()
        for kk in list(v19.keys()):
            v19[kk] = v19[kk] % 1000 + 1
else:
    try:
        P('key', ({k: len(k) for k in ['key', 'b', 'a']})['a'])
    except KeyError as e31:
        print('caught', type(e31).__name__)
        v32 = str(v28)
    except Exception as e33:
        print('other')
    v19.pop('z1', v19.get('dd', c12))
v29.sort()
for i34, w35 in zip(([-2, 31, 14, 55, 37] * 0), list({k: -len(k) for k in ['dd']}.values())):
    v36 = (f"{(c12)}:{(w35)}").replace('a', '-')[-1:100]
try:
    P('int', int('12'))
except ValueError as e37:
    print('caught', type(e37).__name__)
    print('L121', v8)
    P('L121h', v8)
except Exception as e38:
    print('other')
P('L125h', v28)
if (v19.get('a', v28) in sorted(v18)):
    for i39, w40 in zip(list(range(0, 1, 1)), ([x for x in list(v20) if x % 2 == 0])[-2:0]):
        v29.reverse()
        v18 = {x % 5 for x in list(dict(zip(['key', 'c', 'a'], list(v20))).values())}
        v19.update({'key': 3, 'b': 25, 'z1': 4, 'c': 6})
    if True:
        v20.extend(([-2, -5, 18] + list(v29)))
        v20 = v20[-30:]
        v20 = v20[-30:]
        v19.update(v19)
        v22 = ((sum(list(v29)) + v28) % 100003)
    elif v11:
        v19 = {a: b for a, b in v19.items() if len(a) > 1}
        v29.sort(key=lambda x: (x % 4, x))
    else:
        v41 = (('gamma'.join([v21, v21]) + v21) * 1)
    v22 &= sum(f1(v22, c12))
elif ((101 % 2 == 0) or (v21 > v21)):
    v22 //= 3
    v42 = round((min(71, v22) / -4) % 1000.0, 0)
    v18 |= (v18 - v18)
else:
    v19.update(v19)
    v43 = max(((79 if v11 else v28) % 7) ** 2, v22)
    try:
        raise AppError(v10[::-1])
    except AppError as e44:
        print('caught', type(e44).__name__)
        P('msg', e44.args[0])
        v45 = f"{(int(1.5 % 1000.0)):>6}"
for i46, w47 in zip(sorted(v18), [x // 2 for x in sorted(list(v29), key=lambda x: (x % 3, -x)) if x != 3]):
    c48 = 0
    while c48 < 5:
        c48 += 1
        v19.setdefault('b', 0)
        v19['b'] += c12
        v49 = ((set([4, 21]) & (v18 & {8, 7, 6, 3})) - ((v18 | v18) & (v18 | v18)))
        v49 = set(sorted([x for x in range(5)], reverse=True))
print('L164', v10)
P('L164h', v10)
c50 = 0
while c50 < 1:
    c50 += 1
    c51 = 0
    while c51 < 3:
        c51 += 1
        v52 = math.sqrt(abs(min(min(-3.75, 1.5), min(100.5, 100.5))) % 10000.0)
    print('L173', v19)
    P('L173h', v19)
v53 = list(v29)
P('L176h', v8)
v54 = (f"{(-4):>6}")[::-1]
v18 = {x % 5 for x in [x // 2 for x in [x % 7 for x in range(7)] if x != 3]}
v55 = (((v18 & {10, 11}) & (v18 - {15, 5, 19, 20, 12})) & ({4, 20} & {x % 5 for x in [15, 26, 9, 47]}))
v56 = v10
rm57 = c12
if rm57 in v29:
    v29.remove(rm57)
v58 = (((-1 >> (c12 & 7)) % -3) - (min(-4, -14) % 100003))
P('L185h', v54)
if v53:
    ix59 = str(v28).find(v10) % len(v53)
    v53[ix59] = (-v54.find(v54))
v19['z1'] = (((c12 & 1023) << (-17 & 7)) if ('a,b' > v21) else ((-3 & 1023) << (84 & 7)))
for i60 in sorted((list(v53))[2:-2]):
    v61 = (set([x % 7 for x in list(v53) if x % 2 == 0]) & ({x % 5 for x in list(v53)} | (v55 - v55)))
print('L192', v58)
P('L192h', v58)
v53.sort(key=lambda x: (x % 4, x))
v19.pop('z1', int(0.5 % 1000.0))
c62 = 0
while c62 < 2:
    c62 += 1
    v29.reverse()
    v63 = f"{(len(sorted(v18)))}:{(((c50 & 1023) << (min(-17, v28) & 7)))}"
    v19['key'] = c62
    for i64, w65 in sorted({'dd': 35, 'key': 35}.items()):
        v66 = (((v28 % 13) < abs(v22) < (115 & 54)) or (v56 + i64).startswith('WORLD'))
for i67 in range(6):
    v68 = v55
    v29.sort()
print('L207', v10)
P('L207h', v10)
if ((10.0 + 0.1) > 7.125):
    v18.add(abs(81) % 30)
    for i69, w70 in sorted(dict(zip(['key', 'b', 'dd'], [abs(x - 5) for x in list(v53) if x % 3 != 1])).items()):
        v21 += str((c62 % 100003))
        v21 = v21[-40:]
        v71 = (19 >> ((((32 // 10) & 1023) << (len({2, 19, 0}) & 7)) & 7))
        v72 = (f"{((1.5 / (abs(1.5) + 1.0))):.2f}")[::-1]
    v73 = (list(v20))[100:3]
elif v11:
    try:
        P('int', int(''))
    except ValueError as e74:
        print('caught', type(e74).__name__)
else:
    v53 += [c62]
    v53 = v53[-30:]
    if ((v28 % 2 == 0) and 'Hello'.startswith('alpha')):
        v55.add((((49 & 1023) << (c62 & 7)) - sum(list(v53))) % 30)
        v75 = ((v18 & {x % 5 for x in [11, -4]}) | ({x % 5 for x in [34, 28, 50, -4]} - (v18 | v18)))
        print('L228', sorted(v18))
        P('L228h', sorted(v18))
        v76 = (((c12 / -4) + math.sin(2.25 % 100.0)) + (((2.25 % 100.0) * (10.0 % 100.0)) % 1000.0))
    else:
        v9 += (v10.strip()).title()
        v9 = v9[-40:]
        v77 = c12
        v78 = min(round(10.0 % 1000.0, 1), round((v58 / 5) % 1000.0, 3))
        v54 += v8
        v54 = v54[-40:]
    v19.setdefault('c', 0)
    v19['c'] += c50
    for kk in list(v19.keys()):
        v19[kk] = v19[kk] % 1000 + 1
print('L242', v10)
P('L242h', v10)
for i79 in list(range(4, 11, 1)):
    try:
        z80 = (i79 + c50) % 3 - 1
        P('div', 10 // z80)
    except ZeroDivisionError as e81:
        print('caught', type().__name__)
        v55.add(v22 % 30)
    except Exception as e82:
        print('other')
    finally:
        print('fin')
    v53.sort()
    v55.discard(max(int(10.0 % 1000.0), (-c62)) % 30)
    print('L257', sorted(v55))
    P('L257h', sorted(v55))
v58 = (v58 % 10007) * 2
for kk in list(v19.keys()):
    v19[kk] = v19[kk] % 1000 + 1
v55.add(((v22 ^ 9) % 7) ** 1 % 30)
c83 = 0
while c83 < 4:
    c83 += 1
    if (sum([39, 28]) < (c50 >> (c12 & 7)) < ((108 & 1023) << (v58 & 7))):
        v19 = dict(zip(['z1', 'c', 'key'], sorted(([20, -8, 47, 54, 50, 8])[0:])))
        v19['c'] = v19.get('c', 0) + 1
        v84 = f"{(96):>6}"
    elif ((c62 if v11 else c83) >= (86 if v11 else 17)):
        v58 %= 13
        v20.sort(key=lambda x: (x % 4, x))
    if (('x' > v9) and (v11 or True)):
        continue
    if v11:
        P('L276h', c12)
    else:
        for kk in list(v19.keys()):
            v19[kk] = v19[kk] % 1000 + 1
    v29 = v29[-30:]
if (c62 % 2 == 0):
    for i85 in list({'b': 28, 'c': 2}.values()):
        v53.sort(key=lambda x: (x % 4, x))
        v22 %= 7
        v22 ^= (('delta'.find('one two') & 1023) << ({'z1': 42, 'b': -2, 'key': 46, 'c': 23}.get('z1', c83) & 7))
    for i86, w87 in enumerate(list(v53)):
        v88 = min(((math.sqrt(abs(1.5) % 10000.0) % 100.0) * ((1.5 / (abs(0.1) + 1.0)) % 100.0)), 0.5)
        print('L288', v54)
        P('L288h', v54)
v28 //= -3
v89 = f"{(round(-0.5 % 1000.0, 2)):.2f}"
try:
    raise AppError(v56)
except AppError as e90:
    print('caught', type(e90).__name__)
    P('msg', e90.args[0])
P('end_v8', v8)
P('end_v9', v9)
P('end_v10', v10)
P('end_v11', v11)
P('end_c12', c12)
P('end_v18', sorted(v18))
P('end_v19', v19)
P('end_v20', v20)
P('end_v21', v21)
P('end_v22', v22)
P('end_v28', v28)
P('end_v29', v29)
P('end_c50', c50)
P('end_v53', v53)
P('end_v54', v54)
P('end_v55', sorted(v55))
P('end_v56', v56)
P('end_v58', v58)
P('end_c62', c62)
P('end_c83', c83)
P('end_v89', v89)
print('CHK', chk)
