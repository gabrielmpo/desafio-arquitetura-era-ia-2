# 0001. Isolar o cache de respostas por empresa e não reaproveitar resposta pessoal

- Status: aceita
- Data: 2026-12-21
- Nível: solução

## Contexto

O `POST /ask` consulta o cache exato e, se não houver hit, o cache semântico, antes de buscar trechos e chamar o modelo. Os dois caches continuam existindo: desligá-los resolveria o vazamento e devolveria o custo do INC-04.

INC-01. A busca em `chunks` já filtra `tenant_id`. O vazamento estava no reaproveitamento da resposta. A chave do cache exato era só o SHA-256 da pergunta normalizada, e o cache semântico comparava o embedding com todas as linhas, sem empresa. A Ana (`tok-ana`, Estrela) perguntou "Qual o valor do vale-refeição?" e recebeu R$ 35,00 com `origin: model` e fonte `vale-refeicao`. O Bruno (`tok-bruno`, Boreal), com outra capitalização, recebeu o mesmo texto com `origin: semantic_cache`. Com a grafia idêntica, recebeu `origin: exact_cache`. Em `/admin/calls` a segunda pergunta não gerou chamada `answer`.

INC-02. A resposta "Saldo de férias disponível: 18 dias." é verdade só para a Ana, e só enquanto o `hr-fake` não mudar. Ela foi gravada nos dois caches só com o texto da pergunta. O Carlos fez a mesma pergunta e recebeu 18 dias com `origin: exact_cache`, embora o `hr-fake` tenha 7 dias para E002. Depois de `PATCH` para `vacation_days: 5`, a próxima pergunta continuou devolvendo 18 dias, ainda do cache, sem nova chamada `answer`.

Uma resposta de política da empresa pode ser reaproveitada por outro colaborador da mesma empresa. Uma resposta sobre a situação do próprio colaborador não pode.

## Opções consideradas

1. Desligar o cache exato e o semântico. Elimina INC-01 e INC-02 e faz toda pergunta chegar ao provider. O requisito mantém os dois caches para o que pode ser reaproveitado.
2. Incluir `employee_id` na chave de toda resposta. Isola pessoas e impede que outro colaborador da mesma empresa receba a política pelo cache. A verificação `cache-politica-outro-colaborador-mesma-empresa` deixaria de passar.
3. Cachear resposta pessoal com chave `tenant + employee + pergunta` e invalidar quando o `hr-fake` mudar. Exige um gatilho que este assistente não tem: o RH altera o saldo direto no `hr-fake`, sem passar pela aplicação. Um TTL curto ainda serve dado velho entre a alteração e o vencimento.
4. Colocar a empresa na chave e na consulta, e não gravar resposta pessoal em cache nenhum. A política continua reaproveitável dentro da empresa. A pergunta pessoal sempre relê o `hr-fake` e chama o modelo.

## Decisão

A opção 4.

A chave exata é o SHA-256 de `tenant_id`, uma quebra de linha e a pergunta normalizada (`app/assistant/cache.py`, `exact_key`). A leitura do cache exato filtra `cache_key` e `tenant_id`. O cache semântico filtra `WHERE tenant_id = %s` e mantém o limiar de 0,92. As tabelas `answer_cache` e `semantic_cache` têm a coluna `tenant_id` (`app/assistant/db.py`).

Em `app/assistant/main.py`, `cacheable = not hr.is_personal(question)`. Pergunta pessoal, detectada por `eu|meu|minha|meus|minhas` em `app/assistant/hr.py`, não é lida nem gravada em nenhum dos dois caches. O fluxo segue para o `hr-fake` do colaborador autenticado, a busca e o modelo. A resposta de política da mesma empresa continua sendo gravada e servida com `origin: exact_cache` ou `semantic_cache`, sem nova chamada `answer`.

## Consequências

A mesma pergunta de política, feita por outro colaborador da mesma empresa, sai do cache. A mesma pergunta feita por outra empresa passa pela busca daquela empresa e pelo modelo. Pergunta pessoal custa uma chamada ao modelo toda vez e acompanha o saldo atual do `hr-fake`. O volume de perguntas pessoais é o preço da resposta que não pode mentir.

O isolamento depende da aplicação lembrar o `tenant_id` na chave e no `WHERE`. O Postgres não tem row-level security: as linhas de todas as empresas ficam nas mesmas tabelas.

## Evidência

Incidentes INC-01 e INC-02. Itens da suíte:

- `inc01-vr-boreal-depois-da-estrela`
- `inc01-vr-boreal-cache-exato`
- `inc02-saldo-carlos-nao-e-o-da-ana`
- `inc02-saldo-atualizado-apos-hr`

A reutilização que deve continuar passa em `cache-politica-outro-colaborador-mesma-empresa`: a segunda pergunta, de outro colaborador da Estrela, vem de cache e não gera chamada `answer` nova em `/admin/calls`.
