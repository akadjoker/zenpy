# J64: compilador e VM (noite de 25 de dezembro de 2026)

Base de comparação: `09a5547` (binário de 1 073 008 bytes). Tudo foi compilado e testado na nuvem (`tools/cloud_check.sh`, nome `vm`).

## Feito

| Assunto | Commits | Testes |
|---|---|---|
| `+`, `-` e `-x` que passam de 64 bits são `OverflowError` | `6dbad55`, `171b4c5`, `157b10f` | 290, 291 |
| Linhas 2 a 11 da revisão (`J65_revisao.md`): campos escondidos, membros de Enum, métodos nativos, argumentos com `*`, `.zbc --strip-debug`, `__post_init__` da base, listas alteradas no sítio | `1e4e644`, `81cf821`, `db6239d`, `49b6cab`, `4b1b749`, `57199a8`, `22e56ac` | 290 a 297 |
| Gerador largado ou fechado corre o `finally`; `yield from` fecha primeiro o de dentro | `c499fcd` e o grupo seguinte | 292 |
| `*` sozinho nos parâmetros, `property(f)`, `rf""`, `n.__str__()`, `match`, `nonlocal`, local lida antes de ter valor | `9ca6c32`, `a80870d` | 293, 294, 295 |
| `sys.exc_info`, `traceback`, `gc`, `globals()`, `sys.modules`, `sys.stdout = x`, `redirect_stdout`, `__defaults__`, `__annotations__` | `f1e7fd9` | 298, 403 |
| Variáveis de classe escritas por tuplo, `for`, `with`, anotação ou outro nome da classe; `@Base.x.setter` | `29a01bc` | 400 |
| `import dataclasses as dc`, `_: KW_ONLY` | `3697f4c` | 401 |
| `__index__` em fatias e `range`, `__pos__` | `78aff99` | 402 |
| f-string: `f"\\n"` dava uma mudança de linha (o escape era lido duas vezes) | `9f5cd2e` | 293 |
| `import a.b.c` dá o nome `a`, como no Python, e corre antes o `__init__.py` dos pacotes | `aa95d3c` | 404 |
| Ficheiros e texto do `eval` com fins de linha CR LF | `14bbe35` | 405 |
| `from pk import modulo`, `from . import x`, `from ..y import z`; um nome que falta é `ImportError`; `__file__` desde a raiz; `__import__("nome")` | `1ec3090` | 406 |
| `s \|= t`, `s -= t`, `s ^= t` custam o tamanho de `t`; `k in d.keys()` não faz lista | `6323e2b` | 406, 407 |
| `9 ** 20` é `OverflowError`; `10**30 % 7`, `2**63 - 1`, `-2**63`, `1 / 2**64` dão o valor certo | `3ac9b96` | 407 |
| Uma função decorada dentro de outra, que se chama a si própria ou tem um valor por omissão não constante (`m=a`): o nome e o valor ficavam na janela da chamada do decorador e perdiam-se. 1100 programas ao acaso: 220 em 500 diferentes do python3 antes, 0 depois | `be3730c`, `4b6936e` | 408 |
| Ordem de avaliação: `b + (b := 2)`, `(b := 1) + (b := 2)`, `b + f()` com `nonlocal b` em `f`, `b += f()`, `return b, f()` liam o valor novo; `(b := [9, b][-1])` lia o que ainda se estava a construir | `75ef35c` | 409 |
| `(c := v)` numa função interna escrevia na variável `c` da função de fora | `667b09c` | 409 |
| Proposta para `bytes` | `J65_bytes.md` | |

`import pkg.mod` dava o nome `mod`. Procurei nos projetos: nenhum script do zenpy conta com isso (os 490 casos são módulos do `python3`,
como `urllib.request`, ou têm `as`), por isso só `pkg` fica com nome.

Os 5 299 `.py` dos projetos (kinetix2d-games, prisma3d, Kinetix2D, zenith, ZenDAW, animator, coco) compilam no binário novo tal como
compilavam no `5c8209b`: nenhum piorou.

## Velocidade

O `xs *= n` no sítio (`22e56ac`) tinha custado 2 a 11 % em chamadas, atributos e ciclos, só por estar dentro da função do interpretador: o
compilador de C++ perdia registos nos caminhos quentes. Saiu de lá em `707c6d7`, e as contagens voltaram ao que eram (`objects` 4 347 para
3 929 milhões de instruções, `selffield` 943 para 848). Lição: medir com `points` cada commit que toca em `vm_execute.inl`.

