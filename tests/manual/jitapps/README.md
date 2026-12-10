# Aplicações para o JIT (J40)

Programas reais, cada um num ficheiro, com a mesma saída no CPython e no zen. Servem para apanhar crashes, valores
errados e perdas de velocidade do JIT. Correm-se nos modos `ZEN_JIT_OFF=1`, `ZEN_JIT_THRESHOLD=1`, por omissão, GC
stress (`build-jit-stress`) e ASAN.

- `typechaos.py`: código quente cujos tipos mudam depois de compilado (int → float → str, instâncias de outra
  classe), exceções dentro de ciclos quentes, geradores, closures, recursão, `while` com `break`/`continue`, globais
  religadas a meio, mutação de listas, kwargs, 8 argumentos.
- `raytrace.py`: ray tracer Whitted. `V3` com operadores, esferas/planos/caixas por uma classe base, BVH com
  `sorted(key=)`, reflexão e refração recursivas, sombras. `RT_W`/`RT_H` mudam o tamanho.
- `forth.py`: um Forth pequeno com compilador para uma lista de ints e um ciclo de despacho `while True` com uma
  cadeia de `elif`, pilhas em listas, erros por linha. `FORTH_N` muda o tamanho.
- `ecosim.py`: ecossistema num toro. Coelhos e raposas com métodos redefinidos, hash espacial num dict, geradores de
  vizinhos, A*, mortes e nascimentos a meio do passo. `ECO_STEPS` muda o tamanho.

Correr (de dentro desta pasta, com teto de memória): `python3 X.py > a; zen X.py > b; diff a b`.

## O que apareceu (2026-12-10)

- Bug 167 (não é do JIT, GRAVE): um gerador retomado por baixo de uma chamada nativa (`A.metodo(self)`) parava a meio,
  com "a generator cannot consume itself". Corrigido, teste 210.
- Iguais ao CPython nos 4 modos, em GC stress e em ASAN, depois da correção.
- Velocidade (release com JIT, `build-jit`): raytrace 240×120 em 346 ms com JIT e 478 ms sem (CPython 1125 ms). O
  forth não ganha nada (732 → 682 ms): o ciclo quente é um `while True` numa função chamada ~30 vezes, e só o
  `FORLOOP` e o `FOR_NEXT` entram no JIT. O salto para trás de um `while` nunca chama o JIT.
