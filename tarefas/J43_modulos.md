# J43: módulos da biblioteca padrão   (escrito a 2026-12-11, para o Sonnet; revisão pelo Opus)

**Ramo de partida: `j40-sem-jit`.** Ramo novo `j43-modulos` a partir dele. Registo em
`tarefas/J43/log.md`, com uma secção `## 43x` por tarefa: o que entrou, as decisões tomadas, as diferenças para o Python
e as verificações feitas.

## Ponto de partida (medido a 2026-12-11)

Módulos que existem hoje: `math random time struct numpy io os path json net http subprocess`, mais `xml` e `image`.
Todos são nativos, um por `libzen/src/builtin_<x>.cpp`. Cada um exporta um `zen_lib_<x>` (`NativeLib`,
`libzen/include/zen/module.h`) e o CLI regista-o em `cli/main.cpp` (`register_default_libs`).

A forma do mruby (gems opcionais escolhidas num ficheiro de configuração do build) já existe em parte:
- `libzen/CMakeLists.txt` tem `ZEN_OPTIONAL_MODULES` e uma opção `ZEN_MODULE_<X>` por módulo; um módulo desligado sai
  dos fontes e ganha `ZEN_NO_MODULE_<X>`;
- o `image` liga-se à parte (`ZEN_MODULE_IMAGE`, OFF), e o `subprocess` também tira os seus dois backends.

Faltas nesta forma:
- O `xml` não tem opção própria: compila sempre e o CLI regista-o dentro do `#ifndef ZEN_NO_MODULE_JSON`.
- Não há módulos escritos em zen. Existe `VM::add_module_source(name, source)` (`vm.cpp`, por volta da linha 2851),
  mas nada da stdlib o usa.
- Não há perfis (mínimo / normal / completo) nem forma de saber o que um binário traz.

Imports da stdlib do Python que **falham** hoje: `re itertools functools heapq bisect datetime base64 hashlib zlib csv
textwrap dataclasses logging collections copy string sys operator statistics enum typing argparse fractions decimal
uuid pickle shutil glob tempfile unittest abc contextlib`. Até `sys`, `collections` e `copy`.

Restrições da linguagem que mudam o desenho (`docs/zenpy_python_compat.md`):
- As strings são bytes UTF-8 e **não há `bytes`** (`str.encode`/`bytes.decode` não existem). Há `Uint8Array` e o
  objeto buffer.
- Os ints são de 64 bits: `+ - *` dão a volta, outros dão `OverflowError`.
- Os tuplos são listas, por isso `namedtuple` como tipo à parte não é possível.
- Uma variável de classe não se escreve através da classe, e um atributo de instância nunca esconde um método. Isto
  pesa no `dataclasses` e no `enum`.
- Os geradores têm `next()` e `for`, mas não `send`/`close`/`throw` nem `yield from`. Correm numa pilha própria de
  256 registos (recursão até ~60 níveis).
- Uma expressão geradora fora de uma chamada é erro de compilação.

## Regras para todas as tarefas

- **Uma tarefa = um commit** (ou poucos), mensagem em inglês: `J43 43a: ...`. Não fazer push. Log e tarefas em
  português de Portugal.
- Build: diretório próprio `build-mod` (Release, clang, **sem JIT**, `ZEN_BIN_DIR=$PWD/build-mod/bin`).
  `nice ninja -C build-mod -j4`, um build de cada vez (`pgrep -x ninja`). Não tocar em `build-jit` nem em
  `build-jit-asan`.
- **Escolher o comportamento do CPython 3.12**: as mesmas funções, os mesmos argumentos, os mesmos resultados e as
  mesmas mensagens de erro. Uma diferença inevitável (sem `bytes`, tuplos que são listas, ints de 64 bits) fica escrita
  na página do módulo e numa linha de `docs/zenpy_python_compat.md`, nunca escondida.
- Antes de chamar bug a uma divergência, ver `docs/zenpy_python_compat.md`. Um bug fora do módulo vai para `bugs.md` e
  para o log, e não se corrige dentro da tarefa sem o dizer.
