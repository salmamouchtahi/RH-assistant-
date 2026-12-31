"""Vérifie la mécanique du RAG avec de faux embeddings : aucun appel API, aucune clé.

Les faux vecteurs comptent les mots : ils testent le code, pas la qualité de la recherche.
"""
import tempfile
from pathlib import Path

import numpy as np

from ia import rag
from ia.decoupage import MAX_MOTS, decouper_corpus, decouper_recursif, slug
from tests.faux import FauxClient
from ia.rag import ErreurIndex, Index, construire_prompt, embed, generer, rechercher


def controle(nom: str, condition: bool) -> None:
    if not condition:
        raise SystemExit(f"ECHEC : {nom}")
    print("OK :", nom)


def refuse(nom: str, fonction, *arguments) -> None:
    try:
        fonction(*arguments)
    except ErreurIndex as e:
        print(f"OK : {nom} -> {e}")
    else:
        raise SystemExit(f"ECHEC : {nom}")


print("--- Découpage ---")
chunks = decouper_corpus(rag.CORPUS)
controle(f"{len(chunks)} chunks, identifiants uniques", len({c.id for c in chunks}) == len(chunks) >= 154)
controle("18 documents représentés", len({c.source for c in chunks}) == 18)
controle("titres ajoutés au texte", all(f" — {c.section}\n" in c.texte for c in chunks))
controle("identifiant sans accent", slug("Maladie pendant les congés") == "maladie-pendant-les-conges")
long = "\n\n".join(". ".join(["mot " * 21 + "fin"] * n) for n in (4, 9, 2))
morceaux = decouper_recursif(long)
controle(f"section longue : {len(morceaux)} morceaux de {MAX_MOTS} mots maximum, sans perte",
         len(morceaux) > 1 and all(len(m.split()) <= MAX_MOTS for m in morceaux)
         and sum(len(m.split()) for m in morceaux) == len(long.split()))

print("--- Index ---")
client = FauxClient()
matrice = embed(client, "faux", [c.texte for c in chunks])
controle("envoi par lots", max(client.lots) <= rag.TAILLE_LOT and sum(client.lots) == len(chunks))
controle("vecteurs de longueur 1", np.allclose(np.linalg.norm(matrice, axis=1), 1))
with tempfile.TemporaryDirectory() as dossier:   # ne touche pas à votre véritable index
    rag.FICHIER_MATRICE, rag.FICHIER_CHUNKS = Path(dossier) / "index.npy", Path(dossier) / "index.json"
    refuse("index absent", Index.charger, "faux", chunks)
    Index("faux", chunks, matrice).sauvegarder()
    index = Index.charger("faux", chunks)
    controle("index relu à l'identique", np.array_equal(index.matrice, matrice))
    refuse("autre modèle d'embedding", Index.charger, "autre", chunks)
    refuse("document modifié", Index.charger, "faux", chunks[1:])

print("--- Recherche ---")
extraits = rechercher(index, client, chunks[10].texte)
controle("un chunk se retrouve lui-même, score 1", extraits[0].chunk == chunks[10] and extraits[0].score > 0.999)
controle("3 extraits, du meilleur au moins bon",
         len(extraits) == 3 and extraits[0].score >= extraits[1].score >= extraits[2].score)
controle("k réglable", len(rechercher(index, client, "congé", k=7)) == 7)

print("--- Réponse citée ---")
prompt = construire_prompt("Ma question ?", extraits)
controle("extraits numérotés, puis question", "[1] (" in prompt and "[3] (" in prompt
         and prompt.index("</contexte>") < prompt.index("Ma question ?"))
client = FauxClient("Oui, 5 jours [1]. Un justificatif est demandé [1, 3]. Voir aussi [8].")
r = generer(client, "faux", "Ma question ?", extraits)
controle("citations lues", r.cites == [1, 3])
controle("citation inventée détectée", r.citations_inconnues == [8])
controle("consigne « Je ne trouve pas »", "Je ne trouve pas" in client.messages[0]["content"])

print("\nÉtape 4 validée.")
