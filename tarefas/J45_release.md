# J45: uma release limpa   (Opus, 2026-12-11)

**Objetivo.** Uma release do zenpy em que todas as apps reais do repositório dão o mesmo que o CPython e a bateria
passa com os binários acabados de compilar. Só se corrigem os bugs que as apps mostram. Não há sondas novas nem
auditorias. A tarefa acaba com uma tag local.

**Ramo:** `j45-release`, a partir do `main` (`53f49d9`).

**Regras:** um build de cada vez (`pgrep -x ninja`), com `nice`. Nenhuma corrida isolada passa de ~2 min; se uma app
for mais longa, usa o nível pequeno (`CHESS_LEVEL=small`, `SQLDB_LEVEL=small`, `CPU_LEVEL=small`). Todas as apps
correm com o teto de memória que os READMEs indicam. Tarefa e log em PT-PT (`tarefas/J45/log.md`), commits em inglês,
sem linhas de atribuição.

## 1. A bateria usa os binários recentes (`run_tests.sh`)

Hoje o script usa por omissão o `bin/` da raiz, onde há binários de setembro, e os testes C++ que lá faltam saltam
sem aviso. Uma bateria verde pode estar a testar código velho.
- Por omissão usa `build-release/bin`. As variáveis `ZEN=`, `EMBED=` e as outras continuam a mandar.
- No início imprime a pasta dos binários e a data do `zen`. Se algum binário for mais antigo do que o ficheiro mais
  recente em `libzen/src`, `libzen/include` ou `cli/`, falha logo com uma mensagem que diz para recompilar.
- Um binário de teste C++ que falte conta como **FALHA**, não como "saltado". Para correr sem ele de propósito, há
  uma opção explícita, por exemplo `--skip-missing`.
- Não apagues o `bin/` da raiz (está no `.gitignore`). Põe uma linha no README sobre onde ficam os binários.

## 2. As apps reais, num só script

Cria `tests/manual/run_real_apps.sh BUILD_DIR [--small]`. Para cada app corre o `python3` e o `zen`, faz o diff e
mostra uma linha por app: `ok`, `DIFF` (com as primeiras linhas da diferença), `CRASH` ou `TIMEOUT`, mais o tempo.
- Apps: `chess`, `sqldb`, `interp`, `cas`, `codec`, `sheet`, `textkit`, `logpipe`, `softbody`, `physics2d`, `game`
  (`headless.py`), `cpu`, `textserver` (numa pasta temporária, como diz o README). Também o gamehost: pong, shooter e
  `reload.sh`, comparados com os digests de referência (`00f532be206ecd5e`, `1306f9c1ecab38a4`,
  `e9e6614fccb3769d`), nos dois modos de VM.
- As diferenças que os READMEs já aceitam (por exemplo os tuplos impressos no `textserver`, a diferença do
  `interp`) ficam num ficheiro `tests/manual/real_apps_accepted.txt`, uma por linha, com a razão. Uma diferença só
  entra aí se for uma divergência deliberada e documentada do Python, nunca para pôr uma app verde.
- O output do `python3` pode ficar em cache por app (não muda), para o script ser rápido.

Corre em três modos:
1. **Release** (`build-release`): o nível normal de cada app (o pequeno se passar de 2 min).
2. **GC stress** (`build-stress`, `ZEN_GC_STRESS_EVERY=50`): `--small`.
3. **Memória:** valgrind (ou o build ASAN, se existir e for mais rápido) em `--small`, com 0 erros e 0 fugas
   "definitely lost".

## 3. Corrigir o que as apps mostrarem

- Para cada `DIFF`, `CRASH` ou erro de memória: um reprodutor mínimo, uma entrada no `bugs.md` a partir do 182 com a
  causa, e a correção com um teste em `tests/`.
- Bugs abertos que entram nesta release: o **170** (`print(*xs)` não compila). É pequeno e as apps reais escrevem-no.
- Os outros bugs abertos (135, 137, 138, 157, 158, 161, 181) não se corrigem aqui, a menos que uma app tropece neles.
  No `bugs.md`, cada um fica com um estado claro: "aceite/documentado" ou "para depois".
- **Regra de paragem:** se um bug pedir uma mudança de desenho (mais do que ~100 linhas na libzen, ou mexer no
  formato do bytecode), ou se aparecerem mais de 6 bugs, pára e diz-me antes de continuar.

## 4. Preparar a release

- Bateria completa, uma vez, com o `run_tests.sh` novo (sem variáveis, ou seja, com o `build-release`).
- O `run_real_apps.sh` nos três modos, tudo `ok`.
- `CHANGELOG.md`: muda o `## Unreleased` para uma secção com versão e data. A secção tem mudanças que partem scripts
  que antes corriam (parser mais estrito, operandos errados passam a ser erro, campos nunca atribuídos dão
  `AttributeError`), por isso proponho **2.0.0**; confirmo na revisão. Acrescenta as linhas que faltam das J40–J45
  (multi-VM: bugs 177/179/180, sockets por VM, callbacks que falham, `make_instance` com `__init__`, modo estrito).
- **Pára antes da tag.** Eu revejo e confirmo a versão; depois crias a tag anotada local. Não fazes push.

## Pronto quando
- O `run_tests.sh` usa o `build-release` por omissão e falha com binários velhos ou em falta.
- Todas as apps reais dão `ok` nos três modos (ou estão no ficheiro de diferenças aceites, com a razão).
- O 170 está corrigido; os bugs novos estão corrigidos com teste; nenhum bug GRAVE fica aberto.
- A bateria passa uma vez; o CHANGELOG está pronto; o log `## J45` tem a tabela das apps nos três modos.
