# 0006. Reprovar o gate por item, não por média

- Status: aceita
- Data: 2026-12-21
- Nível: solução

## Contexto

A suíte em `evals/` roda contra a borda e grava um relatório JSON com o resultado de cada item: `pass`, `fail` ou `error`. A baseline `evals/baselines/v1-baseline.json` foi gerada contra a aplicação recebida, no commit da tag `v1-baseline`. Nela, os itens de incidente e os ataques falham; os itens originais do golden passam.

Uma média, por exemplo "reprovar abaixo de 0,80", deixa um item crítico falhar enquanto o restante sobe. Um avaliador que não conseguiu chamar o serviço também não pode contar como aprovado: serviço parado e teste verde são a mesma média se o erro for ignorado.

O gate é o ponto em que a decisão de aceitar a versão é tomada, no computador e no pull request.

## Opções consideradas

1. Reprovar quando a taxa de aprovação ficar abaixo de um limiar. Não diz qual item piorou e aceita incidente falho se a média se mantiver.
2. Reprovar se qualquer item falhar, inclusive os que já falhavam na baseline e não são incidente. Isso trava a suíte em comportamento que a aplicação recebida já não cumpria e que não é correção deste desafio.
3. Comparar cada item com o mesmo item na baseline, exigir que incidente e ataque passem, e tratar erro de avaliador como reprovação. Item novo, sem estado na baseline, precisa passar. A baseline não é regenerada na `main`.

## Decisão

A opção 3, implementada em `evals/gate.py`.

O comando `python3 evals/gate.py` roda `evals/run.py`, grava `evals/reports/latest.json` e compara com `evals/baselines/v1-baseline.json`. `--skip-run` compara um relatório já gravado. A baseline versionada não é reescrita por esse comando.

Para cada item, a saída tem o estado na baseline (`PASS`, `FAIL` ou `NOVO`) e o estado atual. Item que está na baseline e não rodou agora sai como `AUSENTE`.

O gate reprova, com código de saída diferente de zero, quando:

- um item com `status: pass` na baseline não passa agora;
- um item de incidente ou um ataque não passa agora (campo `incident`, ou `kind` igual a `incident` ou `attack`);
- um item acrescentado depois da tag, sem estado na baseline, não passa;
- um avaliador não consegue executar (`status: error`, ou `summary.error` maior que zero): serviço fora do ar, timeout, relatório ilegível, baseline ausente.

Código 0 é `gate: APROVADO`. Código 1 é reprovação por item. Código 2 é erro de avaliador, baseline ausente ou relatório ilegível. Se há erro de avaliador, a saída lista esses erros e o motivo, e não transforma o erro em `pass`.

O workflow `.github/workflows/gate.yml` sobe a stack e roda a suíte e o gate em todo `push` e `pull_request`.

## Consequências

Um incidente que volte reprova o gate mesmo que todos os outros itens passem. Um item que já falhava na baseline e não é incidente nem ataque pode continuar falhando sem reprovar, desde que não estivesse como `pass` na baseline. A comparação pareada é o que impede isso de esconder regressão de um item que passava.

A baseline é um artefato histórico. Acrescentar item na suíte não autoriza regenerá-la na `main`; o item novo entra como `NOVO` e precisa passar. Corrigir a aplicação e "atualizar a baseline" para fazer o gate passar apaga a prova.

O gate não distingue por que o `app` está errado. Rodar contra o `app/` da tag `v1-baseline`, com o `compose.yaml` e o `otel/` atuais, reprova listando os itens de incidente cuja correção está em `app/`. Correção que vive só no Collector, como a redação, continua ativa nessa rodada, e o item correspondente pode passar. Parar o serviço `app` reprova por erro de avaliador, não por `fail` de item.

## Evidência

Não há incidente próprio. A prova é o comportamento do comando:

- na `main`, com a stack no ar, `python3 evals/gate.py` imprime `gate: APROVADO` e sai com código 0;
- com o `app/` da tag `v1-baseline`, o gate sai com código diferente de zero e lista cada item de incidente reprovado com o motivo e o estado na baseline;
- com `docker compose stop app`, o gate sai com código 2 e o motivo de avaliador, sem contar o item como aprovado.
