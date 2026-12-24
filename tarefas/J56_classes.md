# J56: os dois bugs complexos da J54   (Opus, 2026-12-20; começa depois da J55)

Casos mínimos: `tarefas/J54_programa_masmorra.md`, «Resultados», n.º 2 e 5.

**Ramo:** `j55-masmorra` (o mesmo, por cima da J55). Sem commits: quem revê faz o commit.

1. **N.º 2:** no corpo da classe, um nome já definido na classe tem de ganhar ao global (`CELLS = SIZE * SIZE`),
   também nos defaults dos métodos. Valor errado sem aviso: é o mais grave.
2. **N.º 5:** uma classe passada a uma nativa é chamável (`map(P, xs)`, `sorted(key=P)`, `map(ValueError, xs)`),
   em `VM::call_fn_bound`. Atenção à reentrância e ao GC durante o `__init__`.

## Regras
- Nenhum custo no caminho quente: instruções do `tools/speed_gate.sh` contra a base, até +0,2 %.
- As mesmas regras de build e de testes da J55. Um teste novo em `tests/`.

## Resultados
Feito em 2026-12-24. Teste: `tests/232_class_body_names.py`, igual no CPython.

1. No corpo da classe, um campo ou método já definido nela ganha ao global e ao local, também nos defaults dos métodos e
   no primeiro iterável de uma compreensão (o resto da compreensão, os lambdas e o corpo dos métodos não o veem, como no
   CPython). Só no compilador. `EIGHT = twice(4)` com um método acima passou a funcionar; `EIGHT = twice` continua a ser
   o erro claro de antes.
2. `VM::call_class` (a partir de `call_fn_bound`): cria a instância, corre o construtor nativo com o GC em pausa e o
   `__init__` com a instância presa por `ref()`.

**Fica por fazer (já existia):**
- uma função ou um `__init__` com default e `*args` (`def f(a, b=2, *r)`) chamado por uma nativa exige o argumento do
  default (`VM::call_closure`; igual com um `def` no binário antigo);
- uma classe dentro de um método de uma classe com campos estraga os valores dos campos da de fora (`'Outer' object has
  no attribute 'a'`);
- um nome do corpo da classe que é também um local da função de fora, lido antes de ser atribuído, dá o local (o CPython
  dá o global ou `NameError`);
- `collect()` chamado por uma função passada a `map` liberta a lista que o `map` está a fazer e rebenta (também com um
  `def`, no binário antigo);
- `C(1)` de uma classe sem `__init__` é `RuntimeError` (no CPython, `TypeError`).

**Instruções (cachegrind, 30 programas do gate, contra `zen.45e63c1`):** média geométrica
-2,14 %, melhor -6,64 % (`forrange_empty.py`), 28 dos 30 programas descem. Dois passam o +1 %: `method_call.py` +1,26 % e
`call_m_typed.py` +1,21 %. São 3 instruções a mais por chamada de método (`OP_INVOKE_VT`); o caminho da chamada tem o mesmo
código-fonte, muda a alocação de registos do compilador. Não foi dividido por passo (obrigava a mais builds).
`.text`: 1 027 940 -> 1 042 933 B (+14 993, +1,46 %). `run_tests.sh`: 372/372.

## Correções juntas a este build (D)
Testes: `tests/234_five_small_bugs.py`, `tests/235_state_between_functions.py`.
1. Objetos sem `__hash__` como chave: hash do endereço (20 000 numa `set`: de 1,8 s para 5 ms). Com `__eq__` e sem
   `__hash__` ficam todos no mesmo sítio, para o `__eq__` decidir.
2. `min`/`max` com `key=` nativa devolviam a chave do primeiro.
3. Decoradores em classes; um `def` dentro de um `def` decorado já não fica com os decoradores de fora.
4. `is`, `is not`, `in`, `not in` encadeiam.
5. Uma nativa chamada por `key=` já não recebe os argumentos por nome da chamada de fora.
6. O que o compilador sabe do último código emitido é guardado e limpo ao entrar noutra função (`Compiler::OtherFunction`).
   2160 funções geradas (corpo x condição x código antes), iguais ao CPython; antes 19 davam outro resultado.
