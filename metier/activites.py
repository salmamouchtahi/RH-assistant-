"""Dernières activités de l'utilisateur connecté, pour la page « Profil ». Lecture seule."""
from donnees.base_donnees import ouvrir
from langues import retraduire, t
from metier.notifications import MODELES

ACTIONS = {  # action du journal : texte affiché, complété par l'employé concerné s'il y en a un
    "inscription": "Compte créé", "connexion": "Connexion", "demande_conge": "Demande de congé envoyée",
    "decision_conge_approuve": "Congé approuvé", "decision_conge_refuse": "Congé refusé",
    "annulation_conge_accepte": "Annulation acceptée", "annulation_conge_refuse": "Annulation refusée",
    "consultation_dossier": "Dossier consulté", "consultation_demande_conge": "Demande de congé consultée",
    "consultation_reclamation": "Réclamation consultée", "reponse_reclamation": "Réponse à une réclamation",
    "consultation_profil": "Profil consulté", "consultation_solde": "Solde consulté",
    "consultation_conges": "Congés consultés", "consultation_paie": "Paie consultée",
}


def dernieres(utilisateur: dict, nombre: int = 6) -> list[dict]:
    """Du plus récent au plus ancien. Des lignes identiques qui se suivent n'en font qu'une."""
    with ouvrir() as c:
        lignes = c.execute(
            """SELECT date_heure AS quand, action, e.nom AS cible, NULL AS texte
               FROM journal_acces j LEFT JOIN employes e ON e.id = j.employe_cible AND e.id <> :employe
               WHERE j.utilisateur_id = :id AND j.autorise = 1
               UNION ALL
               SELECT cree_le, NULL, NULL, message FROM notifications
               WHERE utilisateur_id = :id AND type IN ('decision', 'annulation_decision', 'reclamation_reponse')
               UNION ALL
               SELECT cree_le, NULL, NULL, 'Réclamation n° ' || id || ' envoyée' FROM reclamations
               WHERE employe_id = :employe
               ORDER BY quand DESC LIMIT 80""",
            {"id": utilisateur["id"], "employe": utilisateur["employe_id"]}).fetchall()
    resultat = []
    for l in lignes:
        texte = retraduire(l["texte"], MODELES) if l["texte"] else t(ACTIONS.get(l["action"], ""))
        if texte and l["cible"]:
            texte += f" : {l['cible']}"
        if texte and (not resultat or resultat[-1]["texte"] != texte):
            resultat.append({"texte": texte, "quand": l["quand"]})
    return resultat[:nombre]
