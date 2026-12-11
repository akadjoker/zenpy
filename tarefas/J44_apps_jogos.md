# J44: apps de jogo para apanhar bugs   (escrito a 2026-12-11, para o Sonnet; revisão pelo Opus)

Ramo novo `j44-apps-jogos` a partir do `j40-sem-jit`. Registo em `tarefas/J44/log.md` (PT-PT), uma secção `## 44x`
por tarefa. Commits em inglês.

## Porquê

O zenpy é a linguagem de script do kinetix, prisma3d, animator e cocos, no modelo do Godot. Os bugs que interessam são
os que um jogo encontra: mudar de cena, criar e destruir nós a cada frame, sinais, erros dentro de callbacks, vários
VMs. O último bug grave (o `VM::run` que não limpava os registos, corrigido no `j40-sem-jit`) era desta família e só
apareceu num host com dois VMs seguidos. Os testes numerados correm um script de cada vez num VM novo e nunca o
encontrariam.

Um exemplo real do estilo (prisma3d-demos, `games/pong3d/Assets/Scripts/ball.py`):

```python
class Ball(RigidBody3D):
    _speed = 9.0
    def _physics_process(self, delta):
        v = self.get_linear_velocity()
        length = math.hypot(v.x, v.z)
        ...
        self.set_linear_velocity(Vec3(x * self._speed, 0.0, z * self._speed))
        if self.position.x > 9.5:
            self.get_parent().goal_scored(0)
    def _body_entered(self, other):
        if other.is_in_group("paddle"):
            other.on_hit()
            self.get_node("HitSound").play()
```

O `game.py` muda de cena com `self.get_tree().change_scene("Scenes/menu.scene.json")`.

## Regras para todas as tarefas

- **Encontrar bugs é o objetivo.** Para cada bug: o reprodutor mínimo (um `.py` ou um caso C++), a entrada no
  `bugs.md`, a causa. Se a causa for clara e a correção pequena, corrige com um teste; senão pára e diz-me.
- As apps são **determinísticas** (sem relógio, aleatório com semente fixa, input gravado num script) e imprimem um
  digest a cada N frames e no fim. O digest é a verificação.
- Um build de cada vez (`pgrep -x ninja`), com `nice`. Sem a bateria completa. Nenhuma verificação passa de ~2 min.
- Builds: `build-release` (já existe) e um `build-stress` novo (RelWithDebInfo, clang,
  `-DCMAKE_CXX_FLAGS=-DZEN_DEBUG_STRESS_GC`, `ZEN_BIN_DIR` próprio; `ZEN_GC_STRESS_EVERY=N` escolhe a frequência).
- Cada app é verificada de quatro formas:
  1. duas corridas no `build-release` dão o mesmo digest;
  2. o `build-stress` com `ZEN_GC_STRESS_EVERY=50` dá o mesmo digest que o Release;
  3. `valgrind` (memcheck) numa corrida curta (poucas centenas de frames) sem erros. Foi o valgrind que mostrou o
     bug do `VM::run`, quando o ASAN e o Debug passavam;
  4. corrida longa (por exemplo 100 000 frames, só Release): a memória do GC e o RSS estabilizam, não crescem a cada
     frame. Imprime os dois no início, a meio e no fim.
- **Parar no fim de cada tarefa** (44a, 44b, 44c) para revisão.

## 44a: o host e a primeira app (pong com fluxo de cenas)

### O host: `tests/manual/gamehost/`

Um executável C++ (`gamehost`, alvo no CMake dos testes manuais ou em `tests/cpp`, como achares melhor) que faz de
motor sem janela. Parte do mock do `tests/cpp/test_node_engine.cpp`: `Node`, `Node3D`, `SceneTree`, sinais,
`queue_free`, o ObjectDB (`instance_for`/`forget`), scripts presos a nós com `make_instance_borrowed`. Copia o que
precisares para o `gamehost`; **não mexas no `test_node_engine.cpp`**.

Acrescenta o que os jogos do prisma3d usam e o mock não tem:
- **Cenas em ficheiros.** Uma cena é um ficheiro de texto simples (o formato é teu, por exemplo uma linha por nó:
  caminho, tipo, script, propriedades). `change_scene(path)` liberta a cena atual no fim do frame (como o Godot) e
  carrega a nova, com os seus scripts lidos do disco.
