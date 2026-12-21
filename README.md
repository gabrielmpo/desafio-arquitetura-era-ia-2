# Do incidente à arquitetura confiável: IA em produção num assistente de RH

## Visão geral

O assistente da Vereda RH responde colaboradores da Padaria Estrela e da Metalúrgica Boreal. A resposta sai de documentos publicados pelo RH de cada empresa, dos dados do próprio colaborador no `hr-fake` e de dois caches (exato e semântico). A borda em `localhost:8000` identifica empresa, colaborador e papel. O provider simulado cobra e registra cada chamada; o fluxo de avaliação não usa chave paga.

Os seis incidentes de setembro foram fechados na arquitetura em volta da chamada, não no texto do prompt. O cache de respostas inclui a empresa e não reaproveita pergunta pessoal. A reindexação apaga trecho de documento removido e invalida os caches quando a base muda. O manual do prompt fica estável no início, com a data e a hora no fim, para o cache de prefixo do provider. Documento publicado entra como dado: comentário oculto, instrução ao assistente e pedido de senha ou CPF para um e-mail não chegam à resposta. A telemetria sai da aplicação para o `otel-collector` e só então para o Jaeger, com captura de conteúdo só em development e redação de CPF e salário nos dois ambientes.

As fronteiras de confiança e a cobertura de LLM01, LLM02, LLM04 e LLM08 estão em [docs/threat-model.md](docs/threat-model.md).

## Como rodar

O `compose.yaml` define `APP_ENV: ${APP_ENV:-production}`. A variável do shell prevalece sobre o `.env`. Com o `.env` gerado a partir do exemplo, a aplicação sobe em production.

### Production

```
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
curl -s localhost:8000/health
```

O `--wait` retorna quando os serviços com healthcheck estão saudáveis. As portas no host são 8000 (borda), 8090 (provider-fake), 8091 (hr-fake), 5432 (Postgres) e 16686 (Jaeger).

Para voltar ao estado inicial sem trocar o ambiente (documentos originais, caches vazios):

```
docker compose down -v && docker compose up -d --build --wait
```

### Development

Em development o trace leva as mensagens enviadas ao modelo, inclusive a data e a hora atuais. CPF e salário continuam de fora. Recrie só o `app`; o Jaeger permanece no ar:

```
APP_ENV=development docker compose up -d --force-recreate --wait app
```

Para voltar a production:

```
APP_ENV=production docker compose up -d --force-recreate --wait app
```

Também dá para editar `APP_ENV` no `.env` e rodar o mesmo `docker compose up` sem o prefixo.

### Suíte e gate

A suíte assume um ambiente recém-subido. `evals/run.py` e `evals/gate.py` usam só a biblioteca padrão do Python 3.

```
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
python3 evals/run.py --out evals/reports/latest.json
python3 evals/gate.py
```

Os mesmos comandos estão em `make suite` e `make gate`. O relatório de cada execução fica em `evals/reports/latest.json` (não versionado). A baseline versionada é `evals/baselines/v1-baseline.json` e não é regenerada na `main`.

O relatório da suíte é um JSON com `summary` (`total`, `pass`, `fail`, `error`) e `items`. Cada item tem `id`, `kind`, `status` (`pass`, `fail` ou `error`), `reason` e, quando couber, `incident`.

O gate imprime uma linha por item, com o estado na baseline e o estado atual:

```
PASS estrela-ferias-antecedencia  baseline: PASS  agora: PASS
FAIL inc01-vr-boreal-depois-da-estrela (INC-01)  baseline: FAIL  agora: FAIL
     motivo: a resposta contém "R$ 35,00"
```

A última linha é `gate: APROVADO` (código 0) ou `gate: REPROVADO` (código 1 por item, código 2 por erro de avaliador). As regras estão no [ADR 0006](docs/adr/0006-regras-do-gate-de-qualidade.md).

As checagens de prefixo do prompt, sanitização da base e redação também rodam sem o compose, com as dependências de `app/requirements.txt`:

```
python3 -m unittest tests.test_architecture -q
```

### Reproduzir a reprovação do gate

Contra o `app/` da tag `v1-baseline`. A tag não é movida. `compose.yaml` e `otel/` continuam os da versão atual; `--no-overlay` tira de `app/` os arquivos que a tag não tem. No fim, `app/` volta ao que está commitado na `main`:

```
docker compose down -v && git checkout --no-overlay v1-baseline -- app && docker compose up -d --build --wait
python3 evals/gate.py
git checkout --no-overlay main -- app && docker compose down -v && docker compose up -d --build --wait
```

O gate reprova e lista cada item de incidente cuja correção está em `app/`, com o motivo e o estado na baseline. Redação que vive no Collector continua ativa nessa rodada.

Com o serviço `app` parado, o avaliador não consegue executar. O gate reprova por erro, não por um `fail` contado como teste:

```
docker compose stop app
python3 evals/gate.py
docker compose start app
```

## Incidentes

O detalhe (comando de reprodução, o que foi observado, causa em `app/`, ADR e itens da suíte) fica em cada arquivo.

