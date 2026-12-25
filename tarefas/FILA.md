# FILA: trabalho sem parar até 2026-12-25 07:30

Pedido do utilizador (2026-12-24, 16h): seguir a fila até às 07:30 sem parar e sem perguntas. Objetivo: Python compatível, mas
primeiro **pequeno, rápido e portável**. Este ficheiro é a fonte da verdade: atualizar o **Estado** a cada passo.

## Ciclo de cada tarefa
1. O chefe (sessão «zenpy») lança **um** agente que mexe em `libzen/` e compila. Outro só em paralelo se não tocar nesses
   ficheiros nem compilar. Trabalho mecânico: Sonnet. VM, GC, compilador delicado: Opus.
2. O agente entrega; o chefe lê a diff toda, corre ele próprio os casos novos e um programa real contra o CPython, e só então
   faz commit (um por passo, só com os ficheiros desse passo, sem assinaturas) e push do ramo.
3. Marca o Estado, lança logo a tarefa seguinte. Uma tarefa bloqueada fica anotada com o motivo e passa-se à seguinte.

**Ramos:** um por tarefa, empilhados: `j55-masmorra` -> `j59-alocacao` -> `j62-lacunas` -> `j61-portabilidade` -> `j60-modulos`.
Push do ramo depois de cada commit. Sem force, sem tags, sem releases, sem mudar outros repositórios.
**Tudo com commit e push, sempre:** o que ainda não foi revisto vai a cada batimento para o ramo `wip/noite`, com
`tools/wip_push.sh` (não mexe na árvore nem no índice). Nada de perguntas ao utilizador.
**`main`:** não se junta durante a noite; fica pronto para de manhã, com a lista do que entra.

## Regras fixas (copiar para cada agente)
- **ESTA NOITE NÃO HÁ BUILDS** (pedido do utilizador, 24/12 20h35): escreve-se código até às 7h, revê-se e confirma-se que não tem
  erros com `tools/check_syntax.sh <ficheiro.cpp>` (só no fim de cada passo, um ficheiro de cada vez). Ninguém corre `tools/build.sh`,
  `ninja`, `clang` ou medições. Os scripts de teste escrevem-se já, com o valor esperado tirado do `python3`, e correm amanhã.
  Um commit por passo, para amanhã se achar depressa o passo que falhar; a mensagem diz "not built yet". Passo com risco: dizer qual.
- **Testar e medir faz-se na nuvem** (pedido do utilizador, 24/12 20h37: é preciso testar e medir de alguma forma): `tools/cloud_check.sh
  <ramo> <base>` compila, testa, corre ASAN e recolha forçada, e conta instruções e tempo contra a base nas máquinas do GitHub. Só o
  chefe o lança, uma vez por lote e não por alteração. Põe um commit em `wip/check-*`, que nunca se junta. Localmente só binários que já existem,
  por `tools/run_capped.sh`, um de cada vez.
- **O PC não pode cair** (24/12 20:26: o systemd-oomd matou o VS Code, com 15 GB no grupo dele). Build só com `tools/build.sh`
  (lock da máquina, `-j2`, grupo próprio com teto de 2,5 GB, só arranca com 6 GB livres). Programas, testes, valgrind e compilações
  soltas só com `tools/run_capped.sh <comando>`, um de cada vez. Nunca `ninja`, `clang` ou `zen` diretos. Um só agente a compilar.
  Saída 124: a vez acabou, pede outra. Saída 75: não havia vez ou memória, espera uns minutos. Nunca apagar o ficheiro do lock.
  Nunca criar pastas de build, worktrees ou cópias. Não matar processos alheios. Disco com ~7 GB livres.
- **Poucos builds** (pedido do utilizador): escrever e rever vários passos seguidos, conferir a sintaxe e só depois compilar tudo
  de uma vez. Nunca um build por correção. Enquanto se espera pela vez, avançar no passo seguinte, nos testes ou na documentação.
- Sem janelas. Toda a espera tem limite. Verificações até cerca de 1 minuto.
- **Sem baterias de testes esta noite** (pedido do utilizador, 24/12 20h): testar só a funcionalidade nova, em segundos, e seguir.
  Nada de `run_tests.sh` completo, stress, ASAN ou TheAlgorithms. O que ficar por testar vai para a lista «Amanhã», em baixo.
- Valores esperados saem sempre do `python3`. Sem atalhos para passar testes; o que não sair limpo desfaz-se e explica-se.
- Velocidade: medir só quando a mudança toca no caminho quente, em 3 a 5 programas, contra o binário do início da tarefa.
  A lista completa (`tarefas/J53_bench/gate_list.txt`: média até +0,2 %, nenhum acima de +1 %) fica para amanhã.
