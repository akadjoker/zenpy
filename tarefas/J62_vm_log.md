# J62, lado da VM e do compilador (2026-12-24/25): registo

Nada foi compilado nesta máquina: sintaxe com `tools/check_syntax.sh`, o resto na nuvem com `tools/cloud_check.sh j62-lacunas 09a5547 tests vm`
(testes, ASAN+UBSAN, recolha forçada, instruções contra 09a5547 com o clang dos releases). Os valores esperados dos testes vêm do
python3 3.12. Para um `git bisect`: 13c09e0, 77d5170 e ce88eb2 não compilam (`git bisect skip`).

| ponto | o que mudou | onde | commits |
|---|---|---|---|
| A1 A3 A5 A6 A8 A9 A11 | `return` em `__init__`, classe dentro de método, `n += 1` sem valor (`UnboundLocalError`), itens a mais, chaves por valor, `__delitem__`, slices em objetos, nomes em funções decoradas | `compiler*.cpp`, `vm_cold.inl` | 77d5170 bb62e33 c14d6ba c2140cf |
| A2 | `collect()` debaixo de uma função nativa não liberta o que ela constrói | `memory.cpp` | 77d5170 |
| A12 | teste de `debug_frame_line`; `debug_set_local` | `debug.cpp` | 9b5b013 |
| B1 | `@property`, `setter`, decoradores próprios em métodos: resolvidos no ramo em que o campo não existe | `vm_cold.inl` | 77d5170 6cb0016 |
| B2 B3 | geradores em qualquer sítio, `yield from`, `send`, `throw`, `close`, `StopIteration.value` | `vm.cpp`, `vm_cold.inl` | 438a7cd 65e00a5 81e988d f03f68c |
| B4 B6 B7 | `f(*a, *b)`, `[*a]`, `{**d}`, só por nome, `xs[a:b] = ys`, `else` nos ciclos, nomes usados antes de atribuídos | `compiler_expressions.cpp`, `compiler_statements.cpp` | bb62e33 e69d9af |
| B5 | `obj()` por `__call__`, em qualquer chamada | `prepare_call` | 77d5170 |
| B8 | `match` com estrela, dicionários, classes e `as`; palavras-chave que só o são no sítio delas | `compiler_statements.cpp` | bb62e33 81e988d |
| B9 | métodos dos tipos como valores, uniões e índices de tipos, `a @ b`, `__index__`, `__doc__`, `__bases__`, `__mro__` | `builtin_methods.cpp`, `vm_dispatch.cpp` | 438a7cd 5c9d77e |
| módulos | `abc typing enum contextlib dataclasses errno`, `io.StringIO` | `libzen/stdlib/`, `builtin_io.cpp` | a684885 65e00a5 67b726e 5c9d77e eda8796 |
| `with` | `__exit__` recebe a exceção e pode pará-la | `compiler_statements.cpp` | 5c9d77e |
| inteiros | `(a * b + c) % m` e `(h * p) & mask` certos quando só o produto passa 64 bits; o módulo pode ser `2 ** 62` | `wide_product` | 5fc53b0 e69d9af 225b38e |
| D | mensagens da secção (c) do J63 | vários | 07cc436 bea6b4d |

## Velocidade

- O que falha sai de `execute()` para funções frias (`cold_op`, `prepare_call`, `wide_product`); o caminho que já existia não ganhou testes.
- O ciclo salta por uma cópia da tabela no início da VM (`dispatch_`, 67b726e): o endereço dela é `this`, um registo para as duas coisas.
- `libzen/CMakeLists.txt`: `-large-interval-freq-threshold=1000000` só em `vm_dispatch.cpp` e só com clang (5c9d77e). É um limite interno do
  LLVM: se um clang novo deixar de o conhecer, o build falha aí com «unknown argument» e basta tirar a linha.

## Decisões delegadas (cada uma num commit)

| decisão | commit | custo | o que muda | programas do repo que mudam |
|---|---|---|---|---|
| `readlines()` guarda o `"\n"` | c44ae72 | 0 | `open(p).readlines()` | nenhum |
| `d[k]` em falta é `KeyError` | 5ca6c16 | 0 (ramo de falha) | quem contava com `None` usa `d.get(k)` | os testes que verificavam o `None` |
| tuplo escrito como tuplo | 2e13514 | 0 instruções (medido isolado) | `repr`, `str`, `type`, `isinstance`; `+`, `*` e fatias guardam o tipo; `t += u` faz outro | só a impressão |
| variável de classe partilhada | e82dfec | 0 instruções (medido isolado) | só os nomes que o ficheiro escreve pela classe (`Conta.total += 1`, `cls.n = 0`); antes era erro de compilação | nenhum |

