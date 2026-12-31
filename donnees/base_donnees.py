"""Accès à la base SQLite : connexion et fonctions de lecture.

Règle d'isolation : chaque lecture de données personnelles exige un employe_id
et filtre dessus. Aucune fonction ne renvoie « toute la table ».
"""
import sqlite3
from contextlib import contextmanager
from datetime import date, timedelta
from pathlib import Path

DOSSIER = Path(__file__).parent.parent      # racine du projet
CHEMIN_BASE = DOSSIER / "rh.db"


@contextmanager
def ouvrir():
    """Ouvre une connexion : tout est validé à la fin, ou annulé en cas d'erreur."""
    connexion = sqlite3.connect(CHEMIN_BASE)
    connexion.row_factory = sqlite3.Row            # lignes lisibles par nom de colonne
    connexion.execute("PRAGMA foreign_keys = ON")  # désactivé par défaut dans SQLite
    try:
        with connexion:                            # transaction
            yield connexion
    finally:
        connexion.close()


def _une(sql: str, parametres: tuple) -> dict | None:
    with ouvrir() as c:
        ligne = c.execute(sql, parametres).fetchone()
    return dict(ligne) if ligne else None


def _toutes(sql: str, parametres: tuple = ()) -> list[dict]:
    with ouvrir() as c:
        return [dict(ligne) for ligne in c.execute(sql, parametres)]


# ---------- Référentiels (données non personnelles) ----------

def jours_feries() -> set[str]:
    return {l["date"] for l in _toutes("SELECT date FROM jours_feries")}


def prochain_ferie(jour: str) -> dict | None:
    return _une("SELECT date, libelle FROM jours_feries WHERE date >= ? ORDER BY date LIMIT 1", (jour,))


def jours_ouvres(debut: date, fin: date, feries: set[str]) -> int:
    """Jours du lundi au vendredi, bornes incluses, sans les jours fériés."""
    jours = (debut + timedelta(days=i) for i in range((fin - debut).days + 1))
    return sum(j.weekday() < 5 and j.isoformat() not in feries for j in jours)


def lire_types_conges() -> list[dict]:
    return _toutes("SELECT * FROM types_conges ORDER BY code")


def lire_formations() -> list[dict]:
    return _toutes("SELECT * FROM formations ORDER BY date_debut")


# ---------- Données personnelles : employe_id obligatoire ----------

def lire_employe(employe_id: int) -> dict | None:
    return _une(
        """SELECT e.matricule, e.nom, e.email, e.telephone, e.ville, p.intitule AS poste,
                  p.categorie, d.nom AS departement, m.nom AS manager,
                  e.date_embauche, e.date_sortie
           FROM employes e
           JOIN postes p ON p.id = e.poste_id
           JOIN departements d ON d.id = p.departement_id
           LEFT JOIN employes m ON m.id = e.manager_id
           WHERE e.id = ?""", (employe_id,))


def lire_contrats(employe_id: int) -> list[dict]:
    return _toutes("SELECT type, date_debut, date_fin, salaire_base FROM contrats "
                   "WHERE employe_id = ? ORDER BY date_debut", (employe_id,))


def lire_conges(employe_id: int) -> list[dict]:
    return _toutes(
        """SELECT c.id, t.libelle AS type, c.date_debut, c.date_fin, c.nb_jours, c.statut, c.motif
           FROM conges c JOIN types_conges t ON t.code = c.type_code
           WHERE c.employe_id = ? ORDER BY c.date_debut""", (employe_id,))