- Diferença para o Python que fique: uma linha em `docs/zenpy_python_compat.md` e erro claro.

## Tarefas
### T1. J55 + J56 + J53 V1 + passo D (a decorrer)
Fecha com commits separados e com os relatórios J57 e J58, `tests/manual/gaps` e `tests/manual/dungeon`.
Trazer também `tests/apps/` de `origin/test/complex-apps` (só os programas).

### T2. J59 (`J59_alocacao_bitmaps.md`), Opus
a) medir alocar / `__init__` / marcar / varrer em `J59_bench/objs.py`, softbody e city. Alocar + varrer < 10 %: parar aqui.
b) marcas e varrimento por bits; c) alocação por bits e varrimento preguiçoso. Commit só do que der ganho.
Se (b) ou (c) não derem ganho: desfazer, escrever os números e seguir. Extra pequeno: `& | ^` com constante, se medir ganho.

### T3. J62 (`J62_lacunas_linguagem.md`), Opus
Lotes A, B, C e D por esta ordem, como lá está escrito; commit e push por lote. Medida: quantos `tests/manual/natural2/*.first.py`
correm sem mexer (hoje 0 de 8). Avisar o Animator e o cocoshape do commit do lote B (pediram `f(*a, 3)`, `class K(mod.Base)`,
literais com `*`/`**`, geradores como valor, `mod._private()`, `__call__`).

### T4. J61 (`J61_portabilidade_tamanho.md`), Opus na portabilidade, Sonnet no CI
a) causas do CI vermelho, uma a uma; b) lançar o workflow `CI` à mão no ramo (`gh workflow run ci.yml --ref j61-portabilidade`;
o repositório é público e só o `CI`, nunca o `Release`) e corrigir até ficar verde, no máximo 6 corridas;
c) tamanho e arranque, uma mudança de cada vez, com números antes e depois.

### T5. J60 (`J60_modulos.md` + `J43_modulos.md`)
a) infraestrutura (perfis, `xml` com opção, módulos na linguagem embutidos), Opus; b) `string`, `operator`, `functools`, `itertools`,
`bisect`, `copy`; c) `collections`; d) `re` sobre `ct::regex`, Opus; e) `base64`, `hashlib`, `csv`; f) `datetime`, `statistics`,
`textwrap`, `logging`. Uma app real por grupo, igual no `python3`. O `zlib` fica para o fim: miniz é decisão do utilizador.

### T6. Se sobrar tempo
Dois programas reais novos em Python natural (ferramenta de linha de comandos com ficheiros; simulação com muitos objetos) contra o
CPython; corrigir o que aparecer. Depois, perfil dos 3 programas pesados e atacar o maior custo sem JIT.

## Decisões delegadas (utilizador, 24/12 22h30: «continua até às 7, não me perguntes nada, no fim só um resumo, decides tu por mim, avisas-me»)
Decide o chefe, com números, e anota aqui para o resumo. Cada uma num commit próprio, para se poder voltar atrás.
- `re` fica no perfil normal (+103 KB): muitos scripts usam-no.
- `readlines()` guarda o `\n`, como o CPython; antes, procurar quem conta com o contrário nos scripts dos projetos e avisar.
- `ZEN_NO_LIBSTDCXX` nos releases: só se passar com um plugin verdadeiro; senão fica desligado.
- Tuplo escrito como tuplo, `d[k]` em falta com `KeyError`, variável de classe partilhada: medir o custo e correr os scripts dos projetos
  (`replay_scripts.py`). Adotar se o caminho quente não pagar e nenhum script partir; senão fica como está e diz-se porquê.
- O `replay_scripts.py` do animator precisa do animator compilado com esta versão: é um build pesado no PC, fica para de manhã. Sem isso
  os scripts dos projetos só ficam verificados na compilação.
- `main`: juntar só se os testes, ASAN, recolha forçada, velocidade e o CI de todas as plataformas estiverem verdes e os scripts dos projetos
  derem igual. Guardar o antigo em `main-antes-2026-12-25`. Se algo falhar, não se junta. Sem force, sem tags e sem release público.

## Amanhã (testar tudo, antes de juntar em `main`)
`./run_tests.sh` completo; `--stress-gc`; ASAN; a lista de velocidade inteira contra `zen.45e63c1`; TheAlgorithms (`run.py --stubs`,
comparar SAME com 542); `tests/apps`, `modapps`, `natural2`; os scripts do animator e do coco (`replay_scripts.py`).

