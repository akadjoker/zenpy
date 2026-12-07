# J35 — relatório

Branch `j35-bateria` (a partir de `origin/main` a8417f0, J34 integrada), 15 commits, todos empurrados; nada integrado em `main`.

## O que ficou feito

1. `list.remove(x)` remove o primeiro elemento igual a `x` (com `__eq__`), devolve `None`, `ValueError: list.remove(x): x not in list`.
   Teste `tests/166`, `tests/diff/35`; `tarefas/J34/consumidores.md` linha 39 (os quatro sítios do prisma3d-games); bugs.md 127.
2. `tools/fuzz/gen.py` gera programas Python válidos a partir de uma seed (forma de jogo/ferramenta: classes, máquinas de estados,
   tabelas, closures, geradores, excepções, f-strings, strings, sets, dicts), com soma de verificação. `tools/fuzz/run.sh N` corre
   N seeds no CPython, no zenpy de release, no zenpy `--bytecode` (via `.zbc`) e no binário de GC stress. As diferenças, quebras,
   bloqueios e erros com a classe errada ficam em `tests/fuzz/found/`; `tools/fuzz/reduce.py` reduz cada uma (sobre o texto, com o
   CPython como oráculo, mantendo o tipo de diferença) para um teste mínimo.
3. `tools/fuzz/mutate.py` estraga um programa válido de uma maneira de cada vez (nome mal escrito, atributo em falta, contagem de
   argumentos errada, `str + int`, índice fora, chave em falta, `None.x`, `list.pop()` vazio, ...). Quando o CPython levanta, o
   zenpy tem de levantar a mesma classe na mesma linha; o zenpy a dar um valor onde o CPython levanta é um bug.
4. `tools/fuzz/gate.sh`: 2000 seeds + 1000 mutantes, bem abaixo dos 10 minutos. `tools/speed_gate.sh` grava os números da base
   (`--record`, no `main`, em `build_release/speed_gate/`) e compara o ramo com eles; só usa a `build_release`, nunca a limpa
   (na revisão: a primeira versão criava a pasta `build-speedgate/`, contra a regra de não haver pastas de build novas).

## Linha do gate (a que fica em cada relatório de tarefa zenpy daqui para a frente)

    gate: seeds 2000 | found 0 | mutants: mutants 1000 | cpython raised 621 | found 0 | 61s

(com o binário de GC stress incluído; 537 s numa corrida em que o driver estava avariado e dava 499 falsos `stress:crash`).

## O que a bateria achou

Diferenças por tipo de divergência (nomes do `difftool.compare`), cada uma corrigida com um teste reduzido:

| Tipo | O que era | Onde está o teste |
|---|---|---|
| zen-raises | `lista.insert(i, x)` com `i` fora de `[0, len]` dava `IndexError`; o CPython corta o índice | `tests/167`, `diff/36` |
| compile | `del a.b[k]`, `del a[i][j]`, `del d["k"][0]` não compilavam (só `del nome[k]`) | `tests/168`, `diff/37` |
| stdout | `\|=`, `&=`, `-=`, `^=` em sets criavam um set novo; outro nome ou o chamador não via a mudança (GRAVE) | `tests/169`, `diff/38` |
| class | `None.f()` e `x.f()` sem método davam `RuntimeError` (agora `AttributeError`); `f(k=1)` com `f` por definir dava `RuntimeError` (agora `NameError`); `sorted()`, `math.sin()` sem argumentos davam `RuntimeError` (agora `TypeError`) | `tests/170`, `diff/39` |
| line | contagem de argumentos errada deixava o quadro da função chamada na pilha (`line 0`); `NameError` e `for i in 5:` davam a linha do comando anterior; erro dentro de `{...}` de uma f-string dava a linha 1 | `tests/errors/arg_count_line`, `undefined_name_line`, `undefined_name_in_function_line`, `for_not_iterable_line`, `fstring_expression_line` |
| zen-silent | `lista.append(a, b)` acrescentava os dois; `abs(x, 0)`, `set(a, 0)`, `round(x, 1, 0)`, `int(1.5, 0)`... ignoravam argumentos a mais | `tests/171`, `diff/40` |
| zen-raises (só no binário de stress) | `val_nil()` deixava o payload por inicializar e um `None` de `d.get(k)` era lido como nome por definir: 10 de 500 programas "máquina de estados" falhavam no binário `-O0`, nenhum no release (GRAVE) | `tests/cpp/test_embedding.cpp` |

