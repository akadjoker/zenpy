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

## 44b e 44c (depois da revisão da 44a; o detalhe vem nessa altura)

- **44b, shooter.** Muitos nós a nascer e a morrer por frame (balas, inimigos, partículas), sinais em cadeia
  (`died` → pontuação → HUD), um listener que se desliga ou liberta o emissor durante o `emit`, nós libertados pelo
  pai e pelo filho no mesmo frame, inimigos com geradores como corrotinas por frame (espera N frames, anda, dispara),
  retomados a partir do `_process`. O bug 167 era desta família.
- **44c, ferramentas.** Recarregar um script com a cena viva (instâncias da classe antiga), dois VMs vivos ao mesmo
  tempo (um "editor" e um "jogo") com referências do host a objetos de cada um, e um VM destruído enquanto o outro
  continua.