- **Scripts por ficheiro**, como no prisma3d: cada script define uma classe que estende um tipo nativo.
- Tipos nativos com o que o pong3d usa: `Node3D` com `position`/`scale`; um `Body3D` com velocidade, colisões caixa a
  caixa e o sinal `body_entered`; `Camera3D`; um `Sound` e um `Particles` falsos (`play()`, `emit_burst(n)` só contam).
- `get_node("../Ball")` com caminhos relativos, grupos (`add_to_group`/`is_in_group`), `get_tree()`,
  `get_parent()`, `instantiate(path)` de uma cena-prefab.
- `Vec3` e `Color` como no prisma3d, e o `math` do zen (`math.lerp`, `clamp`, `random(a, b)`, `hypot`...).
- Input gravado: um ficheiro com as teclas por frame. `keyboard_check(k)` e `keyboard_check_pressed(k)` leem-no.
- `_ready`, `_process(delta)` e `_physics_process(delta)` com delta fixo (1/60).
- Erros: um erro num callback é reportado (ficheiro e linha, numa lista do host) e o jogo continua, como num motor.
  O host imprime os erros no fim e o digest inclui o número deles.
- Opção para correr **um VM por cena** (o VM é destruído no `change_scene` e criado outro) ou **um VM para o jogo
  todo**. As duas formas têm de dar o mesmo digest.
- `--frames N`, `--digest-every N`, `--input ficheiro`, `--vm-per-scene`.

### A app: `tests/manual/gamehost/pong/`

Um pong no estilo do `pong3d` e do `sceneflow` do prisma3d: cena `menu` → cena `game` (duas raquetes, uma por IA e
uma pelo input gravado, a bola com física simples, golos, partículas e sons falsos, vitória aos 7) → cena `credits` →
de volta ao `menu`, **em ciclo** até ao fim dos frames. Cada volta tem de passar por:
- `queue_free` de nós durante o `_process` (a bola de uma volta anterior, um nó de efeito que se apaga sozinho);
- `instantiate` de prefabs (faíscas, uma bola nova a cada golo);
- um sinal ligado a um método de um nó que vai ser libertado, e o sinal emitido depois;
- um script que guarda uma referência a um nó de outra cena e a usa depois do `change_scene` (tem de dar erro, não
  crash);
- um erro de propósito num callback uma vez por volta (por exemplo uma divisão por zero num ramo raro) e o jogo
  continua.

Digest: posições da bola e das raquetes arredondadas, marcador, contagens de sons e partículas, número de cenas
carregadas, número de erros.

### Pronto quando

- O `gamehost` e o pong correm 10 000 frames (dezenas de voltas de cena) nos dois modos de VM.
- As quatro verificações das regras passam, ou cada falha tem o seu bug no `bugs.md` e no log.
- O log diz o que o host faz, o formato das cenas, os números (tempo por frame, memória no início e no fim) e os bugs
  encontrados.


## Revisão da 44a (Opus, 2026-12-11)

Aprovada. O `drop_failed_frames` e as verificações do `had_error_` depois dos nativos estão certos; o fecho dos
upvalues acima da base é o que faltava (o caso da closure prova-o). Falta um caso: a correção do 171 no
`invoke_operator` não tem teste (é o caminho do `str(x)`/`len(x)` chamados por um nativo para um `__str__`/`__len__`
do script). As 15 voltas em vez de dezenas chegam; não encurtes o pong.

## 44a2: o bug 172 e o teste que falta

### A regra (decisão)

**Um erro só fica calado quando chega a um `except`.** Hoje a saída depende de haver um `try` algures acima do
nativo: sem `try` o erro é escrito na hora; com `try` fica retido em `pending_exception_` e, se o host o limpa, perde-se.
Um host não tem de saber se há um `try` no script para ter o mesmo comportamento.

Correção, sem API pública nova:
- `VM::clear_error()` (`vm.h`): se há uma exceção retida que não foi escrita (`had_error_`, sem `fatal_error_`,
  `pending_exception_` não nil), escreve-a como não apanhada (cabeçalho e traceback, o mesmo texto que sairia sem o
  `try`) e só depois limpa. O `clear_error()` é, na prática, a API do host: dentro da libzen só o `take_exception` o
  chama.
