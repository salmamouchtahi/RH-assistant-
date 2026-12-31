"""Documents PDF aux couleurs de l'entreprise : politiques RH et fiches de paie. Rien n'est écrit sur le disque."""
import re
from functools import lru_cache
from io import BytesIO
from xml.sax.saxutils import escape

from reportlab.lib.colors import HexColor, white
from reportlab.lib.pagesizes import A4
from reportlab.lib.styles import ParagraphStyle
from reportlab.lib.units import mm
from reportlab.platypus import KeepTogether, Paragraph, SimpleDocTemplate, Spacer, Table, TableStyle

from config import ENTREPRISE

BLEU, ROSE, ENCRE, GRIS = map(HexColor, ("#1F3FA8", "#D9366A", "#14213D", "#D5DBE5"))
TITRE = ParagraphStyle("titre", fontName="Helvetica-Bold", fontSize=20, leading=25, textColor=BLEU, spaceAfter=4 * mm)
SECTION = ParagraphStyle("section", fontName="Helvetica-Bold", fontSize=12.5, leading=16, textColor=BLEU,
                         spaceBefore=5 * mm, spaceAfter=1.5 * mm)
TEXTE = ParagraphStyle("texte", fontName="Helvetica", fontSize=11, leading=15.5, textColor=ENCRE)
MARGE = 20 * mm


def _page(titre: str):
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
        c.setFont("Helvetica", 9)
        c.drawString(MARGE, 10 * mm, "Entreprise fictive, document de démonstration")
        c.drawRightString(largeur - MARGE, 10 * mm, f"Page {doc.page}")
        c.restoreState()
    return dessiner


def _construire(titre: str, contenu: list) -> bytes:
    tampon = BytesIO()
    dessin = _page(titre)
    SimpleDocTemplate(tampon, pagesize=A4, leftMargin=MARGE, rightMargin=MARGE, topMargin=27 * mm, bottomMargin=22 * mm,
                      invariant=1).build(contenu, onFirstPage=dessin, onLaterPages=dessin)
    return tampon.getvalue()


@lru_cache(maxsize=64)
def politique(titre: str, texte: str) -> bytes:
    """Document de corpus/ : un titre « # », puis des sections « ## »."""
    entete, *sections = re.split(r"^## ", texte, flags=re.M)
    version = re.search(r"\((version \d+)\)", entete)
    contenu = [Paragraph(escape(titre), TITRE)]
    if version:
        contenu.append(Paragraph(escape(version[1].capitalize()), TEXTE))
    for section in sections:
        nom, _, corps = section.partition("\n")
        paragraphes = [Paragraph(escape(" ".join(p.split())), TEXTE) for p in corps.split("\n\n") if p.strip()]
        contenu.append(KeepTogether([Paragraph(escape(nom.strip()), SECTION), *paragraphes]))
    return _construire(titre, contenu)


def _montant(valeur: float) -> str:
    return f"{valeur:,.2f} DH".replace(",", " ").replace(".", ",")


def fiche_paie(profil: dict, fiche: dict) -> bytes:
    """Les montants viennent de la base : rien n'est recalculé ici."""
    lignes = [["Libellé", "Gain", "Retenue"]] + [
        [l["libelle"], _montant(l["montant"]) if l["sens"] == "gain" else "", _montant(l["montant"]) if l["sens"] == "retenue" else ""]
        for l in fiche["lignes"]] + [["Total", _montant(fiche["salaire_brut"]), _montant(fiche["retenues"])],
                                     ["Salaire net", _montant(fiche["salaire_net"]), ""]]
    tableau = Table(lignes, colWidths=[86 * mm, 42 * mm, 42 * mm], rowHeights=9 * mm)
    tableau.setStyle(TableStyle([
        ("FONT", (0, 0), (-1, -1), "Helvetica", 11), ("FONT", (0, 0), (-1, 0), "Helvetica-Bold", 11),
        ("FONT", (0, -2), (-1, -1), "Helvetica-Bold", 11), ("TEXTCOLOR", (0, 1), (-1, -1), ENCRE),
        ("BACKGROUND", (0, 0), (-1, 0), BLEU), ("TEXTCOLOR", (0, 0), (-1, 0), white), ("ALIGN", (1, 0), (-1, -1), "RIGHT"),
        ("VALIGN", (0, 0), (-1, -1), "MIDDLE"), ("LINEBELOW", (0, 1), (-1, -1), 0.5, GRIS),
        ("BACKGROUND", (0, -1), (-1, -1), HexColor("#E1E8F8"))]))
    infos = f"{profil['nom']}, {profil['poste']}<br/>Matricule {profil['matricule']}, {profil['departement']}<br/>" \
            f"Payé le {'/'.join(reversed(fiche['date_paiement'].split('-')))}"
    titre = f"Fiche de paie {fiche['mois'][5:]}/{fiche['mois'][:4]}"
    return _construire(titre, [Paragraph(titre, TITRE), Paragraph(infos, TEXTE), Spacer(1, 8 * mm), tableau])
