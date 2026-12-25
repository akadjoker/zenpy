# J66: `zip`, `enumerate`, `map`, `filter` e `reversed` preguiçosos (plano)

**Feito no ramo `j66-lazy`** (`3a76f10`, `cce6125`). As secções 1 a 6 são o plano como foi aceite; o que saiu diferente e as medidas estão na
secção 7.

## 1. Como é hoje

| Sítio (`libzen/src/`) | O que faz |
|---|---|
| `builtin_base.cpp:1727` `nat_enumerate`, `:1765` `nat_zip`, `:1814` `nat_map`, `:1865` `nat_filter`, `:2605` `nat_reversed` | andam por tudo e devolvem uma lista |
| `compiler_statements.cpp:5613` `builtin_zip_call_ahead` | `for ... in zip(...)` / `enumerate(...)` diretos (e em compreensões): `OP_ZIPNEXT`, preguiçoso e certo |
| `vm_dispatch.cpp:494` `VM::zip_next` | um passo do `OP_ZIPNEXT` sobre 3n registos: fontes, posições, itens |
| `vm_dispatch.cpp:409` `iter_step`, `:547` `iter_of`, `:624` `define_iterator` | o `iter(x)`: uma instância da classe nativa `iterator` (`iterator_class_`), campos `__iterable` e `__position` |

**O problema é maior do que o J66 dizia: `map`, `filter` e `reversed` também estão errados diretamente num `for`** (só `zip` e `enumerate` têm o
atalho). Todos sem erro:

| Programa | CPython | zen |
|---|---|---|
| `for x in map(f, [1, 2]): print("body", x)` (f escreve) | f 1, body 1, f 2, body 2 | f 1, f 2, body 1, body 2 |
| `for x in reversed(xs): print(x); xs[0] = 9` com `xs = [1, 2, 3]` | 3 2 9 | 3 2 1 |
| `for x in filter(odd, g()): break` | `g` dá 1 valor | `g` é gasto até ao fim (não acaba, se for infinito) |
| `any(map(f, [0, 1, 2]))` | f corre 2 vezes | f corre 3 vezes |
| `z = zip(a, b); list(z); list(z)` | a segunda é `[]` | a segunda repete tudo |
| `next(map(f, xs))` | o primeiro | `TypeError: 'array' object is not an iterator` |

## 2. O objeto proposto

**Reutilizar o que o `iter()` já usa: instâncias de classes nativas.** Sem tipo novo de objeto, sem opcode novo, sem mudar o `.zbc` (as cinco
funções ficam nos mesmos lugares globais), sem tocar em `memory.cpp` nem em `vm_execute.inl`. Um gerador (`ObjFiber`) seria pior: uma pilha por
objeto e uma troca de fibra por item.

- Cinco classes ao lado de `iterator`, feitas em `define_iterator`: `map`, `filter`, `zip`, `enumerate`, `reversed`, com `__iter__` e
  `__next__`. Três campos: os slots, a forma (qual das cinco, e `strict`) e a função.
- Os slots são uma lista escondida de 3n valores, **exatamente a que o `zip_next` já percorre**. O `zip` e o `enumerate` ficam a ser o `zip_next`;
  o `map` é o `zip_next` sem fazer o par, seguido da chamada; o `filter` repete com uma fonte até a função aceitar.
- O `zip_next` passa a receber n à parte: `ZIP_COUNT_MASK` só chega a 15, e `zip(*linhas)` tem centenas.
- `reversed`: a fonte e o índice que desce, lidos a cada passo (lista, e instância com `__len__` e `__getitem__`). De um `range`: outro `range`
  ao contrário num `iterator`, sem fazer a lista. De texto, tuplo e dict: a cópia de hoje, dentro de um `iterator`. Com `__reversed__`: o que ele der.
- O passo entra em **`iter_instance_next`**, logo no início, por comparação do `klass`; o `iter_step` passa a chegar lá em vez de ter o seu
  teste. Assim o `for`, o `next()`, o `OP_ZIPNEXT` e todos os nativos ganham-no de uma vez.
- `iter()` de cada argumento e os `TypeError` acontecem na chamada, como no CPython; o `strict` e os erros da função, no item. Depois de um erro
  da função, o iterador continua no item seguinte (a posição guarda-se antes de chamar). `StopIteration` dentro da função acaba o ciclo.

