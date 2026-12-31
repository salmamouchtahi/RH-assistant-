"""Page de connexion. Les contrôles sont dans comptes/authentification.py."""
import streamlit as st

from comptes.authentification import ErreurAuthentification, connecter
from interface import theme


def page_connexion() -> None:
    theme.fond_connexion()
    with st.container(key="connexion_carte"):
        gauche, droite = st.columns([1, 1.15], gap="large", vertical_alignment="center")
        with gauche:
            theme.panneau_connexion()
        with droite:
            _connexion()
            st.caption("Entreprise fictive, créée pour ce projet.")


def _connexion() -> None:
    st.subheader("Connectez-vous à votre compte")
    with st.form("connexion"):
        email = st.text_input("Email professionnel", key="c_email", placeholder="prenom.nom@argane.example")
        mot_de_passe = st.text_input("Mot de passe", type="password", key="c_mdp")
        if st.form_submit_button("Se connecter", type="primary", width="stretch"):
            try:
                # Seul l'identifiant est gardé en session, jamais le mot de passe ni le rôle.
                st.session_state["utilisateur_id"] = connecter(email, mot_de_passe)
                st.rerun()
            except ErreurAuthentification as erreur:
                st.error(str(erreur))
    st.caption("Pas de compte ou mot de passe oublié ? Contactez le service RH.")

