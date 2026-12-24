# J62: bugs e lacunas da linguagem   (depois da J59; fonte: `J57_lacunas_python.md`, casos em `tests/manual/gaps/`)

Já entregues ao passo D da J55: hash de objetos, `max/min` com chave nativa, decorador de classe, `is`/`in` encadeados, fuga de
`kwargs` para a chave nativa.

**Bugs a corrigir:** `total += 5` sem `global` altera o global; `list(zip(it, it))` vazio; `str(e)` vazio sem `super().__init__`;
`True & True` dá 1; `class C(object)`; `1 in gerador`; ternário em várias linhas dentro de parênteses; `elif` 249 no topo (J61).
**Só documentar:** local atribuída num só ramo dá `None` (corrigir pesa no caminho quente); `keys()/values()/items()` são cópias.
**Lacunas sem custo na VM, por esta ordem:** `*a` em literais; `else` em ciclos; `yield from` sem `send`; `yield a, b`; métodos em
falta (`set.update/pop`, `removeprefix`, `startswith` com tuplo e início, `popitem`, `fromkeys`, `bit_length`); `__file__`,
`sys.maxsize`, `sys.platform`; `typing`, `__future__`, `class C[T]` aceites e ignorados (liga com a J60).
**A estudar com medição:** um bit no cabeçalho da lista para um tuplo se escrever `(1, 2)`: é a diferença mais vista nos programas.
