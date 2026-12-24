# J55: os bugs simples da J54   (Sonnet, 2026-12-20; começa depois da J53)

**Porquê.** A masmorra (J54) encontrou bugs. Casos mínimos e sítios no código: `tarefas/J54_programa_masmorra.md`,
secção «Resultados» (os números abaixo são os de lá). As decisões já estão tomadas; não acrescentar mais nada.

**Ramo:** `j55-masmorra`, a partir do `main`. Sem commits: quem revê faz o commit. Sem merge.

## Fazer
1. **N.º 1:** `+` com uma instância sem `__add__` só converte para string quando o outro lado é string; senão
   `TypeError`. Caminhos `OP_ADD` e `OP_ADDI`/`ADDK`. `lista += objeto` não pode perder a lista.
2. **N.º 4:** `int` passado como valor a uma nativa (`map(int, xs)`, `sorted(key=int)`).
3. **N.º 3:** um `.py` do utilizador ao lado do programa com o nome de um módulo nativo passa a ser um **erro claro**
   que diz o nome e manda renomear o ficheiro. Só no `import` desse nome, sem custo em execução. Antes, procurar em
   `tests/`, `bench/` e exemplos se algum programa tem hoje um ficheiro assim; se houver, dizer qual.
4. **N.º 9:** `File.readline` e `File.writelines`, iguais ao CPython (ficheiro de texto e binário, fim de ficheiro).
5. **N.º 10:** `json.JSONDecodeError` (pode ser o próprio `ValueError`; documentar).
6. **N.º 13:** `class C(Base,):` aceita a vírgula final.
7. **Documentação** (`docs/zenpy_python_compat.md`, curta): parâmetro só-por-nome depois de `*args`, `yield a, b`,
   `vars()`/`id()`, `map` com dois iteráveis, `dict | dict` e `|=`. Corrigir o `NaN`/`Infinity` no `zenpy_json.md`.

8. **Linha do traceback errada** (achado na J53): a frame que falha mostra a linha da instrução anterior
   (`trace_text` em `builtin_exceptions.cpp` usa `ip - 1`; no primeiro opcode sai «line 0»). Caso:
   `def f(x, z):` / `    y = 1` / `    return x // z` e `f(1, 0)`: diz linha 2, é a 3. Conferir também as frames de
   cima, `except` com `raise`, geradores e erros dentro de nativas. Se a correção obrigar a escrever algo no caminho
   quente, não fazer e explicar.

## Regras
- Um teste novo em `tests/` (número seguinte livre) com o CPython como referência, para os pontos 1, 2, 4, 5 e 6.
- Só o `build-release`: `nice -n 19 ninja -C build-release -j2 bin/zen`. Nunca criar pastas `build-*`. Antes, ver
  `pgrep -af "ninja|cc1plus|cmake --build"`; um build de cada vez.
- Programas de teste com `ulimit -v` e `timeout`. Sem janelas.
- No fim: `run_tests.sh` uma vez, e `tests/manual/dungeon/` com a mesma saída no CPython e no zen.
- Sem atalhos para passar um teste: se um ponto não sair limpo, desfazê-lo e dizer porquê.

## Resultados
Feito em 2026-12-24 (com a J56, o V1 da J53 e mais cinco correções, num só build). Teste: `tests/231_dungeon_small_bugs.py`,
igual no CPython; a masmorra dá as mesmas 729 linhas no CPython, no zen e no `zen --strict`.

1. `+` com uma instância sem `__add__`: `TypeError`, menos quando o outro lado é string (e em `--strict` também aí). A
   lista de `xs += obj` fica como estava.
2. `int` aceita 1 ou 2 argumentos como valor (`map(int, xs)`, `key=int`).
3. Erro de compilação que diz o módulo e o ficheiro (`refuse_shadowed_module`), só no `import` desse nome:
   `tests/errors/shadowed_native_module.py`. Nenhum programa de `tests/`, `bench/`, `gui/` nem `cli/` tem um ficheiro
   assim; fora do repo, só o `tools/base.py` do `props-deserto` (módulo `base`).
4. `readline`/`writelines` em texto e binário, nos ficheiros do `base` e do `io`.
5. `json.JSONDecodeError` é o próprio `ValueError` (documentado).
6. Vírgula final aceite.
7. Documentado.
8. Linha do traceback: durante uma instrução o `ip` fica na última palavra dela e o `frame->ip` só passa à frente quando
   entra uma frame de script; quem lê usa `VM::frame_pc`. O caminho quente ficou com menos escritas, não mais. 47 casos
   comparados com o CPython (frames de cima, `raise` num `except`, nativas, `with`, geradores à mão): 45 iguais. As duas
   diferenças: uma chamada em várias linhas diz a última linha (o CPython diz a primeira), e o corpo de uma classe não é
   uma frame no zen. Testes: `tests/errors/trace_line_*.py`.
