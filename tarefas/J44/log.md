# J44 — registo

Tarefa: `tarefas/J44_apps_jogos.md`. Ramo `j44-apps-jogos` a partir do `j40-sem-jit` (`b0d38bd`).

## 44a — o host e o pong (2026-12-11)

### O que entrou
- `tests/manual/gamehost/gamehost.cpp` (alvo `gamehost` em `tests/cpp/CMakeLists.txt`): motor sem janela a partir do
  mock do `test_node_engine.cpp` (não mudou). O README da pasta descreve o que o host faz e o formato das cenas e do
  input. Em resumo: tipos `Node`, `Node3D`, `Body3D` (física de caixas, `body_entered`, ressalto), `Camera3D`,
  `MeshInstance3D` com `Color`, `Sound` e `Particles` que só contam; cenas e prefabs em texto, scripts do disco,
  `change_scene` no fim do frame, `instantiate`, meta que passa entre cenas e VMs; ObjectDB com tombstones; listeners
  de nós libertados desligados no `emit`; `math.random` com semente do host; input gravado; erros registados com
  ficheiro e linha e o jogo continua; digest FNV-1a; um VM por cena (`--vm-per-scene`) ou um para o jogo todo;
  `--mem` e `--collect`.
- `tests/manual/gamehost/pong/`: `menu` → `game` → `credits` → `menu` em ciclo. Raquete esquerda pelo input gravado
  (`input.txt`, repete a cada 600 frames), direita pela IA, bola com física simples, vitória aos 7. Cada volta passa por:
  - `queue_free` durante o `_process`/`_physics_process`: a bola de cada golo (renomeada `OldBall` antes), as
    faíscas que se apagam sozinhas aos 20 frames, o `Marker` do menu;
  - `instantiate` de prefabs: uma bola nova a cada golo (`ball.scene`), uma faísca a cada toque na raquete
    (`spark.scene`), com o `_ready` a correr dentro do callback de quem a cria;
  - sinais ligados a métodos de nós que vão ser libertados: a bola e as faíscas ouvem o `round_reset` do jogo, que é
    emitido no frame a seguir ao golo, já com a bola velha libertada (os listeners mortos contam como `dead`);
  - referências velhas: os créditos usam a bola guardada em `set_meta("last_ball")` pelo jogo, e o menu usa o
    `Marker` que libertou; as duas dão erro dentro de um `try` (contam como `stale`), nunca crash;
  - um erro de propósito por volta (`ZeroDivisionError` no `Game._process` ao 3.º golo), registado pelo host, e o jogo
    continua;
  - um nó feito pelo script (`Node3D()`) que entra na árvore e outro que nunca entra (libertado pelo GC).
- `tests/manual/gamehost/probes/`: `nested_errors.scene` (bugs 171 e 172) e `stale_refs.scene` (usos de nós
  libertados por propriedades e métodos; mostrou o bug 173).

### Bugs encontrados (entradas no `bugs.md`)
- **171 (GRAVE, corrigido).** Um nativo chamado do script volta a chamar o script (`call_fn`, `make_instance`,
  operador), o callee falha e o host limpa o erro: os frames do callee ficavam na fibra e o chamador continuava com um
  frame a mais (`print` repetido, `y = f()` a dar `<object>`, script parado sem mensagem). É o que um `emit` de sinais
  faz com um listener que falha. Causa: `call_fn_bound`, `make_instance(klass, args, n)` e `invoke_operator` não
  repunham o `frame_count` (os dois `invoke` já o faziam). Correção: `VM::drop_failed_frames` (fecha os upvalues
  abertos e repõe a profundidade) nos cinco pontos de entrada. Teste `test_host_swallows_callback_error`: os casos do
  `call_fn` e de uma closure criada pelo callee que falha dão errado sem a correção; o do `__init__` passava já sem ela
  (fica como guarda).
- **172 (média, por corrigir).** O erro de um callback chamado por um nativo perde-se se houver um `try` mais acima: o
  `handler_in_reach()` vê o `try` abaixo da fronteira do nativo, o erro fica pendente sem ser escrito, e o host que o
  limpa perde-o (nem mensagem nem exceção). Não corrigi: precisa de uma decisão (uma API pública para o host escrever
  a exceção pendente, ou outra regra), porque a `key` de um `sorted` que falha tem de chegar ao `try` do script. No
  `gamehost` aparece como "signal failed with no error text".
- **173 (GRAVE, corrigido).** Um método nativo que chama `runtime_error()` e volta com 0 ou 1 (um `void` do
  `zen_bind`, o `add_child` do mock) deixava o script continuar depois do erro. As chamadas globais verificavam o
  `had_error_`; os métodos (`OP_INVOKE`, vtable, `super()`), as funções de módulo e as propriedades não. Correção:
  esses sítios saem pelo caminho do erro com o `had_error_` posto. Teste `test_native_raises_and_returns` (os três
  casos falham sem a correção).

Notas que não são bugs do zen:
- O `math.random` do zen usa o relógio e não tem semente: um motor determinístico tem de o trocar (o host monta o seu
  `math` com o `random` trocado).
- O `zen_bind` não tem métodos variádicos nem parâmetros opcionais: daí `emit` / `emit_with` e o `get_meta(k, d)` com o
  valor por omissão obrigatório.
- O traceback vem do frame mais interior para fora (o host lê a primeira linha `File`).
- Os pontos seguros do GC estão nos ciclos, nas chamadas entre funções de script e nas alocações sem pausa. As
  callbacks de um jogo assim são código direito que chama sobretudo nativos: com `ZEN_GC_STRESS_EVERY=50` o build-stress
  recolhe pouco (17 vezes em 10 000 frames). Por isso juntei o `--collect` (recolha completa entre as fases de cada
  frame) e uma corrida com `ZEN_GC_STRESS_EVERY=1` (894 recolhas). Em Release, com um VM, há 8 recolhas em 300 000
  frames e a memória fica estável.

### Verificações (pong, 10 000 frames, 15 voltas, 47 cenas carregadas, 16 erros de propósito)
| | um VM | um VM por cena |
|---|---|---|
| Release, duas corridas | `00f532be206ecd5e` nas duas | `00f532be206ecd5e` nas duas |
| `build-stress`, `ZEN_GC_STRESS_EVERY=50` | igual | igual |
| `build-stress`, `ZEN_GC_STRESS_EVERY=50` e `--collect` | igual | igual |
| `build-stress`, `ZEN_GC_STRESS_EVERY=1` | igual (894 recolhas) | igual |
| valgrind (memcheck, fugas definitivas), 10 000 frames, stress 50 e `--collect` | 0 erros, mesmo digest | 0 erros, mesmo digest |

O valgrind correu também em 600 e 1500 frames (as corridas curtas que a tarefa pede): 0 erros.

Corrida longa (Release, 300 000 frames, 442 voltas, 1328 cenas):
| | início | meio (150 000) | fim |
|---|---|---|---|
| um VM: RSS / heap do GC / nós vivos | 5028 KB / 776 KB / 7 | 6180 KB / 1589 KB / 74 | 6228 KB / 1236 KB / 45 |
| um VM por cena: RSS / heap do GC / nós vivos | 5012 KB / 776 KB / 7 | 5796 KB / 1047 KB / 17 | 5888 KB / 1050 KB / 14 |

