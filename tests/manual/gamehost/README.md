# gamehost: um motor sem janela para apps de jogo

`gamehost.cpp` faz de motor no modelo do prisma3d / Godot, para correr jogos em zenpy de forma determinística e
encontrar os bugs que um jogo encontra: mudanças de cena, nós criados e libertados a cada frame, sinais, erros dentro
de callbacks, um VM por cena ou um VM para o jogo todo. Parte do mock do `tests/cpp/test_node_engine.cpp` (que não
muda). O alvo `gamehost` está em `tests/cpp/CMakeLists.txt`.

```
gamehost [--frames N] [--digest-every N] [--input FICHEIRO] [--vm-per-scene] [--seed S] [--mem] [--collect]
         [--digest-keys a,b,c] [--lenient] [--reload-at F:ficheiro=fonte] [--reload-every N:ficheiro=fonte,...]
         PASTA CENA
```

- `--vm-per-scene`: o VM é destruído no `change_scene` e criado outro; sem a opção há um VM para o jogo todo. As duas
  formas dão o mesmo digest.
- `--mem`: RSS, bytes do GC, recolhas e nós vivos no início, a cada décimo da corrida e no fim; no stderr, o tempo por
  frame de cada troço.
- `--digest-keys a,b,c`: a linha do digest passa a ter os contadores de nós do host (vivos, pico, criados, libertados,
  o máximo criado e libertado num frame dentro da cena; só os nós que o motor regista: um `Node3D()` do script
  que nunca entra na árvore fica de fora, porque o GC o liberta em alturas que dependem do modo de VM) e as metas `a`, `b`, `c`, em vez da linha do pong.
- `--collect`: uma recolha completa entre as fases de cada frame (física, corpos, `_process`, fim do frame).
- Modo estrito do VM ligado por omissão (`d[k]` em falta dá `KeyError`, `1 + 'a'` dá `TypeError`); `--lenient`
  deixa o modo por omissão do VM.
- `--reload-at F:ficheiro=fonte` / `--reload-every N:ficheiro=fonte1,fonte2,...`: no fim do frame F (ou a cada N, com
  as fontes à vez) o script `ficheiro` é lido de `fonte`, compilado e corrido outra vez no VM vivo (ver abaixo).
- `GAMEHOST_RAW_ERRORS=1`: escreve o texto de cada erro tal como o VM o deu.

## O que o host faz

- Tipos nativos: `Node`, `Node3D` (`position`, `rotation`, `scale`), `Body3D` (velocidade, `size` em meias medidas,
  `mode` rigid / kinematic / static, `bounce`, `layer` / `mask`: dois corpos encontram-se quando a máscara de um tem a
  camada do outro; por omissão 1 e 1), `Camera3D`, `MeshInstance3D` (`color`), `Sound` (`play()` só conta,
  `pitch_scale`, `pan`), `Particles` (`emit_burst(n)` só conta). `Color(r, g, b, a)` é uma native struct.
- Frame com delta fixo (1/60): `_physics_process` em todos os nós, passo da física (corpos rígidos andam, colisões
  caixa a caixa, `_body_entered(other)` e o sinal `body_entered` nos dois corpos de um par novo, ressalto de um corpo
  com `bounce` contra um não rígido), `_process`, `queue_free` no fim do frame, e por fim a mudança de cena pedida.
- Cenas e prefabs em ficheiros de texto (formato abaixo); scripts lidos do disco, uma vez por VM; cada script define
  uma classe que estende um tipo nativo. `get_tree()` dá `change_scene(caminho)`, `instantiate(caminho)`,
  `count(k, n)` (uma meta inteira += n), `set_meta(k, v)` / `get_meta(k, por_omissão)` (valores que passam entre cenas e entre VMs: None, bool, int, float,
  str ou um nó), `frame()`, `current_scene()`, `quit()`.
- `get_node("../Ball")` com caminhos relativos, `find_child`, grupos (`add_to_group` / `is_in_group` / `group=` na
  cena), `get_parent()`, `add_child`, `remove_child`, `queue_free`, `connect` / `disconnect` / `emit(sinal)` /
  `emit_with(sinal, valor)`.