O que o torna seguro:

- **Coletor.** A instância marca os campos e a lista marca os slots: nada novo. Num `for` ou num `next()` o coletor não está parado, por isso
  o que fica vivo durante a chamada da função (o item do `filter`, os itens já lidos do `zip`) tem de estar nos slots e nunca só numa
  variável do C++. É a regra a verificar na revisão, e é o que o `gc-stress` apanha.
- **Pilha do C.** Um crivo com 200 `filter` uns dentro dos outros chama-se em cadeia: o passo testa `c_stack_low()` e dá `RecursionError`.
- **`vars(it)` mostra hoje os campos do `iterator`** (`{'__iterable': [1, 2], '__position': 0}`): com os slots à vista, um script podia encurtá-los.
  O `vars()` recusa estas classes (`TypeError`, como o CPython) e o passo confirma o tamanho da lista. `class A(type(iter([])))` também
  passa hoje; passa a ser recusado, como no CPython.

## 3. O que fica tão rápido como agora

| Forma | Como |
|---|---|
| `for ... in zip(...)` / `enumerate(...)`, e em compreensões | igual: o `OP_ZIPNEXT` não muda |
| `list` `tuple` `set` `dict` `sorted` `min` `max` `*x` `a, b = ...` sobre `map`/`filter`/`zip`/`enumerate` | o `py_collect` reconhece o iterador e corre o ciclo que hoje está em `nat_map`, `nat_zip`..., direto para o destino: a lista intermédia desaparece |
| `sum` `any` `all` `join` sobre os mesmos | o mesmo ciclo, no `for_each_item`, item a item |

O que fica mais caro (estimativa, a medir):

| Forma | Custo |
|---|---|
| Cada chamada | duas alocações (cerca de 100 bytes, mais 32 + 48 por fonte) em vez da lista: pesa em `a, b = map(int, s.split())` |
| `for x in map(f, xs)` / `filter` | 30 a 50 instruções por volta, ao lado de uma chamada de função em cada volta |
| `for x in reversed(xs)` | 25 a 40 instruções por volta; é o único caso sem uma chamada a esconder o custo. Sem a cópia da lista inteira |

Se o `for x in reversed(xs)` perder de forma visível, há saída sem opcode: o bit livre `0x40` no C do `OP_ZIPNEXT`. Só com a medida na mão, porque
muda o `.zbc`. **Nenhum programa da lista de medidas (`J53_bench/gate_list.txt`) usa qualquer destas cinco funções**: junto um programa
pequeno com as formas das duas tabelas, medido antes e depois.

Tamanho (estimativa): +1,5 a 2,5 KB no `zen`, já descontados os ciclos que saem dos cinco nativos. Limite que proponho: 3 KB.

## 4. O que muda para os scripts

| Hoje | Depois (como no CPython) |
|---|---|
| `len(map(...))`, `zip(...)[0]`, `reversed(x) + [y]`, `.append`, `json.dumps(map(...))` | `TypeError` / `AttributeError` |
| segunda passagem | vazia, **sem erro** |
| `print(map(...))` escreve a lista | `<map object>` |
| `map(...) == [...]`, `if zip(...)` com zero itens | `False`; sempre verdadeiro |
| `map(f, xs)` sozinho, só pelo efeito de `f` | não corre nada, **sem erro** |

Procurei pela árvore de sintaxe (não por texto) em 5 339 ficheiros `.py` diferentes: jogos do kinetix2d e do prisma3d, zenith, py3d, iGUI e os
seus projetos, zenDAW, LumenStudio, zengine e o zenpy. Usos fora de um `for` e que não vão logo para uma função que os gasta:

- **Jogos e ferramentas: nenhum depende da lista.** Ficam só dois ficheiros de `nullprotocol/tools` (`attach_cloth.py:32`, `optimize_model.py:36`), que
  passam um `map` ao `Vector` do Blender e correm no python3.
