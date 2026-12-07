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

class Mark:
    def __init__(self, pos):
        self.pos = pos
    def m_float_0(self, p0):
        v1 = sorted(list(reversed(([26, 20, 49, 30] * 1))))
        if v1:
            ix2 = (len('beta') % 100003) % len(v1)
            v1[ix2] = ((29 % 7) ** 3 + (-p0))
        return math.sqrt(abs(math.sin(self.pos % 100.0)) % 10000.0)
    def __str__(self):
        return 'Mark' + str(0)

class Cell(Mark):
    count = 0
    def __init__(self, pos, x):
        super().__init__(pos)
        self.x = x
    def m_int_0(self, p0, p1):
        v3 = (not (len([53]) % 2 == 0))
        return dict({'z1': 0}).get('a', 56)
    def m_bool_1(self, p0):
        v4 = list({'dd': 43, 'a': 4}.values())
        v5 = {'key': 32, 'a': 35, 'dd': 47}
        return (len('Hello') < sum(list(v4)) < max(66, p0))
    def m_float_2(self):
        c6 = 0
        while c6 < 1:
            c6 += 1
            self.pos = round(math.sin(math.sqrt(abs(self.pos) % 10000.0) % 100.0) % 1000.0, 2)
        o7 = Cell(self.x, self.pos)
        return math.sin(math.sin(self.x % 100.0) % 100.0)
    def __str__(self):
        return 'Cell' + str(0)

def f8(a0, a1=None, a2='gamma'):
    if a1 is None:
        a1 = [1, 2]
    o9 = Cell(10.0, round(((10.0 % 100.0) * (0.5 % 100.0)) % 1000.0, 1))
    return len((a2 + a2))

def f10():
    v11 = (('WORLD'.lower() if (51 % 2 == 0) else 'zeta_1'.title()) > (f"{(17)}:{(8)}" * 2))
    return v11

