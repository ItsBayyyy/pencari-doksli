"""Inverted index dengan ranking TF-IDF (cosine) dan BM25."""
import math
from collections import Counter, defaultdict


class InvertedIndex:
    def __init__(self):
        self.postings = {}  # term -> {doc_id: tf}
        self.doc_len = {}
        self._norma = None

    @property
    def N(self):
        return len(self.doc_len)

    @property
    def avgdl(self):
        return sum(self.doc_len.values()) / self.N if self.N else 0

    def df(self, term):
        return len(self.postings.get(term, {}))

    def tambah(self, doc_id, tokens):
        if doc_id in self.doc_len:
            self.hapus(doc_id)
        for term, tf in Counter(tokens).items():
            self.postings.setdefault(term, {})[doc_id] = tf
        self.doc_len[doc_id] = len(tokens)
        self._norma = None

    def hapus(self, doc_id):
        for term in list(self.postings):
            self.postings[term].pop(doc_id, None)
            if not self.postings[term]:
                del self.postings[term]
        self.doc_len.pop(doc_id, None)
        self._norma = None

    def idf_tfidf(self, term):
        return math.log((self.N + 1) / (self.df(term) + 1)) + 1

    def norma(self):
        if self._norma is None:
            kuadrat = defaultdict(float)
            for term, posting in self.postings.items():
                idf = self.idf_tfidf(term)
                for doc_id, tf in posting.items():
                    kuadrat[doc_id] += ((1 + math.log(tf)) * idf) ** 2
            self._norma = {d: math.sqrt(v) for d, v in kuadrat.items()}
        return self._norma

    def skor_tfidf(self, q_tokens, bobot=None):
        """bobot: {term: pengali} untuk term hasil query expansion; term lain bernilai 1."""
        bobot = bobot or {}
        skor = defaultdict(float)
        q_kuadrat = 0.0
        for term, qf in Counter(q_tokens).items():
            if term not in self.postings:
                continue
            idf = self.idf_tfidf(term)
            wq = (1 + math.log(qf)) * idf * bobot.get(term, 1)
            q_kuadrat += wq ** 2
            for doc_id, tf in self.postings[term].items():
                skor[doc_id] += wq * (1 + math.log(tf)) * idf
        if not skor:
            return {}
        norma, q_norma = self.norma(), math.sqrt(q_kuadrat)
        return {d: s / (norma[d] * q_norma) for d, s in skor.items()}

    def skor_bm25(self, q_tokens, bobot=None, k1=1.5, b=0.75):
        bobot = bobot or {}
        skor = defaultdict(float)
        avgdl = self.avgdl
        for term in set(q_tokens):
            if term not in self.postings:
                continue
            df = self.df(term)
            idf = math.log(1 + (self.N - df + 0.5) / (df + 0.5)) * bobot.get(term, 1)
            for doc_id, tf in self.postings[term].items():
                dl = self.doc_len[doc_id]
                skor[doc_id] += idf * tf * (k1 + 1) / (tf + k1 * (1 - b + b * dl / avgdl))
        return dict(skor)
