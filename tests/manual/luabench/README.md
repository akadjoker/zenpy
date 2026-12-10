# zen contra Lua 5.4: kernels pequenos

`bench.py` e `bench.lua` têm os mesmos 9 kernels, linha a linha. `./run.sh [zen]` mostra o tempo em ms de cada um (Lua,
zen com JIT, zen sem JIT) e avisa se os checksums não batem.

2026-12-10 (`build-jit`, 62d9695 + bfe64f4), ms: intloop 48/38/50, mandel 65/23/88, dispatch 121/110/107,
vec3 987/197/397, fib 18/12/23, sieve 282/206/310, poly 251/61/129, strings 165/63/64, listops 62/36/68.
Com o JIT, o zen ganha ao Lua em todos menos o `dispatch` (empate): esse é um `while` no topo de uma função chamada
uma vez, e os `while` ainda não entram no JIT.