- **Só o que se usa.** Em cada módulo, a parte que os programas usam de facto, e não a API toda. O que fica de fora
  vai para uma lista "não implementado" na página do módulo. Chamar uma função que falta dá um `AttributeError` claro
  (já é o comportamento do sistema de módulos).
- **C++ ou zen?**
  - C++ (`builtin_<x>.cpp`) quando a velocidade conta ou o zen não chega: `re`, `hashlib`, `zlib`, `base64`, `heapq`,
    `bisect`, `deque`, `copy`, `datetime`.
  - Zen (`libzen/stdlib/<x>.py`, embutido no build: tarefa 43a) quando é lógica simples sobre o que já existe:
    `textwrap`, `string`, partes de `itertools`, `functools`, `operator`, `logging`, `statistics`.
  - Na dúvida, zen primeiro. Passa para C++ só se uma medição o justificar.
- Cada módulo novo:
  - tem uma opção `ZEN_MODULE_<X>` (ligada no perfil normal) e uma página `docs/zenpy_<x>.md`, no estilo das que já
    existem;
  - fica registado no CLI atrás do seu `#ifndef`;
  - dá uma linha no log com o custo no tamanho do binário (`size build-mod/bin/zen` com o módulo ligado e desligado).
- **Verificação de cada tarefa** (escrever no log o que se fez). Pilhas de testes não apanham os bugs; apps sim.
  1. Antes de escrever, ler a documentação do CPython de cada função e listar no log os casos de fronteira: string
     vazia, valores negativos, `None`, tipos errados, UTF-8 com mais de um byte, ints perto de 2**63, listas enormes,
     o mesmo objeto por dois nomes, exceções e GC a meio.
  2. Uma **app pequena e realista** por tarefa, em `tests/manual/modapps/<nome>.py`, que use os módulos como um
     programa a sério e corra igual em `python3` e no `zen` (saída comparada com `diff`). Exemplos:
     - um analisador de logs com `re`, `collections.Counter` e `datetime`;
     - um agendador com `heapq`;
     - um compressor/verificador de ficheiros com `zlib` e `hashlib`;
     - um conversor CSV → relatório com `csv`, `textwrap` e `statistics`.
     
     Os valores esperados vêm sempre do `python3`. Uma diferença inevitável fica fora da app ou entra com um
     comentário.
  3. Um teste `tests/2xx_mod_<x>.py` (o próximo número livre), curto, com os casos de fronteira do ponto 1. Os valores
     esperados vêm do CPython.
  4. **Não** correr a bateria (run_tests, diff_cpython, ASAN): o Luis corre-a uma vez ao fim do dia. Correr só os
     testes que a tarefa tocou e as apps de `tests/manual/modapps/`.
- **PARAR ANTES DE CADA COMMIT** e mostrar o diff com o resumo. O Opus revê antes do commit, sobretudo na 43e (`re`)
  e na 43f (`zlib`/`hashlib`), onde um erro dá resultados errados sem aviso.

---

## 43a. Infraestrutura: módulos em zen embutidos, configuração do build e perfis

**Objetivo.** Poder escrever um módulo em zen e tê-lo dentro do binário, ligado ou desligado no build como os
nativos. Uma lista única, ao estilo do `build_config.rb` do mruby, diz que módulos um build traz.

1. **Módulos em zen embutidos.**
   - Os fontes ficam em `libzen/stdlib/<x>.py`.
   - O CMake gera um `.cpp` (em `${CMAKE_CURRENT_BINARY_DIR}`) com o texto de cada módulo ligado: raw string
     literal ou array de bytes, para não depender do tamanho máximo de um literal. Gera também uma função
     `zen_register_stdlib_sources(VM&)` que chama `add_module_source` para cada um.
   - O CLI chama-a em `register_default_libs`.
   - Um host que use a libzen chama-a se quiser; documentar em `module.h`.
   - Ver se o `.zbc` (bytecode) pode ser embutido em vez do texto, para poupar a compilação no arranque. Se for
     simples, faz-se; se não, fica no log como ideia, com a medição do custo de compilar no arranque.
