"""Pages, menu latéral, en-tête et raccourcis. Tout changement de page passe par aller()."""
import streamlit as st

from config import ENTREPRISE
from donnees import base_donnees as bd
from interface import theme
from interface.langue import choix_langue
from interface.page_notifications import cloche
from interface.page_equipe import MOIS
from metier import conges
from metier.equipe import est_responsable
from langues import t

JOURS = ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi", "Samedi", "Dimanche"]

MENU = {  # page : icône
    "Accueil": "home", "Mon assistant RH": "smart_toy", "Mes demandes": "description",
    "Mes documents": "folder_open", "Profil": "person", "Mon équipe": "groups", "Espace RH": "admin_panel_settings",
}
GESTION = ("Mon équipe", "Espace RH")      # à part dans le menu : ces pages concernent les autres employés
ACTIONS = [  # texte, icône, page, état à préparer
    ("Voir mon solde de congés", "calendar_month", "Mes demandes", {"section_demandes": "Congés"}),
    ("Voir ma fiche de paie", "receipt_long", "Mes documents", {"section_documents": "Fiches de paie"}),
    ("Faire une demande de congé", "flight_takeoff", "Mes demandes",
     {"section_demandes": "Congés", "conge_saisie": True}),
    ("Lire les documents RH et la FAQ", "menu_book", "Mes documents", {"section_documents": "Documents et FAQ"}),
    ("Contacter le service RH", "support_agent", "Mes demandes", {"section_demandes": "Réclamations"}),
]


def aller(page: str, etat: dict | None = None) -> None:
    """À utiliser dans on_click : l'état est prêt avant l'affichage de la page."""
    st.session_state["page"] = page
    st.session_state.update(etat or {})


def pages_autorisees(utilisateur: dict) -> list[str]:
    """Le menu n'est qu'un confort : chaque page revérifie les droits en Python."""
    cachees = set()
    if not est_responsable(utilisateur):
        cachees.add("Mon équipe")
    if utilisateur["role"] != "rh":
        cachees.add("Espace RH")
    return [p for p in MENU if p not in cachees]


def _deconnecter() -> None:
    st.session_state.clear()


def menu(utilisateur: dict) -> str:
    """Affiche le menu et renvoie la page courante."""
    pages = pages_autorisees(utilisateur)
    if st.session_state.get("page") not in pages:
        st.session_state["page"] = pages[0]
    page = st.session_state["page"]
    with st.sidebar:
        theme.logo(ENTREPRISE, t("Assistant RH"))
        for i, p in enumerate(pages):
            if p == next((g for g in pages if g in GESTION), None):
                st.markdown(f'<div class="arg-groupe">{t("Gestion")}</div>', unsafe_allow_html=True)
            st.button(t(p), key=f"nav_{i}", icon=f":material/{MENU[p]}:", on_click=aller, args=(p,),
                      type="primary" if p == page else "secondary")
        annee = conges.aujourd_hui().year
        theme.jauge(bd.lire_solde(utilisateur["employe_id"], annee), annee)
        st.button(t("Se déconnecter"), key="nav_sortie", icon=":material/logout:", on_click=_deconnecter)
    return page


def _date() -> str:
    j = conges.aujourd_hui()
    return f"{t(JOURS[j.weekday()])} {j.day} {t(MOIS[j.month - 1])} {j.year}"


def entete(utilisateur: dict, page: str) -> None:
    """Titre de la page, langue, notifications, et nom de l'utilisateur, qui mène à son profil."""
    with st.container(key="entete"):
        gauche, langue, milieu, droite = st.columns([4.4, 1.4, 1, 2.6], vertical_alignment="center")
        with gauche:
            st.title(t(page))
            theme.date_et_initiales(_date(), utilisateur["nom"])
        with langue:
            choix_langue()
        with milieu:
            cloche(utilisateur)
        with droite:
            st.button(utilisateur["nom"], key="ouvrir_profil", help=t("Ouvrir mon profil"), on_click=aller, args=("Profil",))


def bouton_action(action: tuple, cle: str) -> None:
    texte, icone, page, etat = action
    st.button(t(texte), key=cle, icon=f":material/{icone}:", on_click=aller, args=(page, etat))
