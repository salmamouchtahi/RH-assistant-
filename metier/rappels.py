"""L'« ordonnance du jour » de l'accueil : ce que l'utilisateur doit faire ou savoir, d'après la base."""
from datetime import date

from donnees import base_donnees as bd
from langues import t, tn
from metier import annulations, conges, reclamations, validation_conges as vc

REPORT_MAX = 5      # jours reportés automatiquement (corpus/conges_annuels.md)


def _jour(texte: str) -> str:
    return "/".join(reversed(texte.split("-")))


def _dans(jours: int) -> str:
    return t("aujourd'hui") if jours == 0 else t("demain") if jours == 1 else tn("dans {n} jour", "dans {n} jours", jours)


def _periode(d: dict) -> str:
    return t("{type}, du {debut} au {fin}", type=t(d["type"]), debut=_jour(d["date_debut"]), fin=_jour(d["date_fin"]))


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
        ajouter("equipe", tn("Répondre à {n} annulation de congé", "Répondre à {n} annulations de congé", equipe),
                t("Votre équipe attend votre accord."))
    if utilisateur["role"] == "rh":
        n = len(vc.lister_en_attente(utilisateur)) + len(a_decider) - equipe
        if n:
            ajouter("rh_conges", tn("Traiter {n} demande de congé", "Traiter {n} demandes de congé", n),
                    t("Un refus doit être motivé."))
        n = len(reclamations.lister(utilisateur))
        if n:
            ajouter("rh_reclamations", tn("Répondre à {n} réclamation", "Répondre à {n} réclamations", n),
                    t("Réponse attendue par le salarié."))
    for d in demandes:
        if not d["justificatif"] and vc.justificatif_attendu(d):
            ajouter("justificatif", t("Remettre le justificatif de la demande n° {id}", id=d["id"]), _periode(d))

    solde = bd.lire_solde(utilisateur["employe_id"], jour.year)
    perdus = solde["jours_restants"] - solde["jours_en_attente"] - REPORT_MAX if solde else 0
    possibles = bd.jours_ouvres(jour, date(jour.year, 12, 31), bd.jours_feries())
    if jour.month >= 10 and perdus > possibles:
        ajouter("solde", tn("Voir le service RH pour {n} jour de congé non pris",
                            "Voir le service RH pour {n} jours de congé non pris", perdus),
                t("Seuls {report} jours sont reportés, et il est trop tard pour prendre les autres.", report=REPORT_MAX))
    elif jour.month >= 10 and perdus > 0:
        ajouter("solde", tn("Prendre {n} jour de congé avant le 31/12/{annee}",
                            "Prendre {n} jours de congé avant le 31/12/{annee}", perdus, annee=jour.year),
                t("Seuls {report} jours sont reportés automatiquement.", report=REPORT_MAX))

    prochain = min((d for d in demandes if d["statut"] == "approuve" and d["date_debut"] >= jour.isoformat()),
                   key=lambda d: d["date_debut"], default=None)
    if prochain:
        ajouter("conge", t("Partir en congé {quand}", quand=_dans((date.fromisoformat(prochain["date_debut"]) - jour).days)),
                _periode(prochain))
    ferie = bd.prochain_ferie(jour.isoformat())
    if ferie:
        ajouter("ferie", t("Profiter du jour férié {quand}", quand=_dans((date.fromisoformat(ferie["date"]) - jour).days)),
                t("{fete}, le {date}", fete=t(ferie["libelle"]), date=_jour(ferie["date"])))
    return rappels
