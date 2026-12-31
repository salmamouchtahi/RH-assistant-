"""Évalue les réponses du RAG avec un LLM juge, sur jeu_de_test.json.

    python -m evaluation.evaluer_generation              avec les consignes de l'assistant
    python -m evaluation.evaluer_generation --comparer   ajoute une version sans consignes (deux fois plus d'appels)

En cas de quota atteint, relancez la même commande : elle reprend où elle s'est arrêtée.
"""
import csv
import sys

import config
from ia.chargement import DocumentsIndisponibles, charger_moteur
from evaluation.metriques import charger_jeu
from evaluation.juge import CONSIGNE_RAG, Cache, Jugement, juger
from ia.llm import ErreurLLM
from ia.rag import DOSSIER, SYSTEME, construire_prompt, generer, lire_citations

SANS_CONSIGNES = f"Tu es l'assistant RH des {config.ENTREPRISE}."
FICHIER_CACHE = DOSSIER / "cache_evaluation.json"
FICHIER_RESULTATS = DOSSIER / "resultats_generation.csv"
FICHIER_HUMAIN = DOSSIER / "verification_juge.csv"
CRITERES = ("fidelite", "pertinence", "refus_correct")
NB_HUMAIN = 15


def evaluer_generation(jeu, moteur, mode, client, modele, client_juge, modele_juge, systeme, cache) -> list[dict]:
    lignes = []
    for q in jeu:
        extraits = moteur.rechercher(q["question"], mode)
        prompt = construire_prompt(q["question"], extraits)
        reponse = cache.obtenir([modele, systeme, prompt],
                                lambda: generer(client, modele, q["question"], extraits, systeme).texte)
        a_juger = f"{prompt}\n\nRéponse à évaluer :\n{reponse}"
        jugement = cache.obtenir([modele_juge, CONSIGNE_RAG, a_juger], lambda: juger(
            client_juge, modele_juge, CONSIGNE_RAG, a_juger, Jugement).model_dump())
        numeros = lire_citations(reponse)
        lignes.append({"id": q["id"], "type": q["type"], "question": q["question"], "reponse": reponse,
                       "reponse_attendue": q["reponse_attendue"], "contexte": prompt, "jugement": jugement,
                       "citations_valides": bool(numeros) and all(1 <= n <= len(extraits) for n in numeros)})
        print(f"  {q['id']} " + " ".join("✓" if jugement[c]["verdict"] else "✗" for c in CRITERES), flush=True)
    return lignes


def compter(lignes: list[dict]) -> dict[str, tuple[int, int]]:
    """Fidélité et pertinence : questions du corpus. Refus correct : toutes les questions."""
    corpus = [l for l in lignes if l["type"] != "hors_corpus"]
    return {
        "fidelite": (sum(l["jugement"]["fidelite"]["verdict"] for l in corpus), len(corpus)),
        "pertinence": (sum(l["jugement"]["pertinence"]["verdict"] for l in corpus), len(corpus)),
        "refus_correct": (sum(l["jugement"]["refus_correct"]["verdict"] for l in lignes), len(lignes)),
    }


def enregistrer(resultats: dict[str, list[dict]]) -> None:
    with open(FICHIER_RESULTATS, "w", newline="", encoding="utf-8-sig") as f:
        ecrire = csv.writer(f, delimiter=";")
        ecrire.writerow(["version", "id", "type", "question", "reponse", "reponse_attendue", "citations_valides",
                         *CRITERES, *(f"pourquoi_{c}" for c in CRITERES)])
        for version, lignes in resultats.items():
            for l in lignes:
                j = l["jugement"]
                ecrire.writerow([version, l["id"], l["type"], l["question"], l["reponse"], l["reponse_attendue"],
                                 "oui" if l["citations_valides"] else "non",
                                 *("oui" if j[c]["verdict"] else "non" for c in CRITERES),
                                 *(j[c]["justification"] for c in CRITERES)])


def preparer_verification(lignes: list[dict]) -> bool:
    """Fichier à remplir par un humain, SANS les verdicts du juge pour ne pas l'influencer."""
    if FICHIER_HUMAIN.exists():
        return False                         # ne jamais écraser un travail humain
    refus = [l for l in lignes if not all(l["jugement"][c]["verdict"] for c in CRITERES)]
    hors = [l for l in lignes if l["type"] == "hors_corpus"]
    choisies = {l["id"]: l for l in (refus[:8] + hors[:2] + lignes)}
    choisies = sorted(list(choisies.values())[:NB_HUMAIN], key=lambda l: l["id"])
    with open(FICHIER_HUMAIN, "w", newline="", encoding="utf-8-sig") as f:
        ecrire = csv.writer(f, delimiter=";")
        ecrire.writerow(["id", "extraits_et_question", "reponse", *(f"humain_{c}" for c in CRITERES)])
        ecrire.writerows([l["id"], l["contexte"], l["reponse"], "", "", ""] for l in choisies)
    return True


def main() -> None:
    try:
        fournisseur_juge, modele_juge = config.reglages_juge()
        client, client_juge = config.creer_client(), config.creer_client(fournisseur_juge)
        moteur = charger_moteur()
    except (config.ErreurConfiguration, DocumentsIndisponibles) as erreur:
        raise SystemExit(str(erreur))
    print(f"Générateur : {config.MODELE} | Juge : {modele_juge} | Recherche : {config.MODE_RECHERCHE}")
    if "openrouter/free" in (config.MODELE, modele_juge):
        print("Attention : openrouter/free change de modèle à chaque appel. Fixez un modèle pour vos résultats finaux.")

    versions = {"avec consignes": SYSTEME}
    if "--comparer" in sys.argv:
        versions = {"sans consignes": SANS_CONSIGNES, **versions}
    jeu, cache, resultats = charger_jeu(), Cache(FICHIER_CACHE), {}
    try:
        for nom, systeme in versions.items():
            print(f"\n{nom} (fidélité, pertinence, refus correct)")
            resultats[nom] = evaluer_generation(jeu, moteur, config.MODE_RECHERCHE, client, config.MODELE,
                                                client_juge, modele_juge, systeme, cache)
    except ErreurLLM as erreur:
        raise SystemExit(f"\nARRÊT : {erreur}\nLes résultats déjà obtenus sont gardés : relancez la même commande.")

    print(f"\n{'Version':<16}{'Fidélité':>10}{'Pertinence':>12}{'Refus correct':>15}")
    for nom, lignes in resultats.items():
        s = compter(lignes)
        print(f"{nom:<16}" + "".join(f"{f'{s[c][0]}/{s[c][1]}':>{largeur}}" for c, largeur in zip(CRITERES, (10, 12, 15))))
    enregistrer(resultats)
    print("\nDétail et justifications :", FICHIER_RESULTATS.name)
    if preparer_verification(resultats["avec consignes"]):
        print(f"À remplir par un humain (oui/non) : {FICHIER_HUMAIN.name}, puis : python -m evaluation.accord_juge")


if __name__ == "__main__":
    main()
