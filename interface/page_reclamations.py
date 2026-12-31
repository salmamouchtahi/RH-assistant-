"""Réclamations : envoi et suivi par l'employé, traitement par le service RH.

Les droits et les règles sont vérifiés dans reclamations.py, pas ici.
"""
import streamlit as st

from metier import reclamations as rec
from interface.affichage import afficher_annonce, afficher_lignes, annoncer, bouton_dossier, choisir, heure, onglets, texte_libre
from comptes.autorisations import AccesRefuse
from metier.conges import ErreurMetier
from langues import t


def _echanges(r: dict) -> None:
    for m in r["messages"]:
        st.write(t("**{auteur}**, le {cree_le}", auteur=m["auteur"], cree_le=heure(m["cree_le"])))
        texte_libre(m["contenu"])


# ---------- Employé ----------

def mes_reclamations(utilisateur: dict) -> None:
    afficher_annonce()
    lignes = {r["id"]: r for r in rec.mes_reclamations(utilisateur)}
    with st.expander(t("Nouvelle réclamation"), expanded=not lignes):
        _formulaire(utilisateur)
    st.markdown("#### " + t("Mes réclamations"))
    if not lignes:
        st.info(t("Aucune réclamation."))
        return
    afficher_lignes([{"N°": r["id"], "Catégorie": t(rec.CATEGORIES[r["categorie"]]), "Objet": r["objet"],
                      "Statut": t(rec.STATUTS[r["statut"]]), "Envoyée le": heure(r["cree_le"])} for r in lignes.values()])
    choix = choisir(t("Réclamation à lire"), {i: t("N° {id} : {texte}",
                                                   id=i, texte=r["objet"]) for i, r in lignes.items()}, "ma_reclamation")
    r = rec.lire_la_mienne(utilisateur, choix)
    st.write(t("Statut : **{statut}**", statut=t(rec.STATUTS[r["statut"]])))
    if r["exclu"]:
        st.caption(t("{exclu} n'a pas accès à cette réclamation.", exclu=r["exclu"]))
    _echanges(r)
    if r["statut"] in rec.CLOS:
        return
    with st.form("reclamation_complement"):
        message = st.text_area(t("Ajouter une précision"), max_chars=rec.MESSAGE_MAX,
                               key=f"complement_{choix}_{len(r['messages'])}")
        if st.form_submit_button(t("Envoyer la précision"), type="primary"):
            try:
                rec.completer(utilisateur, choix, message)
            except ErreurMetier as erreur:
                st.error(str(erreur))
            else:
                annoncer(t("Message envoyé au service RH."))
                st.rerun()


def _formulaire(utilisateur: dict) -> None:
    st.info(t("Harcèlement, discrimination ou signalement anonyme : vous pouvez aussi écrire à la cellule d'écoute, "
              "ecoute@argane.example. Une réclamation envoyée ici porte votre nom."))
    n = st.session_state.setdefault("reclamation_formulaire", 0)     # change après l'envoi : champs vidés
    membres = rec.membres_rh(utilisateur)
    with st.form("nouvelle_reclamation"):
        categorie = st.selectbox(t("Catégorie"), list(rec.CATEGORIES), index=None, placeholder=t("Choisir"),
                                 format_func=lambda c: t(rec.CATEGORIES[c]), key=f"rec_categorie_{n}")
        objet = st.text_input(t("Objet"), max_chars=rec.OBJET_MAX, key=f"rec_objet_{n}")
        message = st.text_area(t("Votre réclamation"), max_chars=rec.MESSAGE_MAX, key=f"rec_message_{n}")
        exclu = st.selectbox(t("Un membre du service RH est-il concerné ? Il n'y aura pas accès."),
                             [None, *membres], format_func=lambda i: membres.get(i, t("Non")), key=f"rec_exclu_{n}")
        if st.form_submit_button(t("Envoyer au service RH"), type="primary"):
            try:
                numero = rec.envoyer(utilisateur, categorie, objet, message, exclu)
            except ErreurMetier as erreur:
                st.error(str(erreur))
            else:
                st.session_state["reclamation_formulaire"] = n + 1
                st.session_state["ma_reclamation"] = numero
                annoncer(t("Réclamation n° {numero} envoyée. Le service RH est prévenu.", numero=numero))
                st.rerun()


