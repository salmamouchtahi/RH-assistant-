"""Blocs d'un dossier d'employé, réutilisés par « Mes demandes », « Mes documents », « Profil » et l'espace RH."""
from html import escape

import streamlit as st

from comptes.autorisations import peut_consulter
from donnees import base_donnees as bd
from interface import theme
from interface.affichage import afficher_lignes, jour, nombre
from interface.page_conges import mes_conges
from metier import conges
from langues import t


COLONNES_TRADUITES = {"statut", "categorie", "modalite", "type", "sens", "libelle", "titre"}


def dirhams(montant: float) -> str:
    return t("{montant} DH", montant=nombre(montant))


def tableau(lignes: list[dict], vide: str) -> None:
    """Lignes lues dans la base. Les codes et les libellés sont traduits, pas les textes saisis (motif, commentaire...)."""
    if lignes:
        afficher_lignes([{nom: t(valeur) if nom in COLONNES_TRADUITES and valeur else valeur for nom, valeur in l.items()}
                         for l in lignes])
    else:
        st.info(vide)


def carte_profil(p: dict) -> None:
    lignes = [("Email", p["email"]), ("Téléphone", p["telephone"]), ("Service", t(p["departement"])),
              ("Matricule", p["matricule"]), ("Responsable", p["manager"] or t("Aucun")), ("Ville", t(p["ville"])),
              ("Embauche", jour(p["date_embauche"]))]
    st.markdown(f'<div class="arg-identite">{theme.avatar(p["nom"])}<div><b>{escape(p["nom"])}</b>'
                f'<br>{escape(t(p["poste"]))}</div></div><dl class="arg-fiche">'
                + "".join(f"<dt style='--i:{i}'>{t(nom)}</dt><dd dir='auto' style='--i:{i}'>{escape(valeur or '')}</dd>"
                          for i, (nom, valeur) in enumerate(lignes))
                + "</dl>" + theme.code_barres(p["matricule"]), unsafe_allow_html=True)


def bloc_conges(utilisateur: dict, employe_id: int) -> None:
    annees = bd.lire_annees_droits(employe_id)
    courante = conges.aujourd_hui().year
    with st.container(key="solde"):
        annee = st.selectbox(t("Année"), annees, index=annees.index(courante) if courante in annees else len(annees) - 1,
                             key=f"annee_{employe_id}", width=160)
        solde = bd.lire_solde(employe_id, annee)
        theme.solde_conges(solde)
        st.caption(t("Droits : {jours_acquis} jours + {jours_reportes} reportés",
                     jours_acquis=solde["jours_acquis"], jours_reportes=solde["jours_reportes"]))
    if employe_id == utilisateur["employe_id"]:
        mes_conges(utilisateur)
    else:
        tableau(bd.lire_conges(employe_id), t("Aucun congé enregistré."))


def bloc_paie(employe_id: int) -> None:
    mois_disponibles = bd.lire_mois_paie(employe_id)
    if not mois_disponibles:
        st.info(t("Aucune fiche de paie."))
        return
    mois = st.selectbox(t("Mois"), mois_disponibles, key=f"mois_{employe_id}")
    fiche = bd.lire_paie(employe_id, mois)
    c1, c2 = st.columns(2)
    c1.metric(t("Salaire brut"), dirhams(fiche["salaire_brut"]))
    c2.metric(t("Salaire net"), dirhams(fiche["salaire_net"]))
    tableau(fiche["lignes"], t("Aucune ligne."))
    try:
        from metier import pdf
    except ImportError:
        return
    profil = bd.lire_employe(employe_id)
    st.download_button(t("Télécharger la fiche en PDF"), pdf.fiche_paie(profil, fiche), mime="application/pdf",
                       file_name=f"fiche_paie_{profil['matricule']}_{mois}.pdf", key=f"paie_pdf_{employe_id}",
                       icon=":material/download:")


def bloc_demandes(employe_id: int) -> None:
    st.markdown("#### " + t("Notes de frais"))
    tableau(bd.lire_notes_frais(employe_id), t("Aucune note de frais."))
    st.markdown("#### " + t("Documents demandés"))
    tableau(bd.lire_demandes_documents(employe_id), t("Aucune demande."))
    st.markdown("#### " + t("Télétravail"))
    tableau(bd.lire_teletravail(employe_id), t("Aucun jour de télétravail."))


def bloc_carriere(employe_id: int) -> None:
    st.markdown("#### " + t("Évaluations"))
    tableau(bd.lire_evaluations(employe_id), t("Aucune évaluation."))
    st.markdown("#### " + t("Formations"))
    tableau(bd.lire_inscriptions(employe_id), t("Aucune formation."))


def afficher_dossier(utilisateur: dict, employe_id: int) -> None:
    """Dossier complet, pour le service RH. L'autorisation est revérifiée à chaque affichage."""
    if not peut_consulter(utilisateur, employe_id):
        st.error(t("Accès refusé."))
        return
    profil = bd.lire_employe(employe_id)
    st.subheader(profil["nom"])
    # L'identité reste à gauche, quel que soit l'onglet ouvert à droite.
    gauche, droite = st.columns([1.25, 1.9], gap="medium")
    with gauche, st.container(key="profil"):
        carte_profil(profil)
    onglets = droite.tabs([t(nom) for nom in ("Congés", "Paie", "Frais et documents", "Carrière")])
    with onglets[0]:
        bloc_conges(utilisateur, employe_id)
    for onglet, bloc in zip(onglets[1:], (bloc_paie, bloc_demandes, bloc_carriere)):
        with onglet:
            bloc(employe_id)