- Biblioteca empacotada: `collections.py:45`, `_builtin_bases.py:69,161,263` (`return reversed(...)`, dentro de `__reversed__`): continua certo.
- Testes: `302_zip_map_filter:14` (uma só passagem) e os `Lambda` de `171`, `302` e `310` (o erro continua a sair na chamada). Nenhum pede a lista.
  `for x in map(...)` só aparece em testes (`232`, `275`, `296`).
- Outros 121 ficheiros não passam no `ast` do CPython (sintaxe da zen ou erros de propósito): procurados por texto, nenhum.

Limites: a procura não segue uma variável por outra função nem vê um `map` guardado num campo (nenhum caso desses apareceu), e não cobre
scripts fora de `/media/projectos/projects/cpp`.

Do lado do C++, um nativo que só aceite uma lista deixava passar um `map(...)` e passa a recusá-lo. Os do interpretador já aceitam um `iter()`
(experimentei `extend`, `+=`, fatia, `join`, `*x`, `dict`, `in`, desempacotar). Os dos programas que usam a zen por dentro (kinetix2d, prisma3d, zenith)
**não os vi um a um**; nos scripts deles não há nenhum `map`, `zip`... passado diretamente a um nativo desses.

Diferenças que ficam, para o `docs/zenpy_python_compat.md` (o ponto de hoje sobre `zip` e `enumerate` sai):

- `for x in map(f, g()): break` não fecha logo o gerador `g()`: o `finally` dele espera pelo coletor (`drop_iterator`, `vm.cpp:2396`, só vê
  geradores diretos).
- Depois de acabar, um `zip` não volta a ler as fontes.
- `isinstance(x, map)` não se cobre: `map` continua a ser uma função.
- `d.items()`, `d.keys()` e `d.values()` continuam a fazer a lista (J66, secção 4): é outro trabalho.

## 5. Ordem e provas

1. O programa de medida, com os números de antes (nuvem, `points`).
2. As classes, o passo em `iter_instance_next`, o `zip_next` com n à parte e as cinco funções; o ciclo direto em `py_collect` e
   `for_each_item`; `vars()` e a classe base.
3. O teste `tests/<n>_lazy_iterators.py` (abaixo), as docs e o `CHANGELOG`. Em `tests/manual/gaps`, `map_eager_effects`, `map_lazy`, `map_twice`, `zip_exhaust`
   e `enumerate_live` diferem hoje do CPython e têm de ficar iguais (`reversed_live` já está).
4. Nuvem: `tests`, `sanitizers`, `gc-stress` (obrigatório aqui), `msvc`, `web`, `measure`, `size`, `algos` (`bead_sort` passa a igual).

Ficheiros: `vm_dispatch.cpp`, `vm.h`, `builtin_base.cpp`, `iter_steps.h`. **Os dois primeiros são do agente da VM**: ou ele os liberta, ou faz ele essa parte.

Decisões que peço: (a) avançar com as cinco de uma vez, que é o que proponho, porque partilham o mesmo passo; (b) quem mexe no `vm_dispatch.cpp`;
(c) aceitar o custo do `for x in reversed(xs)` até haver medida.

## 6. O teste

Saída tirada do `python3` 3.12. Uma diferença conhecida, que se ajusta: `iter([])` chama-se `list_iterator` no CPython e `iterator` na zen.

