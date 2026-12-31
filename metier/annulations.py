"""Annulation d'un congé APPROUVÉ (corpus/conges_annuels.md, « Modifier ou annuler un congé »).

Le salarié la demande au plus tard 48 heures avant le départ ; son responsable direct donne ou refuse
son accord. Sans responsable joignable (aucun, ou compte inactif), c'est le service RH qui répond.
Une demande encore en attente s'annule sans accord : voir validation_conges.annuler.
"""
from datetime import date, datetime, time, timedelta

from donnees import base_donnees as bd
from comptes.authentification import charger_utilisateur
from metier.conges import TYPES_DEMANDABLES, ErreurMetier
from metier.notifications import clore_annulation, notifier_employe, notifier_rh
from metier.validation_conges import COMMENTAIRE_MAX, MOTIF_MAX, refuser
from langues import t

DELAI = timedelta(hours=48)
DECISIONS = {"accepte": "acceptée", "refuse": "refusée"}


def maintenant() -> datetime:
    return datetime.now()


def _depart(date_debut: str) -> datetime:
    """Le départ est compté à 0 h, le premier jour d'absence."""
    return datetime.combine(date.fromisoformat(date_debut), time.min)


def _periode(d) -> str:
    return f"{d['type']} du {d['date_debut']} au {d['date_fin']}"


def annulable(d: dict) -> bool:
    """Le salarié peut-il demander l'annulation ? Sert aussi à l'affichage."""
    return (d["statut"] == "approuve" and d["type_code"] in TYPES_DEMANDABLES
            and d.get("annulation") != "en_attente" and maintenant() + DELAI <= _depart(d["date_debut"]))


def _responsable(c, employe_id: int):
    """Compte actif du responsable direct, ou None : le service RH prend alors le relais."""
    return c.execute("""SELECT u.id, u.employe_id FROM employes e JOIN utilisateurs u ON u.employe_id = e.manager_id
                        WHERE e.id = ? AND u.actif = 1""", (employe_id,)).fetchone()


def demander(utilisateur: dict, conge_id: int, motif: str) -> int:
    motif = (motif or "").strip()
    if not motif:
        raise ErreurMetier(t("Indiquez pourquoi vous souhaitez annuler ce congé."))
    if len(motif) > MOTIF_MAX:
        raise ErreurMetier(t("Le motif dépasse {motif_max} caractères.", motif_max=MOTIF_MAX))
    with bd.ouvrir() as c:
        c.execute("BEGIN IMMEDIATE")
        d = c.execute("""SELECT c.*, t.libelle AS type FROM conges c JOIN types_conges t ON t.code = c.type_code
                         WHERE c.id = ? AND c.employe_id = ?""", (conge_id, utilisateur["employe_id"])).fetchone()
        if d is None:
            raise ErreurMetier(t("Demande introuvable."))
        if d["statut"] != "approuve":
            raise ErreurMetier(t("Ce congé n'est pas approuvé."))
        if d["type_code"] not in TYPES_DEMANDABLES:
            raise ErreurMetier(t("Cette absence se modifie directement auprès du service RH."))
        if maintenant() + DELAI > _depart(d["date_debut"]):
            raise ErreurMetier(t("Annulation impossible : il reste moins de 48 heures avant le départ."))
        if c.execute("SELECT 1 FROM annulations_conges WHERE conge_id = ? AND statut = 'en_attente'",
                     (conge_id,)).fetchone():
            raise ErreurMetier(t("Une demande d'annulation est déjà en attente pour ce congé."))
        numero = c.execute("INSERT INTO annulations_conges (conge_id, motif) VALUES (?, ?)",
                           (conge_id, motif)).lastrowid
        message = f"Annulation demandée par {utilisateur['nom']} : {_periode(d)}"
        responsable = _responsable(c, d["employe_id"])
        if responsable:
            notifier_employe(c, conge_id, responsable["employe_id"], message, "annulation_responsable", numero)
        else:
            notifier_rh(c, conge_id, "annulation_rh", message, utilisateur["id"], numero)
    return numero


