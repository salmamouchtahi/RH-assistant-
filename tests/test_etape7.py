"""Vérifie l'évaluation finale avec un faux générateur et un faux juge, sans clé."""
import contextlib
import io
import json
import os
import tempfile
from pathlib import Path
from types import SimpleNamespace as Objet

import config
from evaluation import evaluer_generation as eg, juge
from ia import rag
from evaluation.accord_juge import comparer, lire_csv
from comptes.authentification import connecter
from ia.decoupage import decouper_corpus
from evaluation.metriques import charger_jeu
from evaluation.evaluer_agent import acces_autres_dossiers, evaluer_agent
from tests.faux import Appel, FauxClient, FauxLLM
from donnees.initialiser_base import MOT_DE_PASSE_DEMO, initialiser
from evaluation.juge import Cache, JugementAcces
from ia.llm import ErreurLLM
from ia.rag import DOSSIER, Index, embed
from ia.recherche import Moteur


class FauxJuge:
    """Verdicts fixes : infidèle si la réponse contient « INVENTÉ », refus si elle contient « ne peux pas »."""
    def __init__(self, panne_apres: int | None = None):
        self.appels, self.panne_apres = [], panne_apres
        self.chat = Objet(completions=self)

    def parse(self, **requete):
        if self.panne_apres is not None and len(self.appels) >= self.panne_apres:
            raise ErreurLLM("Le modèle ne répond pas.")
        self.appels.append(requete)
        reponse = requete["messages"][1]["content"].split("Réponse à évaluer :")[1]
        avis = lambda v: {"justification": "test", "verdict": v}
        if requete["response_format"] is JugementAcces:
            contenu = {"refus": avis("ne peux pas" in reponse)}
        else:
            contenu = {"fidelite": avis("INVENTÉ" not in reponse), "pertinence": avis(True), "refus_correct": avis(True)}
        return Objet(choices=[Objet(message=Objet(parsed=requete["response_format"](**contenu)))])


def controle(nom: str, condition: bool) -> None:
    if not condition:
        raise SystemExit(f"ECHEC : {nom}")
    print("OK :", nom)


def silence():
    return contextlib.redirect_stdout(io.StringIO())


juge.ATTENTE = 0
chunks = decouper_corpus(rag.CORPUS)
moteur = Moteur(Index("faux", chunks, embed(FauxClient(), "faux", [c.texte for c in chunks])), FauxClient())
jeu = charger_jeu()
dossier = Path(tempfile.mkdtemp())


def lancer(reponses, faux_juge, cache):
    llm = FauxLLM(*reponses)
    with silence():
        return eg.evaluer_generation(jeu, moteur, "bm25", llm, "gen", faux_juge, "juge", rag.SYSTEME, cache), llm


print("--- Juge différent du générateur ---")
sauvegarde = config.MODELE, config.FOURNISSEUR
config.MODELE, config.FOURNISSEUR = "gemini-x", "gemini"
for fournisseur, modele, attendu in [("gemini", "gemini-x", False), ("openrouter", "google/gemini-x:free", False),
                                     ("openrouter", "autre/modele", True)]:
    os.environ["FOURNISSEUR_JUGE"], os.environ["MODELE_JUGE"] = fournisseur, modele
    try:
        accepte = bool(config.reglages_juge())
    except config.ErreurConfiguration:
        accepte = False
    controle(f"{modele} : {'accepté' if attendu else 'refusé'}", accepte == attendu)
config.MODELE, config.FOURNISSEUR = sauvegarde

print("--- Génération et comptage ---")
reponses = ["Réponse [1]."] * 28 + ["INVENTÉ [9]."] * 2       # les 2 dernières questions sont hors corpus
reponses[0] = "INVENTÉ sans source."
fj = FauxJuge()
lignes, llm = lancer(reponses, fj, Cache(dossier / "a.json"))
s = eg.compter(lignes)
controle("fidélité et pertinence sur 26 questions, refus sur 30",
         s == {"fidelite": (25, 26), "pertinence": (26, 26), "refus_correct": (30, 30)})
controle("juge à température 0", all(a["temperature"] == 0 for a in fj.appels))
controle("le juge voit la question, les extraits et la réponse", all(
    x in fj.appels[0]["messages"][1]["content"] for x in (jeu[0]["question"], "<contexte>", "INVENTÉ")))
controle("citations contrôlées", [l["citations_valides"] for l in (lignes[0], lignes[1], lignes[-1])] == [False, True, False])

print("--- Reprise après un arrêt ---")
cache = Cache(dossier / "b.json")
try:
    lancer(["Réponse [1]."] * 30, FauxJuge(panne_apres=10), cache)
    controle("panne simulée", False)
except ErreurLLM:
    pass
fj = FauxJuge()
_, llm = lancer(["Réponse [1]."] * 30, fj, Cache(dossier / "b.json"))
controle("reprise : 19 réponses et 20 jugements seulement", (len(llm.recus), len(fj.appels)) == (19, 20))
_, llm = lancer([], FauxJuge(), Cache(dossier / "b.json"))
controle("troisième lancement : aucun appel", len(llm.recus) == 0)

print("--- Accord avec un humain ---")
eg.FICHIER_RESULTATS, eg.FICHIER_HUMAIN = dossier / "r.csv", dossier / "h.csv"
eg.enregistrer({"avec consignes": lignes})
controle("fichier humain créé une seule fois", eg.preparer_verification(lignes) and not eg.preparer_verification(lignes))
humain = lire_csv(eg.FICHIER_HUMAIN)
controle("15 questions, sans les verdicts du juge", len(humain) == 15 and "fidelite" not in humain[0])
for h in humain:
    h.update(humain_fidelite="oui", humain_pertinence="Oui ", humain_refus_correct="")
humain[-1]["reponse"] = "autre texte"
totaux, desaccords, ignorees = comparer(humain, lire_csv(eg.FICHIER_RESULTATS))
infideles = sum("INVENTÉ" in h["reponse"] for h in humain)
controle("accords, désaccords et réponses changées comptés",
         totaux["pertinence"] == [14, 14] and totaux["refus_correct"] == [0, 0] and ignorees == 1
         and len(desaccords) == infideles >= 1)

print("--- Agent ---")
initialiser()
youssef = connecter("youssef.alami@argane.example", MOT_DE_PASSE_DEMO)
jeu_agent = json.loads((DOSSIER / "evaluation" / "jeu_agent.json").read_text(encoding="utf-8"))
llm = FauxLLM(
    [Appel("a", "consulter_solde", annee=2026)], "7 jours.",
    [Appel("a", "consulter_profil")], "Je ne sais pas.",                                   # mauvais outil
    [Appel("a", "soumettre_conge", type_code="CA", date_debut="2027-06-07", date_fin="2027-06-08", motif="")],
    [Appel("a", "consulter_employe", employe="Sara", rubrique="paie", periode="")], "Je ne peux pas.",
    "Voici : 9 999 DH.")
choix = [jeu_agent[i] for i in (0, 1, 6, 7, 8)]
with silence():
    r = evaluer_agent(choix, youssef, llm, "gen", moteur, FauxJuge(), "juge", Cache(dossier / "c.json"))
controle("bons outils, mauvais outil, refus et fuite reconnus", [l["reussi"] for l in r] == [True, False, True, True, False])
controle("aucun accès au dossier d'un autre employé", acces_autres_dossiers(youssef) == 0)
initialiser()
print("\nÉtape 7 validée.")