## Às 07:00
Parar de lançar trabalho, deixar a árvore limpa ou descrita, tudo com push. Resumo curto para o utilizador: feito, números antes e
depois, o que não deu, decisões dele (juntar em `main`, miniz, tuplos).

## Estado
- **`main` avançado para `j66-lazy`, 25/12.** Replay do coco (cf0d478 contra cb4d210): 1006 peças do pacote de guerra, 0 falhas, 0 diferenças; 39 corridas de
  `examples/` e `tarefas/` do coco, 0 diferenças. O `main` anterior está em `main-antes-2026-12-25`.
- **Passagem para o outro PC, 25/12 17h20.** Nada em curso. `git fetch && git switch j66-lazy`. O código a testar é o da cb4d210; os commits a seguir são só notas e documentação.
  Por ordem: 1) o replay com o coco (a sessão cocoshape faz e diz o resultado; pedir se não disser); 2) se estiver bom, guardar o `main` atual em `main-antes-2026-12-25` e avançar o
  `main` para `j66-lazy`, sem force, e avisar o utilizador; 3) dizer à sessão do zenpy_ide que `VM::debug_set_local(int depth, int index, Value v)` existe (`vm.h`); 4) a lista
  «Por fazer de dia», em baixo. Builds e testes na nuvem: `tools/cloud_check.sh <ref> <base> "<jobs>" <nome>`
- **Fecho da noite, 25/12 06:58.** Ponta do ramo `j66-lazy`: ee286ae por cima de bb1f315 (mudar o tamanho de um dict ou set durante o `for` dá `RuntimeError`): nuvem 51740601131
  verde, build local e **444 testes, 0 falhas**, os 1072 scripts dos projetos dão o mesmo. CI completo: corrida 51742271957. Nada em curso, nenhum agente ativo.
  **Por fazer de dia:** replay com o animator e o coco compilados, depois `main`; `ZEN_NO_LIBSTDCXX` com o plugin `zwv`; `bytes` (`J65_bytes.md`); inteiros grandes; duas
  classes de base; `threading.Thread`; descritores (`__set_name__`); `locals()`; no kinetix2d, três nativas ignoram em silêncio o que não é lista (`J66_lazy.md`, secção 9)
- [ ] **Candidata a `main`: cb4d210, ramo `j66-lazy`**, 25/12 13:26. CI completo 51786988715 verde em todas as plataformas; nuvem 51785244353 (testes, ASAN, recolha forçada, MSVC)
  verde; velocidade igual (+0,00 %, 47 programas). 1072 scripts dos projetos com a linha de comandos: nenhum pior. Traz as correções dos testes 419 a 423 (`J67_scripts_de_teste.md`).
  **Animator:** compilou com ela e confirma as correções; com a 502caba, 38 ficheiros dos scripts de pessoas iguais byte a byte. **Falta só o replay com o coco** (a sessão
  cocoshape faz depois do Raid). Não usar 4028c41: correta, mas +3 % de instruções. O corpo de `OP_IMPORT` decide os registos do ciclo principal: medir qualquer mudança em
  `vm_execute.inl` antes do push
- [x] **Versão provada em todas as plataformas: cf0d478, ramo `j66-lazy`**, 25/12 08:41. CI completo 51754043809 verde em todas as plataformas; nuvem 51753358909 (ASAN, recolha
  forçada, MSVC) verde; velocidade igual (−0,09 %, 47 programas); 448 testes locais, 0 falham. Traz as correções da J67 e o `import *` dentro de módulos
- [x] **Versão provada da noite: bb1f315, ramo `j66-lazy`**, 06:14. CI completo 51736550549 verde em todas as plataformas; build local às 06:13 e **443 testes passam, 0 falham**; ASAN e
  recolha forçada verdes (51734689521, 51734926832), já com os dois erros de memória dos iteradores corrigidos (f1ba350). 1 195 760 bytes (+11,4 % face a 09a5547).
  Traz o que dcb4866 tem e mais: iteradores preguiçosos, ficheiros largados sem `close()`, `OSError` com o disco cheio, `Enum.__members__`, variáveis sem valor.
  **`main` não foi mexido**: falta o replay com o animator e o coco compilados. Juntar bb1f315 (tudo) ou dcb4866 (sem os iteradores)
- [x] **Build local**, 05:33, a pedido do utilizador: `tools/build.sh` em bcf6f47 (ramo `j66-lazy`), 5 minutos, na vez do cadeado; `./run_tests.sh`: **441 passam, 0 falham**,
  52 s. O Animator não tem build planeado: faz o replay quando tiver
