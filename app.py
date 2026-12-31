"""Point d'entrée de l'interface. Lancer avec : python -m streamlit run app.py"""
import streamlit as st

from comptes.authentification import charger_utilisateur
from comptes.autorisations import AccesRefuse
from donnees import base_donnees as bd
from donnees.migrations import migrer
from interface import langue, theme      # langue : branche le choix de l'utilisateur sur t()
from interface.navigation import entete, menu
from interface.page_accueil import page_accueil
from interface.page_chat import page_chat
from interface.page_connexion import page_connexion
from interface.page_demandes import page_demandes
from interface.page_documents import page_documents
from interface.page_equipe import page_equipe
from interface.page_profil import page_profil
from interface.page_rh import page_rh
from langues import t

PAGES = {"Accueil": page_accueil, "Mon assistant RH": page_chat,
         "Mes demandes": page_demandes, "Mes documents": page_documents, "Profil": page_profil,
         "Mon équipe": page_equipe, "Espace RH": page_rh}

st.set_page_config(page_title=t("Assistant RH"), page_icon="💊", layout="wide")
theme.appliquer()


def main() -> None:
    if not bd.CHEMIN_BASE.exists():
        st.error(t("Base absente. Lancez d'abord : python -m donnees.initialiser_base"))
        return
    migrer()      # une base plus ancienne est complétée, rien n'est supprimé
    if "utilisateur_id" not in st.session_state:
        page_connexion()
        return

    # Compte relu à chaque action : une désactivation ou un changement de rôle agit tout de suite.
    utilisateur = charger_utilisateur(st.session_state["utilisateur_id"])
    if utilisateur is None:
        st.session_state.clear()
        st.rerun()

    page = menu(utilisateur)
    entete(utilisateur, page)
    try:
        PAGES[page](utilisateur)
    except AccesRefuse as erreur:
        st.error(str(erreur))


main()
