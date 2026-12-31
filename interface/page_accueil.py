"""Accueil : question à l'assistant, rappels du jour et démarches."""
from html import escape

import streamlit as st

from donnees import base_donnees as bd
from interface import theme
from interface.navigation import ACTIONS, aller, bouton_action
from metier import conges, rappels, reclamations, validation_conges
from langues import t

OUVRIR = {  # genre de rappel : page et état à préparer
    "equipe": ("Mon équipe", {}), "rh_conges": ("Espace RH", {"section_rh": "Demandes de congé"}),
    "rh_reclamations": ("Espace RH", {"section_rh": "Réclamations"}),
    **dict.fromkeys(("justificatif", "solde", "conge"), ("Mes demandes", {"section_demandes": "Congés"})),
}


def page_accueil(utilisateur: dict) -> None:
    """La question d'abord, puis ce qui attend l'employé, puis les démarches courantes."""
    with st.container(key="accueil_tete"):
        gauche, droite = st.columns([1.6, 1], gap="large", vertical_alignment="center")
        with gauche:
            _poser_question(utilisateur)
        with droite:
            annee = conges.aujourd_hui().year
            solde = bd.lire_solde(utilisateur["employe_id"], annee)
            if solde:
                st.markdown("**" + t("Vos congés {annee}", annee=annee) + "**")
                st.markdown(theme.plaquette_html(solde), unsafe_allow_html=True)
    gauche, droite = st.columns([1.8, 1], gap="medium")
    with gauche, st.container(key="ordonnance"):
        _ordonnance(utilisateur)
    with droite, st.container(key="rapides"):
        st.subheader(t("Mes démarches"))
        for i, action in enumerate(ACTIONS):
            bouton_action(action, f"rapide_{i}")


def _poser_question(utilisateur: dict) -> None:
    """Seule entrée de question de l'accueil : la réponse s'affiche dans « Mon assistant RH »."""
    st.markdown(f'<h2>{t("Bonjour {prenom}", prenom=escape(utilisateur["nom"].split()[0]))}</h2><p>'
                + t("Posez votre question : je réponds à partir de votre dossier et des documents de l'entreprise.") + "</p>",
                unsafe_allow_html=True)
    with st.form("question_accueil", clear_on_submit=True, border=False):
        champ, bouton = st.columns([3.2, 1], vertical_alignment="bottom")
        question = champ.text_input(t("Votre question"), key="recherche", placeholder=t("Combien de jours pour un mariage ?"))
        with bouton:
            envoyer = st.form_submit_button(t("Demander"), type="primary", width="stretch")
    if envoyer and question.strip():
        aller("Mon assistant RH", {"question_rapide": question.strip()})
        st.rerun()


def _ordonnance(utilisateur: dict) -> None:
    """Rappels du jour. Ceux qui demandent une action sont des boutons."""
    st.subheader(t("Votre ordonnance du jour"))
    liste = rappels.lister(utilisateur)[:5]
    if not liste:
        st.write(t("Rien à faire aujourd'hui."))
    for i, r in enumerate(liste):
        texte, bouton = st.columns([4, 1], vertical_alignment="center")
        texte.markdown(f'<div class="arg-prise" style="--i:{i}"><b>{escape(r["texte"])}</b>'
                       f'<div class="arg-detail">{escape(r["detail"])}</div></div>', unsafe_allow_html=True)
        if r["genre"] in OUVRIR:
            bouton.button(t("Ouvrir"), key=f"ordo_{i}", on_click=aller, args=OUVRIR[r["genre"]])
    en_cours = {"Congés": sum(d["statut"] == "en_attente" for d in validation_conges.historique(utilisateur)),
                "Réclamations": sum(r["statut"] not in reclamations.CLOS for r in reclamations.mes_reclamations(utilisateur))}
    if any(en_cours.values()):
        section = next(s for s, n in en_cours.items() if n)
        st.button(t("Suivre mes demandes en cours ({n})",
                    n=sum(en_cours.values())), key="suivre", icon=":material/pending_actions:",
                  on_click=aller, args=("Mes demandes", {"section_demandes": section}))
