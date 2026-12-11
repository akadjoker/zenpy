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
