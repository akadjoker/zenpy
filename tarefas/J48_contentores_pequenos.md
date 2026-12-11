# J48: dicts, sets e listas pequenos ocupam menos   (Opus, 2026-12-11)

**Porquê.** Medido em 2026-12-11 no `main` (`c979b9e`): o GC não tem pausas a sério (pior pausa: 0,79 ms no
`physics3d` e 0,53 ms na city). O que pesa é a memória por objeto, porque cada byte a mais aproxima a recolha
seguinte e alonga a pausa (~0,1 ms por MB vivo).

| objeto | zen | CPython (aprox.) |
|---|---|---|
| `{"k": i}` (1 chave) | 773 B | ~200 B |
| `{"a":..,"b":..,"c":..,"d":..}` (4 chaves) | 773 B | ~200 B |
| `{i}` (set com 1) | 517 B | ~200 B |
| lista feita com 3 `append` | 165 B | ~90 B |
| `[f, f, f]` literal | 101 B | ~80 B |
| instância com 3 campos | 101 B | — (fica como está) |

A causa está em `libzen/src/memory.cpp`:
- o primeiro crescimento de um map reserva logo 16 nós de 40 B e 16 buckets (`map_grow_nodes`, `map_grow_buckets`,
  ~linha 1122);
- o set faz o mesmo (`set_grow_nodes`, `set_grow_buckets`, ~linha 1485);
- uma lista começa com capacidade 8 ao primeiro `append` (`grow_capacity`, ~linha 588).

**Objetivo.** Começar mais pequeno, com 4 nós (e os buckets que a carga pedir) nos maps e sets, e 4 itens nas
listas, sem tornar mais lentos os programas que enchem contentores grandes. A tarefa acaba com a mudança no `main`.

**Ramo:** `j48-contentores-pequenos`, a partir do `main` (depois da J47, se a J47 já tiver merge; senão, a partir
do `main` atual).

**Regras:**
- Um build de cada vez (`pgrep -x ninja`), com `nice`, e nenhuma corrida acima de ~2 min.
- Corre a partir de uma pasta em ext4: o disco do repositório é NTFS e lá o `27_io`/`28_os` falham.
- Log em `tarefas/J48/log.md`, em PT-PT. Commits em inglês, sem linhas de atribuição.
- Não toques no formato do bytecode, nem no coletor (marcar/varrer), nem no limiar.

## 1. Medir antes (a base)

Cria `tests/manual/sizes/sizes.py`. Mede bytes por objeto com `collect()` e `mem_used()`, criando 100 000 de cada:
os objetos da tabela acima, mais um dict de 8 chaves, um dict de 20 chaves e um set de 8 elementos. Por exemplo:

```python
def measure(name, make):
    collect(); m0 = mem_used()
    keep = [make(i) for i in range(100000)]
    collect(); m1 = mem_used()
    print("%-24s %6.0f B" % (name, (m1 - m0) / 100000 - 16))
```

Corre-o no zen de base. Mede também, no build-release de base, a média de 3 corridas de cada um destes:
- tempo e pico de memória (`/usr/bin/time -f "%e s %M KB"`) do `physics3d` (`main.py`), do `sqldb`, do `logpipe`,
  do `textserver` e do `game` (`headless.py`);
- a city e a strategy do motor falso:
  `ZEN_GAME_CORPUS=<pasta vazia> python3 -I tools/fakeengine/run.py --session times --jobs 1 --own --games city,strategy --frames 3000 --zen build-release/bin/zen`
  (o `--zen` é obrigatório: o valor por omissão aponta para `build_release`, que não existe);
- um micro-teste que enche um dict de 100 000 chaves, um set de 100 000 e uma lista de 1 000 000 com `append`, para
  ver que o crescimento grande não piora.

## 2. A mudança

- **Maps e sets:** o primeiro crescimento passa a 4 nós. Os buckets ficam na proporção que o código já usa
  (confirma a relação entre `capacity` e `bucket_count` e o rehash antes de mexer). Depois duplica, como hoje.
- **Listas:** o `grow_capacity` passa a dar 4 quando a capacidade é menor (hoje dá 8). As listas com os valores
  dentro do objeto (`new_array_inline`, da J41) não mudam.
- **Varrimento do map no coletor:** o `gc_blacken` de um map percorre os nós até `capacity`. Se for seguro, percorre
  só até `free_head` (os nós a seguir nunca foram usados). Confirma-o com o `map_compact_nodes`.
- Procura outros sítios que assumam 16 ou 8 iniciais (por exemplo `map_clear`, `set_clear`, a cópia de dicts, os
  dicts dos módulos e das classes, `**kw`) e ajusta-os.

## 3. Medir depois e verificar

- O `sizes.py` outra vez: tabela antes/depois no log. Espera-se um dict de 1 chave abaixo dos ~300 B.
- As mesmas corridas da secção 1: tempo e pico de memória antes/depois.
  - Aceita-se até +2 % de tempo em qualquer uma.
  - Se o micro-teste dos contentores grandes piorar mais do que isso, pára e diz-me.
- `tests/manual/run_real_apps.sh` em Release, `build-stress` com `ZEN_GC_STRESS_EVERY=50 --small` e valgrind
  `--small`: tudo `ok`.
- Os digests do gamehost (pong `00f532be206ecd5e`, shooter `1306f9c1ecab38a4`, reload `e9e6614fccb3769d`) não mudam.
- A bateria completa (`./run_tests.sh`, a partir de uma pasta em ext4) passa uma vez. Os testes C++
  (`test_embedding` e outros) podem esperar capacidades antigas: corrige o teste só se o que ele verifica for a
  capacidade, nunca o comportamento.

## Pronto quando
- O `sizes.py` existe e o log tem a tabela antes/depois.
- Os tempos e os picos de memória antes/depois estão no log, sem nenhuma piora acima de 2 %.
- As apps dão `ok` nos três modos, os digests são iguais e a bateria passa.
- Uma linha no CHANGELOG, numa secção `## Unreleased` nova: "small dicts, sets and lists start smaller".
- Commits no `j48-contentores-pequenos`. **Não faças o merge:** eu revejo e digo quando.