def _peut_decider(c, compte: dict | None, employe_id: int) -> bool:
    if compte is None or compte["employe_id"] == employe_id:
        return False
    responsable = _responsable(c, employe_id)
    return responsable["id"] == compte["id"] if responsable else compte["role"] == "rh"


def lister_a_traiter(utilisateur: dict) -> list[dict]:
    """Annulations que cet utilisateur doit décider. « relais_rh » : aucun responsable joignable."""
    compte = charger_utilisateur(utilisateur["id"])
    with bd.ouvrir() as c:
        lignes = [dict(l) for l in c.execute(
            """SELECT a.id, a.conge_id, a.motif, a.demande_le, c.employe_id, e.nom, t.libelle AS type,
                      c.date_debut, c.date_fin, c.nb_jours
               FROM annulations_conges a JOIN conges c ON c.id = a.conge_id
               JOIN employes e ON e.id = c.employe_id JOIN types_conges t ON t.code = c.type_code
               WHERE a.statut = 'en_attente' ORDER BY c.date_debut""")]
        return [{**l, "relais_rh": _responsable(c, l["employe_id"]) is None}
                for l in lignes if _peut_decider(c, compte, l["employe_id"])]


def decider(utilisateur: dict, annulation_id: int, decision: str, commentaire: str = "") -> None:
    """Accepter remet le congé à « annule » : ses jours reviennent au solde, qui est calculé."""
    commentaire = (commentaire or "").strip()
    if decision not in DECISIONS:
        raise ErreurMetier(t("Décision inconnue."))
    if decision == "refuse" and not commentaire:
        raise ErreurMetier(t("Un refus doit être motivé : ajoutez un commentaire."))
    if len(commentaire) > COMMENTAIRE_MAX:
        raise ErreurMetier(t("Le commentaire dépasse {commentaire_max} caractères.", commentaire_max=COMMENTAIRE_MAX))

    compte = charger_utilisateur(utilisateur["id"])
    with bd.ouvrir() as c:
        c.execute("BEGIN IMMEDIATE")
        d = c.execute("""SELECT a.id, a.statut, a.conge_id, c.employe_id, c.statut AS statut_conge, c.date_debut,
                                c.date_fin, t.libelle AS type
                         FROM annulations_conges a JOIN conges c ON c.id = a.conge_id
                         JOIN types_conges t ON t.code = c.type_code WHERE a.id = ?""", (annulation_id,)).fetchone()
        autorise = d is not None and _peut_decider(c, compte, d["employe_id"])
        if autorise:
            if d["statut"] != "en_attente":
                raise ErreurMetier(t("Cette demande d'annulation a déjà été traitée."))
            if decision == "accepte" and (d["statut_conge"] != "approuve" or maintenant() >= _depart(d["date_debut"])):
                raise ErreurMetier(t("Le congé a déjà commencé : l'annulation ne peut plus être acceptée."))
            c.execute("""UPDATE annulations_conges SET statut = ?, decide_par = ?, decide_le = CURRENT_TIMESTAMP,
                                commentaire = ? WHERE id = ?""",
                      (decision, compte["employe_id"], commentaire or None, annulation_id))
            if decision == "accepte":
                c.execute("UPDATE conges SET statut = 'annule' WHERE id = ?", (d["conge_id"],))
                nom = c.execute("SELECT nom FROM employes WHERE id = ?", (d["employe_id"],)).fetchone()[0]
                notifier_rh(c, d["conge_id"], "annulation_info", f"Congé annulé de {nom} : {_periode(d)}",
                            compte["id"], annulation_id)
            notifier_employe(c, d["conge_id"], d["employe_id"],
                             f"Annulation {DECISIONS[decision]} : {_periode(d)}", "annulation_decision", annulation_id)
            clore_annulation(c, annulation_id)
            c.execute("INSERT INTO journal_acces (utilisateur_id, action, employe_cible, autorise) "
                      "VALUES (?, ?, ?, 1)", (compte["id"], f"annulation_conge_{decision}", d["employe_id"]))
    if not autorise:      # après la transaction, pour que le refus reste dans le journal
        refuser(utilisateur, "annulation_conge", t("Seul le responsable direct peut répondre à cette demande."))
