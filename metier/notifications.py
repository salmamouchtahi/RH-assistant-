"""Notifications dans l'application. Chacun ne lit et ne modifie que les siennes."""
from donnees.base_donnees import ouvrir

# Une notification destinée au service RH disparaît si le compte perd ce rôle.
_TYPES_RH = "('demande', 'justificatif', 'annulation_rh', 'annulation_info', 'reclamation_rh')"
_VISIBLES = f"""utilisateur_id = :id AND (type NOT IN {_TYPES_RH} OR EXISTS
                (SELECT 1 FROM utilisateurs u WHERE u.id = :id AND u.role = 'rh' AND u.actif = 1))"""

# Textes enregistrés, toujours en français : chacun les lit ensuite dans sa langue (langues.retraduire).
# Du plus précis au plus général. Un nouveau message a besoin de son modèle ici et dans langues/textes.py.
MODELES = (
    "Annulation demandée par {nom} : {type} du {debut} au {fin}", "Congé annulé de {nom} : {type} du {debut} au {fin}",
    "Annulation acceptée : {type} du {debut} au {fin}", "Annulation refusée : {type} du {debut} au {fin}",
    "Demande approuvée : {type} du {debut} au {fin}", "Demande refusée : {type} du {debut} au {fin}",
    "Justificatif reçu de {nom} : {type} du {debut} au {fin}", "Réclamation n° {numero} de {nom}",
    "Nouveau message de {nom}, réclamation n° {numero}", "Réponse à votre réclamation n° {numero} ({statut})",
    "Réclamation n° {numero} envoyée", "{nom} : {type} du {debut} au {fin}",
)


# ---------- Écriture : dans la transaction de l'appelant ----------

def _creer(c, destinataires: str, parametres: tuple, type_: str, message: str, evenement: int,
           conge_id: int | None = None, reclamation_id: int | None = None) -> None:
    """destinataires : condition SQL sur utilisateurs, écrite dans ce fichier (jamais une saisie)."""
    c.execute(f"""INSERT OR IGNORE INTO notifications
                  (utilisateur_id, type, conge_id, reclamation_id, evenement, message)
                  SELECT id, ?, ?, ?, ?, ? FROM utilisateurs WHERE actif = 1 AND {destinataires}""",
              (type_, conge_id, reclamation_id, evenement, message, *parametres))


def notifier_rh(c, conge_id: int, type_: str, message: str, auteur_id: int, evenement: int | None = None) -> None:
    """Prévient chaque compte RH actif, sauf l'auteur de la demande (il ne peut pas la traiter)."""
    _creer(c, "role = 'rh' AND id <> ?", (auteur_id,), type_, message, evenement or conge_id, conge_id)


def notifier_employe(c, conge_id: int, employe_id: int, message: str, type_: str = "decision",
                     evenement: int | None = None) -> None:
    _creer(c, "employe_id = ?", (employe_id,), type_, message, evenement or conge_id, conge_id)


def notifier_reclamation_rh(c, reclamation: dict, message_id: int, message: str) -> None:
    """Service RH, sans l'auteur de la réclamation ni la personne mise en cause."""
    _creer(c, "role = 'rh' AND employe_id <> ? AND employe_id IS NOT ?",
           (reclamation["employe_id"], reclamation["exclu_id"]),
           "reclamation_rh", message, message_id, reclamation_id=reclamation["id"])


def notifier_reclamation_employe(c, reclamation: dict, message_id: int, message: str) -> None:
    _creer(c, "employe_id = ?", (reclamation["employe_id"],), "reclamation_reponse", message, message_id,
           reclamation_id=reclamation["id"])


def clore_pour_rh(c, conge_id: int) -> None:
    """La demande est traitée ou annulée : elle n'est plus à signaler au service RH."""
    c.execute("UPDATE notifications SET lue = 1 WHERE conge_id = ? AND type IN ('demande', 'justificatif')", (conge_id,))


def clore_annulation(c, annulation_id: int) -> None:
    c.execute("UPDATE notifications SET lue = 1 WHERE evenement = ? AND type IN "
              "('annulation_responsable', 'annulation_rh')", (annulation_id,))


def clore_reclamation(c, reclamation_id: int) -> None:
    c.execute("UPDATE notifications SET lue = 1 WHERE reclamation_id = ? AND type = 'reclamation_rh'", (reclamation_id,))


# ---------- Lecture ----------

def lister_non_lues(utilisateur: dict) -> list[dict]:
    with ouvrir() as c:
        return [dict(l) for l in c.execute(
            f"""SELECT id, conge_id, reclamation_id, type, message, cree_le FROM notifications
                WHERE lue = 0 AND {_VISIBLES} ORDER BY id DESC""", {"id": utilisateur["id"]})]


def marquer_lue(utilisateur: dict, notification_id: int) -> None:
    with ouvrir() as c:
        c.execute("UPDATE notifications SET lue = 1 WHERE id = ? AND utilisateur_id = ?",
                  (notification_id, utilisateur["id"]))


def marquer_toutes_lues(utilisateur: dict) -> None:
    with ouvrir() as c:
        c.execute("UPDATE notifications SET lue = 1 WHERE utilisateur_id = ?", (utilisateur["id"],))
