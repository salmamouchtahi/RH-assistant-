"""Règles métier d'une demande de congé (voir corpus/conges_annuels.md et conges_exceptionnels.md).

Le LLM propose des valeurs ; c'est ce module qui décide si la demande est recevable.
"""
from datetime import date, timedelta

from donnees import base_donnees as bd
from donnees.migrations import migrer
from metier.notifications import notifier_rh
from langues import t

TYPES_DEMANDABLES = ("CA", "CM", "CE", "CN", "CD", "CF", "CH", "SS")  # maladie et maternité : service RH
REMARQUE_JUSTIFICATIF = "Un justificatif devra être remis au service RH."


class ErreurMetier(Exception):
    """Demande impossible. Le message est transmis au LLM, qui l'explique à l'utilisateur."""


def aujourd_hui() -> date:
    return date.today()


def _lire_date(texte: str) -> date:
    try:
        return date.fromisoformat(texte)
    except ValueError:
        raise ErreurMetier(t("Date invalide : {texte}. Format attendu : AAAA-MM-JJ.", texte=texte)) from None


def preparer_demande(employe_id: int, type_code: str, debut: str, fin: str) -> dict:
    """Contrôle la demande SANS rien écrire. Renvoie un récapitulatif à confirmer."""
    if type_code not in TYPES_DEMANDABLES:
        raise ErreurMetier(t("Ce type d'absence se déclare directement auprès du service RH."))
    regle = next(t for t in bd.lire_types_conges() if t["code"] == type_code)
    d, f, jour = _lire_date(debut), _lire_date(fin), aujourd_hui()

    if f < d:
        raise ErreurMetier(t("La date de fin est avant la date de début."))
    if d.year != f.year:
        raise ErreurMetier(t("Une demande ne peut pas couvrir deux années : faites une demande par année."))
    # Un événement familial peut être déclaré après coup ; pas un congé annuel ou sans solde.
    if d < (jour if type_code in ("CA", "SS") else jour - timedelta(days=30)):
        raise ErreurMetier(t("La date de début est passée."))

    nb_jours = bd.jours_ouvres(d, f, bd.jours_feries())
    if nb_jours == 0:
        raise ErreurMetier(t("Cette période ne contient aucun jour ouvré."))

    contrat = bd.lire_contrats(employe_id)[-1]
    if contrat["date_fin"] and f.isoformat() > contrat["date_fin"]:
        raise ErreurMetier(t("Le contrat se termine le {date_fin}.", date_fin=contrat["date_fin"]))

    actifs = [c for c in bd.lire_conges(employe_id) if c["statut"] in ("en_attente", "approuve")]
    for c in actifs:
        if c["date_debut"] <= f.isoformat() and c["date_fin"] >= d.isoformat():
            raise ErreurMetier(t("Un congé existe déjà du {date_debut} au {date_fin} ({statut}).",
                                 date_debut=c["date_debut"], date_fin=c["date_fin"], statut=t(c["statut"])))

    remarques = []
    embauche = date.fromisoformat(bd.lire_employe(employe_id)["date_embauche"])
    delai = (d - jour).days
    if type_code == "CA":
        solde = bd.lire_solde(employe_id, d.year)
        if solde is None:
            raise ErreurMetier(t("Les droits de l'année {year} ne sont pas encore ouverts.", year=d.year))
        disponibles = solde["jours_restants"] - solde["jours_en_attente"]
        if nb_jours > disponibles:
            raise ErreurMetier(t("Solde insuffisant : {nb_jours} jours demandés, {disponibles} disponibles en comptant les "
                                 "demandes en attente.", nb_jours=nb_jours, disponibles=disponibles))
        if delai < (30 if nb_jours >= 5 else 7):
            remarques.append("Demande hors délai : le responsable peut la refuser.")
        if (d - embauche).days < 182:
            remarques.append("Moins de six mois de présence : accord exceptionnel nécessaire.")
    elif type_code == "SS":
        if (jour - embauche).days < 365:
            raise ErreurMetier(t("Le congé sans solde exige un an d'ancienneté."))
        deja = sum(c["nb_jours"] for c in actifs
                   if c["type"] == regle["libelle"] and c["date_debut"][:4] == str(d.year))
        if deja + nb_jours > regle["jours_max"]:
            raise ErreurMetier(t("Maximum {jours_max} jours de congé sans solde par an ({deja} déjà demandés).",
                                 jours_max=regle["jours_max"], deja=deja))
        if delai < 30:
            remarques.append("Demande hors délai de 30 jours : elle peut être refusée.")
    elif nb_jours > regle["jours_max"]:
        raise ErreurMetier(t("{libelle} : {jours_max} jours ouvrés maximum, {nb_jours} demandés.",
                             libelle=t(regle["libelle"]), jours_max=regle["jours_max"], nb_jours=nb_jours))
    if regle["justificatif_requis"]:
        remarques.append(REMARQUE_JUSTIFICATIF)

    return {"type_code": type_code, "type": regle["libelle"], "date_debut": d.isoformat(),
            "date_fin": f.isoformat(), "nb_jours_ouvres": nb_jours, "remarques": remarques}


def enregistrer_justificatif(c, conge_id: int, piece: dict) -> None:
    """La pièce a déjà été contrôlée par validation_conges.controler_justificatif."""
    c.execute("INSERT INTO justificatifs_conges (conge_id, nom_fichier, type_mime, contenu) VALUES (?, ?, ?, ?)",
              (conge_id, piece["nom_fichier"], piece["type_mime"], piece["contenu"]))


def enregistrer_demande(utilisateur: dict, demande: dict, motif: str, justificatif: dict | None = None) -> dict:
    """Écrit la demande après confirmation et prévient le service RH, dans une seule transaction.

    Les règles sont revérifiées une fois le verrou d'écriture obtenu : un double clic ou deux
    onglets ne peuvent pas créer deux demandes pour la même période.
    """
    migrer()      # la discussion dans le terminal (demo_agent.py) n'ouvre pas app.py
    employe_id = utilisateur["employe_id"]
    with bd.ouvrir() as c:
        c.execute("BEGIN IMMEDIATE")
        d = preparer_demande(employe_id, demande["type_code"], demande["date_debut"], demande["date_fin"])
        numero = c.execute(
            """INSERT INTO conges (employe_id, type_code, date_debut, date_fin, nb_jours, motif, date_demande)
               VALUES (?, ?, ?, ?, ?, ?, ?)""",
            (employe_id, d["type_code"], d["date_debut"], d["date_fin"], d["nb_jours_ouvres"],
             motif.strip()[:200] or None, aujourd_hui().isoformat())).lastrowid
        c.execute("INSERT INTO journal_acces (utilisateur_id, action, employe_cible, autorise) "
                  "VALUES (?, 'demande_conge', ?, 1)", (utilisateur["id"], employe_id))
        if justificatif:
            enregistrer_justificatif(c, numero, justificatif)
        notifier_rh(c, numero, "demande", f"{utilisateur['nom']} : {d['type']} du {d['date_debut']} "
                                          f"au {d['date_fin']}", utilisateur["id"])
    return {"statut": "enregistrée, en attente de validation par le responsable", "numero": numero, **d}
