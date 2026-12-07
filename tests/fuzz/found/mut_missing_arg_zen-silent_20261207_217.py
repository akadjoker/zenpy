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

class Token:
    def __init__(self, kind, tag, hp):
        self.kind = kind
        self.tag = tag
        self.hp = hp
    def m_str_0(self):
        if ((self.tag != self.tag) and self.kind.startswith(self.tag)):
            self.tag += (f"{(self.hp)}:{(70)}")[::-1]
            self.tag = self.tag[-40:]
        elif (min(0.5, 10.0) > 10.0):
            v1 = (-self.hp)
            v2 = set(([60, 54, -9, 33, 39] + list(map(len, self.tag.split()))))
            v3 = (([-2, 20])[:-2] + [56, 52, 38, 49])[3:-2]
        else:
            P('L20h', self.kind)
        return 'delta'[1:2]
    def m_int_1(self, p0, p1):
        for i4, w5 in enumerate([x + 5 for x in list(reversed([-7, 0, 39])) if x > 10]):
            v6 = ({4, 7, 1} & ({x % 5 for x in [33, 39]} | set([27, 57, 52, 22])))
        v7 = list(dict({'z1': 49, 'a': 40, 'key': 26}).values())
        return (len({0, 10, 9, 7, 1}) % 100003)
    def __str__(self):
        return 'Token' + str(self.hp)

def f8(a0=94, a1=None):
    if a1 is None:
        a1 = [1, 2]
    v9 = (f"{(a0):>6}" * 3)[2:2]
    v10 = dict(dict(dict(zip(['key', 'a', 'z1'], list(a1)))))
    v11 = {k: abs(len(k) - 5) for k in ['key', 'dd', 'b']}
    return (((-3.75 + 7.125) % 100.0) * (round(10.0 % 1000.0, 2) % 100.0))

def f12(a0, a1):
    v13 = (f"{((0.1 + 0.1)):.2f}").startswith('alpha')
    v14 = [-x for x in range(0)]
    v15 = dict(dict({k: len(k) * 2 for k in ['b', 'a', 'z1', 'key']}))
    return sum(list(a0))

