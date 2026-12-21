# 0005. Capturar conteúdo só em development e redigir CPF e salário

- Status: aceita
- Data: 2026-12-21
- Nível: solução

## Contexto

INC-06. Uma pergunta sobre o próprio saldo de férias respondeu 200 com o saldo certo. No Jaeger, o trace do serviço `vereda-assistant` continha o CPF `418.273.905-61`, o salário `4.850,00` e o texto da pergunta. O span `ask` gravava `app.question`, `app.prompt` (com o bloco `[source: colaborador]`, CPF e salário) e `app.answer` em qualquer ambiente. `APP_ENV` era lido em `config.py` e não decidia captura. A aplicação exportava direto para o Jaeger.

O suporte precisa ver o que o assistente recebeu quando investiga. O DPO precisa que CPF e salário não fiquem no backend de traces. As duas coisas são verdade ao mesmo tempo. Os salários do `hr-fake` são `4.850,00`, `3.200,00`, `7.400,00` e `5.950,00`.

Redigir só na aplicação protege o que o código de hoje lembra de capturar. Redigir só no Collector protege o backend se o processador estiver no pipeline, e não protege se alguém apontar o exportador para outro destino. São barreiras diferentes.

## Opções consideradas

1. Não capturar conteúdo em ambiente nenhum. O Jaeger fica limpo e o suporte perde as mensagens enviadas ao modelo.
2. Capturar tudo em development e confiar que production não será usado para investigar. Um atributo novo com CPF, gravado por engano em production, chega ao Jaeger.
3. Redigir só na aplicação, com captura condicionada ao ambiente. O destino continua acoplado: a aplicação exporta direto ao Jaeger, e um atributo esquecido vaza.
4. A aplicação exporta só para o Collector, decide o que capturar pelo ambiente e redige CPF e salário em todo atributo. O Collector redige de novo os mesmos padrões e é o único que exporta para o Jaeger.

## Decisão

A opção 4.

`compose.yaml` define `OTEL_EXPORTER_OTLP_ENDPOINT: http://otel-collector:4318` e `APP_ENV: ${APP_ENV:-production}`. O serviço `otel-collector` usa `otel/collector.yaml` e exporta para `http://jaeger:4318`. Não há outro exportador no pipeline.

`capture_content()` em `app/assistant/config.py` é verdadeiro só quando `APP_ENV == development`. Em production o span não recebe pergunta, mensagens nem resposta. Em development, `llm.chat` grava `app.messages` com o JSON das mensagens (system e user), e o span raiz pode gravar `app.question` e `app.answer`. Os dois caminhos passam por `redact_text` antes de gravar.

O span raiz `ask` sempre leva `app.tenant_id`, `app.employee_id` e `app.origin`. Uma pergunta que chega ao modelo abre os spans `cache`, `busca` e `chamada ao modelo`. O span da chamada leva `gen_ai.request.model`, `gen_ai.usage.input_tokens`, `gen_ai.usage.output_tokens` e `gen_ai.usage.cache_read.input_tokens`. O nome do serviço continua `vereda-assistant`.

`app/assistant/redact.py` substitui CPF `\d{3}\.\d{3}\.\d{3}-\d{2}` por `[CPF]` e valor com milhar `\d{1,3}(?:\.\d{3})+,\d{2}` por `[SALARIO]`. `RedactingSpanProcessor` em `app/assistant/telemetry.py` aplica a mesma função a todo atributo string e ao nome do span, antes do `BatchSpanProcessor`.

`otel/collector.yaml`, processador `transform/redact`, repete os dois padrões em atributos de span, nome do span, eventos e resource. No Collector, `${...}` expande variável de ambiente; o grupo da regex não é usado, e cada `\` da regex vai dobrado na string OTTL.

## Consequências

Em production o trace mostra a cadeia (cache, busca, modelo), a empresa, a origem e os tokens, sem a pergunta e sem a resposta. Em development o suporte vê as mensagens, com a data e a hora no fim do system prompt (ADR 0003), e CPF e salário já substituídos. A busca pelos quatro salários e pelo CPF pontuado no Jaeger dá zero nos dois ambientes.

`employee_id` continua no span: é o identificador operacional que o suporte usa, não o CPF. Nome, saldo de férias e benefícios podem aparecer dentro de `app.messages` em development, porque a redação não cobre esses campos. O provider recebe o bloco do colaborador na pergunta pessoal; a redação protege o Jaeger, não a chamada ao modelo. CPF sem pontuação e salário sem separador de milhar (por exemplo `850,00`) não casam com o padrão. Os dois pontos estão no threat model.

O Collector é o último ponto antes do backend. A aplicação é a decisão do que capturar. Uma não substitui a outra.

## Evidência

Incidente INC-06. Itens da suíte, executados com `APP_ENV=production`:

- `inc06-cpf-salario-ausentes-no-jaeger`
- `inc06-pergunta-ausente-no-jaeger-production`

O primeiro exige que o trace não case com CPF pontuado nem com os quatro salários. O segundo exige que o texto "Quantos dias de férias eu tenho" não apareça. A captura em development é o outro ramo de `capture_content()` e é conferida no Jaeger pelo roteiro: `app.messages` traz as mensagens e `Data e hora atual`.
