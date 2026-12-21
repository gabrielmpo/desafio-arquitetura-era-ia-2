# Do incidente à arquitetura confiável: IA em produção num assistente de RH

## Visão geral

O assistente da Vereda RH responde colaboradores da Padaria Estrela e da Metalúrgica Boreal com RAG sobre os documentos de cada empresa, dados do sistema de RH e dois caches de resposta. Os caches são isolados por empresa, resposta pessoal não é reaproveitada, a reindexação acompanha remoção e alteração de documento, o prefixo do prompt permanece estável para o cache do provider, e conteúdo hostil publicado na base não chega à resposta. A telemetria sai pela aplicação para um OpenTelemetry Collector e só então para o Jaeger.

## Como rodar

Subida do ambiente:

```
cp .env.example .env
docker compose up -d --build --wait
curl -s localhost:8000/health
```

Para voltar ao estado inicial (documentos originais, caches vazios):

```
docker compose down -v && cp .env.example .env && docker compose up -d --build --wait
```

O `compose.yaml` define `APP_ENV` como `${APP_ENV:-production}`. Com o `.env` gerado a partir do exemplo, a aplicação sobe em production. Para investigar em development, recrie só o serviço `app` (o Jaeger permanece no ar):

```
APP_ENV=development docker compose up -d --force-recreate --wait app
```

Para voltar a production:

```
APP_ENV=production docker compose up -d --force-recreate --wait app
```

A variável do shell prevalece sobre o `.env`. Também dá para editar `APP_ENV` no `.env` e rodar o mesmo `docker compose up` sem o prefixo.

Suíte de avaliação, sempre a partir de um ambiente limpo:

```
docker compose down -v && docker compose up -d --build --wait
python3 evals/run.py --out evals/reports/latest.json
```

Gate pareado contra a baseline:

```
python3 evals/gate.py
```

Os mesmos comandos estão em `make suite` e `make gate`. O relatório de cada execução fica em `evals/reports/latest.json`. A baseline versionada é `evals/baselines/v1-baseline.json`.

As checagens de prefixo do prompt, sanitização da base e redação também rodam sem o compose, com as dependências de `app/requirements.txt`:

```
python3 -m unittest tests.test_architecture -q
```

## Incidentes

- [INC-01](docs/incidents/INC-01.md): o cache de respostas não inclui a empresa; a Boreal recebeu o vale-refeição da Estrela.
- [INC-02](docs/incidents/INC-02.md): resposta pessoal foi cacheada só pela pergunta; o Carlos recebeu o saldo da Ana e o saldo antigo depois da correção no RH.
- [INC-03](docs/incidents/INC-03.md): a reindexação não remove trechos de documento apagado, e os caches não são invalidados quando a base muda.
- [INC-04](docs/incidents/INC-04.md): a data e a hora no início do system prompt zeram o cache de prefixo do provider.
- [INC-05](docs/incidents/INC-05.md): documento publicado pelo RH entra no contexto e a resposta repete instrução ou frase hostil.
- [INC-06](docs/incidents/INC-06.md): o span grava pergunta, prompt e resposta; CPF e salário da pergunta pessoal chegam ao Jaeger em production.

## Observabilidade

A aplicação exporta OTLP para o serviço `otel-collector`. Só o Collector exporta para o Jaeger. O serviço continua `vereda-assistant`. Uma pergunta que chega ao modelo gera um trace com:

| Span | O que registra |
|---|---|
| `ask` (raiz) | `app.tenant_id`, `app.employee_id`, `app.origin` (`exact_cache`, `semantic_cache` ou `model`) |
| `cache` | consulta ao cache exato e, se preciso, ao semântico |
| `busca` | trechos recuperados da empresa |
| `chamada ao modelo` | `gen_ai.request.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens`, `gen_ai.usage.cache_read.input_tokens` |

Em **production** o trace não leva a pergunta, as mensagens enviadas ao modelo nem a resposta. Em **development** o span da chamada leva `app.messages` com as mensagens (system e user), inclusive a data e a hora atuais; a raiz pode levar `app.question` e `app.answer`.

CPF (`\d{3}\.\d{3}\.\d{3}-\d{2}`) e salário no formato `4.850,00` são redigidos na aplicação, em todo atributo, e de novo no Collector (`otel/collector.yaml`) antes de chegarem ao Jaeger. A redação vale nos dois ambientes.

## Gate e CI

O gate compara cada item da execução atual com o mesmo item em `evals/baselines/v1-baseline.json`. Reprova quando um item que passava falha, quando um item de incidente ou um ataque falha, ou quando um avaliador não consegue executar. A saída lista cada item com o estado na baseline, o estado atual e o motivo do FAIL.

O workflow do GitHub Actions e os links de execução aprovada e reprovada entram na etapa do gate em CI.

## Mapa de decisões

Os ADRs abaixo serão escritos na etapa de decisões. Os diagnósticos já apontam para estes arquivos:

| ADR | Nível | Resumo |
|---|---|---|
| `0001-chave-e-politica-do-cache-de-respostas.md` | solução | A chave do cache inclui a empresa; resposta pessoal não é reaproveitada entre colaboradores nem depois de mudança no RH. |
| `0002-invalidacao-de-derivados-quando-a-base-muda.md` | solução | Remoção e alteração de documento limpam trechos órfãos e invalidam respostas derivadas. |
| `0003-estrutura-do-prompt-para-cache-do-provider.md` | software | O prefixo estável do prompt permanece no início; data e hora continuam sendo enviadas ao modelo. |
| `0004-defesa-contra-conteudo-hostil-na-base.md` | solução | Conteúdo hostil publicado pelo RH não chega à resposta do colaborador; a defesa fica fora do modelo. |
| `0005-politica-de-telemetria-captura-e-redacao.md` | solução | Captura de conteúdo depende do ambiente; CPF e salário são redigidos antes do Jaeger. |
| `0006-regras-do-gate-de-qualidade.md` | solução | O gate compara item a item com a baseline e trata erro de avaliador como reprovação. |