```python
# 1 interleaving
log = []
def f(x):
    log.append(("f", x)); return x
def g(n):
    for i in range(n):
        log.append(("g", i)); yield i
for x in map(f, [1, 2]): log.append(("body", x))
for x in filter(lambda v: v % 2, g(9)):
    log.append(("body", x)); break
print(log); log.clear()
print(any(map(f, [0, 1, 2])), next(map(f, g(3))), log)
# 2 live sources
s = [5, 4, 1]; r = []
for i, (a, b) in enumerate(zip(s, s[1:] + [1])):
    r.append((a, b))
    if i < 2: s[i + 1] = 4
print(r)
xs = [1, 2, 3]; r = []
for x in reversed(xs):
    r.append(x); xs[0] = 9
print(r)
xs = [1, 2, 3, 4]; r = []
for x in reversed(xs):
    r.append(x); xs.pop()
print(r)
e = enumerate(xs); z = zip(xs, "ab"); xs.append(7); print(list(e), list(z))
# 3 one pass
z = zip([1, 2], "ab"); print(list(z), list(z), next(z, None), iter(z) is z, bool(z))
z = zip([1, 2, 3], [1, 2, 3]); print(next(z), list(z))
it = iter(range(6)); print(list(zip(it, it)), list(zip(*[iter(range(6))] * 3)))
# 4 what is not there
for text in ("len(map(f, []))", "zip([1])[0]", "reversed([1]) + [2]", "enumerate([1])[0]"):
    try: print(eval(text))
    except TypeError as err: print("TypeError")
print(map(f, []) == [], [type(k).__name__ for k in (map(f, []), filter(f, []), zip(), enumerate([]), iter([]))])
# 5 errors come at the call, or at the item
for call in (lambda: map(f, 3), lambda: zip([], 3), lambda: enumerate(3), lambda: filter(f, 3), lambda: reversed({1}), lambda: enumerate([], "a")):
    try: call(); print("no error")
    except TypeError as err: print("TypeError")
m = map(int, ["1", "x", "3"]); r = []
while True:
    try: r.append(next(m))
    except ValueError: r.append("bad")
    except StopIteration: break
print(r)
def stop(x):
    if x == 2: raise StopIteration
    return x
print(list(map(stop, [1, 2, 3])))
z = zip([1, 2], [1], strict=True); print(next(z))
try: next(z)
except ValueError as err: print(err)
d = {1: 1, 2: 2}; z = zip(d, d); next(z); d[3] = 3
try: next(z)
except RuntimeError as err: print(err)
# 6 sources
rows = [[i, i + 1] for i in range(300)]; print([len(c) for c in zip(*rows)])
print(list(zip()), list(map(lambda *a: sum(a), [1, 2], (3, 4), range(9))), list(enumerate("ab", 5)), list(filter(None, [0, 1, "", "a"])))
print(list(reversed("abc")), list(reversed(range(1, 10, 3))), list(reversed({1: 0, 2: 0})), list(reversed((1, 2))))
a, b = map(int, "3 4".split()); print(a, b, max(map(len, ["a", "bcd"])), "-".join(map(str, [1, 2])), 4 in map(int, "345"))
print(dict(zip("ab", [1, 2])), sorted(zip([2, 1], "ab")), [*map(str, [1])], {**dict(zip("a", [1]))})
# 7 endless
from itertools import count, islice
print(list(islice(map(lambda x: x * x, count()), 4)), next(filter(lambda x: x > 5, count())), next(enumerate(count())))
# 8 many steps, garbage in between
t = 0
for i, s in enumerate(map(str, filter(lambda x: x % 3, map(lambda p: p[0] + p[1], zip(range(50000), range(50000)))))):
    t += i + len([s] * 5)
print(t)
# 9 filters inside filters
def primes():
    it = iter(range(2, 10 ** 6))
    while True:
        p = next(it); yield p
        it = filter(lambda x, p=p: x % p, it)
print(list(islice(primes(), 200))[-1])
```

```text
[('f', 1), ('body', 1), ('f', 2), ('body', 2), ('g', 0), ('g', 1), ('body', 1)]
True 0 [('f', 0), ('f', 1), ('g', 0), ('f', 0)]
[(5, 4), (4, 1), (4, 1)]
[3, 2, 9]
[4, 3, 2, 1]
[(0, 7)] [(7, 'a')]
[(1, 'a'), (2, 'b')] [] None True True
(1, 1) [(2, 2), (3, 3)]
[(0, 1), (2, 3), (4, 5)] [(0, 1, 2), (3, 4, 5)]
TypeError
TypeError
TypeError
TypeError
False ['map', 'filter', 'zip', 'enumerate', 'list_iterator']
TypeError
TypeError
TypeError
TypeError
TypeError
TypeError
[1, 'bad', 3]
[1]
(1, 1)
zip() argument 2 is shorter than argument 1
dictionary changed size during iteration
[300, 300]
[] [4, 7] [(5, 'a'), (6, 'b')] [1, 'a']
['c', 'b', 'a'] [7, 4, 1] [2, 1] [2, 1]
3 4 3 1-2 True
{'a': 1, 'b': 2} [(1, 'b'), (2, 'a')] ['1'] {'a': 1}
[0, 1, 4, 9] 6 (0, 0)
555694443
1223
```