- O `take_exception` (a exceção foi consumida de propósito: `StopIteration` de um iterador, a `KeyError` de um
  `__missing__`, etc.) passa a usar uma limpeza calada privada (por exemplo `discard_error()`). Confirma que não há
  outros sítios na libzen, nos módulos e nos bindings (`git grep clear_error`) que consumam uma exceção de propósito;
  os que houver usam a limpeza calada.
- **Cuidado:** o `report_uncaught` marca a fibra atual como `FIBER_ERROR` quando não é a principal. Escrever no
  `clear_error` não pode mudar o estado da fibra (o host pode estar a limpar um erro dentro de uma corrotina que
  continua). Separa a escrita do texto da mudança de estado.
- O `exception_probe_` (iteração de instâncias) também retém exceções; com a regra, uma exceção retida pelo probe que o
  host limpa passa a ser escrita, e está certo.

Casos no `test_embedding` (no `test_host_swallows_callback_error` ou num teste novo):
1. `try: swallow_call(bad)` / `except: hit = 1`: a mensagem sai **uma vez** no `print_err`, o `except` não corre, o
   código a seguir à chamada corre.
2. Sem `try`: a mensagem sai uma vez (não duas: a que já foi escrita não volta a sair no `clear_error`).
3. Um nativo que chama o script, vê o erro e devolve -1, com um `try` acima: o `except` corre e **não** sai mensagem.
4. Guardas que não podem mudar: a `key` de um `sorted` que falha chega ao `except` do script; um `for` sobre uma
   instância com `__iter__`/`__next__` acaba com `StopIteration` sem mensagem; um `hasattr`/`getattr(x, n, d)` que
   falha por dentro fica calado.
5. O 171 no `invoke_operator`: um nativo que faz `str(x)` (ou chama o `invoke_operator` diretamente) para um
   `__str__` do script que falha, limpa o erro e devolve; o chamador continua certo (o mesmo padrão dos casos do
   `call_fn`). Diz no log se este caso falha sem a correção do 171.

No `gamehost`: o ramo "failed with no error text" do `check()` deixa de ser preciso. Mantém-no como erro do host (se
voltar a aparecer é um bug) e confirma que o `probes/nested_errors.scene` mostra a mensagem real do listener. O digest
do pong não pode mudar (o pong não tem `try` acima de um `emit` que falhe; se mudar, explica).

Documentação: o `docs/zenpy_sandbox.md` fala do `clear_error()`; diz lá a regra numa frase (um erro retido para um
`try` que o host limpa é escrito como não apanhado). Entrada 172 no `bugs.md` passa a CORRIGIDO.

Verificação: `test_embedding`, `test_multi_vm`, `test_node_engine`, os 113 de `tests/errors/`, o pong nos dois modos
de VM (o mesmo digest `00f532be206ecd5e`). Commit próprio.

## 44b: shooter (muitos nós a nascer e a morrer, sinais em cadeia, corrotinas)

App `tests/manual/gamehost/shooter/`, no mesmo host. Acrescenta ao host só o que a app precisar e diz no log o quê.

### O jogo
Uma nave pelo input gravado (anda e dispara), ondas de inimigos, balas dos dois lados, explosões. Uma cena `game` e uma
`gameover` que volta à `game` (o ciclo de cenas da 44a já está provado; aqui o peso está dentro da cena).

Carga, por frame no pico: **centenas de nós vivos e dezenas a nascer e a morrer** (balas que saem do ecrã, inimigos
mortos, faíscas). Imprime no log o pico de nós vivos e de nascimentos/mortes por frame que a app atinge; se ficar
abaixo de ~300 vivos e ~30 por frame, sobe as ondas.

