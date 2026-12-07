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
    def __init__(self, items):
        self.items = list(items)
    def m_int_0(self, p0, p1):
        v1 = p1
        return max((p0 // -3), (-v1))
    def m_str_1(self):
        v2 = (({x % 5 for x in list(self.items)} | ({11, 7, 4, 4, 12} & {8, 16, 15, 9, 17})) - ({1} | set([-4, 37])))
        v3 = len(sorted({x % 5 for x in list(self.items)}))
        return ('a,b'.upper()).replace('a', '')

class Slot(Box):
    def __init__(self, items, y):
        super().__init__(items)
        self.y = y
    def m_str_0(self, p0):
        try:
            P('int', int('12'))
        except ValueError as e4:
            print('caught', type(e4).__name__)
        return (repr()).upper()
    def m_int_1(self, p0):
        o5 = Box(list(self.items))
        if self.items:
            self.items.pop(-1)
        return abs(self.y)
    def m_int_2(self):
        v6 = 'yy'
        return int(math.sqrt(abs(1.5) % 10000.0) % 1000.0)
    def __str__(self):
        return 'Slot' + str(self.y)
    def __eq__(self, o):
        return self.y == o.y
    def __lt__(self, o):
        return self.y < o.y

def f7(a0=None):
    if a0 is None:
        a0 = [1, 2]
    o8 = Box((list({'key': -5, 'c': -3, 'dd': 23}.values()) * 0))
    if False:
        v9 = set(sorted([x // 2 for x in range(0)], key=lambda x: (x % 3, -x)))
    elif ((80 >> (4 & 7)) in list({'c': 9}.values())):
        v10 = list(reversed([abs(x - 5) for x in list(a0) if x % 2 == 0]))
        v11 = f"{(2.25):.2f}"
        v12 = {k: len(k) % 7 for k in ['dd', 'c', 'key', 'a']}
    v13 = set(list(reversed((list(a0) * 2))))
    return True

def g14(n):
    for i in range(n):
        if i % 2:
            yield i * 1
    yield -1

P('gen', list(g14(0)))
def mk15(step):
    n = 0
    def inc(k=1):
        nonlocal n
        n += step * k
        return n
    return inc

cl16 = mk15(5)
cl16()
P('clo', [cl16(), cl16(3)])
v17 = (('yy' + 'a,b').title() * 2)
v18 = ({16, 10, 11} & (({15} - {9, 5, 11, 2, 17}) & ({4, 10} - {5, 18})))
v19 = (f"{((51 % 100003)):>6}" + (f"{(-9):>6}").strip())
v20 = {'c': 47}
v21 = list(range(4, 10, 3))
v22 = (~sum(sorted([14, 54, 48], key=lambda x: (x % 3, -x))))
v23 = dict(zip(['key', 'a', 'z1'], list(reversed([39, 56, 31, 52, 41, 12]))))
v23['key'] = len((list(v21) * 0))
for i24 in range(7):
    o25 = Box(list(reversed((list(v21) * 1))))
    if (-0.5 >= -0.5):
        break
P('L85h', v23)
print('L86', v23)
P('L86h', v23)
print('L88', v17)
P('L88h', v17)
for i26, w27 in enumerate(list(map(len, 'gamma'.split()))):
    v28 = dict({'c': 43, 'z1': 42})
    P('L92h', i26)
    if (v17.upper()).startswith(v19):
        v22 ^= (-10 // -4)
        print('L95', v19)
        P('L95h', v19)
        o29 = Slot([abs(x - 5) for x in list(reversed([28, 1, 14, 24, 20, 60])) if x % 2 == 0], 90)
        v30 = (({x % 5 for x in list(v21)} - {x % 5 for x in list(v21)}) & {x % 5 for x in sorted(list(o29.items))})
    else:
        print('L100', v17)
        P('L100h', v17)
        v31 = ('x' + v17).replace(' ', '').title()
        print('L103', v19)
        P('L103h', v19)
    v28 = {a: b for a, b in v28.items() if b % 2 == 0}
v32 = {x % 5 for x in list(range(-4, 8, 2))}
v32.discard(dict(v20).get('dd', (v22 & 32)) % 30)
try:
    raise AppError(v19.replace('a', 'XY'))
except AppError as e33:
    print('caught', type(e33).__name__)
    P('msg', e33.args[0])
    v23 = {a: b for a, b in v23.items() if len(a) > 1}
v34 = v22
print('L115', v20)
P('L115h', v20)
print('L117', sorted(v18))
P('L117h', sorted(v18))
P('L119h', v17)
print('L120', sorted(v32))
P('L120h', sorted(v32))
o35 = Box(list(v23.values()))
try:
    P('idx', (list(v21))[0])
except IndexError as e36:
    print('caught', type(e36).__name__)
print('L127', v19)
P('L127h', v19)
P('L129h', v17)
for i37 in range(3):
    v38 = ('zeta_1'.join([v17[::-1], (v19 * 0)])).title()
    v39 = v22
print('L133', v23)
P('L133h', v23)
v34 = (((len(v18) + abs(v22)) % 10007) * ((v22 >> (((v22 % 10007) * (21 % 10007)) & 7)) % 10007))
P('L136h', v34)
v21.sort()
if (v19 == (v19 + v19)):
    v40 = (not False)
    v21.insert(1, min(89, len(list(v21))))
    v21 = v21[-30:]
else:
    if (not (v22 != v22)):
        P('mm_int_0', o35.m_int_0({'b': 38, 'key': 38}.get('b', v34), ((v22 % 10007) * (v34 % 10007))))
        if 'b' in v23:
            del v23['b']
        v19 = (str(len((list(v21) + list(v21)))))[-60:]
    else:
        v21.sort(key=lambda x: (x % 4, x))
        v23 = dict(v23)
        v41 = ((v19.lower())[::-1]).startswith(v19)
print('L152', v22)
P('L152h', v22)
v34 ^= v22
print('L155', v34)
P('L155h', v34)
v23.update({k: abs(len(k) - 5) for k in ['c']})
if True:
    for i42 in (repr(v19.strip())):
        v22 //= -1
        print('L161', v34)
        P('L161h', v34)
    v21.extend((list(v21) + list(range(2, 10, 3))))
    v21 = v21[-30:]
    c43 = 0
    while c43 < 6:
        c43 += 1
        o44 = Box(sorted((v32 | v32)))
        P('obj', o35.items)
        v45 = v17.upper()
    if v21:
        ix46 = len(sorted(list(v21))) % len(v21)
        v21[ix46] = ((v34 if False else v22) >> (min(v34, v34) & 7))
print('L174', v23)
P('L174h', v23)
o47 = Slot(sorted((v18 & v32)), sum(list(v21)))
for i48, w49 in enumerate(([-5] * 1)):
    if ((100.5 >= 2.25) or True):
        v22 -= ((23 % 7) ** 3 >> (((89 % 10007) * (w49 % 10007)) & 7))
        v50 = ('Hello'.find('WORLD') | ((v22 if True else 46) % 100003))
        o51 = Slot(sorted((list(v21))[0:0]), (~(v34 % 100003)))
    elif False:
        v21.insert(1, ((20 % 100003) // -4))
        v21 = v21[-30:]
        v23.pop('dd', v22)
        v52 = ((min(v34, (v22 % 13)) % 10007) * ((i48 // -4) % 10007))
    c53 = 0
    while c53 < 2:
        c53 += 1
        v32.discard(o35.m_int_0(min(v34, v34), (w49 // 5)) % 30)
c54 = 0
while c54 < 1:
    c54 += 1
    print('L194', c54)
    P('L194h', c54)
    c55 = 0
    while c55 < 1:
        c55 += 1
        rm56 = int((100.5 + 100.5) % 1000.0)
        if rm56 in v21:
            v21.remove(rm56)
        v57 = min(((o47.y % 100003) / -3), math.sin(min(7.125, 10.0) % 100.0))
    v58 = repr(f"{(round(-0.5 % 1000.0, 1)):.2f}")
    v21.sort(key=lambda x: (x % 4, x))
v59 = ((v17.lower())[0:0]).title()
P('L206h', v22)
v23.setdefault('a', 0)
v23['a'] += (v34 // 3)
v23['dd'] = v23.get('dd', 0) + 1
try:
    P('int', int('4.5'))
except ValueError as e60:
    print('caught', type(e60).__name__)
    v23['dd'] = (~((o47.y & 1023) << (c54 & 7)))
except Exception as e61:
    print('other')
v22 ^= len(sorted(list(v21)))
print('L218', v20)
P('L218h', v20)
P('mm_str_0', o47.m_str_0(len(list(v21))))
P('mm_str_1', o47.m_str_1())
v19 += (v17[-1:3]).replace('l', '')
v19 = v19[-40:]
v23['z1'] = v23.get('z1', 0) + 1
v62 = ((math.sin(2.25 % 100.0) - (100.5 + 0.1)) + round(round(1.5 % 1000.0, 3) % 1000.0, 1))
try:
    P('key', ({'z1': 21, 'key': 41, 'b': 19, 'c': -1})['key'])
except KeyError as e63:
    print('caught', type(e63).__name__)
except Exception as e64:
    print('other')
finally:
    print('fin')
v65 = f"{(len((v59 if True else v59))):>6}"
v34 //= -4
if True:
    rm66 = 44
    if rm66 in v21:
        v21.remove(rm66)
else:
    v21.append(dict({'dd': 13, 'c': 45}).get('dd', v34))
    v21 = v21[-30:]
v21 += [len(list(reversed(list(v21))))]
v21 = v21[-30:]
P('L245h', v59)
v21 = (sorted(list(reversed((list(v21) * 1)))))[-30:]
P('L247h', v65)
v67 = str(min(len(list(v21)), len(v19)))
P('L249h', v59)
if v21:
    v21.pop(0)
v34 = c54
v34 ^= min(((v22 & 1023) << (c54 & 7)), (22 >> (c54 & 7)))
P('end_v17', v17)
P('end_v18', sorted(v18))
P('end_v19', v19)
P('end_v20', v20)
P('end_v21', v21)
P('end_v22', v22)
P('end_v23', v23)
P('end_v32', sorted(v32))
P('end_v34', v34)
P('end_c54', c54)
P('end_v59', v59)
P('end_v62', v62)
P('end_v65', v65)
P('end_v67', v67)
print('CHK', chk)