## 7. Como ficou

- Como no plano: instâncias de cinco classes nativas, sem tipo novo, opcode ou mudança no `.zbc`. O teste é `tests/411_lazy_iterators.py`.
- As classes reconhecem-se por um `cpp_type_id` negativo (`VM::is_iterator`), e as cinco só se criam quando um script as usa: o arranque não paga.
- Além dos quatro ficheiros foram precisas linhas em `vm.cpp` (marcar as classes) e `builtin_exceptions.cpp` (`next()` no fim).
- O `filter` segura o item na pilha enquanto a função corre: se ela avançar o mesmo iterador, o item devolvido continua a ser o certo.
- `class A(type(iter([])))` não é recusado como o plano dizia; usar uma instância dela como iterador é que dá `TypeError` (antes lia memória ao acaso).
- `pow(9, 20)` é `OverflowError`, como `9 ** 20`.
- No `algos`: `bead_sort` igual. `problem_551` passa a parar em `10 ** 19` (inteiros longos, decisão) e não estava na tabela do J66. O `problem_024`
  continua a acabar com a memória: a lista das permutações é mesmo pedida pelo programa.

### Medidas

Nuvem, corrida `51730269219`, contra `dcb4866`. Instruções; os programas estão em `J61_bench` e não fazem mais nada:

| Programa | Primeira versão | Agora | |
|---|---|---|---|
| `lazy_drain` (`list(map())`, `dict(zip())`, `sum`, `join`...) | +31 % | +10 % | |
| `lazy_loop` (os cinco num `for`) | +19 % | +12 % | |
| `lazy_reversed` (`for x in reversed(xs)`) | +42 % | +23 % | 42 instruções por volta; o tempo não mudou de forma que se veja |
| `lazy_small` (`a, b = map(int, ...)`) | +40 % | +26 % | cerca de 430 por chamada: as duas alocações |

O segundo passo foi `iterator_drain` (uma só volta para tudo o que gasta o iterador inteiro) e um passo mais curto. O resto dos 47 programas fica
entre -0,9 % e +0,1 %.

Tamanho do código (`text`, `zen` normal): 1 153 942 na base, 1 154 897 com a primeira versão (+955 bytes, só esta mudança), 1 158 929 em `00e8845`.
O segundo passo e o `ed6dd09` da VM somam 2 764 bytes na mesma corrida e não os separei: os iteradores custam entre 1,0 e 3,7 KB (o limite era 3).
O ficheiro sem símbolos ficou igual (1 191 664), por causa do alinhamento das secções.

## 8. O ficheiro escrito e largado sem `close()`

`open(p, "w").write("data"); print(open(p).read())` dava `''`: o CPython fecha o ficheiro logo que ninguém o segura, a zen só quando o coletor passa,
com o texto ainda no buffer do C. Pior: com `open(p, "w")` duas vezes, o texto do primeiro caía mais tarde por cima do segundo.

- Cada VM tem a lista dos seus ficheiros com texto por entregar (`OpenFile`, em `builtin_file.cpp`): entra na primeira escrita, sai em `flush`,
  `close` ou na finalização. `zen_write_out_files` entrega-os e não custa nada com a lista vazia.
- Chamam-na: `open`, todo o `os` que recebe um caminho (por `path_argument`), `os.system`, `subprocess`, `io.*`, `image` e a leitura de módulos.
- `os.system` deixou o `fflush(nullptr)`, que tranca à vez todos os ficheiros do processo hospedeiro: agora só `stdout` e a lista.
- Um erro ao entregar o texto de outro ficheiro não sai na chamada inocente: fica guardado nesse ficheiro (`OpenFile::error`).
- Disco cheio: `flush()`, `close()` e o fim do `with` dão `OSError: [Errno 28] No space left on device`, como no CPython, e o ficheiro fica
  fechado. `write`, `writelines`, `seek` e `tell` também o dizem quando é neles que o texto se perde. Um ficheiro que o coletor fecha não diz nada.
  Depois de uma perda, `flush` e `close` repetem o erro até fechar, porque o C deita fora o que não conseguiu escrever (o CPython guarda e tenta
  de novo). Um pipe, que não se pode mover, não é erro. Um hospedeiro cujo `ZenIO` falhe sem pôr `errno` fica como estava: sem erro.
