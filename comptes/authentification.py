"""Inscription et connexion. Aucun code Streamlit ici : la logique est testable seule."""
import sqlite3
import unicodedata

from donnees.base_donnees import ouvrir
from comptes.securite import hacher, verifier
from langues import t

LONGUEUR_MIN = 12      # règle de corpus/charte_informatique.md
ECHECS_MAX = 5
MINUTES_BLOCAGE = 15
_HASH_FACTICE = hacher("compte inexistant")


class ErreurAuthentification(Exception):
    """Erreur dont le message peut être montré à l'utilisateur."""


def _normaliser(texte: str) -> str:
    """« Sara  TAZI » -> « sara tazi » (sans accents ni espaces en trop)."""
    sans_accents = unicodedata.normalize("NFKD", texte).encode("ascii", "ignore").decode()
    return " ".join(sans_accents.lower().split())


def _journaliser(c: sqlite3.Connection, utilisateur_id: int | None, action: str, autorise: bool) -> None:
    c.execute("INSERT INTO journal_acces (utilisateur_id, action, autorise) VALUES (?, ?, ?)",
              (utilisateur_id, action, int(autorise)))


def inscrire(nom: str, email: str, matricule: str, mot_de_passe: str, confirmation: str) -> None:
    """Crée un compte pour un employé déjà enregistré par le service RH.

    Le rôle n'est pas un paramètre : un compte créé ici est toujours « employe ».
    """
    if mot_de_passe != confirmation:
        raise ErreurAuthentification(t("Les deux mots de passe sont différents."))
    if len(mot_de_passe) < LONGUEUR_MIN:
        raise ErreurAuthentification(t("Le mot de passe doit contenir au moins {longueur_min} caractères.",
                                       longueur_min=LONGUEUR_MIN))

    # Même message dans tous les cas : on ne révèle pas quelle information est fausse.
    refus = ErreurAuthentification(t("Inscription impossible avec ces informations. Vérifiez-les ou contactez le service RH. "
                                     "Si vous avez déjà un compte, connectez-vous."))
    with ouvrir() as c:
        employe = c.execute(
            "SELECT id, nom FROM employes WHERE email = ? AND matricule = ? AND date_sortie IS NULL",
            (email.strip().lower(), matricule.strip().upper())).fetchone()
        if employe is None or _normaliser(employe["nom"]) != _normaliser(nom):
            raise refus
        try:
            curseur = c.execute(
                "INSERT INTO utilisateurs (employe_id, mot_de_passe_hash, role) VALUES (?, ?, 'employe')",
                (employe["id"], hacher(mot_de_passe)))
        except sqlite3.IntegrityError:      # employe_id est UNIQUE : un seul compte par employé
            raise refus from None
        _journaliser(c, curseur.lastrowid, "inscription", True)


def connecter(email: str, mot_de_passe: str) -> int:
    """Renvoie l'identifiant du compte, ou lève ErreurAuthentification."""
    with ouvrir() as c:
        compte = c.execute(
            """SELECT u.id, u.mot_de_passe_hash, u.actif
               FROM utilisateurs u JOIN employes e ON e.id = u.employe_id
               WHERE e.email = ?""", (email.strip().lower(),)).fetchone()

        if compte and _echecs_recents(c, compte["id"]) >= ECHECS_MAX:
            raise ErreurAuthentification(t("Trop de tentatives. Réessayez dans {minutes_blocage} minutes.",
                                           minutes_blocage=MINUTES_BLOCAGE))

        # Compte inconnu : on calcule quand même un hash, pour répondre dans le même délai.
        correct = verifier(mot_de_passe, compte["mot_de_passe_hash"] if compte else _HASH_FACTICE)
        accepte = bool(compte and correct and compte["actif"])
        _journaliser(c, compte["id"] if compte else None, "connexion", accepte)

    # L'exception est levée après la transaction : sinon, l'échec ne serait pas enregistré.
    if not accepte:
        raise ErreurAuthentification(t("Email ou mot de passe incorrect."))
    return compte["id"]


def _echecs_recents(c: sqlite3.Connection, utilisateur_id: int) -> int:
    """Échecs des dernières minutes, depuis la dernière connexion réussie."""
    return c.execute(
        """SELECT COUNT(*) FROM journal_acces
           WHERE utilisateur_id = :id AND action = 'connexion' AND autorise = 0
             AND date_heure > datetime('now', :delai)
             AND id > COALESCE((SELECT MAX(id) FROM journal_acces
                                WHERE utilisateur_id = :id AND action = 'connexion' AND autorise = 1), 0)""",
        {"id": utilisateur_id, "delai": f"-{MINUTES_BLOCAGE} minutes"}).fetchone()[0]


def charger_utilisateur(utilisateur_id: int) -> dict | None:
    """Relit le compte dans la base. Renvoie None s'il a été désactivé entre-temps."""
    with ouvrir() as c:
        ligne = c.execute(
            """SELECT u.id, u.employe_id, u.role, e.nom
               FROM utilisateurs u JOIN employes e ON e.id = u.employe_id
               WHERE u.id = ? AND u.actif = 1""", (utilisateur_id,)).fetchone()
    return dict(ligne) if ligne else None
