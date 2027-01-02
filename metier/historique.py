"""Conversations enregistrées. Chaque fonction exige utilisateur_id et filtre dessus."""
from donnees.base_donnees import ouvrir
from langues import t

JOURS_CONSERVATION = 90   # règle de corpus/protection_donnees.md ; une conversation épinglée n'y échappe pas
LONGUEUR_TITRE = 60


class ConversationIntrouvable(Exception):
    """Même erreur si la conversation n'existe pas ou appartient à quelqu'un d'autre."""


class TitreInvalide(Exception):
    pass


def _verifier(c, utilisateur_id: int, conversation_id: int) -> None:
    if c.execute("SELECT 1 FROM conversations WHERE id = ? AND utilisateur_id = ?",
                 (conversation_id, utilisateur_id)).fetchone() is None:
        raise ConversationIntrouvable(t("Conversation introuvable."))


def enregistrer(utilisateur_id: int, conversation_id: int | None, question: str, reponse: str) -> int:
    """Ajoute une question et sa réponse ; crée la conversation si besoin. Renvoie son identifiant."""
    with ouvrir() as c:
        if conversation_id is None:
            titre = question if len(question) <= 40 else question[:39] + "…"
            conversation_id = c.execute("INSERT INTO conversations (utilisateur_id, titre) VALUES (?, ?)",
                                        (utilisateur_id, titre)).lastrowid
        _verifier(c, utilisateur_id, conversation_id)
        c.executemany("INSERT INTO messages (conversation_id, role, contenu) VALUES (?, ?, ?)",
                      [(conversation_id, "user", question), (conversation_id, "assistant", reponse)])
    return conversation_id


def lister(utilisateur_id: int) -> list[dict]:
    """Conversations de l'utilisateur : les épinglées d'abord, puis de la plus récente à la plus ancienne.
    Supprime les trop vieilles."""
    with ouvrir() as c:
        c.execute("DELETE FROM conversations WHERE cree_le < datetime('now', ?)", (f"-{JOURS_CONSERVATION} days",))
        return [{**dict(l), "epinglee": bool(l["epinglee"])} for l in c.execute(
            "SELECT id, titre, epinglee FROM conversations WHERE utilisateur_id = ? ORDER BY epinglee DESC, id DESC",
            (utilisateur_id,))]


def lire(utilisateur_id: int, conversation_id: int) -> list[dict]:
    with ouvrir() as c:
        _verifier(c, utilisateur_id, conversation_id)
        return [dict(l) for l in c.execute(
            "SELECT role, contenu FROM messages WHERE conversation_id = ? ORDER BY id", (conversation_id,))]


def renommer(utilisateur_id: int, conversation_id: int, titre: str) -> None:
    titre = " ".join(titre.split())
    if not titre:
        raise TitreInvalide(t("Le titre ne peut pas être vide."))
    if len(titre) > LONGUEUR_TITRE:
        raise TitreInvalide(t("Le titre ne doit pas dépasser {n} caractères.", n=LONGUEUR_TITRE))
    with ouvrir() as c:
        _verifier(c, utilisateur_id, conversation_id)
        c.execute("UPDATE conversations SET titre = ? WHERE id = ?", (titre, conversation_id))


def epingler(utilisateur_id: int, conversation_id: int, epinglee: bool) -> None:
    with ouvrir() as c:
        _verifier(c, utilisateur_id, conversation_id)
        c.execute("UPDATE conversations SET epinglee = ? WHERE id = ?", (int(epinglee), conversation_id))


def supprimer(utilisateur_id: int, conversation_id: int) -> None:
    with ouvrir() as c:
        _verifier(c, utilisateur_id, conversation_id)
        c.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))   # messages : ON DELETE CASCADE
