# Servidor de aplicação em texto (teste contra o CPython)

`server.py` é uma aplicação web sem sockets: texto do pedido entra, texto da resposta sai. Parser de pedidos HTTP
(linha, cabeçalhos, Content-Length, query com `%xx` e `+`, cookies), routing com parâmetros tipados (`<int:id>`,
`<slug:x>`) e 404/405 com `Allow`, decoradores `@app.route` ao nível do módulo, middleware em cadeia com closures
(relógio, log em ficheiro, limite de pedidos, sessão e Basic auth com base64 feito à mão), hierarquia de exceções
HTTP, motor de templates (`{{ x|filtro:arg }}`, `{% for %}...{% else %}`, `{% if %}`, escape de HTML, cache por
hash FNV-1a), armazenamento em ficheiros JSON (`with open`, `os.listdir`, `os.path`), cache LRU pela ordem do dict,
carrinho e talão formatado com `%-12s`.

Correr a partir de uma pasta temporária (escreve `./srv_data` e esvazia-a no fim):
`python3 server.py > a; zen server.py > b; diff a b` (com teto de memória). Única diferença aceite: tuplos impressos
como listas.

## O que apareceu (2026-12-08)

Mensagens que enganavam (corrigidas):
- Uma palavra que o zen reserva e o Python não (`match`, `enum`, `const`, `record`, `using`, `print`) usada como
  nome dava "Expected method name", "Expected expression", "Expected enum name"... Agora a mensagem diz que é uma
  palavra reservada do zen (`tests/errors/keyword_*.py`).
- `for ... else` e `while ... else` davam "Expected expression" no `else`; agora dizem que não existe e como o
  substituir com uma variável (`tests/errors/for_else.py`, `while_else.py`).
- `for line in f` sobre um ficheiro aberto diz agora para usar `f.readlines()` ou `f.read().splitlines()`
  (`tests/errors/file_not_iterable.py`).

Já conhecidos (contornados no programa): strings são bytes UTF-8 (`len`, `%-12s`, iteração e `ord()` de um byte de
um carácter maior), `json.dumps` escreve o UTF-8 tal como está (não `\uXXXX`), `"a" + 1` dá `"a1"` fora do modo
estrito, não há `str.encode`, `bytes` nem `os.rmdir`, `readlines()` tira as quebras de linha.
