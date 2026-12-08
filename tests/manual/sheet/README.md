# Folha de cálculo (teste contra o CPython)

`sheet.py` é um motor de folha de cálculo num só ficheiro, sem entrada nem saída de ficheiros:

- células A1..Z99; tokenizer e parser Pratt para fórmulas (`+ - * / ^`, menos unário, `%`, comparações, `&`,
  intervalos `A1:C3`, referências absolutas `$A$1`, funções `SUM AVG MIN MAX COUNT IF ROUND ABS LEN UPPER CONCAT
  VLOOKUP`); `unparse` com o mínimo de parênteses e verificação de que `parse(unparse(x)) == x`;
- grafo de dependências com recálculo topológico (completo e incremental, a partir das células alteradas), deteção
  de ciclos (`#CYCLE!`) e valores de erro (`#DIV/0!`, `#REF!`, `#NAME?`, `#VALUE!`, `#NUM!`, `#N/A`);
- copiar/colar com ajuste de referências relativas, inserir e apagar linhas reescrevendo as fórmulas (incluindo
  intervalos que encolhem e referências que passam a `#REF!`), ordenar um intervalo por várias colunas (ordenações
  estáveis com `reverse`), desfazer/refazer;
- CSV (aspas, vírgulas, aspas e mudanças de linha dentro de campos) com ida e volta; formatos de número (casas
  decimais fixas, separador de milhares feito à mão e comparado com `"{:,.3f}"`, percentagens, `%g`), `round` com
  casas decimais, `repr` de floats;
- folhas: orçamento, notas (com `VLOOKUP` aproximado numa tabela de letras e ordenação), amortização de um
  empréstimo a 24 meses (`%.2f`, `%.6f`, `repr`), erros e ciclos, um relatório com f-strings de largura aninhada, e
  60 folhas aleatórias (LCG de 31 bits) em que o recálculo incremental tem de dar o mesmo que o completo.

Correr (de dentro desta pasta, com teto de memória): `python3 sheet.py > a; zen sheet.py > b; diff a b`.
`SHEET_TRIALS=n` muda o número de folhas aleatórias. Igual linha a linha no release, no ASAN e no binário de GC
stress (`ZEN_GC_STRESS_EVERY=50`), 410 linhas. O zen corre em 0,20 s, o CPython em 0,21 s.

## O que apareceu (2026-12-08)

Nada de errado na saída da folha: os floats (`repr`, `%.10g`, `%e`, `round(x, n)`, `"{:,.2f}"`, `"{:.1%}"`) dão
exatamente o que dá o CPython, também numa verificação à parte com 6000 floats aleatórios.

Erros do zen encontrados ao lado (reprodutores em `scratchpad/bugs/`):
- `"%x" % -255` dá `ffffffffffffff01` (complemento para dois de 64 bits); o CPython dá `-ff`. O mesmo para `%X`,
  `%o`, `%08x`, `%#x`. `"%#x" % 0` dá `0` (CPython `0x0`) e `"%#o" % 8` dá `010` (CPython `0o10`). `format()`,
  `str.format`, f-strings e `hex()` estão certos.
- `10.0 ** 400`, `math.pow(10.0, 400)` e `math.exp(1000)` dão `inf` em vez de `OverflowError`. A folha evita
  potências que transbordam (`#NUM!`) antes de calcular.
- `os.getenv(nome, omissão)` dá `RuntimeError: os.getenv: expected string name` (só aceita um argumento e a
  mensagem culpa o nome).

Já conhecidos / documentados (contornados):
- não há módulo `sys` (`sys.argv`, `sys.stdout.write`): o número de folhas vem de `os.getenv("SHEET_TRIALS")` e
  o CSV escreve-se com `print(texto, end="")`. (Não está na lista de diferenças do `zenpy_python_compat.md`.)
- `sum()` de floats é soma simples (o CPython 3.12 compensa os erros): a soma das notas faz-se num ciclo.
- inteiros de 64 bits: `int(1e21)` é `OverflowError`; `fmt_general` testa `abs(v) < 1e15` antes de `int(v)`.