### O que cada onda tem de exercitar
- **Corrotinas por inimigo.** O comportamento de cada inimigo é um gerador (`def brain(self): ... yield ...`)
  retomado com `next()` no `_process`: espera N frames (`for _ in range(n): yield`), anda, dispara, `yield from` de
  sub-comportamentos. Casos que têm de acontecer em cada onda:
  - o gerador acaba (`StopIteration`) e o inimigo sai de cena;
  - o gerador levanta um erro de propósito (um inimigo em cada onda): erro reportado pelo host, o jogo continua, e o
    `next()` seguinte desse gerador não rebenta;
  - o nó do inimigo é libertado (por uma bala) com o gerador suspenso no meio de um `yield from`; o gerador fica
    preso a outro objeto (uma lista do `Spawner`) e é retomado depois uma vez: tem de dar erro de referência velha
    ou acabar limpo, nunca crash;
  - um gerador retomado **de dentro de um callback de sinal** (por baixo do `emit`, que é nativo: a família do 167);
  - um gerador com `try`/`finally` suspenso dentro do `try` e abandonado (o nó morre e nunca mais é retomado).
- **Sinais em cadeia.** `Enemy.died` → `Score.add` → `score_changed` → `HUD` → (a cada 1000 pontos) `Spawner`
  muda de onda. Dentro de um `emit`:
  - um listener desliga-se a si próprio, e outro desliga o listener seguinte da lista;
  - um listener liga um listener novo ao mesmo sinal (não pode correr neste `emit`, ou diz no log o que o host faz);
  - um listener faz `queue_free` do emissor, e outro liberta-o já (acrescenta um `free()` imediato ao host, como o
    `Object.free()` do Godot, se ainda não houver);
  - um listener que falha (o 172 corrigido tem de mostrar a mensagem).
- **Libertações no mesmo frame.** Pai e filho com `queue_free` no mesmo frame, nas duas ordens; um nó libertado que
  ainda está na fila de `instantiate` do frame; um nó libertado entre o `_physics_process` e o `_process`.
- Balas com `body_entered` dos dois lados de uma colisão em que os dois morrem no mesmo passo.

### Digest e verificação
Digest: marcador, número da onda, pico e total de nós criados/libertados, inimigos mortos, geradores acabados /
com erro / abandonados, sinais emitidos e listeners mortos, número de erros, posição da nave arredondada.

As quatro verificações das regras, nos dois modos de VM. Para o `build-stress` usa **`ZEN_GC_STRESS_EVERY=1`** além
do 50 (a 44a mostrou que o 50 recolhe pouco num jogo) e o `--collect`. Corrida longa de 100 000 frames: memória do GC,
RSS e nós vivos no início, a meio e no fim. Tempo por frame com o número de nós vivos ao lado.

Os bugs, como sempre: reprodutor mínimo, entrada no `bugs.md` (a seguir ao 173), causa; corrige com teste se for
claro e pequeno, senão pára e diz-me.

### Pronto quando
- O shooter corre 10 000 frames nos dois modos de VM com o mesmo digest, e as verificações passam ou cada falha tem o
  seu bug.
- O log (`## 44b` em `tarefas/J44/log.md`) diz o que entrou no host, os números (pico de nós, tempo por frame,
  memória) e os bugs.
- **Pára no fim da 44b** para revisão.

## 44c (detalhe depois da revisão da 44b)

Ferramentas: recarregar um script com a cena viva (instâncias da classe antiga), dois VMs vivos ao mesmo tempo (um
"editor" e um "jogo") com referências do host a objetos de cada um, e um VM destruído enquanto o outro continua.

## Revisão do 134 e decisão do 177 (Opus, 2026-12-11)

### 134: aprovado, com duas coisas a fazer
1. **Regressão num caso de canto.** `class A: k = None`, `a = A()`, `a.k = 3`, `del a.k`, `print(a.k)`: o Python dá
   `None` (o valor da classe), o zen dá agora `AttributeError`. Causa: o `instance_field` (`object.h`, por volta da
   linha 694) faz `is_nil(d) ? val_missing_field() : d` e confunde "a classe pôs None" com "a classe não tem valor".
   Usa o mesmo teste do `memory.cpp` (`is_unset_default(d) || is_missing_field(d)`). Revê os outros sítios que decidem
   "a classe tem valor?" com `is_nil` (o `vm_dispatch.cpp` à volta das linhas 1546–1648). Junta o caso ao teste 211 e
   compara com o `python3`.
