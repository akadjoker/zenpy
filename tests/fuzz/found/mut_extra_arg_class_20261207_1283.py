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
    count = 0
    def __init__(self, tag, items, count):
        self.tag = tag
        self.items = list(items)
        self.count = count
    def m_bool_0(self, p0, p1):
        if (not (p1 in {11, 6, 0})):
            v1 = dict({'a': 29, 'c': 8, 'z1': -2})
        elif (len(self.tag) in list(self.items)):
            print('L16', self.tag)
            P('L16h', self.tag)
            v2 = ({9} | ({x % 5 for x in list(self.items)} & ({20, 13, 16, 10} & {5, 15, 6, 7, 19})))
            o3 = Node((self.tag + 'Hello')[100:100], (list(map(len, 'one two'.split())) + (list(self.items) * 0)), min(self.count, self.count))
            self.count -= 7.125
            self.count = self.count % 100000.0
        o4 = Node((self.tag[1:100])[:1], list(range(1, 12, 3)), self.count)
        return (f"{(p1):>6}" != f"{(p1)}:{(p1)}")
    def m_int_1(self, p0, p1):
        v5 = (p0 % 100003)
        if (not (not False)):
            o6 = Node(self.tag.replace('e', '-'), [-x for x in list(range(4, 4, 2)) if x % 2 == 0], (len(list(self.items)) / 10))
        elif ((p1 in {14, 16, 7, 4, 18}) and (v5 % 2 == 0)):
            v7 = set(sorted({x % 5 for x in [8, 58, 41, 31, 58, 30]}))
            o8 = Node((self.tag.lower() * 3), list(range(-1, 6, 2)), float(p1))
            v9 = self.tag
            self.count = (((int(o8.count % 1000.0) / 5) % 100.0) * (round((p1 / 3) % 1000.0, 3) % 100.0))
        else:
            v10 = repr((self.tag if True else 'beta')[2:])
        return ((p1 if True else p1) if True else min(119, p1))

def f11(a0, a1='one two'):
    for i12, w13 in zip(sorted(set([14, 43, 25, 41, 30, 36])), [-5, 39]):
        o14 = Node((a1[::-1]).upper(), [39, 20, 9, 32, -9, -1], math.sqrt(abs(a0) % 10000.0))
    return max(8, len('gamma'))

