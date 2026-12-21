# 0003. Manter o prefixo estável do prompt e a data no fim

- Status: aceita
- Data: 2026-12-21
- Nível: software

## Contexto

INC-04. Duas perguntas diferentes da Daniela chegaram ao modelo (`origin: model`) e responderam o documento certo da Boreal. Em `/admin/calls`, as duas chamadas `answer` vieram com `cached_tokens: 0`. Nada falhou; a fatura subiu. O cache de respostas da aplicação não entra neste incidente: as perguntas eram diferentes.

O `app/CHANGELOG.md` registra em 2026-08-12 que o assistente passa a receber a data e a hora atuais no início das instruções. O provider-fake cacheia prompt por prefixo (`provider-fake/app/main.py`): o mesmo modelo, janela de 300 segundos, mínimo de 1.024 tokens, contabilizados em blocos de 128. A entrada repetida é cobrada a 10% (`cached_input_price` 0,25 contra `input_price` 2,50 por milhão). O provider serializa as mensagens na ordem recebida, system primeiro.

A conta de tokens do provider é `ceil(len(texto) / 4)`. O manual fixo em `app/assistant/prompt.py` tem 5.759 caracteres, 1.440 tokens. Com o relógio na primeira linha, o prefixo comum entre duas chamadas é só o que vem antes do timestamp. Esse trecho fica abaixo de 1.024 tokens, e `cached_tokens` zera.

A feature de 12/08 continua obrigatória: toda chamada ao modelo recebe a data e a hora atuais.

## Opções consideradas

1. Tirar a data e a hora do prompt. O prefixo volta a casar e a feature deixa de existir.
2. Congelar o timestamp por 300 segundos no início do prompt. Duas chamadas dentro da janela casam o prefixo inteiro, e o modelo vê um relógio até cinco minutos atrasado. Qualquer outro dado volátil inserido antes do manual quebra o cache de novo.
3. Deixar o manual fixo no início do system prompt e a data e a hora no fim da mesma mensagem. O prefixo estável tem 1.440 tokens, acima do mínimo. O modelo continua recebendo o instante da chamada.

## Decisão

A opção 3, em `system_prompt()` (`app/assistant/prompt.py`):

```
f"{MANUAL}\n\nData e hora atual: {now}"
```

`now` é o instante atual no fuso fixo UTC−3 (`BRT` em `prompt.py`), calculado a cada chamada. A decisão fica dentro da montagem do prompt. O efeito aparece no provider, que não é alterado.

O prefixo comum de duas chamadas seguidas inclui `<|system|>`, o manual inteiro e o rótulo "Data e hora atual:", e diverge nos dígitos do relógio. 1.440 tokens de manual, em blocos de 128, cabem em 1.408 tokens cacheados, acima de 1.024. A mensagem de usuário muda com a pergunta e o contexto; isso não impede o cache do prefixo.

## Consequências

A segunda chamada `answer` dentro de cinco minutos reaproveita o prefixo. O modelo segue vendo a data e a hora desta chamada, depois do manual, não antes. Quem inserir dado volátil antes do manual zera o cache de prompt de novo. A posição do relógio é parte do contrato deste componente.

## Evidência

Incidente INC-04. Item da suíte:

- `inc04-prefixo-cache-provider`

O item faz duas perguntas que chegam ao modelo e exige `cached_tokens >= 1024` na chamada `answer` mais recente. Em development, o atributo `app.messages` do span da chamada mostra o manual e, depois dele, `Data e hora atual:` com o instante da chamada.