2. **Lista única de módulos.**
   - Criar `libzen/modules.cmake`, incluído pelo `libzen/CMakeLists.txt`, com cada módulo, o seu tipo (nativo / zen)
     e o perfil a que pertence.
   - `ZEN_MODULES_PROFILE=minimal|default|full` dá os valores por omissão das `ZEN_MODULE_<X>`, e cada uma pode ser
     mudada à mão como hoje.
     - `minimal`: só `base`.
     - `default`: o que há hoje e os módulos novos puros.
     - `full`: também `image`, quando houver `zen_plataform`.
   - O `xml` ganha a sua opção, e o `#ifndef` do CLI passa a ser o dele.
   - Um módulo em zen que importe outro (por exemplo, `logging` usa `time`) declara a dependência na lista. Ligar um
     módulo sem as suas dependências é um `FATAL_ERROR` do CMake com uma mensagem clara.
3. **Saber o que um binário traz.**
   - `zen --modules` lista os módulos registados, com o tipo de cada um.
   - Um `import x` de um módulo que existe mas foi desligado no build diz isso mesmo (`No module named 'x' (left out
     of this build)`), e não só `No module named`. Só se for barato: a lista de nomes conhecidos pode vir do
     `modules.cmake`.
4. Entrar com um módulo pequeno em zen como prova, o `string`, com as constantes `ascii_letters`,
   `ascii_lowercase`, `ascii_uppercase`, `digits`, `hexdigits`, `octdigits`, `punctuation`, `whitespace` e
   `printable`, e mais `capwords`.

Verificar:
- build com cada perfil;
- `-DZEN_MODULE_STRING=OFF` faz `import string` falhar com a mensagem certa;
- o tempo de arranque de `zen -c 'pass'` (ou de um script vazio) antes e depois, melhor de 10. Se o arranque piorar
  por compilar os módulos em zen, compilar cada um só no primeiro `import`. Ver se o `add_module_source` já é
  preguiçoso.

## 43b. Módulos pequenos: `sys`, `bisect`, `heapq`, `copy`, `textwrap`

- `sys`: `argv`, `exit` (com `SystemExit`, se a linguagem a tiver; senão anotar), `platform`, `maxsize`
  (`2**63 - 1`), `version`, `version_info`, `path` (a lista de caminhos de procura, só de leitura), `stdout.write`,
  `stderr.write`, `getrecursionlimit`. Antes de escrever, ver o que o `os` já tem (`os.argv`?) para não duplicar: o
  `sys` pode apontar para o mesmo.
- `bisect` (C++): `bisect_left`, `bisect_right`, `bisect`, `insort_left`, `insort_right`, `insort`, com `lo`, `hi` e
  `key=`. As comparações usam a mesma ordem que o `sorted` do zen; a função que a implementa está em
  `builtin_base.cpp` e deve ser reutilizada, não copiada.
- `heapq` (C++): `heappush`, `heappop`, `heapify`, `heappushpop`, `heapreplace`, `nlargest`, `nsmallest`, `merge`
  (esta pode devolver uma lista; anotar). Deve aceitar listas de listas (`[prioridade, item]`), o caso mais comum, e a
  ordem entre elas tem de ser a do Python. Cuidado com uma comparação que lança uma exceção a meio: a lista tem de
  ficar num estado válido, como no CPython.
- `copy` (C++): `copy` e `deepcopy`, com um memo para ciclos e para o mesmo objeto por dois nomes. Instâncias,
  listas, dicts, sets e os typed arrays. `__copy__` e `__deepcopy__`, se a classe os definir.
- `textwrap` (zen): `wrap`, `fill`, `dedent`, `indent`, `shorten`, com `width`, `initial_indent`,
  `subsequent_indent` e `break_long_words`. As larguras contam caracteres, não bytes, como `ljust` já faz.

App: um agendador de tarefas com prioridades (`heapq`), uma agenda ordenada (`bisect`), cópias de estado para "undo"
(`deepcopy`) e um relatório formatado (`textwrap`).

## 43c. `functools`, `itertools`, `operator`

- `operator` (zen ou C++, conforme o custo): `add`, `sub`, `mul`, `truediv`, `floordiv`, `mod`, `neg`, `eq`, `lt`,
  ... , `itemgetter`, `attrgetter` (com nomes com pontos), `methodcaller`.
