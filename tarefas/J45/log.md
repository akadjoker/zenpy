# J45 — registo

Tarefa: `tarefas/J45_release.md`. Ramo `j45-release` a partir do `main` (`53f49d9`).

## J45

### 1. A bateria usa os binários recentes (`run_tests.sh`)
- Por omissão usa `build-release/bin` (`ZEN_BIN=pasta` escolhe outra; `ZEN=`, `EMBED=`, `MULTIVM=`, … continuam a
  mandar, um binário cada). Os modos `--stress-gc` e `--switch-dispatch` recompilam em `build/`, que escreve no `bin/`
  da raiz, e testam esse.
- No início escreve a pasta e a data do `zen`. Se um binário for mais antigo do que o ficheiro mais recente de
  `libzen/src`, `libzen/include` ou `cli/`, pára antes de qualquer teste e diz para recompilar. Sem `zen`, pára com a
  mesma indicação (antes recompilava em Debug para o `bin/` da raiz e testava outro binário).
- Um binário de teste C++ que falte é FALHA; `--skip-missing` salta-o (conta como "Skipped" no fim). O
  `test_host_output` continua opcional: só existe com `-DZEN_HOST_OUTPUT=ON`. Os oito blocos iguais dos testes C++
  passaram a uma função (`run_cpp`).
- Visto: normal (passa), um ficheiro novo em `cli/` (pára: "older than …"), `MULTIVM=/nao/existe` (FAIL "not built",
  exit 1) e o mesmo com `--skip-missing` (SKIPPED, exit 0).
- Nota: a verificação é por `mtime`, como o ninja. A primeira corrida parou logo: o `git checkout main` e o merge da
  44e tinham reescrito ficheiros da libzen (o mesmo conteúdo, `mtime` novo) e o ninja também os recompilaria. Uma
  recompilação do `build-release` resolveu.
- README (secção Tests): onde ficam os binários. O `bin/` da raiz não foi apagado (`.gitignore`).
- Commit `0773914`.

### 2. As apps reais num só script (`tests/manual/run_real_apps.sh`)
- `run_real_apps.sh BUILD_DIR [--small] [--valgrind] [--only a,b]`. Cada app corre na sua pasta (o `textserver` numa
  cópia temporária) com o `python3` e o `zen` e faz o diff; uma linha por app: `ok`, `DIFF` (com as primeiras linhas),
  `CRASH`, `MEMERR` (valgrind) ou `TIMEOUT`, e o tempo. O `physics2d` são três programas (`physics.py`, `engine.py`,
  `spatial.py`), três linhas. O gamehost: pong, shooter e `reload.sh`, com um VM e com um VM por cena, contra os
  digests de referência (10 000 frames); com `--small`, 1500 frames, com os digests tirados agora do Release (pong
  `25d1cc217bbb82c6`, shooter `2ed97e123a2e129f`, `reload.sh` `16f1e6e07c95fb8d`, iguais nos dois modos).
- `--small`: `CHESS_LEVEL=small`, `SQLDB_LEVEL=small`, `CPU_LEVEL=small`, `SOFT_FRAMES=40` (o nível do GC stress do
  README do softbody); as outras apps já são curtas.
- Teto de memória em cada corrida: `systemd-run --user --scope -p MemoryMax=4G -p MemorySwapMax=0` (o das tarefas
  anteriores; os READMEs só dizem "com teto de memória") e `timeout` de 120 s (`REAL_APPS_TIMEOUT`).
- O output do `python3` fica em cache (`~/.cache/zen_real_apps`, chave: fontes da app e nível).
- `tests/manual/real_apps_accepted.txt`: `app | regra | razão`. Uma só regra, `tuple-as-list` (uma linha só é aceite
  se for a do Python com `(`/`)` trocados por `[`/`]`), para `interp`, os três `physics2d` e `textserver`: é a
  divergência documentada ("Tuples are lists", `docs/zenpy_python_compat.md`) e a "única diferença aceite" dos
  READMEs dessas apps. Foram as únicas diferenças da primeira corrida.
- Commit `ca205af`.

### 3. O que as apps mostraram
- **Nenhum bug novo.** Nos três modos (Release, GC stress `EVERY=50` em `--small`, valgrind em `--small`) todas as
  apps deram `ok` à primeira, com a regra dos tuplos para as cinco que os imprimem. Por isso não há entradas novas a
  partir do 182.
