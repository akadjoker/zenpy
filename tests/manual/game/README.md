# Jogo completo sem janela (teste contra o CPython)

Um jogo de masmorra em módulos sem entrada nem saída, para o mesmo código correr aqui e depois num backend com
zen_plataform e OpenGL (os gráficos podem vir do animator):

- `core.py`: aleatório determinístico (LCG de 31 bits), heap binária, fila de eventos com ouvintes, ECS com
  componentes em dicts (gravável em JSON).
- `level.py`: tilemap a partir de texto, colisão de caixas contra tiles por eixo, água que abranda, portas com chave,
  linha de vista (Bresenham), A* com custo de água e opção de atravessar portas.
- `content.py`: itens, inventário com pilhas, peso e ranhuras, árvore de diálogo com condições e flags.
- `game.py`: sistemas (jogador, IA, golpes, projéteis, contacto, apanhar, vida, saída), slimes que vagueiam e
  perseguem, guardas com máquina de estados (patrulha, alerta, perseguição por A*, regresso), arqueiros que fogem e
  disparam, missão da Nell, gravar e carregar em JSON.
- `bot.py`: o bot que escolhe objetivos e anda até lá por caminhos A* (usado pelo `headless.py` e pelo modo
  automático da janela em `../game_gl`).
- `headless.py`: o bot escolhe objetivos e joga 3600 frames; imprime o estado a cada 120 frames e os eventos, e
  verifica que carregar a gravação do frame 1500 e repetir as entradas dá o mesmo digest, tal como repetir tudo
  desde o início.

Correr: `python3 headless.py > a; zen headless.py > b; diff a b` (com teto de memória). Igual linha a linha no release,
no ASAN e no binário de GC stress (`ZEN_GC_STRESS_EVERY=50`). O zen corre em 0,5 s, o CPython em 5 s.

## O que apareceu (2026-12-08)

Nada novo no zen: a única paragem foi um parâmetro chamado `record`, que já dá a mensagem nova ("'record' is a
keyword in zenpy"). Contornado: não há `heapq` (heap própria em `core.py`).
