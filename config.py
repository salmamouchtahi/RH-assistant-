"""Choix des fournisseurs : un pour le LLM, un pour les embeddings (souvent le même).

OpenRouter et Gemini acceptent tous deux le format OpenAI : seuls base_url,
la clé et le nom du modèle changent (séance 5, § 7.2).
"""
import os
from pathlib import Path
from langues import t

ENTREPRISE = "Laboratoires Argane"      # fictive ; les documents de corpus/ portent le même nom

FOURNISSEURS = {
    "openrouter": {
        "base_url": "https://openrouter.ai/api/v1",
        "cle": "OPENROUTER_API_KEY",
        # Choisit un modèle gratuit au hasard : pratique pour essayer.
        # Pour des résultats comparables (étapes 5 et 7), fixez un modèle dans .env.
        "modele": "openrouter/free",
        "embedding": "baai/bge-m3",          # multilingue ; payant, mais très peu cher
        "audio": "elevenlabs/scribe-v3",     # questions dictées ; comprend la darija ; payant (environ 0,003 $ la minute)
    },
    "gemini": {
        "base_url": "https://generativelanguage.googleapis.com/v1beta/openai/",
        "cle": "GEMINI_API_KEY",
        "modele": "gemini-3.8-flash",
        "embedding": "gemini-embedding-001",
        "audio": "gemini-3.8-flash",
    },
}


class ErreurConfiguration(Exception):
    pass


def _charger_env(chemin: Path) -> None:
    """Lit les lignes NOM=valeur de .env, sans écraser les variables déjà définies."""
    if not chemin.exists():
        return
    for ligne in chemin.read_text(encoding="utf-8-sig").splitlines():
        nom, separateur, valeur = ligne.strip().partition("=")
        if separateur and not nom.startswith("#") and valeur.strip():
            os.environ.setdefault(nom.strip(), valeur.strip().strip("\"'"))


_charger_env(Path(__file__).parent / ".env")

FOURNISSEUR = os.environ.get("FOURNISSEUR", "openrouter").lower()
FOURNISSEUR_EMBEDDING = os.environ.get("FOURNISSEUR_EMBEDDING", FOURNISSEUR).lower()
FOURNISSEUR_AUDIO = os.environ.get("FOURNISSEUR_AUDIO", FOURNISSEUR).lower()
for _nom in (FOURNISSEUR, FOURNISSEUR_EMBEDDING, FOURNISSEUR_AUDIO):
    if _nom not in FOURNISSEURS:
        raise ErreurConfiguration(t("Fournisseur inconnu : {nom}. Choix : {fournisseurs}.",
                                    nom=_nom, fournisseurs=" ou ".join(FOURNISSEURS)))
MODELE = os.environ.get("MODELE") or FOURNISSEURS[FOURNISSEUR]["modele"]
MODELE_EMBEDDING = os.environ.get("MODELE_EMBEDDING") or FOURNISSEURS[FOURNISSEUR_EMBEDDING]["embedding"]
MODELE_AUDIO = os.environ.get("MODELE_AUDIO") or FOURNISSEURS[FOURNISSEUR_AUDIO]["audio"]

# Cross-encodeur local (étape 5). Plus léger : cross-encoder/mmarco-mMiniLMv2-L12-H384-v1
MODELE_RERANKER = os.environ.get("MODELE_RERANKER") or "BAAI/bge-reranker-v2-m3"
# Méthode utilisée par l'assistant : à choisir d'après evaluer_recherche.py
MODE_RECHERCHE = os.environ.get("MODE_RECHERCHE", "embeddings").lower()


def creer_client(fournisseur: str = FOURNISSEUR):
    reglages = FOURNISSEURS[fournisseur]
    cle = os.environ.get(reglages["cle"])
    if not cle:
        raise ErreurConfiguration(t("Clé absente : ajoutez {cle} dans le fichier .env.", cle=reglages["cle"]))

    from openai import OpenAI  # importé ici : les étapes 1 et 2 n'en ont pas besoin
    return OpenAI(base_url=reglages["base_url"], api_key=cle, timeout=60)


def reglages_juge() -> tuple[str, str]:
    """(fournisseur, modèle) du LLM juge. Il doit être différent du générateur (séance 6, § 9.3)."""
    fournisseur = os.environ.get("FOURNISSEUR_JUGE", FOURNISSEUR).lower()
    if fournisseur not in FOURNISSEURS:
        raise ErreurConfiguration(t("Fournisseur inconnu : {fournisseur}. Choix : {fournisseurs}.",
                                    fournisseur=fournisseur, fournisseurs=" ou ".join(FOURNISSEURS)))
    modele = os.environ.get("MODELE_JUGE") or FOURNISSEURS[fournisseur]["modele"]

    def nom_court(m: str) -> str:            # « google/gemini-x:free » et « gemini-x » : même modèle
        return m.split("/")[-1].removesuffix(":free")

    if nom_court(modele) == nom_court(MODELE):
        raise ErreurConfiguration(t("Le juge et le générateur sont le même modèle : il jugerait ses propres réponses. "
                                    "Définissez MODELE_JUGE (et FOURNISSEUR_JUGE) dans .env."))
    return fournisseur, modele
