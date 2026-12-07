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

class Box:
    def __init__(self, items, pos, score):
        self.items = list(items)
        self.pos = pos
        self.score = score
    def m_int_0(self, p0, p1):
        v1 = (((94 % 7) ** 2 >> (((p0 % 10007) * (p1 % 10007)) & 7)) % 7) ** 3
        v2 = dict({k: -len(k) for k in ['key', 'b']})
        return abs((p0 >> (v1 & 7)))

class Item(Box):
    def __init__(self, items, pos, score, x, hp):
        super().__init__(items, pos, score)
        self.x = x
        self.hp = hp
    def m_int_0(self, p0):
        try:
            raise AppError(f"{(self.x):>6}")
        except AppError as e3:
            print('caught', type(e3).__name__)
            P('msg', e3.args[0])
            v4 = (sum(sorted({14, 13, 11, 17, 3})) - (((self.hp >> (self.hp & 7)) & 1023) << (max(p0, self.hp) & 7)))
        finally:
            print('fin')
        return 68
    def m_int_1(self, p0):
        v5 = dict(dict(dict(zip(['c', 'dd', 'a'], list(self.items)))))
        return (len([52, 7, 41, -9]) + len({15, 2, 8}))
    def __str__(self):
        return 'Item' + str(self.x)

class Node:
    count = 0
    def __init__(self, pos, y, vals):
        self.pos = pos
        self.y = y
        self.vals = list(vals)
    def m_bool_0(self):
        for i6, w7 in enumerate([-x for x in range(1)]):
            v8 = 'yy'.replace('l', '')
            if True:
                break
            self.pos = (min(round(self.pos % 1000.0, 0), self.pos) % 1000.0)
            v8 += (v8[::-1] * 3)
            v8 = v8[-40:]
        v9 = (self.pos - (float(14) % 1000.0))
        return (('key' in {'key': 47}) or (self.y in {17, 3, 20, 17, 16}))
    def m_bool_1(self, p0):
        self.y ^= ((sum(list(self.vals)) % 10007) * (len({5, 20, 0, 10}) % 10007))
        return True
    def __str__(self):
        return 'Node' + str(self.y)

def f10(a0, a1, a2):
    o11 = Item(list(range(0, 19, 2)), float((a0 - 75)), math.sin((a2 + a2) % 100.0), ((a0 - 96) - (a1 & a1)), max(len({11, 11, 7, 4}), sum([20, 55, -5, -2])))
    return (math.sin(o11.pos % 100.0) / (abs(round(7.125 % 1000.0, 2)) + 1.0))

def f12():
    v13 = {6, 13}
    if True:
        v14 = (sorted(list(reversed([18, 19, 9, 39])), reverse=True) + list(reversed([34, 0])))
        v15 = sorted([-1], reverse=True)
        o16 = Node(float({'key': 24}.get('b', 79)), 49, (list(reversed(list(v15))))[1:-1])
        v17 = {'dd': 8, 'c': -2, 'key': -3, 'z1': 43}
    elif ((-17 in [9, 45, 43, 0]) or True):
        o18 = Node(round(((0.5 % 100.0) * (0.5 % 100.0)) % 1000.0, 0), (~10), ([x + 6 for x in [31, 60] if x != 3] + list(range(-1, 12, 1))))
        print('L72', sorted(v13))
        P('L72h', sorted(v13))
    elif ('k-v'.startswith('') or (40 in v13)):
        v19 = (sorted([7, 20, 31, 38], key=lambda x: (x % 3, -x)) + [55, 22, -4, 38, 33, 39])[:]
    return min((119 % 7) ** 3, int(2.25 % 1000.0))

def g20(n):
    for i in range(n):
        if i % 3:
            yield i * 4
    yield -1

P('gen', list(g20(3)))
def mk21(step):
    n = 0
    def inc(k=1):
        nonlocal n
        n += step * k
        return n
    return inc

cl22 = mk21(4)
cl22()
P('clo', [cl22(), cl22(3)])
def rec23(n):
    return 1 if n <= 1 else (n % 5 + rec23(n - 1) + rec23(n - 2)) % 100003