Um tuplo continua a ser uma lista para o resto: `==` com uma lista igual dá `True`, `append` não falha. Uma variável de classe escrita
pela classe **noutro ficheiro** continua a ser um `AttributeError` claro. Ambas estão em `docs/zenpy_python_compat.md`.

Procura nos scripts dos projetos (cerca de 2770 `.py`, só por leitura): nenhum conta com o comportamento antigo. O `replay_scripts.py` da
FILA **não está neste disco**, por isso esses scripts não foram corridos.

## Segunda parte

| ponto | onde | commit |
|---|---|---|
| `type(x) is int`, uniões, testes 267-279: atributos de funções, `__new__`, `__init_subclass__`, `del` de nomes, `__dict__`, `class P(NamedTuple)`, mensagens de argumentos | `vm_dispatch.cpp`, `compiler*.cpp`, `dataclass_source.cpp` | 8278611 2b2d539 935e282 |
| `m[:, 1:]` (280); `@f.register` pela anotação (281); `class C(dict)`, `(list)`, `(tuple)` com `__missing__` (282) | `vm_cold.inl`, `stdlib/_builtin_bases.py` | ec327b2 |
| `Flag`, `IntFlag`, `StrEnum`, `class C(str, Enum)` (283): o `enum.py` entrou em 20cb830, o resto (a VM) em ec327b2 | `enum.py`, `finish_enum` | 20cb830 ec327b2 |
| `Stack[int]()` (284), `__getattr__` (285), `class P(namedtuple(...))`, palavras-chave na classe, `iter(f, fim)`, `UserDict`, `ascii` (286), classe dentro de classe (287) | `compiler_statements.cpp`, `vm_cold.inl` | ec327b2 |
| `obj.prop.x = v`, `obj[k].x = v`, `Cls.cfg.x = v` já não voltam a guardar o objeto (dava "has no setter" ou chamava o setter); `super().__repr__()` sem classe de base; `object.__setattr__` (288) | `OP_SETFIELD_BACK`, `OP_SETINDEX_BACK` | ec327b2 |
| anotações de qualquer forma, `lambda _:`, `f"{a, b}"`, `is` antes de `==` nas dataclasses (289) | `compiler_statements.cpp` | ec327b2 |
| **`"a" + 1`, `"a" + None`, `"a" + obj` são `TypeError`** sem `set_strict`; `Cls.nome(...)` de uma variável de classe que se pode chamar (290) | `add_error`, `relay_field_call` | ec327b2 |

`"a" + 1`: custo 0 (ramo de falha; o ramo que juntava saiu). Muda os scripts que juntavam texto com outra coisa; no repo eram os testes 54, 80
e um caso do `test_embedding`, que verificavam a junção e agora verificam o erro. `set_strict` ficou sem efeito próprio neste ponto.

Os `OP_SETFIELD_BACK` e `OP_SETINDEX_BACK` partilham os rótulos de `OP_SETFIELD` e `OP_SETINDEX`: só os ramos de falha os distinguem. O `.zbc`
continua na versão 26 porque ela ainda não saiu; um `.zbc` feito hoje por um binário anterior a ec327b2 convém fazê-lo de novo.

## O que falta, com o motivo

- Biblioteca ou fora do que se pediu: `bytes`, inteiros com mais de 64 bits, `globals()`/`locals()`/`eval` com nomes, `exec`, `__import__`, duas
  classes de base, metaclasses, descritores, `__setattr__` na classe, `class C(int)`/`(str)`, `x = property(f)`, `traceback`, `decimal`, `cmath`, `unittest`.
- `cached_property` em `__dict__`: não é trivial. O valor teria de ser um campo com o nome da propriedade e a propriedade ganha sempre ao campo.
- `n.__str__()`, `xs.__len__()` em valores dos tipos base; `f.__annotations__`; `finally` de um gerador abandonado com `break`; argumento posicional
  dado a um parâmetro só por nome não é recusado; `__slots__` não recusa nomes; `enumerate(zip(xs, ys))` lê as listas à partida.