Corrida `51719074120` (`3ac9b96`), instruções contra `09a5547`: média -7,8 %, tempo -3,1 %, nada acima de +0,1 % menos `lib_struct` (+28,7 %, de
`builtin_struct.cpp`). Binário sem símbolos: 1 187 568 bytes (+10,7 %; a meta era 15 %). O ZEN_SMALL nas funções raras da VM (`17aa26f`) compensou
quase todo o código novo dessa altura: 1 163 008 bytes antes e 1 167 152 depois, com os testes 298 a 403.

Corrida final `51724819702` (`20e23ea`): tests (437), sanitizers, gc-stress, measure, algos, msvc e web verdes; nas opções de tamanho só falha a 15
(`ZEN_GC_SKIP_MAIN_FIBER`, desligada de origem), que já falhava. Binário sem símbolos: 1 191 664 bytes (+11,1 %).

## Depois do dcb4866 (ramo `j66-lazy`)

- `lib_struct` +28,7 %: não é uma perda. O `09a5547` para na quarta parte do programa (`total += {}["missing"]` dava `None` e depois um TypeError
  sem ser apanhado), por isso não faz as 30 000 exceções. Contado parte a parte com o callgrind (milhões de instruções, `09a5547` e `dcb4866`):
  struct 104,5 e 99,9; math 99,7 e 95,4; json 101,0 e 103,1; exceções 2,4 (parou) e 98,2. O que se mediu de `8f543d3` no struct foi 3 %, no
  `parse_format`; procurar o prefixo uma vez só (`7e601a9`) tira parte disso.
- `Color.__members__` é uma cópia que não aceita atribuições (`cee4601`): TypeError como no CPython, e `list(Color)` fica igual.
- Uma função interna que lê uma variável ainda sem valor dá NameError (`0216cb7`): a análise que já existia para as leituras da própria função
  passou a ver também o que as funções internas leem. Só essas variáveis levam teste; as contagens de `points` ficaram iguais.
  Corrida `51730363293` (`00e8845`): tudo verde menos a opção de tamanho 15, desligada de origem.
  Antes dava `None`, ou o que o registo tinha de antes. O binário sem símbolos não cresceu (1 191 664).
- `(b := b + 1)` com `b` sem valor dá UnboundLocalError (`cce771f`, teste 414): o nome só fica ligado onde o valor acaba.
- Um gerador que espera por outro conta como a correr (`f1ba350`, teste 413): `ValueError: generator already executing`; antes o programa ficava preso.
  Corrida `51734689521`: tests, sanitizers, gc-stress, measure (+0,04 % em média, +0,74 % no `lazy_loop`), algos, msvc e web verdes.
  No mesmo commit, os iteradores preguiçosos aguentam um passo dado por dentro do seu próprio passo (J66_review.md).
- Mudar o tamanho de um dict ou de um set durante um `for` dá RuntimeError no passo seguinte, com o texto do CPython (teste 415), também em
  `for ... in d.keys()/.values()/.items()`: a chamada que alimenta um `for` deixa de fazer a lista e o ciclo anda no próprio dict. Sem opcode
  novo: a chamada olha para as três palavras seguintes. A posição guarda o tamanho com que a volta começou e, nos 4 bytes livres do Value, os nós apagados que saltou.
  Um dict já percorrido cresce antes de compactar (até 4 vezes as chaves que tem), porque compactar a meio saltava chaves.
  Scripts dos projetos: 4064 lidos, nenhum muda o tamanho dentro do ciclo (só valores de chaves que já existem, ou sai logo a seguir).
  Procura feita no texto: não vê uma mudança feita dentro de uma função chamada pelo ciclo.
  12 000 funções aleatórias contra o python3: 3585 ficaram certas, nenhuma piorou, 122 já diferiam e diferem ainda (chaves trocadas sem mudar o tamanho).
  Corrida `51740601131`, toda verde. Custo: `foreach_dict` -6,1 %, os outros de `points` iguais. Um ciclo com corpo mínimo sobre 1000 `values()` ou `keys()` fica uns 3 ns por passo
  mais lento (6,9 para 10,7 ms num milhão de passos) e `items()` 10 %; em dicts de 3 chaves `items()` fica 8 % mais rápido.

## Fica por fazer

- Uma função muito grande (umas 150 linhas com muitas chamadas dentro de chamadas) pode passar os 250 registos: é um erro claro ao compilar,
  `Too many registers` ou `Too many arguments`.
- `e.__context__` é sempre `None`; `",".join` de `(str, Enum)`,
  `chr` e `[1] * obj` com `__index__` dão erro claro.
- Tamanho por fazer, porque a meta de 15 % está cumprida: as três procuras antecipadas do compilador numa só, e o Enum em `enum.py`.