Com um VM o heap oscila entre 0,9 e 1,6 MB (8 recolhas em 300 000 frames: os nós órfãos do menu esperam pela recolha
seguinte) e o RSS pára nos ~6,2 MB; com um VM por cena cada VM morre com a sua cena. Não cresce.

Tempo por frame (Release, 10 000 frames, `uptime` com load 4,4): um VM 0,0033–0,0045 ms; um VM por cena
0,0061–0,0070 ms (cria um VM, liga os tipos e lê os scripts a cada cena). Em 300 000 frames: 0,0036 e 0,0060 ms.

Depois das correções do VM: `test_embedding` 343/343 (com os 6 casos novos), `test_multi_vm` 3/3, `test_node_engine`
76/76, `test_bind` 34/34, `test_gc_native` 11/11, `test_script_info` 10/10, teste 210 igual ao `python3`, 32 testes
numerados de exceções / métodos / propriedades / módulos, os 113 de `tests/errors/`, e o headless, softbody e
physics2d com a mesma saída de antes. Sem bateria.

## 44a2 — o bug 172 e o teste do `invoke_operator` (2026-12-11)

### O que mudou
- Regra: **um erro só fica calado quando chega a um `except`.** O `VM::clear_error()` (agora fora de linha, em
  `builtin_exceptions.cpp`) escreve a exceção retida que ainda não foi escrita (`had_error_`, sem `fatal_error_`,
  `pending_exception_` não nil) como não apanhada e só depois limpa. Sem API pública nova.
- O texto saiu do `report_uncaught` para um `write_uncaught` privado; o `report_uncaught` = `write_uncaught` + a fibra
  em `FIBER_ERROR`. O `clear_error` só escreve: a fibra fica como está (o host pode limpar dentro de uma corrotina).
- O `take_exception` usa a limpeza calada privada `discard_error()`. O `git grep clear_error` não mostra outros
  chamadores na libzen, nos módulos nem nos bindings (só os testes e o `gamehost`). Os sítios que repõem o
  `had_error_` à mão (`call_fn`, `invoke`, `sorted`, `debug_value_text`, imports) não consomem exceções retidas: não
  mudaram.
- `gamehost`: o `check()` chama o `clear_error()` **antes** de ler o texto capturado (é lá que sai agora a mensagem do
  172). O ramo "failed with no error text" ficou, como erro do host. O `probes/nested_errors.scene` mostra agora as
  duas mensagens reais: `nested_errors.py:10` (AttributeError) e `nested_errors.py:20` (o listener, ZeroDivisionError).
- `docs/zenpy_sandbox.md`: a regra numa frase. `bugs.md` 172: CORRIGIDO, com a correção.

### Testes (`test_host_clear_error_writes` no `test_embedding`)
1. `try: swallow_call(bad)` / `except`: a mensagem sai uma vez, o `except` não corre, o código a seguir corre.
   **Falha sem a correção** (nenhuma mensagem).
2. Sem `try`: a mensagem sai uma vez, não duas.
3. Um nativo que vê o erro e devolve -1 com um `try` acima: o `except ZeroDivisionError` corre, sem mensagem.
4. Guardas: a `key` de um `sorted` que falha chega ao `except`; um `for` sobre `__iter__`/`__next__` acaba com
   `StopIteration` sem mensagem; `hasattr`/`getattr(x, n, d)` de um atributo que não existe ficam calados.
5. 171 no `invoke_operator`: um nativo chama o `invoke_operator(x, SLOT_STR)` para um `__str__` que falha, limpa e
   devolve 3; `[step(), swallow_str(Loud()), step()]` dá `[1, 3, 2]`. **Falha sem a correção do 171** (tirei o
   `drop_failed_frames` do `invoke_operator`): `[1, 3, <object>]`.

### Verificação
`test_embedding` 348/348, `test_multi_vm` 3/3, `test_node_engine` 76/76, os 113 de `tests/errors/`. Pong, 10 000
frames, `--digest-every 500`: `00f532be206ecd5e` com um VM e com um VM por cena (o pong não tem `try` acima de um
`emit` que falhe: não mudou).

## 44b — shooter (2026-12-11)

### O jogo (`tests/manual/gamehost/shooter/`)
Nave pelo input gravado (`input.txt`, LEFT / RIGHT, SPACE dispara 5 balas a cada 4 frames; repete a cada 720 frames),
ondas de inimigos que entram em grupos pelo topo, balas dos dois lados, faíscas, e o ciclo `game` → `gameover` (60
frames) → `game` quando a nave perde as 4 vidas. Uma onda nova a cada 1000 pontos; a densidade pára na onda 8.
`./run.sh GAMEHOST [opções]` corre-o com as chaves do digest.
- **Corrotinas.** O cérebro de cada inimigo é um gerador (`brain` → `move` → `wait`, `strafe` → `move`) retomado com
  `next()` no `_process`, e uma vez mais a cada `pulse` do `Spawner` (dentro do callback de um sinal, por baixo do
  `emit`). Por onda: geradores que acabam (`StopIteration`, o inimigo sai: `gdone`); um que levanta um erro de
  propósito (`ZeroDivisionError`, reportado pelo host) e cujo `next()` seguinte acaba limpo (`gerr` = número desses
  erros); inimigos mortos com o gerador suspenso num sub-gerador, guardado numa lista do `Spawner` e retomado uma vez
  depois de o nó morrer (`held_ran` quando só faz `yield`, `held_err` quando toca no nó libertado: erro de referência
  velha dentro do `try`, nunca crash); os outros ficam abandonados com o `try`/`finally` aberto (`aband`). O `Hud`
  retoma o seu gerador `blinker` dentro do callback do `score_changed`.
- **Sinais em cadeia.** `Enemy.died` → `Score.add_kill` → `score_changed` → `Hud.on_score` → (a cada 1000 pontos)
  `wave_up` → `Spawner.on_wave_up` e `Tracker.on_wave`, que volta a ligar os listeners do `score_changed` que está a
  ser emitido. No `score_changed`: `once` desliga-se a si próprio; `cutter` desliga o seguinte (`victim` = 0: não
  corre); `adder` liga `late`, que só corre a partir do `emit` seguinte; `failing` levanta um `IndexError` a cada 9
  chamadas, com o `emit` dentro de um `try` (o 172 corrigido mostra a mensagem: `signals.py:91`). No `died`: o 2.º
  listener faz `queue_free` do emissor ou, um em cada três, `free()` já; o 3.º (`tail`) só corre quando o emissor não
  foi libertado (`tail` = `kills` − `freed_in_emit`, confere). O `try` à volta do `emit` no `Enemy.hit` e no `pulse`
  nunca corre (`die_caught` = `pulse_caught` = 0).
