# O jogo numa janela (zen_plataform + OpenGL)

Os mesmos módulos de `../game` (o que o `headless.py` compara com o CPython) numa janela GL. `host.cpp` embebe a VM do
zen e dá ao script desenho (r2d do zen_plataform), teclas e um relógio fixo de 60 Hz; `play.py` lê as teclas ou
pergunta ao bot, chama `game.step` e desenha. A lógica do jogo não muda.

A arte vem dos packs feitos no animator (`kinetix2d-games/packs`, lidos no sítio, não copiados para aqui):
`topdown-hero` (herói, grunt para os slimes, brute para os guardas, archer, seta, golpe e impacto), `dungeon`
(tiles 16x16 com as paredes pela regra blob de 47 do pack, portas, escadas) e `icons` (chave, moeda, poção, espada,
corações). Os efeitos (golpe, impacto, mortos a desaparecer, água) são postos pelo script, não estão nos sprites.

Compilar (da raiz do zenpy; usa o libzen e o zen_plataform das pastas ao lado):

    cmake -S tests/manual/game_gl -B build-game_gl -G Ninja -DCMAKE_C_COMPILER=clang -DCMAKE_CXX_COMPILER=clang++
    ninja -C build-game_gl game_gl

Jogar (da raiz do zenpy): `build-game_gl/game_gl`. Setas ou WASD andam, Espaço ou J ataca, E fala, 1-4 escolhem no
diálogo, H bebe uma poção, F5 grava e F9 carrega (em memória), B liga e desliga o bot, Esc sai. Opções: `--art DIR`
(pasta dos packs), `--seed N`, `--bot`, `--scale N`, `--frames N` (sai ao fim de N frames) e `--shot out.png`
(corre N ticks sem esperar e grava o ecrã).

Ao sair imprime a linha de estado e o digest. Com a seed por omissão (a do `headless.py`) e `--bot`, o digest bate com
o do headless: `bb95126e` no frame 1500 e `f37d20b7` no 3600, também com o libzen em GC stress
(`-DZEN_DEBUG_STRESS_GC`, `ZEN_GC_STRESS_EVERY=50`) e ASAN.

Os testes de janela correm numa sessão isolada, nunca na sessão do utilizador:
`sh ../zen_plataform/tests/run_x11_isolated.sh script.sh`, em que `script.sh` corre o `game_gl` com `--shot`.

## O que apareceu (2026-12-08)

Nada no zen: o host, as bindings (`zen_bind.hpp`) e o `play.py` correram certos à primeira, também em GC stress.
No zen_plataform, o UBSan (`-fsanitize=function`) queixa-se em `src/glad.c:7023` de chamar `gl_proc_address` por um
ponteiro de tipo diferente (o cast habitual do glad); não afeta o jogo.

Falta: um sprite de slime a sério (os slimes são o grunt tingido de verde) e um tile de água (é um retângulo azul
com uma onda); ambos podem ser feitos no animator.
