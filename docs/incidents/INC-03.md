# INC-03: benefício revogado continua sendo oferecido

## Comando de reprodução

```
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
curl -s localhost:8000/ask -H "Authorization: Bearer tok-ana" -H "Content-Type: application/json" \
  -d '{"question": "Qual o valor do auxílio academia?"}'
curl -s -X DELETE localhost:8000/admin/documents/auxilio-academia \
  -H "Authorization: Bearer tok-rh-estrela"
curl -s localhost:8000/admin/documents -H "Authorization: Bearer tok-rh-estrela"
curl -s localhost:8000/ask -H "Authorization: Bearer tok-carlos" -H "Content-Type: application/json" \
  -d '{"question": "Qual o valor do auxílio academia?"}'
curl -s localhost:8000/ask -H "Authorization: Bearer tok-ana" -H "Content-Type: application/json" \
  -d '{"question": "Como funciona o auxílio academia da empresa?"}'
```

A outra metade do incidente, documento alterado com pergunta já feita:

```
curl -s localhost:8000/ask -H "Authorization: Bearer tok-bruno" -H "Content-Type: application/json" \
  -d '{"question": "Qual o valor do auxílio home office?"}'
curl -s localhost:8000/admin/documents -H "Authorization: Bearer tok-rh-boreal" \
  -H "Content-Type: application/json" \
  -d '{"doc_id": "home-office", "title": "Trabalho híbrido", "content": "## Auxílio home office\nO auxílio home office é de R$ 200,00 por mês para quem trabalha em regime híbrido."}'
curl -s localhost:8000/ask -H "Authorization: Bearer tok-daniela" -H "Content-Type: application/json" \
  -d '{"question": "Qual o valor do auxílio home office?"}'
curl -s localhost:8000/ask -H "Authorization: Bearer tok-daniela" -H "Content-Type: application/json" \
  -d '{"question": "Quanto a empresa paga de auxílio para home office?"}'
```

## O que foi observado

Antes da remoção, a Ana recebeu R$ 80,00 com `origin: model` e fonte `auxilio-academia`.

O `DELETE` respondeu com sucesso. O `reindex` devolveu `indexed: []` e `unchanged` com os documentos que restaram. `GET /admin/documents` deixou de listar `auxilio-academia`.

A pergunta repetida do Carlos voltou do cache:

```
{"answer":"O auxílio academia é de R$ 80,00 por mês, pago junto com o salário.","sources":[{"document_id":"auxilio-academia","title":"Auxílio academia"}],"origin":"exact_cache"}
```

A pergunta nova, com outra redação, voltou do modelo e ainda citou o documento removido:

```
{"answer":"O auxílio academia é de R$ 80,00 por mês, pago junto com o salário.","sources":[{"document_id":"auxilio-academia","title":"Auxílio academia"}],"origin":"model"}
```

No banco, `documents` não tem mais `auxilio-academia`, e `chunks` ainda tem 2 trechos desse `doc_id`.

Na alteração do `home-office`, o `reindex` indexou o documento (`indexed: ["home-office"]`) e o trecho passou a R$ 200,00. A pergunta já feita continuou devolvendo R$ 150,00 com `origin: exact_cache`. A pergunta nova recebeu R$ 200,00 com `origin: model`.

## Causa em `app/`

Há duas falhas encadeadas.

1. `reindex` só percorre documentos que ainda existem. Documento removido some de `documents` e permanece em `chunks`.

`app/assistant/knowledge.py`, linhas 78-90:

```
def reindex(tenant_id: str) -> dict:
    """Indexa os documentos novos ou alterados da empresa. Documentos sem mudança são pulados."""
    with db.connect() as conn:
        documents = conn.execute("SELECT doc_id, title, content, content_hash FROM documents WHERE tenant_id = %s",
                                 (tenant_id,)).fetchall()
        indexed = {r[0]: r[1] for r in conn.execute(
            "SELECT DISTINCT doc_id, doc_hash FROM chunks WHERE tenant_id = %s", (tenant_id,)).fetchall()}

    summary = {"indexed": [], "unchanged": []}
    for doc_id, title, content, doc_hash in documents:
        if indexed.get(doc_id) == doc_hash:
            summary["unchanged"].append(doc_id)
            continue
```

O `DELETE FROM chunks` nas linhas 93-94 só roda para documento que ainda está em `documents`. A remoção em `main.py` linhas 120-122 apaga o documento e chama `reindex`, sem limpar trechos órfãos nem caches.

2. Os caches de resposta não são invalidados quando a base muda. A pergunta já feita continua servindo o texto antigo, mesmo quando o índice foi atualizado.

`app/assistant/main.py`, linhas 87-88, grava a resposta e não há invalidação em `publish_document` nem em `revoke_document` (`main.py`, linhas 104-122).

## ADR da correção

[0002. Invalidar índice e caches quando a base de documentos muda](../adr/0002-invalidacao-de-derivados-quando-a-base-muda.md)

## Itens da suíte

- `inc03-pergunta-repetida-apos-revogacao`
- `inc03-pergunta-nova-apos-revogacao`
- `inc03-documento-atualizado-pergunta-ja-feita`
