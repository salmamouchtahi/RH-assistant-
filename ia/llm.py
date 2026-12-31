"""Erreurs des fournisseurs, traduites en messages lisibles (partagé par l'agent et le RAG)."""
from contextlib import contextmanager

import openai
from langues import t


class ErreurLLM(Exception):
    """Problème du fournisseur. Le message peut être montré à l'utilisateur."""


@contextmanager
def erreurs_traduites():
    try:
        yield
    except openai.RateLimitError:
        raise ErreurLLM(t("Quota atteint ou modèle saturé. Réessayez plus tard.")) from None
    except openai.AuthenticationError:
        raise ErreurLLM(t("Clé API refusée. Vérifiez le fichier .env.")) from None
    except openai.OpenAIError as erreur:
        code = getattr(erreur, "status_code", None)
        detail = {402: "crédits insuffisants chez le fournisseur", 404: "modèle introuvable"}.get(
            code)
        raise ErreurLLM(t("Le modèle ne répond pas ({detail}).",
                          detail=t(detail) if detail else type(erreur).__name__)) from erreur