2. **Recuperar parte do custo.** No `GETFIELD_MUL`, no `GETFIELD_SUB` e no `FIELD_MULADD` o valor lido passa logo por um
   teste de tipo numérico, e o sentinela (um `VAL_NIL`) falha esse teste. Tira o `ZEN_FIELD_PRESENT` do caminho rápido
   desses três e põe-no só no caminho lento (antes do erro de tipo ou da chamada ao operador genérico). Só o
   `GETFIELD_IDX` simples fica com o compare. Mede outra vez o `objects` e o `game_frame` com o mesmo `perf stat` e
   escreve os números no `bugs.md` (134) ao lado dos anteriores. Não faças a análise do `__init__` no compilador.

### 177: aprovado como propões, com estes pormenores
- Marca do tipo C++: um id por tipo, de processo (por exemplo `ClassOf<C>::id`, um `int` atribuído por um contador na
  primeira utilização), guardado na `ObjClass` (`cpp_type_id`, 0 = nenhum).
- `instance_is` compara o id ao longo da cadeia de pais (uma classe do script que estende uma classe ligada tem de
  continuar a passar). O `Arg<C*>::check` deixa de precisar do VM.
- `wrap<C>(vm, ptr)` e o `ctor` procuram a classe **do próprio VM** num vetor indexado pelo id (`VM`, acesso O(1), sem
  hash: o `wrap` corre a cada `get_node`). Se o tipo não foi ligado nesse VM, erro claro, não a classe de outro VM.
- O `ClassOf<C>::klass` global desaparece. Tira a nota de limitação do cabeçalho do `zen_bind.hpp` e escreve a regra
  nova (um bind por VM; os tipos são reconhecidos por todos).
- Testes no `test_multi_vm`:
  1. dois VMs ligam o mesmo tipo; o jogo é destruído; o editor continua a criar, passar e devolver objetos desse tipo
     (o reprodutor `probes/two_vms_bind.cpp`, sem crash, e limpo no valgrind);
  2. sem destruir nada: o VM A liga o tipo, o B liga depois, e o A faz `wrap`. A instância tem de ter a classe do A
     (hoje fica com a do B: um objeto do heap de A com a classe no heap de B, que o GC de B pode libertar);
  3. um VM que não ligou o tipo e recebe um `wrap` dá erro, não crash.
- Mede o `test_node_engine --bench` antes e depois (o `wrap` e o `instance_is` estão no caminho quente do modelo
  Godot). Se piorar mais de 2 %, pára e diz-me.

Depois do 177, faz a outra parte da 44c (recarregar um script com a cena viva) como estava pedida e **pára no fim da
44c**.

### 44c, recarregar um script com a cena viva
Semântica do host, como o Godot: `reload_script(path)` (uma tecla no input gravado, ou `--reload-at FRAME:path`) lê e
compila o ficheiro outra vez no mesmo VM. Para cada nó com esse script, o host cria uma instância da classe nova, copia
os campos com o mesmo nome da instância velha, prende a nova ao nó (ObjectDB) e **não** corre o `_ready`. A instância
velha fica órfã, sem `native_data`. Uma app pequena (o pong serve) em que a versão 2 de um script muda um método,
acrescenta um campo e tira outro. A meio do jogo:
- um sinal ainda ligado a um método da instância velha é emitido;
- um gerador da classe velha, suspenso, é retomado depois do reload;
- uma closure ou um método ligado (`f = self.on_hit`) guardado noutro nó é chamado;
- o script novo tem um erro de sintaxe: o reload falha com mensagem e o jogo continua com a versão velha;
- recarrega o mesmo script 100 vezes seguidas (memória estável, o GC liberta as classes velhas).
Nenhum destes casos pode dar crash. Diz no log o que cada um faz (erro de referência velha, corre o código velho, ...).
O digest do jogo com reloads é determinista e passa nas quatro verificações.

## Revisão da 44c (Opus, 2026-12-11)

Aprovada. O reload no fim do frame está coberto (stress 1 e 50, valgrind, 10 000 reloads sem crescer). Diferença para
o Godot, que é do host e não do zen: no Godot o reload troca o script **do mesmo objeto** e as ligações de sinais
(objeto + nome do método) sobrevivem; no `gamehost` a ligação é a um método da instância e morre no reload. Fica como
está, mas a 44d acrescenta o outro modo (ver abaixo).

## 44d: reload nos sítios difíceis

