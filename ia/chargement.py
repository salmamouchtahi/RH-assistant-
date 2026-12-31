"""Prépare le moteur de recherche documentaire pour le chat et le terminal."""
import config
from ia.decoupage import decouper_corpus
from ia.rag import CORPUS, ErreurIndex, Index
from ia.recherche import MODES, Moteur, charger_reranker
from langues import t


class DocumentsIndisponibles(Exception):
    """L'assistant peut continuer sans les documents, avec les outils SQL seulement."""


def charger_moteur() -> Moteur:
    if config.MODE_RECHERCHE not in MODES:
        raise DocumentsIndisponibles(t("MODE_RECHERCHE doit valoir : {modes}.", modes=", ".join(MODES)))
    try:
        index = Index.charger(config.MODELE_EMBEDDING, decouper_corpus(CORPUS))
        client = config.creer_client(config.FOURNISSEUR_EMBEDDING)
        reranker = charger_reranker(config.MODELE_RERANKER) if config.MODE_RECHERCHE == "reranking" else None
    except ImportError:
        raise DocumentsIndisponibles(t("Reranker absent : python -m pip install -r requirements-reranker.txt")) from None
    except (ErreurIndex, config.ErreurConfiguration) as erreur:
        raise DocumentsIndisponibles(str(erreur)) from None
    return Moteur(index, client, reranker)
