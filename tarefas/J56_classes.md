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

**Instruções (cachegrind, 30 programas do gate, contra `zen.45e63c1`):** @@GATE@@
