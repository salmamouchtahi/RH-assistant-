"""Compare les méthodes de recherche sur le même jeu de test.

    python -m evaluation.evaluer_recherche              embeddings, BM25, hybride
    python -m evaluation.evaluer_recherche --reranker   ajoute le reranking (voir README)
"""
import csv
import sys
import time

from config import FOURNISSEUR_EMBEDDING, MODELE_EMBEDDING, MODELE_RERANKER, ErreurConfiguration, creer_client
from ia.decoupage import decouper_corpus
from evaluation.metriques import charger_jeu, evaluer
from ia.llm import ErreurLLM
from ia.rag import CORPUS, DOSSIER, ErreurIndex, Index
from ia.recherche import MODES, Moteur, charger_reranker

FICHIER_RESULTATS = DOSSIER / "resultats_recherche.csv"


def main() -> None:
    avec_reranker = "--reranker" in sys.argv
    modes = MODES if avec_reranker else MODES[:-1]
    try:
        index = Index.charger(MODELE_EMBEDDING, decouper_corpus(CORPUS))
        client = creer_client(FOURNISSEUR_EMBEDDING)
        reranker = charger_reranker(MODELE_RERANKER) if avec_reranker else None
        moteur, jeu = Moteur(index, client, reranker), charger_jeu()
        moteur.precharger([q["question"] for q in jeu if q["chunks_attendus"]])
    except ImportError:
        raise SystemExit("Installez d'abord : python -m pip install -r requirements-reranker.txt")
    except (ErreurIndex, ErreurConfiguration, ErreurLLM) as erreur:
        raise SystemExit(str(erreur))

    identifiants = [c.id for c in index.chunks]
    resultats, durees = {}, {}
    for mode in modes:
        debut = time.perf_counter()
        resultats[mode] = evaluer(lambda q: [identifiants[i] for i, _ in moteur.classer(q, mode)], jeu)
        durees[mode] = (time.perf_counter() - debut) / len(resultats[mode]["lignes"])

    print("Rang du premier bon extrait (* : top-3 incomplet)\n")
    print(f"{'':4}" + "".join(f"{m:>12}" for m in modes) + "   question")
    for lignes in zip(*(resultats[m]["lignes"] for m in modes)):
        cases = "".join(f"{str(l['rang']) + ('' if l['recall'] == 1 else '*'):>12}" for l in lignes)
        print(f"{lignes[0]['id']:4}{cases}   {lignes[0]['question'][:60]}")

    print(f"\n{'Méthode':<12}{'Recall@3':>10}{'MRR':>8}{'ms/question':>14}")
    for m in modes:
        print(f"{m:<12}{resultats[m]['recall']:>10.2f}{resultats[m]['mrr']:>8.2f}{durees[m] * 1000:>14.0f}")
    print("Durées hors appel d'embedding de la question.")

    with open(FICHIER_RESULTATS, "w", newline="", encoding="utf-8-sig") as f:   # lisible dans Excel
        ecrire = csv.writer(f, delimiter=";")
        ecrire.writerow(["méthode", "embedding", "id", "type", "question", "rang", "recall@3"])
        for m in modes:
            for l in resultats[m]["lignes"]:
                ecrire.writerow([m, MODELE_EMBEDDING, l["id"], l["type"], l["question"], l["rang"],
                                 str(l["recall"]).replace(".", ",")])
    print("Détail enregistré :", FICHIER_RESULTATS.name)


if __name__ == "__main__":
    main()
