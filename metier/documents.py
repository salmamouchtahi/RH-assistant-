"""Documents RH consultables par tous, et questions fréquentes. Les réponses sont le texte des documents."""
from functools import lru_cache

from donnees.base_donnees import DOSSIER
from langues import DEFAUT, LANGUES, courante

CORPUS = DOSSIER / "corpus"
FAQ = [  # question, document, section : la réponse n'est jamais recopiée, elle suit le document
    ("Comment demander un congé ?", "conges_annuels", "Délai pour déposer une demande"),
    ("Combien de jours de congé ai-je par an ?", "conges_annuels", "Nombre de jours de congé annuel"),
    ("Comment annuler un congé ?", "conges_annuels", "Modifier ou annuler un congé"),
    ("Quand mon salaire est-il versé ?", "remuneration_paie", "Date de versement du salaire"),
    ("Que faire si ma fiche de paie contient une erreur ?", "remuneration_paie", "Signaler une erreur de paie"),
    ("Qui prévenir si je suis malade ?", "maladie_accidents", "Prévenir en cas de maladie"),
    ("Combien de jours de télétravail par semaine ?", "teletravail", "Nombre de jours par semaine"),
    ("À qui signaler un harcèlement ?", "ethique_harcelement", "Effectuer un signalement"),
]


def lister() -> tuple[dict, ...]:
    """Code, titre (sans le nom de l'entreprise) et texte de chaque document, dans la langue de l'utilisateur."""
    return _lister(courante())


@lru_cache(maxsize=None)
def _lister(langue: str) -> tuple[dict, ...]:
    """corpus/ est la référence, et le seul dossier lu par l'assistant. Une traduction absente laisse le français."""
    documents = []
    for fichier in sorted(CORPUS.glob("*.md")):
        traduit = CORPUS / langue / fichier.name
        texte = (traduit if traduit.exists() else fichier).read_text(encoding="utf-8")
        titre = texte.splitlines()[0].removeprefix("# ").split(" — ")[0]
        documents.append({"code": fichier.stem, "titre": titre, "texte": texte})
    return tuple(sorted(documents, key=lambda d: d["titre"].replace("É", "E")))


def lire(code: str) -> dict | None:
    return next((d for d in lister() if d["code"] == code), None)


def _sections(texte: str) -> list[str]:
    return [l.removeprefix("## ").strip() for l in texte.splitlines() if l.startswith("## ")]


def titre_section(code: str, section: str) -> str:
    """Titre français d'une section -> même section dans la langue de l'utilisateur : les traductions gardent le même ordre."""
    francaises = _sections(next(d for d in _lister(DEFAUT) if d["code"] == code)["texte"])
    traduites = _sections(lire(code)["texte"])
    if section not in francaises or len(traduites) != len(francaises):
        return section
    return traduites[francaises.index(section)]


def section_francaise(code: str, titre: str) -> str | None:
    """Titre d'une section dans n'importe quelle langue -> son titre français. None si le document ne l'a pas."""
    francaises = _sections(next((d["texte"] for d in _lister(DEFAUT) if d["code"] == code), ""))
    for langue in LANGUES:
        traduites = _sections(next((d["texte"] for d in _lister(langue) if d["code"] == code), ""))
        if titre in traduites and len(traduites) == len(francaises):
            return francaises[traduites.index(titre)]
    return None


def reponse(code: str, section: str) -> str:
    """Contenu d'une section « ## » d'un document, désignée par son titre français."""
    _, _, suite = lire(code)["texte"].partition(f"\n## {titre_section(code, section)}\n")
    return suite.partition("\n## ")[0].strip()