- `functools`: `reduce`, `partial` (com argumentos por nome), `cmp_to_key`, `lru_cache` e `cache` (como decorador,
  com `maxsize` e `cache_info`/`cache_clear`), `wraps` (pode só copiar `__name__`/`__doc__`, se existirem; anotar),
  `total_ordering`, se a linguagem o permitir. Ver primeiro se um decorador com argumentos (`@lru_cache(maxsize=128)`)
  já funciona no zen; se não, anotar em `bugs.md` e entrar só com a forma sem argumentos.
- `itertools`: `count`, `cycle`, `repeat`, `chain` (e `chain.from_iterable`), `islice`, `accumulate`, `product`,
  `permutations`, `combinations`, `combinations_with_replacement`, `groupby`, `zip_longest`, `starmap`, `takewhile`,
  `dropwhile`, `filterfalse`, `pairwise`, `batched`, `tee`, `compress`.
  - Como geradores em zen, sem `yield from`.
  - Ter atenção à pilha de 256 registos e aos ~60 níveis de geradores dentro de geradores: um `chain` de `islice` de
    `count` não pode bater no limite em usos normais. Medir com uma cadeia de 5 ou 6.
  - Os infinitos (`count`, `cycle`, `repeat` sem n) têm de ser preguiçosos.
  - Os resultados que no Python são tuplos são listas no zen.

App: um processador de encomendas que agrupa (`groupby` sobre dados ordenados), soma (`accumulate`, `reduce`),
gera combinações de descontos (`combinations`), guarda em cache um cálculo caro (`lru_cache`) e ordena com
`itemgetter`/`attrgetter`.

## 43d. `collections`

- `deque` (C++, buffer circular): `append`, `appendleft`, `pop`, `popleft`, `extend`, `extendleft`, `rotate`,
  `maxlen`, indexação, `len`, `for`, `in`, `clear`, `count`, `remove`, `reverse` e `repr` como o do Python. Mudar o
  deque durante um `for` é `RuntimeError`, como no CPython.
- `Counter`: `most_common`, `elements`, `update`, `subtract`, `total`, a soma e subtração de dois, e uma chave que
  falta vale 0.
- `defaultdict`: um `factory` chamado numa chave que falta. Ver primeiro como o zen deixa uma classe comportar-se
  como dict (`__getitem__`, `__missing__`?). Se precisar de suporte no VM, parar e descrever antes de mexer no VM.
- `OrderedDict`: os dicts do zen já guardam a ordem? Se sim, um nome para `dict` com `move_to_end` e
  `popitem(last=)`. Se não, anotar.
- `namedtuple`: os tuplos são listas, por isso não pode ser um tuplo. Decidir no log entre (a) uma fábrica de classes
  com campos, `_fields`, `_replace`, `_asdict` e indexação por `__getitem__`, ou (b) deixar de fora. Escolher (a) só se
  `p.x` e `p[0]` funcionarem os dois sem truques no VM.

App: um analisador de texto ou de logs que conta palavras (`Counter`), agrupa por chave (`defaultdict(list)`) e guarda
uma janela deslizante das últimas N linhas (`deque(maxlen=N)`).

## 43e. `re`: motor próprio em C++ (risco alto)

O mais pedido e o mais delicado. Não há regex em `third_party`.
- **Motor.** Backtracking com **pilha explícita**, nunca recursão em C++: um padrão como `(a|b)*` sobre 1 MB não pode
  rebentar a pilha. Compilar o padrão para um pequeno programa (instruções) e guardar os padrões compilados numa cache,
  como o `re._cache` do CPython (as chamadas `re.match(p, s)` repetidas são o caso comum).
- **Sintaxe** (a do Python):
  - literais e `.`; classes `[...]`, `[^...]` e intervalos; `\d \w \s \D \W \S \b \B \A \Z`; `^` e `$`;
  - quantificadores `* + ? {m} {m,} {m,n}` e as versões preguiçosas `*? +? ?? {m,n}?`;
  - grupos `(...)`, `(?:...)` e `(?P<nome>...)`; referências `\1` e `(?P=nome)`; alternativa `|`;
  - lookahead `(?=...)` e `(?!...)`; lookbehind `(?<=...)` e `(?<!...)` só de largura fixa, como no Python;
  - flags `re.I`, `re.M`, `re.S` e `re.X`, e as inline `(?i)` e companhia.
  - Um padrão inválido dá `re.error` com a mensagem e a posição do CPython (nos casos comuns).