- **Libertações no mesmo frame.** O inimigo e o filho `Shield` com `queue_free` no mesmo frame, nas duas ordens;
  inimigos libertados (`free()`) ou postos na fila (`queue_free`) enquanto esperam na fila do `instantiate` do
  `Spawner` (`cancel`); a bala inimiga que acerta na nave faz `free()` no passo da física, e a nave usa-a no
  `_process` (`stale`); faíscas que fazem `free()` a si próprias a meio da travessia do `_process`.
- Balas dos dois lados que se encontram: os dois `_body_entered` correm e as duas morrem no mesmo passo (`clash`).

### O que entrou no host
- `free()` (o `Object.free()` do Godot): o nó e os filhos saem já; recusado na raiz da cena.
- Correções do próprio host que a 44b pisava: a fila do `queue_free` guardava ponteiros e o `flush` lia o `id` de um
  nó já apagado com o pai (pai e filho no mesmo frame: uso de memória libertada no host); o `walk` e o `body_entered`
  voltavam a usar o nó depois de chamar o script. Agora a fila guarda ids, e a travessia e as colisões verificam por id.
- `emit`: um listener desligado por outro durante o `emit` já não corre (como o Godot 4); um ligado durante o `emit`
  só corre no seguinte (já era assim).
- `layer` / `mask` nos `Body3D` (por omissão 1 / 1: o pong não muda); `KEY_LEFT` / `KEY_RIGHT`;
  `get_tree().count(k, n)`; contadores de nós (criados, libertados, pico de vivos, máximo criado e libertado num frame
  dentro da cena); `--digest-keys` (linha do digest genérica); tempo por frame de cada troço nas linhas do `--mem`.
- O pong dá o mesmo digest (`00f532be206ecd5e`) com o host novo.

### Bugs
- **174 (GRAVE, corrigido).** O `invoke` por slot (o do `_process`), o `invoke` por nome e o `__init__` do
  `make_instance` não limpavam os registos do callee; o GC lia o que lá estava (valores velhos de chamadas anteriores,
  que podem apontar para objetos recolhidos, ou memória nunca escrita). Visto pelo valgrind (stress 50 e `--collect`).
  Teste `test_host_call_clears_registers` (os três casos falham sem a correção).
- **175 (GRAVE, corrigido).** O `VM::make_instance(klass, args, n)` procurava o construtor por `"init"` e nunca corria
  o `__init__` de uma classe do script; o ramo nativo, que nunca tinha corrido, passava o `self` no sítio errado e
  rebentava no `exc_init` quando passou a correr. Achado ao escrever o teste do 174. O caso do `__init__` do teste do
  171 não corria nada; agora corre.
- **176 (para decidir).** Dois erros de propósito do shooter ficaram calados: `self.not_there` dá `None` (bug 134) e
  `{"a": 1}["x"]` dá `None` fora do modo estrito (documentado). Escrito no `bugs.md` para decidires; o shooter usa um
  `IndexError`.
- Limitação documentada: sem `yield from` (`docs/zenpy_python_compat.md`); os sub-comportamentos usam
  `for _s in sub(): yield _s`, que deixa o gerador suspenso num sub-gerador da mesma forma. Também: `yield` sozinho
  pede `yield None`, e o `math.min` dá float (usei o `min`).

### Números (Release, `uptime` load ~1)
- Carga: pico de **926 nós vivos**; até **56 nós criados** e **41 libertados** num só frame dentro da cena; em 10 000
  frames 50 419 nós criados, 1290 inimigos mortos, 141 ondas, 8 jogos, 216 erros de propósito reportados (94 dos
  geradores, 122 do listener `failing`), 2713 listeners mortos desligados.
- Tempo por frame: 0,24 ms em média (0,23–0,25 ms por troço de 10 000 frames, com 67 a 843 nós vivos no fim de cada
  troço; a média por troço não separa o custo por nó). O `build-stress` com stress 50 faz 0,29 ms.
- Corrida longa, 100 000 frames, digest `4baeca9e23641bbc` nos dois modos, 23,7 s:

| | início | meio (50 000) | fim |
|---|---|---|---|
| um VM: RSS / heap do GC / nós vivos | 5252 KB / 864 KB / 15 | 21552 KB / 8054 KB / 685 | 21612 KB / 2719 KB / 209 |
| um VM por cena: RSS / heap do GC / nós vivos | 5204 KB / 864 KB / 15 | 15908 KB / 8081 KB / 685 | 15964 KB / 2470 KB / 209 |

  Com um VM o RSS pára nos ~21,5 MB a partir do frame 10 000 e o heap do GC oscila entre 2,7 e 12,8 MB (419 recolhas);
  com um VM por cena (139 VMs) fica entre 14,8 e 16,8 MB. Não cresce.

### Verificações (shooter, 10 000 frames, `--digest-every 500`)
| | um VM | um VM por cena |
|---|---|---|
| Release, duas corridas | `1306f9c1ecab38a4` nas duas | `1306f9c1ecab38a4` nas duas |
| `build-stress`, `ZEN_GC_STRESS_EVERY=50` | igual | igual |
| `build-stress`, `ZEN_GC_STRESS_EVERY=50` e `--collect` | igual | igual |
| `build-stress`, `ZEN_GC_STRESS_EVERY=1` (1,35 milhões de recolhas com um VM) | igual | igual |
| valgrind (memcheck, fugas definitivas), 1500 frames, stress 50 e `--collect` | 0 erros depois do 174 (1 antes), digest igual ao Release | 0 erros |

Nota: o valgrind tem de ter `--trace-children=yes` com o `run.sh` (faz `exec`); sem isso não vê o `gamehost`.

Depois das correções: `test_embedding` 352/352, `test_multi_vm` 3/3, `test_node_engine` 76/76, `test_bind` 34/34,
`test_gc_native` 11/11, `test_script_info` 10/10, os 113 de `tests/errors/`, 26 numerados de classes, exceções,
geradores e GC (exit 0), e 5 de exceções iguais ao `python3` (o 105 difere por ser específico do zen, como antes). O
pong dá `00f532be206ecd5e` nos dois modos. Sem bateria.

### Abaixo do pedido
- `yield from` não existe no zen; usei o contorno documentado (acima).
- O valgrind correu em 1500 frames, não nos 10 000.
- O tempo por frame é por troço de 10 000 frames ao lado dos nós vivos no fim do troço, não por frame com os nós desse
  frame.

## 44b2 — os erros calados (176): modo estrito no host e o 134 fechado (2026-12-11)

Decisão do Luis depois da 44b: as duas coisas.
- **Modo estrito no `gamehost` por omissão** (`vm->set_strict(true)` antes de compilar; `--lenient` desliga). O pong
  (`00f532be206ecd5e`), o shooter (`1306f9c1ecab38a4`) e as sondas dão o mesmo digest: os jogos não dependiam de
  nada tolerante.
- **Bug 134 fechado em todos os modos.** Um campo sem valor no corpo da classe começa no sentinela `missing`
  (`new_instance`; `None` no corpo da classe continua a ser um valor). As leituras por índice (`GETFIELD_IDX`,
  `GETFIELD_IDXC`, `GETFIELD_MUL`, `GETFIELD_SUB`, `FIELD_MULADD`) testam o sentinela com a macro `ZEN_FIELD_PRESENT`:
  o valor da classe se o houver (o caso do `del`), senão o mesmo `AttributeError` da leitura por nome; o `IDXC` cai na
  palavra por nome. Os leitores diretos fora do interpretador são classes nativas que testam o tipo ou preenchem os
  campos ao criar.
