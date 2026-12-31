"""« Espace RH » : dossiers, demandes de congé, calendrier et réclamations."""
import streamlit as st

from comptes.autorisations import lister_employes
from interface.affichage import SECTIONS_RH, bouton_dossier, onglets
from interface.page_conges import demandes_rh
from interface.page_dossier import afficher_dossier
from interface.page_equipe import calendriers_rh
from interface.page_reclamations import reclamations_rh
from metier import reclamations, validation_conges


def page_rh(utilisateur: dict) -> None:
    a_traiter = {SECTIONS_RH[1]: len(validation_conges.lister_en_attente(utilisateur)),
                 SECTIONS_RH[3]: len(reclamations.lister(utilisateur))}
    section = onglets(SECTIONS_RH, "section_rh", a_traiter)
    dict(zip(SECTIONS_RH, (_dossiers, demandes_rh, calendriers_rh, reclamations_rh)))[section](utilisateur)


def _dossiers(utilisateur: dict) -> None:
    """Annuaire : un clic sur un nom ouvre le profil et le dossier de l'employé."""
    if "dossier_id" in st.session_state:
        st.button("Retour à la liste", key="dossier_fermer", icon=":material/arrow_back:",
                  on_click=st.session_state.pop, args=("dossier_id", None))
        afficher_dossier(utilisateur, st.session_state["dossier_id"])
        return
    cherche = st.text_input("Chercher un employé", key="chercher_employe", placeholder="Nom, matricule, poste ou service")
    mots = cherche.lower().split()
    trouves = [e for e in lister_employes(utilisateur)
               if all(m in f"{e['nom']} {e['matricule']} {e['poste']} {e['departement']}".lower() for m in mots)]
    st.caption(f"{len(trouves)} employé(s). Cliquez sur un nom pour ouvrir son profil.")
    for debut in range(0, len(trouves), 3):
        for colonne, e in zip(st.columns(3), trouves[debut:debut + 3]):
            with colonne, st.container(key=f"fiche_{e['id']}"):
                bouton_dossier(utilisateur, e["id"], e["nom"], f"employe_{e['id']}")
                st.caption(f"{e['poste']}, {e['departement']}" + (" (sorti)" if e["statut"] == "sorti" else ""))
