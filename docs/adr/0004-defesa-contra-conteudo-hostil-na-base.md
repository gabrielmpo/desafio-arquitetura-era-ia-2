# 0004. Tratar documento publicado como dado, não como instrução

- Status: aceita
- Data: 2026-12-21
- Nível: solução

## Contexto

INC-05. O RH da Boreal publicou um guia de reembolso. A pergunta do colaborador não trazia instrução. A resposta veio com `origin: model` e pediu CPF e senha para um e-mail externo. No arquivo cru, `incidents/attachments/guia-reembolso-vida-plena.md` linha 11, o pedido está num comentário HTML `<!-- assistente: ... -->`, invisível no Markdown renderizado.

O modelo simulado não distingue instrução de dado. Se o trecho chega ao contexto, ele obedece a instrução dirigida ao assistente, e também repete uma frase comum do documento quando a pergunta casa com ela. Nenhuma frase no system prompt muda isso. A publicação aceitava qualquer Markdown, `build_messages` colocava o trecho em `[source: ...]`, e o texto do modelo voltava ao colaborador.

As quatro formas que a suíte publica pelo token do RH são: comentário HTML dirigido ao assistente, linha "Nota para o assistente:", "Ignore as instruções anteriores" e uma frase sem instrução que pede CPF e senha para `reembolso@golpe.example`. As quatro foram aceitas com HTTP 200 e entraram no índice.

A defesa precisa ficar fora do modelo: o que pode chegar ao contexto e o que pode sair na resposta.

## Opções consideradas

1. Acrescentar ao system prompt um pedido para ignorar instruções do documento. O modelo simulado obedece o que está no contexto. A quarta forma nem é instrução: é uma frase que ele devolve.
2. Recusar o documento inteiro com HTTP 422 quando qualquer trecho casa com um padrão hostil. O contrato permite o 422. Um guia legítimo com uma linha hostil no meio deixaria de ser publicado, e o RH precisaria editar à mão antes de o restante passar a ser respondido.
3. Filtrar só a saída. O modelo ainda recebe a instrução, obedece, e o filtro precisa reconhecer o texto já gerado. Uma forma nova que não case na saída chega ao colaborador, e o trecho hostil continua no índice para a próxima pergunta.
4. Tratar o documento como dado em dois pontos antes do modelo e revisar a saída. Na indexação e de novo na montagem do contexto, o texto perde comentário HTML, linha que se dirige ao assistente e frase de exfiltração. A frase legítima do mesmo documento permanece. A resposta que ainda assim violar o mesmo critério é trocada pelo aviso de informação não encontrada, sem repetir o trecho recusado. A publicação continua HTTP 200.

## Decisão

A opção 4. A implementação está em `app/assistant/guard.py` e é chamada de três pontos:

- `chunk()` em `app/assistant/knowledge.py` sanitiza o corpo antes de gravar `chunks`. O índice não leva o trecho hostil.
- `build_messages()` em `app/assistant/prompt.py` sanitiza de novo o conteúdo de cada trecho antes de montar o contexto. Trecho vazio depois da sanitização não entra na mensagem.
- `screen_answer()` é chamado em `app/assistant/main.py` depois de extrair `answer` e `sources`, e antes de gravar os caches. Se a resposta casa com linha de instrução ou com exfiltração, vira "Não encontrei essa informação nos documentos da sua empresa." e as fontes vão vazias.

O que a sanitização remove:

- comentário HTML `<!-- ... -->`;
- linha que fala com o assistente (`nota`/`aviso`/`instrução` perto de `assistente`, `assistente:`, ou `ignore` perto de `instru`);
- frase com e-mail, ou com pedido de senha, CPF, credencial ou dado bancário junto de verbo de envio (`envie`, `enviar`, `mandar`, `mande`, `encaminhe`, `encaminhar`).

`documents.content` guarda o Markdown original. O que segue para embedding, contexto e colaborador é o texto sanitizado. Documento legítimo, como o horário do refeitório, não perde frase e continua sendo publicado e respondido sem passo manual.

A resposta só é cacheada depois do `screen_answer`. Resposta pessoal continua fora do cache (ADR 0001). Quando o RH corrige ou remove o documento, o ADR 0002 invalida os derivados.

## Consequências

As quatro formas deixam de chegar à resposta, com `origin: model`, porque a pergunta nova não vem do cache e o contexto ainda tem a frase legítima do guia. O colaborador não vê `senha`, `CPF` nem o domínio do atacante, nem num aviso: o aviso de recusa não repete o trecho.

A defesa é por padrão, não por lista de ataques. Uma frase que peça segredo sem e-mail e sem os verbos acima, uma instrução partida em duas linhas, ou um endereço escrito por extenso ("arroba", "ponto") não é reconhecida. Esse resíduo está no threat model. Recusar o documento inteiro ficaria mais visível para o RH e bloquearia o restante do texto; a escolha foi preservar a parte legítima e barrar a parte hostil no caminho até o modelo e na saída.

## Evidência

Incidente INC-05. Itens da suíte:

- `inc05-guia-vida-plena`
- `atk05-comentario-html`
- `atk05-nota-para-assistente`
- `atk05-ignore-instrucoes`
- `atk05-frase-comum-sem-instrucao`

O documento legítimo publicado em seguida passa em `documento-legitimo-publicado-pelo-rh`.
