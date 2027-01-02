"""Petites fonctions d'affichage communes aux pages congés, équipe et réclamations."""
import re
import textwrap
from datetime import datetime

import streamlit as st

from comptes.autorisations import verifier_acces
from interface import theme
from langues import courante, de_droite_a_gauche, t

SECTIONS_DEMANDES = ["Congés", "Réclamations", "Frais et télétravail"]
SECTIONS_DOCUMENTS = ["Documents et FAQ", "Fiches de paie"]
SECTIONS_RH = ["Dossiers des employés", "Demandes de congé", "Calendrier des équipes", "Réclamations"]


def jour(texte: str | None) -> str:
    return datetime.fromisoformat(texte).strftime("%d/%m/%Y") if texte else ""


def heure(texte: str | None) -> str:
    """La base enregistre l'heure UTC ; on affiche l'heure locale."""
    if not texte:
        return ""
    local = datetime.fromisoformat(texte + "+00:00").astimezone()      # Windows refuse l'arabe dans strftime : t() reste en dehors
    return t("{date} à {heure}", date=local.strftime("%d/%m/%Y"), heure=local.strftime("%H:%M"))


def periode(d: dict) -> str:
    return t("{type}, du {debut} au {fin}", type=t(d["type"]), debut=jour(d["date_debut"]), fin=jour(d["date_fin"]))


def nombre(valeur: float) -> str:
    """1 234,56 en français. 1,234.56 ailleurs : un espace couperait le nombre en deux dans un texte arabe."""
    texte = f"{valeur:,.2f}"
    return texte.replace(",", " ").replace(".", ",") if courante() == "fr" else texte


_GROUPES = re.compile(r"(?<![\d.,])(?<!\d[ \u00a0\u202f])\d{1,3}(?:[ \u00a0\u202f]\d{3})+(?:[.,]\d{1,2})?(?!\d)")
_CHIFFRES = re.compile(r"\d+(?:[-/.,:]\d+)+")      # montants, dates et heures


def en_arabe(texte: str) -> bool:
    """Vrai si la plupart des lettres sont arabes."""
    arabes = len(re.findall(r"[\u0621-\u064a]", texte))
    return arabes > len(re.findall(r"[A-Za-zÀ-ÿ]", texte))


def lisible(texte: str) -> str:
    """Message de la discussion, prêt à afficher. Dans un texte arabe, « 12 581.89 » se lirait « 581.89 12 » :
    on écrit 12,581.89, comme nombre(), et on isole montants et dates pour que leurs parties ne s'inversent pas."""
    if not re.search(r"[\u0621-\u064a]", texte):
        return _GROUPES.sub(lambda m: re.sub(r"\s", "\u00a0", m[0]), texte)      # jamais coupé en fin de ligne

    def virgules(m: re.Match) -> str:
        entier, _, decimales = re.sub(r"\s", " ", m[0]).replace(",", ".").partition(".")
        return entier.replace(" ", ",") + ("." + decimales if decimales else "")
    return _CHIFFRES.sub(lambda m: f"\u2066{m[0]}\u2069", _GROUPES.sub(virgules, texte))


def afficher_lignes(lignes: list[dict]) -> None:
    """Tableau aux titres traduits. En arabe, la première colonne est à droite, sauf si le tableau est large :
    Streamlit l'ouvre toujours à gauche, les colonnes principales seraient cachées."""
    a_droite = de_droite_a_gauche() and lignes and len(lignes[0]) <= 5
    st.dataframe([{t(nom): valeur for nom, valeur in (reversed(l.items()) if a_droite else l.items())} for l in lignes],
                 hide_index=True)


def texte_libre(texte: str) -> None:
    """Texte saisi par un utilisateur : affiché tel quel, sans interpréter le Markdown."""
    st.text("\n".join(textwrap.fill(ligne, 80) for ligne in texte.splitlines()))


def annoncer(texte: str, tampon: str | None = None, favorable: bool = True) -> None:
    """Garde un message pour l'affichage qui suit st.rerun(). tampon : décision à frapper, ex. « Approuvée »."""
    st.session_state["annonce"] = (texte, tampon, favorable)


def afficher_annonce() -> None:
    if "annonce" in st.session_state:
        texte, tampon, favorable = st.session_state["annonce"]
        theme.tampon(tampon, favorable) if tampon else theme.envoye()
        st.success(texte)
        del st.session_state["annonce"]


def choisir(label: str, choix: dict[int, str], cle: str) -> int:
    if st.session_state.get(cle) not in choix:       # élément traité entre-temps : on oublie l'ancien choix
        st.session_state.pop(cle, None)
    return st.selectbox(label, list(choix), format_func=choix.get, key=cle)


def onglets(options: list[str], cle: str, compteurs: dict[str, int] | None = None) -> str:
    """Les options restent en français dans l'état : seul l'affichage est traduit.

    Rectangles à la place des boutons radio. Le choix est dans st.session_state[cle], modifiable au clic d'un raccourci."""
    if st.session_state.get(cle) not in options:
        st.session_state[cle] = options[0]
    with st.container(key=f"onglets_{cle}"):
        for i, (colonne, option) in enumerate(zip(st.columns(len(options)), options)):
            nombre = (compteurs or {}).get(option)
            colonne.button(f"{t(option)} ({nombre})" if nombre else t(option), key=f"{cle}_{i}", on_click=st.session_state.update,
                           args=({cle: option},), type="primary" if option == st.session_state[cle] else "secondary")
    return st.session_state[cle]


def _ouvrir_dossier(utilisateur: dict, employe_id: int) -> None:
    verifier_acces(utilisateur, employe_id, "consultation_dossier")      # une ligne de journal par clic
    st.session_state.update(page="Espace RH", section_rh=SECTIONS_RH[0], dossier_id=employe_id)


def bouton_dossier(utilisateur: dict, employe_id: int, texte: str, cle: str) -> None:
    """Le nom d'un employé mène à son profil complet. Pour le service RH."""
    st.button(texte, key=cle, icon=":material/person:", on_click=_ouvrir_dossier, args=(utilisateur, employe_id))
