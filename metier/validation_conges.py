"""Circuit d'une demande de congé : dépôt, justificatif, décision du service RH, annulation.

Aucun code Streamlit ici. Les droits sont vérifiés dans chaque fonction, d'après le rôle lu dans
la base : masquer un bouton ne suffit pas. Les règles de congé restent dans conges.py.
"""
from donnees import base_donnees as bd
from metier import conges, equipe
from comptes.authentification import charger_utilisateur
from comptes.autorisations import AccesRefuse, verifier_acces
from metier.conges import ErreurMetier
from metier.notifications import clore_pour_rh, notifier_employe, notifier_rh
from langues import t

DECISIONS = {"approuve": "approuvée", "refuse": "refusée"}
MOTIF_MAX, COMMENTAIRE_MAX = 200, 500
TAILLE_MAX = 5 * 1024 * 1024
FORMATS = {"pdf": (b"%PDF-", "application/pdf"), "png": (b"\x89PNG\r\n\x1a\n", "image/png"),
           "jpg": (b"\xff\xd8\xff", "image/jpeg"), "jpeg": (b"\xff\xd8\xff", "image/jpeg")}


# ---------- Contrôles communs ----------

def refuser(utilisateur: dict, action: str, message: str) -> None:
    """Enregistre l'accès refusé dans le journal, puis l'interrompt."""
    with bd.ouvrir() as c:
        c.execute("INSERT INTO journal_acces (utilisateur_id, action, autorise) VALUES (?, ?, 0)",
                  (utilisateur["id"], action))
    raise AccesRefuse(message)


def exiger_rh(utilisateur: dict, action: str) -> dict:
    """Relit le compte dans la base. Un refus est enregistré dans le journal."""
    compte = charger_utilisateur(utilisateur["id"])
    if compte is None or compte["role"] != "rh":
        refuser(utilisateur, action, t("Action réservée au service RH."))
    return compte


def lire(sql: str, parametres: tuple | dict = ()) -> list[dict]:
    with bd.ouvrir() as c:
        return [dict(l) for l in c.execute(sql, parametres)]


def _periode(d: dict) -> str:
    return f"{d['type']} du {d['date_debut']} au {d['date_fin']}"


