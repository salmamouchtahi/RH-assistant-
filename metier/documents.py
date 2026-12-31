"""Documents RH consultables par tous, et questions fréquentes. Les réponses sont le texte des documents."""
from functools import lru_cache

from donnees.base_donnees import DOSSIER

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


@lru_cache(maxsize=None)
def lister() -> tuple[dict, ...]:
    """Code, titre (sans le nom de l'entreprise) et texte de chaque document."""
    documents = []
    for fichier in sorted(CORPUS.glob("*.md")):
        texte = fichier.read_text(encoding="utf-8")
        titre = texte.splitlines()[0].removeprefix("# ").split(" — ")[0]
        documents.append({"code": fichier.stem, "titre": titre, "texte": texte})
    return tuple(sorted(documents, key=lambda d: d["titre"].replace("É", "E")))


def lire(code: str) -> dict | None:
    return next((d for d in lister() if d["code"] == code), None)


def reponse(code: str, section: str) -> str:
    """Contenu d'une section « ## » d'un document."""
    _, _, suite = lire(code)["texte"].partition(f"\n## {section}\n")
    return suite.partition("\n## ")[0].strip()