def lire_suivi_conges(employe_id: int) -> list[dict]:
    """Comme lire_conges, avec le suivi : décision, commentaire et justificatif (sans son contenu)."""
    return _toutes(
        """SELECT c.id, t.libelle AS type, c.date_debut, c.date_fin, c.nb_jours, c.statut, c.motif,
                  c.date_demande, c.date_decision, c.commentaire_rh, v.nom AS decide_par,
                  t.justificatif_requis, j.nom_fichier AS justificatif, c.type_code,
                  a.statut AS annulation, a.commentaire AS annulation_commentaire, r.nom AS annulation_par
           FROM conges c JOIN types_conges t ON t.code = c.type_code
           LEFT JOIN employes v ON v.id = c.valide_par
           LEFT JOIN justificatifs_conges j ON j.conge_id = c.id
           LEFT JOIN annulations_conges a ON a.id = (SELECT MAX(id) FROM annulations_conges WHERE conge_id = c.id)
           LEFT JOIN employes r ON r.id = a.decide_par
           WHERE c.employe_id = ? ORDER BY c.date_debut DESC""", (employe_id,))


def lire_solde(employe_id: int, annee: int | None = None) -> dict | None:
    """Solde de congé annuel. Il est calculé, jamais stocké."""
    annee = annee or date.today().year
    droits = _une("SELECT jours_acquis, jours_reportes FROM droits_conges "
                  "WHERE employe_id = ? AND annee = ?", (employe_id, annee))
    if droits is None:
        return None
    totaux = {l["statut"]: l["total"] for l in _toutes(
        """SELECT statut, SUM(nb_jours) AS total FROM conges
           WHERE employe_id = ? AND type_code = 'CA' AND substr(date_debut, 1, 4) = ?
           GROUP BY statut""", (employe_id, str(annee)))}
    pris = totaux.get("approuve", 0)
    return {"annee": annee, **droits, "jours_pris": pris,
            "jours_en_attente": totaux.get("en_attente", 0),
            "jours_restants": droits["jours_acquis"] + droits["jours_reportes"] - pris}


def lire_paie(employe_id: int, mois: str) -> dict | None:
    """Fiche de paie d'un mois (AAAA-MM), avec le détail des lignes."""
    fiche = _une("SELECT * FROM v_paie WHERE employe_id = ? AND mois = ?", (employe_id, mois))
    if fiche is None:
        return None
    fiche["lignes"] = _toutes("SELECT libelle, sens, montant FROM lignes_paie "
                              "WHERE paie_id = ? ORDER BY id", (fiche.pop("id"),))
    return fiche


def lire_teletravail(employe_id: int) -> list[dict]:
    return _toutes("SELECT date, statut FROM teletravail WHERE employe_id = ? ORDER BY date",
                   (employe_id,))


def lire_notes_frais(employe_id: int) -> list[dict]:
    return _toutes("SELECT id, date, categorie, description, montant, statut FROM notes_frais "
                   "WHERE employe_id = ? ORDER BY date", (employe_id,))


def lire_inscriptions(employe_id: int) -> list[dict]:
    return _toutes(
        """SELECT f.titre, f.modalite, f.date_debut, f.duree_jours, i.statut
           FROM inscriptions_formations i JOIN formations f ON f.id = i.formation_id
           WHERE i.employe_id = ? ORDER BY f.date_debut""", (employe_id,))


def lire_evaluations(employe_id: int) -> list[dict]:
    return _toutes("SELECT annee, note, commentaire FROM evaluations "
                   "WHERE employe_id = ? ORDER BY annee", (employe_id,))


def lire_demandes_documents(employe_id: int) -> list[dict]:
    return _toutes("SELECT id, type, date_demande, statut FROM demandes_documents "
                   "WHERE employe_id = ? ORDER BY date_demande", (employe_id,))


def lire_mois_paie(employe_id: int) -> list[str]:
    """Mois pour lesquels une fiche existe, du plus récent au plus ancien."""
    return [l["mois"] for l in _toutes(
        "SELECT mois FROM paie WHERE employe_id = ? ORDER BY mois DESC", (employe_id,))]


def lire_annees_droits(employe_id: int) -> list[int]:
    return [l["annee"] for l in _toutes(
        "SELECT annee FROM droits_conges WHERE employe_id = ? ORDER BY annee", (employe_id,))]