def controler_justificatif(nom: str, contenu: bytes) -> dict:
    """Accepte PDF, PNG et JPEG. Le contenu doit correspondre à l'extension."""
    nom = "".join(x for x in nom.replace("\\", "/").split("/")[-1] if x.isprintable()).strip()[-100:]
    signature, type_mime = FORMATS.get(nom.rpartition(".")[2].lower(), (None, None))
    if not contenu:
        raise ErreurMetier(t("Le justificatif est vide."))
    if len(contenu) > TAILLE_MAX:
        raise ErreurMetier(t("Le justificatif dépasse {mo} Mo.", mo=TAILLE_MAX // 1024 ** 2))
    if signature is None or not contenu.startswith(signature):
        raise ErreurMetier(t("Justificatif refusé : le fichier doit être un vrai PDF, PNG ou JPEG."))
    return {"nom_fichier": nom, "type_mime": type_mime, "contenu": contenu}


# ---------- Employé ----------

def preparer_dossier(utilisateur: dict, type_code: str | None, debut: str, fin: str, motif: str,
                     justificatif: tuple[str, bytes] | None = None, plus_tard: bool = False) -> dict:
    """Contrôle toute la saisie SANS rien écrire. Renvoie le récapitulatif à confirmer.

    plus_tard : le salarié s'engage à remettre le justificatif sous 30 jours, comme le permet
    corpus/conges_exceptionnels.md (un acte de mariage n'existe pas encore avant la cérémonie).
    """
    motif = (motif or "").strip()
    manquants = [t(nom) for nom, valeur in (("le type de congé", type_code), ("la date de début", debut),
                                         ("la date de fin", fin), ("le motif", motif)) if not valeur]
    if manquants:
        raise ErreurMetier(t("Informations manquantes : {manquants}.", manquants=", ".join(manquants)))
    if len(motif) > MOTIF_MAX:
        raise ErreurMetier(t("Le motif dépasse {motif_max} caractères.", motif_max=MOTIF_MAX))

    demande = conges.preparer_demande(utilisateur["employe_id"], type_code, debut, fin)
    piece = controler_justificatif(*justificatif) if justificatif else None
    if piece:
        demande["remarques"] = [r for r in demande["remarques"] if r != conges.REMARQUE_JUSTIFICATIF]
    elif conges.REMARQUE_JUSTIFICATIF in demande["remarques"] and not plus_tard:
        raise ErreurMetier(t("{type} : un justificatif est obligatoire. Joignez-le, ou indiquez que vous le remettrez dans les "
                             "30 jours.", type=t(demande["type"])))
    return {**demande, "motif": motif, "justificatif": piece}


def soumettre_dossier(utilisateur: dict, dossier: dict) -> dict:
    """Enregistre un dossier confirmé. conges.py revérifie les règles et prévient le service RH."""
    return conges.enregistrer_demande(utilisateur, dossier, dossier["motif"], dossier["justificatif"])


def historique(utilisateur: dict) -> list[dict]:
    """Demandes de l'utilisateur connecté, et de lui seul."""
    return bd.lire_suivi_conges(utilisateur["employe_id"])


def _ma_demande(c, utilisateur: dict, conge_id: int):
    """Même message si la demande n'existe pas ou appartient à quelqu'un d'autre."""
    ligne = c.execute(
        """SELECT c.*, t.libelle AS type, t.justificatif_requis FROM conges c JOIN types_conges t ON t.code = c.type_code
           WHERE c.id = ? AND c.employe_id = ?""", (conge_id, utilisateur["employe_id"])).fetchone()
    if ligne is None:
        raise ErreurMetier(t("Demande introuvable."))
    return ligne


def justificatif_attendu(d) -> bool:
    """Un congé approuvé avant ce circuit (sans date de décision) est clos : le papier a déjà été traité."""
    return bool(d["justificatif_requis"]) and (
        d["statut"] == "en_attente" or (d["statut"] == "approuve" and d["date_decision"] is not None))


def annuler(utilisateur: dict, conge_id: int) -> None:
    """Une demande en attente peut être annulée à tout moment (corpus/conges_annuels.md)."""
    with bd.ouvrir() as c:
        c.execute("BEGIN IMMEDIATE")
        if _ma_demande(c, utilisateur, conge_id)["statut"] != "en_attente":
            raise ErreurMetier(t("Seule une demande en attente peut être annulée ainsi. Pour un congé approuvé, demandez "
                                 "l'accord de votre responsable."))
        c.execute("UPDATE conges SET statut = 'annule' WHERE id = ?", (conge_id,))
        clore_pour_rh(c, conge_id)


def ajouter_justificatif(utilisateur: dict, conge_id: int, nom: str, contenu: bytes) -> None:
    """Dépôt après la demande. Un justificatif déjà remis n'est pas remplacé : le service RH a pu le lire."""
    piece = controler_justificatif(nom, contenu)
    with bd.ouvrir() as c:
        c.execute("BEGIN IMMEDIATE")
        d = _ma_demande(c, utilisateur, conge_id)
        if not justificatif_attendu(d):
            raise ErreurMetier(t("Cette demande n'attend pas de justificatif."))
        if c.execute("SELECT 1 FROM justificatifs_conges WHERE conge_id = ?", (conge_id,)).fetchone():
            raise ErreurMetier(t("Un justificatif a déjà été remis pour cette demande."))
        conges.enregistrer_justificatif(c, conge_id, piece)
        notifier_rh(c, conge_id, "justificatif", f"Justificatif reçu de {utilisateur['nom']} : {_periode(d)}",
                    utilisateur["id"])


# ---------- Employé concerné ou service RH ----------

def lire_justificatif(utilisateur: dict, conge_id: int) -> dict | None:
    compte = charger_utilisateur(utilisateur["id"])
    pieces = lire("""SELECT c.employe_id, j.nom_fichier, j.type_mime, j.contenu
                      FROM justificatifs_conges j JOIN conges c ON c.id = j.conge_id WHERE c.id = ?""", (conge_id,))
    if not pieces:
        return None
    piece = pieces[0]
    if compte is None or (compte["role"] != "rh" and compte["employe_id"] != piece["employe_id"]):
        raise AccesRefuse(t("Vous n'avez pas accès à ce document."))
    return piece


# ---------- Service RH ----------

def lister_en_attente(utilisateur: dict) -> list[dict]:
    exiger_rh(utilisateur, "liste_demandes_conge")
    return lire(
        """SELECT c.id, e.nom, d.nom AS departement, t.libelle AS type, c.date_debut, c.date_fin, c.nb_jours,
                  c.date_demande
           FROM conges c JOIN employes e ON e.id = c.employe_id JOIN postes p ON p.id = e.poste_id
           JOIN departements d ON d.id = p.departement_id JOIN types_conges t ON t.code = c.type_code
           WHERE c.statut = 'en_attente' ORDER BY c.date_demande, c.id""")


def lire_demande(utilisateur: dict, conge_id: int) -> dict:
    """Demande complète pour le service RH : employé, dates, motif, solde, décision."""
    exiger_rh(utilisateur, "consultation_demande_conge")
    lignes = lire(
        """SELECT c.*, t.libelle AS type, t.justificatif_requis, v.nom AS decide_par,
                  EXISTS (SELECT 1 FROM justificatifs_conges j WHERE j.conge_id = c.id) AS justificatif_remis,
                  a.statut AS annulation, a.motif AS annulation_motif, a.commentaire AS annulation_commentaire,
                  r.nom AS annulation_par
           FROM conges c JOIN types_conges t ON t.code = c.type_code
           LEFT JOIN employes v ON v.id = c.valide_par
           LEFT JOIN annulations_conges a ON a.id = (SELECT MAX(id) FROM annulations_conges WHERE conge_id = c.id)
           LEFT JOIN employes r ON r.id = a.decide_par WHERE c.id = ?""", (conge_id,))
    if not lignes:
        raise ErreurMetier(t("Demande introuvable."))
    d = lignes[0]
    d["employe"] = bd.lire_employe(d["employe_id"])
    d["solde"] = bd.lire_solde(d["employe_id"], int(d["date_debut"][:4])) if d["type_code"] == "CA" else None
    d["sous_effectif"] = (equipe.sous_effectif_si_approuve(d) if d["statut"] == "en_attente" else [])
    return d


def ouvrir_demande(utilisateur: dict, conge_id: int) -> None:
    """À appeler une fois, au clic : enregistre la consultation dans le journal."""
    d = lire_demande(utilisateur, conge_id)
    verifier_acces(utilisateur, d["employe_id"], "consultation_demande_conge")


def decider(utilisateur: dict, conge_id: int, decision: str, commentaire: str = "") -> None:
    """Approuve ou refuse. Statut, notification et journal sont écrits ensemble, ou pas du tout.

    Le solde est calculé à partir des congés approuvés (bd.lire_solde) : passer une demande de
    « en_attente » à « approuve » EST la déduction. Comme ce passage n'a lieu qu'une fois, les
    jours ne peuvent pas être déduits deux fois.
    """
    rh = exiger_rh(utilisateur, "decision_conge")
    commentaire = (commentaire or "").strip()
    if decision not in DECISIONS:
        raise ErreurMetier(t("Décision inconnue."))
    if decision == "refuse" and not commentaire:
        raise ErreurMetier(t("Un refus doit être motivé : ajoutez un commentaire."))
    if len(commentaire) > COMMENTAIRE_MAX:
        raise ErreurMetier(t("Le commentaire dépasse {commentaire_max} caractères.", commentaire_max=COMMENTAIRE_MAX))

    with bd.ouvrir() as c:
        c.execute("BEGIN IMMEDIATE")      # verrou d'écriture : deux décisions ne peuvent pas se croiser
        d = c.execute("""SELECT c.*, t.libelle AS type FROM conges c JOIN types_conges t ON t.code = c.type_code
                         WHERE c.id = ?""", (conge_id,)).fetchone()
        if d is None:
            raise ErreurMetier(t("Demande introuvable."))
        if d["employe_id"] == rh["employe_id"]:
            raise AccesRefuse(t("Votre propre demande doit être traitée par un autre membre du service RH."))
        if d["statut"] != "en_attente":
            raise ErreurMetier(t("Cette demande a déjà été traitée (statut : {statut}).", statut=t(d["statut"])))
        if decision == "approuve" and d["type_code"] == "CA":
            solde = bd.lire_solde(d["employe_id"], int(d["date_debut"][:4]))
            restants = solde["jours_restants"] if solde else 0
            if d["nb_jours"] > restants:
                raise ErreurMetier(t("Solde insuffisant : {nb_jours} jours demandés, {restants} restants.",
                                     nb_jours=d["nb_jours"], restants=restants))
        c.execute("""UPDATE conges SET statut = ?, valide_par = ?, date_decision = CURRENT_TIMESTAMP,
                                       commentaire_rh = ? WHERE id = ? AND statut = 'en_attente'""",
                  (decision, rh["employe_id"], commentaire or None, conge_id))
        notifier_employe(c, conge_id, d["employe_id"], f"Demande {DECISIONS[decision]} : {_periode(d)}")
        clore_pour_rh(c, conge_id)
        c.execute("INSERT INTO journal_acces (utilisateur_id, action, employe_cible, autorise) VALUES (?, ?, ?, 1)",
                  (rh["id"], f"decision_conge_{decision}", d["employe_id"]))