# ---------- Service RH ----------

def ouvrir_reclamation_rh(utilisateur: dict, reclamation_id: int) -> None:
    """Au clic seulement : une ligne de journal par consultation."""
    try:
        rec.ouvrir_pour_rh(utilisateur, reclamation_id)
        st.session_state["reclamation_id"] = reclamation_id
    except (AccesRefuse, ErreurMetier) as erreur:
        st.session_state.pop("reclamation_id", None)
        st.error(str(erreur))


def reclamations_rh(utilisateur: dict) -> None:
    afficher_annonce()
    closes = onglets(["À traiter", "Closes"], "reclamations_filtre") == "Closes"
    lignes = {r["id"]: r for r in rec.lister(utilisateur, closes)}
    if lignes:
        afficher_lignes([{"N°": r["id"], "Employé": r["nom"], "Catégorie": t(rec.CATEGORIES[r["categorie"]]),
                          "Objet": r["objet"], "Statut": t(rec.STATUTS[r["statut"]]), "Reçue le": heure(r["cree_le"])}
                         for r in lignes.values()])
        with st.form("choix_reclamation"):
            choix = choisir(t("Réclamation"), {i: t("N° {id} : {texte}",
                                                    id=i, texte=f"{r['nom']}, {r['objet']}") for i, r in lignes.items()},
                            "choix_reclamation_rh")
            if st.form_submit_button(t("Ouvrir la réclamation")):
                ouvrir_reclamation_rh(utilisateur, choix)
    else:
        st.info(t("Aucune réclamation."))
    if "reclamation_id" in st.session_state:
        _detail(utilisateur, st.session_state["reclamation_id"])


def _detail(utilisateur: dict, reclamation_id: int) -> None:
    r = rec.lire_pour_rh(utilisateur, reclamation_id)
    e = r["employe"]
    st.subheader(t("Réclamation n° {reclamation_id} : {nom}", reclamation_id=reclamation_id, nom=e["nom"]))
    st.write(t(", ").join((t(e["poste"]), t(e["departement"]), e["matricule"], e["email"])))
    bouton_dossier(utilisateur, r["employe_id"], t("Voir le profil de {nom}", nom=e["nom"]), "profil_plaignant")
    st.write(t("{categorie} · Statut : **{statut}**",
               categorie=t(rec.CATEGORIES[r["categorie"]]), statut=t(rec.STATUTS[r["statut"]])))
    texte_libre(t("Objet : {objet}", objet=r["objet"]))
    if r["exclu"]:
        st.warning(t("Confidentiel : {exclu} est concerné(e) et n'a pas accès à cette réclamation. Ne lui en parlez pas.",
                     exclu=r["exclu"]))
    _echanges(r)
    if r["statut"] in rec.CLOS:
        return
    n = len(r["messages"])
    with st.form("reponse_reclamation"):
        message = st.text_area(t("Réponse au salarié"), max_chars=rec.MESSAGE_MAX, key=f"reponse_{reclamation_id}_{n}")
        statut = st.selectbox(t("Statut après la réponse"), ["en_cours", *rec.CLOS], format_func=lambda s: t(rec.STATUTS[s]),
                              key=f"reponse_statut_{reclamation_id}_{n}")
        if st.form_submit_button(t("Envoyer la réponse"), type="primary"):
            try:
                rec.repondre(utilisateur, reclamation_id, message, statut)
            except (AccesRefuse, ErreurMetier) as erreur:
                st.error(str(erreur))
            else:
                annoncer(t("Réponse envoyée. {nom} est prévenu(e).", nom=e["nom"]))
                st.rerun()
