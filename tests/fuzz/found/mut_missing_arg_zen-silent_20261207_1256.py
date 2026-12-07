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

class Node:
    def __init__(self, score, name):
        self.score = score
        self.name = name
    def m_str_0(self, p0, p1):
        p1 += abs((27 >> (self.score & 7)))
        return ('alpha'[::-1]).upper()

def f1(a0, a1, a2):
    v2 = (({x % 5 for x in [15, 47]} & set([0, 21, 29])) & {x % 5 for x in [-8, 14, 45, 36, 53, 5]})
    return abs((100.5 - a2))

def f3(a0=1.5, a1=-3.75):
    v4 = {'a': 4, 'dd': 30, 'key': -2, 'b': 25}
    v5 = 69
    v6 = {6, 16}
    return ((0 >> (v5 & 7)) % 100003)

def g7(n):
    for i in range(n):
        if i % 3:
            yield i * 4
    yield -1

P('gen', list(g7(8)))
def mk8(step):
    n = 0
    def inc(k=1):
        nonlocal n
        n += step * k
        return n
    return inc

cl9 = mk8(1)
cl9()
P('clo', [cl9(), cl9(3)])
v10 = {k: len(k) % 7 for k in ['c', 'b', 'dd']}
v11 = (87 / 3)
v12 = (len(({16, 12, 20, 12, 0} & {6, 14, 12, 1, 0})) % 7) ** 3
o13 = Node((((v12 >> (v12 & 7)) % 10007) * ((v12 - 56) % 10007)), ('alpha' + 'k-v'.lower()))
v14 = ((({6, 20, 19} - {14}) & ({0} - {10, 5, 13})) - (({17, 6, 18, 10, 1} | {14, 15, 16}) & ({1, 19, 20} - {13, 8, 13, 7, 4})))
P('mm_str_0', o13.m_str_0(len([-5, 41, 57, 7, 43, 33]), len([23, 11])))
try:
    P('idx', ([24, -3, 2, 24, 24, 45])[0])
except IndexError as e15:
    print('caught', type(e15).__name__)
else:
    print('noerr')
P('L54h', v10)
v16 = f"{(float((v12 >> (v12 & 7)))):.2f}"
for i17 in range(7):
    v18 = f"{(sum([38, 10, 17, 14, 2]))}:{((i17 & i17))}".find('WORLD')
    try:
        P('att', None.name)
    except AttributeError as e19:
        print('caught', type(e19).__name__)
        v12 %= 10
    else:
        print('noerr')
    v20 = (v16 * 1).upper().upper()
if (not False):
    v21 = {'b': 24, 'z1': 3, 'dd': 26, 'key': 50}
o13.score = (76 if (v12 % 2 == 0) else (v12 >> (v12 & 7)))
v14 |= set([-5])
for i22, w23 in enumerate([abs(x - 5) for x in range(4)]):
    if True:
        continue
P('L73h', v10)
v24 = [23, 34, 14, 27]
v25 = {'z1': 1, 'a': 42, 'b': 49, 'dd': 18}
v26 = dict(zip(['key', 'c', 'b'], (list(map(len, v16.split())) * 1)))
v24 += [len({x % 5 for x in list(v24)})]
v24 = v24[-30:]
v26.setdefault('b', 0)
v26['b'] += (-5)
P('L81h', v12)
try:
    P('key', ({k: len(k) * 2 for k in ['b']})['z1'])
except KeyError as e27:
    print('caught', type(e27).__name__)
except Exception as e28:
    print('other')
else:
    print('noerr')
finally:
    print('fin')
P('L92h', v10)
v29 = str(len(v16))
if ((v12 % 7) ** 3 < int(100.5 % 1000.0) < v12):
    for i30 in list(v24):
        o13.score = len(sorted(v14))
        v16 += v16
        v16 = v16[-40:]
