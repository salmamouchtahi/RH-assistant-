"""Conversations enregistrées. Chaque fonction exige utilisateur_id et filtre dessus."""
from donnees.base_donnees import ouvrir
from langues import t

JOURS_CONSERVATION = 90   # règle de corpus/protection_donnees.md


class ConversationIntrouvable(Exception):
    """Même erreur si la conversation n'existe pas ou appartient à quelqu'un d'autre."""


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
    """Conversations de l'utilisateur, de la plus récente à la plus ancienne. Supprime les trop vieilles."""
    with ouvrir() as c:
        c.execute("DELETE FROM conversations WHERE cree_le < datetime('now', ?)", (f"-{JOURS_CONSERVATION} days",))
        return [dict(l) for l in c.execute(
            "SELECT id, titre FROM conversations WHERE utilisateur_id = ? ORDER BY id DESC", (utilisateur_id,))]


def lire(utilisateur_id: int, conversation_id: int) -> list[dict]:
    with ouvrir() as c:
        _verifier(c, utilisateur_id, conversation_id)
        return [dict(l) for l in c.execute(
            "SELECT role, contenu FROM messages WHERE conversation_id = ? ORDER BY id", (conversation_id,))]


def supprimer(utilisateur_id: int, conversation_id: int) -> None:
    with ouvrir() as c:
        _verifier(c, utilisateur_id, conversation_id)
        c.execute("DELETE FROM conversations WHERE id = ?", (conversation_id,))   # messages : ON DELETE CASCADE
