# Caixa de ferramentas de texto (teste contra o CPython)

`textkit.py` é um programa normal de Python, sem `re` nem outros módulos além de `os`:

- **expressões regulares**: parser (literais, `.`, classes `[a-z^]` com `\d\w\s` dentro, `\d\w\s\D\W\S`, `^ $`,
  grupos com captura e `(?:...)`, alternância, `* + ? {m} {m,} {m,n}` e as versões preguiçosas), `show()` que
  volta a escrever o padrão (e a verificação `parse(show(x)) == x`), um matcher de retrocesso com continuações
  (closures), e o mesmo padrão compilado por Thompson para um programa corrido como Pike VM (threads por
  prioridade, capturas). `search`, `findall`, `sub` (com `\1` ou uma função) e `split` (com grupos). Os dois
  matchers são comparados em 400 padrões aleatórios (LCG de 31 bits) × 12 textos; um tokenizer e templates
  (`{{nome|filtro:arg}}`, `{% for %}`) usam o motor;
- **Markdown para HTML**: títulos com âncoras, parágrafos, ênfase e negrito, código em linha, blocos de código com
  linguagem, listas aninhadas (numeradas e não), ligações com título, citações aninhadas, tabelas com
  alinhamento, escapes `\*` e de HTML; índice e estatísticas;
- **paginação**: quebra gulosa e de mínima irregularidade (programação dinâmica à Knuth-Plass), justificação,
  hifenização de Liang com uma tabela pequena de padrões, quebra gulosa com hifenização, três colunas,
  `center`/`rjust`/`format`;
- **diff**: LCS e Myers O(ND) com reconstrução do caminho, diff unificado com hunks, e 150 pares aleatórios em que
  os dois têm de dar a mesma distância e reconstruir o texto;
- **frequência de palavras** num texto português (contagens, pares de palavras com tuplos como chave, ordenações
  por contagem, alfabética, comprimento, primeira ocorrência e `reverse=True` estável, histograma, `{:.2%}`);
- **texto acentuado**: só se imprime o que não depende de o texto ser bytes (zen) ou pontos de código (CPython):
  `ulen`, `uchars` e `upad` contam pontos de código à mão (um byte `10xxxxxx` é continuação), o digest conta cada
  carácter não-ASCII uma vez.

Correr (de dentro desta pasta, com teto de memória): `python3 textkit.py > a; zen textkit.py > b; diff a b`.
`TEXTKIT_TRIALS=n` muda o número de padrões aleatórios (3000 também dá igual: 36000 comparações, 0 diferenças
entre os matchers). 537 linhas, iguais linha a linha no release, no ASAN e no GC stress (`ZEN_GC_STRESS_EVERY=50`).
O zen corre em 0,23 s, o CPython em 0,26 s (ASAN com stress 4,9 s, stress 2,0 s); com 3000 padrões o zen
1,71 s e o CPython 1,52 s.

## O que apareceu (2026-12-08)

Erros do zen (reprodutores em `scratchpad/textkit/`):
- **As builds ASAN e de GC stress abortam** (`Assertion 'string_append_inplace: undetected alias'`,
  `vm_execute.inl:686`) em `text = text + "$"` logo a seguir a `text = f()`, quando `f` deixou o mesmo texto num
  registo seu já morto (o release dá o resultado certo). A verificação de depuração percorre todos os registos de
  cada frame até ao `num_regs`, e a janela do chamador grande inclui os registos de frames que já retornaram.
  Reprodutor `alias5.py` (11 linhas); `alias6.py` mostra que o release não altera strings partilhadas. Contornado
  em `gen_pattern` (`"".join([head, text, tail])`) e `RCat.show` (lista + `join` em vez de `out += p.show()`).
- `"%c" % 233` dá um byte solto `\xe9` (UTF-8 inválido); o CPython dá `é`. `chr(233)`, `"{:c}".format(233)` e
  `f"{n:c}"` estão certos (`pct_c.py`).
- `str.title()` toma cada byte de uma letra acentuada como fim de palavra: `"ação".title()` dá `AçãO`,
  `"órgão público".title()` dá `óRgãO PúBlico` (CPython: `Ação`, `Órgão Público`). Contornado com `utitle`
  (`title_utf8.py`).
- O preenchimento conta de duas maneiras: `"%6s"`, `ljust`, `rjust` e `center` contam bytes (`[ação]`), mas
  `"{:>6}".format`, `format(s, "<6")` e f-strings contam pontos de código, como o CPython (`[  ação]`)
  (`pad_width.py`). Contornado com `upad`.
Corrigidos no zen a seguir (`tests/198_utf8_width.py`): a verificação de depuração só percorre os registos vivos
de cada chamador; `%c` dá o carácter em UTF-8; `title()` não começa palavra a meio de uma letra acentuada (mas não
a põe em maiúscula: `"órgão".title()` é `órgão`); `%s`, `ljust`, `rjust`, `center` e `zfill` contam caracteres. Os
contornos ficaram no programa.

Documentado:
- `"a**b".startswith("**", 1)` é `TypeError: startswith() takes one string argument (no start/end)`; a mensagem
  é clara mas o `docs/zenpy_python_compat.md` só fala do tuplo (`startswith_start.py`). Contornado com
  `text[i:i + 2] == "**"`.

Já conhecidos / documentados (contornados):
- recursão dentro de um gerador pára perto de 60 níveis com `RecursionError: stack overflow (data)` (o CPython
  chega aos 1000 e diz `maximum recursion depth exceeded`): o `finditer` era um gerador e o matcher de retrocesso
  desce vários frames por carácter; passou a devolver uma lista (`gen_recursion.py`).
- strings são bytes UTF-8: `list("ação")` dá 6 bytes (`list_utf8.py`), por isso o diff letra a letra usa
  `uchars`; `len`, `index`, `[::-1]`, `isalpha()` e `upper()` de texto acentuado não se usam no que se imprime;
  `uni.py` mostra tudo lado a lado. A ordenação de palavras acentuadas dá o mesmo (a ordem dos bytes UTF-8 é a dos
  pontos de código).
- não há `str.encode`; tuplos impressos como listas (só se imprimem textos formatados).

Mais nada: os dois matchers, o Markdown, o Knuth-Plass, o Myers e as ordenações (`reverse=True` estável, chaves
tuplo com negativos) deram o mesmo que o CPython à primeira.
