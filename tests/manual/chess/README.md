# Motor de xadrez (teste contra o CPython)

`chess.py` é um programa normal de Python: tabuleiro 10x12 a partir de FEN, geração de jogadas legais (roque,
en passant, promoção, cravadas, xeque, xeque duplo), make/unmake com pilha de desfazer, perft e divide, hash
zobrist com chaves de um LCG de 31 bits (sem constantes de 64 bits), avaliação material + tabelas por casa,
alpha-beta com aprofundamento iterativo, tabela de transposição, ordenação (jogada da TT, MVV-LVA, killers,
história), extensão de xeque e quiescência, SAN/UCI, e partidas zen contra zen em PGN.

O que imprime: posições com as jogadas legais em SAN; perft 1..4 da posição inicial, Kiwipete, posições 3, 4 e 5
(os números conhecidos: 197281, 97862, 43238, 9467, 62379) com divide e estatísticas (capturas, en passant,
roques, promoções, xeques, mates); verificação de que o hash incremental é igual ao recalculado em todos os nós a
profundidade 2; máscaras de bits de casas atacadas; a Ópera de Morphy e uma partida com promoção repetidas a
partir de SAN (FEN, hash e avaliação a cada lance, depois desfeitas até à posição inicial); procura em 7
posições (mates, garfo, final de peões); três partidas curtas em PGN.

Correr (com teto de memória): `python3 chess.py > a; zen chess.py > b; diff a b`. `CHESS_LEVEL=small` baixa as
profundidades (para o binário de GC stress, se for preciso; o nível completo corre nele em 1 minuto).

Igual linha a linha no release, no ASAN e no GC stress (`ZEN_GC_STRESS_EVERY=50`), no nível completo. O zen corre
em 1,2 s, o CPython em 3,6 s (ASAN 82 s, GC stress 57 s).

## O que apareceu (2026-12-08)

- `int.bit_length()` não existe (`AttributeError: 'int' object has no attribute 'bit_length'`) e o
  `docs/zenpy_python_compat.md` não o diz. Contornado com um ciclo de deslocamentos (`bit_index`).

Mais nada: perft, hash, procura e SAN deram o mesmo que o CPython à primeira.

Já conhecidos (contornados): ints de 64 bits (as máscaras de 64 casas vão em duas metades de 32 bits, porque
`1 << 63` é negativo no zen), tuplos impressos como listas (só se imprimem listas e texto formatado), `d[k]` de
chave em falta (usa-se `.get`), `sys` não existe (o nível vem de `os.getenv`).
