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

## O que fica por fazer
