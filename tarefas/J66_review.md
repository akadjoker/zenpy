# J66: revisão dos iteradores preguiçosos (3a76f10, cce6125) e das escritas pendentes (accdbbf)

Feita com o binário ASAN e o release da corrida 51730363293 (00e8845), contra python3. As linhas são as de 527e246.
Os pontos 1, 2, 4, 8 e 9 ficaram corrigidos em f1ba350 (teste 413), a pedido do coordenador; o ponto 7 em 05dc6b3.

## A corrigir

### 1. Memória libertada lida e escrita quando o iterador é dado outra vez por dentro (`vm_dispatch.cpp:651-656`)

```python
import gc
class Src:
    def __init__(self): self.n = 0
    def __iter__(self): return self
    def __next__(me):
        me.n += 1
        n = me.n
        if n > 5: raise StopIteration
        if n == 1:
            me = None
            drain()
            gc.collect()
            junk = [[i] * 9 for i in range(300)]
            gc.collect()
        return n
def drain():
    for v in outer: pass          # acaba o iterador que está a meio
def show():
    for v in outer: print(v)
outer = map(lambda a: a, map(lambda a: a + 1, Src()))
show()
```

ASAN: escrita em memória libertada em `iter_script_next` (405) <- `zip_step` (693) <- `iterator_walk` (590). O passo de dentro
chega ao fim e põe `slots[k] = nil`; o passo de fora ainda está a usar essas fontes e o coletor leva-as.

A mesma causa dá valores errados sem erro: `enumerate(Src())` entrega `(None, 1)` onde o CPython entrega `(4, 1)`, e `zip`
levanta `TypeError: 'NoneType' object is not iterable`.

Correção: no fim, com outro passo a correr (`iterator_depth_ > 0` depois do `--`), pôr só `fields[1] = 0` e deixar os slots,
que saem com o iterador. O caminho normal não muda.

### 2. O mesmo em `ITER_PLAIN` (`vm_dispatch.cpp:533-541`)

```python
import gc
class S:
    def __init__(s): s.i = 0
    def __getitem__(s, i):
        global it
        s.i += 1
        if s.i == 2:
            print([x for x in it]); it = None; gc.collect()
        if i > 6: raise IndexError
        return i * 10
it = zip(iter(S()), range(9))         # ASAN: use-after-poison em 539
a = it
print(next(a), next(a), next(a, "end"))
```

`s` vive só numa variável de C e volta a ser escrita em `fields[0]` depois da chamada. O passo de dentro já tinha posto nil lá,
por isso um iterador acabado recomeça: com `it = iter(S())` o zen dá `[0, 10, 20, 30, 40, 50, 60]` e o CPython `[0, 10]`.

Correção: com r == 1 não escrever `fields[0]` (a fonte não muda), e escrever `fields[1]` só se `fields[0]` não for nil; com
r == 0 pôr nil. A fonte fica guardada pelo iterador, e o iterador pelo passo de fora depois da correção 1.

### 9. Itens trocados em `zip` e em `map` de várias fontes

Uma fonte que dá um passo ao mesmo iterador ficava com os itens já tirados pelo passo de fora: `zip("abcdef", fonte)` entregava
`('b', 1)` em vez de `('a', 1)`. Os itens estão nos slots, que os dois passos partilham. O passo de dentro guarda-os agora e
repõe-nos; o custo no caminho normal é uma marca no iterador, só com duas ou mais fontes.

## Diferenças pequenas

3. Um iterador acabado fica acabado. `map`, `filter`, `zip` e `enumerate` do CPython pedem outra vez à fonte: vê-se quando a
   função levanta `StopIteration` dentro de um `map` aninhado, ou quando `zip(a, b)` é gasto duas vezes (tira mais um de `a`).
   Fica: já está em zenpy_python_compat.md (linha 212).
4. `reversed` sobre uma classe com `__getitem__` (545-558): a posição desce antes da chamada, por isso um passo por dentro começa
   um lugar abaixo (20 em vez de 30), e um erro de `__getitem__` não o acaba; no CPython acaba.
5. `dir(it)` mostra `__iterable` e `__position`; `it.other = 5` é aceite; `vars(it)` dá TypeError em vez de AttributeError;
   `copy.copy(it)` dá TypeError, o CPython copia.

## Antigos, não desta mudança

6. Tirar uma chave de um dict (`d.pop(k)`) ou juntar a um set durante a volta não dá `changed size during iteration`; só juntar a um
   dict dá. Igual no `for` simples e no binário antigo.
7. `/dev/full`: `write`, `flush` e `close` não dizem `OSError: [Errno 28]`. Já era assim antes de accdbbf: `ZenIO` não devolve o
   erro do `close`, e a escrita curta só aparece depois do buffer do C. Dados perdidos em silêncio num disco cheio.
8. Um gerador que espera por outro podia ser dado outra vez por dentro: o programa ficava preso. Agora fica
   marcado como a correr e dá `ValueError: generator already executing`, como no CPython.

## Visto e certo

- Nomes escondidos: ler, escrever e apagar por `getattr`/`setattr`/`delattr` é recusado.
- O último dono largado a meio da volta (`nonlocal`), 76 combinações de iterador e uso; geradores acabados e fechados a meio dentro
  de `zip`/`map`; iteradores em listas e dicts com recolha forçada; a lista fonte encurtada pela função.
- 300 programas aleatórios sem reentrada iguais ao python3 (menos o ponto 4) e 250 com reentrada sob ASAN: nada além do que está em cima.
  Depois da correção, 550 programas com reentrada (140 sob ASAN) iguais ao python3, com o ponto 3 posto nele.
- Ficheiros: escrita seguida de leitura, `getsize`, `copy`, `rename`, `move`, processo filho, `print(file=)`, `json.dump`, `csv`,
  `logging`, `w+`/`a+`/`r+`, 20 ficheiros fechados fora de ordem, 50 largados num ciclo e apanhados pelo coletor, dois abertos quando
  a VM morre. `errno` do `open` que falha fica certo mesmo com um ficheiro pendente que não se pode escrever.
- A lista é da VM (`unwritten_files_`), por isso duas VMs não se tocam: visto pela leitura, não corrido.
