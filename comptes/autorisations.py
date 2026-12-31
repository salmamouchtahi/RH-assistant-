"""Qui a le droit de consulter quoi ? Ces règles seront réutilisées par les outils du LLM (étape 3)."""
from donnees.base_donnees import ouvrir
from langues import t


class AccesRefuse(PermissionError):
    pass


def peut_consulter(utilisateur: dict, employe_id: int) -> bool:
    """Un employé voit son propre dossier ; le service RH voit tous les dossiers."""
    return utilisateur["role"] == "rh" or utilisateur["employe_id"] == employe_id


def verifier_acces(utilisateur: dict, employe_id: int, action: str) -> None:
    """Bloque un accès interdit. Tout accès au dossier d'un AUTRE employé est enregistré."""
    autorise = peut_consulter(utilisateur, employe_id)
    if utilisateur["employe_id"] != employe_id:
        with ouvrir() as c:
            c.execute(
                """INSERT INTO journal_acces (utilisateur_id, action, employe_cible, autorise)
                   VALUES (?, ?, (SELECT id FROM employes WHERE id = ?), ?)""",
                (utilisateur["id"], action, employe_id, int(autorise)))
    if not autorise:
        raise AccesRefuse(t("Vous n'avez pas accès au dossier de cet employé."))


def lister_employes(utilisateur: dict) -> list[dict]:
    """Annuaire réservé au service RH."""
    if utilisateur["role"] != "rh":
        raise AccesRefuse(t("Cette liste est réservée au service RH."))
    with ouvrir() as c:
        return [dict(l) for l in c.execute(
            """SELECT e.id, e.matricule, e.nom, p.intitule AS poste, d.nom AS departement,
                      CASE WHEN e.date_sortie IS NULL THEN 'actif' ELSE 'sorti' END AS statut
               FROM employes e JOIN postes p ON p.id = e.poste_id
               JOIN departements d ON d.id = p.departement_id
               ORDER BY e.nom""")]
