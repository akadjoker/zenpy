# Interpretador de uma linguagem pequena (teste contra o CPython)

`interp.py` é um programa normal de Python: lexer (gerador), parser recursivo, um avaliador de árvore e um compilador
para uma VM de pilha (com `try`/`throw`, closures, escopos). Os dois motores correm os mesmos programas e têm de dar
o mesmo; depois há um desassemblador com f-strings e `%`, um otimizador peephole, uma secção que usa muitas funções
da biblioteca (strings, formatação, sets, zip, comprehensions, exceções através de frames, `finally`, geradores
encadeados), classes de valor com dunders (`__eq__`/`__hash__` como chave de dict e de set, `__lt__` para ordenar,
`__iter__`, `__getitem__`, `__contains__`, `__bool__`, `__radd__`, `super()`), e 1500 programas aleatórios em que
os dois motores, o código otimizado e uma avaliação direta pelo hospedeiro têm de concordar.

Correr: `python3 interp.py > a; build_release/bin/zen interp.py > b; diff a b` (com teto de memória). A única diferença
aceite: os tuplos imprimem-se como listas.

## O que apareceu (2026-12-08)

Valor errado sem aviso (corrigido):
- `str.center` com enchimento ímpar punha o carácter a mais sempre à direita; o CPython põe-no à esquerda quando a
  largura é ímpar (`"ab".center(5, "*")` é `"**ab*"`). `tests/193_str_center_padding.py`.
- `center`/`ljust`/`rjust` com um carácter de enchimento de mais de um byte (`"é"`) ou que não fosse string usavam
  um espaço sem dizer nada; agora é `TypeError` (`tests/errors/center_multibyte_fill.py`).

Mensagens que enganavam (corrigidas):
- `del xs[a:]` dizia "Expected ']' after index"; `xs[1:] = ys` dizia "'=' cannot assign here (use '==' to
  compare)". Agora dizem que a fatia não se pode escrever nem apagar e o que fazer (`tests/errors/slice_*.py`).
- `sum()` de objetos com `__radd__` dizia "sum(): unsupported operand" (o `+` funciona); agora diz que o `sum()` só
  soma números e listas (`tests/errors/sum_of_objects.py`).
- `obj.__class__` dava "no attribute '__class__'" em tempo de execução; agora é um erro de compilação que sugere
  `type(obj)` (`tests/errors/dunder_class_attr.py`).

Pendentes do motor 2D, resolvidos aqui:
- `surface = area` no corpo da classe dava `NameError: name 'area' is not defined`; agora é um erro de compilação
  que diz para definir um método (`tests/errors/method_alias_in_class.py`). Um nome de método herdado continua a
  ler a variável global com esse nome, como no Python (`tests/192_inherited_method_name_reads_global.py`).
- `OP_ADD_OBJ`, `OP_SUB_OBJ`, `OP_MUL_OBJ`, `OP_DIV_OBJ`, `OP_MOD_OBJ`, `OP_NEG_OBJ`, `OP_EQ_OBJ`, `OP_LT_OBJ`,
  `OP_LE_OBJ` nunca são emitidos, mas um `.zbc` pode trazê-los; tinham regras próprias (o `%` do C, `+` que
  convertia para string). Agora correm o código do opcode normal; a numeração não mudou.

Já conhecidos (contornados): ints acima de 64 bits (o LCG é de 31 bits), `d[k]` de chave em falta é `None`.
