"""Découpage des documents en chunks : par structure, puis récursif si besoin (séance 5, chapitres 8 et 9)."""
import re
import unicodedata
from pathlib import Path

from pydantic import BaseModel, ConfigDict

MAX_MOTS = 150


class Chunk(BaseModel):
    model_config = ConfigDict(extra="forbid")
    id: str        # "conges_annuels#report-des-jours-non-pris"
    source: str    # "conges_annuels.md"
    section: str   # "Report des jours non pris"
    texte: str     # titre du document + titre de la section + contenu


def slug(titre: str) -> str:
    sans_accents = unicodedata.normalize("NFKD", titre).encode("ascii", "ignore").decode()
    return re.sub(r"[^a-z0-9]+", "-", sans_accents.lower()).strip("-")


def decouper_recursif(texte: str, max_mots: int = MAX_MOTS, separateurs=("\n\n", ". ", " ")) -> list[str]:
    """Coupe aux paragraphes, puis aux phrases, puis aux mots, en regroupant tant que ça tient."""
    if len(texte.split()) <= max_mots:
        return [texte]
    separateur, suivants = separateurs[0], separateurs[1:]
    morceaux, courant = [], ""
    for partie in texte.split(separateur):
        candidat = courant + separateur + partie if courant else partie
        if len(candidat.split()) <= max_mots:
            courant = candidat
            continue
        if courant:
            morceaux.append(courant)
        if len(partie.split()) > max_mots:
            morceaux.extend(decouper_recursif(partie, max_mots, suivants))
            courant = ""
        else:
            courant = partie
    if courant:
        morceaux.append(courant)
    return morceaux


def decouper_markdown(chemin: Path) -> list[Chunk]:
    """Une section ## = un chunk. Une section trop longue donne plusieurs chunks."""
    texte = chemin.read_text(encoding="utf-8")
    # « Politique des congés annuels — Laboratoires Argane (version 2026) » -> avant le tiret :
    # la fin est identique partout, elle rendrait les vecteurs artificiellement proches.
    titre = re.search(r"^# (.+)$", texte, flags=re.M).group(1).split(" — ")[0].strip()
    chunks = []
    for bloc in re.split(r"^## ", texte, flags=re.M)[1:]:
        section, _, contenu = bloc.partition("\n")
        section = section.strip()
        for n, morceau in enumerate(decouper_recursif(contenu.strip()), start=1):
            chunks.append(Chunk(
                id=f"{chemin.stem}#{slug(section)}" + (f"-{n}" if n > 1 else ""),
                source=chemin.name, section=section,
                texte=f"{titre} — {section}\n{morceau}"))
    return chunks


def decouper_corpus(dossier: Path) -> list[Chunk]:
    return [c for f in sorted(dossier.glob("*.md")) for c in decouper_markdown(f)]