Mutantes: a primeira corrida deu 113 de 1000 mutantes com diferença; depois das correções acima e de afinar o mutador (nomes de
campos lidos, `self.método`, statements no corpo de uma classe) deu 0 de 1000. Os bugs do próprio gerador (listas aliadas que o
ciclo muda, `list.remove` com operando avaliado duas vezes, crescimento sem teto que esgotava a memória, tuplos no checksum)
foram corrigidos no gerador, não no zenpy; o limite de memória (RLIMIT_AS) dos processos filhos ficou só para o CPython e o zen de
release (o binário ASAN reserva memória virtual de sobra).

bugs.md 128 a 139 tem cada um (corrigido ou aberto); `docs/zenpy_python_compat.md` descreve as diferenças corrigidas.

## O que ficou por fazer (ABERTO, em bugs.md)

- 133 `v[f()] = g()` avalia `f()` antes de `g()` (o CPython avalia primeiro o lado direito).
- 134 campo declarado e nunca atribuído lê `None` por índice (`self.zz`, `obj.zz`); testar custou 13% de ciclos na J30 (bugs.md 107).
- 135 `obj.nome_errado(f())` chama `f()` antes de falhar.
- 136 argumentos a mais em métodos de `str`/`list`/`dict`/`set` e em funções de módulos são ignorados.
- 137 `len`, `range`, `super`, `iter`, `next` verificam os argumentos ao compilar (erro de compilação, não `TypeError` em execução).
- 138 `zip(a, b)` constrói os pares no início; o CPython lê as listas ao vivo.
- 139 resto: o `None` do ciclo do interpretador (`clear_new_regs`, retornos, valores por omissão de instâncias) escreve só o tipo
  (como antes); limpar o payload ali custou +12% e depois +3,7% em chamadas (o laço virou `memset`; depois a alocação de
  registos de `execute` mudou), fora do limite de 1%. Um registo que copiou um campo em falta e é reutilizado por um desses
  `None` pode levar o payload.
- Também sem solução: `repr()` e `type()` sem argumentos não dão erro; `dict | dict`; f-strings com a mesma aspa dentro
  (PEP 701); tuplo vazio imprime-se `[]`.

## Gates (árvore final)

| Gate | Resultado |
|---|---|
| `./run_tests.sh` release (clang) | 250/250 |
| `./run_tests.sh --bytecode` release | 250/250 |
| corpora (`tools/game_corpus.sh`) | prisma3d-games 201/201, packs 710/710 (18 saltados, como antes) |
| ASAN (`build-asan`, `detect_leaks=0`) | 250/250 |
| switch dispatch (`-DZEN_DISPATCH_MODE=1`, `build-stress` reconfigurado e reposto) `--bytecode` | 250/250 |
| GC stress (`build/`, sozinho; `-DZEN_DEBUG_STRESS_GC` + ASAN) | 250/250, e 250/250 com `--bytecode` |
| `tools/speed_gate.sh 08307db 1.0` (instruções por programa) | 30 programas, pior +0,86% (`game_frame`), limite 1%, ok; na revisão, contra ee87e0e gravado: pior +0,83% |
| `tools/fuzz/gate.sh` | 2000 seeds, 0; 1000 mutantes, 0 |

Os 250 incluem os testes C++ (`test_embedding` 332/332, `test_bind`, `test_node_engine`) e o corpus de compilação.

## Como correr

    tools/fuzz/gate.sh                 # 2000 seeds + 1000 mutantes
    tools/fuzz/run.sh 500              # 500 seeds, diferenças em tests/fuzz/found/
    python3 -I tools/fuzz/reduce.py tests/fuzz/found/<ficheiro>.py -o /tmp/min.py
    git checkout main && tools/speed_gate.sh --record
    git checkout <ramo> && tools/speed_gate.sh main 1.0

Sem `std` novo em C++; sem pastas de build, cópias ou worktrees novas.
