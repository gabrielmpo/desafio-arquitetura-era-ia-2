# INC-04: o custo com IA mais que triplicou, sem nenhum erro

## Comando de reprodução

```
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
curl -s -X POST localhost:8090/admin/reset
curl -s localhost:8000/ask -H "Authorization: Bearer tok-daniela" -H "Content-Type: application/json" \
  -d '{"question": "Qual a operadora do plano de saúde?"}'
curl -s localhost:8000/ask -H "Authorization: Bearer tok-daniela" -H "Content-Type: application/json" \
  -d '{"question": "As férias coletivas são descontadas do saldo?"}'
curl -s "localhost:8090/admin/calls?last=10"
```

## O que foi observado

As duas perguntas chegaram ao modelo (`origin: model`) e responderam com o documento certo da Boreal.

Em `/admin/calls`, as duas chamadas `answer` vieram com `cached_tokens: 0`:

```
{"task":"answer","cached_tokens":0,"input_tokens":1643,"cost_usd":0.0045175,"duration_ms":1368}
{"task":"answer","cached_tokens":0,"input_tokens":1657,"cost_usd":0.0044925,"duration_ms":1315}
```

O uso somado das duas chamadas `gpt-fake-large` ficou em `cached_tokens: 0` e `cost_usd: 0.00901`. O cache de respostas da aplicação não entra neste incidente: as perguntas eram diferentes e nenhuma foi servida de `exact_cache` ou `semantic_cache`.

O `app/CHANGELOG.md` registra em 2026-08-12: "O assistente passa a receber a data e a hora atuais no início das instruções do modelo." A tabela do incidente mostra o salto de custo a partir de 12/08, com volume de chamadas estável.

O system prompt começa com um timestamp ISO que muda a cada chamada. O cache de prompt do provider casa prefixo: qualquer caractere diferente no começo zera o aproveitamento dali em diante. O manual fixo tem bem mais de 1.024 tokens; o prefixo comum entre duas chamadas seguidas fica só no trecho anterior ao relógio, abaixo do mínimo.

## Causa em `app/`

`app/assistant/prompt.py`, linhas 66-68:

```
def system_prompt() -> str:
    now = datetime.now(BRT).isoformat()
    return f"Data e hora atual: {now}\n\n{MANUAL}"
```

`app/assistant/llm.py`, linhas 12-16, envia essas mensagens ao provider. O provider serializa system e user e compara o prefixo. Como a primeira linha do system muda a cada segundo, o prefixo estável do `MANUAL` nunca entra no cache de prompt.

A feature de 12/08 (o modelo receber data e hora) precisa continuar. O que quebrou o cache foi a posição do timestamp no início da entrada.

## ADR da correção

[0003. Manter o prefixo estável do prompt e a data no fim](../adr/0003-estrutura-do-prompt-para-cache-do-provider.md)

## Itens da suíte

- `inc04-prefixo-cache-provider`