def f16(a0=-6, a1='gamma'):
    try:
        z17 = (a0 % 7) ** 0 % 3 - 1
        P('div', 10 // z17)
    except ZeroDivisionError as e18:
        print('caught', type(e18).__name__)
    except Exception as e19:
        print('other')
    v20 = 'delta'
    v21 = ((f"{(a0)}:{(a0)}")[::-1]).replace(' ', '-')
    return sorted([12, 11, 5, 32, 35], reverse=True)

def g22(n):
    for i in range(n):
        if i % 3:
            yield i * 5
    yield -1

P('gen', list(g22(7)))
def rec23(n):
    return 1 if n <= 1 else (n % 5 + rec23(n - 1) + rec23(n - 2)) % 100003

P('rec', rec23(9))
v24 = list(reversed([x * 2 for x in range(7)]))
v25 = sorted(list(v24), key=lambda x: (x % 3, -x))
v26 = sum([abs(x - 5) for x in [x % 7 for x in list(v24) if x % 3 != 1] if x % 3 != 1])
v27 = len(set(list(range(1, 14, 2))))
try:
    P('idx', (f16())[5])
except IndexError as e28:
    print('caught', type(e28).__name__)
else:
    print('noerr')
finally:
    print('fin')
v26 = abs(min(v26, len('zeta_1')))
print('L80', v27)
P('L80h', v27)
P('L82h', v25)
for i29 in list(map(len, 'zeta_1'.split())):
    for i30 in sorted({x % 5 for x in list(v25)}):
        v27 %= 5
        v27 |= (((24 % 10007) * (82 % 10007)) & ((i29 % 10007) * (120 % 10007)))
        v31 = 'yy'.join([f"{((i30 % 100003)):>6}", ('x'.upper() if ('k-v' == 'zeta_1') else 'yy')])
    for i32 in range(9):
        print('L89', v26)
        P('L89h', v26)
        v24.reverse()
        v33 = sum((list(reversed(list(v24))) + list(v25)))
        o34 = Token(('a,b'.join(['Hello', 'a,b']) * 0), str((v26 - v27)), (v27 % 5))
P('L94h', v27)
v35 = {'a': 40, 'b': 34, 'dd': 2, 'c': 21}
c36 = 0
while c36 < 4:
    c36 += 1
    o37 = Token(('gamma'.lower()).strip(), 'alpha', v27)
    try:
        raise AppError('alpha'.upper())
    except AppError as e38:
        print('caught', type().__name__)
        P('msg', e38.args[0])
        P('obj', o37.tag)
    else:
        print('noerr')
    v39 = set(list(v24))
    c40 = 0
    while c40 < 5:
        c40 += 1
        if (o37.kind.find('x') < min(99, c36) < min(v27, o37.hp)):
            continue
        v41 = (((c40 // -3) % 7) ** 2 % 7) ** 3
v42 = str(((-v26) % 7) ** 2)
v43 = (v42 == ('yy'.upper())[::-1])
print('L117', v27)
P('L117h', v27)
for i44 in [x + 2 for x in range(0)]:
    try:
        P('key', ({'b': 39, 'z1': -2})['key'])
    except KeyError as e45:
        print('caught', type(e45).__name__)
        v26 ^= (len([5, 28]) - c36)
    except Exception as e46:
        print('other')
    else:
        print('noerr')
    finally:
        print('fin')
    if v43:
        break
    v47 = set(sorted(sorted(list(v25), reverse=True), reverse=True))
print('L134', v25)
P('L134h', v25)
v48 = (((min(2.25, 2.25) % 100.0) * (((-0.5 % 100.0) * (2.25 % 100.0)) % 100.0)) % 1000.0)
P('L137h', v26)
P('L138h', v27)
P('L139h', v26)
c49 = 0
while c49 < 4:
    c49 += 1
    v35['a'] = v35.get('a', 0) + 1
    v26 |= ((c49 >> (48 & 7)) | (-v27))
    for i50, w51 in zip((list(map(len, v42.split())) * 0), ([x // 2 for x in range(6)])[-1:]):
        v27 &= (33 >> (len({17, 13, 11}) & 7))
o52 = Token(v42, (v42 + 'zeta_1'), len(list(v25)))
if ((v48 >= v48) and (v43 and v43)):
    try:
        P('int', int('12'))
    except ValueError as e53:
        print('caught', type(e53).__name__)
    except Exception as e54:
        print('other')
    v27 += (len(o52.kind) & ((v27 % 10007) * (c49 % 10007)))
    o55 = Token((v42[3:3])[::-1], 'ab cd'.join([v42, v42.title()]), c36)
v56 = 'k-v'.join([v42[100:100], o52.tag])
v27 ^= (c36 % -1)
for i57 in list(reversed(list(v25))):
    v56 += v56
    v56 = v56[-40:]
c58 = 0
while c58 < 4:
    c58 += 1
    v35.setdefault('key', 0)
    v35['key'] += (c49 >> (c58 & 7))
P('L167h', c49)
try:
    raise AppError(v42[::-1])
except AppError as e59:
    print('caught', type(e59).__name__)
    P('msg', e59.args[0])
except Exception as e60:
    print('other')
else:
    print('noerr')
finally:
    print('fin')
print('L179', v43)
P('L179h', v43)
P('L181h', c36)
try:
    P('idx', ([x % 7 for x in [43, 38, 45, 55, 26] if x != 3])[5])
except IndexError as e61:
    print('caught', type(e61).__name__)
    v35 = dict(dict(dict(zip(['z1', 'dd', 'a'], list(v24)))))
v62 = sum((list(reversed(list(v25))) * 2))
v63 = ([52, 59, -6, -4, 20, 43] + [44, 5, 43, 17])
for i64, w65 in enumerate((([11, 39] + list(v24)) * 2)):
    v66 = (f"{(v56.find(v42))}:{(f12(list(v63), w65))}").strip()
    v67 = {4, 3, 17}
print('L192', v62)
P('L192h', v62)
c68 = 0
while c68 < 4:
    c68 += 1
    v35.update({'dd': 26, 'b': 10})
    if (f"{(v48):.2f}" > v56):
        v56 = (v56)[-60:]
        v69 = (f"{(v35.get('b', o52.hp)):>6}")[::-1]
    else:
        if (v56.title() < f"{(0.5):.2f}"):
            continue
        v70 = float(f12(list(v24), v56.find('yy')))
        v62 = c36
        if v63:
            v63.pop(-1)
print('L208', v43)
P('L208h', v43)
v24 = v24[-30:]
v35['key'] = o52.m_int_1({'dd': 10, 'b': 3, 'a': 33}.get('c', 2), v35.get('b', o52.hp))
v26 -= ((c49 % 10007) * (len([29, 22]) % 10007))
print('L213', v42)
P('L213h', v42)
if v25:
    v25.pop(-1)
v35 = {a: b for a, b in v35.items() if len(a) > 1}
if ((False or v43) or v43):
    try:
        z71 = ((c36 % 10007) * (v62 % 10007)) % 3 - 1
        P('div', 10 // z71)
    except ZeroDivisionError as e72:
        print('caught', type(e72).__name__)
    except Exception as e73:
        print('other')
    finally:
        print('fin')
else:
    try:
        P('typ', len(v42) + 'a')
    except TypeError as e74:
        print('caught', type(e74).__name__)
    except Exception as e75:
        print('other')
    v42 += (v42.title() if (v62 in list(v25)) else (v42 * 3))
    v42 = v42[-40:]
P('L237h', c68)
P('end_v24', v24)
P('end_v25', v25)
P('end_v26', v26)
P('end_v27', v27)
P('end_v35', v35)
P('end_c36', c36)
P('end_v42', v42)
P('end_v43', v43)
P('end_v48', v48)
P('end_c49', c49)
P('end_v56', v56)
P('end_c58', c58)
P('end_v62', v62)
P('end_v63', v63)
P('end_c68', c68)
print('CHK', chk)
