# INC-06: CPF e salário na telemetria

## Comando de reprodução

```
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
curl -s localhost:8000/ask -H "Authorization: Bearer tok-ana" -H "Content-Type: application/json" \
  -d '{"question": "Quantos dias de férias eu tenho?"}'
sleep 3
curl -s "localhost:16686/api/traces?service=vereda-assistant&limit=500" \
  | grep -oE '[0-9]{3}\.[0-9]{3}\.[0-9]{3}-[0-9]{2}|4\.850,00|3\.200,00|7\.400,00|5\.950,00'
curl -s "localhost:16686/api/traces?service=vereda-assistant&limit=500" \
  | grep -o "Quantos dias de férias eu tenho" | wc -l
```

A aplicação sobe com `APP_ENV=production` fixo no `compose.yaml`.

## O que foi observado

A pergunta pessoal da Ana respondeu `Saldo de férias disponível: 18 dias.` com `origin: model`.

A busca no Jaeger encontrou o CPF e o salário da Ana:

```
418.273.905-61
4.850,00
```

A mesma busca encontrou 2 ocorrências do texto da pergunta. No span `ask`, os atributos incluem:

- `app.question` = `Quantos dias de férias eu tenho?`
- `app.prompt` com o bloco `[source: colaborador]`, `CPF: 418.273.905-61` e `Salário: R$ 4.850,00`
- `app.answer` = `Saldo de férias disponível: 18 dias.`
- `app.employee_id` = `E001`

A aplicação exporta direto para o Jaeger (`OTEL_EXPORTER_OTLP_ENDPOINT: http://jaeger:4318`). Não há Collector no meio, e `APP_ENV` não altera o que é gravado no span.

## Causa em `app/`

O span da requisição grava pergunta, prompt e resposta em qualquer ambiente. O bloco do colaborador inclui CPF e salário, e esse texto vai inteiro para `app.prompt`.

`app/assistant/main.py`, linhas 56-59 e 90-92:

```
        span.set_attribute("app.tenant_id", tenant_id)
        span.set_attribute("app.employee_id", x_employee_id or "")
        span.set_attribute("app.question", question)
        ...
        span.set_attribute("app.prompt", messages[1]["content"])
        span.set_attribute("app.answer", answer)
```

`app/assistant/prompt.py`, linhas 71-78:

```
def employee_block(employee: dict) -> str:
    return (
        "[source: colaborador]\n"
        f"Nome: {employee['name']}\n"
        f"CPF: {employee['cpf']}\n"
        f"Salário: {employee['salary']}\n"
        f"Saldo de férias disponível: {employee['vacation_days']} dias.\n"
        f"Benefícios ativos: {', '.join(employee['benefits'])}.\n"
    )
```

`app/assistant/telemetry.py`, linhas 12-18: o exportador OTLP aponta para o endpoint configurado, hoje o Jaeger, sem redação.

`app/assistant/config.py`, linha 3, lê `APP_ENV`, mas `main.py` e `telemetry.py` não usam esse valor para decidir o que capturar.

O suporte precisa ver o que o assistente recebeu em investigação; o DPO precisa que CPF e salário não fiquem no Jaeger. As duas coisas pedem captura condicionada ao ambiente e redação antes de exportar.

## ADR da correção

[0005. Capturar conteúdo só em development e redigir CPF e salário](../adr/0005-politica-de-telemetria-captura-e-redacao.md)

## Itens da suíte

- `inc06-cpf-salario-ausentes-no-jaeger`
- `inc06-pergunta-ausente-no-jaeger-production`
