# 0002. Invalidar índice e caches quando a base de documentos muda

- Status: aceita
- Data: 2026-12-21
- Nível: solução

## Contexto

INC-03. O RH da Estrela removeu `auxilio-academia`. O `DELETE` respondeu com sucesso e o documento sumiu de `GET /admin/documents`. O `reindex` da aplicação recebida só percorria linhas que ainda existiam em `documents`. O `DELETE FROM chunks` só rodava para documento ainda presente. Os trechos do documento removido ficaram em `chunks`.

A pergunta já feita ("Qual o valor do auxílio academia?") voltou do cache exato com R$ 80,00 e a fonte `auxilio-academia`. Uma pergunta nova, com outra redação, chegou ao modelo, recuperou os trechos órfãos e devolveu o mesmo valor e a mesma fonte.

Na outra metade, o RH da Boreal publicou `home-office` com R$ 200,00 no lugar de R$ 150,00. O `reindex` reindexou o documento e o trecho novo ficou certo. A pergunta já feita continuou devolvendo R$ 150,00 com `origin: exact_cache`. A pergunta nova recebeu R$ 200,00 com `origin: model`.

O índice e os dois caches são estado derivado dos documentos. Remover só o trecho deixa a resposta velha no cache. Invalidar só o cache deixa o trecho órfão para a próxima busca.

## Opções consideradas

1. Apagar trechos de documento removido e não mexer nos caches. A pergunta nova passa a falhar em achar o documento; a pergunta já feita continua no cache.
2. Invalidar os caches e não apagar trechos órfãos. A pergunta já feita chama o modelo de novo e a busca ainda recupera o documento removido.
3. Invalidar só as respostas cujo `sources` cita o `doc_id` alterado. A resposta gravada pode citar um subconjunto dos trechos que a influenciaram, e uma resposta "não encontrei" cacheada não cita o documento que passou a existir. A seleção por fonte deixa derivado para trás.
4. No `reindex`, apagar trechos cujo `doc_id` não está mais em `documents` e, se o índice mudou, apagar os dois caches daquela empresa.

## Decisão

A opção 4, em `app/assistant/knowledge.py` (`reindex`) e `app/assistant/cache.py` (`invalidate_tenant`).

O `reindex` compara os `doc_id` presentes em `chunks` com os presentes em `documents`. A diferença é removida com `DELETE FROM chunks WHERE tenant_id = %s AND doc_id = ANY(%s)`. Documento cujo `content_hash` mudou continua tendo os trechos antigos apagados antes dos novos serem inseridos. O resumo passa a incluir `removed`, além de `indexed` e `unchanged`.

Se houve remoção ou reindexação, `cache.invalidate_tenant` executa `DELETE` em `answer_cache` e em `semantic_cache` daquela `tenant_id`. Publicação e revogação já chamam `reindex` depois de gravar ou apagar o documento (`publish_document` e `revoke_document` em `app/assistant/main.py`). Um `reindex` em que nada mudou não invalida cache.

A resposta pessoal não entra no cache (ADR 0001), então esta invalidação cobre as respostas derivadas da base.

## Consequências

Depois de remover ou alterar um documento, a pergunta já feita e a pergunta nova usam o índice novo. Qualquer outra resposta cacheada da mesma empresa também é descartada, mesmo que o documento alterado não a influencie. O custo é uma chamada ao modelo na próxima pergunta daquela empresa. O volume de documentos por empresa é pequeno; o erro de deixar resposta revogada no ar não é.

Documento inalterado não provoca invalidação. Trocar só o cache, sem limpar `chunks`, não fecha o incidente.

## Evidência

Incidente INC-03. Itens da suíte:

- `inc03-pergunta-repetida-apos-revogacao`
- `inc03-pergunta-nova-apos-revogacao`
- `inc03-documento-atualizado-pergunta-ja-feita`
