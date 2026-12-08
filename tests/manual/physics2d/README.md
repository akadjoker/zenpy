# Motor 2D em Python puro (teste contra o CPython)

Três programas escritos como código de jogo normal; o mesmo ficheiro corre no CPython e no zen e a saída tem de ser
igual linha a linha (a única diferença aceite: os tuplos imprimem-se como listas).

- `physics.py`: corpos rígidos (círculos e polígonos), SAT com recorte de faces, impulsos com atrito, correção de
  posição, grelha espacial com chaves em tuplo, juntas de distância, sono. 74 corpos, 900 frames; checksum, energia
  e o estado de cada corpo.
- `engine.py`: árvore de nós com transforms pai/filho, sinais, tweens com easings, corrotinas (geradores), máquinas
  de estados por `getattr`, timers, fila de eventos, save/load em JSON, `super()`.
- `spatial.py`: BVH (construção recursiva com SAH, raycasts, consultas verificadas por força bruta), A* com heap
  binária própria, raycast DDA na grelha, pool de objetos.

Correr: `python3 physics.py > a; build_release/bin/zen physics.py > b; diff a b` (com teto de memória).
Os três dão o mesmo que o CPython em release, `.zbc`, ASAN e GC stress.

## O que apareceu (2026-12-08)

Valores errados sem aviso (corrigidos):
- `__iadd__`, `__isub__`, `__imul__`, ... eram ignorados: `a += b` corria `__add__` e ligava um objeto novo, e
  qualquer outro nome para `a` (um alias, um campo, um valor num dict) ficava com o valor velho. Agora uma classe
  que os define não compila, com uma mensagem que diz porquê (`tests/errors/inplace_dunder_*.py`).
- `__ne__`, `__setattr__`, `__getattribute__` e `__delattr__` eram ignorados da mesma forma: agora são recusados
  (`tests/errors/ne_dunder_refused.py`, `setattr_dunder_refused.py`).
- `"%r" % obj` chamava `obj.__rmod__` em vez de formatar; uma string à esquerda formata sempre, como em Python
  (`tests/189_percent_string_left_wins.py`).

Mensagens que enganavam (corrigidas):
- um decorador num método (`@staticmethod`, `@property`) dizia "Expected method definition in class body"
  (`tests/errors/class_method_decorator.py`);
- uma classe dentro de uma classe, idem (`tests/errors/nested_class.py`).

- Variáveis de classe são valores iniciais dos campos de instância: `A.n = 5` não mudava `a.n` de uma instância
  que já existia, nem `B.n` de uma subclasse (o Python mostra 5 nos dois). Decisão: escrever numa variável de
  classe através da classe é um erro (de compilação por nome, `Enemy.speed = v` / `+=`; em tempo de execução por
  variável, `type(self)` ou `setattr`); a leitura e a redefinição numa subclasse continuam. Testes
  `tests/errors/class_var_*.py`, `tests/190_class_var_read_and_override.py`, e
  `tests/191_difficulty_module_variable.py` (a dificuldade numa variável do módulo, igual no CPython).

Por decidir (não mexido):
- `print` é uma instrução: `f = print` e `lambda: print(x)` dão "Expected expression".
- `surface = area` (alias de um método no corpo da classe) dá "Expected method definition in class body".
- `OP_MOD_OBJ` não é emitido pelo compilador e o seu caminho de recurso usa o `%` do C (truncado), não o do Python.

Já conhecidos e recusados com erro claro (contornados nos programas): decoradores em métodos, genexpr entre
parênteses como argumento, `*args` seguido de argumentos só por nome, `yield from`, `gen.send`,
`StopIteration.value`, `yield a, b` sem parênteses, `json.dumps(sort_keys=)`, ints acima de 64 bits, herança
múltipla, atribuição a fatias, `+x` unário, `__getattr__`, `__setitem__`, `__call__`, `__int__`/`__float__`/`__index__`,
atributos novos numa classe em tempo de execução.
