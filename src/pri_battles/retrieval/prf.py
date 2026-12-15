"""Pseudo-relevance feedback with RM3 (pipelines slide 6: "3. Pseudo-relevance feedback").

    query -> BM25 first pass -> top-k assumed relevant -> expanded query (query + top terms, RM3)
          -> BM25 second pass -> ranked list

Both passes are the M2 setup B (a Solr ParamSet), so the only difference to the baseline is the
query. Unlike re-ranking, the second pass can bring in battles that the first pass did not find.

RM3 (relevance model + interpolation with the original query):
  P(Q|d)  = score(d) / sum of the scores of the k feedback documents   (how much d counts)
  P(w|d)  = tf(w, d) / |d|                                              (terms after Solr analysis)
  P(w|R)  = sum over the k documents of P(Q|d) * P(w|d)                 (relevance model)
  keep the n terms with the highest P(w|R) and renormalise them to sum 1
  (option idf=True: rank and weight the terms by P(w|R) * idf(w) instead, see below)
  P'(w|q) = lambda * P(w|q) + (1 - lambda) * P(w|R),  with P(w|q) = 1/|q| for each query term

In Solr the original query keeps setup B's own scoring (weight 1 for each of its |q| terms, plus
B's phrase boosts), so the whole model is multiplied by |q|/lambda: each expansion term gets the
boost (1 - lambda)/lambda * |q| * P(w|R). With lambda = 0.5 the added terms weigh, together, as
much as the original query. A term of the original query that is also among the top terms gets
both weights, as in RM3.

Terms are extracted with Solr's own index analysis of text_pt_folded (stopwords, light stemming,
accent folding), so they are counted in the same form as in the index. The expanded query uses,
for each term, the word form most often seen in the feedback documents, which Solr analyses again
at query time (to the same term).

Every document of this collection is a battle article, so words such as "batalha", "tropas" or
"portugueses" are frequent in any feedback document and plain RM3 tends to pick them. The idf
option multiplies P(w|R) by the BM25 idf of the term in the `text` field,
log(1 + (N - df + 0.5) / (df + 0.5)), with df from Solr's terms component, so that terms that are
frequent in the feedback documents but rare in the collection are preferred.
"""

import math

import json
import re
from collections import Counter, defaultdict
from dataclasses import asdict, dataclass
from pathlib import Path
from typing import Any

from pri_battles.config import DEFAULT_DEPTH, EVAL_DIR
from pri_battles.retrieval.base import QueryResponse, Retriever, SearchResult
from pri_battles.solr_client import SolrClient

ANALYSIS_FIELD_TYPE = "text_pt_folded"
IDF_FIELD = "text"
FEEDBACK_FIELDS = ("name", "text")
PRF_TERMS_DIR = EVAL_DIR / "analysis" / "prf_terms"

# terms used for expansion: letters only (no years or numbers), at least 3 characters
WORD = re.compile(r"^[^\W\d_]{3,}$")


@dataclass(frozen=True)
class ExpansionTerm:
    term: str      # analysed form, as in the index (e.g. "libert")
    word: str      # word added to the query (e.g. "libertos")
    p_rel: float   # P(w|R) after renormalising the n kept terms
    boost: float   # boost of the word in the second-pass query
    in_query: bool