- Custo (`perf stat -r 5`, Release): `bench/py/objects.py` 4,20 → 4,48 G instruções (+6,7%), 1,016 → 1,066 G ciclos
  (+5,0%); `game_frame.py` 7,46 → 7,79 G (+4,3%), 2,096 → 2,141 G ciclos (+2,2%). A J30 tinha medido 13% só no `IDXC`
  (efeito de disposição do interpretador); hoje fica abaixo. Se for preciso recuperar: o compilador emitir a leitura
  verificada só para campos que o `__init__` não atribui sempre.
- Testes: `tests/211_unset_field_attribute_error.py` (igual ao `python3`: antes, campo atribuído mais tarde, nome
  errado, as três formas fundidas, de fora, `None` do corpo, depois do `del`); sonda
  `probes/silent_errors.scene` (`KeyError`, `AttributeError`, `AttributeError`, `5`).
- Verificação: `test_embedding` 352/352, `test_multi_vm`, `test_node_engine`, `test_bind`, `test_gc_native`,
  `test_script_info`, os 113 de `tests/errors/`, 55 numerados de classes, campos, exceções e geradores (exit 0; 14
  comparados com o `python3`, as diferenças são testes próprios do zen em que o Python falha), shooter no build-stress
  (50 e `--collect` nos dois modos, 1) com o mesmo digest, valgrind 1500 frames sem erros.

## 44c — começo (2026-12-11), parado no bug 177

A tarefa só tinha um parágrafo; o primeiro passo foi o caso de dois VMs vivos com os tipos do motor ligados pelo
`zen_bind` em ambos, que é o que o `gamehost` (e um motor com editor) faz. Reprodutor mínimo
(`probes/two_vms_bind.cpp`): com os dois vivos corre; destruído o VM do jogo, o editor rebenta (`exit 139`, valgrind:
leitura de memória libertada pelo `~VM` do outro). Causa: o `ClassOf<C>::klass` do `zen_bind` é um por tipo C++, não
por VM. Bug 177 no `bugs.md`, com a correção proposta. Não corrigido: mexe no desenho do `zen_bind`; parei para
decisão. O recarregar de scripts (o outro ponto da 44c) não depende disto e ainda não foi feito.

## 44c — 1. revisão do 134 e bug 178 (2026-12-11)

- `instance_field` (`object.h`) e o `del` (`vm_dispatch.cpp`): só `unset`/`missing` contam como "a classe não tem
  valor"; um `None` da classe é um valor. O `del` marca o campo `missing` e a leitura mostra o valor da classe; um
  segundo `del` dá `AttributeError` (como o Python). Os outros sítios que decidem isto já usavam o `instance_field` ou
  o teste `unset`/`missing`.
- Daí saiu outro defeito do mesmo trabalho: o `grow_field_defaults` (um campo dinâmico acrescentado a uma instância)
  enchia os lugares novos com `None` em vez de `unset`, e o `del` de um campo normal noutra instância passava a
  mostrar `None` (visto no teste 140). Corrigido; caso no 211.
- O `ZEN_FIELD_PRESENT` do `GETFIELD_MUL`/`SUB` e do `FIELD_MULADD` passou para o caminho lento. A revisão supunha que
  o sentinela falhava o teste numérico, mas o `is_numeric_type` é `type <= VAL_FLOAT`, que inclui `None` e `bool`:
  com o teste fora, o sentinela passava como 0. Isto mostrou o **bug 178** (já existia): `self.s * k` com `s = None`
  dava `0.0`, o `FIELD_MULADD` somava 0 calado, `True * 3` dava `3.0`. Correção: o caminho rápido das três formas aceita
  só int e float (`ZEN_INT_OR_FLOAT`, uma comparação de intervalo); o resto vai à palavra normal. Teste 212.
- Números (`perf stat -r 5`): `objects` instruções 4,199 → 4,480 (1.ª versão) → 4,260 G (+1,4%), ciclos 1,016 → 1,066 →
  1,045–1,056 G (+3–4%); `game_frame` instruções 7,464 → 7,785 → 7,485 G (+0,3%), ciclos 2,096 → 2,141 → 2,170–2,190 G
  (+3,5–4,5%). As instruções voltaram; os ciclos não, e no `game_frame` sobem com menos instruções: disposição do
  interpretador (como a J30 viu). Não fiz a análise do `__init__` no compilador (fora do pedido).
- Verificação: testes C++ todos, os 113 de `errors/`, 56 numerados (exit 0), 140 / 211 / 212 e outros 7 iguais ao
  `python3`, pong e shooter com os mesmos digests, sonda `silent_errors` certa.

## 44c — 2. bug 177 (2026-12-11): feito, parado no bench (sem commit)

### A correção (no working tree, sem commit)
- `ObjClass::cpp_type_id` (0 = nenhum), no enchimento a seguir ao `num_fields` (offset 36: nenhum offset muda e fica na
  linha do `parent`, que a verificação percorre). Na 1.ª versão estava no fim da estrutura (offset 488).
- `ClassOf<T>` deixa de ter `klass`: `id()` (um número de processo, contador atómico na primeira utilização) e o nome
  copiado para as mensagens. `detail::instance_is_type(v, id)` pela cadeia de pais; o `Arg<C*>::check` usa-o e não
  precisa do VM. `bind::class_of<C>(vm)` e `bind::is_a<C>(v)` para os hosts.
- `VM::bound_class(id)` (inline, vetor indexado pelo id) e `set_bound_class`, que o `ClassDef<T>::end()` chama; o vetor
  é raiz do GC e libertado no `~VM`. O `wrap` usa a classe do próprio VM; sem bind nesse VM: `TypeError`, nil. O `ctor`
  não usa o registo (a instância é da classe chamada, que já é a desse VM).
- Cabeçalho do `zen_bind.hpp`: a nota de limitação saiu; regra nova (um bind por VM; os tipos são reconhecidos em
  todos).
- Utilizadores do `ClassOf<...>::klass`: `gamehost.cpp`, `test_node_engine.cpp`, `test_bind.cpp` passaram a
  `class_of` / `is_a`.
- Testes no `test_multi_vm` (6/6, limpo no valgrind): o jogo é destruído e o editor continua a criar, passar e
  devolver objetos (3 voltas, com subclasse do script); A liga, B liga depois, A faz `wrap` e a instância tem a classe
  de A; um VM sem bind dá erro no `wrap`. O reprodutor `probes/two_vms_bind.cpp` corre até ao fim (antes: `exit 139`) e
  está limpo no valgrind. Os testes C++ todos passam; pong, shooter e sondas com os mesmos digests.

