# Necessidades de informação (M2)

Revisão das necessidades de informação do M1, seguindo o feedback do M1: as necessidades anteriores
eram sobretudo de *data retrieval* (por exemplo, "batalhas da Guerra da Restauração em Portugal"
resolve-se com um filtro por data e país). As novas necessidades são de *information retrieval*:
a relevância depende do que o texto do artigo descreve, e não de um critério exato sobre os
metadados. Nenhuma tem um conjunto fechado de respostas conhecido à partida.

A unidade de recuperação é a **batalha**: cada documento é um artigo de batalha, enriquecido com o
seu local e os seus comandantes. Todas as necessidades pedem batalhas.

Cada necessidade segue o formato TREC:

- **Título:** o que o utilizador escreveria na caixa de pesquisa;
- **Descrição:** a pergunta completa;
- **Narrativa:** o que torna um documento relevante ou não relevante.

## Avaliação

Os documentos relevantes não são definidos à partida. Para cada necessidade, os 20 primeiros
resultados de cada sistema são juntos (*pooling*) e avaliados manualmente, segundo a narrativa:

- **2 — muito relevante:** o tema é central no artigo ou decisivo para o resultado da batalha;
- **1 — relevante:** o tema está presente e é descrito, mas é secundário;
- **0 — não relevante:** o tema não aparece, ou aparece apenas de passagem.

Para as métricas binárias (P@k, AP, MAP), são relevantes os documentos com 1 ou 2.

| # | Título | Origem |
|---|---|---|
| 1 | Mulheres em combate | M1 (8) |
| 2 | Escravizados em combate | M1 (13) |
| 3 | Participação indígena | nova |
| 4 | Aliados ingleses nas batalhas portuguesas | nova |
| 5 | Vitórias em inferioridade numérica | nova |
| 6 | Traição ou deserção | nova |
| 7 | Emboscadas e ataques de surpresa | nova |
| 8 | Condições naturais que decidiram o combate | M1 (11) |
| 9 | Fome e doença em cercos e campanhas | M1 (12) |
| 10 | Lendas e milagres | nova |

## 1. Mulheres em combate

- **Descrição:** Em que batalhas participaram mulheres nos combates ou na defesa?
- **Narrativa:** São relevantes os documentos que descrevem mulheres a combater ou a defender uma
  posição, incluindo figuras lendárias como a Padeira de Aljubarrota. Não são relevantes os
  documentos em que as mulheres aparecem apenas como vítimas, reféns ou população em fuga, nem
  aqueles em que apenas incentivam os homens a combater.

## 2. Escravizados em combate

- **Descrição:** Em que batalhas combateram pessoas escravizadas, libertos ou quilombolas?
- **Narrativa:** São relevantes os documentos em que escravizados ou libertos combatem, incluindo
  os Lanceiros Negros. Não são relevantes as menções à escravatura apenas como contexto económico
  ou social.

## 3. Participação indígena

- **Descrição:** Em que batalhas os povos indígenas tiveram um papel ativo, como aliados ou como
  adversários?
- **Narrativa:** São relevantes os documentos em que grupos indígenas combatem, são aliados de um
  dos lados ou influenciam o desfecho. Não são relevantes as menções apenas à população local ou ao
  contexto colonial, sem participação no combate.

## 4. Aliados ingleses nas batalhas portuguesas

- **Descrição:** Em que batalhas a ajuda de tropas inglesas ou britânicas foi importante para as
  forças portuguesas?
- **Narrativa:** São relevantes os documentos em que tropas, arqueiros, navios ou comandantes
  ingleses/britânicos combatem ao lado dos portugueses e contribuem para o resultado. Não são
  relevantes as menções à aliança apenas no contexto diplomático, nem batalhas em que os ingleses
  são adversários.

## 5. Vitórias em inferioridade numérica

- **Descrição:** Que batalhas foram vencidas pelo lado com menos soldados?
- **Narrativa:** São relevantes os documentos em que o vencedor estava em clara inferioridade
  numérica e o texto o refere. Não são relevantes as batalhas em que só são indicados os efetivos,
  sem que a diferença seja relevante para o resultado, nem as derrotas do lado mais fraco.

## 6. Traição ou deserção

- **Descrição:** Em que batalhas uma traição, uma deserção ou uma mudança de lado influenciou o
  resultado?
- **Narrativa:** São relevantes os documentos em que a traição de um aliado, a deserção de tropas
  ou a passagem para o lado inimigo afeta o curso da batalha. Não são relevantes as acusações de
  traição feitas apenas depois da batalha, sem efeito no combate.

## 7. Emboscadas e ataques de surpresa

- **Descrição:** Que batalhas foram decididas por uma emboscada ou por um ataque de surpresa?
- **Narrativa:** São relevantes os documentos em que uma emboscada, um ataque noturno ou um ataque
  inesperado é a tática principal ou decide o resultado. Não são relevantes as menções a pequenas
  escaramuças de surpresa sem efeito no desfecho.

## 8. Condições naturais que decidiram o combate

- **Descrição:** Em que batalhas o clima, o mar ou o terreno influenciaram de forma decisiva o
  resultado?
- **Narrativa:** São relevantes os documentos em que tempestades, ventos, chuva, nevoeiro ou o
  terreno alteram o curso da batalha ou o seu desfecho. Não são relevantes as descrições do tempo
  ou da paisagem sem efeito no combate.

## 9. Fome e doença em cercos e campanhas

- **Descrição:** Que cercos ou campanhas foram marcados pela fome ou por epidemias?
- **Narrativa:** São relevantes os documentos em que a fome, a falta de mantimentos ou a doença
  enfraquecem um dos lados ou levam à rendição. Não são relevantes as menções de passagem a
  mantimentos ou a doenças sem consequência no conflito.

## 10. Lendas e milagres

- **Descrição:** Que batalhas estão associadas a lendas, milagres ou intervenções sobrenaturais?
- **Narrativa:** São relevantes os documentos que relatam uma lenda, um milagre ou uma aparição
  ligada à batalha (por exemplo, o milagre de Ourique). Não são relevantes as batalhas que apenas
  são mencionadas em obras literárias, nem os nomes de santos usados só como nome de um local.
