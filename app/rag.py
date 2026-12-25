"""Lightweight hybrid retrieval: BM25 + TF-IDF cosine, RRF fusion, rerank.

No model downloads and no third-party NLP dependency, so the system runs
fully offline.  Tokenisation handles English words and Chinese character
bigrams, which gives basic cross-lingual matching through shared keywords
(brand names, numbers, latin terms) plus per-language entries.
"""
from __future__ import annotations

import math
import re
from collections import Counter

from .knowledge import load_knowledge

_WORD_RE = re.compile(r"[a-z0-9]+")
_CJK_RE = re.compile(r"[\u4e00-\u9fff]+")


def tokenize(text: str) -> list[str]:
    text = (text or "").lower()
    tokens = _WORD_RE.findall(text)
    for chunk in _CJK_RE.findall(text):
        tokens.extend(list(chunk))  # unigrams
        tokens.extend(chunk[i:i + 2] for i in range(len(chunk) - 1))  # bigrams
    return tokens


class HybridRetriever:
    def __init__(self, entries: list[dict] | None = None):
        self.entries = entries if entries is not None else load_knowledge()
        self._docs: list[list[str]] = []
        for e in self.entries:
            text = f"{e['title']} {e['content']} {e.get('keywords', '')}"
            # title terms count double (simple field weighting)
            self._docs.append(tokenize(text) + tokenize(e["title"]))
        self._n = len(self._docs)
        self._avg_len = sum(len(d) for d in self._docs) / max(self._n, 1)
        df: Counter[str] = Counter()
        for doc in self._docs:
            df.update(set(doc))
        self._df = df
        self._idf = {
            t: math.log(1 + (self._n - c + 0.5) / (c + 0.5)) for t, c in df.items()
        }
        # TF-IDF vectors (L2 normalised)
        self._tfidf: list[dict[str, float]] = []
        for doc in self._docs:
            tf = Counter(doc)
            vec = {t: (1 + math.log(c)) * self._idf.get(t, 0.0) for t, c in tf.items()}
            norm = math.sqrt(sum(v * v for v in vec.values())) or 1.0
            self._tfidf.append({t: v / norm for t, v in vec.items()})

    # -- scorers ---------------------------------------------------------
    def _bm25_scores(self, q_tokens: list[str]) -> list[float]:
        k1, b = 1.5, 0.75
        scores = [0.0] * self._n
        for term in set(q_tokens):
            idf = self._idf.get(term)
            if idf is None:
                continue
            for i, doc in enumerate(self._docs):
                tf = doc.count(term)
                if not tf:
                    continue
                denom = tf + k1 * (1 - b + b * len(doc) / self._avg_len)
                scores[i] += idf * tf * (k1 + 1) / denom
        return scores

    def _tfidf_scores(self, q_tokens: list[str]) -> list[float]:
        tf = Counter(q_tokens)
        qvec = {t: (1 + math.log(c)) * self._idf.get(t, 0.0) for t, c in tf.items()}
        norm = math.sqrt(sum(v * v for v in qvec.values())) or 1.0
        qvec = {t: v / norm for t, v in qvec.items()}
        return [
            sum(qvec.get(t, 0.0) * w for t, w in vec.items())
            for vec in self._tfidf
        ]

    # -- search ----------------------------------------------------------
    def search(self, query: str, language: str | None = None,
               top_k: int = 5) -> list[dict]:
        q_tokens = tokenize(query)
        if not q_tokens:
            return []
        bm25 = self._bm25_scores(q_tokens)
        tfidf = self._tfidf_scores(q_tokens)

        def ranks(scores: list[float]) -> dict[int, int]:
            order = sorted(range(self._n), key=lambda i: -scores[i])
            return {idx: r + 1 for r, idx in enumerate(order) if scores[idx] > 0}

        bm25_rank, tfidf_rank = ranks(bm25), ranks(tfidf)
        fused: dict[int, float] = {}
        for idx in set(bm25_rank) | set(tfidf_rank):
            score = 0.0
            if idx in bm25_rank:
                score += 1.0 / (60 + bm25_rank[idx])
            if idx in tfidf_rank:
                score += 1.0 / (60 + tfidf_rank[idx])
            fused[idx] = score

        # lightweight reranker: language match + title overlap bonus
        q_set = set(q_tokens)
        results = []
        for idx, score in fused.items():
            entry = self.entries[idx]
            bonus = 0.0
            if language and entry["language"] == language:
                bonus += 0.002
            title_tokens = set(tokenize(entry["title"]))
            if title_tokens:
                bonus += 0.004 * len(q_set & title_tokens) / len(title_tokens)
            results.append((score + bonus, idx))
        results.sort(reverse=True)

        out = []
        for score, idx in results[:top_k]:
            e = self.entries[idx]
            out.append({
                "id": e["id"], "slug": e["slug"], "category": e["category"],
                "language": e["language"], "title": e["title"],
                "content": e["content"],
                "score": round(score, 6),
                "bm25": round(bm25[idx], 4),
                "tfidf_cosine": round(tfidf[idx], 4),
            })
        return out

    @staticmethod
    def confidence(results: list[dict]) -> float:
        """0..1 confidence from the top hit's TF-IDF cosine."""
        if not results:
            return 0.0
        return round(min(1.0, results[0]["tfidf_cosine"] * 2.2), 3)