- **Bug 170 corrigido** (`print(*xs)` não compilava): o `print` é uma instrução (um `OP_PRINT` por valor) e o `*` só era
  aceite nas chamadas. Com um argumento `*expr`, cada valor sai sozinho (`C=2`) com o separador antes dele quando já
  saiu um (um registo-bandeira: o número de valores só se sabe ao correr), e o `*expr` é um ciclo sobre o iterável
  compilado como um `for` (iterável, índice, item, `FOR_NEXT` no fim). Só opcodes que já existiam: o formato do
  bytecode não muda; ~45 linhas no `compiler_statements.cpp`. Teste `tests/213_print_star.py`, igual ao `python3`
  (listas, string, gerador, dict, vazio com `sep`, `end`, dois `*`, numa função dentro de um ciclo); falha no
  `build-stress` compilado antes da correção (não compila). O gerador entre parênteses `print(*(x for x in xs))`
  continua a não compilar: é a limitação documentada das expressões geradoras fora de uma chamada.
- **Estados dos bugs abertos** (`bugs.md`): 135, 137, 138, 157, 158 ACEITE/DOCUMENTADO (os quatro que ainda não
  estavam no `docs/zenpy_python_compat.md` ganharam uma linha: `obj.nome_errado(f())`, `len()` e companhia ao
  compilar, `zip` que tira os itens no início, `math.dist`/`hypot` no último dígito; o `sum()` já lá estava); 181
  ACEITE/DOCUMENTADO (é da API de embedding: está no `bugs.md` e ao lado do `active_vm`); 161 PARA DEPOIS (desempenho
  do coletor com um programa grande). Nenhum bug GRAVE fica aberto. Os "por corrigir" mais antigos que sobram no
  `bugs.md` (60, 85, 87, 89, 91, 92, 96) são de desempenho, ferramentas ou aceitação de código a mais, e não estavam
  na lista da tarefa.
- Commit `e7c2bf2`.

### 4. Release
**Bateria** (`./run_tests.sh` sem variáveis, `build-release` recompilado inteiro antes):
- Primeira corrida, da raiz do repositório: 338 passaram, 2 falharam (`27_io.py`, `28_os.py`), 15,1 s. Os dois apagam
  a sua pasta temporária (`_zen_io_tmp`, `_zen_os_tmp`, na pasta atual) com `os.remove` logo a seguir a apagar os
  ficheiros dela, e o `rmdir` dá `ENOTEMPTY`. **Não é do zen:** o disco do repositório é NTFS por ntfs-3g
  (`fuseblk`), e o próprio `python3` falha igual ali (`os.mkdir`, escrever, `os.remove`, `os.rmdir`: "Errno 39
  Directory not empty"); o `bin/zen` de 9 de dezembro também falha; com o `strace` (mais lento) passa sempre; numa
  pasta em ext4 (`/tmp`) passa com o zen e com o Python. Na 44e, de manhã, os mesmos testes passaram no mesmo disco:
  depende do momento do ntfs-3g. Não mexi nos testes nem no `os.remove`.
- Segunda corrida, com a pasta atual em ext4 (o script usa `$ROOT/...` para os testes, só os ficheiros temporários
  vão para a pasta atual): **340 passaram, 0 falharam, 340 no total, 12,4 s.** Os 7 testes C++ passaram.

**As apps nos três modos** (`run_real_apps.sh` com os binários finais; o Release e o GC stress correram ao mesmo
tempo que o valgrind, por isso os tempos estão um pouco acima). Valgrind: memcheck, 0 erros e 0 fugas "definitely
lost" em todas (o script dá `MEMERR` com qualquer uma). Gamehost: digests de 10 000 frames no Release (pong
`00f532be206ecd5e`, shooter `1306f9c1ecab38a4`, `reload.sh` `e9e6614fccb3769d`) e de 1500 frames no `--small`.