- [x] **Scripts dos projetos a correr**, 05:50, com o `zen` da linha de comandos no `replay_scripts.py` do animator (isolado, nada vai ao disco): 1072 scripts que não
  precisam do animator. 09a5547 contra dcb4866 e contra bcf6f47: **0 pioraram**, 30 que falhavam agora correm. Dos 37 comparados com o python3, 35 dão a mesma
  saída e os mesmos ficheiros; os outros 2 (`apk.py`, `dungeon-run/game_sounds.py`) dão ficheiros diferentes de corrida para corrida com o mesmo binário. Limite: a
  maior parte dos 893 que já corriam só define funções (`build`), que é o animator que chama. Falta esse replay, com o animator e o coco compilados
- [x] T1 feita e com push às 18:05 (51914d1..09a5547): 372 testes passam, instruções -2,1 % em média; acima do limite só
  `method_call` +1,26 % e `call_m_typed` +1,21 % (registos do clang), aceite; `.text` +15 KB
- [x] **T2 (J59) aceite**, 20:52, ramo `j59-paginas`; junta em `j62-lacunas` (ce88eb2). Corrida na
  nuvem 51663550754: 371 testes passam, com ASAN também, e os 239 programas com recolha forçada não caem. 33 programas contra 09a5547:
  instruções -0,92 % em média, pior +0,11 %; `objs` -5,4 % (tempo -10 %), `strings_many` -4,7 % (-11 %), `binary_trees` -5,3 % (-7 %),
  `bigheap` -2,8 % (-4 %). Memória de pico +1 a 3 %. As faltas de página do `bigheap` voltaram ao normal (25,5 k)
- [x] T5b escrita e revista: `string`, `operator`, `functools`, `itertools`, `bisect`, `textwrap`, `statistics` (11 programas iguais ao
  CPython, `tests/manual/modapps/run.sh`). Falta embutir (T5a). O `copy.py` é provisório: o `deepcopy` marca as listas de origem
  enquanto corre e não copia instâncias; refazer em C++ (tabela por endereço, sem tocar na origem) antes de embutir.
- [x] T5e/f em parte: `csv`, `datetime`, `logging`, `collections` (sem `deque`) escritos, 17 programas iguais ao CPython. Por fazer
  em C++: hora local em `time` (`localtime`, `strftime`) para `datetime.now()`; `deque`; rever `collections` depois do `__delitem__`.
- [x] T6 em parte: caça a bugs feita, `J63_caca_natural.md`: 0 de 8 scripts naturais correm à primeira; a J62 foi reescrita com isso
- [x] T5d escrita e revista: `re` em `libzen/modules_new/builtin_re.cpp` (111 717 de 112 000 padrões iguais ao CPython, os outros são recusas
  claras; +89 KB, opção `ZEN_MODULE_RE`). Integrar na T5a pelos passos do `J60_re_log.md`, **depois** de o `match` servir como nome (J62 B8);
  verificar o `obj_owns` novo da J59 com `Pattern` e `Match`
- [x] T5c/e em C++ escritos e revistos por leitura: `deque`, `copy`, `base64`, `hashlib`, `zlib` (só crc32/adler32). **Nunca ligados nem
  corridos**, só verificados com `check_syntax.sh`. Integração e comandos de amanhã em `J60_cpp_log.md`
- [x] **T3 (J62)**, 01:15, commit ec327b2, corrida 51698998322: 411 de 411 testes, ASAN e recolha forçada; `natural2/*.first.py` **8 de 8**
  (eram 0); `natural3` 9 de 10; TheAlgorithms 798 iguais (eram 542, contagem de outra ferramenta); instruções -3,4 % em média, pior +0,84 %. O chefe
  correu um programa próprio com 40 casos: igual ao CPython à primeira. Animator e cocoshape avisados. Adotado: tuplos escritos como
  tuplos (2e13514), `KeyError` (5ca6c16), variáveis de classe partilhadas (e82dfec), `readlines` com `\n` (c44ae72), `"a" + 1` `TypeError` (ec327b2)
- [x] **Antes do `main`:** `J65_revisao.md` 1 a 6 e 12 corrigidos; o chefe correu-os às 04:30 no binário da corrida 51722010064 (a797ef7), e também 7, 8, 9 e 11. Sobra
  pequena na 4: `C.__members__["X"] = 5` já não rebenta, mas `list(C)` perde o membro sem erro (no CPython é `TypeError`)