### O bench (`test_node_engine --bench`, ns): parado aqui
Medições sequenciais deram +2 a +6% em várias linhas, mas com muito ruído (load 1,8). Por isso compilei o
`test_node_engine` do `db5dbf5` numa worktree e alternei A (antes) / B (depois), 6 corridas de cada, medianas:

| | antes | depois | |
|---|---|---|---|
| (b) `set_position(position()+Vec3)` | 55,1 | 55,8 | +1,3% |
| (d) `_process` vazio | 13,1 | 12,9 | −1,1% |
| (e) `self.position = self.position + Vec3` | 56,5 | 57,0 | +0,8% |
| (f) `self.position.x += dt` | 43,5 | 43,5 | 0,0% |
| `find_child` + identidade | 17,4 | 18,2 | **+4,9%** (intervalos 16,8–17,6 / 17,8–18,5) |
| `get_parent` + identidade | 13,3 | 13,4 | +1,1% |
| `get_child_count` (verificação do receptor + chamada nativa) | 9,7 | 9,7 | 0,0% |
| host só (`findChild` + `instance_for`, C++ puro) | 5,8 | 6,2 | **+6,9%** |
| `emit` para 10 000 listeners | 25,0 | 24,5 | −2,0% |

O `find_child` passa dos 2%. Mas a linha "host só" não passa por nada do que mudou (é uma procura no `objectdb` em
C++) e piora mais: é a disposição do código do binário, como na J30 e no 134. O `get_child_count`, que faz a mesma
verificação do receptor (`instance_is_type`) que o `find_child`, fica igual. Parei para decisão, sem commit.

Decisão (Luis): aprovado. O `find_child` +4,9% foi aceite pela linha de controlo "host só" (C++ puro, não toca no que
mudou, +6,9%) e pelo `get_child_count` (a mesma verificação do receptor, igual): é disposição do código.

Commit `3b6dfe8`.

## 44c — 3. recarregar um script com a cena viva (2026-12-11)

### O que entrou no host
- `reload_script(ficheiro, fonte)` no fim do frame (depois do `flush`, antes da mudança de cena): lê `fonte`, compila
  com o nome `ficheiro` e corre o módulo no VM vivo. Para cada nó com um script desse ficheiro (a árvore e os órfãos),
  na ordem da árvore: uma instância da classe nova (`make_instance_borrowed`), os campos copiados por nome (só os que
  a classe nova declara e cujo valor não é o da classe velha: assim uma mudança de valor no corpo da classe, como o
  `ai_speed` da v2, chega à instância), presa ao nó no ObjectDB, sem `_ready`. A instância velha fica sem
  `native_data`.
- Uma fonte que não compila: erro com o texto do compilador (`Compiler::error_line/error_message`: o compilador
  escreve na saída de erro do processo, não no `print_err` do VM; não é bug, há esta API) e a versão velha fica.
- O host guarda a fonte atual de cada ficheiro (`script_source`): um VM criado depois (`--vm-per-scene`) compila a
  mesma versão. Sem isto os dois modos divergiam.
- `--reload-at F:ficheiro=fonte`, `--reload-every N:ficheiro=fonte1,fonte2,...`; `reloads` e `reload_fail` na linha
  do `--digest-keys` quando há reloads.
- Os contadores de nós do `--digest-keys` contam só os nós que o motor regista: o `Node3D()` órfão do menu do pong é
  libertado pelo GC em alturas que dependem do modo de VM e fazia os dois modos divergir (só nos contadores). O
  shooter e o pong dão os mesmos digests de antes.

### A app (o pong)
- `paddle.py` (v1) ganhou um gerador `pulse()` retomado a cada `_process` (toca em `self.position` a cada 120 passos),
  `read_touches()` e `_flash = 0.0` no corpo da classe; o `Game` guarda `right.read_touches` (método ligado) e
  `lambda: right._touches` (closure) da raquete da direita e chama-os a cada frame dentro de um `try`. Sem reload o
  pong dá o mesmo digest (`00f532be206ecd5e`).
- `paddle_v2.py`: a IA com outra zona morta e `ai_speed = 5.5`, campos novos `_boosts` e `_glow` (com valor no corpo da
  classe) e `_combo` (sem: o `on_hit` apanha o `AttributeError`), sem o `_flash`, outro `pulse()`.
- `paddle_bad.py`: um erro de sintaxe.
- `./reload.sh GAMEHOST`: v2, erro de sintaxe, v1, à vez, a cada 97 frames.

### O que cada caso faz (um reload v1 → v2 no frame 400, para ver um de cada vez)
- **Sinal ligado a um método da instância velha** (`body_entered` → `on_body` da raquete): no `emit` seguinte o
  host desliga-o como listener morto (`dead` sobe). A instância nova não está ligada (o `_ready` não corre): os toques
  deixam de contar até a cena acabar.