class PRFRetriever(Retriever):
    def __init__(
        self,
        param_set: str = "setup_b",
        name: str = "prf",
        fb_docs: int = 10,
        fb_terms: int = 10,
        orig_weight: float = 0.5,
        idf: bool = False,
        client: SolrClient | None = None,
        terms_dir: Path | None = PRF_TERMS_DIR,
    ):
        if not 0 < orig_weight <= 1:
            raise ValueError("orig_weight (lambda) must be in (0, 1]")
        self.name = name
        self.param_set = param_set
        self.fb_docs = fb_docs
        self.fb_terms = fb_terms
        self.orig_weight = orig_weight
        self.idf = idf
        self.client = client or SolrClient()
        # the expansion terms of each query are saved here, for the analysis of the results
        self.terms_dir = terms_dir
        self.expansions: dict[str, list[ExpansionTerm]] = {}

    # ---------- search ----------

    def search(self, query: str, top_k: int = DEFAULT_DEPTH, filters: list[str] | None = None) -> QueryResponse:
        first = self._select(
            {"q": query, "rows": self.fb_docs, "fl": "id,score," + ",".join(FEEDBACK_FIELDS)}, filters
        )
        feedback = [d for d in first["docs"] if d.get("score", 0) > 0]

        expansion = self.expand(query, feedback) if feedback else []
        self._save_terms(query, expansion)

        if expansion:
            expanded = " ".join(f"{t.word}^{t.boost:.4f}" for t in expansion)
            params = {
                # the original query, scored exactly as setup B, OR the expansion terms
                "defType": "lucene",
                "q": "{!bool should=$orig should=$exp}",
                "orig": "{!edismax v=$uq}",
                # same fields and field boosts as B (inherited qf), any term may match, and no
                # phrase boosts: the added words are a bag of terms, not a phrase
                "exp": "{!edismax mm=1 pf='' pf2='' v=$eq}",
                "uq": query,
                "eq": expanded,
            }
        else:
            params = {"q": query}

        resp = self._select({**params, "rows": top_k, "fl": "id,name,score,wikipedia_url"}, filters)
        results = [
            SearchResult(rank=i, doc_id=d["id"], name=d["name"], score=float(d["score"]), url=d.get("wikipedia_url", ""))
            for i, d in enumerate(resp["docs"], start=1)
        ]
        return QueryResponse(results=results, num_found=int(resp["numFound"]))

    def _select(self, params: dict[str, Any], filters: list[str] | None) -> dict[str, Any]:
        params = {"useParams": self.param_set, **params}
        if filters:
            params["fq"] = filters
        return self.client.select(params)

    # ---------- RM3 ----------

    def expand(self, query: str, feedback: list[dict[str, Any]]) -> list[ExpansionTerm]:
        """Top expansion terms (RM3) from the first-pass feedback documents (with their scores)."""
        query_terms = {term for term, _ in self._analyse(query)}
        if not query_terms:
            return []

        total_score = sum(d["score"] for d in feedback)
        p_rel: dict[str, float] = defaultdict(float)
        words: dict[str, Counter[str]] = defaultdict(Counter)

        for doc in feedback:
            tokens = self._analyse(_doc_text(doc))
            if not tokens:
                continue
            tf = Counter(term for term, _ in tokens)
            p_q_d = doc["score"] / total_score
            for term, count in tf.items():
                p_rel[term] += p_q_d * count / len(tokens)
            for term, word in tokens:
                words[term][word] += 1

        candidates = [(term, p) for term, p in p_rel.items() if WORD.match(term)]
        if self.idf:
            idf = self._idf([term for term, _ in candidates])
            candidates = [(term, p * idf[term]) for term, p in candidates]
        top = sorted(candidates, key=lambda x: (-x[1], x[0]))[: self.fb_terms]
        mass = sum(p for _, p in top)
        if mass == 0:
            return []

        scale = (1 - self.orig_weight) / self.orig_weight * len(query_terms)
        expansion = []
        for term, p in top:
            p_norm = p / mass
            word = _most_common_word(words[term])
            if word and p_norm * scale > 0:
                expansion.append(ExpansionTerm(term, word, p_norm, p_norm * scale, term in query_terms))
        return expansion

    def _idf(self, terms: list[str]) -> dict[str, float]:
        """BM25 idf of each (analysed) term in the text field. Terms not in it get the idf of df = 1."""
        n_docs, df = self.client.doc_freqs(IDF_FIELD, terms)
        return {
            t: math.log(1 + (n_docs - max(df.get(t, 0), 1) + 0.5) / (max(df.get(t, 0), 1) + 0.5))
            for t in terms
        }

    def _analyse(self, text: str) -> list[tuple[str, str]]:
        """(index term, original word) for each token, with Solr's index analysis of text_pt_folded."""
        if not text.strip():
            return []
        data = self.client.analyse_field_type(ANALYSIS_FIELD_TYPE, text)
        stages = data["analysis"]["field_types"][ANALYSIS_FIELD_TYPE]["index"]
        tokens = stages[-1]  # output of the last filter
        return [(t["text"], text[t["start"]:t["end"]].lower()) for t in tokens]

    def _save_terms(self, query: str, expansion: list[ExpansionTerm]) -> None:
        self.expansions[query] = expansion
        if self.terms_dir is None:
            return
        self.terms_dir.mkdir(parents=True, exist_ok=True)
        out = {
            "run": self.name,
            "param_set": self.param_set,
            "fb_docs": self.fb_docs,
            "fb_terms": self.fb_terms,
            "orig_weight": self.orig_weight,
            "idf": self.idf,
            "queries": {q: [asdict(t) for t in terms] for q, terms in self.expansions.items()},
        }
        path = self.terms_dir / f"{self.name}.json"
        path.write_text(json.dumps(out, ensure_ascii=False, indent=1), encoding="utf-8")


def _doc_text(doc: dict[str, Any]) -> str:
    parts = []
    for field in FEEDBACK_FIELDS:
        value = doc.get(field, "")
        parts.extend(value if isinstance(value, list) else [value])
    return "\n".join(p for p in parts if p)


def _most_common_word(counts: Counter[str]) -> str:
    """Most frequent original form of a term that is a plain word (safe to put in a query)."""
    for word, _ in counts.most_common():
        if WORD.match(word):
            return word
    return ""