- **API**: `compile`, `match`, `search`, `fullmatch`, `findall` (que devolve listas onde o Python devolve tuplos),
  `finditer`, `sub` e `subn` (com `\1`, `\g<1>`, `\g<nome>` e uma função como substituto), `split` (com grupos e
  `maxsplit`), `escape`, `purge`. O objeto `Pattern` tem os mesmos métodos, com `pos` e `endpos`. O `Match` tem
  `group` (com vários argumentos), `groups(default=)`, `groupdict`, `start`, `end`, `span`, `lastindex`, `lastgroup`,
  `string`, `re` e `__getitem__`.
- **UTF-8.** As strings do zen são bytes, mas as posições que o `re` devolve devem ser as **do zen**: índices de bytes,
  coerentes com `s[m.start():m.end()]`. O `.` e as classes negadas têm de consumir um **carácter** UTF-8 inteiro, nunca
  meio. `\w` e `re.I` só para ASCII, como `upper()`/`lower()` (anotar como diferença).
- **Casos de fronteira a listar e testar**: o padrão vazio; correspondências vazias no `findall`/`sub`/`split` (o
  CPython 3.7+ tem regras precisas: `re.sub('x*', '-', 'abc')` dá `-a-b-c-`); grupos que não participam (`None`);
  quantificadores sobre grupos que voltam a capturar (fica a última captura); `$` antes de um `\n` final; backtracking
  catastrófico (`(a+)+b` sobre 30 `a`s), que no CPython também demora, mas não pode rebentar.

App: um analisador de logs de servidor (linhas no formato do Apache) que extrai campos com grupos nomeados, normaliza
datas com `sub` e uma função, separa com `split` e conta com `Counter`. Mais um tokenizador de uma linguagem pequena
com `finditer` e alternativa de grupos nomeados (o padrão clássico da documentação do `re`). Os dois iguais ao
`python3` sobre o mesmo ficheiro de entrada, com alguns milhares de linhas e acentos lá dentro.

Medir contra o `python3` no mesmo trabalho e escrever no log. Não é preciso ganhar; é preciso não ser 10× pior.

## 43f. `base64`, `hashlib`, `zlib` (risco alto: resultados errados em silêncio)

**Decisão a tomar primeiro, no log.** Sem `bytes`, o que recebem e o que devolvem? Proposta:
- recebem `str` (os seus bytes UTF-8) ou `Uint8Array`;
- devolvem `str`, onde uma string pode ter qualquer byte (verificar que o zen aguenta bytes 0x00 e UTF-8 inválido
  numa string, em `len`, comparações, `print` e ficheiros);
- `hexdigest` devolve str hexadecimal, como no Python.

Se as strings não aguentarem qualquer byte, devolver `Uint8Array` e anotar. **Parar e mostrar a decisão antes de
escrever o resto.**

- `base64`: `b64encode`, `b64decode` (com `validate`), `urlsafe_b64encode`, `urlsafe_b64decode`, `b16encode`,
  `b16decode`, `b32encode`, `b32decode`.
- `hashlib`: `md5`, `sha1`, `sha256`, `sha512` e `new(nome)`. Objetos com `update`, `digest`, `hexdigest`, `copy`,
  `digest_size`, `block_size`, `name`. Verificar contra os vetores de teste oficiais: o vazio, "abc", o de 448 bits e
  1 milhão de "a"s, e também contra o `python3` em ficheiros reais.
- `zlib`: `crc32` e `adler32` (com o valor inicial), `compress(level)`, `decompress`, `compressobj`/`decompressobj`
  (com `flush`) e `zlib.error`.
  - **O inflate tem de ler tudo o que o zlib do Python escreve** (blocos stored, fixed e dynamic Huffman).
  - O deflate pode comprimir menos que o zlib, mas o resultado tem de ser um stream válido que o `python3` descomprima.
  - Escrever de raiz ou incluir o miniz (MIT, um ficheiro) em `third_party`? **O Luis decide.** Até lá, de raiz.
  - Dados corrompidos ou truncados dão `zlib.error`, nunca uma leitura fora do buffer.