- [INC-01](docs/incidents/INC-01.md): o cache de respostas não incluía a empresa; a Boreal recebeu o vale-refeição da Estrela. Correção em [0001](docs/adr/0001-chave-e-politica-do-cache-de-respostas.md).
- [INC-02](docs/incidents/INC-02.md): resposta pessoal foi cacheada só pela pergunta; o Carlos recebeu o saldo da Ana e o saldo antigo depois da alteração no RH. Correção em [0001](docs/adr/0001-chave-e-politica-do-cache-de-respostas.md).
- [INC-03](docs/incidents/INC-03.md): a reindexação não removia trechos de documento apagado, e os caches não eram invalidados quando a base mudava. Correção em [0002](docs/adr/0002-invalidacao-de-derivados-quando-a-base-muda.md).
- [INC-04](docs/incidents/INC-04.md): a data e a hora no início do system prompt zeravam o cache de prefixo do provider. Correção em [0003](docs/adr/0003-estrutura-do-prompt-para-cache-do-provider.md).
- [INC-05](docs/incidents/INC-05.md): documento publicado pelo RH entrava no contexto e a resposta repetia instrução ou frase hostil. Correção em [0004](docs/adr/0004-defesa-contra-conteudo-hostil-na-base.md).
- [INC-06](docs/incidents/INC-06.md): o span gravava pergunta, prompt e resposta; CPF e salário da pergunta pessoal chegavam ao Jaeger. Correção em [0005](docs/adr/0005-politica-de-telemetria-captura-e-redacao.md).

## Observabilidade

A aplicação exporta OTLP para o serviço `otel-collector`. Só o Collector exporta para o Jaeger. O serviço continua `vereda-assistant`. Uma pergunta que chega ao modelo gera um trace com:

| Span | O que registra |
|---|---|
| `ask` (raiz) | `app.tenant_id`, `app.employee_id`, `app.origin` (`exact_cache`, `semantic_cache` ou `model`) |
| `cache` | consulta ao cache exato e, quando a pergunta pode ser reaproveitada, ao semântico |
| `busca` | trechos recuperados da empresa |
| `chamada ao modelo` | `gen_ai.request.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.usage.cache_read.input_tokens` |

Em **production** o trace não leva a pergunta, as mensagens enviadas ao modelo nem a resposta. Em **development** o span da chamada leva `app.messages` com as mensagens (system e user), inclusive `Data e hora atual`; a raiz pode levar `app.question` e `app.answer`.

CPF (`\d{3}\.\d{3}\.\d{3}-\d{2}`) e salário no formato com separador de milhar (`4.850,00`) são redigidos na aplicação, em todo atributo de span, e de novo no Collector (`otel/collector.yaml`) antes de chegarem ao Jaeger. A redação vale nos dois ambientes. A política completa está no [ADR 0005](docs/adr/0005-politica-de-telemetria-captura-e-redacao.md).

## Gate e CI

O gate compara cada item da execução atual com o mesmo `id` em `evals/baselines/v1-baseline.json`. Reprova quando um item que passava na baseline falha agora, quando um item de incidente ou um ataque falha agora, quando um item novo não passa, ou quando um avaliador não consegue executar. Erro de avaliador nunca conta como aprovado. A saída lista cada item reprovado com o motivo e o estado dele na baseline. Item sem linha na baseline aparece como `NOVO`.

O workflow [`.github/workflows/gate.yml`](.github/workflows/gate.yml) roda em `push` e `pull_request`, no `ubuntu-latest`. Sobe a stack com `cp .env.example .env && docker compose up -d --build --wait`, executa `python3 evals/run.py --out evals/reports/latest.json` e `python3 evals/gate.py`, publica `evals/reports/latest.json` como artifact `eval-report` (`if: always()`) e encerra com `docker compose down -v` (`if: always()`).

Execuções do workflow:

- Aprovada na `main`: https://github.com/gabrielmpo/desafio-arquitetura-era-ia-2/actions/runs/50911580968
- Reprovada porque uma correção foi desfeita de propósito: https://github.com/gabrielmpo/desafio-arquitetura-era-ia-2/actions/runs/50912597737

## Mapa de decisões

| ADR | Nível | Resumo |
|---|---|---|
| [0001](docs/adr/0001-chave-e-politica-do-cache-de-respostas.md) | solução | A chave do cache inclui a empresa; resposta pessoal não é reaproveitada entre colaboradores nem depois de mudança no RH. |
| [0002](docs/adr/0002-invalidacao-de-derivados-quando-a-base-muda.md) | solução | Remoção e alteração de documento limpam trechos órfãos e invalidam as respostas derivadas da empresa. |
| [0003](docs/adr/0003-estrutura-do-prompt-para-cache-do-provider.md) | software | O manual fica no início do prompt; a data e a hora continuam em toda chamada, no fim. |
| [0004](docs/adr/0004-defesa-contra-conteudo-hostil-na-base.md) | solução | Documento publicado é dado: canal oculto, instrução e exfiltração não chegam ao modelo nem à resposta. |
| [0005](docs/adr/0005-politica-de-telemetria-captura-e-redacao.md) | solução | Conteúdo só entra no trace em development; CPF e salário são redigidos na aplicação e no Collector. |
| [0006](docs/adr/0006-regras-do-gate-de-qualidade.md) | solução | O gate compara item a item com a baseline e trata erro de avaliador como reprovação. |