def f15(a0, a1=1.5, a2=41):
    if ((a2 in {4, 10, 3}) and (a2 == a0)):
        v16 = {x % 5 for x in list(reversed(list(range(4, 17, 2))))}
    elif ((a2 - 101) > (a2 >> (a0 & 7))):
        print('L46', a0)
        P('L46h', a0)
        o17 = Node(('one two'.upper() * 3), ([52, 27, 59] * 1), -0.5)
        P('L49h', a1)
        v18 = len((list(map(len, o17.tag.split())) * 0))
    if (len({0}) % 2 == 0):
        v19 = ''
        v20 = dict({'b': 20, 'key': 22, 'z1': 34, 'a': 13})
    else:
        v21 = list(range(0, 2, 1))
        v22 = ('gamma'.strip())[0:100]
        P('L57h', a0)
        v22 = (v22)[-60:]
    if True:
        v23 = list(range(2, 5, 1))
        v24 = 54
        v25 = set(list({'key': 15, 'c': 10, 'a': 26}.values()))
        o26 = Node('zeta_1', [43, 15, 34], ((a1 % 1000.0) - float(v24)))
    elif ('WORLD'.startswith('ab cd') and (False or False)):
        v27 = [21, 40, -1, 4]
        v28 = dict({'a': 25, 'z1': 50})
        v28.pop('a', (a2 % 7) ** 0)
        o29 = Node('ab cd', ([x // 2 for x in range(5)])[:1], ((a0 % 100003) / 3))
    return (len('yy') / 10)

def f30(a0):
    v31 = (f"{(min(7.125, -0.5)):.2f}").startswith(a0)
    v32 = 72
    return a0

def g33(n):
    for i in range(n):
        if i % 2:
            yield i * 5
    yield -1

P('gen', list(g33(8)))
def mk34(step):
    n = 0
    def inc(k=1):
        nonlocal n
        n += step * k
        return n
    return inc

cl35 = mk34(4)
cl35()
P('clo', [cl35(), cl35(3)])
v36 = {k: abs(len(k) - 5) for k in ['dd']}
v37 = ((list(range(-3, 7, 3)) * 1) * 2)
v38 = str(((((-14 % 10007) * (60 % 10007)) % 10007) * ((0 // -1) % 10007)))
v39 = {10, 8}
v40 = sorted([x for x in ([35] + list(v37)) if x != 3])
o41 = Node((v38 + (v38 if True else v38)), list(v37), min(abs(10.0), -0.5))
P('mm_int_1', o41.m_int_1((95 | 62), abs(10)))
rm42 = 51
if rm42 in v40:
    v40.remove(rm42)
v39.add(-6 % 30)
if (f"{(45)}:{(40)}").startswith(v38):
    v40 += [(int(o41.count % 1000.0) - sum(list(v37)))]
    v40 = v40[-30:]
elif (min(113, 32) < (54 % 100003) < (75 + 2)):
    v43 = v38[2:]
else:
    v37.append(8)
    v37 = v37[-30:]
    c44 = 0
    while c44 < 6:
        c44 += 1
        P('obj', o41.items)
v38 += (v38[100:-2] if (50 in v39) else v38)
v38 = v38[-40:]
if (o41.count < o41.count):
    v45 = list({'a': 18, 'c': 26}.values())
    P('obj', o41.tag)
    v37 = v37[-30:]
    P('obj', o41.tag)
else:
    v40.append(-7)
    v40 = v40[-30:]
    v40 = ([-4, 51, 53, 31, 38, -1])[-30:]
    c46 = 0
    while c46 < 4:
        c46 += 1
        P('mm_bool_0', o41.m_bool_0(102, c46))
        v47 = (f11(float(c46)) in sorted(set(list(o41.items))))
        v39 |= (v39 | {14, 5, 2})
        v40.sort(key=lambda x: (x % 4, x))
v39 = v39 - v39
v48 = ((v38.title() == o41.tag.upper()) and (o41.tag.find('alpha') in list(range(-5, 15, 1))))
P('L137h', v36)
try:
    raise AppError(v38.replace('a', '-'))
except AppError as e49:
    print('caught', type(e49).__name__)
    P('msg', e49.args[0])
except Exception as e50:
    print('other')
else:
    print('noerr')
v51 = f"{((f11(-0.5, v38) % 7) ** 3):>6}"
try:
    raise AppError(v51.upper())
except AppError as e52:
    print('caught', type(e52).__name__)
    P('msg', e52.args[0])
P('L153h', v36)
c53 = 0
while c53 < 6:
    c53 += 1
    v36 = {a: b for a, b in v36.items() if True}
    v54 = str(((c53 >> (c53 & 7)) >> (o41.m_int_1(-12, c53) & 7)))
for i55 in range(4):
    for i56 in (list(range(-1, 18, 3)) + sorted(list(v40), reverse=True)):
        P('L161h', i55)
        v36.pop('c', (-16 % 7) ** 1)
        v57 = (str(min(i56, i56))).upper()
    try:
        raise AppError(str(c53))
    except AppError as e58:
        print('caught', type(e58).__name__)
        P('msg', e58.args[0])
    except Exception as e59:
        print('other')
    else:
        print('noerr')
    finally:
        print('fin')
    try:
        P('int', int('-3'))
    except ValueError as e60:
        print('caught', type(e60).__name__)
    finally:
        print('fin')
    v61 = ((((97 + c53) % 7) ** 3 % 10007) * ({'c': 21, 'b': 45, 'z1': 8, 'key': 47}.get('c', ((c53 % 10007) * (54 % 10007))) % 10007))
try:
    P('key', ({'a': 43, 'z1': 47})['a'])
except KeyError as e62:
    print('caught', type(e62).__name__)
    v39 = set(list(v37))
except Exception as e63:
    print('other')
else:
    print('noerr')
v64 = (len((list(v40))[100:1]) >> (((c53 % 7) ** 2 - c53) & 7))
v65 = float(((c53 % 2) if v51.startswith(o41.tag) else c53))
v40.sort(key=lambda x: (x % 4, x))
print('L194', round(v65, 4))
P('L194h', v65)
v36.update(v36)
if (v51 != f"{(c53)}:{(v64)}"):
    v51 += (v51 * 1).title()
    v51 = v51[-40:]
else:
    for i66, w67 in enumerate(list(v37)):
        P('L202h', i66)
        v65 += math.sin((v65 / (abs(o41.count) + 1.0)) % 100.0)
        v65 = v65 % 100000.0
        v68 = 63
    v39 = v39 - set(list(v40))
    P('obj', o41.items)
    v64 &= o41.m_int_1((c53 - c53), c53)
P('L209h', v37)
print('L210', v36)
P('L210h', v36)
P('L212h', v64)
v69 = str(o41.m_int_1(v64, v64))
v70 = (max(len(o41.tag), c53) % 10)
try:
    P('typ', v64 + [1])
except TypeError as e71:
    print('caught', type(e71).__name__)
for kk in list(v36.keys()):
    v36[kk] = v36[kk] % 1000 + 1
P('L221h', v37)
v40.sort()
try:
    P('idx', (list(v40))[0])
except IndexError as e72:
    print('caught', type(e72).__name__)
    v51 += (o41.tag + v51).strip()
    v51 = v51[-40:]
else:
    print('noerr')
finally:
    print('fin')
rm73 = len([abs(x - 5) for x in list(v40) if x != 3])
if rm73 in v37:
    v37.remove(rm73)
v65 -= o41.count
v65 = v65 % 100000.0
try:
    z74 = ((v64 % 10007) * (c53 % 10007)) % 3 - 1
    P('div', 10 // z74)
except ZeroDivisionError as e75:
    print('caught', type(e75).__name__)
else:
    print('noerr')
print('L245', v38)
P('L245h', v38)
print('L247', v48)
P('L247h', v48)
v69 = (v51)[-60:]
v76 = v36
try:
    z77 = ((v64 & 1023) << (v70 & 7)) % 3 - 1
    P('div', 10 // z77)
except ZeroDivisionError as e78:
    print('caught', type(e78).__name__)
else:
    print('noerr')
finally:
    print('fin')
print('L260', sorted(v39))
P('L260h', sorted(v39))
v79 = c53
P('L263h', v70)
P('L264h', v70)
P('L265h', v76)
v80 = repr(v38)
v36.update(dict(zip(['c', 'z1', 'b'], (list(v40) + [4, 1, 45, 9, 35, 29]))))
c81 = 0
while c81 < 1:
    c81 += 1
    v80 = (((''[1:1])[2:-2]).replace('a', '-'))[-60:]
    v82 = math.sin(float(min(c81, c53)) % 100.0)
    v40.append(-3)
    v40 = v40[-30:]
    v83 = (v80.strip()).strip()
P('L276h', v79)
c84 = 0
while c84 < 6:
    c84 += 1
    print('L280', v70)
    P('L280h', v70)
    for i85 in (v38.upper()).title():
        if v37:
            ix86 = ((v70 % 100003) % 13) % len(v37)
            v37[ix86] = (abs(v79) + min(c53, 38))
        if v40:
            ix87 = (((v64 & 1023) << (c84 & 7)) ^ (89 >> (c81 & 7))) % len(v40)
            v40[ix87] = (len(list(v40)) // 7)
        v88 = ((str(v79))[::-1] * 1)
        if v37:
            ix89 = f11(abs(v65)) % len(v37)
            v37[ix89] = (len(list(v40)) % 100003)
    if ((c53 / -4) > (o41.count / (abs(v65) + 1.0))):
        continue
    v70 += o41.tag.find(v69)
v39 |= {x % 5 for x in list(o41.items)}
v70 = len(list(v40))
for i90 in (v80[:3] + o41.tag.strip()):
    v39 = v39 - ({15, 6, 19} & {12})
    if ((o41.count >= v65) or (v70 in {13})):
        break
    for i91, w92 in sorted(v36.items()):
        v37.sort()
        v37 += [((len(list(v37)) % 10007) * (len(list(v37)) % 10007))]
        v37 = v37[-30:]
        v93 = 'Hello'.strip()
c94 = 0
while c94 < 5:
    c94 += 1
    v36['b'] = v36.get('b', 0) + 1
    if ((v70 // 10) in list(v40)):
        v37 = (list(v40))[-30:]
        v65 = (len(sorted(list(v40), reverse=True)) / 10)
        if (((c81 % 10007) * (v64 % 10007)) in (v39 - v39)):
            break
    elif (math.sin(o41.count % 100.0) < min(v65, 7.125)):
        v37 += [((-17 % 10007) * (v36.get('z1', v64) % 10007))]
        v37 = v37[-30:]
v95 = len(list(map(len, (v38[::-1]).split())))
v96 = o41.m_int_1(v70, f11(2.25, 0))
if v37:
    v37.pop(0)
P('L323h', v64)
v97 = v80.lower()
P('end_v36', v36)
P('end_v37', v37)
P('end_v38', v38)
P('end_v39', sorted(v39))
P('end_v40', v40)
P('end_v48', v48)
P('end_v51', v51)
P('end_c53', c53)
P('end_v64', v64)
P('end_v65', v65)
P('end_v69', v69)
P('end_v70', v70)
P('end_v76', v76)
P('end_v79', v79)
P('end_v80', v80)
P('end_c81', c81)
P('end_c84', c84)
P('end_c94', c94)
P('end_v95', v95)
P('end_v96', v96)
P('end_v97', v97)
print('CHK', chk)
