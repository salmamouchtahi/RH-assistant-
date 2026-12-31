"""Cloche de la barre du haut. Un clic ouvre l'élément concerné sur la bonne page."""
import streamlit as st

from metier import notifications
from interface.affichage import SECTIONS_DEMANDES, SECTIONS_RH
from interface.page_conges import ouvrir_demande_rh
from interface.page_reclamations import ouvrir_reclamation_rh
from langues import retraduire, t


def _aller(page: str, **etat) -> None:
    st.session_state["page"] = page
    for cle, valeur in etat.items():
        st.session_state[cle] = valeur


def _suivre(utilisateur: dict, n: dict) -> None:
    """Exécuté au clic, avant l'affichage : on peut donc encore changer de page."""
    notifications.marquer_lue(utilisateur, n["id"])
    if n["type"] in ("decision", "annulation_decision"):
        _aller("Mes demandes", section_demandes=SECTIONS_DEMANDES[0], conge_suivi=n["conge_id"])
    elif n["type"] == "reclamation_reponse":
        _aller("Mes demandes", section_demandes=SECTIONS_DEMANDES[1], ma_reclamation=n["reclamation_id"])
    elif n["type"] == "annulation_responsable":
        _aller("Mon équipe")
    elif n["type"] == "reclamation_rh":
        _aller("Espace RH", section_rh=SECTIONS_RH[3])
        ouvrir_reclamation_rh(utilisateur, n["reclamation_id"])
    else:
        _aller("Espace RH", section_rh=SECTIONS_RH[1])
        if n["type"] != "annulation_rh":             # l'annulation à traiter est déjà en haut de la section
            ouvrir_demande_rh(utilisateur, n["conge_id"])


def cloche(utilisateur: dict) -> None:
    non_lues = notifications.lister_non_lues(utilisateur)
    # Une clé différente s'il y a du nouveau : theme.py n'anime la cloche que dans ce cas.
    with st.container(key="cloche_active" if non_lues else "cloche"), \
            st.popover(f":material/notifications: {len(non_lues) or ''}", help=t("Notifications")):
        _liste(utilisateur, non_lues)


def _liste(utilisateur: dict, non_lues: list[dict]) -> None:
    if not non_lues:
        st.write(t("Aucune nouvelle notification."))
        return
    for n in non_lues[:5]:
        st.button(retraduire(n["message"], notifications.MODELES), key=f"notification_{n['id']}", on_click=_suivre, args=(utilisateur, n))
    if len(non_lues) > 5:
        st.caption(t("et {n} autre(s)", n=len(non_lues) - 5))
    st.button(t("Tout marquer comme lu"), key="notifications_lues", on_click=notifications.marquer_toutes_lues,
              args=(utilisateur,))
