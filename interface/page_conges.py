"""Écrans du circuit des congés : demande et suivi (employé), décision (service RH).

Les droits et les règles sont vérifiés dans validation_conges.py, pas ici.
"""
import streamlit as st

from metier import annulations, validation_conges as vc
from donnees import base_donnees as bd
from interface.affichage import (afficher_annonce, afficher_lignes, annoncer, bouton_dossier, choisir, heure, jour, onglets, periode,
                                  texte_libre)
from comptes.autorisations import AccesRefuse
from metier.conges import REMARQUE_JUSTIFICATIF, TYPES_DEMANDABLES, ErreurMetier
from interface.page_equipe import annulations_a_traiter, decrire_alerte
from langues import t

STATUTS = {"en_attente": "En attente", "approuve": "Approuvée", "refuse": "Refusée", "annule": "Annulée"}
FILTRES = {"Toutes": None, "En attente": "en_attente", "Approuvées": "approuve", "Refusées": "refuse",
           "Annulées": "annule"}


# ---------- Employé ----------

def mes_conges(utilisateur: dict) -> None:
    afficher_annonce()
    demandes = vc.historique(utilisateur)
    _decision_ouverte(demandes)
    with st.expander(t("Nouvelle demande de congé"), expanded="conge_saisie" in st.session_state):
        _formulaire(utilisateur)
    _historique(demandes)
    _actions(utilisateur, demandes)


def _decision_ouverte(demandes: list[dict]) -> None:
    """Demande ouverte depuis une notification."""
    d = next((d for d in demandes if d["id"] == st.session_state.get("conge_suivi")), None)
    if d is None:
        return
    texte = t("**{statut}** : {periode} ({n} jour(s))", statut=t(STATUTS[d["statut"]]), periode=periode(d), n=d["nb_jours"])
    if d["date_decision"]:
        texte += "\n\n" + t("Demande refusée par {nom}, le {date}" if d["statut"] == "refuse" else "Demande approuvée par {nom}, le {date}",
                            nom=d["decide_par"], date=heure(d["date_decision"]))
    (st.success if d["statut"] == "approuve" else st.error if d["statut"] == "refuse" else st.info)(texte)
    if d["commentaire_rh"]:
        st.write(t("**Commentaire du service RH**"))
        texte_libre(d["commentaire_rh"])
    if d["annulation"]:
        st.write(t({"en_attente": "**Annulation demandée** : en attente de l'accord de votre responsable.",
                    "accepte": "**Annulation acceptée** par {nom}. Vos jours sont recrédités.",
                    "refuse": "**Annulation refusée** par {nom}. Le congé est maintenu."}[d["annulation"]], nom=d["annulation_par"]))
        if d["annulation_commentaire"]:
            texte_libre(d["annulation_commentaire"])


def _formulaire(utilisateur: dict) -> None:
    # Le numéro change après un envoi : tous les champs repartent alors à vide.
    n = st.session_state.setdefault("conge_formulaire", 0)
    a_confirmer = "conge_dossier" in st.session_state        # champs figés pendant la confirmation
    types = {t["code"]: t for t in bd.lire_types_conges() if t["code"] in TYPES_DEMANDABLES}

    code = st.selectbox(t("Type de congé"), list(types), index=None, format_func=lambda c: t(types[c]["libelle"]),
                        placeholder=t("Choisir"), key=f"conge_type_{n}", disabled=a_confirmer)
    gauche, droite = st.columns(2)
    debut = gauche.date_input(t("Premier jour d'absence"), value=None, format="DD/MM/YYYY",
                              key=f"conge_debut_{n}", disabled=a_confirmer)
    fin = droite.date_input(t("Dernier jour d'absence (inclus)"), value=None, format="DD/MM/YYYY",
                            key=f"conge_fin_{n}", disabled=a_confirmer)
    motif = st.text_area(t("Motif"), max_chars=vc.MOTIF_MAX, key=f"conge_motif_{n}", disabled=a_confirmer)
    fichier, plus_tard = None, False
    if code and types[code]["justificatif_requis"]:
        fichier = st.file_uploader(t("Justificatif obligatoire (PDF, PNG ou JPEG, 5 Mo maximum)"),
                                   type=list(vc.FORMATS), key=f"conge_fichier_{n}", disabled=a_confirmer)
        plus_tard = st.checkbox(t("Je n'ai pas encore le document : je le remettrai dans les 30 jours"),
                                key=f"conge_plus_tard_{n}", disabled=a_confirmer)
    st.caption(t("Maladie et maternité : adressez-vous directement au service RH."))

    if a_confirmer:
        _confirmer(utilisateur)
    elif st.button(t("Vérifier la demande"), key="conge_verifier", type="primary"):
        st.session_state["conge_saisie"] = True      # garde le volet ouvert jusqu'à l'envoi
        try:
            st.session_state["conge_dossier"] = vc.preparer_dossier(
                utilisateur, code, debut.isoformat() if debut else "", fin.isoformat() if fin else "", motif,
                (fichier.name, fichier.getvalue()) if fichier else None, plus_tard)
        except ErreurMetier as erreur:
            st.error(str(erreur))
        else:
            st.rerun()