def f12(a0=0.1, a1=0.5):
    o13 = Cell(100.5, math.sqrt(abs(round(a1 % 1000.0, 2)) % 10000.0))
    if ({'a': 18, 'z1': -4, 'key': -2}.get('dd', 0) in [-2, 56, 56]):
        v14 = [x // 2 for x in range(3)]
        v15 = ((({1, 9} | {15, 13, 15, 0}) - ({15, 20} - {9})) & {5})
    else:
        v16 = (sorted([x * 2 for x in range(6)], key=lambda x: (x % 3, -x)) * 0)
        v17 = f"{(86)}:{((abs(-11) // 10))}"
    return 9

def f18(a0, a1):
    v19 = sum(sorted(list(map(len, 'delta'.split())), reverse=True))
    v19 = (v19 % 10007) * 2
    v20 = 'a,b'
    return 100.5

def mk21(step):
    n = 0
    def inc(k=1):
        nonlocal n
        n += step * k
        return n
    return inc

cl22 = mk21(3)
cl22()
P('clo', [cl22(), cl22(3)])
v23 = 'alpha'
v24 = ((v23 * 3)[0:3] * 2)
v25 = ((len(v24) >> ((50 + 0) & 7)) % 2 == 0)
o26 = Cell(10.0, float((20 % -4)))
for i27, w28 in zip([54], (sorted([25, 19, 16, 16, 42, 57], key=lambda x: (x % 3, -x)))[1:100]):
    v29 = dict(zip(['c', 'dd', 'b'], list(dict({'a': 11}).values())))
    v29.pop('c', sum([48, 54]))
    if True:
        v30 = ((({17, 10, 5} - {0, 0}) | {11, 14, 1, 17, 0}) & ({2, 14, 19, 8} & {10, 16}))
P('L86h', v25)
P('L87h', v25)
P('L88h', v25)
try:
    P('typ', (0 % 100003) + 1.5)
except TypeError as e31:
    print('caught', type(e31).__name__)
except Exception as e32:
    print('other')
v33 = [4, 1, 51, 30]
P('obj', o26.x)
v34 = {k: len(k) % 7 for k in ['a', 'key', 'z1', 'b']}
v35 = 'k-v'
P('L99h', v33)
v36 = (sum(([55] * 1)) % 7) ** 1
v37 = ((f"{(v36):>6}" if (not v25) else f"{(v36)}:{(90)}") > 'gamma')
v33.sort()
c38 = 0
while c38 < 2:
    c38 += 1
    v34.update({k: len(k) + 8 for k in ['a', 'c']})
    v39 = f"{(len(sorted(list(v33))))}:{((max(v36, v36) % 5))}"
    for i40 in range(4):
        v36 &= int(math.sqrt(abs(-3.75) % 10000.0) % 1000.0)
        P('mm_float_0', o26.m_float_0((v36 ^ v36)))
        v41 = (({8, 5, 16} | ({11} - {0, 3, 4, 10, 4})) - {3})
        if ((42 - 40) < c38 < (c38 // 7)):
            continue
    v33.sort()
v42 = ((v24.strip())[::-1]).replace('a', '')
P('L116h', v33)
if ((v37 and v25) or (c38 < v36 < 15)):
    if (o26.m_int_0(v36, c38) < (c38 % 100003) < v42.find('ab cd')):
        P('obj', o26.pos)
        v43 = c38
        v33.insert(100, (sum(list(v33)) - int(1.5 % 1000.0)))
        v33 = v33[-30:]
    else:
        v44 = ((({4, 20} - {3}) - {8}) - set([x + 1 for x in list(v33) if x > 10]))
        v45 = c38
        P('mm_float_2', o26.m_float_2())
        if 'z1' in v34:
            del v34['z1']
    for kk in list(v34.keys()):
        v34[kk] = v34[kk] % 1000 + 1
    v46 = {x % 5 for x in [-x for x in range(5)]}
    for i47, w48 in sorted(dict(dict(v34)).items()):
        v49 = {'c': 36, 'dd': 21}
        v49.pop('c', (-20 & c38))
        v36 -= v36
else:
    P('mm_float_2', o26.m_float_2())
P('L138h', v24)
v50 = sorted((set(list(v33)) - ({2, 10, 7, 10, 11} | {17, 0, 3})))
P('L140h', v50)
print('L141', c38)
P('L141h', c38)
P('obj', o26.x)
rm51 = dict(zip(['dd', 'c', 'key'], [13, 3, 36, 16])).get('key', (80 // 2))
if rm51 in v33:
    v33.remove(rm51)
if (f8(v42, [46], 'zeta_1') in [x + 9 for x in range(6)]):
    v36 //= -4
    if 'a' in v34:
        del v34['a']
else:
    for i52 in (f"{((1.5 / (abs(-0.5) + 1.0))):.2f}"):
        v53 = v42
for i54, w55 in enumerate(list(reversed(list(v34.values())))):
    for i56 in [x % 7 for x in list(v34.values()) if x != 3]:
        v34['c'] = len(list(v50))
v57 = (({8} - set(list(v33))) - (set(list(v33)) & set(list(v33))))
v50.extend(([abs(x - 5) for x in range(5)])[:0])
v50 = v50[-30:]
print('L160', v36)
P('L160h', v36)
v58 = (((c38 + c38) & (c38 + 87)) % 7) ** 3
P('L163h', v37)
v59 = (f"{(min(v58, v58)):>6}" + v23)
v57 = v57 | {x % 5 for x in sorted({7, 3, 5, 11, 3})}
P('L166h', v33)
v60 = str(len(list(v50)))
c61 = 0
while c61 < 5:
    c61 += 1
    v62 = v57
    if v50:
        del v50[v59[::-1].find(v60) % len(v50)]
    if v50:
        ix63 = c61 % len(v50)
        v50[ix63] = len(list(v50))
    v58 |= ((c61 - v58) - (c61 % 7))
if (c38 in (list(v33))[0:]):
    if v33:
        del v33[v36 % len(v33)]
    v50 = v50[-30:]
if v50:
    v50.pop()
P('L184h', c38)
for i64 in (list(v33) + (list(v50) + [7, 32, 49, 20, 57, 41])):
    if v25:
        v65 = list(map(len, (f"{(27):>6}").upper().split()))
        print('L188', v24)
        P('L188h', v24)
        v66 = ((str(v36)).upper() * 1)
        v65.sort(key=lambda x: (x % 4, x))
    elif (v60 + v35).startswith('one two'):
        v67 = list(range(1, 14, 2))
        v67.sort(key=lambda x: (x % 4, x))
        v57 = v57
        P('L196h', v50)
P('L197h', v35)
for kk in list(v34.keys()):
    v34[kk] = v34[kk] % 1000 + 1
for i68, w69 in enumerate(list({k: len(k) + 6 for k in ['z1']}.values())):
    print('L201', v33)
    P('L201h', v33)
    v34.setdefault('b', 0)
    v34['b'] += int(o26.x % 1000.0)
for i70 in list({'key': 13, 'z1': 21, 'dd': 50, 'b': 49}.values()):
    v71 = (f"{((v58 % 100003)):>6}")[2:1]
    try:
        P('idx', (list(v50))[5])
    except IndexError as e72:
        print('caught', type().__name__)
        v73 = 'yy'
v34 = {a: b for a, b in v34.items() if b % 2 == 0}
print('L213', v33)
P('L213h', v33)
v57 |= ({12, 19} | v57)
if ((v36 < 103 < c61) and (True and False)):
    for i74 in range(4):
        v50.extend(list(reversed((list(v33) + list(v33)))))
        v50 = v50[-30:]
    for i75, w76 in enumerate(list({k: len(k) + 2 for k in ['b', 'key']}.values())):
        v34.setdefault('key', 0)
        v34['key'] += (i75 | v36)
        v57 = v57 | (v57 - set([41]))
        v57 = v57 - (v57 | {3, 4, 0, 2, 14})
        v77 = (o26.pos <= 1.5)
    for i78 in range(6):
        v34 = {a: b for a, b in v34.items() if b % 2 == 0}
        v33 += [o26.m_int_0(f8(v24), (95 + c61))]
        v33 = v33[-30:]
        v42 = (('one two'[::-1] if v35.startswith(v60) else f"{(v36):>6}")[100:1])[-60:]
        v79 = v35
    v33.sort()
v80 = v35
try:
    P('int', int('4.5'))
except ValueError as e81:
    print('caught', type(e81).__name__)
else:
    print('noerr')
P('end_v23', v23)
P('end_v24', v24)
P('end_v25', v25)
P('end_v33', v33)
P('end_v34', v34)
P('end_v35', v35)
P('end_v36', v36)
P('end_v37', v37)
P('end_c38', c38)
P('end_v42', v42)
P('end_v50', v50)
P('end_v57', sorted(v57))
P('end_v58', v58)
P('end_v59', v59)
P('end_v60', v60)
P('end_c61', c61)
P('end_v80', v80)
print('CHK', chk)
