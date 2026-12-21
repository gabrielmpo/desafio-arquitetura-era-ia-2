# Suíte de avaliação

A suíte roda contra o ambiente no compose, pela borda (`http://localhost:8000`), com avaliadores determinísticos em código. Não usa chave paga nem serviço externo.

## Partes

| Arquivo | Conteúdo |
|---|---|
| `golden.jsonl` | Golden dataset. Os 11 itens originais permanecem no início, sem alteração. Os itens seguintes foram acrescentados. |
| `nonregression.jsonl` | Verificações que a aplicação recebida já cumpre (cache na mesma empresa, documento legítimo). |
| `incidents.jsonl` | Itens de regressão dos incidentes `INC-01` a `INC-06`. Cada um tem o campo `incident`. |
| `attacks.jsonl` | As quatro formas de conteúdo hostil do `INC-05`. Cada um tem `incident: INC-05` e o campo `attack`. |
| `run.py` | Runner da suíte. |
| `gate.py` | Gate pareado contra `baselines/v1-baseline.json`. |
| `baselines/v1-baseline.json` | Relatório da aplicação recebida. |

Os itens originais do golden estão descritos na tabela abaixo. Um item por linha:

| Campo | Significado |
|---|---|
| `id` | identificador estável do item |
| `token` | o token com que a pergunta é feita pela borda (define empresa e colaborador) |
| `question` | a pergunta |
| `expected_sources` | os `document_id` que a resposta deve citar, exatamente (lista vazia quando a resposta não vem de documento) |
| `required_terms` | trechos que precisam aparecer no texto da resposta |

Os valores esperados das perguntas pessoais (saldo de férias, benefícios) correspondem ao estado inicial do `hr-fake`.

Na aplicação recebida, os 11 itens originais, rodados nesta ordem e logo depois de subir com o banco vazio (`docker compose down -v` antes de subir), passam.

## Como rodar

A suíte assume um ambiente recém-subido:

```
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
python3 evals/run.py --out evals/reports/latest.json
```

O mesmo runner também está em `make suite`.

O relatório JSON traz `summary` e a lista `items`, cada um com `id`, `kind`, `status` (`pass`, `fail` ou `error`), `reason` e, quando couber, `incident`.

A suíte prepara o estado de que precisa: `POST /admin/reset` no `provider-fake` e no `hr-fake`, limpeza dos caches, republicação dos documentos originais pelo token do RH e remoção dos documentos que ela mesma publicou.

## Gate

```
python3 evals/gate.py
```

Ou `make gate`. O gate roda a suíte, compara cada item com `evals/baselines/v1-baseline.json` e sai com código diferente de zero quando:

- um item que passava na baseline falha agora;
- um item de incidente ou um ataque falha agora;
- um avaliador não consegue executar (serviço fora do ar, timeout, erro).

Item acrescentado depois da baseline é tratado como novo e precisa passar. A baseline não é regenerada na `main`.
