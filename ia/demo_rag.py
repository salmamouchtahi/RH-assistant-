"""Interroger les documents RH dans le terminal. Lancer : python -m ia.demo_rag"""
from config import (FOURNISSEUR_EMBEDDING, MODE_RECHERCHE, MODELE, MODELE_EMBEDDING, MODELE_RERANKER,
                    ErreurConfiguration, creer_client)
from ia.decoupage import decouper_corpus
from ia.llm import ErreurLLM
from ia.rag import CORPUS, ErreurIndex, Index, generer
from ia.recherche import MODES, Moteur, charger_reranker


def main() -> None:
    if MODE_RECHERCHE not in MODES:
        raise SystemExit(f"MODE_RECHERCHE doit valoir : {', '.join(MODES)}.")
    try:
        index = Index.charger(MODELE_EMBEDDING, decouper_corpus(CORPUS))
        client = creer_client()
        reranker = charger_reranker(MODELE_RERANKER) if MODE_RECHERCHE == "reranking" else None
        moteur = Moteur(index, creer_client(FOURNISSEUR_EMBEDDING), reranker)
    except ImportError:
        raise SystemExit("Installez d'abord : python -m pip install -r requirements-reranker.txt")
    except (ErreurIndex, ErreurConfiguration) as erreur:
        raise SystemExit(str(erreur))

    print(f"Recherche : {MODE_RECHERCHE}. Posez vos questions (Entrée vide pour quitter).")
    while question := input("\nVous : ").strip():
        try:
            extraits = moteur.rechercher(question, MODE_RECHERCHE)
            for n, e in enumerate(extraits, start=1):   # à lire avant d'accuser le LLM (séance 6)
                print(f"  [{n}] {e.score:.3f} {e.chunk.id}")
            reponse = generer(client, MODELE, question, extraits)
        except ErreurLLM as erreur:
            print("Erreur :", erreur)
            continue
        print("\nAssistant :", reponse.texte)
        for n in reponse.cites:
            print(f"  Source [{n}] : {extraits[n - 1].chunk.source}, section « {extraits[n - 1].chunk.section} »")
        if reponse.citations_inconnues:
            print("  Attention : citation inexistante", reponse.citations_inconnues)


if __name__ == "__main__":
    main()