P('rec', rec23(6))
v24 = min(round(float(57) % 1000.0, 1), round(float(33) % 1000.0, 1))
v25 = ((abs((v24 - -3.75)) % 100.0) * ((len([12]) / 13) % 100.0))
v26 = ((set([39, 36, 43, 38, 18]) - ({9, 16, 17, 17, 0} - {6, 1, 18, 18, 5})) & set([49, 44, 15]))
v27 = dict({'a': -3, 'c': 44, 'z1': 30})
v28 = (abs(round(v25 % 1000.0, 2)) - ((v25 / (abs(v25) + 1.0)) % 1000.0))
o29 = Box(sorted([30], reverse=True), ((65 / 3) % 1000.0), v25)
o30 = Node((((v28 % 100.0) * (v24 % 100.0)) - float(84)), (94 % 7) ** 1, [23, 59, 5])
v31 = sum(sorted((v26 & v26)))
v32 = sorted(list(range(1, 4, 1)), reverse=True)
v26 = {x % 5 for x in sorted((v26 | {0, 20, 13}))}
P('L110h', v28)
for kk in list(v27.keys()):
    v27[kk] = v27[kk] % 1000 + 1
c33 = 0
while c33 < 1:
    c33 += 1
    for i34 in (repr('beta')).strip():
        v26 = v26
        v31 %= 3
    v35 = ((((c33 % 10007) * (c33 % 10007)) % 7) ** 0 in [55])
try:
    P('int', int('12'))
except ValueError as e36:
    print('caught', type(e36).__name__)
    v27 = dict({'b': -5, 'dd': 15, 'c': 23})
