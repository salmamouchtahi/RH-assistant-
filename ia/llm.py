"""Erreurs des fournisseurs, traduites en messages lisibles (partagé par l'agent et le RAG)."""
from contextlib import contextmanager

import openai


class ErreurLLM(Exception):
    """Problème du fournisseur. Le message peut être montré à l'utilisateur."""


@contextmanager
def erreurs_traduites():
    try:
        yield
    except openai.RateLimitError:
        raise ErreurLLM("Quota atteint ou modèle saturé. Réessayez plus tard.") from None
    except openai.AuthenticationError:
        raise ErreurLLM("Clé API refusée. Vérifiez le fichier .env.") from None
    except openai.OpenAIError as erreur:
        code = getattr(erreur, "status_code", None)
        detail = {402: "crédits insuffisants chez le fournisseur", 404: "modèle introuvable"}.get(
            code, type(erreur).__name__)
        raise ErreurLLM(f"Le modèle ne répond pas ({detail}).") from erreur
