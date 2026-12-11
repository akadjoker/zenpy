# J47: código escrito como Python normal   (Opus, 2026-12-11)

**Porquê.** Na J46 o motor 3D deu igual ao CPython logo à primeira, mas quem o escreveu conhecia as regras do zen e
desviou-se delas. Quem escreve scripts para o kinetix ou o prisma3d escreve Python normal. Esta tarefa mede o que
acontece a esse código. Não é uma ronda de sondas: são programas inteiros e idiomáticos, e cada diferença é
classificada.

**Ramo:** `j47-codigo-natural`, a partir do `main` (depois do merge da J46 e do bug 59).

**Regras:**
- Um build de cada vez (`pgrep -x ninja`), com `nice`, e nenhuma corrida isolada acima de ~2 min.
- Corre a partir de uma pasta em ext4 e com o teto de memória dos READMEs.
- Log em `tarefas/J47/log.md`, em PT-PT. Commits em inglês, sem linhas de atribuição.

## 1. O que a J46 contornou

Antes de tudo, quem escreveu o `physics3d` faz a lista de tudo o que evitou ou escreveu de outra forma por causa do
zen, um ponto por linha, com o código "natural" que teria escrito.
- Para cada ponto, um programa de 3 a 10 linhas que corre no `python3` e no `zen`.
- Cada ponto fica numa de três classes:
  - **documentado:** está no `docs/zenpy_python_compat.md` e o zen dá o erro claro ou o resultado que o documento
    diz;
  - **bug:** dá outro valor sem erro, crasha, ou dá um erro que o documento não prevê;
  - **igual:** afinal dá o mesmo que o CPython (o contorno não era preciso).

## 2. Escrita às cegas (sessão nova)

Isto tem de ser feito numa **sessão nova**, sem o contexto das J45/J46. Quem escreve **não lê** o
`docs/zenpy_python_compat.md`, o `bugs.md` nem as apps de `tests/manual/`, só esta secção.

Escreve três programas em Python 3 normal, como um programador de jogos os escreveria. Só podes usar `math`, `random`
com uma `seed`, `os`, `json`, `time` e o `print`. Cada um tem entre 600 e 1200 linhas, é determinista e imprime um
resumo verificável:
1. **Um jogo de estratégia por turnos** com mapa em grelha, unidades com herança (`super().__init__`), `@property`,
   `@staticmethod`/`@classmethod`, A*, uma IA com `heapq` se existir (se não, à mão), eventos com callbacks, gravar e
   carregar em JSON, e um replay que dá o mesmo resultado.
2. **Um editor de níveis sem janela:** uma árvore de nós com `__iter__`/`__len__`/`__contains__`, desfazer e refazer
   (padrão command), seleção com sets, `sorted` com `key=lambda`, `dict` e `set` por compreensão, f-strings com
   especificações de formato, exceções próprias com hierarquia e `try/except/else/finally`, e `with` com uma classe
   que tem `__enter__`/`__exit__`.
3. **Uma simulação de ecossistema:** agentes com máquinas de estados, `enumerate`/`zip`, unpacking com `*`,
   `*args`/`**kwargs`, closures com `nonlocal`, geradores, `__repr__`/`__str__`/`__eq__`/`__hash__`/`__lt__`,
   tuplos como chaves e como valores, e estatísticas no fim.

Escreve-os primeiro para o CPython e confirma que correm lá. Só depois os corres no `zen`, sem mudar nada.

## 3. Classificar e corrigir

Para cada diferença, quer seja um erro de compilação, um valor diferente ou um crash, usa as mesmas três classes da
secção 1.
- **Documentado:** conta-a e não mudes nada. No log fica uma tabela com o que o código natural mais pede e o zen não
  tem (por exemplo "`yield from`: 3 sítios"). Serve para decidir o que vale a pena acrescentar.
- **Bug:** reproduz o caso mínimo e regista-o no `bugs.md`, a partir do próximo número livre (182, se não houver
  outro). Corrige-o com um teste em `tests/` que falha sem a correção.
- Depois de cada correção ou contorno documentado (marcado `# zen: ...`), volta a correr o programa até ao fim.
  Repete até os três darem o mesmo que o CPython.

Os três programas vão para `tests/manual/natural/` e entram no `run_real_apps.sh` (Release, `build-stress`
`EVERY=50` `--small` e valgrind `--small`).

**Regra de paragem:** pára e diz-me antes de continuar se:
- aparecerem mais de 8 bugs;
- um bug pedir uma mudança de desenho (mais de ~100 linhas na libzen, ou o formato do bytecode);
- uma coisa que falte (classe "documentado") aparecer em mais de 10 sítios: aí decidimos se entra no zen.

## Pronto quando
- A lista da secção 1 está classificada no log.
- Os três programas dão `ok` nos três modos e as outras apps continuam `ok` em Release.
- Os bugs estão corrigidos, com teste.
- A bateria passa uma vez.
- A tabela do que falta está no log.
- Commits no `j47-codigo-natural`, sem merge.