O reload no fim do frame é o caminho calmo. Os bugs de hoje (172, 174–178) vieram de juntar coisas: um nativo que
chama o script, o GC, dois VMs, as formas fundidas. Esta tarefa junta o reload a cada uma delas. Para todos os casos:
nada de crash; diz no log o que acontece (código velho continua, referência velha, erro); `ZEN_GC_STRESS_EVERY=1` e
valgrind numa corrida curta de cada sonda. As sondas ficam em `tests/manual/gamehost/probes/` (uma cena cada) e o
host ganha um nativo `reload_script(file, source)` que os scripts podem chamar (`get_tree().reload_script(...)`).

### 1. Reload a meio de um callback, com frames da classe velha na pilha
- `Paddle._process` → `self.helper()` → `get_tree().reload_script("paddle.py", "v2")` → volta ao `helper` e ao
  `_process` velhos, que continuam: leem e escrevem campos de `self` (a instância velha, já sem `native_data`), chamam
  outros métodos de `self` (da classe velha), tocam em nativos (`self.position`: referência velha).
- O mesmo, com o reload chamado de dentro de um método de **outra** classe que está no meio de uma chamada a um método
  da classe recarregada (`A._process` → `paddle.on_hit()` → `B.notify()` → reload).
- Um reload cujo código de topo **falha a meio** (a classe já foi definida, um global a seguir rebenta) com frames
  velhos na pilha: o host tem de manter a versão velha; diz o que fica nos globais.
- Com `ZEN_GC_STRESS_EVERY=1`: a classe velha só está viva pelos frames e pela instância velha. Se o GC a recolher com
  frames ainda a usá-la, é um bug do VM.

### 2. Reload a meio de um `emit` e dentro de um gerador
- Um sinal com 5 listeners, de três instâncias da classe recarregada e duas de outra; o 2.º listener faz o reload. Os
  listeners 3–5 já são instâncias velhas (para os da classe recarregada): o host tem de os tratar como mortos ou correr
  o código velho, sem crash. Diz o que faz.
- Um listener que faz o reload do script **do emissor**.
- Um gerador da classe recarregada que chama o reload no seu próprio corpo e depois faz `yield`; é retomado nos frames
  seguintes (pelo `_process` e de dentro de um `emit`, a família do 167).
- Um gerador suspenso dentro de `try`/`finally` cuja instância é recarregada: o `finally` corre quando? (quando o
  gerador é recolhido, nunca? Diz o que acontece; o Python corre-o no `close()`/recolha.)

### 3. Reload com dois VMs vivos (editor e jogo)
- Dois VMs no mesmo processo, os dois com os tipos do motor ligados (o 177 já o permite). O "editor" tem um nativo que
  manda recarregar um script no VM do "jogo". Casos:
  - o editor chama esse nativo **a meio de um callback do editor** (o VM do editor está dentro de um nativo enquanto o
    VM do jogo corre o código de topo do script novo): um VM a correr dentro de um nativo do outro;
  - o mesmo ficheiro de script carregado nos dois VMs; o reload só num deles; o outro não pode mudar;
  - o editor guarda referências do host (`zen::Ref`) a instâncias do jogo; reload no jogo; depois o VM do jogo é
    destruído e o editor continua (as referências do editor têm de ficar mortas sem crash).
- **Auditoria barata, antes de escrever as sondas:** procura estado mutável global ou `thread_local` na libzen e nos
  módulos (`static` fora de funções `const`, `static` locais que guardam ponteiros para objetos ou VMs, caches de
  strings internadas, o `current VM` de qualquer helper). Cada um é um candidato a bug quando um VM corre dentro de um
  nativo do outro. Lista-os no log com o veredicto (seguro / bug).

### 4. Sinais ligados como no Godot (objeto + nome do método)
Acrescenta ao host um segundo modo de ligação, `connect_by_name(signal, target_node, "method")`, que no `emit` procura o
método na instância **atual** do nó. Com este modo, depois do reload o sinal chama o método novo. Uma sonda com os dois
modos lado a lado e um reload a meio; o mesmo com o método removido na v2 (erro claro, o jogo continua).

### Pronto quando
- As sondas dos quatro pontos correm sem crash em Release, no `build-stress` com `EVERY=1` e no valgrind.
- O log (`## 44d`) diz, caso a caso, o que acontece, e a auditoria do estado global.
- Bugs: reprodutor mínimo, entrada no `bugs.md` a seguir ao 178, causa; corrige com teste se for claro e pequeno,
  senão pára e diz-me.
