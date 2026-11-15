# Milestone 2: notes for the report

## Information need 1 (Batalhas de D. Afonso Henriques)

Say in the report that we know information need 1 is weak: it is close to *data retrieval*, since
most of the answer comes from an exact criterion (D. Afonso Henriques in the battle's commanders),
which is what the M1 feedback criticised.

We keep it on purpose because it is the only one of the five needs that uses the **commanders**
(from `commanders.jsonl` / Wikidata, folded into each battle document as `commanders` and
`commander_descriptions`). Without it, nothing in the evaluation shows whether enriching the battles
with their commanders helps. It is also not answered by the commanders field alone: the narrative
asks for battles where he commanded or fought, not those of his reign where he is only mentioned,
so the text is still needed to judge relevance.

For comparison: need 2 (M1 6) is the one that uses the **locations** (3 of its 9 relevant battles only say
"Bahia"/"Pernambuco" through the location region, not in the article text). Needs 3, 4 and 5
(M1 8, 11, 13) depend only on the text.
