"""Vérifie les métriques, BM25, RRF, le reranking et le jeu de test. Aucun appel API, aucune clé."""
from types import SimpleNamespace as Objet

import numpy as np

from ia import rag
from ia.decoupage import decouper_corpus
from evaluation.metriques import charger_jeu, evaluer, rang_premier, recall_at_k
from tests.faux import FauxClient
from ia.rag import Index, embed
from ia.recherche import N_CANDIDATS, Moteur, mots, rrf


def controle(nom: str, condition: bool) -> None:
    if not condition:
        raise SystemExit(f"ECHEC : {nom}")
    print("OK :", nom)


print("--- Métriques (exercice 1 de la séance 6) ---")
cas = [("A", "ACDBE"), ("B", "CDBAE"), ("CF", "FABCD"), ("D", "ABECD"), ("E", "BEACD")]
jeu_cours = [{"id": c, "type": "simple", "question": c, "chunks_attendus": list(a)} for a, c in cas]
jeu_cours.append({"id": "hors", "type": "hors_corpus", "question": "?", "chunks_attendus": []})
r = evaluer(list, jeu_cours)
controle("Recall@3 = 0,70 comme dans le corrigé", abs(r["recall"] - 0.70) < 1e-9)
controle("MRR = 0,61 comme dans le corrigé", round(r["mrr"], 2) == 0.61)
controle("question hors corpus non comptée", len(r["lignes"]) == 5)
controle("extrait absent : rang vide, recall 0", rang_premier(["a"], ["z"]) is None and recall_at_k(["a"], ["z"]) == 0)

print("--- RRF (exercice 2 de la séance 6) ---")
X, Y, Z = 0, 1, 2
autres = list(range(10, 40))
liste_1 = [Y, X] + autres[:12] + [Z]
liste_2 = [Z, X] + autres[12:19] + [Y]
s = rrf([liste_1, liste_2])
controle("scores 0,0323 / 0,0307 / 0,0297", [round(s[i], 4) for i in (X, Y, Z)] == [0.0323, 0.0307, 0.0297])

print("--- Jeu de test ---")
chunks = decouper_corpus(rag.CORPUS)
identifiants = [c.id for c in chunks]
jeu = charger_jeu()
types = [q["type"] for q in jeu]
controle(f"{len(jeu)} questions : {types.count('simple')} simples, {types.count('combinee')} combinées, "
         f"{types.count('hors_corpus')} hors corpus", len({q["id"] for q in jeu}) == len(jeu))
controle("tous les chunks attendus existent", all(c in identifiants for q in jeu for c in q["chunks_attendus"]))
controle("nombre de chunks attendus conforme au type", all(
    {"simple": n == 1, "combinee": 2 <= n <= 3, "hors_corpus": n == 0}[q["type"]]
    for q in jeu for n in [len(q["chunks_attendus"])]))

print("--- Moteur ---")
client = FauxClient()
moteur = Moteur(Index("faux", chunks, embed(client, "faux", [c.texte for c in chunks])), client)
controle("un code est gardé entier", "f-paie-05" in mots("Formulaire F-PAIE-05"))
for code, attendu in [("HS-50", "temps_de_travail#heures-supplementaires"), ("EVA-22", "evaluation_carriere#contester-son-evaluation"),
                      ("F-PAIE-05", "remuneration_paie#changer-de-compte-bancaire")]:
    controle(f"BM25 trouve {code} au rang 1", moteur.rechercher(code, "bm25")[0].chunk.id == attendu)
controle("classements complets, sans doublon", all(
    sorted(i for i, _ in moteur.classer("congé mariage", m)) == list(range(len(chunks)))
    for m in ("embeddings", "bm25", "hybride")))

question = "Où se rassembler si l'alarme incendie sonne au siège ?"
hybride = [i for i, _ in moteur.classer(question, "hybride")]
cible, exclu = hybride[N_CANDIDATS - 1], hybride[N_CANDIDATS]
moteur.reranker = Objet(predict=lambda paires: np.array(
    [2.0 if t == chunks[exclu].texte else 1.0 if t == chunks[cible].texte else 0.0 for _, t in paires]))
apres = [i for i, _ in moteur.classer(question, "reranking")]
controle(f"reranker : du rang {N_CANDIDATS} au rang 1", apres[0] == cible)
controle(f"reranker : le rang {N_CANDIDATS + 1} n'est pas rattrapé", apres[N_CANDIDATS] == exclu)
lots = len(client.lots)
moteur.classer(question, "hybride")
controle("question déjà encodée : pas de nouvel appel", len(client.lots) == lots)

print("--- BM25 seul, sur le vrai corpus (vrai résultat, sans API) ---")
r = evaluer(lambda q: [identifiants[i] for i, _ in moteur.classer(q, "bm25")], jeu)
print(f"Recall@3 = {r['recall']:.2f}   MRR = {r['mrr']:.2f}")
for l in r["lignes"]:
    if l["recall"] < 1:
        print(f"  {l['id']} rang {l['rang']}, recall {l['recall']} : {l['question']}")

print("\nÉtape 5 validée.")
