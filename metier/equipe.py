"""Calendrier des absences d'une équipe et alertes de sous-effectif.

Accès : le responsable direct pour son équipe, le service RH pour toute l'entreprise (corpus/protection_donnees.md).
Le calendrier dit QUI est absent et QUAND, jamais pourquoi : ni type de congé, ni motif.
Une équipe = les salariés rattachés au même responsable, sans compter le responsable lui-même.
"""
from calendar import monthrange
from datetime import date, timedelta

from donnees import base_donnees as bd
from comptes.authentification import charger_utilisateur
from comptes.autorisations import AccesRefuse
from langues import t

ETE = (7, 8)      # juillet et août : au moins la moitié de l'équipe reste présente (corpus/conges_annuels.md)


def _lire(sql: str, parametres: tuple = ()) -> list[dict]:
    with bd.ouvrir() as c:
        return [dict(l) for l in c.execute(sql, parametres)]


def lister_equipes() -> dict[int, str]:
    """Responsables ayant au moins un salarié en poste : identifiant et nom."""
    return {l["id"]: l["nom"] for l in _lire(
        """SELECT DISTINCT m.id, m.nom FROM employes e JOIN employes m ON m.id = e.manager_id
           WHERE e.date_sortie IS NULL ORDER BY m.nom""")}


def est_responsable(utilisateur: dict) -> bool:
    return utilisateur["employe_id"] in lister_equipes()


def _journal(utilisateur: dict, responsable_id: int | None, autorise: bool) -> None:
    with bd.ouvrir() as c:
        c.execute("""INSERT INTO journal_acces (utilisateur_id, action, employe_cible, autorise)
                     VALUES (?, 'calendrier_equipe', (SELECT id FROM employes WHERE id = ?), ?)""",
                  (utilisateur["id"], responsable_id, int(autorise)))


def _jours_travailles(debut: date, fin: date) -> list[date]:
    feries = bd.jours_feries()
    jours = (debut + timedelta(days=i) for i in range((fin - debut).days + 1))
    return [j for j in jours if j.weekday() < 5 and j.isoformat() not in feries]


def _membres(responsable_id: int | None) -> list[dict]:
    """None : tous les salariés, y compris les responsables et la direction."""
    return _lire("""SELECT id, nom, manager_id, date_embauche, date_sortie FROM employes
                    WHERE ? IS NULL OR manager_id = ? ORDER BY nom""", (responsable_id, responsable_id))


def _absences(responsable_id: int | None, debut: date, fin: date) -> list[dict]:
    return _lire("""SELECT c.id, c.employe_id, c.date_debut, c.date_fin, c.statut
                    FROM conges c JOIN employes e ON e.id = c.employe_id
                    WHERE (? IS NULL OR e.manager_id = ?) AND c.statut IN ('approuve', 'en_attente')
                      AND c.date_debut <= ? AND c.date_fin >= ?""",
                 (responsable_id, responsable_id, fin.isoformat(), debut.isoformat()))


def _en_poste(membre: dict, jour: str) -> bool:
    return membre["date_embauche"] <= jour and (membre["date_sortie"] is None or jour <= membre["date_sortie"])


def _bilan(membres: list[dict], absences: list[dict], jour: date) -> dict:
    """Une personne compte une seule fois, même avec deux demandes le même jour."""
    j = jour.isoformat()
    presents_au_contrat = {m["id"] for m in membres if _en_poste(m, j)}
    ce_jour = [a for a in absences if a["date_debut"] <= j <= a["date_fin"] and a["employe_id"] in presents_au_contrat]
    absents = {a["employe_id"] for a in ce_jour if a["statut"] == "approuve"}
    possibles = {a["employe_id"] for a in ce_jour} - absents
    effectif = len(presents_au_contrat)
    niveau = ("depasse" if 2 * len(absents) > effectif else
              "risque" if 2 * (len(absents) + len(possibles)) > effectif else None)
    return {"jour": jour, "effectif": effectif, "absents": absents, "possibles": possibles,
            "en_poste": presents_au_contrat, "niveau": niveau}


def calendrier(utilisateur: dict, responsable_id: int | None, annee: int, mois: int, journaliser: bool = True) -> dict:
    """Absences d'un mois, jours travaillés. Le droit est relu dans la base.

    responsable_id = None : toute l'entreprise, pour le service RH seulement. Le seuil de la moitié
    reste contrôlé équipe par équipe, comme le demande la règle.
    """
    compte = charger_utilisateur(utilisateur["id"])
    autorise = compte is not None and (compte["role"] == "rh" or 
                                         (responsable_id is not None and compte["employe_id"] == responsable_id))
    if journaliser or not autorise:
        _journal(utilisateur, responsable_id, autorise)
    if not autorise:
        raise AccesRefuse(t("Ce calendrier est réservé au responsable de l'équipe et au service RH."))
    debut, fin = date(annee, mois, 1), date(annee, mois, monthrange(annee, mois)[1])
    membres, absences = _membres(responsable_id), _absences(responsable_id, debut, fin)
    bilans = [_bilan(membres, absences, j) for j in _jours_travailles(debut, fin)]
    if responsable_id is None:
        alertes = []
        for chef, nom in lister_equipes().items():
            equipe = [m for m in membres if m["manager_id"] == chef]
            alertes += [{**a, "equipe": nom} for a in regrouper(
                [b for b in (_bilan(equipe, absences, j["jour"]) for j in bilans) if b["niveau"]])]
        for b in bilans:
            niveaux = {a["niveau"] for a in alertes if a["debut"] <= b["jour"] <= a["fin"]}
            b["niveau"] = "depasse" if "depasse" in niveaux else "risque" if niveaux else None
    else:
        alertes = regrouper([b for b in bilans if b["niveau"]])
    return {"membres": [m for m in membres if any(m["id"] in b["en_poste"] for b in bilans)],
            "jours": bilans, "alertes": alertes}


def regrouper(bilans: list[dict]) -> list[dict]:
    """Rassemble les jours travaillés qui se suivent avec la même situation, pour une alerte par période."""
    alertes = []
    for b in bilans:
        situation = (b["niveau"], len(b["absents"]), len(b["possibles"]), b["effectif"], b["jour"].month in ETE)
        derniere = alertes[-1] if alertes else None
        if derniere and derniere["situation"] == situation and \
                len(_jours_travailles(derniere["fin"], b["jour"])) == 2:
            derniere["fin"] = b["jour"]
        else:
            alertes.append({"debut": b["jour"], "fin": b["jour"], "situation": situation, "niveau": b["niveau"],
                            "absents": len(b["absents"]), "possibles": len(b["possibles"]),
                            "effectif": b["effectif"], "ete": b["jour"].month in ETE})
    return alertes


def sous_effectif_si_approuve(conge: dict) -> list[dict]:
    """Périodes où plus de la moitié de l'équipe serait absente si CETTE demande était approuvée.

    Appelée par validation_conges.lire_demande, qui a déjà vérifié le rôle RH.
    """
    responsable = _lire("SELECT manager_id FROM employes WHERE id = ?", (conge["employe_id"],))[0]["manager_id"]
    if responsable is None:
        return []
    debut, fin = date.fromisoformat(conge["date_debut"]), date.fromisoformat(conge["date_fin"])
    absences = [{**a, "statut": "approuve"} for a in _absences(responsable, debut, fin)
                if a["statut"] == "approuve" or a["id"] == conge["id"]]
    membres = _membres(responsable)
    bilans = [_bilan(membres, absences, j) for j in _jours_travailles(debut, fin)]
    return regrouper([b for b in bilans if b["niveau"] and conge["employe_id"] in b["absents"]])