- `sys.maxsize - (-1)` dá a volta em silêncio (`greedy_methods/smallest_range.py` dá um valor errado): só com o teste de 1 % em `+` e `-`.

## Medição final (corrida 51698998322, commit ec327b2, contra 09a5547)

Testes 411 de 411, sanitizers, recolha forçada e `measure` verdes. `natural2/*.first.py` 8 de 8, `natural3` 9 de 10 (falta n08, `cached_property`),
TheAlgorithms 798 iguais de 898 com referência. Instruções: nenhum programa acima de +1 % (pior `vec_math_class` +0,84 %, depois `closures` +0,72 %,
`call_m_void` +0,34 %, `vec_math` +0,29 %), média -3,4 % em 36; `lib_re`, `lib_compile` e `lib_random` ficam de fora porque o 09a5547 não
os corre. Memória: `objs` 53,8 MB (era 51,3), `strings_many` 6,2 (5,9), `bigheap` 106,1 (102,6).

## Risco, do maior para o menor

1. ec327b2 é grande e junta vários pontos. O que mais mexe: `obj.prop.x = v` (um host cujo getter nativo devolve uma cópia continua a receber o setter;
   um getter **de script** que devolva uma cópia deixou de o receber, como no Python) e `"a" + 1`.
2. `class C(dict)`: o objeto tem o dicionário em `_held_`; uma função nativa de um host que peça um dicionário não o aceita.
3. `with`/`__exit__`, `KeyError`, tuplos e variáveis de classe partilhadas mudam o que scripts antigos veem.
4. A opção do clang em `vm_dispatch.cpp` e a tabela de saltos no início da VM.
5. `dataclass_source.cpp` reescreve o texto antes de compilar.

Entre commits: c2140cf levou ficheiros do agente dos módulos, 20cb830 levou o meu `enum.py`. HEAD entre 20cb830 e ec327b2 tinha testes vermelhos
(253, 352) por causa disso.

## Para correr amanhã

```
tools/cloud_check.sh j62-lacunas 09a5547 tests,sanitizers,gc-stress,measure,algos vm
bash tests/manual/natural3/run.sh <zen> -v
```

`tools/cloud_check.yml` tem um trabalho novo, `algos`: os programas do TheAlgorithms/Python contra o CPython.

## Tamanho: onde cresceu e como encolher (nada começado)

Símbolos do zen de ec327b2 contra o de 09a5547 (`nm`, aproximado: os dois foram compilados em máquinas diferentes e
partidos em funções de outra maneira; o compilador todo dá -8 KB por esta conta, contra os +16 KB do vosso mapa, que é o de confiar):

| O quê | Cresceu | Como encolher |
|---|---|---|
| `dataclass_source.cpp` (`expand_dataclasses` 5,3; `Writer::close` 4,8; `Writer::field` 2,2; o resto) | cerca de 14 KB, já para tamanho | escrever os métodos em zenpy num módulo (`_dataclass.py`, empacotado) que recebe a lista dos campos, e deixar em C++ só a leitura dos campos |
| frio da VM: `cold_op` 5,2, `finish_enum` 3,3, `wide_product` 2,9, `late_exception` 2,2, `late_builtin` 1,4, `construct_other` 1,3 | cerca de 46 KB em `VM::` | `minsize` em `vm_cold.inl` (`ZEN_SMALL_BEGIN`, como o agente do tamanho já faz; `wide_product` fica de fora se o `measure` se queixar) |
| `finish_enum` e `enum_list` | 4,4 KB | passar a `enum.py`, com um só gancho no fim da classe |
| `execute_plain` 3,9 e `execute_metered` 1,5 | 5,4 KB | não vi que casos cresceram: medir por opcode antes de mexer |
| `class_declaration` | 9,8 KB, quase o mesmo que antes | partir em funções e compilar `compiler_statements.cpp` com `-Os`; só custa ao compilar scripts |
| `declare_late_locals`, `class_parent`, `written_through_class` | 6,9 KB | uma só leitura adiantada do ficheiro para as três coisas |
| textos dos módulos `.py` | `datetime` 12,5, `argparse` 8,9, `csv` 4,8, `collections` 4,2, `logging` 4,1 | tirar comentários e docstrings ao empacotar; `argparse` só no perfil completo |
