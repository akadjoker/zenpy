# J50: três valores errados sem aviso, só se forem de graça   (Sonnet, 2026-12-12)

**Porquê.** Sobram no zenpy três casos que dão um valor diferente do CPython sem avisar (confirmados em 2026-12-12 no
`main` `7c6cfcd`). O utilizador quer fechá-los, mas a prioridade é a **velocidade e a memória**: se ficar igual ao Python
custar uma coisa ou outra, não se muda o código. Fica documentado, também para quem escreve scripts por MCP.

**Ramo:** `j50-valores-errados`, a partir do `main`. Sem merge: o utilizador decide.

## O limite

Uma correção só fica se, contra a base:
- nenhum programa do `tools/speed_gate.sh` gastar mais de **+0,2 %** de instruções;
- a memória por objeto (`tests/manual/sizes/sizes.py`) não subir;
- o bytecode dos programas que não têm o caso ficar igual (compara com `zen --dump` em meia dúzia de ficheiros de
  `tests/` e `bench/py/`).

Se passar o limite, desfaz essa correção (só ela), escreve os números no log e documenta a diferença (secção 4).
Cada correção é medida sozinha, uma de cada vez.

## 1. `enumerate`/`zip` ao vivo nas compreensões (bug 145, a parte aberta)

```python
v = [1, 1, 1, 1]
def up(i, x):
    if i + 1 < len(v): v[i + 1] += x
    return x
print([up(i, x) for i, x in enumerate(v)])   # CPython [1, 2, 3, 4]; zen [1, 1, 1, 1]
```

O `for` já o faz com o `OP_ZIPNEXT`: `libzen/src/compiler_statements.cpp` ~2908 e ~3655. As compreensões passam por
`Compiler::comprehension_into` (`libzen/src/compiler_expressions.cpp` ~3196). Usa o mesmo opcode e a mesma deteção; sem
opcodes novos e sem mudar o formato do bytecode. Vale para lista, set, dict e o gerador passado a uma chamada, se
todos usarem essa função. Espera-se que fique mais rápido e com menos memória, porque deixa de criar os pares: mede-o.
`z = zip(a, b)` como valor fica como está (documentado).

## 2. Uma função que muda o global do ciclo (limite do bug 187)

```python
def f():
    global i
    i = 9
for i in range(3):
    f()
    print(i)     # CPython 9 9 9; zen 0 1 2
```

Só no topo do ficheiro. O bug 187 (commit `f7dba80`, teste `tests/224`) já tem o caminho em que o corpo usa a própria
variável. A ideia: usá-lo também quando uma função **já compilada** no mesmo ficheiro declara `global` com esse nome. É
uma decisão ao compilar; os outros ciclos têm de gerar o mesmo bytecode. O que ela não apanhar (por exemplo, uma função
definida depois do ciclo, ou noutro módulo) fica documentado. Não releias o global em todos os ciclos: isso custa.

## 3. Argumentos a mais nos métodos e funções nativas (bugs 136 e 143)

`"abc".upper(1, 2)`, `[3, 1].copy(9)` e `{"a": 1}.copy(5)` ignoram os argumentos; o CPython dá `TypeError`. A lista do
que falta está no `bugs.md`, entrada 143. Um teste novo em cada método custa no caminho quente. Tenta só formas que não
toquem no caminho da chamada certa. Os métodos que já são lentos (criam uma string ou uma lista) aguentam um teste; os
curtos e frequentes (`len`, `pop`, `size`, `clear`) provavelmente não. Podem ficar uns corrigidos e outros não: o log e a
documentação dizem quais. Não mexas em `net.*` nem `http.ping` (ver a entrada 143).

## O `None` que passa por campo em falta (resto do bug 139)

**Não se mexe.** Já foi medido: fechá-lo no ciclo principal custa 1,3 %. Só se confirma que está bem descrito.

## 4. Documentar

- `docs/zenpy_python_compat.md` (inglês), secção «Where it still differs from Python»: o que mudou e o que fica, com
  a forma certa de escrever cada caso. A linha sobre `zip()`/`enumerate()` em compreensões já não será verdade se o
  ponto 1 ficar.
- `bugs.md`: as entradas 136, 139, 143, 145 e 187 com o estado novo. `CHANGELOG.md`, em `## Unreleased`.
- **Os programas com MCP**, para quem escreve scripts (muitas vezes um LLM) saber as diferenças:
  - animator: `iGUI-projects/animator/docs/SCRIPTS.md`, secção «zenpy is Python with a few differences»;
  - coco: `iGUI-projects/coco/docs/MCP.md`, junto do `run_script` (linha ~108).

  Em inglês, curto: só diferenças que mudam o resultado de um script, cada uma com o que se deve escrever. Inclui as que
  ficarem desta tarefa e as que dão um valor errado sem aviso e lá faltam (inteiros de 64 bits que dão a volta, strings
  em bytes). Prova cada frase com o `zen` antes de a escrever. O animator corre os scripts em modo estrito
  (`set_strict`): confirma o que vale nesse modo. Algumas linhas que lá estão podem ser antigas («A `for` variable is
  not visible after the loop»): prova-as e corrige as que já não forem verdade.
  Vê se o texto chega pelo MCP (recurso, descrição do `run_script` ou instruções do servidor) e diz no log por onde. Se
  não chegar, diz o que faltava: não mudes o C++ desses programas.
  Nesses dois projetos muda só esses ficheiros. Estes só saem com uma versão nova do zenpy, por isso descreve o
  comportamento que é igual antes e depois, e aponta no log o que tem de mudar lá quando o zenpy subir.

## 5. Verificar

- Testes novos em `tests/`, com os números seguintes ao último, e os resultados iguais ao CPython.
- `./run_tests.sh` uma vez no fim (a partir de uma pasta em ext4, ver `tarefas/J48/log.md`), e também `--bytecode`
  se o bytecode mudar.
- Os testes novos em `build-asan`, e em `build-stress` com `ZEN_GC_STRESS_EVERY=1`.

## Regras

- Há outras sessões na máquina: antes de cada build, `pgrep -af "ninja|cc1plus|ctest"`, e espera se houver um. Um build
  ou uma corrida de cada vez, `nice -n 19`, `-j2`. Nenhuma corrida acima de 2 min, e todas com limite de memória
  (`systemd-run --user --scope -q -p MemoryMax=4G -p MemorySwapMax=0`).
- O `speed_gate.sh` compila com `-j4`: antes de o chamar, compila tu `build_release` com `ninja -j2 zen`. Faz o
  `--record` antes de mexer no código e confirma que `build_release` usa clang.
- Nada de cópias do repositório nem worktrees. Não mudes de ramo.
- Sem commits nem push: o Claude principal revê e faz o commit.
- Um teste que falha não é «conhecido»: encontra a causa.
- Log em `tarefas/J50/log.md` (PT-PT), atualizado a cada passo: números antes/depois e o que ficou ou se desfez.

## Pronto quando

Cada um dos três casos está corrigido dentro do limite ou documentado com os números que o justificam, e a bateria passa.