- **Gerador da classe velha suspenso** (o campo `_pulse`, copiado): o `next()` do `_process` novo continua o código
  velho na instância velha; ao tocar num nativo dá erro de referência velha ("position: receiver is not a native
  object", uma vez por raquete), o `next()` seguinte dá `StopIteration` e o `_process` começa um gerador da versão
  nova (`pulse_restart`).
- **Método ligado guardado noutro nó** (`self._touches_of = right.read_touches`): corre o código velho na instância
  velha; toca em `position` e dá a referência velha a cada frame (`cb_stale` 94 até a cena acabar); sem crash.
- **Closure** (`lambda: right._touches`): lê o campo da instância velha, congelado (5).
- **Erro de sintaxe**: "reload (scripts/paddle_bad.py) does not compile: scripts/paddle.py:3: Expected ':' before
  block." e o jogo continua com a versão que tinha.
- **Campo que a versão velha não tinha e só o `_ready` atribui**: não existe na instância recarregada
  (`AttributeError`). Visto primeiro com o `_flash` ao voltar da v2 para a v1 (886 erros em 3000 frames); por isso a
  v1 dá-lhe um valor no corpo da classe. O `_combo` da v2 mostra o caso apanhado.
- Cenas novas depois do reload usam a versão atual nos dois modos de VM.

### Números
- 100 reloads seguidos (um por frame, o mesmo script, cena `game`): RSS 5272 → 6148 KB, heap do GC 961 → 1584 KB (2
  recolhas). 1000: RSS 6532 KB, heap 1163 KB (15 recolhas). 10 000: RSS 6604 KB, heap 1241 KB (138 recolhas). Estável:
  as classes velhas são recolhidas.
- Corrida longa com reloads (`reload.sh`, 100 000 frames, 687 reloads, 343 falhados de propósito):
  um VM RSS 5164 / 6716 / 6840 KB, heap 776 / 886 / 1375 KB (início / meio / fim); um VM por cena RSS 5044 / 6540 /
  6684 KB. 0,0054 ms/frame (um VM), 0,0074 (um por cena).

### Verificações (`reload.sh`, 10 000 frames)
| | um VM | um VM por cena |
|---|---|---|
| Release, duas corridas | `e9e6614fccb3769d` nas duas | igual |
| `build-stress` 50 / 50 e `--collect` / 1 | igual | igual |
| valgrind 1500 frames (stress 50, `--collect`) | 0 erros, digest do Release (`9b6744e86adbaf67`) | 0 erros |
| corrida longa 100 000 frames | `0e5e2355283b37e3` | igual |

O pong sem reload (`00f532be206ecd5e`) e o shooter (`1306f9c1ecab38a4`) não mudaram. Bugs novos do VM: nenhum.

## 44d — reload nos sítios difíceis (2026-12-11)

### O que entrou no host
- `get_tree().reload_script(ficheiro, fonte)`: o `reload_script` da 44c, chamado já, de dentro do script. O `run` do
  módulo novo vai para uma fibra própria (`run_nested`, já existia), por isso os frames de quem chamou ficam intactos.
  Devolve True se a versão nova entrou.
- Um topo que falha a meio: antes de correr o módulo, o host guarda os globais (por `ref`); se o módulo falhar, repõe
  os que mudaram e diz quais no erro (`[globals put back: Paddle,SPEED,EXTRA]`). Antes, a classe nova (definida antes
  da linha que falhou) ficava no global: com um VM, uma cena carregada depois usava-a; com um VM por cena, compilava a
  fonte guardada (a velha). Os dois modos divergiam. Defeito do host (da 44c), não do zen.
- `connect_by_name(sinal, nó, "método")` (ponto 4).
- `--editor ficheiro:Classe` (ponto 3): um segundo VM com os tipos do motor ligados, vivo a corrida toda, com
  `tick(frame)` a cada frame e os nativos `game_reload`, `game_hold`, `game_held`, `game_call`, `editor_class` (ver o
  README). O `g_host` passou a ser o host do VM que está a correr, trocado à volta de cada entrada no outro VM
  (`HostSwap`). O `drop_vm` esvazia as referências do editor ao VM do jogo antes de o destruir: o `zen::Ref` diz "Must
  not outlive the VM" e não tem outra proteção; é o host que tem de o garantir (não é bug).
- Sondas em `tests/manual/gamehost/probes/` (uma cena cada): `reload_mid_callback.scene`, `reload_in_emit.scene`,
  `editor_reload.scene`, `connect_by_name.scene`; o reprodutor C++ `two_vms_nested.cpp` (bugs 179 e 180).

### 1. Reload a meio de um callback, com frames da classe velha na pilha (`reload_mid_callback.scene`)
- **`Paddle._process` → `self.helper()` → reload (v1 → v2).** O `helper` e o `_process` velhos continuam até ao fim,
  com o código velho e a instância velha. `self.hits += 1` e `self.notes.append(...)` funcionam (campos normais da
  instância velha). `self.other()` dá o método da classe velha (`v1.other`); `type(self).VERSION` é 1; o global
  `Paddle` já é a v2 (`Paddle.VERSION` 2, `SPEED` 2). `self.position` e `self.get_parent()` dão a referência velha
  (`RuntimeError: position: receiver is not a native object`), apanhável. No frame seguinte o nó tem a instância v2:
  `hits` 0 (a escrita do frame velho foi feita depois da cópia dos campos: perde-se) e `notes` com a entrada escrita
  depois do reload (a lista é o mesmo objeto, partilhado pelas duas instâncias).
- **`Root._process` → `pad.on_hit()` (v2) → `Notifier.notify()` → reload (v2 → v3).** O `notify` volta True; o
  `on_hit` v2 continua (código v2, instância v2 velha), `self.other()` dá `v2.other`, `self.position` dá a referência
  velha; volta ao `Root` com `"v2.on_hit"`. A referência `pad` que o `Root` tinha é a instância velha: `pad.on_hit()`
  outra vez corre o código v2 e rebenta no `get_parent()` (referência velha; dentro de um `try` na sonda). O
  `get_node("Pad")` dá a v3, com os `hits` copiados (10).
- **Topo que falha a meio (`rmc_paddle_half.py`: `SPEED = 99`, `class Paddle`, `EXTRA = ...`, `1 // 0`), com o frame do
  `Root` na pilha.** O `reload_script` volta False; o erro sai com ficheiro e linha; os globais ficam como antes
  (`Paddle.VERSION` 3, `SPEED` 3, `EXTRA` não existe: `NameError`); o nó fica com a instância v3; um nó feito depois
  (`instantiate("pad.scene")`) tem a v3. Sem a reposição dos globais, o `Paddle` global seria o da fonte que falhou
  (VERSION 99) e os dois modos de VM divergiam (ver acima).
- **GC.** A classe velha só está viva pelos frames e pela instância velha: a sonda chama `collect()` dentro do `helper`
  e do `on_hit` velhos, logo a seguir ao reload, e continua a usar métodos e atributos de classe velhos. Sem erros no
  Release, no `build-stress` com `EVERY=1` (com e sem `--collect`) e no valgrind. Nenhum bug do VM.

### 2. Reload a meio de um `emit` e dentro de um gerador (`reload_in_emit.scene`)
- **5 listeners do `ping` (L1, L2 da classe `Lis`, O1 de `Other`, L3 de `Lis`, O2); o L2 recarrega `rie_lis.py`.** O
  `emit` guardou os listeners antes de começar: o L3 (já instância velha) corre o código v1 na instância velha
  (`is_valid(self)` False, nativos dão referência velha), O1 e O2 correm normalmente. No `emit` seguinte os três de
  `Lis` (L1 e L2 também: as suas ligações são a métodos das instâncias velhas) são desligados como mortos e só correm
  O1 e O2. As instâncias novas não estão ligadas (o `_ready` não corre). É o modo do `connect` (ver o ponto 4).
- **Um listener recarrega o script do emissor (O1 no `pong` do `Hub`).** O resto do `emit` continua (o nó emissor
  está vivo): O2 corre, e o `Hub.after_pong` (método da instância velha do `Hub`) corre o código v1 com
  `is_valid(self)` False. Volta ao `_process` v1 do `Hub`, que continua; o `self.get_node(...)` seguinte dá a referência
  velha. No frame seguinte o `Hub` v2 emite: O1 e O2 correm, o `after_pong` velho é desligado como morto.
- **Gerador da classe recarregada que chama o reload no próprio corpo e faz `yield`.** O `next()` volta com o valor
  do `yield` velho; o gerador continua o código v1 na instância v1 (o nativo dá referência velha a partir daí). O campo
  `g` foi copiado para a instância v2, que o retoma pelo `_process` v2 e de dentro do `emit` do `Ticker` (uma
  `lambda`, não um método ligado, por isso não morre): `v1 step 4..10`, sempre o código velho. Sem crash, também com o
  `collect()` dentro do corpo do gerador logo a seguir ao reload.
- **Gerador suspenso dentro de `try`/`finally`, instância recarregada para uma v2 sem esse campo.** O gerador fica só
  com a instância velha, que fica sem referências; dois `collect()` logo a seguir e outro dois frames depois: o
  `finally` **nunca** corre (`fin_ran` nunca é posto). É o documentado em `docs/zenpy_python_compat.md` ("A generator
  that is abandoned ... never runs its `finally`"; não há `close()`). O Python corre-o no `close()` ou na recolha.
  Não é bug; fica a diferença.
- 4 listeners mortos no digest (`dead=4`). Nenhum bug do VM.

### 3. Dois VMs vivos, editor e jogo (`editor_reload.scene` com `--editor`)
**Auditoria do estado global e `thread_local` (feita antes das sondas)** — libzen (`libzen/src`, `libzen/include`,
módulos `builtin_*.cpp`):

| estado | onde | veredicto |
|---|---|---|
| `active_vm` (`thread_local VM *`): o VM com que o código dos dicionários chama o `__hash__`/`__eq__` de uma chave instância | `vm_dispatch.cpp` | **bug 179** (posto pelo `execute` e nunca reposto) |
| `import_frames` / `import_depth` (`thread_local`): os módulos a meio do import, procurados pelo nome | `vm.cpp` | **bug 180** (sem o VM dono) |
| cache do `classify_format` (`thread_local`, 64 entradas) | `builtin_exceptions.cpp` | seguro: chave é o texto do formato (endereço, hash, tamanho); o resultado não depende do VM |
| `nat_math_random` estado (`thread_local`) | `builtin_math.cpp` | seguro (memória); os VMs da mesma thread partilham o gerador (não é determinístico de qualquer forma; o `gamehost` troca-o) |
| `c_stack_low` limite da pilha C (`thread_local`) | `stack_bounds.cpp` | seguro: propriedade da thread |
| `PrintGuard` pilha/profundidade (`thread_local`) | `text_internal.h` | seguro: ponteiros só comparados, empilha/desempilha por RAII; um VM a imprimir dentro de um `__repr__` do outro só soma profundidade |
| `values_deep_equal` pilha de pares (`thread_local`) | `memory.cpp` | seguro (o mesmo padrão); o erro de profundidade usa o `active_vm` (179) |
| tabela de sockets (`thread_local`, handles inteiros) | `builtin_net.cpp` | seguro quanto à memória; nota: os VMs da mesma thread partilham os números (um pode usar/fechar o socket do outro) e um VM destruído não fecha os seus |
| `g_open_defer_emfile` / `g_open_emfile_hit` (`static`) | `builtin_base.cpp` | seguro: só à volta do construtor nativo do `File`, que não chama script |
| `gc_stress_due` contadores (`static`) | `memory.cpp` | seguro: só no build de stress, um contador de processo |
| `get_ws_table`, tabelas do arena (`static`, preenchidas uma vez com os mesmos valores) | `memory.h`, `zen_arena.h` | seguro |
| `debug_table` (`static`, endereços de rótulos) | `vm_execute.inl` | seguro: constante depois de preenchida |
| `g_prof_*` (`static`) | `vm_dispatch.cpp` | seguro: só com `ZEN_OPCODE_PROFILE` |
| `g_writer` / `g_writer_user` | `zen_host_output.cpp` | seguro: só com `ZEN_HOST_OUTPUT`, saída de processo por desenho, sem VM |
| `g_orphan*` (com trinco) | `process_posix.cpp` | seguro: processos filhos, sem VM |
| `ClassOf<T>::id()`, `ClassOf<T>::name`, `FnName<F>::buf`, `next_type_id` | `zen_bind.hpp` | seguro: iguais em todos os VMs (o 177 tirou o `klass`) |
| strings internadas, selectores, globais, `exception_classes_`, estado do `random` | `VM` / `GC` | seguro: por VM |

No `gamehost` (host, não libzen): `g_host` (o host do VM que corre: trocado pelo `HostSwap`), `g_errbuf` (texto do
erro, partilhado: cada entrada limpa antes e lê depois), `g_world` (o mundo é de todos).

**Os dois bugs** (reprodutor `probes/two_vms_nested.cpp`; entradas no `bugs.md`; corrigidos com teste):
- **179.** Depois de um nativo de A fazer B correr código, `d[K(2)]` de um dicionário de A corria o `__eq__` de A no
  VM B (B escrevia "TypeError: isinstance() arg 2 must be a class", A recebia `None`; `K(1) in d` dava False). Correção:
  o `execute` repõe o VM do `execute` de fora (profundidade `thread_local`); fora de qualquer `execute` fica o último;
  o `~VM` limpa-o se for ele.
- **180.** A importa `m`; o topo de `m` faz B correr `import m`: B recebia um módulo montado com os índices e o
  snapshot de A sobre os seus globais (`m.WHO`: AttributeError, o módulo tinha os builtins de B). Correção: cada
  frame de import guarda o VM e só esse o encontra.
- Testes no `test_multi_vm` (8/8; os dois novos falham sem as correções: tirei-as à mão, compilei, vi-os falhar,
  repus).

**Os casos (a sonda; os mesmos resultados com um VM e com um VM por cena, exceto onde se diz):**
- **O editor manda recarregar a meio do seu callback** (`Editor.tick` → `game_reload("ed_pad.py", "ed_pad_v2.py")`):
  o VM do jogo corre o topo do script novo dentro do nativo do editor; o topo da v2 usa um dicionário com chaves
  instância (`assert _d[Key(2)] == "g2"`: passa). De volta ao editor, os seus valores estão certos (`[1, 2, 3]`,
  `d[Key(2)]` = `two`, `Key(1) in d` True: isto é o 179, que falhava antes). `collect()` no editor logo a seguir.
- **O import cruzado (180, a forma real):** o editor importa `ed_shared`, cujo topo faz o jogo recarregar o
  `ed_tool.py` para uma v2 que importa `ed_shared`: o jogo corre a sua cópia do módulo (`tool v2 shared`).
- **O mesmo ficheiro nos dois VMs, reload só num:** o editor carregou o `ed_pad.py` (`editor_class`) antes do reload
  do jogo: continua com `VERSION` 1 depois do reload para v2, depois da mudança de cena e depois de o jogo voltar à
  v1; um `editor_class` outra vez dá a mesma classe (o ficheiro corre uma vez por VM).
- **Referências do editor (`zen::Ref`) a instâncias do jogo:** depois do reload a referência guardada fica `stale`
  (instância velha sem `native_data`) e o `game_call(…, "version")` ainda corre o método velho (`pad v1`, só script);
  uma referência nova dá `pad v2`. Mudança de cena no frame 4: com um VM as duas ficam `stale` e os métodos de script
  ainda correm; **com um VM por cena** o VM do jogo é destruído, o host esvaziou-as antes e ficam `dead`: o
  `game_call` dá "game_call: reference 1 is dead (its VM is gone)" (apanhado), sem crash. O editor continua: segura a
  `Pad` da cena nova e recarrega-a no VM novo.
- O valgrind (com `EVERY=1` e `--collect`) está limpo nos dois modos.

### 4. Sinais ligados como no Godot (`connect_by_name.scene`)
- O `Hub` liga o `hit` ao `L` das duas formas (`connect(…, l.on_hit)` e `connect_by_name(…, l, "on_hit")`) e ao `Gone`
  por nome. Frame 2: o primeiro listener (por instância, v1) recarrega o `cbn_lis.py` para v2 a meio do `emit`; o
  segundo (por nome) já corre o `on_hit` v2 nesse mesmo `emit`, e o `Gone` também. No `emit` seguinte a ligação por
  instância é desligada como morta; as duas por nome correm a v2.
- Frame 4, v3 sem `on_hit`: cada ligação por nome dá o erro "signal hit: Lis has no method 'on_hit'
  (connect_by_name)" e o `emit` continua; o jogo continua. Frame 5, de volta à v2: as ligações por nome voltam a
  correr (não foram desligadas).
- Frame 6, `Gone.free()`: a ligação por nome a um nó libertado é desligada como morta no `emit` seguinte. `dead=2`.

### Verificações
| | Release | `build-stress` `EVERY=1` | `EVERY=1` e `--collect` | valgrind (stress `EVERY=1`, `--collect`, fugas definitivas) |
|---|---|---|---|---|
| `reload_mid_callback` | sem crash | saída igual | igual | 0 erros, saída igual |
| `reload_in_emit` | sem crash | igual | igual | 0 erros |
| `editor_reload` (um VM) | sem crash | igual | igual | 0 erros |
| `editor_reload` (`--vm-per-scene`) | sem crash | igual | igual | 0 erros |
| `connect_by_name` | sem crash | igual | igual | 0 erros |
| `two_vms_nested.cpp` (Release) | casos certos | | | 0 erros |

O stress com `EVERY=1` recolhe pouco nestas sondas (18 recolhas na `reload_mid_callback`: só nas alocações fora de
pausa, como na 44a); por isso as sondas chamam `collect()` nos frames velhos, logo a seguir a cada reload.

Digests de referência (Release, 10 000 frames, um VM e um VM por cena): pong `00f532be206ecd5e`, shooter
`1306f9c1ecab38a4`, `reload.sh` `e9e6614fccb3769d` (também no `build-stress` com `EVERY=1`). As sondas da 44a/b dão o
que os cabeçalhos esperam. Testes C++ (Release, recompilados): `test_embedding` 352/352, `test_node_engine` 76/76,
`test_bind` 34/34, `test_gc_native` 11/11, `test_multi_vm` 8/8 (também no `build-stress` com `EVERY=1`). Sem bateria.

### Abaixo do pedido / notas
- O `finally` de um gerador abandonado não corre nunca (documentado); não mexi.
- O `zen::Ref` não protege contra viver mais do que o VM (documentado); o `gamehost` esvazia as referências do editor
  no `drop_vm`. Uma referência fraca da API (que sabe que o VM morreu) seria desenho novo.
- Bugs novos do VM: 179 e 180 (corrigidos). Defeito do host corrigido: os globais de um topo que falha a meio.

## 44e — as duas pontas da auditoria e o fecho (2026-12-11)

### 1. Sockets por VM (`builtin_net.cpp`)
- Cada entrada da `sock_table` guarda o VM que a abriu (`owner`). O `get_sock_fd(vm, handle)` dá -1 para um handle de
  outro VM, como para um fechado: o `send`, `recv`, `set_blocking`, `poll`, `close`, … desse VM falham como com um
  handle fechado.
- `net_close_vm_sockets(vm)` fecha os que são dele; o `~VM` chama-a, a seguir ao `forget_active_vm`, dentro de
  `#ifndef ZEN_NO_MODULE_NET` (o `net` é um módulo opcional: com ele desligado o VM não pode referir a função).
- Teste no `test_multi_vm` (só Linux: conta `/proc/self/fd`): A cria dois sockets UDP sem `bind` (sem rede); B não
  consegue usar (`set_blocking`) nem fechar (`close`) os handles de A; destruir B não fecha nada; A continua a usá-los;
  destruir A fecha os dois. **Falha sem a correção** (voltei o `builtin_net.cpp` e o `vm.cpp` ao HEAD, compilei: 8/9;
  repus: 9/9). Limpo no valgrind.
- Commit `4453b98`.

### 2. O limite do `active_vm` fora do `execute()`
- `bugs.md` 181 (limite conhecido, sem correção) e um comentário ao lado do `active_vm` em `vm_dispatch.cpp`.
  Procurei os chamadores: no zenpy, fora da libzen, só o `test_embedding` (chave string, dentro de um nativo); no
  prisma3d, nenhum. Commit `7691132`.

### 3. Bateria completa e merge
#### Primeira corrida: falhou um teste; parado antes do merge
- `./run_tests.sh` com os binários do `build-release` (recompilado inteiro antes; `ZEN`, `EMBED`, `MULTIVM`, … a
  apontar para `build-release/bin`: o `bin/` da raiz é de setembro/dezembro 9). **338 passaram, 1 falhou, 339 no
  total, 16,5 s.** Os 7 testes C++ passaram.
- Falhou o `tests/63_annotations_isnot_comprehensions.py`, linha 60: `assert root.tag == None` com `tag: str` (anotação
  sem valor no corpo da classe) dá agora `AttributeError: 'Node' object has no attribute 'tag'`.
- Causa: o fecho do bug 134 na 44b2 (`19a4e2f`): um campo sem valor começa no sentinela `missing` e lê-se como
  `AttributeError`. O teste 63 é mais antigo e afirmava o comportamento de antes (`None`). O CPython dá o mesmo que o
  zen agora (`AttributeError`, confirmado com o `python3`). Não é da 44e; não estava nas verificações da 44b2/44c, que
  não correram a bateria.
- Não corrigi (a regra: não pôr a bateria verde às cegas). A correção provável é mudar a linha 60 do teste 63 para
  esperar o `AttributeError`, como o Python. Fica para decisão. Sem merge, sem digests desta ronda.

#### O teste 63 (decisão do Luis) e a segunda corrida
- `tests/63_annotations_isnot_comprehensions.py`: a linha 60 espera agora o `AttributeError` de `root.tag` (um
  `try`/`except AttributeError` com um `assert` de que levantou), como o Python; a outra metade
  (`assert Node(5).left == None`) fica. Commit `7aa02ca`.
- Bateria completa, uma vez, com o `build-release` (as variáveis do script a apontar para `build-release/bin`):
  **339 passaram, 0 falharam, 339 no total, 14,3 s**; os 7 testes C++ passaram.
- Nota (só a nota, o script não mudou): o `bin/` da raiz tem binários velhos (`zen` de 9 de dezembro;
  `test_embedding`, `test_gc_native` e `test_script_info` de setembro) e o `run_tests.sh` usa-os por omissão
  (`ZEN="${ZEN:-$ROOT/bin/zen}"`, `EMBED`, `INFO`, `GCNATIVE`, …). Sem as variáveis, a bateria testa esses e não o
  código atual; os testes C++ que lá não estão (`test_multi_vm`, `test_bind`, `test_node_engine`, `test_debug_hook`)
  saltam calados.
- Digests (Release, 10 000 frames), iguais com um VM e com um VM por cena: pong `00f532be206ecd5e`, `reload.sh`
  `e9e6614fccb3769d`, shooter `1306f9c1ecab38a4`.
- O `CHANGELOG.md` tem entradas por funcionalidade, não por ramo/ronda: não lhe toquei.
- Merge local: `git checkout main && git merge --ff-only j44-apps-jogos`, sem push.
