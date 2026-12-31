"""Petites fonctions d'affichage communes aux pages congés, équipe et réclamations."""
import textwrap
from datetime import datetime

import streamlit as st

from comptes.autorisations import verifier_acces
from interface import theme

SECTIONS_DEMANDES = ["Congés", "Réclamations", "Frais et télétravail"]
SECTIONS_DOCUMENTS = ["Documents et FAQ", "Fiches de paie"]
SECTIONS_RH = ["Dossiers des employés", "Demandes de congé", "Calendrier des équipes", "Réclamations"]


def jour(texte: str | None) -> str:
    return datetime.fromisoformat(texte).strftime("%d/%m/%Y") if texte else ""


def heure(texte: str | None) -> str:
    """La base enregistre l'heure UTC ; on affiche l'heure locale."""
    return datetime.fromisoformat(texte + "+00:00").astimezone().strftime("%d/%m/%Y à %H:%M") if texte else ""


def periode(d: dict) -> str:
    return f"{d['type']}, du {jour(d['date_debut'])} au {jour(d['date_fin'])}"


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
    """Rectangles à la place des boutons radio. Le choix est dans st.session_state[cle], modifiable au clic d'un raccourci."""
    if st.session_state.get(cle) not in options:
        st.session_state[cle] = options[0]
    with st.container(key=f"onglets_{cle}"):
        for i, (colonne, option) in enumerate(zip(st.columns(len(options)), options)):
            nombre = (compteurs or {}).get(option)
            colonne.button(f"{option} ({nombre})" if nombre else option, key=f"{cle}_{i}", on_click=st.session_state.update,
                           args=({cle: option},), type="primary" if option == st.session_state[cle] else "secondary")
    return st.session_state[cle]


def _ouvrir_dossier(utilisateur: dict, employe_id: int) -> None:
    verifier_acces(utilisateur, employe_id, "consultation_dossier")      # une ligne de journal par clic
    st.session_state.update(page="Espace RH", section_rh=SECTIONS_RH[0], dossier_id=employe_id)


def bouton_dossier(utilisateur: dict, employe_id: int, texte: str, cle: str) -> None:
    """Le nom d'un employé mène à son profil complet. Pour le service RH."""
    st.button(texte, key=cle, icon=":material/person:", on_click=_ouvrir_dossier, args=(utilisateur, employe_id))