- `io.write`, `io.append` e `io.writebytes` (da zen, não do Python) continuam a não dizer que o disco encheu.
- Diferença que fica: um ficheiro **ainda aberto** também é entregue, onde o CPython guarda o texto até ao `flush()`.
- Não cobre um nativo do hospedeiro que abra o caminho por si, nem `http.download`.
- Teste: `tests/412_dropped_files.py`. `lib_file` contra `dcb4866`: +0,49 % de instruções (+0,08 % antes do disco cheio).
- Prova: corrida `51733170226` sobre `05dc6b3`; só falha `15-gc-skip-main` (`test_embedding`), que já falhava. O `zen` sem símbolos passou de
  1 191 664 para 1 195 760 bytes: a secção de código passou para a página seguinte (4 096).

## 9. Os programas que embebem a zenpy (só leitura)

Um `map`, `zip`, `filter`, `enumerate` ou `reversed` já não é lista: num nativo `is_array(v)` é falso e `is_instance(v)` é verdadeiro, com
`native_data` nulo. Cada projeto usa a sua própria cópia da zenpy, por isso nada disto muda enquanto a cópia não for atualizada.
O zenith não entra: usa a zenc. Juntei o py3d e o zenforms, que também embebem.

**Erro de memória: não encontrei nenhum.** Todos os `as_array(` dos nativos estão atrás de um `is_array` do mesmo valor. Quem lê `native_data` testa
primeiro se é nulo, e quem lê `fields` fá-lo em objetos que o próprio programa criou.

**Scripts que passam um destes objetos a um nativo do programa: não encontrei nenhum**, nem direto, nem por variável, nem como elemento de uma
lista, atributo ou argumento com nome. Vi a árvore de 5 393 ficheiros `.py` (sem repetidos) dos projetos e dos jogos; o que há é gasto na
linguagem (`for`, `list`, `dict`, `join`, `extend`...). `attach_cloth.py:32` e `optimize_model.py:36` (nullprotocol) dão um `map` ao `Vector` do Blender
e correm no python3. A procura só segue uma variável dentro da mesma função, e não vê um objeto devolvido por uma função e passado noutro ficheiro.

### Sem erro nenhum: os que convém mudar primeiro

Todos no kinetix2d, `scripting/src/ZenScriptComponent.cpp`:

| Linha | Nativo | O que acontece |
|---|---|---|
| 411 | `unpackPointArray`, usado por 3778 (oclusor), 4563 (linha), 5404 (polígono), 5811 e 5856 (colisores), 5908 (navegação) | os pontos ficam os antigos, sem aviso |
| 3975 | `animate(prop, valor, ...)` | o valor passa por `to_number`, que dá 0: anima para 0 |
| 7444 | `audio_preload` | não carrega nada e devolve 0 |

Isto já acontece com qualquer valor que não seja lista nem tuplo (uma `str`, um `set`), não só com os cinco. O conserto certo é dar `TypeError`.

### Recusam com um erro claro

| Projeto | Ficheiro | Linhas |
|---|---|---|
| prisma3d | `libprisma3d/src/prisma3d/script/ZenBindings.cpp` | 2873 (`load_threaded_get_status`), 3117 (listas de `Vec2`/`Vec3`) |
| py3d | `src/Script.cpp` | 55 (triângulos, posições) |
| animator | `src/script/ScriptHost.cpp` | 1061, 1357, 1561, 2354, 2374, 2447, 2452, 2477, 2623, 2646, 2664, 2977, 3010, 3165, 3329, 3597, 3924 |
| coco | `src/script/PluginArgs.cpp` | 29, 47, 244 (todas as listas dos plugins) |
| coco | `PluginHost.cpp`, `PluginMesh.cpp`, `PluginMeshOutline.cpp` | 360 e 422; 105; 32 e 421 |
| zenforms | `runtime/src/Script.cpp`, `Dialogs.cpp` | 81, 669, 696, 938; 50 |

Um script que hoje passe `zip(...)` a um destes passa a precisar de `list(zip(...))`. Fica certo assim: o próprio CPython recusa um iterador onde
uma extensão em C pede uma lista.
