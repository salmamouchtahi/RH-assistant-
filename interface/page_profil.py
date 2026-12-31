"""« Profil » : informations de l'employé et dernières activités."""
from html import escape

import streamlit as st

from donnees import base_donnees as bd
from interface import theme
from interface.affichage import heure
from interface.page_dossier import bloc_carriere, carte_profil
from metier import activites
from langues import t


def page_profil(utilisateur: dict) -> None:
    p = bd.lire_employe(utilisateur["employe_id"])
    gauche, droite = st.columns(2, gap="medium")
    with gauche, st.container(key="profil"):
        st.subheader(t("Mon profil"))
        carte_profil(p)
        st.caption(t("Pour modifier une information, adressez-vous au service RH."))
    with droite, st.container(key="historique"):
        st.subheader(t("Mon historique"))
        liste = activites.dernieres(utilisateur)
        st.markdown('<ol class="arg-frise">' + "".join(
            f"<li><b>{escape(a['texte'])}</b><br>{heure(a['quand'])}</li>" for a in liste) + "</ol>"
            if liste else t("Aucune activité."), unsafe_allow_html=True)
    with st.expander(t("Évaluations et formations")):
        bloc_carriere(utilisateur["employe_id"])