def _confirmer(utilisateur: dict) -> None:
    d = st.session_state["conge_dossier"]
    st.warning(t("**À confirmer : {periode}** ({nb_jours_ouvres} jour(s) ouvré(s))",
                 periode=periode(d), nb_jours_ouvres=d["nb_jours_ouvres"]))
    texte_libre(t("Motif : {motif}", motif=d["motif"]))
    if d["justificatif"]:
        st.text(t("Justificatif : {nom_fichier}", nom_fichier=d["justificatif"]["nom_fichier"]))
    for remarque in d["remarques"]:
        st.write("⚠️ " + t(remarque))
    oui, non = st.columns(2)
    if oui.button(t("Confirmer l'envoi"), key="conge_confirmer", type="primary"):
        try:
            resultat = vc.soumettre_dossier(utilisateur, d)
        except ErreurMetier as erreur:          # la situation a changé depuis la vérification
            st.error(str(erreur))
            return
        for cle in ("conge_dossier", "conge_saisie"):
            st.session_state.pop(cle, None)
        st.session_state["conge_formulaire"] += 1
        annoncer(t("Demande n° {numero} envoyée. Le service RH est prévenu.", numero=resultat["numero"]))
        st.rerun()
    if non.button(t("Modifier"), key="conge_modifier"):
        del st.session_state["conge_dossier"]
        st.rerun()


def _statut(d: dict) -> str:
    precision = {"en_attente": "annulation demandée", "refuse": "annulation refusée"}.get(d["annulation"])
    return t(STATUTS[d["statut"]]) + (f" ({t(precision)})" if precision else "")


def _historique(demandes: list[dict]) -> None:
    st.markdown("#### " + t("Mes demandes"))
    filtre = FILTRES[onglets(list(FILTRES), "conge_filtre")]
    lignes = [{"N°": d["id"], "Type": t(d["type"]), "Du": jour(d["date_debut"]), "Au": jour(d["date_fin"]),
               "Jours": d["nb_jours"], "Statut": _statut(d), "Commentaire RH": d["commentaire_rh"] or "",
               "Motif": d["motif"] or "", "Demandé le": jour(d["date_demande"]),
               "Décidé le": heure(d["date_decision"]), "Décidé par": d["decide_par"] or "",
               "Justificatif": d["justificatif"] or (t("À remettre") if vc.justificatif_attendu(d) else "")}
              for d in demandes if filtre in (None, d["statut"])]
    if lignes:
        afficher_lignes(lignes)
    else:
        st.info(t("Aucune demande."))


def _libelles(demandes: list[dict]) -> dict[int, str]:
    return {d["id"]: t("N° {id} : {texte}", id=d["id"], texte=periode(d)) for d in demandes}


