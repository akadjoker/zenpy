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
    count = 0
    def __init__(self, items, vals, kind):
        self.items = list(items)
        self.vals = list(vals)
        self.kind = kind
    def m_bool_0(self, p0):
        try:
            P('key', ({k: len(k) for k in ['key', 'dd', 'c', 'z1']})['nope'])
        except KeyError as e1:
            print('caught', type(e1).__name__)
            print('L17', self.vals)
            P('L17h', self.vals)
        except Exception as e2:
            print('other')
        return (len([25, 1, 5, 2, 3, 31]) >= 74)
    def m_bool_1(self, p0, p1):
        for i3, w4 in enumerate(sorted([44, 32, 49], reverse=True)):
            if False:
                continue
            print('L26', self.vals)
            P('L26h', self.vals)
        if (len({15, 0}) % 2 == 0):
            self.kind += (f"{(p0):.2f}").replace('e', 'XY')
            self.kind = self.kind[-40:]
            v5 = len((self.kind * 1).strip())
        else:
            v6 = ((({16, 4, 15, 18, 12} & {17, 9, 8, 15, 4}) & set(list(self.items))) - set(list(map(len, self.kind.split()))))
            v7 = {k: len(k) + 5 for k in ['dd', 'c', 'key']}
            v7['z1'] = v7.get('z1', 0) + 1
        return (not (100.5 >= p0))
    def m_str_2(self):
        try:
            z8 = ((-2 % 10007) * (20 % 10007)) % 3 - 1
            P('div', 10 // z8)
        except ZeroDivisionError as e9:
            print('caught', type(e9).__name__)
            v10 = {16, 20, 19, 5}
        except Exception as e11:
            print('other')
        c12 = 0
        while c12 < 4:
            c12 += 1
            v13 = {'b': 36}
            v13 = {a: b for a, b in v13.items() if True}
            v14 = max((len(list(self.items)) % 2), (~min(c12, c12)))
        return 'k-v'.join([self.kind, f"{(c12)}:{(c12)}"])
    def __str__(self):
        return 'Box' + str(0)

def f15(a0):
    v16 = a0
    P('L58h', a0)
    return ('k-v'[::-1]).lower()

def g17(n):
    for i in range(n):
        if i % 2:
            yield i * 3
    yield -1

P('gen', list(g17(4)))
def rec18(n):
    return 1 if n <= 1 else (n % 5 + rec18(n - 1) + rec18(n - 2)) % 100003

P('rec', rec18(14))
v19 = (sum(sorted([18, 11, 7, 9, -4])) ^ ((~50) - (--2)))
v20 = len(('zeta_1'[-2:0] * 0))
v21 = (((((1.5 % 100.0) * (10.0 % 100.0)) % 100.0) * (min(-0.5, 1.5) % 100.0)) / (abs(100.5) + 1.0))
v22 = (sorted(([55] + [21, 22, 30, 53, 21])) + sorted(sorted([16, 47, 30, -9]), reverse=True))
v23 = (abs(99) + min(int(v21 % 1000.0), v20))
for i24 in range(2):
    v22.insert(0, ((len('yy') & 1023) << ((v20 % 7) & 7)))
    v22 = v22[-30:]
    v22.sort()
v25 = [49]
P('L82h', v20)
v21 -= (v21 % 1000.0)
v21 = v21 % 100000.0
P('L85h', v25)
v22 += [int(((v21 % 100.0) * (1.5 % 100.0)) % 1000.0)]
v22 = v22[-30:]
v26 = ((~(v20 % 7) ** 0) if (int(v21 % 1000.0) in set(list(v25))) else ((len(list(v25)) % 10007) * (sum([2, 37, 17, 11]) % 10007)))
for i27, w28 in sorted(dict(zip(['c', 'a', 'b'], (list(v25) + list(v22)))).items()):
    v29 = {x % 5 for x in (list(map(len, 'Hello'.split())) * 2)}
    v30 = (list(reversed(list(v25))) * 2)
print('L92', v19)
P('L92h', v19)
P('L94h', v22)
v31 = (({5, 15, 16} - set(list(v25))) | set(list(range(1, 16, 3))))
try:
    raise AppError(('yy' + 'zeta_1'))
except AppError as e32:
    print('caught', type().__name__)
    P('msg', e32.args[0])
    if v22:
        v22.pop()
finally:
    print('fin')
v33 = dict({'c': 5, 'dd': 38, 'a': 37})
v34 = (min(((v23 & 1023) << (v20 & 7)), (v23 - v26)) % 7) ** 3
P('L107h', v34)
for i35, w36 in sorted({'a': 25}.items()):
    if (len(i35) in list(range(1, 2, 1))):
        v25.insert(0, len(list(reversed([48, 6, 5]))))
        v25 = v25[-30:]
        P('L112h', w36)
    else:
        v25 = (list(map(len, i35.split())))[-30:]
        v31 = v31 | (({11, 1, 17, 17, 14} | {0, 7, 5, 18, 11}) & (v31 & v31))
    if ('gamma' * 2).startswith('beta'):
        v21 += math.sin(round(v21 % 1000.0, 1) % 100.0)
        v21 = v21 % 100000.0
        for kk in list(v33.keys()):
            v33[kk] = v33[kk] % 1000 + 1
        v31 = v31 | (({1, 4, 16} | {0, 5, 13}) & ({11, 9} & v31))
        v31.add(42 % 30)
    elif ((v21 - v21) >= (1.5 + v21)):
        v37 = repr((repr(i35)).lower())
        v34 &= v34
        v37 += (f"{(w36)}:{(w36)}" + v37.lower())
        v37 = v37[-40:]
        v38 = max(13, (min(v34, -20) & ((w36 % 10007) * (v19 % 10007))))
    for i39, w40 in enumerate(list(v25)):
        for kk in list(v33.keys()):
            v33[kk] = v33[kk] % 1000 + 1
    try:
        P('att', None.name)
    except AttributeError as e41:
        print('caught', type(e41).__name__)
        if v25:
            ix42 = v20 % len(v25)
            v25[ix42] = 59
    except Exception as e43:
        print('other')
    else:
        print('noerr')
    finally:
        print('fin')
c44 = 0
while c44 < 1:
    c44 += 1
    v25.insert(-1, (~(v34 >> (v34 & 7))))
    v25 = v25[-30:]
    for i45, w46 in sorted({'b': 28}.items()):
        v25 = (list(map(len, ((i45 + 'alpha') * 1).split())))[-30:]
        v25 = v25[-30:]
        print('L153', round(v21, 4))
        P('L153h', v21)
    if ('' + 'ab cd').startswith('WORLD'):
        continue
    v34 ^= len(''.upper())
P('L158h', v22)
o47 = Box(sorted(list(range(3, 3, 3)), key=lambda x: (x % 3, -x)), sorted(list(v22)), ''.join(['yy'.replace('l', 'XY'), 'ab cd'.strip()]))
for i48, w49 in enumerate(list(range(-5, 5, 1))):
    for kk in list(v33.keys()):
        v33[kk] = v33[kk] % 1000 + 1
    try:
        P('int', int(' 7 '))
    except ValueError as e50:
        print('caught', type(e50).__name__)
    if False:
        if v25:
            ix51 = sum((list(v25))[:-1]) % len(v25)
            v25[ix51] = (v33.get('key', 98) if True else (v20 % -1))
        if 'a' in v33:
            del v33['a']
    v52 = 'k-v'
print('L174', v25)
P('L174h', v25)
o53 = Box(list(v25), [x + 8 for x in list(v33.values()) if x > 10], 'WORLD'.join([f"{(v21):.2f}", f"{(0.1):.2f}"]))
c54 = 0
while c54 < 2:
    c54 += 1
    v55 = (v21 - math.sqrt(abs(min(0.1, v21)) % 10000.0))
v56 = False
v57 = len(('gamma'.lower()).upper())
v33['key'] = v33.get('key', 0) + 1
for i58 in (str(((v57 & 1023) << (v57 & 7)))):
    v59 = (i58.lower()).strip().title()
    v31 |= (v31 | v31)
    P('obj', o53.items)
    if (o53.kind[-2:-2]).startswith(o47.kind):
        v59 += i58.strip()
        v59 = v59[-40:]
        v23 //= 7
P('L192h', v25)
v22.sort()
if v22:
    ix60 = (((c44 & 1023) << (0 & 7)) % 7) ** 1 % len(v22)
    v22[ix60] = len(('' + 'zeta_1'))
v31.add(((v34 & 1023) << (o47.kind.find(o47.kind) & 7)) % 30)
P('L198h', v57)
v61 = ((o47.kind.strip())[100:3] if (40 in list(o53.vals)) else ('a,b'[100:]).strip())
print('L200', v57)
P('L200h', v57)
try:
    P('idx', (list(v22))[100])
except IndexError as e62:
    print('caught', type(e62).__name__)
    v31.add(v61[::-1].find(v61) % 30)
v63 = (f"{((v57 & c44)):>6}")[2:-2]
try:
    raise AppError(str(v23))
except AppError as e64:
    print('caught', type(e64).__name__)
    P('msg', e64.args[0])
except Exception as e65:
    print('other')
for i66 in range(5):
    v67 = (len((v63 + v63)) in sorted((list(v25) * 0), reverse=True))
    v33['dd'] = v33.get('dd', 0) + 1
    v68 = (((9 >> (v20 & 7)) | v19) ^ (~len(list(v25))))
    P('obj', o53.kind)
v22 += [-7]
v22 = v22[-30:]
v33.setdefault('dd', 0)
v33['dd'] += c54
print('L224', v34)
P('L224h', v34)
c69 = 0
while c69 < 2:
    c69 += 1
    v23 &= sum(sorted({1}))
P('end_v19', v19)
P('end_v20', v20)
P('end_v21', v21)
P('end_v22', v22)
P('end_v23', v23)
P('end_v25', v25)
P('end_v26', v26)
P('end_v31', sorted(v31))
P('end_v33', v33)
P('end_v34', v34)
P('end_c44', c44)
P('end_c54', c54)
P('end_v56', v56)
P('end_v57', v57)
P('end_v61', v61)
P('end_v63', v63)
P('end_c69', c69)
print('CHK', chk)