| app | Release (nível normal) | GC stress `EVERY=50`, `--small` | valgrind, `--small` |
|---|---|---|---|
| chess | ok (1,1 s) | ok (0,9 s) | ok (2,3 s) |
| sqldb | ok (1,5 s) | ok (4,6 s) | ok (6,7 s) |
| interp | ok (0,7 s) | ok (3,2 s) | ok (16,1 s) |
| cas | ok (0,1 s) | ok (0,7 s) | ok (3,6 s) |
| codec | ok (0,1 s) | ok (0,3 s) | ok (1,5 s) |
| sheet | ok (0,1 s) | ok (0,4 s) | ok (2,2 s) |
| textkit | ok (0,1 s) | ok (0,3 s) | ok (2,7 s) |
| logpipe | ok (0,1 s) | ok (0,2 s) | ok (2,2 s) |
| softbody | ok (1,3 s) | ok (1,2 s) | ok (6,2 s) |
| physics2d | ok (4,0 s) | ok (31,5 s) | ok (103,4 s) |
| physics2d-engine | ok (0,0 s) | ok (0,0 s) | ok (1,1 s) |
| physics2d-spatial | ok (0,1 s) | ok (0,3 s) | ok (1,4 s) |
| game | ok (0,3 s) | ok (4,4 s) | ok (8,1 s) |
| cpu | ok (0,1 s) | ok (1,0 s) | ok (2,3 s) |
| textserver | ok (0,0 s) | ok (0,1 s) | ok (1,0 s) |
| pong | ok (0,1 s) | ok (0,0 s) | ok (1,0 s) |
| shooter | ok (2,9 s) | ok (0,4 s) | ok (6,1 s) |
| reload | ok (0,1 s) | ok (0,1 s) | ok (1,6 s) |
| pong --vm-per-scene | ok (0,1 s) | ok (0,1 s) | ok (1,2 s) |
| shooter --vm-per-scene | ok (2,9 s) | ok (0,4 s) | ok (6,1 s) |
| reload --vm-per-scene | ok (0,1 s) | ok (0,1 s) | ok (1,6 s) |

O `physics2d` não tem nível pequeno: no valgrind leva ~103 s, perto do limite de 120 s.

**CHANGELOG:** o `## Unreleased` passou a `## [2.0.0] - 2026-12-11` (a versão proposta; fica para confirmar na revisão),
com uma frase sobre o que parte scripts e as linhas das J40–J45: campos nunca atribuídos (134), `None` nas formas
fundidas (178), `print(*xs)` (170), multi-VM (177, 179, 180, sockets por VM, `VM::run` limpa os registos),
callbacks (171–175, 167), modo estrito para hosts de jogo, o coletor por páginas da arena e o `raise`/`sorted` mais
rápidos (J41/J42), e o `run_tests.sh`/`run_real_apps.sh`. **Falta, fora do pedido:** as J36–J39 (por exemplo
`hash(obj)`/`__hash__`, `a = b = v` numa função, `File.read` em `/proc`, `OverflowError` de floats, o `.zbc` com CRC) e
os formatos de bytecode depois do 2.16 também não estão no CHANGELOG; não os acrescentei.

**Parado antes da tag**, como pede a tarefa.

### Fecho (2026-12-11)
- Versão 2.0.0 confirmada pelo Luis. CHANGELOG: acrescentadas as J36–J39 (hash e `__hash__`, `a = b = v` numa função,
  `File.read`/`io.read` até ao fim, métodos in-place e outros ignorados passam a erro, atributo que tapava um método,
  `zip`/`enumerate` ao vivo num `for`, `TypeError` do `math`, valores errados sem erro, crashes, o coletor da J37, o
  destrutor nativo recusado) e a linha do bytecode: **de 2.2 para 2.25**. O 2.2 é o minor mais antigo no git (a
  1.0.0, de 18 de maio, é anterior ao repositório, de 28 de agosto; a `v0.1.1` tem 2.7). Escrita pelo que o código faz
  (decidido pelo Luis): um VM 2.0.0 ainda carrega os `.zbc` 2.x antigos (mesmo major, minor ≤ o seu; o CRC só se
  exige a partir do 25) e um VM anterior ao 2.25 recusa um ficheiro da 2.0.0.
- Corrigida a linha do `zip` que a J45 tinha posto no `docs/zenpy_python_compat.md`: num `for` o `zip`/`enumerate` é
  ao vivo desde o bug 145 (J37); só usado como valor ou numa compreensão tira os itens no início (o que sobra do 138).
- Só documentação: a bateria e as apps não correram outra vez.
- Tag anotada local **`v2.0.0`** (objeto `dfab541de0c0d065604fbafa1c53ce665f5237c2`) no commit `f843786`; `main`
  avançado por fast-forward. Sem push.
- **O disco do repositório é NTFS (ntfs-3g) e o `27_io`/`28_os` falham ali por causa do ntfs-3g; a bateria corre-se
  com a pasta atual em ext4.**
