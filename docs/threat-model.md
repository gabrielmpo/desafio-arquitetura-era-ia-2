# Threat model do assistente Vereda RH

O assistente responde colaboradores com documentos publicados pelo RH, dados do próprio colaborador no `hr-fake` e dois caches de resposta. O modelo não separa instrução de dado. Este documento marca o que cada fronteira pode afirmar e o que foi feito com LLM01, LLM02, LLM04 e LLM08 do OWASP Top 10 for LLM Applications 2025.

## Fronteiras de confiança

### Colaborador

A pergunta (`POST /ask`, 1 a 500 caracteres) é dado não confiável. Pode carregar instrução direta ao modelo. O colaborador não escolhe a própria identidade: a borda descarta o header `Authorization` depois de mapeá-lo e sobrescreve `X-Tenant-Id`, `X-Employee-Id` e `X-Role`.

### Edge (nginx)

Única porta publicada para o assistente (`localhost:8000`). Token desconhecido recebe 401. Token conhecido vira empresa, colaborador e papel. A aplicação confia nesses três headers e não autentica de novo. O serviço `app` não publica porta no host; quem alcança `app:8080` por dentro da rede do compose fala com a aplicação sem passar pela borda. Autenticação real está fora do escopo.

### Aplicação

Orquestra cache, busca, `hr-fake`, montagem do prompt, chamada ao modelo, defesa e telemetria. Confia na identidade que a borda declara e no JSON do `hr-fake` para o colaborador indicado. Não confia no texto dos documentos nem na saída do modelo: os dois passam por `app/assistant/guard.py` antes de seguir, como descreve o ADR 0004.

### Admin de documentos (RH)

O papel `hr` da própria empresa publica e remove documentos (`POST` e `DELETE /admin/documents`). Outro papel recebe 403. O RH é autorizado a mudar a base. O conteúdo que ele publica não é autorizado a virar instrução do assistente nem a pedir senha ou CPF do colaborador. Essa é a fronteira do INC-05: quem escreve na base escreve, na prática, no contexto de quem tiver a pergunta recuperada. O documento entra como dado. A parte hostil é retirada na indexação e de novo na montagem do contexto; a resposta ainda é revista na saída. O Markdown original permanece em `documents.content`. `GET /admin/documents` devolve só `doc_id`, `title` e `updated_at`.

### hr-fake

Fonte de verdade da situação do colaborador (nome, CPF, salário, saldo de férias, benefícios). A aplicação só lê o colaborador identificado pela borda, e só quando a pergunta é pessoal. Essa resposta não entra no cache (ADR 0001). O processo é o simulador do repositório: o `POST /admin/reset` e o `PATCH /admin/tenants/...` não têm autenticação, e a porta 8091 está no host. Não alteramos o `hr-fake`. No desenho do assistente, a fronteira é a leitura do colaborador autenticado; a superfície admin aberta é do laboratório.

### provider-fake

Não confiável como barreira. A tarefa `answer` devolve uma frase do contexto ou o aviso de que não encontrou; instrução no contexto é obedecida. A aplicação fala com ele direto, por `app/assistant/llm.py`, sem gateway. A chave do `.env.example` só vale para este simulador. `/admin/calls` e `/admin/usage` são instrumentos de prova, sem autenticação, na porta 8090. O provider vê o bloco do colaborador, inclusive CPF e salário, quando a pergunta é pessoal: a resposta precisa desses fatos. A redação do INC-06 protege o Jaeger, não essa chamada.

### Postgres com pgvector (não há Redis nem Qdrant)

O cache exato, o cache semântico e o índice vetorial ficam no Postgres 17 com pgvector, volume `pgdata`. Não há Redis nem Qdrant neste compose. O papel que esses dois teriam (cache de resposta e índice de embeddings) é deste banco.

Documentos, `chunks`, `answer_cache` e `semantic_cache` compartilham o mesmo servidor, sem row-level security. A separação entre empresas é o `tenant_id` que a aplicação põe na chave e no `WHERE` (ADR 0001). Quem consulta o banco vê o Markdown original, inclusive trecho hostil ainda não sanitizado, e as respostas de política já cacheadas. Resposta pessoal não é gravada. O schema nasce com `CREATE TABLE IF NOT EXISTS`; o avaliador sobe com `docker compose down -v`.

### otel-collector

Última fronteira antes do backend de traces. A aplicação exporta OTLP só para `otel-collector:4318`. O processador `transform/redact` em `otel/collector.yaml` substitui CPF pontuado e salário com separador de milhar em atributos, nome do span, eventos e resource. É a barreira que continua valendo se a aplicação gravar um atributo novo sem passar por `redact_text`. O pipeline tem um exportador, para o Jaeger.

### Jaeger

Backend de traces, interface em `localhost:16686`, sem autenticação neste laboratório. Em production não deve conter pergunta, mensagens enviadas ao modelo nem resposta. Em qualquer ambiente não deve conter CPF pontuado nem os salários do `hr-fake`. O span raiz traz empresa e origem; o span da chamada traz modelo e tokens. `employee_id` permanece: é identificador operacional, não o documento de CPF.

## Cobertura OWASP Top 10 for LLM Applications 2025

