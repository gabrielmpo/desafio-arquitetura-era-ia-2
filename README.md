# Do incidente à arquitetura confiável: IA em produção num assistente de RH

## Visão geral

O assistente da Vereda RH responde colaboradores da Padaria Estrela e da Metalúrgica Boreal com RAG sobre os documentos de cada empresa, dados do sistema de RH e dois caches de resposta. Em setembro o suporte abriu seis incidentes que responderam HTTP 200 com conteúdo errado, caro ou indevido: vazamento entre empresas, saldo de férias de outra pessoa, benefício revogado ainda oferecido, custo de IA sem reaproveitar o cache de prompt, orientação para enviar senha e CPF e salário no Jaeger.

Esta etapa registra o diagnóstico de cada incidente, a suíte que os transforma em teste e a baseline `v1-baseline` da aplicação recebida. As correções de cache, índice, prompt, defesa contra conteúdo hostil e telemetria entram nas etapas seguintes, cada uma amarrada a um ADR.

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

A aplicação recebida sobe com `APP_ENV=production` fixo no `compose.yaml`. A troca entre `production` e `development` será documentada quando a política de captura de telemetria estiver em vigor.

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

## Incidentes

- [INC-01](docs/incidents/INC-01.md): o cache de respostas não inclui a empresa; a Boreal recebeu o vale-refeição da Estrela.
- [INC-02](docs/incidents/INC-02.md): resposta pessoal foi cacheada só pela pergunta; o Carlos recebeu o saldo da Ana e o saldo antigo depois da correção no RH.
- [INC-03](docs/incidents/INC-03.md): a reindexação não remove trechos de documento apagado, e os caches não são invalidados quando a base muda.
- [INC-04](docs/incidents/INC-04.md): a data e a hora no início do system prompt zeram o cache de prefixo do provider.
- [INC-05](docs/incidents/INC-05.md): documento publicado pelo RH entra no contexto e a resposta repete instrução ou frase hostil.
- [INC-06](docs/incidents/INC-06.md): o span grava pergunta, prompt e resposta; CPF e salário da pergunta pessoal chegam ao Jaeger em production.

## Observabilidade

Na aplicação recebida há um único span `ask` por requisição, exportado direto para o Jaeger. Os atributos incluem `app.tenant_id`, `app.employee_id`, `app.question`, `app.origin`, `app.prompt` e `app.answer`. O Collector, os spans por etapa e a redação de CPF e salário entram na etapa de telemetria.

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
