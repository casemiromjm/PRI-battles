# Archive: first version of the M2 information needs (v1)

The first M2 version had 10 information needs (numbered 1–10). On 2026-11-15 the group reduced the
list to five needs from M1 (M1 1, 6, 8, 11, 13, now numbered 1–5 — see `docs/deliverables/m2/information_needs.md`).
Nothing judged was deleted: the needs that stayed were renumbered in `evaluation/judgments.tsv`,
the others are kept here.

| v1 need | Title | Now |
|---|---|---|
| 1 | Mulheres em combate | need 3 (`judgments.tsv`) |
| 2 | Escravizados em combate | need 5 (`judgments.tsv`) |
| 3 | Participação indígena | archived (not judged) |
| 4 | Aliados ingleses nas batalhas portuguesas | archived (not judged) |
| 5 | Vitórias em inferioridade numérica | archived (not judged) |
| 6 | Traição ou deserção | archived (not judged) |
| 7 | Emboscadas e ataques de surpresa | archived (not judged) |
| 8 | Condições naturais que decidiram o combate | need 4 (`judgments.tsv`) |
| 9 | Fome e doença em cercos e campanhas | archived, **fully judged** (33/33) |
| 10 | Lendas e milagres | archived, **fully judged** (21/21) |

## Files

- `v1_judgments_dropped_needs.tsv` — the pool and judgments of the archived needs, with the v1 need
  number, title and query on each row (same columns as `judgments.tsv` otherwise). The broken row
  of need 10 (Batalha das Linhas de Elvas, 7 columns) was repaired here.
- `v1_queries.json` — the 10 v1 queries.
- `v1_runs/` — the top 20 of both setups for the 10 v1 queries (the runs the judgments were made on).

## What the judged needs tell us (to improve setup B)

Needs 9 and 10 are fully judged, so they are a fair A vs B comparison (computed from `v1_runs/`):

| v1 need | Setup | Matches | P@10 | AP | nDCG@10 |
|---|---|---|---|---|---|
| 9. Fome e doença | A | 238 | 0.50 | 0.27 | 0.50 |
| | B | 21 | 0.50 | **0.52** | 0.54 |
| 10. Lendas e milagres | A | 230 | 0.40 | **0.66** | 0.65 |
| | B | 7 | 0.40 | 0.47 | 0.65 |

- **Where B helps (need 9):** B found 8 relevant battles that A's top 20 missed (e.g. Conquista de
  Ceuta, Alcácer-Quibir, Tuiuti, Passagem de Humaitá) and almost doubled AP. Likely from the Portuguese
  analysis and the synonyms (`fome/inanição`, `peste/epidemia`).
- **Where B hurts (need 10):** B returned only **7 documents** for "lenda ou milagre na batalha", so
  3 relevant battles that A found (Batalha de São Mamede, Campanha viquingue no norte de Portugal,
  Batalha de Alcácer-Quibir) can never be retrieved by B, and AP drops. The cause is very likely the
  minimum match (`mm = 2<-1 5<60%` in `solr/setups.json`): the query asks for "lenda **ou**
  milagre", but mm requires most of the words, so documents with only one of them are dropped.
  The same pattern appeared in v1 need 2 (now 5): Batalha de Porongos (Lanceiros Negros) was 2nd in
  A and missing from B's top results.

Things to try (check with `debugQuery=true` in Solr first):

1. Relax `mm` in setup B (e.g. `1` or `2<70%`), or remove it, and see if recall comes back without
   losing B's precision on need 9.
2. Check whether stopwords ("ou", "na", "e") are being counted by `mm`.
3. v1 need 4 (Aliados ingleses, not judged) showed B ranking battles in India (Goa, Diu) first: the
   common word "portugueses" may dominate. Boosting rarer terms or a phrase boost on the important
   words could help.

Any change to setup B must be re-evaluated on the current needs, and reported as such (tuning on
the same needs used for evaluation should be stated in the report).
