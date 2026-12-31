"""Documents PDF aux couleurs de l'entreprise : politiques RH et fiches de paie. Rien n'est écrit sur le disque.

reportlab écrit toujours de gauche à droite : en arabe, _ligne() lie les lettres et les remet dans l'ordre visuel, et
_paragraphe() coupe lui-même les lignes, car ce calcul se fait ligne par ligne.
"""
import re
from functools import lru_cache
from io import BytesIO
from pathlib import Path
from xml.sax.saxutils import escape

from arabic_reshaper import reshape
from bidi.algorithm import get_display
from reportlab.lib.colors import HexColor, white
from reportlab.lib.enums import TA_LEFT, TA_RIGHT
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.pdfbase import pdfmetrics
from reportlab.pdfbase.ttfonts import TTFont
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from config import ENTREPRISE
from langues import courante, de_droite_a_gauche, t

BLEU, ROSE, ENCRE, GRIS = map(HexColor, ("#1F3FA8", "#D9366A", "#14213D", "#D5DBE5"))
_POLICES = Path(__file__).parent / "polices"      # Amiri, licence libre OFL : les polices du PDF n'ont pas l'arabe
MARGE = 20 * mm
LARGEUR = A4[0] - 2 * MARGE


def _polices() -> tuple[str, str]:
    """Police normale et police grasse de la langue courante."""
    if not de_droite_a_gauche():
        return "Helvetica", "Helvetica-Bold"
    if "Amiri" not in pdfmetrics.getRegisteredFontNames():
        pdfmetrics.registerFont(TTFont("Amiri-Bold", _POLICES / "Amiri-Bold.ttf"))
        pdfmetrics.registerFont(TTFont("Amiri", _POLICES / "Amiri-Regular.ttf"))
    return "Amiri", "Amiri-Bold"


def _styles() -> dict[str, ParagraphStyle]:
    normale, grasse = _polices()
    cote = dict(alignment=TA_RIGHT if de_droite_a_gauche() else TA_LEFT)
    return {
        "titre": ParagraphStyle("titre", fontName=grasse, fontSize=20, leading=25, textColor=BLEU, spaceAfter=4 * mm, **cote),
        "section": ParagraphStyle("section", fontName=grasse, fontSize=12.5, leading=16, textColor=BLEU,
                                  spaceBefore=5 * mm, spaceAfter=1.5 * mm, **cote),
        "texte": ParagraphStyle("texte", fontName=normale, fontSize=11, leading=15.5, textColor=ENCRE, **cote)}


def _lier(texte: str) -> str:
    """Donne à chaque lettre arabe sa forme : isolée, initiale, médiane ou finale."""
    if not de_droite_a_gauche():
        return texte
    return reshape(texte)


def _ordonner(texte: str) -> str:
    """Ordre visuel d'une ligne déjà liée : les nombres et les mots latins restent de gauche à droite."""
    if not de_droite_a_gauche():
        return texte
    return get_display(texte, base_dir="R")


def _ligne(texte: str) -> str:
    return _ordonner(_lier(texte))


def _paragraphe(texte: str, style: ParagraphStyle) -> Paragraph:
    if not de_droite_a_gauche():
        return Paragraph(escape(texte).replace("\n", "<br/>"), style)
    lignes = []
    for bloc in texte.split("\n"):
        courante_ = ""
        for mot in _lier(bloc).split():
            essai = f"{courante_} {mot}".strip()
            if courante_ and pdfmetrics.stringWidth(essai, style.fontName, style.fontSize) > LARGEUR - 14:      # 14 : marges du cadre
                lignes.append(courante_)
                essai = mot
            courante_ = essai
        lignes.append(courante_)
    return Paragraph("<br/>".join(escape(_ordonner(l)) for l in lignes), style)


def _page(titre: str):
    normale, _ = _polices()

    def dessiner(c, doc) -> None:
        largeur, hauteur = A4
        c.saveState()
        c.setTitle(titre)
        c.setAuthor(ENTREPRISE)
        y = hauteur - 17 * mm
        c.setFillColor(BLEU)
        c.rect(0, y, largeur, 17 * mm, stroke=0, fill=1)
        for couleur, x in ((white, 158 * mm), (ROSE, 161 * mm)):       # la bande des boîtes de médicament
            c.setFillColor(couleur)
            trace = c.beginPath()
            trace.moveTo(x, y)
            trace.lineTo(x + 5 * mm, hauteur)
            trace.lineTo(largeur, hauteur)
            trace.lineTo(largeur, y)
            trace.close()
            c.drawPath(trace, stroke=0, fill=1)
        c.setFillColor(white)
        c.setFont("Helvetica-Bold", 13)
        c.drawString(MARGE, y + 6.3 * mm, ENTREPRISE)
        c.setStrokeColor(GRIS)
        c.line(MARGE, 15 * mm, largeur - MARGE, 15 * mm)
        c.setFillColor(ENCRE)
        c.setFont(normale, 9)
        mention, page = _ligne(t("Entreprise fictive, document de démonstration")), _ligne(t("Page {n}", n=doc.page))
        c.drawString(MARGE, 10 * mm, page if de_droite_a_gauche() else mention)
        c.drawRightString(largeur - MARGE, 10 * mm, mention if de_droite_a_gauche() else page)
        c.restoreState()
    return dessiner


