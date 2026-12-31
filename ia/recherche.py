"""Les méthodes de recherche : embeddings, BM25, hybride (RRF) et reranking (séance 6)."""
import math
import re
import unicodedata
from collections import Counter

import numpy as np

from ia.rag import K, Extrait, Index, embed

MODES = ("embeddings", "bm25", "hybride", "reranking")
N_CANDIDATS = 20


def mots(texte: str) -> list[str]:
    """« Le code HS-50 ? » -> ['le', 'code', 'hs', '50', 'hs-50'] : un code reste aussi entier."""
    texte = unicodedata.normalize("NFKD", texte.lower()).encode("ascii", "ignore").decode()
    return re.findall(r"\w+", texte) + re.findall(r"\b[a-z]+(?:-[a-z]+)*-\d+\b", texte)


class BM25:
    """Recherche par mots-clés : un mot rare compte plus qu'un mot courant."""

    def __init__(self, textes: list[str], k1: float = 1.5, b: float = 0.75):
        self.k1, self.b = k1, b
        self.frequences = [Counter(mots(t)) for t in textes]
        self.longueurs = [sum(f.values()) for f in self.frequences]
        self.moyenne = sum(self.longueurs) / len(textes)
        presence = Counter(m for f in self.frequences for m in f)
        self.idf = {m: math.log(1 + (len(textes) - n + 0.5) / (n + 0.5)) for m, n in presence.items()}

    def scores(self, question: str) -> np.ndarray:
        resultat = []
        for f, longueur in zip(self.frequences, self.longueurs):
            norme = self.k1 * (1 - self.b + self.b * longueur / self.moyenne)
            resultat.append(sum(self.idf[m] * f[m] * (self.k1 + 1) / (f[m] + norme)
                                for m in set(mots(question)) if m in f))
        return np.array(resultat)


def rrf(classements: list[list[int]], c: int = 60) -> dict[int, float]:
    """Fusionne des RANGS, car un cosinus et un score BM25 n'ont pas la même échelle. c n'est pas k."""
    scores: dict[int, float] = {}
    for classement in classements:
        for rang, i in enumerate(classement, start=1):
            scores[i] = scores.get(i, 0) + 1 / (c + rang)
    return scores


def charger_reranker(modele: str):
    """Cross-encodeur local. Le premier lancement télécharge le modèle."""
    from sentence_transformers import CrossEncoder
    return CrossEncoder(modele)


class Moteur:
    def __init__(self, index: Index, client_embedding, reranker=None):
        self.index, self.client, self.reranker = index, client_embedding, reranker
        self.bm25 = BM25([c.texte for c in index.chunks])
        self._vecteurs: dict[str, np.ndarray] = {}

    def precharger(self, questions: list[str]) -> None:
        """Encode plusieurs questions en un appel, et évite de payer deux fois la même."""
        nouvelles = [q for q in dict.fromkeys(questions) if q not in self._vecteurs]
        if nouvelles:
            self._vecteurs.update(zip(nouvelles, embed(self.client, self.index.modele, nouvelles)))

    def classer(self, question: str, mode: str) -> list[tuple[int, float]]:
        """Classement COMPLET : (numéro du chunk, score), du meilleur au moins bon."""
        if mode == "embeddings":
            self.precharger([question])
            return self._trier(self.index.matrice @ self._vecteurs[question])
        if mode == "bm25":
            return self._trier(self.bm25.scores(question))
        if mode == "hybride":
            fusion = rrf([[i for i, _ in self.classer(question, m)] for m in ("embeddings", "bm25")])
            return sorted(fusion.items(), key=lambda paire: paire[1], reverse=True)
        if mode == "reranking":
            if self.reranker is None:
                raise ValueError("Reranker non chargé.")
            large = self.classer(question, "hybride")
            candidats = [i for i, _ in large[:N_CANDIDATS]]                       # 1. chercher large
            scores = self.reranker.predict([(question, self.index.chunks[i].texte) for i in candidats])
            fins = sorted(((i, float(s)) for i, s in zip(candidats, scores)),     # 2. classer finement
                          key=lambda paire: paire[1], reverse=True)
            return fins + large[N_CANDIDATS:]
        raise ValueError(f"Mode inconnu : {mode}. Choix : {', '.join(MODES)}.")

    @staticmethod
    def _trier(scores: np.ndarray) -> list[tuple[int, float]]:
        return [(int(i), float(scores[i])) for i in np.argsort(-scores, kind="stable")]

    def rechercher(self, question: str, mode: str, k: int = K) -> list[Extrait]:
        return [Extrait(self.index.chunks[i], s) for i, s in self.classer(question, mode)[:k]]
