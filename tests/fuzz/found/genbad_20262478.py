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
    def __init__(self, kind, name):
        self.kind = kind
        self.name = name
    def m_int_0(self, p0, p1):
        if (min(p1, p1) < (~95) < (p1 // 2)):
            v1 = p0
            v2 = [47, -1, 9, 39]
        elif ((p1 / 7) > round(p0 % 1000.0, 1)):
            v3 = (({x % 5 for x in [40]} & ({12, 9, 13, 11, 13} - {16, 18, 19})) | set([48, 51]))
            v4 = list(range(1, 18, 2))
            v5 = sorted(sorted((v3 & v3)), reverse=True)
            v6 = {'dd': 29}
        v7 = dict(zip(['dd', 'a', 'z1'], (([18, 47, 22] + [23, 50, 53, 19, 19, 37]) + ([0, 48, -1] + [54, -5, -2, 41, 5, 39]))))
        return abs((p1 + p1))
    def m_float_1(self, p0, p1):
        v8 = f"{(29)}:{(abs(97))}"
        for i9, w10 in enumerate((list(range(-4, 6, 1)) * 0)):
            v11 = {k: len(k) // 2 for k in ['dd']}
            o12 = Node(f"{((i9 % 3))}:{(w10)}", f"{((i9 // -3))}:{(self.kind.find('a,b'))}")
            P('L26h', p0)
        return math.sqrt(abs((-0.5 % 1000.0)) % 10000.0)
    def __str__(self):
        return 'Node' + str(0)

class Rule(Node):
    def __init__(self, kind, name, y):
        super().__init__(kind, name)
        self.y = y
    def m_int_0(self):
        v13 = dict(dict(zip(['b', 'a', 'dd'], ([32, 22])[1:-1])))
        o14 = Rule(self.name, repr(f"{(10.0):.2f}"), abs(sum([56, -1, 31, 18, 6])))
        return o14.m_int_0((1.5 / (abs(1.5) + 1.0)), len([36]))
    def __str__(self):
        return 'Rule' + str(self.y)
    def __eq__(self, o):
        return self.y == o.y
    def __lt__(self, o):
        return self.y < o.y

class Item:
    def __init__(self, vals, pos):
        self.vals = list(vals)
        self.pos = pos
    def m_int_0(self, p0):
        o15 = Item(list(self.vals), ((self.pos / (abs(0.5) + 1.0)) - round(self.pos % 1000.0, 3)))
        return int((self.pos - self.pos) % 1000.0)
    def m_int_1(self, p0, p1):
        v16 = (76 % 2 == 0)
        return ((max(104, p1) & 1023) << (p1 & 7))
    def m_bool_2(self):
        v17 = list(reversed(list(reversed(list(self.vals)))))
        v18 = (str(len(f"{(76):>6}")) + ':' + str(sum(list(range(4, 15, 1)))))
        return ('c' in dict({'z1': 21, 'a': 29, 'key': -4, 'c': 28}))
    def __str__(self):
        return 'Item' + str(0)

def f19(a0):
    v20 = len((repr('yy')).strip())
    return {'key': 25, 'a': 7, 'z1': 23}

def f21(a0, a1=None):
    if a1 is None:
        a1 = [1, 2]
    v22 = sorted(sorted(sorted([59, 26, 23, 36])), reverse=True)
    return max('Hello'.find('alpha'), ((66 & 1023) << (a0 & 7)))

def f23(a0, a1):
    v24 = set(list(reversed(list(map(len, 'yy'.split())))))
    return {'dd': 15, 'b': 49, 'a': 15}

def g25(n):
    for i in range(n):
        if i % 3:
            yield i * 2
    yield -1

P('gen', list(g25(4)))
def mk26(step):
    n = 0
    def inc(k=1):
        nonlocal n
        n += step * k
        return n
    return inc

cl27 = mk26(5)
cl27()
P('clo', [cl27(), cl27(3)])
def rec28(n):
    return 1 if n <= 1 else (n % 5 + rec28(n - 1) + rec28(n - 2)) % 100003

P('rec', rec28(10))
v29 = ('b' in {'c': 45})
v30 = [x * 2 for x in range(2)]
v31 = [51, 40, 40, 44]
v32 = max(len(list({'dd': -5, 'z1': 4}.values())), ((92 ^ 20) - 84))
v33 = v32
o34 = Node(f"{((v32 if False else 31))}:{(v33)}", 'one two')
o35 = Rule(f"{(sum([27, 7, 49])):>6}", (o34.name[-2:100] if (v32 in list(v30)) else 'beta'), max((39 - v32), (v32 if v29 else 114)))
o36 = Item(sorted({4, 14}), (10.0 - (7.125 % 1000.0)))
c37 = 0
while c37 < 3:
    c37 += 1
    v38 = dict(zip(['key', 'z1', 'dd'], list(o36.vals)))
P('L111h', v33)
for i39 in (o35.kind[3:1] + f"{(-3.75):.2f}"):
    v40 = list(v30)
    o41 = Item(sorted(list(v40)), min(min(-0.5, 0.5), 7.125))
    v42 = dict(f23(o35.m_int_0(), v32))
    v32 = c37
v43 = (list(v31) + list({k: len(k) for k in ['z1', 'b', 'dd', 'c']}.values()))
try:
    P('idx', (sorted({5, 16, 19, 2}))[5])
except IndexError as e44:
    print('caught', type(e44).__name__)
    v45 = (((sum(list(v30)) & 1023) << (v33 & 7)) % 100003)
except Exception as e46:
    print('other')
print('L125', v30)
P('L125h', v30)
v47 = ({1} | (({0, 6, 17, 10} | {14, 2, 7}) & ({9, 8, 8} & {20})))
v48 = repr('yy'.join([o34.kind.title(), o35.name[2:3]]))
v49 = f"{(math.sqrt(abs(abs(o36.pos)) % 10000.0)):.2f}"
if (v49[-1:3]).startswith(o34.kind):
    if v29:
        v50 = (str(f21(v32))).upper()
    v51 = sorted({x % 5 for x in list(v30)})
    v32 &= v48.title().find(v49)
    P('L135h', v32)
elif (((c37 % 10007) * (v32 % 10007)) in (list(v43))[-2:2]):
    if ((o35.y & -15) in v47):
        v32 |= (c37 % 7) ** 0
        v52 = {'b': -1, 'dd': 22}
        v52['a'] = len(list(v43))
        v53 = f"{(abs(math.sqrt(abs(o36.pos) % 10000.0))):.2f}"
    else:
        v54 = list(v30)
        v48 += 'yy'
        v48 = v48[-40:]
    c55 = 0
    while c55 < 2:
        c55 += 1
        v47.discard((max(o35.y, c37) % 10) % 30)
        v47 = v47 - {x % 5 for x in list(v31)}
        v56 = ({'z1': -4, 'a': 35, 'key': 47}.get('dd', f21(119, list(v30))) >> (c55 & 7))
        v57 = (v49.replace(' ', 'XY') if (not True) else v49.strip()).title()
    v58 = {'key': 19, 'c': 10, 'z1': 25}
elif ({'c': 18, 'z1': 40, 'b': 41}.get('dd', v33) % 2 == 0):
    v59 = ((len(v47) // 2) / -4)
v60 = (v32 % 7) ** 0
v47.add(len((list(v31))[3:1]) % 30)
for i61, w62 in enumerate(list(v30)):
    if (not (i61 > o35.y)):
        print('L160', v29)
        P('L160h', v29)
        v63 = dict(zip(['z1', 'dd', 'a'], ([35] * 0)))
        v64 = (str(((67 % 10007) * (107 % 10007))) if (len({14, 18, 0}) in set(list(o36.vals))) else f"{(float(108)):.2f}")
        v65 = ((v49.strip())[::-1] if (len(list(v31)) in (v47 | v47)) else f"{(o36.pos):.2f}")
    elif ((v60 >> (v32 & 7)) in [-x for x in range(1)]):
        v66 = len(list(v30))
        v67 = dict(zip(['c', 'a', 'key'], [x for x in list(map(len, v49.split())) if x != 3]))
    elif (f21(104, list(v43)) in {7, 1}):
        v68 = list(v30)
        o69 = Rule(v49.replace('e', '-'), o35.name.title(), (((i61 % 7) ** 0 % 10007) * (v49.find(o35.name) % 10007)))
        v68.append(v33)
        v68 = v68[-30:]
    elif v29:
        v70 = 0.1
        v71 = {'dd': 12, 'a': 9, 'b': 50, 'key': 42}
        v72 = sorted(set(list(o36.vals)))
    if (69 < (64 - w62) < v48.find(o34.name)):
        v73 = sorted({11, 0, 0, 1})
        v73.sort(key=lambda x: (x % 4, x))
        v74 = ((v49[::-1]).title() if False else o35.kind)
    elif (v49[::-1] != f"{(21)}:{(v33)}"):
        v75 = {x % 5 for x in [abs(x - 5) for x in sorted(list(v31)) if x > 10]}
        o76 = Node((str(v33) * 3), (o35.kind.replace('e', '')).title())
    elif v29:
        v77 = f23(len(list(v30)), (len(list(o36.vals)) - (61 - v60)))
        P('mm_int_0', o34.m_int_0(-0.5, f21(i61, list(v30))))
        v78 = len(list(v30))
        v48 = (((f"{(v60):>6}").replace('e', '-') if (True or (w62 in {5, 18})) else repr(v49.upper())))[-60:]
for i79 in range(8):
    P('mm_float_1', o35.m_float_1(abs(100.5), (o36.pos / (abs(o36.pos) + 1.0))))
    print('L191', v60)
    P('L191h', v60)
    c80 = 0
    while c80 < 5:
        c80 += 1
        v81 = {'a': 4, 'b': 4}
        v82 = True
        v47.add(f21(20, [11, 47, 23, 55, -4, 22]) % 30)
        v83 = ((((o35.y + c37) & len(list(v31))) % 10007) * (abs(c37) % 10007))
    print('L200', sorted(v47))
    P('L200h', sorted(v47))
v84 = (v49 if (not v29) else v49.upper()).find(v48)
P('obj', o34.kind)
v49 = (v49)[-60:]
print('L205', v60)
P('L205h', v60)
v85 = {'key': 24, 'c': 16, 'a': 3}
print('L208', v84)
P('L208h', v84)
P('mm_float_1', o35.m_float_1((o36.pos + 100.5), ((0.5 % 100.0) * (o36.pos % 100.0))))
v86 = v85
print('L212', v43)
P('L212h', v43)
v87 = [x * 2 for x in list(map(len, (f"{(o36.pos):.2f}").split())) if x != 3]
P('L215h', v49)
v85 = dict({k: abs(len(k) - 5) for k in ['b', 'dd', 'a', 'z1']})
P('mm_float_1', o34.m_float_1(abs(o36.pos), (o36.pos - o36.pos)))
try:
    P('int', int(' 7 '))
except ValueError as e88:
    print('caught', type(e88).__name__)
except Exception as e89:
    print('other')
finally:
    print('fin')
print('L226', v32)
P('L226h', v32)
try:
    P('int', int(' 7 '))
except ValueError as e90:
    print('caught', type(e90).__name__)
    if (sum(list(o36.vals)) % 2 == 0):
        v91 = (f"{((0.5 / (abs(10.0) + 1.0))):.2f}" * 3)
        if v87:
            v87.pop(0)
P('L236h', c37)
if (len({2, 4, 7}) in set(list(v31))):
    v92 = set(list(map(len, o34.name.split())))
    v49 = (f"{((v60 % 7) ** 3)}:{(v84)}")[-60:]
else:
    if v29:
        v48 = (o34.kind)[-60:]
        v49 += str('ab cd'.find(v49))
        v49 = v49[-40:]
        v84 = (v84 % 10007) * 2
        P('obj', o36.vals)
    elif True:
        o93 = Rule((v48[::-1]).strip(), (repr(o35.name) * 2), o35.y)
        v86.update({'key': 31, 'z1': 10})
    else:
        v85.update({'a': 0, 'c': 22, 'z1': 43})
        P('obj', o35.y)
        for kk in list(v86.keys()):
            v86[kk] = v86[kk] % 1000 + 1
        v87 = v87[-30:]
print('L256', v60)
P('L256h', v60)
for i94, w95 in zip(list(v30), list(reversed(sorted({2, 17})))):
    v87.append(v60)
    v87 = v87[-30:]
P('obj', o34.kind)
v47 = v47 | v47
c96 = 0
while c96 < 6:
    c96 += 1
    v47.discard(((52 % 100003) % 100003) % 30)
o97 = Item(sorted(set(list(v30))), (((o36.pos % 100.0) * (o36.pos % 100.0)) + o36.pos))
P('L268h', v86)
o98 = Rule((f"{(10.0):.2f}").title(), (repr(v48) + 'alpha'), abs(int(0.5 % 1000.0)))
for i99, w100 in sorted(dict(zip(['key', 'dd', 'a'], ([24, 39, 13, 16, 36, 43] + list(v43)))).items()):
    c101 = 0
    while c101 < 3:
        c101 += 1
        if (not (i99 == v49)):
            continue
        v102 = (((o98.y % 100003) if (c37 < w100 < c96) else 55) if ('b' in v85) else len([abs(x - 5) for x in range(1)]))
        print('L277', v48)
        P('L277h', v48)
        v87 += [len('gamma'.replace('e', ''))]
        v87 = v87[-30:]
v48 += (v49 + v48)
v48 = v48[-40:]
v48 += (f"{(o36.pos):.2f}").strip()
v48 = v48[-40:]
v60 |= sum(([28, -2] + list(v31)))
v103 = f21(sum(list(map(len, v48.split()))))
P('L287h', v85)
v104 = (v48 + v48.replace(' ', '')).strip()
P('L289h', v85)
P('end_v29', v29)
P('end_v30', v30)
P('end_v31', v31)
P('end_v32', v32)
P('end_v33', v33)
P('end_c37', c37)
P('end_v43', v43)
P('end_v47', sorted(v47))
P('end_v48', v48)
P('end_v49', v49)
P('end_v60', v60)
P('end_v84', v84)
P('end_v85', v85)
P('end_v86', v86)
P('end_v87', v87)
P('end_c96', c96)
P('end_v103', v103)
P('end_v104', v104)
print('CHK', chk)