def _construire(titre: str, contenu: list) -> bytes:
    tampon = BytesIO()
    dessin = _page(titre)
    SimpleDocTemplate(tampon, pagesize=A4, leftMargin=MARGE, rightMargin=MARGE, topMargin=27 * mm, bottomMargin=22 * mm,
                      invariant=1).build(contenu, onFirstPage=dessin, onLaterPages=dessin)
    return tampon.getvalue()


def politique(titre: str, texte: str) -> bytes:
    return _politique(titre, texte, courante())


@lru_cache(maxsize=64)
def _politique(titre: str, texte: str, langue: str) -> bytes:
    """langue distingue les versions gardées en mémoire. Document de corpus/ : un titre « # », puis des sections « ## »."""
    entete, *sections = re.split(r"^## ", texte, flags=re.M)
    version = re.search(r"\(([^()\d]+ \d+)\)", entete)
    styles = _styles()
    contenu = [_paragraphe(titre, styles["titre"])]
    if version:
        contenu.append(_paragraphe(version[1].capitalize(), styles["texte"]))
    for section in sections:
        nom, _, corps = section.partition("\n")
        paragraphes = [_paragraphe(" ".join(p.split()), styles["texte"]) for p in corps.split("\n\n") if p.strip()]
        contenu.append(KeepTogether([_paragraphe(nom.strip(), styles["section"]), *paragraphes]))
    return _construire(titre, contenu)


def _montant(valeur: float) -> str:
    texte = f"{valeur:,.2f}"
    return t("{montant} DH", montant=texte.replace(",", " ").replace(".", ",") if courante() == "fr" else texte)


def fiche_paie(profil: dict, fiche: dict) -> bytes:
    """Les montants viennent de la base : rien n'est recalculé ici."""
    arabe, (normale, grasse), styles = de_droite_a_gauche(), _polices(), _styles()
    lignes = [[t("Libellé"), t("Gain"), t("Retenue")]] + [
        [t(l["libelle"]), _montant(l["montant"]) if l["sens"] == "gain" else "", _montant(l["montant"]) if l["sens"] == "retenue" else ""]
        for l in fiche["lignes"]] + [[t("Total"), _montant(fiche["salaire_brut"]), _montant(fiche["retenues"])],
                                     [t("Salaire net"), _montant(fiche["salaire_net"]), ""]]
    largeurs, montants, libelle = [86 * mm, 42 * mm, 42 * mm], (1, 0), 0
    if arabe:      # le libellé passe à droite
        lignes = [[_ligne(texte) for texte in reversed(l)] for l in lignes]
        largeurs, montants, libelle = largeurs[::-1], (0, 0), 2
    tableau = Table(lignes, colWidths=largeurs, rowHeights=9 * mm)
    tableau.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, -1), normale, 11), ("FONT", (0, 0), (-1, 0), grasse, 11),
        ("FONT", (0, -2), (-1, -1), grasse, 11), ("TEXTCOLOR", (0, 1), (-1, -1), ENCRE),
        ("BACKGROUND", (0, 0), (-1, 0), BLEU), ("TEXTCOLOR", (0, 0), (-1, 0), white),
        ("ALIGN", montants, (-1, -1), "LEFT" if arabe else "RIGHT"),
        ("ALIGN", (libelle, 0), (libelle, -1), "RIGHT" if arabe else "LEFT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LINEBELOW", (0, 1), (-1, -1), 0.5, GRIS),
        ("BACKGROUND", (0, -1), (-1, -1), HexColor("#E1E8F8"))]))
    infos = "\n".join((t(", ").join((profil["nom"], t(profil["poste"]))),
                       t("Matricule {matricule}, {departement}",
                         matricule=profil["matricule"], departement=t(profil["departement"])),
                       t("Payé le {date}", date="/".join(reversed(fiche["date_paiement"].split("-"))))))
    titre = t("Fiche de paie {mois}", mois=f"{fiche['mois'][5:]}/{fiche['mois'][:4]}")
    return _construire(titre, [_paragraphe(titre, styles["titre"]), _paragraphe(infos, styles["texte"]), Spacer(1, 8 * mm), tableau])
