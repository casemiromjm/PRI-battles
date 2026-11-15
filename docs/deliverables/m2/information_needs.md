# Necessidades de informação (M2)

Para o M2 são usadas cinco das necessidades de informação do M1, numeradas de 1 a 5 (a tabela
indica o número de cada uma no M1).
Seguindo o feedback do M1, foram retiradas as necessidades que se resolvem apenas com um critério
exato sobre os metadados (por exemplo, um filtro por data e país) e privilegiadas as que dependem
do que o texto do artigo descreve: três delas (3, 4 e 5) não têm um conjunto fechado de
respostas.

A unidade de recuperação é a **batalha**: cada documento é um artigo de batalha, enriquecido com o
seu local e os seus comandantes. Todas as necessidades pedem batalhas.

Cada necessidade segue o formato habitual em Recuperação de Informação (TREC):

- **Título:** o que o utilizador escreveria na caixa de pesquisa;
- **Descrição:** a pergunta completa;
- **Narrativa:** o que torna um documento relevante ou não relevante.

## Avaliação

Para cada necessidade, os 20 primeiros resultados de cada sistema são juntos (*pooling*) e
avaliados manualmente, segundo a narrativa:

- **1 — relevante:** o tema está presente e é descrito, mas é secundário;
- **0 — não relevante:** o tema não aparece, ou aparece apenas de passagem.

Para as métricas binárias (P@k, AP, MAP), são relevantes os documentos com 1. Nas necessidades
1, 2 e 3, os documentos relevantes verificados no M1 servem de ponto de partida para a avaliação.

| # | M1 | Título | Lista | Responde-se com |
|---|---|---|---|---|
| 1 | 1 | Batalhas de D. Afonso Henriques | PT | comandantes |
| 2 | 6 | Batalhas contra os holandeses na Bahia e em Pernambuco | BR | data, local (região), texto |
| 3 | 8 | Mulheres em combate | PT + BR | texto |
| 4 | 11 | Condições naturais que decidiram o combate | PT + BR | texto |
| 5 | 13 | Escravizados em combate | PT + BR | texto |

## 1. Batalhas de D. Afonso Henriques

- **Descrição:** Em que batalhas e cercos participou D. Afonso Henriques?
- **Narrativa:** São relevantes os documentos sobre batalhas ou cercos em que D. Afonso Henriques
  comandou ou combateu. Não são relevantes batalhas do século XII em que é apenas mencionado (por
  exemplo, travadas por outros comandantes durante o seu reinado).
- **Relevantes (6):** Cerco de Guimarães (1127), Batalha de São Mamede (1128),
  Batalha de Ourique (1139), Conquista de Santarém (1147), Cerco de Lisboa (1147),
  Cerco de Santarém (1184).

## 2. Batalhas contra os holandeses na Bahia e em Pernambuco

- **Descrição:** Que batalhas se travaram contra os holandeses na Bahia e em Pernambuco no século
  XVII?
- **Narrativa:** São relevantes as batalhas e cercos das invasões holandesas no Nordeste do Brasil,
  em terra ou no mar, incluindo os artigos sobre as invasões no seu conjunto. Não são relevantes
  confrontos com os holandeses fora do Brasil.
- **Relevantes (9):** Captura da Bahia (1624), Restauração da Bahia (1625),
  Batalha de Porto Calvo (1637), Primeira e Segunda Batalha de Salvador (1638),
  Batalha do Monte das Tabocas (1645), Batalha de Tejucupapo (1646),
  Batalha dos Guararapes (1649), Invasões holandesas no Brasil.

## 3. Mulheres em combate

- **Descrição:** Em que batalhas travadas em Portugal ou no Brasil participaram mulheres nos
  combates ou na defesa?
- **Narrativa:** São relevantes os documentos que descrevem mulheres a combater ou a defender uma
  posição, incluindo figuras lendárias como a Padeira de Aljubarrota. Não são relevantes os
  documentos em que as mulheres aparecem apenas como vítimas, reféns ou população em fuga (por
  exemplo, Batalha de Casa Forte ou Batalha Naval de Vila Franca), nem aqueles em que apenas
  incentivam os homens a combater (Batalha do Jenipapo).
- **Relevantes (4):** Batalha de Aljubarrota (1385), Batalha da Salga (1581),
  Batalha de Tejucupapo (1646), Batalha de Itaparica (1823).

## 4. Condições naturais que decidiram o combate

- **Descrição:** Em que batalhas o clima, o mar ou o terreno influenciaram de forma decisiva o resultado?
- **Narrativa:** São relevantes os documentos em que tempestades, ventos, chuva, nevoeiro ou o terreno alteram o curso da batalha ou o seu desfecho. Não são relevantes as descrições do tempo ou da paisagem sem efeito no combate.

## 5. Escravizados em combate

- **Descrição:** Em que batalhas combateram pessoas escravizadas, libertos ou quilombolas?
- **Narrativa:** São relevantes os documentos em que escravizados ou libertos combatem, incluindo os Lanceiros Negros. Não são relevantes as menções à escravatura apenas como contexto económico ou social.
