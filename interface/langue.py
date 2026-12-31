"""Choix de la langue. Elle est gardée dans l'adresse de la page (?langue=ar) : elle survit à la déconnexion et au rechargement."""
import streamlit as st
from streamlit.runtime.scriptrunner import get_script_run_ctx

import langues
from langues import LANGUES, t

PARAMETRE, CLE = "langue", "choix_langue"


def _langue_de_la_page() -> str:
    if get_script_run_ctx(suppress_warning=True) is None:      # hors de Streamlit
        return langues.DEFAUT
    return st.query_params.get(PARAMETRE, langues.DEFAUT)


langues.definir_source(_langue_de_la_page)


def _changer() -> None:
    st.query_params[PARAMETRE] = st.session_state[CLE]


def choix_langue() -> None:
    """Chaque langue est écrite dans sa propre langue : on la reconnaît même perdu dans une autre."""
    st.session_state[CLE] = langues.courante()
    st.selectbox(t("Langue"), list(LANGUES), format_func=LANGUES.get, key=CLE, on_change=_changer,
                 label_visibility="collapsed")