def _actions(utilisateur: dict, demandes: list[dict]) -> None:
    a_completer = [d for d in demandes if not d["justificatif"] and vc.justificatif_attendu(d)]
    if a_completer:
        with st.expander(t("Remettre un justificatif")), st.form("conge_justificatif"):
            choix = choisir(t("Demande"), _libelles(a_completer), "conge_a_completer")
            fichier = st.file_uploader(t("Document (PDF, PNG ou JPEG, 5 Mo maximum)"), type=list(vc.FORMATS),
                                       key=f"conge_document_{len(a_completer)}")
            if st.form_submit_button(t("Envoyer le document"), type="primary"):
                try:
                    if fichier is None:
                        raise ErreurMetier(t("Choisissez un document."))
                    vc.ajouter_justificatif(utilisateur, choix, fichier.name, fichier.getvalue())
                except ErreurMetier as erreur:
                    st.error(str(erreur))
                else:
                    annoncer(t("Document envoyé au service RH."))
                    st.rerun()

    annulables = [d for d in demandes if d["statut"] == "en_attente"]
    if annulables:
        with st.expander(t("Annuler une demande en attente")), st.form("conge_annulation"):
            choix = choisir(t("Demande"), _libelles(annulables), "conge_a_annuler")
            if st.form_submit_button(t("Annuler cette demande")):
                try:
                    vc.annuler(utilisateur, choix)
                except ErreurMetier as erreur:
                    st.error(str(erreur))
                else:
                    annoncer(t("Demande n° {choix} annulée.", choix=choix))
                    st.rerun()

    approuves = [d for d in demandes if annulations.annulable(d)]
    if approuves:
        with st.expander(t("Annuler un congé approuvé")), st.form("conge_annulation_approuve"):
            st.caption(t("Possible jusqu'à 48 heures avant le départ, avec l'accord de votre responsable. Sans réponse, le "
                         "congé est maintenu."))
            choix = choisir(t("Congé"), _libelles(approuves), "conge_approuve_a_annuler")
            motif = st.text_area(t("Raison de l'annulation"), max_chars=vc.MOTIF_MAX,
                                 key=f"annulation_motif_{st.session_state.setdefault('annulation_formulaire', 0)}")
            if st.form_submit_button(t("Demander l'annulation"), type="primary"):
                try:
                    annulations.demander(utilisateur, choix, motif)
                except ErreurMetier as erreur:
                    st.error(str(erreur))
                else:
                    st.session_state["annulation_formulaire"] += 1
                    annoncer(t("Demande d'annulation envoyée. Le congé est maintenu en attendant la réponse."))
                    st.rerun()


# ---------- Service RH ----------

def ouvrir_demande_rh(utilisateur: dict, conge_id: int) -> None:
    """Au clic seulement : le journal reçoit une ligne par consultation, pas une par rafraîchissement."""
    try:
        vc.ouvrir_demande(utilisateur, conge_id)
        st.session_state["demande_id"] = conge_id
    except (AccesRefuse, ErreurMetier) as erreur:
        st.session_state.pop("demande_id", None)
        st.error(str(erreur))


def demandes_rh(utilisateur: dict) -> None:
    afficher_annonce()
    demandes = {d["id"]: d for d in vc.lister_en_attente(utilisateur)}
    relais = [a for a in annulations.lister_a_traiter(utilisateur) if a["relais_rh"]]
    if relais:
        st.caption(t("Ces salariés n'ont pas de responsable joignable : le service RH répond à sa place."))
        annulations_a_traiter(utilisateur, relais)
    st.markdown("#### " + t("Demandes en attente : {n}", n=len(demandes)))
    if demandes:
        afficher_lignes([{"N°": d["id"], "Employé": d["nom"], "Département": t(d["departement"]), "Type": t(d["type"]),
                          "Du": jour(d["date_debut"]), "Au": jour(d["date_fin"]), "Jours": d["nb_jours"],
                          "Demandé le": jour(d["date_demande"])} for d in demandes.values()])
        with st.form("choix_demande"):
            choix = choisir(t("Demande"), {i: t("N° {id} : {texte}",
                                                id=i, texte=f"{d['nom']}, {periode(d)}") for i, d in demandes.items()},
                             "choix_demande_conge")
            if st.form_submit_button(t("Ouvrir la demande")):
                ouvrir_demande_rh(utilisateur, choix)
    else:
        st.info(t("Aucune demande à traiter."))
    if "demande_id" in st.session_state:
        _detail(utilisateur, st.session_state["demande_id"])


