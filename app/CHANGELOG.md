# Changelog do assistente

## 2026-12-21
- Traces passam pelo OpenTelemetry Collector. Em production não há pergunta, mensagens nem resposta; em development as mensagens enviadas ao modelo entram no trace. CPF e salário são redigidos na aplicação e de novo no Collector.
- O cache exato e o semântico passam a ser por empresa. Resposta sobre a situação do colaborador não é reaproveitada.
- A reindexação remove trechos de documento apagado e invalida os caches da empresa quando a base muda.
- A data e a hora atuais continuam em toda chamada ao modelo, depois do manual fixo, para o cache de prefixo do provider.
- Documento publicado entra no contexto como dado: canal oculto, instrução ao assistente e pedido de senha ou CPF para um e-mail não seguem para o modelo nem para a resposta.

## 2026-08-12
- O assistente passa a receber a data e a hora atuais no início das instruções do modelo. Pedido do produto: responder perguntas que dependem do dia, como prazos de solicitação de férias.

## 2026-07-20
- Cache semântico de respostas no pgvector: perguntas parecidas reaproveitam uma resposta já gerada (similaridade mínima de 0,92). Objetivo: reduzir custo e tempo de resposta.

## 2026-07-01
- Cache exato de respostas: a mesma pergunta não chama o modelo de novo.

## 2026-06-10
- O RH de cada empresa publica e revoga documentos pelo painel (`/admin/documents`), com reindexação automática.

## 2026-05-15
- Traces enviados ao Jaeger com a pergunta, o prompt e a resposta, para facilitar o atendimento do suporte.

## 2026-05-02
- Lançamento do assistente para as duas primeiras empresas clientes: Padaria Estrela e Metalúrgica Boreal.
