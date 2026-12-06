# J31: relatório (bugs que os jogos encontram)

A tarefa mudou a 2026-12-06 (pedido do utilizador: "bug free", e o que os jogos usam, não os cantos raros). Não havia
trabalho de velocidade por guardar. O corpus são os 201 scripts de `prisma3d-games` (a tarefa dizia 187; a pasta
cresceu): `tools/game_corpus.sh` compila todos com `zen --dis-only` a partir da pasta de cada um, e corre dentro do
`run_tests.sh` (salta se a pasta não existir). Antes: 200/201 (o `power_up.py`). Agora: 201/201.

## O que ficou corrigido (cada um com o seu teste, igual ao CPython em `tools/diff_cpython.py`)

| bug | estado | teste |
|---|---|---|
| `power_up.py`: `gold_tint = Vec3(...)` no corpo de uma classe | CORRIGIDO: um campo de classe aceita qualquer expressão, avaliada uma vez | `142_class_field_expression.py` |
| 13 nome por definir vale `None` | CORRIGIDO: `NameError: name 'x' is not defined` na leitura, em `x += 1` e em `x(...)` | `143_name_error.py` |
| 123 (novo) variável do `for` morria com o ciclo | CORRIGIDO: local da função, cópia à saída em `range`, global no topo do módulo | `144_loop_variable_after.py` |
| 100 fins de linha CRLF | CORRIGIDO: `Compiler::compile` normaliza CR LF e CR | `145_crlf_source.py` |
| 41 `lambda i=i:` numa compreensão | CORRIGIDO: um âmbito por elemento | `146_lambda_default_comprehension.py` |
| 95 parâmetro repetido | CORRIGIDO (`def`, método, `lambda`) | `errors/dup_parameter*.py` |
| 119 método nativo como valor (`f = xs.append`) | CORRIGIDO | `139_builtin_method_values.py` |
| `del obj.x` | CORRIGIDO (limitação abaixo) | `140_del_attribute.py` |
| `"abc".split("")` | CORRIGIDO: `ValueError: empty separator` | `141_split_empty.py`, `40_gc_torture.py` |
| 61 `Signal` com a lista de ouvintes em falta ou trocada (SIGSEGV) | CORRIGIDO: levanta; `emit` aguenta um ouvinte que se desliga | `test_embedding` (secção Signal) |

Ao ligar o NameError apareceram três coisas que estavam escondidas pelo `None`: `tests/30_json.py` e
`tests/42_gc_torture3.py` usavam `nil`, `true` e `false` (corrigidos para `None`, `True`, `False`; no json, `== true`
comparava com `None`), o `.zbc` carregava as globais como `nil` (agora por definir) e o `for` (123). O teste
`81_gc_tuning.py` decidia o modo de stress por tempo e falhava numa máquina rápida; agora conta colheitas.

### Limitações aceites
- `del obj.x` de um campo **declarado**: a leitura por nome, `hasattr` e `getattr` levantam `AttributeError`, mas
  `self.x` num método e `obj.x` de um objecto de classe conhecida são leituras por índice sem teste e dão `None`.
  O teste no `OP_GETFIELD_IDXC` custou **+13% de ciclos no `objects`** com as mesmas instruções (medido três vezes, e
  desapareceu ao tirar o teste: +0,9%), por isso não ficou. Se a classe tem valor para o campo, o `del` volta a esse valor.
- 123: o alvo de um `for a, b in ...` desempacotado continua a morrer com o ciclo; num `range` dentro de uma função e fora
  de um `try`, uma excepção que sai do ciclo para um `except` fora dele não deixa o `i` (a cópia é à saída).

## Não corrigido, e porquê (nenhum o corpus alcança)
Medido no corpus de jogos: `super()` 0 vezes, dunders definidos pelos scripts só `__init__` (3), `Signal` 0, argumentos
por nome em nativos só em `print` (3), e todos os nomes lidos sem definição são do motor (`Vec3`, `keyboard_check`, `KEY_*`...).
- **31** `__bool__`/`__len__` em `if obj:` e **32** `__hash__`/`__eq__` em chaves: pedem teste no caminho quente da verdade
  das instâncias e da procura em dicts; os jogos não os definem. Por fazer, com custo a medir.
- **28/101** atribuição em cadeia com tuplo e a ordem das alvos; **97** parâmetros só por nome depois de `*args`.
- **78** `super().__init__()` de uma base nativa, **65** argumentos por nome em nativos (fica por nomear: `int(x, base=2)`
  etc.), **10**, **12/23** (dão erro de compilação claro, nunca um valor errado), **22**, **9**, **45/46**, **25/73/75**.
- Os cantos da lista "fora desta tarefa" ficam como estão.

## Gates
- Release 215/215 e ASAN 215/215 (`--bytecode`); stress de GC completo 215/215 (`build-stress`).
- `diff_cpython.py`: 139 a 146 todos "same". `test_embedding` 312+ (a secção Signal é nova).
- Velocidade: instruções +0,0% a +0,3% em todos os programas (pack_tiles +0,8%): o teste de nil na leitura de globais.
  Os ciclos variam ±3% a +7% (`calls`) e −9% (`objects`) com instruções iguais e os mesmos saltos indirectos falhados:
  é o layout do `execute_plain`, como na J30. `tools/speed_gate.sh` contra `j30-base.md`: sem falhas, o pior é
  `binary_trees` +2,6%. Tabela final em `bench/vs_python_lua.md` (zen/Lua: calls 1,16, pack_field 1,29, pack_tiles 1,34,
  que é o trabalho da J32).
