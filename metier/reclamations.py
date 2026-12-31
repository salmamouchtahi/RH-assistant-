"""Réclamations adressées au service RH : envoi, échanges, clôture.

Confidentialité : seuls l'auteur et le service RH y ont accès. Un membre RH mis en cause est écarté :
il n'est pas prévenu et la réclamation est « introuvable » pour lui. Un membre RH qui dépose une
réclamation ne peut pas la traiter lui-même.
"""
from donnees import base_donnees as bd
from comptes.autorisations import verifier_acces
from metier.conges import ErreurMetier
from metier.notifications import clore_reclamation, notifier_reclamation_employe, notifier_reclamation_rh
from metier.validation_conges import exiger_rh, lire
from langues import t

CATEGORIES = {"paie": "Paie", "conges": "Congés", "evaluation": "Évaluation",
              "conditions": "Conditions de travail", "relations": "Relations de travail", "autre": "Autre"}
STATUTS = {"ouverte": "Ouverte", "en_cours": "En cours", "resolue": "Résolue", "rejetee": "Rejetée"}
CLOS = ("resolue", "rejetee")
OBJET_MAX, MESSAGE_MAX = 100, 2000
# « exclu_id IS NOT ? » : vrai aussi quand personne n'est mis en cause.
_VISIBLE_RH = "r.employe_id <> :moi AND r.exclu_id IS NOT :moi"


def _texte(valeur: str, nom: str, maximum: int) -> str:
    valeur = (valeur or "").strip()
    if not valeur:
        raise ErreurMetier(t("Information manquante : {nom}.", nom=t(nom)))
    if len(valeur) > maximum:
        raise ErreurMetier(t("{nom} : {maximum} caractères au maximum.", nom=t(nom).capitalize(), maximum=maximum))
    return valeur


def _ajouter_message(c, reclamation_id: int, auteur_id: int, contenu: str) -> int:
    return c.execute("INSERT INTO messages_reclamations (reclamation_id, auteur_id, contenu) VALUES (?, ?, ?)",
                     (reclamation_id, auteur_id, contenu)).lastrowid


def _messages(reclamation_id: int) -> list[dict]:
    return lire("""SELECT m.contenu, m.cree_le, m.auteur_id, e.nom AS auteur
                   FROM messages_reclamations m JOIN employes e ON e.id = m.auteur_id
                   WHERE m.reclamation_id = ? ORDER BY m.id""", (reclamation_id,))


# ---------- Employé ----------

def membres_rh(utilisateur: dict) -> dict[int, str]:
    """Personnes que l'on peut écarter du traitement."""
    return {l["id"]: l["nom"] for l in lire(
        """SELECT e.id, e.nom FROM utilisateurs u JOIN employes e ON e.id = u.employe_id
           WHERE u.role = 'rh' AND u.actif = 1 AND e.id <> ? ORDER BY e.nom""", (utilisateur["employe_id"],))}


def envoyer(utilisateur: dict, categorie: str | None, objet: str, message: str, exclu_id: int | None = None) -> int:
    if categorie not in CATEGORIES:
        raise ErreurMetier(t("Information manquante : {nom}.", nom=t("catégorie")))
    objet, message = _texte(objet, "objet", OBJET_MAX), _texte(message, "message", MESSAGE_MAX)
    destinataires = membres_rh(utilisateur)
    if exclu_id is not None and exclu_id not in destinataires:
        raise ErreurMetier(t("La personne indiquée ne fait pas partie du service RH."))
    if not set(destinataires) - {exclu_id}:
        raise ErreurMetier(t("Aucun autre membre du service RH ne peut traiter cette réclamation. Écrivez à la cellule "
                             "d'écoute : ecoute@argane.example."))
    moi = utilisateur["employe_id"]
    with bd.ouvrir() as c:
        c.execute("BEGIN IMMEDIATE")
        if c.execute("""SELECT 1 FROM reclamations r JOIN messages_reclamations m ON m.reclamation_id = r.id
                        WHERE r.employe_id = ? AND r.objet = ? AND m.contenu = ? AND r.statut IN ('ouverte', 'en_cours')""",
                     (moi, objet, message)).fetchone():
            raise ErreurMetier(t("Cette réclamation a déjà été envoyée."))
        numero = c.execute("INSERT INTO reclamations (employe_id, categorie, objet, exclu_id) VALUES (?, ?, ?, ?)",
                           (moi, categorie, objet, exclu_id)).lastrowid
        message_id = _ajouter_message(c, numero, moi, message)
        notifier_reclamation_rh(c, {"id": numero, "employe_id": moi, "exclu_id": exclu_id}, message_id,
                                f"Réclamation n° {numero} de {utilisateur['nom']}")
    return numero