c37 = 0
while c37 < 5:
    c37 += 1
    v26 |= (v26 - v26)
    v38 = (((c33 % 7) ** 2 // 2) % 7) ** 2
P('mm_bool_1', o30.m_bool_1(38))
print('L131', sorted(v26))
P('L131h', sorted(v26))
try:
    P('typ', o29.m_int_0(c37, o30.y) + [1])
except TypeError as e39:
    print('caught', type(e39).__name__)
    c40 = 0
    while c40 < 4:
        c40 += 1
        v32.reverse()
except Exception as e41:
    print('other')
if (abs(v25) < min(10.0, v24)):
    try:
        P('att', None.append)
    except AttributeError as e42:
        print('caught', type(e42).__name__)
        for kk in list(v27.keys()):
            v27[kk] = v27[kk] % 1000 + 1
    except Exception as e43:
        print('other')
P('L152h', c33)
v44 = sum(list(v32))
v45 = ('alpha' > 'a,b')
v32.sort(key=lambda x: (x % 4, x))
c46 = 0
while c46 < 6:
    c46 += 1
    try:
        P('att', None.x)
    except AttributeError as e47:
        print('caught', type().__name__)
        v27 = {a: b for a, b in v27.items() if b > 0}
    except Exception as e48:
        print('other')
    else:
        print('noerr')
    try:
        P('key', (dict(v27))['nope'])
    except KeyError as e49:
        print('caught', type(e49).__name__)
    else:
        print('noerr')
    v32.append(int(abs(o29.pos) % 1000.0))
    v32 = v32[-30:]
print('L176', sorted(v26))
P('L176h', sorted(v26))
c50 = 0
while c50 < 5:
    c50 += 1
    try:
        P('att', None.x)
    except AttributeError as e51:
        print('caught', type(e51).__name__)
    except Exception as e52:
        print('other')
    else:
        print('noerr')
print('L189', sorted(v26))
P('L189h', sorted(v26))
v53 = 'yy'.upper()
if (((34 % 10007) * (c50 % 10007)) < (v44 % 7) ** 3 < (o30.y % 7) ** 0):
    if v32:
        del v32[{'a': -5, 'dd': 32, 'b': 11}.get('key', v31) % len(v32)]
else:
    if v32:
        ix54 = dict(zip(['dd', 'key', 'a'], [18, 12, 30])).get('dd', abs(v31)) % len(v32)
        v32[ix54] = len((list(v32) + list(v32)))
    v24 -= ((math.sin(-0.5 % 100.0) % 100.0) * (((0.5 % 100.0) * (v25 % 100.0)) % 100.0))
    v24 = v24 % 100000.0
print('L201', round(v24, 4))
P('L201h', v24)
if (str(v31)).startswith(v53):
    P('L204h', v31)
else:
    v55 = abs(max((c37 | v44), f12()))
    try:
        P('idx', ([34, -9, 22, 49])[100])
    except IndexError as e56:
        print('caught', type(e56).__name__)
    except Exception as e57:
        print('other')
    if ('WORLD'.upper()).startswith('delta'):
        v58 = (str(c33) * 3).strip()
        v59 = sum([x // 2 for x in range(5)])
        v27.pop('z1', int(v24 % 1000.0))
        o60 = Box(sorted({x % 5 for x in [-5, -6, 1, 41, 8]}), v25, round(2.25 % 1000.0, 3))
    else:
        v26 = v26 - set(list(v32))
        v53 += ('yy'.lower())[1:2]
        v53 = v53[-40:]
        if v32:
            del v32[((v31 // -1) % 7) ** 0 % len(v32)]
        v44 = ((len(list(v32)) if ('gamma' == 'alpha') else len(v53)) & ((c33 % 7) ** 3 // 7))
    v53 += ((v53 * 0) if (c46 in list(v32)) else 'one two'[::-1])
    v53 = v53[-40:]
print('L227', v27)
P('L227h', v27)
P('mm_int_0', o29.m_int_0(c33, (c50 - o30.y)))
v26 = v26 | ({x % 5 for x in list(v32)} | {7, 13})
if ((v31 >> (114 & 7)) < len(v26) < (c50 >> (53 & 7))):
    if (len(v53) < (o30.y % 100003) < (c33 % 100003)):
        for kk in list(v27.keys()):
            v27[kk] = v27[kk] % 1000 + 1
    else:
        v61 = 'alpha'
        v27.update({'z1': 42})
        rm62 = f12()
        if rm62 in v32:
            v32.remove(rm62)
        v32.append(min(c37, -5))
        v32 = v32[-30:]
if (not (o30.y in {6})):
    for i63 in range(9):
        v31 ^= len(list(range(-5, 0, 3)))
        v44 -= ((-18 >> (i63 & 7)) - c37)
        if (v53 == 'WORLD'):
            continue
        v32.insert(100, v27.get('c', ((o30.y & 1023) << (2 & 7))))
        v32 = v32[-30:]
elif (((v44 & 1023) << (-4 & 7)) % 2 == 0):
    print('L252', round(v28, 4))
    P('L252h', v28)
    try:
        z64 = (c37 ^ c50) % 3 - 1
        P('div', 10 // z64)
    except ZeroDivisionError as e65:
        print('caught', type(e65).__name__)
    else:
        print('noerr')
    finally:
        print('fin')
    if ((c46 - 49) in v26):
        v44 &= f12()
        P('mm_int_0', o29.m_int_0(f12(), 108))
        v66 = f"{(len(v53[::-1])):>6}"
        v32 = v32[-30:]
    elif (c50 in (v26 - {9, 20})):
        v67 = f"{(c33)}:{(max(len([46, 13]), min(105, v31)))}"
    else:
        v26.add(len(([51, -2, 48])[0:1]) % 30)
        v68 = (str(sum([38, 27, 12])))[::-1]
if 'b' in v27:
    del v27['b']
for i69, w70 in sorted(dict(zip(['key', 'b', 'c'], list(v27.values()))).items()):
    v26 = v26 | {x % 5 for x in list(range(1, 7, 1))}
    v32.sort(key=lambda x: (x % 4, x))
    v45 = (len(f"{(c37):>6}") % 2 == 0)
    v26 = v26 - (v26 - {11, 18, 8, 2})
P('L280h', v24)
print('L281', sorted(v26))
P('L281h', sorted(v26))
print('L283', round(v28, 4))
P('L283h', v28)
v71 = ((v53.upper())[::-1] + repr(('k-v' if True else v53)))
P('L286h', v24)
v27['dd'] = v27.get('dd', 0) + 1
v32.append(len((v53 * 0)))
v32 = v32[-30:]
if ((v31 in v26) and 'gamma'.startswith(v71)):
    for i72, w73 in zip(list(o30.vals), list(reversed(sorted(list(v32), key=lambda x: (x % 3, -x))))):
        if 'c' in v27:
            del v27['c']
        P('obj', o29.items)
P('L295h', v32)
v32.sort(key=lambda x: (x % 4, x))
print('L297', v32)
P('L297h', v32)
v44 += len(sorted(list(o30.vals)))
if v45:
    v26 = set(sorted(list(v32), key=lambda x: (x % 3, -x)))
    v71 += ('zeta_1' * 1).replace('l', 'XY')
    v71 = v71[-40:]
P('end_v24', v24)
P('end_v25', v25)
P('end_v26', sorted(v26))
P('end_v27', v27)
P('end_v28', v28)
P('end_v31', v31)
P('end_v32', v32)
P('end_c33', c33)
P('end_c37', c37)
P('end_v44', v44)
P('end_v45', v45)
P('end_c46', c46)
P('end_c50', c50)
P('end_v53', v53)
P('end_v71', v71)
print('CHK', chk)