- ObjectDB: o mesmo objeto de script para o mesmo nó; um nó libertado deixa as referências do script como tombstones
  (`native_data` a nulo): cada uso dá erro, `is_valid(n)` dá False. Um listener cujo nó foi libertado é desligado no
  `emit` seguinte, como no Godot (conta como `dead` no digest).
- Um nó criado pelo script (`Node3D()`) pertence ao seu wrapper até ao `add_child`; um que nunca entra na árvore é
  libertado pelo GC.
- `math` do zen com o `random` trocado por um gerador com semente do host, o mesmo em todos os VMs (o `math.random` do
  zen usa o relógio e não tem semente).
- Input gravado: `keyboard_check(k)` e `keyboard_check_pressed(k)`, com `KEY_W`, `KEY_S`, `KEY_UP`, `KEY_DOWN`,
  `KEY_ENTER`, `KEY_SPACE`, `KEY_ESCAPE`, `KEY_1`, `KEY_2`, `KEY_LEFT`, `KEY_RIGHT`.
- Um erro num callback é registado (ficheiro e linha do frame mais interior) e o jogo continua; no fim o host escreve
  os erros agrupados.
- Recarregar um script (como o editor do Godot): cada nó com um script desse ficheiro recebe uma instância da classe
  nova; os campos com o mesmo nome que a classe nova declara (e cujo valor não é o da classe velha) são copiados; o
  `_ready` não corre; a instância velha fica sem `native_data` (referência velha para quem ainda a tem: um listener,
  um gerador, um método ligado, uma closure). Uma fonte que não compila ou falha ao correr é um erro e a versão velha
  fica. O host guarda a fonte atual de cada ficheiro: um VM criado depois (`--vm-per-scene`) compila a mesma versão.
  Um campo que só o `_ready` atribui não existe na instância recarregada se a versão velha não o tinha: um script
  recarregável dá-lhe um valor no corpo da classe.
- Digest: uma linha a cada N frames (frame, cena, bola, raquetes, marcador, voltas, sons, partículas, cenas
  carregadas, erros, listeners mortos, referências velhas apanhadas) e o hash FNV-1a de todas.

## Formato das cenas

Uma linha por nó, `#` para comentários: `caminho Tipo script.py:Classe|- [chave=valor ...]`. A primeira linha é a
raiz; o caminho de um nó é o do pai mais `/nome`. Chaves: `position`, `rotation`, `scale`, `size`, `velocity`
(`x,y,z`), `mode`, `bounce`, `color` (`r,g,b,a`), `fov`, `group` (pode repetir-se) e `@campo=valor` (um campo do
script, int, float ou str, posto depois de o script ser ligado).

Input: `repeat P` (frames contados módulo P) e linhas `DE ATÉ TECLA` (tecla carregada nos frames DE..ATÉ-1).

## Apps

- `pong/`: menu → jogo (raquete esquerda pelo input, direita pela IA, vitória aos 7) → créditos → menu, em ciclo.
  Correr de dentro da pasta: `gamehost --frames 10000 --digest-every 500 --input input.txt . scenes/menu.scene`.
  `./reload.sh GAMEHOST [opções]`: o mesmo com o `paddle.py` recarregado a cada 97 frames (`paddle_v2.py`, um erro
  de sintaxe em `paddle_bad.py`, de volta ao `paddle.py`).
- `shooter/`: uma nave pelo input, ondas de inimigos com geradores, balas dos dois lados, explosões, sinais em cadeia;
  `game` → `gameover` → `game`. Correr de dentro da pasta: `./run.sh GAMEHOST --frames 10000 --digest-every 500`.
- `probes/`: cenas pequenas que mostram um bug cada (`nested_errors.scene`: bugs 171 e 172; `stale_refs.scene`: usos
  de nós libertados e o bug 173; `silent_errors.scene`: o bug 176). `gamehost --frames 5 --digest-every 0 probes nested_errors.scene`.
