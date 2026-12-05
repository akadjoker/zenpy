# J23 (zenpy): bateria de testes, parte 1: o crash do GC, o stress GC, o ASAN e o diferencial contra o CPython

Ramo `j23-bateria` a partir do `main`. Um agente (Sonnet). O Claude revê e faz o merge.
A pasta é `animator/third_party/zenpy` (o submódulo do animator); não mexer no animator nem nos outros submódulos.
Ao mesmo tempo corre a J22 do animator (outro agente, sem git e sem compilar): não tocar em `animator/build/` nem em
`animator/tarefas/J22*`.

## Porquê
Ronda 12 do `bugs.md` (ler as secções 15, 16, 16b e 17 antes de começar). Ficou decidido manter o zenpy e
pô-lo a funcionar. O animator faz-lhe muito mais força do que os jogos, e os testes não cobrem esses caminhos. Esta
parte serve para **achar** bugs e deixá-los escritos. Só se corrige o 15, que é um crash já conhecido.

## 1. Corrigir o 15 (o GC passa `nullptr` aos destrutores nativos)
- Os destrutores recebem a VM verdadeira na limpeza do `gc_collect` (`libzen/src/memory.cpp`, ~1669, ~2107, ~2137,
  ~2287). A limpeza só liberta e não aloca, por isso não começa outra colecta. Confirmar isto no código antes de
  mudar.
- Por defesa, pôr `if (!vm)` nos destrutores que usam a VM (`file_dtor` em `builtin_io.cpp`, `base_file_dtor` em
  `builtin_base.cpp`, e procurar os outros: `grep` por `_dtor`).
- Teste novo em `tests/` com o caso do `bugs.md` (ficheiros abertos sem `close` e alocações que disparam colectas).
  Tem de rebentar antes da correcção e passar depois. Correr esse teste uma vez antes de mudar o código, para o
  confirmar.

## 2. Todo o `run_tests.sh` sob stress GC e com ASAN
- `./run_tests.sh --stress-gc` (uma colecta a cada alocação). Usar uma pasta de build à parte (por exemplo
  `build-stress/`) se o script reconstruir por cima do `build/`, e pô-la no `.gitignore`.
- Um build Debug com `ZEN_SANITIZE=ON` (ASan e UBSan) numa pasta à parte (`build-asan/`), e o `run_tests.sh` com
  `ZEN=` a apontar para ele. Depois o mesmo com stress GC e ASAN juntos.
- Cada teste que falha, rebenta ou dá um aviso do ASan/UBSan é um achado (ver «Como escrever os achados»).
- Compilar com `nice -n 19 -j4`.

## 3. O diferencial contra o CPython
O `tools/diff_cpython.py` já existe (o corpus por omissão é `tests/diff/*.py`, comparado por pedaços).
- Correr como está e anotar o que dá.
- Escrever scripts novos em `tests/diff/` para as áreas onde os bugs têm aparecido. Pelo menos um ficheiro por área,
  cada um com muitos casos pequenos, todos com `print` do resultado:
  argumentos por nome e por omissão (com classes de nomes de métodos repetidos, bug 8); closures e funções aninhadas
  (bug 9, e a captura de locais de dentro de `try`, 17); `try`/`except`/`else`/`finally`/`with` aninhados, com locais
  novas dentro dos blocos (J19); excepções (os tipos, `raise ... from`, mensagens de `NameError`, `KeyError`,
  `ValueError`, bug 13); módulos (atribuir atributos, bug 10; `import ... as`); dicts e sets; fatias com passo e
  negativas; strings e f-strings (aninhadas, formatos `:>8.2f`, `!r`); ints grandes e divisões (`//`, `%` com
  negativos); geradores, `next`, `list(gen)`, tuplos; expressões muito compridas (bug 12); `json`, `os.path` (11, 14).
- Correr também os scripts de `tests/` que só usam Python normal (`--whole` ou por pedaços, o que der menos ruído).
- Cada diferença é um bug ou um desvio de propósito. Os desvios de propósito vão para
  `docs/zenpy_python_compat.md` (por exemplo, se as strings forem bytes de propósito). Os bugs vão para a ronda 13.
  Não pôr o mesmo bug duas vezes: juntar as diferenças que têm a mesma causa.

## 4. Os pontos do 17
Reproduzir cada um com um script mínimo e escrever o resultado. Se for bug, vai para a ronda 13. Se não for, diz-se
porquê.

## Como escrever os achados
`bugs.md`, uma secção nova **«Round 13 — a bateria, parte 1 (2026-12-05)»**, numerada a seguir ao 17. Cada achado
tem: o script mínimo que o mostra, o que o zen dá, o que o CPython dá, e onde parece estar no código (ficheiro e
função, se der para ver sem grande investigação). Marcar cada um como **GRAVE** (crash, valor errado sem erro) ou
**menor** (mensagem, nome em falta).
**Nesta tarefa não se corrige nada além do 15.** As correcções vêm em tarefas seguintes, depois de o Claude e o
utilizador escolherem a ordem.

## Regras
- Nunca contornar uma falha em silêncio. O que falha vai para «Falhas encontradas» ou para a ronda 13.
- Compilar só o que muda. Correr o `run_tests.sh` normal uma vez no fim (com a correcção do 15).
- `git add` só por nome. Commits em português sem acentos. Push do ramo, sem merge.
- Os testes novos ficam no git (`tests/`, `tests/diff/`). As pastas de build à parte vão para o `.gitignore`.
- No fim deste ficheiro: «Falhas encontradas» e «Onde ficou». Incluir números: testes, quantos falham em cada modo,
  quantos casos diferenciais e quantas diferenças, e quantos achados GRAVE e menores.

## Falhas encontradas

## Onde ficou