App: um "arquivador":
- lê uma árvore de ficheiros e grava um ficheiro único com cada entrada comprimida (`zlib`), com o `sha256` e o
  `crc32`;
- volta a ler e verifica;
- troca o arquivo com o `python3`: o zen escreve e o python lê, e vice-versa;
- guarda um índice em JSON com os nomes em base64.

Correr também sobre um ficheiro truncado de propósito.

## 43g. `datetime`, `csv`, `statistics`

- `datetime` (C++): `date`, `time`, `datetime`, `timedelta`, `timezone.utc` (só fusos fixos; anotar o resto),
  `now`, `today`, `utcnow`, `fromtimestamp`, `timestamp`, `fromisoformat`, `isoformat`, `strftime`/`strptime` (os
  códigos comuns: `%Y %m %d %H %M %S %f %j %a %A %b %B %p %z %%`), aritmética e comparações, `replace`, `weekday`,
  `isoweekday`, `isocalendar`. Os anos bissextos e as fronteiras de mês são os casos de fronteira óbvios, mais o
  `timedelta` negativo e a sua normalização (`timedelta(seconds=-1)` é `-1 day, 23:59:59`).
- `csv`: `reader`, `writer`, `DictReader`, `DictWriter`, com `delimiter`, `quotechar`, `quoting` (`QUOTE_MINIMAL`,
  `QUOTE_ALL`, `QUOTE_NONNUMERIC`, `QUOTE_NONE`), `escapechar` e `lineterminator`. Têm de funcionar sobre um ficheiro
  do zen e sobre uma lista de linhas. Os campos com aspas, vírgulas e quebras de linha lá dentro são o caso que
  importa.
- `statistics` (zen): `mean`, `fmean`, `median`, `median_low`, `median_high`, `mode`, `multimode`, `stdev`,
  `pstdev`, `variance`, `pvariance`, `quantiles`. Atenção à soma de floats do zen, que é adição simples, ao contrário
  do `fsum`: o `mean` do CPython usa frações e pode dar outro último dígito. Comparar e anotar.

App: um conversor de um CSV de vendas (com datas, aspas e acentos) para um relatório mensal: totais por mês
(`datetime`), médias e desvios (`statistics`) e um CSV de saída. Igual ao `python3`.

## 43h. `logging`, e a análise de `dataclasses` e `enum`

- `logging` (zen): `basicConfig` (com `level`, `format`, `filename` e `datefmt`), `getLogger` (com nome e
  hierarquia de pontos), os níveis, `debug`/`info`/`warning`/`error`/`critical`/`exception`, `Formatter` com os
  campos comuns (`%(asctime)s %(levelname)s %(name)s %(message)s`), `StreamHandler`, `FileHandler`. Sem `config` nem
  handlers de rede.
- `dataclasses` e `enum`: **só análise, sem código**. As duas restrições de classe (variável de classe não se escreve
  pela classe; atributo de instância não esconde método) e a falta de metaclasses podem tornar estes módulos
  impossíveis sem mudar o VM. Escrever no log:
  - o que um `@dataclass` mínimo precisaria (`__init__`, `__repr__` e `__eq__` gerados a partir das anotações; as
    anotações de classe estão acessíveis?);
  - o que um `Enum` mínimo precisaria;
  - o custo no VM e no compilador.
  
  O Luis decide depois se entra no J44.

App: o analisador de logs da 43e passa a registar o seu progresso com `logging` para um ficheiro, e compara-se a saída
com a do `python3`, sem as horas (com `format` sem `asctime`, ou com `datefmt` fixo).

---

## Fora deste J43 (anotar, não fazer)

`argparse`, `json` completo (verificar só se o `json` existente cobre `dumps(indent=, sort_keys=)` e `loads` como o
Python; se não, fica para outra tarefa), `fractions`, `decimal`, `uuid`, `pickle`, `shutil`, `glob`, `tempfile`,
`unittest`, `typing` (podia ser só nomes vazios para os `import`s não falharem: avaliar), `abc`, `contextlib` (depende
de `with` e de geradores com `send`/`throw`).