def mes_reclamations(utilisateur: dict) -> list[dict]:
    return lire("""SELECT id, categorie, objet, statut, cree_le FROM reclamations
                   WHERE employe_id = ? ORDER BY id DESC""", (utilisateur["employe_id"],))


def lire_la_mienne(utilisateur: dict, reclamation_id: int) -> dict:
    lignes = lire("""SELECT r.*, e.nom AS exclu FROM reclamations r LEFT JOIN employes e ON e.id = r.exclu_id
                     WHERE r.id = ? AND r.employe_id = ?""", (reclamation_id, utilisateur["employe_id"]))
    if not lignes:
        raise ErreurMetier(t("Réclamation introuvable."))
    return {**lignes[0], "messages": _messages(reclamation_id)}


def completer(utilisateur: dict, reclamation_id: int, message: str) -> None:
    """Le salarié ajoute une précision tant que la réclamation n'est pas close."""
    message = _texte(message, "message", MESSAGE_MAX)
    with bd.ouvrir() as c:
        c.execute("BEGIN IMMEDIATE")
        r = lire_la_mienne(utilisateur, reclamation_id)
        if r["statut"] in CLOS:
            raise ErreurMetier(t("Cette réclamation est close. Envoyez-en une nouvelle si besoin."))
        message_id = _ajouter_message(c, reclamation_id, utilisateur["employe_id"], message)
        notifier_reclamation_rh(c, r, message_id, f"Nouveau message de {utilisateur['nom']}, réclamation n° {reclamation_id}")


# ---------- Service RH ----------

def lister(utilisateur: dict, closes: bool = False) -> list[dict]:
    rh = exiger_rh(utilisateur, "liste_reclamations")
    return lire(f"""SELECT r.id, r.categorie, r.objet, r.statut, r.cree_le, e.nom
                    FROM reclamations r JOIN employes e ON e.id = r.employe_id
                    WHERE {_VISIBLE_RH} AND (r.statut IN ('resolue', 'rejetee')) = :closes ORDER BY r.id""",
                {"moi": rh["employe_id"], "closes": int(closes)})


def lire_pour_rh(utilisateur: dict, reclamation_id: int) -> dict:
    rh = exiger_rh(utilisateur, "consultation_reclamation")
    lignes = lire(f"""SELECT r.*, x.nom AS exclu FROM reclamations r LEFT JOIN employes x ON x.id = r.exclu_id
                      WHERE r.id = :id AND {_VISIBLE_RH}""", {"id": reclamation_id, "moi": rh["employe_id"]})
    if not lignes:
        raise ErreurMetier(t("Réclamation introuvable."))
    r = lignes[0]
    return {**r, "employe": bd.lire_employe(r["employe_id"]), "messages": _messages(reclamation_id)}


def ouvrir_pour_rh(utilisateur: dict, reclamation_id: int) -> None:
    """À appeler une fois, au clic : enregistre la consultation dans le journal."""
    r = lire_pour_rh(utilisateur, reclamation_id)
    verifier_acces(utilisateur, r["employe_id"], "consultation_reclamation")


def repondre(utilisateur: dict, reclamation_id: int, message: str, statut: str) -> None:
    """Chaque réponse est obligatoirement écrite, et le salarié en est prévenu."""
    exiger_rh(utilisateur, "reponse_reclamation")
    message = _texte(message, "réponse", MESSAGE_MAX)
    if statut not in ("en_cours", *CLOS):
        raise ErreurMetier(t("Statut inconnu."))
    with bd.ouvrir() as c:
        c.execute("BEGIN IMMEDIATE")
        r = lire_pour_rh(utilisateur, reclamation_id)
        if r["statut"] in CLOS:
            raise ErreurMetier(t("Cette réclamation est déjà close."))
        c.execute("UPDATE reclamations SET statut = ? WHERE id = ?", (statut, reclamation_id))
        message_id = _ajouter_message(c, reclamation_id, utilisateur["employe_id"], message)
        clore_reclamation(c, reclamation_id)
        notifier_reclamation_employe(c, r, message_id,
                                     f"Réponse à votre réclamation n° {reclamation_id} ({STATUTS[statut].lower()})")
        c.execute("INSERT INTO journal_acces (utilisateur_id, action, employe_cible, autorise) "
                  "VALUES (?, 'reponse_reclamation', ?, 1)", (utilisateur["id"], r["employe_id"]))