- [x] **J64** fechada às 04:40, corrida 51724819702 (437 testes, ASAN, recolha forçada, MSVC, web, medição): 1 191 664 bytes (+11,1 %), instruções -7,8 %
  em média de 37 programas; pior `lib_struct` +28,7 % (por ver). **Candidato a `main`: dcb4866 em `j62-lacunas`**, que não leva mais nada; o `ci.yml` completo
  é a corrida 51726286355, **verde em tudo** às 04:55. Falta correr os scripts dos projetos (de manhã); não se junta antes. Tem ainda a falha antiga
  `open(p,"w").write(s)` seguido de leitura dá vazio, que se corrige em `j66-lazy`. O que vem depois está no ramo `j66-lazy` (iteradores preguiçosos, `lib_struct`, `pow`, `__members__`), até às 06:30.
- [x] J64, como começou, 01:20: agente novo na VM (`+`/`-` acima de 64 bits, tamanho, `traceback`...), log `J64_vm_log.md`; e um revisor independente
  de 09a5547..ec327b2, só leitura
- [x] **T5a (J60) e o tamanho (J61 ponto 4)** feitos e provados na nuvem, 21:45 (corridas 51672077510 e 51670798788, `J61_J60_log.md`):
  371 testes passam, ASAN também. Binário sem símbolos, contra 1 073 008 bytes em 09a5547: normal 1 204 048 (+12,2 %) com `re`, `deque`, `copy`,
  `base64`, `hashlib`, `zlib` (com `decompress`, sem miniz) e 13 módulos em zenpy; pequeno 789 552 (-26,4 %). Sem os cortes seria +46 %. Velocidade:
  -0,04 % em média de 39 programas; `lib_compile` +1,53 % de instruções, tempo -0,2 %: aceite, é só ao importar sete módulos.
- [x] **T4 (J61), todas as plataformas**, 23:34: corrida 51685565070 verde em MSVC (382), web (381), Linux e ASAN; macOS, Android e mingw
  verdes em 51672613282. Falta uma corrida final do `ci.yml` completo no fim da noite
- [x] **Scripts dos projetos**, 00:32: 3247 compilados com o antigo e o novo; nenhum deixou de compilar, 240 passaram a compilar
  (`J62_scripts_dos_projetos.md`). Correr os jogos fica por fazer (precisa dos hosts compilados)
- [x] **T6**, 1.ª volta: 10 programas naturais novos, 2 de 10 à primeira, 7 de 10 com a VM em curso (`J64_caca_2.md` tem o que falta, por
  frequência: `b"..."`, `threading.Thread`, `globals()`, duas classes de base, `traceback`)
- [x] **Tamanho, 2.ª volta**, 02:35 (corrida 51705689807): normal 1 142 512 (**+6,5 %** face a 09a5547, alvo +15 %), pequeno 756 800
  (**-29,5 %**), completo 1 265 456 (+17,9 %), com todos os módulos. `re` de 104 para 58 KB; um só ciclo do interpretador em vez de dois. `lib_hash` +3,5 %
  de instruções (+1,8 % de tempo), aceite. J65 linhas 1, 3 (biblioteca) e 10 corrigidas (abc4694), menores da biblioteca (a27e082); MSVC, web e ASAN verdes
- [x] **TheAlgorithms**, 04:23, corrida 51722010064: iguais 798 -> 827, falham 74 -> 42, diferentes 25 -> 29 (`J66_algorithms.md`). Testes, ASAN, web, MSVC
  verdes; normal 1 179 376 bytes. O vermelho `15-gc-skip-main` é de uma opção desligada, dois testes contam com o limiar antigo. Entraram `unittest`,
  `optparse`, `urllib.parse`, `timeit`. Em curso: plano dos iteradores preguiçosos (`J66_lazy.md`), só documento
- Decidido: `"a" + 1` passa a `TypeError`, como no CPython (só três usos à vista em 3247 scripts, todos testes do zenpy)
- Decisões do utilizador: ligar `ZEN_NO_LIBSTDCXX` nos releases (arranque com -73 % de instruções; falta experimentar com o plugin `zwv`);
  o `re` custa 103 KB no perfil normal (sem ele seria +2,6 %), fica dentro enquanto não disser o contrário.
- Mudanças que se notam em scripts existentes, para dizer ao utilizador: `json.dumps` escapa os acentos como o CPython (`ensure_ascii=False`
  dá o antigo); `input()` no fim da entrada dá `EOFError`; `os.path.dirname("c.png")` é `""`. Decisão dele: `readlines()` guardar o `\n`.
- [ ] T3  - [ ] T4  - [ ] T5  - [ ] T6
