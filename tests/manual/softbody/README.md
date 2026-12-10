# Soft bodies e física 3D (teste contra o CPython)

`softbody.py`, num só ficheiro, só com `math` e `os`, algoritmos das demos do zenc (`Soft2D`, `cloth3d`, `Soft3D`,
`joints3d`, `tower3d`):

- 2D com XPBD: blobs com pressão (anel que mantém a área), caixas em grelha com diagonais, corda presa, chão em linha
  quebrada, pinos, colisão entre corpos (partícula dentro do contorno de outro sai pela aresta mais perto, com atrito);
- 3D: `V3` e `Quat` com operadores; pano com flexão, vento por triângulo e rasgar; geleia de tetraedros que mantém o
  volume; caixas rígidas com quaternião, tensor de inércia e impulsos contra o chão (restituição, atrito, sono); uma
  corrente de juntas esféricas por impulsos.
- `SOFT_FRAMES` (240) e `SOFT_EVERY` (40) mudam o tamanho.

Correr (de dentro desta pasta, com teto de memória): `python3 softbody.py > a; zen softbody.py > b; diff a b`.
Igual no release (240 frames, 6,5 s; o CPython 6,8 s), no ASAN e no GC stress (40 frames).

## O que apareceu (2026-12-10)

Bug corrigido (GRAVE, valor errado sem erro): dentro de uma função, `x0 = y0 = 1e30` declarava só o primeiro nome
como local. O `y0` era escrito como global do módulo (estragava uma global com esse nome) e a local `y0` lia `None` (ou
lixo de outro registo: aqui `'<' not supported between 'float' and 'function'`). `bugs.md` 166,
`tests/206_chain_assign_function_locals.py`.
