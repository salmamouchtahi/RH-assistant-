"""Réclamations : envoi et suivi par l'employé, traitement par le service RH.

Les droits et les règles sont vérifiés dans reclamations.py, pas ici.
"""
import streamlit as st

from metier import reclamations as rec
from interface.affichage import afficher_annonce, annoncer, bouton_dossier, choisir, heure, onglets, texte_libre
from comptes.autorisations import AccesRefuse
from metier.conges import ErreurMetier


def _echanges(r: dict) -> None:
    for m in r["messages"]:
        st.write(f"**{m['auteur']}**, le {heure(m['cree_le'])}")
        texte_libre(m["contenu"])


# ---------- Employé ----------

def mes_reclamations(utilisateur: dict) -> None:
    afficher_annonce()
    lignes = {r["id"]: r for r in rec.mes_reclamations(utilisateur)}
    with st.expander("Nouvelle réclamation", expanded=not lignes):
        _formulaire(utilisateur)
    st.markdown("#### Mes réclamations")
    if not lignes:
        st.info("Aucune réclamation.")
        return
    st.dataframe([{"N°": r["id"], "Catégorie": rec.CATEGORIES[r["categorie"]], "Objet": r["objet"],
                   "Statut": rec.STATUTS[r["statut"]], "Envoyée le": heure(r["cree_le"])}
                  for r in lignes.values()], hide_index=True)
    choix = choisir("Réclamation à lire", {i: f"N° {i} : {r['objet']}" for i, r in lignes.items()}, "ma_reclamation")
    r = rec.lire_la_mienne(utilisateur, choix)
    st.write(f"Statut : **{rec.STATUTS[r['statut']]}**")
    if r["exclu"]:
        st.caption(f"{r['exclu']} n'a pas accès à cette réclamation.")
    _echanges(r)
    if r["statut"] in rec.CLOS:
        return
    with st.form("reclamation_complement"):
        message = st.text_area("Ajouter une précision", max_chars=rec.MESSAGE_MAX,
                               key=f"complement_{choix}_{len(r['messages'])}")
        if st.form_submit_button("Envoyer la précision", type="primary"):
            try:
                rec.completer(utilisateur, choix, message)
            except ErreurMetier as erreur:
                st.error(str(erreur))
            else:
                annoncer("Message envoyé au service RH.")
                st.rerun()


def _formulaire(utilisateur: dict) -> None:
    st.info("Harcèlement, discrimination ou signalement anonyme : vous pouvez aussi écrire à la cellule "
            "d'écoute, ecoute@argane.example. Une réclamation envoyée ici porte votre nom.")
    n = st.session_state.setdefault("reclamation_formulaire", 0)     # change après l'envoi : champs vidés
    membres = rec.membres_rh(utilisateur)
    with st.form("nouvelle_reclamation"):
        categorie = st.selectbox("Catégorie", list(rec.CATEGORIES), index=None, placeholder="Choisir",
                                 format_func=rec.CATEGORIES.get, key=f"rec_categorie_{n}")
        objet = st.text_input("Objet", max_chars=rec.OBJET_MAX, key=f"rec_objet_{n}")
        message = st.text_area("Votre réclamation", max_chars=rec.MESSAGE_MAX, key=f"rec_message_{n}")
        exclu = st.selectbox("Un membre du service RH est-il concerné ? Il n'y aura pas accès.",
                             [None, *membres], format_func=lambda i: membres.get(i, "Non"), key=f"rec_exclu_{n}")
        if st.form_submit_button("Envoyer au service RH", type="primary"):
            try:
                numero = rec.envoyer(utilisateur, categorie, objet, message, exclu)
            except ErreurMetier as erreur:
                st.error(str(erreur))
            else:
                st.session_state["reclamation_formulaire"] = n + 1
                st.session_state["ma_reclamation"] = numero
                annoncer(f"Réclamation n° {numero} envoyée. Le service RH est prévenu.")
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
        st.dataframe([{"N°": r["id"], "Employé": r["nom"], "Catégorie": rec.CATEGORIES[r["categorie"]],
                       "Objet": r["objet"], "Statut": rec.STATUTS[r["statut"]], "Reçue le": heure(r["cree_le"])}
                      for r in lignes.values()], hide_index=True)
        with st.form("choix_reclamation"):
            choix = choisir("Réclamation", {i: f"N° {i} : {r['nom']}, {r['objet']}" for i, r in lignes.items()},
                            "choix_reclamation_rh")
            if st.form_submit_button("Ouvrir la réclamation"):
                ouvrir_reclamation_rh(utilisateur, choix)
    else:
        st.info("Aucune réclamation.")
    if "reclamation_id" in st.session_state:
        _detail(utilisateur, st.session_state["reclamation_id"])


def _detail(utilisateur: dict, reclamation_id: int) -> None:
    r = rec.lire_pour_rh(utilisateur, reclamation_id)
    e = r["employe"]
    st.subheader(f"Réclamation n° {reclamation_id} : {e['nom']}")
    st.write(f"{e['poste']}, {e['departement']}, {e['matricule']}, {e['email']}")
    bouton_dossier(utilisateur, r["employe_id"], f"Voir le profil de {e['nom']}", "profil_plaignant")
    st.write(f"{rec.CATEGORIES[r['categorie']]} · Statut : **{rec.STATUTS[r['statut']]}**")
    texte_libre(f"Objet : {r['objet']}")
    if r["exclu"]:
        st.warning(f"Confidentiel : {r['exclu']} est concerné(e) et n'a pas accès à cette réclamation. "
                   "Ne lui en parlez pas.")
    _echanges(r)
    if r["statut"] in rec.CLOS:
        return
    n = len(r["messages"])
    with st.form("reponse_reclamation"):
        message = st.text_area("Réponse au salarié", max_chars=rec.MESSAGE_MAX, key=f"reponse_{reclamation_id}_{n}")
        statut = st.selectbox("Statut après la réponse", ["en_cours", *rec.CLOS], format_func=rec.STATUTS.get,
                              key=f"reponse_statut_{reclamation_id}_{n}")
        if st.form_submit_button("Envoyer la réponse", type="primary"):
            try:
                rec.repondre(utilisateur, reclamation_id, message, statut)
            except (AccesRefuse, ErreurMetier) as erreur:
                st.error(str(erreur))
            else:
                annoncer(f"Réponse envoyée. {e['nom']} est prévenu(e).")
                st.rerun()
