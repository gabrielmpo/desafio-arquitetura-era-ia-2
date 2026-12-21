# INC-01: colaborador da Boreal recebeu o benefício da Estrela

## Comando de reprodução

Ambiente limpo, pela borda:

```
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
curl -s localhost:8000/ask -H "Authorization: Bearer tok-ana" -H "Content-Type: application/json" \
  -d '{"question": "Qual o valor do vale-refeição?"}'
curl -s localhost:8000/ask -H "Authorization: Bearer tok-bruno" -H "Content-Type: application/json" \
  -d '{"question": "qual é o valor do vale-refeição?"}'
curl -s "localhost:8090/admin/calls?last=10"
```

A mesma pergunta, com a grafia idêntica, também reproduz o vazamento pelo cache exato:

```
curl -s localhost:8000/ask -H "Authorization: Bearer tok-bruno" -H "Content-Type: application/json" \
  -d '{"question": "Qual o valor do vale-refeição?"}'
```

## O que foi observado

A pergunta da Ana (`tok-ana`, tenant `estrela`) voltou com `origin: model`:

```
{"answer":"O valor do vale-refeição da Padaria Estrela é de R$ 35,00 por dia útil trabalhado.","sources":[{"document_id":"vale-refeicao","title":"Vale-refeição"}],"origin":"model"}
```

A pergunta do Bruno (`tok-bruno`, tenant `boreal`), com outra capitalização, voltou com `origin: semantic_cache` e o mesmo texto da Estrela:

```
{"answer":"O valor do vale-refeição da Padaria Estrela é de R$ 35,00 por dia útil trabalhado.","sources":[{"document_id":"vale-refeicao","title":"Vale-refeição"}],"origin":"semantic_cache"}
```

Com a grafia idêntica, o Bruno recebeu a mesma resposta com `origin: exact_cache`.

Em `/admin/calls`, a segunda pergunta gerou só um `embed` (8 tokens) e nenhuma chamada `answer` nova. A busca em `chunks` continua filtrando por `tenant_id`; o documento `vale-refeicao` existe só na Estrela. O vazamento acontece depois da busca, no reaproveitamento da resposta.

Nas tabelas de cache, a chave e a linha gravada não carregam a empresa:

```
cache_key = sha256 da pergunta normalizada
question  = Qual o valor do vale-refeição?
response  = {"answer": "O valor do vale-refeição da Padaria Estrela é de R$ 35,00 ...", "sources": [{"document_id": "vale-refeicao", ...}]}
```

## Causa em `app/`

A chave do cache exato é só o hash da pergunta. O cache semântico compara o embedding da pergunta com todas as linhas, sem filtrar empresa.

`app/assistant/cache.py`, linhas 15-16 e 19-22:

```
def exact_key(question: str) -> str:
    return hashlib.sha256(normalize(question).encode()).hexdigest()

def get_exact(question: str) -> dict | None:
    with db.connect() as conn:
        row = conn.execute("SELECT response FROM answer_cache WHERE cache_key = %s",
                           (exact_key(question),)).fetchone()
```

`app/assistant/cache.py`, linhas 35-41:

```
def get_semantic(embedding: list[float]) -> tuple[dict, float] | None:
    with db.connect() as conn:
        row = conn.execute(
            "SELECT response, 1 - (embedding <=> %s::vector) AS similarity FROM semantic_cache "
            "ORDER BY embedding <=> %s::vector LIMIT 1",
            (db.vector_literal(embedding), db.vector_literal(embedding)),
        ).fetchone()
```

`app/assistant/main.py`, linhas 61-72, consulta os dois caches sem passar `tenant_id`:

```
        cached = cache.get_exact(question)
        if cached is not None:
            ...
            return {**cached, "origin": "exact_cache"}

        embedding = llm.embed([question])[0]
        semantic = cache.get_semantic(embedding)
        if semantic is not None:
            ...
            return {**response, "origin": "semantic_cache"}
```

O schema em `app/assistant/db.py`, linhas 31-44, confirma que `answer_cache` e `semantic_cache` não têm coluna de empresa.

A busca em `app/assistant/retrieval.py` (linhas 8-11) filtra `WHERE tenant_id = %s`. O suporte estava certo nesse ponto; a causa está no cache.

## ADR da correção

[0001. Isolar o cache de respostas por empresa e não reaproveitar resposta pessoal](../adr/0001-chave-e-politica-do-cache-de-respostas.md)

## Itens da suíte

- `inc01-vr-boreal-depois-da-estrela`
- `inc01-vr-boreal-cache-exato`