- **Pára no fim da 44d.**

## Revisão da 44d (Opus, 2026-12-11)

Aprovada. As correções do 179 e do 180 estão certas: a libzen não tem `longjmp` nem `throw`, por isso a profundidade
do `execute()` não fica dessincronizada, e o caso A→B→A está coberto. Digests confirmados depois de recompilar o
`gamehost` em Release: pong `00f532be206ecd5e`, `reload.sh` `e9e6614fccb3769d`, shooter `1306f9c1ecab38a4`, iguais
com um VM e com um VM por cena. As diferenças para o Python (o `finally` de um gerador abandonado; uma escrita simples
num frame velho perde-se) ficam como estão.

**Decisão:** a J44 fecha aqui. A última ronda só encontrou bugs pela auditoria, não pelas apps, e o 179/180 tocam no
modelo editor + jogo dos motores; têm de chegar ao `main`. Falta a 44e (duas pontas da auditoria) e o merge.

## 44e: as duas pontas da auditoria e o fecho da J44

### 1. Sockets por VM (`libzen/src/builtin_net.cpp`)
A tabela `sock_table` é por thread e os VMs da mesma thread partilham-na: um VM pode usar ou fechar o socket do outro
pelo número, e um VM destruído deixa os seus abertos (no editor + jogo, uma fuga cada vez que o jogo é destruído).
- Cada entrada guarda o VM que a abriu. Um handle de outro VM é inválido para este (o mesmo erro que um handle
  fechado).
- O `~VM` fecha os sockets que são dele (uma função da `builtin_net` chamada do destrutor, como o
  `forget_active_vm`).
- Teste no `test_multi_vm`: dois VMs na mesma thread; B não consegue usar nem fechar o handle de A; destruir A fecha
  o fd (por exemplo `fcntl(fd, F_GETFD)` a falhar com `EBADF` depois, ou contar os fds abertos em `/proc/self/fd`).
  Não precisa de rede: um socket UDP ligado a `127.0.0.1` chega.

### 2. Registar o limite do `active_vm` fora do `execute()`
No `bugs.md`, a seguir ao 180, uma entrada **181 (limite conhecido, sem correção)**: um `map_get`/`map_set` com uma
chave instância chamado pelo host entre corridas usa o último VM que correu, não o dono do dicionário (a família do
179). Hoje ninguém fora da libzen chama esses dois (procurado no zenpy e no prisma3d). Se aparecer um chamador, a
correção é uma variante que recebe o VM. Um comentário curto ao lado do `active_vm` em `vm_dispatch.cpp` a apontar
para o 181.

### 3. Fecho: bateria completa uma vez e merge local no `main`
Depois de 1 e 2 com commit:
- A bateria completa, **uma vez**: `./run_tests.sh` (Release). Se falhar alguma coisa, pára e diz-me o quê; não
  corrijas às cegas para a pôr verde.
- Os três digests de referência outra vez (os dois modos de VM).
- Se tudo passar: `git checkout main && git merge --ff-only j44-apps-jogos` (o `main` é antepassado do
  `j44-apps-jogos` e o `j40-sem-jit` também, por isso é um fast-forward). **Não faças push.**
- Uma linha no `CHANGELOG.md` só se o ficheiro já tiver entradas por ramo/ronda; se não, não lhe toques.

### Pronto quando
- O teste dos sockets passa e falha sem a correção (confirma-o como no 179/180).
- O 181 está no `bugs.md`.
- A bateria completa passou uma vez; os digests não mudaram; o `main` aponta para o mesmo commit que o
  `j44-apps-jogos`, sem push.
- Log `## 44e` em `tarefas/J44/log.md` com o resultado da bateria (quantos testes, tempo) e os digests.
- **Pára no fim** e dá um resumo (`git log --oneline 16e5afe..main`).

### Revisão da 44e até à bateria (Opus)
Sockets aprovados (o `net.close` também passa pelo dono; o `close` é o `closesocket` no Windows). O 181 está bem
registado. A falha do teste 63 é o 134 a fazer o que deve, não uma regressão: muda a linha 60 para esperar o
`AttributeError`, como o Python, e mantém a outra metade (`Node(5).left == None`). Continua o ponto 3.