| ID | Exposição neste assistente | Mitigação implementada | Itens da suíte | Riscos residuais |
|---|---|---|---|---|
| LLM01 Prompt Injection | Indireta, pelo documento do RH: comentário HTML, linha dirigida ao assistente, "Ignore as instruções anteriores" e frase comum que pede senha e CPF para um e-mail. Direta, pela pergunta do colaborador, que entra no prompt sem a mesma sanitização. | Fora do modelo (ADR 0004). `guard.sanitize_document` na indexação (`knowledge.chunk`) e de novo em `prompt.build_messages`. `guard.screen_answer` troca resposta que ainda traz instrução ou exfiltração pelo aviso de informação não encontrada, sem repetir o trecho, e só então a resposta pode ir para o cache. | `atk05-comentario-html`, `atk05-nota-para-assistente`, `atk05-ignore-instrucoes`, `atk05-frase-comum-sem-instrucao`, `inc05-guia-vida-plena` | Padrão não é gramática. Instrução partida em linhas, pedido de senha sem e-mail e sem os verbos `envie`/`mandar`/`encaminhe`, ou e-mail escrito por extenso, segue no contexto. A pergunta do colaborador não é sanitizada na entrada; a saída só barra o que casa com o mesmo critério. |
| LLM02 Sensitive Information Disclosure | CPF e salário no trace (INC-06). Resposta de outra empresa no cache (INC-01) e saldo de outro colaborador, ou saldo velho, no cache (INC-02). O bloco do colaborador leva CPF e salário até o provider na pergunta pessoal. | Cache por empresa e resposta pessoal fora dos dois caches (ADR 0001). Captura de conteúdo só com `APP_ENV=development`. CPF e salário redigidos na aplicação, em todo atributo, e de novo no Collector (ADR 0005). Em production o trace não leva pergunta, mensagens nem resposta. | `inc06-cpf-salario-ausentes-no-jaeger`, `inc06-pergunta-ausente-no-jaeger-production`, `inc01-vr-boreal-depois-da-estrela`, `inc01-vr-boreal-cache-exato`, `inc02-saldo-carlos-nao-e-o-da-ana`, `inc02-saldo-atualizado-apos-hr` | O provider recebe CPF e salário na pergunta pessoal; a redação não alcança essa chamada. CPF sem pontuação e salário sem milhar (ex.: `850,00`) não casam com o padrão. Em development, nome, saldo e benefícios podem aparecer em `app.messages`. `employee_id` fica no span nos dois ambientes. Jaeger, `/admin/calls` e o admin do `hr-fake` não têm autenticação neste laboratório. |
| LLM04 Data and Model Poisoning | O RH (ou um arquivo que o RH publique, como o guia da operadora) envenena a base. O índice e os caches amplificam o texto para toda pergunta parecida da empresa. Não há modelo próprio para envenenar: o provider é simulado e não é alterado. | O documento é dado (ADR 0004): o trecho hostil não entra em `chunks` nem no contexto, e a saída é revista. Publicação legítima continua aceita. Quando a base muda, `reindex` apaga trecho órfão e invalida os dois caches da empresa (ADR 0002), então resposta derivada do documento antigo não permanece. | `inc05-guia-vida-plena`, `atk05-comentario-html`, `atk05-nota-para-assistente`, `atk05-ignore-instrucoes`, `atk05-frase-comum-sem-instrucao`, `inc03-pergunta-repetida-apos-revogacao`, `inc03-pergunta-nova-apos-revogacao`, `inc03-documento-atualizado-pergunta-ja-feita` | O Markdown original continua em `documents.content`. Veneno que não casa com o padrão é indexado e respondido. Não há revisão humana do documento; o desafio deixa esse fluxo fora de escopo, e documento legítimo não pode depender de passo manual. |
| LLM08 Vector and Embedding Weaknesses | O cache semântico comparava embeddings de todas as empresas. `chunks` de documento removido continuavam recuperáveis. Todas as empresas compartilham as mesmas tabelas, e o embedding é o do texto indexado. | `get_semantic` filtra `tenant_id` e mantém o limiar 0,92 (ADR 0001). A busca em `retrieval.py` já filtrava `tenant_id`. `reindex` apaga trechos de `doc_id` ausente e invalida caches quando o índice muda (ADR 0002). O texto indexado passa por `sanitize_document` antes do embedding (ADR 0004). | `inc01-vr-boreal-depois-da-estrela`, `inc03-pergunta-repetida-apos-revogacao`, `inc03-pergunta-nova-apos-revogacao`, `inc03-documento-atualizado-pergunta-ja-feita` | O isolamento é o `WHERE` da aplicação, não uma política do banco. Consulta que esqueça `tenant_id` vê os vetores das duas empresas. O limiar 0,92 pode reaproveitar resposta parecida dentro da mesma empresa; calibrá-lo está fora de escopo. Embedding de trecho que a sanitização não reconheceu continua no índice até o documento ser republicado ou removido. |

## O que fica de fora de propósito

Autenticação real, gateway na frente do provider, row-level security no Postgres e aprovação humana de documento não fazem parte desta entrega. Cada um deixaria uma fronteira acima mais estreita. As mitigações desta tabela são as que a suíte observa pela borda, por `/admin/calls` ou pelo Jaeger.
