"""Blocs d'un dossier d'employé, réutilisés par « Mes demandes », « Mes documents », « Profil » et l'espace RH."""
from html import escape

import streamlit as st

from comptes.autorisations import peut_consulter
from donnees import base_donnees as bd
from interface import theme
from interface.affichage import jour
from interface.page_conges import mes_conges
from metier import conges


def dirhams(montant: float) -> str:
    return f"{montant:,.2f} DH".replace(",", " ").replace(".", ",")


def tableau(lignes: list[dict], vide: str) -> None:
    if lignes:
        st.dataframe(lignes, hide_index=True)
    else:
        st.info(vide)


def carte_profil(p: dict) -> None:
    lignes = [("Email", p["email"]), ("Téléphone", p["telephone"]), ("Service", p["departement"]),
              ("Matricule", p["matricule"]), ("Responsable", p["manager"] or "Aucun"), ("Ville", p["ville"]),
              ("Embauche", jour(p["date_embauche"]))]
    st.markdown(f'<div class="arg-identite">{theme.avatar(p["nom"])}<div><b>{escape(p["nom"])}</b>'
                f'<br>{escape(p["poste"])}</div></div><dl class="arg-fiche">'
                + "".join(f"<dt>{nom}</dt><dd>{escape(valeur or '')}</dd>" for nom, valeur in lignes)
                + "</dl>" + theme.code_barres(p["matricule"]), unsafe_allow_html=True)


def bloc_conges(utilisateur: dict, employe_id: int) -> None:
    annees = bd.lire_annees_droits(employe_id)
    courante = conges.aujourd_hui().year
    with st.container(key="solde"):
        annee = st.selectbox("Année", annees, index=annees.index(courante) if courante in annees else len(annees) - 1,
                             key=f"annee_{employe_id}", width=160)
        solde = bd.lire_solde(employe_id, annee)
        theme.solde_conges(solde)
        st.caption(f"Droits : {solde['jours_acquis']} jours + {solde['jours_reportes']} reportés")
    if employe_id == utilisateur["employe_id"]:
        mes_conges(utilisateur)
    else:
        tableau(bd.lire_conges(employe_id), "Aucun congé enregistré.")


def bloc_paie(employe_id: int) -> None:
    mois_disponibles = bd.lire_mois_paie(employe_id)
    if not mois_disponibles:
        st.info("Aucune fiche de paie.")
        return
    mois = st.selectbox("Mois", mois_disponibles, key=f"mois_{employe_id}")
    fiche = bd.lire_paie(employe_id, mois)
    c1, c2 = st.columns(2)
    c1.metric("Salaire brut", dirhams(fiche["salaire_brut"]))
    c2.metric("Salaire net", dirhams(fiche["salaire_net"]))
    tableau(fiche["lignes"], "Aucune ligne.")
    try:
        from metier import pdf
    except ImportError:
        return
    profil = bd.lire_employe(employe_id)
    st.download_button("Télécharger la fiche en PDF", pdf.fiche_paie(profil, fiche), mime="application/pdf",
                       file_name=f"fiche_paie_{profil['matricule']}_{mois}.pdf", key=f"paie_pdf_{employe_id}",
                       icon=":material/download:")


def bloc_demandes(employe_id: int) -> None:
    st.markdown("#### Notes de frais")
    tableau(bd.lire_notes_frais(employe_id), "Aucune note de frais.")
    st.markdown("#### Documents demandés")
    tableau(bd.lire_demandes_documents(employe_id), "Aucune demande.")
    st.markdown("#### Télétravail")
    tableau(bd.lire_teletravail(employe_id), "Aucun jour de télétravail.")


def bloc_carriere(employe_id: int) -> None:
    st.markdown("#### Évaluations")
    tableau(bd.lire_evaluations(employe_id), "Aucune évaluation.")
    st.markdown("#### Formations")
    tableau(bd.lire_inscriptions(employe_id), "Aucune formation.")


def afficher_dossier(utilisateur: dict, employe_id: int) -> None:
    """Dossier complet, pour le service RH. L'autorisation est revérifiée à chaque affichage."""
    if not peut_consulter(utilisateur, employe_id):
        st.error("Accès refusé.")
        return
    profil = bd.lire_employe(employe_id)
    st.subheader(profil["nom"])
    # L'identité reste à gauche, quel que soit l'onglet ouvert à droite.
    gauche, droite = st.columns([1.25, 1.9], gap="medium")
    with gauche, st.container(key="profil"):
        carte_profil(profil)
    onglets = droite.tabs(["Congés", "Paie", "Frais et documents", "Carrière"])
    with onglets[0]:
        bloc_conges(utilisateur, employe_id)
    for onglet, bloc in zip(onglets[1:], (bloc_paie, bloc_demandes, bloc_carriere)):
        with onglet:
            bloc(employe_id)