def _detail(utilisateur: dict, conge_id: int) -> None:
    d = vc.lire_demande(utilisateur, conge_id)
    e = d["employe"]
    st.subheader(t("Demande n° {conge_id} : {nom}", conge_id=conge_id, nom=e["nom"]))
    st.write(t(", ").join((t(e["poste"]), t(e["departement"]), e["matricule"], e["email"])))
    bouton_dossier(utilisateur, d["employe_id"], t("Voir le profil de {nom}", nom=e["nom"]), "profil_demandeur")
    st.write(t("Responsable : {nom} · Embauche : {date_embauche}", nom=e["manager"] or t("aucun"),
               date_embauche=jour(e["date_embauche"])))
    st.write(t("**{periode}** ({nb_jours} jour(s)), demandé le {date_demande}",
               periode=periode(d), nb_jours=d["nb_jours"], date_demande=jour(d["date_demande"])))
    texte_libre(t("Motif : {motif}", motif=d["motif"] or t("non précisé")))
    if d["solde"]:
        s = d["solde"]
        st.write(t("Solde {annee} : {jours_restants} jour(s) restant(s), dont {jours_en_attente} demandé(s) et en attente "
                   "(cette demande comprise si elle n'est pas traitée)",
                   annee=s["annee"], jours_restants=s["jours_restants"], jours_en_attente=s["jours_en_attente"]))
    for alerte in d["sous_effectif"]:
        st.warning("⚠️ " + t("Équipe en sous-effectif si vous approuvez.") + " " + decrire_alerte(alerte))
    if d["justificatif_remis"]:
        piece = vc.lire_justificatif(utilisateur, conge_id)
        st.download_button(t("Télécharger le justificatif ({nom_fichier})", nom_fichier=piece["nom_fichier"]), piece["contenu"],
                           file_name=piece["nom_fichier"], mime=piece["type_mime"], key=f"piece_{conge_id}")
    elif d["justificatif_requis"]:
        st.warning(t("Justificatif obligatoire non remis. Le salarié a 30 jours après l'événement pour le fournir."))

    if d["statut"] != "en_attente":
        # Un congé annulé avait été approuvé.
        decision = "Refusée par {nom}, le {date}" if d["statut"] == "refuse" else "Approuvée par {nom}, le {date}"
        st.info(t(decision, nom=d["decide_par"], date=heure(d["date_decision"])) if d["date_decision"]
                else t(STATUTS[d["statut"]]))
        if d["commentaire_rh"]:
            texte_libre(t("Commentaire : {commentaire_rh}", commentaire_rh=d["commentaire_rh"]))
        if d["annulation"]:
            st.write(t({"en_attente": "**Annulation demandée**, en attente de l'accord du responsable",
                        "accepte": "**Annulée** avec l'accord de {nom}",
                        "refuse": "**Annulation refusée** par {nom}"}[d["annulation"]], nom=d["annulation_par"]))
            texte_libre(t("Raison : {annulation_motif}", annulation_motif=d["annulation_motif"]))
            if d["annulation_commentaire"]:
                texte_libre(t("Réponse : {annulation_commentaire}", annulation_commentaire=d["annulation_commentaire"]))
        return
    if d["employe_id"] == utilisateur["employe_id"]:
        st.info(t("Votre propre demande doit être traitée par un autre membre du service RH."))
        return

    commentaire = st.text_area(t("Commentaire (obligatoire pour un refus)"), max_chars=vc.COMMENTAIRE_MAX,
                               key=f"commentaire_{conge_id}")
    oui, non = st.columns(2)
    accord = oui.button(t("Approuver"), key="demande_approuver", type="primary")
    refus = non.button(t("Refuser"), key="demande_refuser")
    if accord or refus:
        decision = "approuve" if accord else "refuse"
        try:
            vc.decider(utilisateur, conge_id, decision, commentaire)
        except (AccesRefuse, ErreurMetier) as erreur:
            st.error(str(erreur))
        else:
            annoncer(t("Demande n° {conge_id} {decision}. {nom} est prévenu(e).",
                       conge_id=conge_id, decision=t(vc.DECISIONS[decision]), nom=e["nom"]),
                     tampon=t(STATUTS[decision]), favorable=accord)
            st.rerun()
