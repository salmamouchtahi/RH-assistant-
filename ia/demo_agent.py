"""Discuter avec l'agent dans le terminal. Lancer : python -m ia.demo_agent"""
from getpass import getpass

from ia.agent import Agent, ErreurLLM, SessionExpiree
from comptes.authentification import ErreurAuthentification, connecter
from donnees.base_donnees import CHEMIN_BASE
from ia.chargement import DocumentsIndisponibles, charger_moteur
from config import MODELE, ErreurConfiguration, creer_client


def main() -> None:
    if not CHEMIN_BASE.exists():
        raise SystemExit("Base absente. Lancez d'abord : python -m donnees.initialiser_base")
    try:
        client = creer_client()
        utilisateur_id = connecter(input("Email : "), getpass("Mot de passe (invisible) : "))
    except (ErreurConfiguration, ErreurAuthentification) as erreur:
        raise SystemExit(str(erreur))

    try:
        moteur = charger_moteur()
    except DocumentsIndisponibles as erreur:
        moteur = None
        print("Documents indisponibles :", erreur)
    agent = Agent(utilisateur_id, client, MODELE, moteur)
    print("\nPosez vos questions (Entrée vide pour quitter).")
    while question := input("\nVous : ").strip():
        try:
            resultat = agent.demander(question)
            while True:
                for outil in resultat.outils:
                    print("  [outil]", outil)
                if resultat.confirmation is None:
                    break
                d = resultat.confirmation
                print(f"\n  À CONFIRMER : {d['type']}, du {d['date_debut']} au {d['date_fin']}, "
                      f"{d['nb_jours_ouvres']} jour(s) ouvré(s)")
                for remarque in d["remarques"]:
                    print("  Attention :", remarque)
                accord = input("  Envoyer cette demande ? (oui/non) ").strip().lower() == "oui"
                resultat = agent.confirmer(accord)
            print("\nAssistant :", resultat.texte)
            for s in resultat.sources:
                print(f"  Source [{s['numero']}] : {s['source']}, section « {s['section']} »")
            if resultat.citations_inconnues:
                print("  Attention : citation inexistante", resultat.citations_inconnues)
        except ErreurLLM as erreur:
            print("Erreur :", erreur)
        except SessionExpiree as erreur:
            raise SystemExit(str(erreur))


if __name__ == "__main__":
    main()
