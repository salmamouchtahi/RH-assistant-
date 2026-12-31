"""Phase 1 du RAG, hors ligne : corpus/*.md -> chunks -> embeddings -> index.

À relancer si un document ou le modèle d'embedding change.
"""
import time

import numpy as np

from config import FOURNISSEUR_EMBEDDING, MODELE_EMBEDDING, ErreurConfiguration, creer_client
from ia.decoupage import decouper_corpus
from ia.llm import ErreurLLM
from ia.rag import CORPUS, TAILLE_LOT, Index, embed

ESSAIS, ATTENTE = 4, 60   # les offres gratuites limitent le nombre de textes par minute


def main() -> None:
    chunks = decouper_corpus(CORPUS)
    print(f"{len(chunks)} chunks | {FOURNISSEUR_EMBEDDING} | {MODELE_EMBEDDING}")
    try:
        client = creer_client(FOURNISSEUR_EMBEDDING)
    except ErreurConfiguration as erreur:
        raise SystemExit(str(erreur))

    matrices = []
    for debut in range(0, len(chunks), TAILLE_LOT):
        textes = [c.texte for c in chunks[debut:debut + TAILLE_LOT]]
        for essai in range(1, ESSAIS + 1):
            try:
                matrices.append(embed(client, MODELE_EMBEDDING, textes))
                break
            except ErreurLLM as erreur:
                if "Quota" not in str(erreur) or essai == ESSAIS:
                    raise SystemExit(f"ECHEC : {erreur}")
                print(f"Limite par minute atteinte, nouvel essai dans {ATTENTE} secondes...")
                time.sleep(ATTENTE)
        print(f"{debut + len(textes)}/{len(chunks)}")

    index = Index(MODELE_EMBEDDING, chunks, np.vstack(matrices))
    index.sauvegarder()
    print("Index créé, matrice", index.matrice.shape)


if __name__ == "__main__":
    main()
