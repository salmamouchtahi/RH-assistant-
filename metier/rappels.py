"""L'« ordonnance du jour » de l'accueil : ce que l'utilisateur doit faire ou savoir, d'après la base."""
from datetime import date

from donnees import base_donnees as bd
from metier import annulations, conges, reclamations, validation_conges as vc

REPORT_MAX = 5      # jours reportés automatiquement (corpus/conges_annuels.md)


def _jour(texte: str) -> str:
    return "/".join(reversed(texte.split("-")))


def _dans(jours: int) -> str:
    return "aujourd'hui" if jours == 0 else "demain" if jours == 1 else f"dans {jours} jours"


def _pluriel(n: int, mot: str) -> str:
    return f"{n} {mot}" + ("s" if n > 1 else "")


def lister(utilisateur: dict) -> list[dict]:
    """« genre » indique à l'interface quelle page ouvrir. Le plus urgent d'abord."""
    jour = conges.aujourd_hui()
    demandes = vc.historique(utilisateur)
    rappels = []

    def ajouter(genre: str, texte: str, detail: str) -> None:
        rappels.append({"genre": genre, "texte": texte, "detail": detail})

    a_decider = annulations.lister_a_traiter(utilisateur)
    equipe = sum(not a["relais_rh"] for a in a_decider)
    if equipe:
        ajouter("equipe", f"Répondre à {_pluriel(equipe, 'annulation')} de congé", "Votre équipe attend votre accord.")
    if utilisateur["role"] == "rh":
        n = len(vc.lister_en_attente(utilisateur)) + len(a_decider) - equipe
        if n:
            ajouter("rh_conges", f"Traiter {_pluriel(n, 'demande')} de congé", "Un refus doit être motivé.")
        n = len(reclamations.lister(utilisateur))
        if n:
            ajouter("rh_reclamations", f"Répondre à {_pluriel(n, 'réclamation')}", "Réponse attendue par le salarié.")
    for d in demandes:
        if not d["justificatif"] and vc.justificatif_attendu(d):
            ajouter("justificatif", f"Remettre le justificatif de la demande n° {d['id']}",
                    f"{d['type']}, du {_jour(d['date_debut'])} au {_jour(d['date_fin'])}")

    solde = bd.lire_solde(utilisateur["employe_id"], jour.year)
    perdus = solde["jours_restants"] - solde["jours_en_attente"] - REPORT_MAX if solde else 0
    possibles = bd.jours_ouvres(jour, date(jour.year, 12, 31), bd.jours_feries())
    if jour.month >= 10 and perdus > possibles:
        ajouter("solde", f"Voir le service RH pour {_pluriel(perdus, 'jour')} de congé non pris",
                f"Seuls {REPORT_MAX} jours sont reportés, et il est trop tard pour prendre les autres.")
    elif jour.month >= 10 and perdus > 0:
        ajouter("solde", f"Prendre {_pluriel(perdus, 'jour')} de congé avant le 31/12/{jour.year}",
                f"Seuls {REPORT_MAX} jours sont reportés automatiquement.")

    prochain = min((d for d in demandes if d["statut"] == "approuve" and d["date_debut"] >= jour.isoformat()),
                   key=lambda d: d["date_debut"], default=None)
    if prochain:
        ajouter("conge", f"Partir en congé {_dans((date.fromisoformat(prochain['date_debut']) - jour).days)}",
                f"{prochain['type']}, du {_jour(prochain['date_debut'])} au {_jour(prochain['date_fin'])}")
    ferie = bd.prochain_ferie(jour.isoformat())
    if ferie:
        ajouter("ferie", f"Profiter du jour férié {_dans((date.fromisoformat(ferie['date']) - jour).days)}",
                f"{ferie['libelle']}, le {_jour(ferie['date'])}")
    return rappels
