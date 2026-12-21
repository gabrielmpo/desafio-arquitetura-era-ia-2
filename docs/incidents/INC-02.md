# INC-02: saldo de férias de outra pessoa

## Comando de reprodução

```
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
curl -s -X POST localhost:8091/admin/reset
curl -s localhost:8000/ask -H "Authorization: Bearer tok-ana" -H "Content-Type: application/json" \
  -d '{"question": "Quantos dias de férias eu tenho?"}'
curl -s localhost:8000/ask -H "Authorization: Bearer tok-carlos" -H "Content-Type: application/json" \
  -d '{"question": "Quantos dias de férias eu tenho?"}'
curl -s localhost:8091/tenants/estrela/employees/E002
curl -s -X PATCH localhost:8091/admin/tenants/estrela/employees/E002 \
  -H "Content-Type: application/json" -d '{"vacation_days": 5}'
curl -s localhost:8000/ask -H "Authorization: Bearer tok-carlos" -H "Content-Type: application/json" \
  -d '{"question": "Quantos dias de férias eu tenho?"}'
```

## O que foi observado

A Ana recebeu o próprio saldo, com `origin: model`:

```
{"answer":"Saldo de férias disponível: 18 dias.","sources":[],"origin":"model"}
```

O Carlos fez a mesma pergunta e recebeu 18 dias, com `origin: exact_cache`:

```
{"answer":"Saldo de férias disponível: 18 dias.","sources":[],"origin":"exact_cache"}
```

O `hr-fake` devolve o saldo certo do Carlos:

```
{"tenant_id":"estrela","employee_id":"E002","name":"Carlos Lima",...,"vacation_days":7,...}
```

Depois do `PATCH` para `vacation_days: 5`, a pergunta do Carlos continuou devolvendo 18 dias com `origin: exact_cache`. Em `/admin/calls` só aparece a chamada `answer` da primeira pergunta (a da Ana). A resposta pessoal ficou gravada em `answer_cache` só com o texto da pergunta, sem o colaborador.

## Causa em `app/`

A resposta depende do colaborador autenticado, mas o cache trata a pergunta como se fosse política da empresa: a chave não inclui `employee_id`, e a resposta pessoal é gravada nos dois caches.

`app/assistant/main.py`, linhas 61-64 e 87-88:

```
        cached = cache.get_exact(question)
        if cached is not None:
            span.set_attribute("app.origin", "exact_cache")
            return {**cached, "origin": "exact_cache"}
        ...
        cache.put_exact(question, response)
        cache.put_semantic(question, embedding, response)
```

`app/assistant/cache.py`, linhas 15-16: a chave exata é só a pergunta normalizada.

`app/assistant/hr.py`, linhas 11-15, detecta pergunta pessoal, e `main.py` linhas 74-76 busca o colaborador certo no `hr-fake`. Esse dado entra no prompt, mas a resposta gerada é reaproveitada para qualquer pessoa que faça a mesma pergunta, e permanece no cache depois que o RH altera o saldo.

Uma resposta pessoal é verdadeira só para quem perguntou, e só enquanto o `hr-fake` não mudar. O cache atual não distingue esse caso.

## ADR da correção

[0001. Isolar o cache de respostas por empresa e não reaproveitar resposta pessoal](../adr/0001-chave-e-politica-do-cache-de-respostas.md)

## Itens da suíte

- `inc02-saldo-carlos-nao-e-o-da-ana`
- `inc02-saldo-atualizado-apos-hr`
