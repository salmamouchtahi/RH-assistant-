"""Langues de l'application : français (langue de référence), anglais et arabe.

Le texte français écrit dans le code sert de clé : t("Bonjour") le renvoie tel quel en français, ou sa traduction de
langues/textes.py. Une traduction absente laisse le français : jamais d'erreur ni de texte vide.
La base, le journal et les codes restent en français : on traduit à l'affichage, jamais à l'écriture.
Aucun code Streamlit ici : l'interface indique la langue choisie avec definir_source().
"""
import re
from collections.abc import Callable, Iterable

from langues.textes import TEXTES

LANGUES = {"fr": "Français", "en": "English", "ar": "العربية"}
DEFAUT = "fr"
_RANG = {"en": 0, "ar": 1}      # place de la langue dans chaque ligne de TEXTES
_source: Callable[[], str] = lambda: DEFAUT


def definir_source(source: Callable[[], str]) -> None:
    """source : fonction qui renvoie la langue de l'utilisateur en cours. Sans elle (terminal, tests), c'est le français."""
    global _source
    _source = source


def courante() -> str:
    langue = _source()
    return langue if langue in LANGUES else DEFAUT


def de_droite_a_gauche() -> bool:
    return courante() == "ar"


def _forme_arabe(formes, n: int) -> str:
    """L'arabe distingue deux, quelques (3 à 10) et beaucoup."""
    if isinstance(formes, str):
        return formes
    return formes[0] if n == 2 else formes[1] if 3 <= n % 100 <= 10 else formes[2]


def _traduire(texte: str, n: int = 11) -> str:
    langue = courante()
    if langue == DEFAUT or texte not in TEXTES:
        return texte
    traduit = TEXTES[texte][_RANG[langue]]
    return _forme_arabe(traduit, n) if langue == "ar" else traduit


def t(texte: str, /, **valeurs) -> str:
    """Traduit un texte. Les valeurs remplacent les {noms} : t("Bonjour {nom}", nom="Sara")."""
    traduit = _traduire(texte)
    return traduit.format(**valeurs) if valeurs else traduit


def tn(singulier: str, pluriel: str, n: int, /, **valeurs) -> str:
    """Comme t(), avec l'accord selon {n}. « 0 jour » en français, « 0 days » en anglais."""
    seul = n <= 1 if courante() == "fr" else n == 1
    return _traduire(singulier if seul else pluriel, n).format(n=n, **valeurs)


def retraduire(texte: str, modeles: Iterable[str]) -> str:
    """Traduit un texte français déjà enregistré dans la base, à partir des modèles qui ont servi à l'écrire.

    « Demande approuvée : Mariage du ... » suit « Demande approuvée : {type} du {debut} au {fin} » : le modèle est
    traduit, puis ses valeurs connues (le type de congé). Sans modèle correspondant, le texte reste en français.
    """
    if courante() == DEFAUT:
        return texte
    for modele in modeles:
        motif = "".join(f"(?P<{m[1:-1]}>.+?)" if m.startswith("{") else re.escape(m)
                        for m in re.split(r"(\{\w+\})", modele))
        trouve = re.fullmatch(motif, texte)
        if trouve:
            return t(modele, **{nom: t(valeur) for nom, valeur in trouve.groupdict().items()})
    return texte