P('L99h', v10)
v31 = f"{(sum(list(v24))):>6}"
v24.sort()
v32 = (min((v12 + v12), (v12 if False else o13.score)) in set((list(v24) + list(v24))))
v12 %= 7
P('L104h', v11)
v25.setdefault('z1', 0)
v25['z1'] += (v12 % 100003)
v33 = (((v12 // 10) % 7) ** 3 % 13)
v12 //= 5
v11 += (v12 / 13)
v11 = v11 % 100000.0
P('L111h', v32)
o13.score = v12
try:
    P('key', (dict(zip(['c', 'dd', 'a'], list(v24))))['key'])
except KeyError as e34:
    print('caught', type().__name__)
except Exception as e35:
    print('other')
else:
    print('noerr')
print('L121', v32)
P('L121h', v32)
P('mm_str_0', o13.m_str_0(o13.score, f3(v11, v11)))
v36 = {'key': 43, 'c': 26, 'z1': 43}
P('L125h', v24)
v37 = (f"{(v36.get('c', v33)):>6}")[1:3]
v26.setdefault('b', 0)
v26['b'] += len(list(v24))
print('L129', v29)
P('L129h', v29)
v26.update(v36)
v37 += (f"{(10)}:{(v33)}").replace('e', '')
v37 = v37[-40:]
v11 = min(((v11 + 0.1) - math.sqrt(abs(0.5) % 10000.0)), round((v11 % 1000.0) % 1000.0, 1))
if (len({10, 10, 20}) in [14, 25]):
    v38 = (o13.name * 0).strip()
else:
    P('L138h', v16)
    P('L139h', v36)
try:
    z39 = (35 - v33) % 3 - 1
    P('div', 10 // z39)
except ZeroDivisionError as e40:
    print('caught', type(e40).__name__)
    if (f"{(-3.75):.2f}").startswith(o13.name):
        v41 = v37
except Exception as e42:
    print('other')
else:
    print('noerr')
finally:
    print('fin')
v43 = (repr(str(o13.score))).title()
v26['key'] = (len(list(v24)) // 3)
print('L155', v32)
P('L155h', v32)
v36.pop('a', (v12 // -4))
try:
    P('idx', (list(v24))[-9])
except IndexError as e44:
    print('caught', type(e44).__name__)
except Exception as e45:
    print('other')
for i46 in (v43.strip() if (o13.score > v33) else (v16 + o13.name)):
    if v32:
        v47 = len(list(reversed([-x for x in range(6)])))
        v26['a'] = v26.get('a', 0) + 1
        print('L168', v12)
        P('L168h', v12)
        v48 = ((len([10, 35, 28]) // 5) >> (v12 & 7))
    elif (('a' in v36) and (v32 and v32)):
        P('L172h', v10)
        v49 = len(((v14 | v14) | v14))
    else:
        P('mm_str_0', o13.m_str_0(v26.get('z1', v12), len(v14)))
    v26.update(dict(v26))
    v24 += [abs((-v12))]
    v24 = v24[-30:]
for i50 in sorted([-2, 37, 38]):
    if 'dd' in v26:
        del v26['dd']
    v25 = {a: b for a, b in v25.items() if len(a) > 1}
v31 += (f"{(v11):.2f}" + f"{(v11):.2f}")
v31 = v31[-40:]
try:
    P('typ', (-12 // 7) + [1])
except TypeError as e51:
    print('caught', type(e51).__name__)
except Exception as e52:
    print('other')
else:
    print('noerr')
finally:
    print('fin')
v24 = v24[-30:]
rm53 = o13.score
if rm53 in v24:
    v24.remove(rm53)
for i54 in (f"{((56 // 5))}:{(len(v14))}"):
    if (len(o13.name) < sum(list(v24)) < v33):
        break
    if ((False or v32) or True):
        v26.update({'a': 19, 'key': 21})
        v55 = {x % 5 for x in sorted(list(v36.values()), reverse=True)}
    else:
        v56 = repr((f"{(v11):.2f}" + v16))
        print('L207', v31)
        P('L207h', v31)
    try:
        P('att', None.append)
    except AttributeError as e57:
        print('caught', type(e57).__name__)
        v11 -= float(max(v12, v33))
        v11 = v11 % 100000.0
    v24.sort(key=lambda x: (x % 4, x))
v58 = (-v37.strip().find(v29))
print('L217', v36)
P('L217h', v36)
if (abs(v11) < round(v11 % 1000.0, 3)):
    try:
        raise AppError(''.join(['Hello', 'one two']))
    except AppError as e59:
        print('caught', type(e59).__name__)
        P('msg', e59.args[0])
        print('L225', v24)
        P('L225h', v24)
    finally:
        print('fin')
    v11 -= round((0.5 % 1000.0) % 1000.0, 0)
    v11 = v11 % 100000.0
else:
    print('L232', v58)
    P('L232h', v58)
    if v24:
        del v24[((-16 - v12) & (v58 % 2)) % len(v24)]
    v58 ^= v33
P('L237h', v12)
c60 = 0
while c60 < 4:
    c60 += 1
    v24.sort()
    for i61, w62 in enumerate(list({'a': 2}.values())):
        if v24:
            del v24[i61 % len(v24)]
        v24.extend(list(v24))
        v24 = v24[-30:]
    v11 += v11
    v11 = v11 % 100000.0
    v16 += (repr(v37)).title()
    v16 = v16[-40:]
v26['dd'] = v26.get('dd', 0) + 1
v11 = float(len('beta'.title()))
print('L253', v37)
P('L253h', v37)
if (v11 > ((-0.5 % 100.0) * (v11 % 100.0))):
    c63 = 0
    while c63 < 5:
        c63 += 1
        v64 = dict({'z1': 12, 'a': 4, 'c': 36, 'dd': 14})
        v11 += math.sqrt(abs(float(v58)) % 10000.0)
        v11 = v11 % 100000.0
        v24 = (([x * 2 for x in [24] if x % 2 == 0] + sorted({6, 17}))[1:1])[-30:]
        print('L263', v31)
        P('L263h', v31)
P('mm_str_0', o13.m_str_0(abs(v33), len({9, 13, 0, 3})))
P('L266h', v25)
v25 = {a: b for a, b in v25.items() if b > 0}
P('end_v10', v10)
P('end_v11', v11)
P('end_v12', v12)
P('end_v14', sorted(v14))
P('end_v16', v16)
P('end_v24', v24)
P('end_v25', v25)
P('end_v26', v26)
P('end_v29', v29)
P('end_v31', v31)
P('end_v32', v32)
P('end_v33', v33)
P('end_v36', v36)
P('end_v37', v37)
P('end_v43', v43)
P('end_v58', v58)
P('end_c60', c60)
print('CHK', chk)
