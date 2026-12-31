"""Calendrier d'une équipe et accord du responsable pour annuler un congé approuvé."""
from calendar import Calendar
from datetime import date
from html import escape

import streamlit as st

from metier import annulations, conges, equipe
from interface.affichage import afficher_annonce, annoncer, heure, periode, texte_libre
from comptes.autorisations import AccesRefuse
from metier.conges import ErreurMetier
from metier.validation_conges import COMMENTAIRE_MAX
from langues import t

MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
        "novembre", "décembre"]
JOURS = ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi"]


def decrire_alerte(a: dict) -> str:
    debut, fin = a["debut"].strftime("%d/%m/%Y"), a["fin"].strftime("%d/%m/%Y")
    texte = t("Le {debut}" if debut == fin else "Du {debut} au {fin}", debut=debut, fin=fin) + " : "
    texte += t("{absents} absent(s) sur {effectif}", absents=a["absents"], effectif=a["effectif"])
    if a["possibles"]:
        texte += t(", et {n} de plus si les demandes en attente sont approuvées", n=a["possibles"])
    return texte + "." + (" " + t("Règle d'été : la moitié de l'équipe doit rester présente.") if a["ete"] else "")


def page_equipe(utilisateur: dict) -> None:
    """Page du responsable direct."""
    afficher_annonce()
    a_traiter = [a for a in annulations.lister_a_traiter(utilisateur) if not a["relais_rh"]]
    if a_traiter:
        annulations_a_traiter(utilisateur, a_traiter)
    calendrier(utilisateur, utilisateur["employe_id"])


def calendriers_rh(utilisateur: dict) -> None:
    equipes = {None: t("Toute l'entreprise"), **{i: t("Équipe de {nom}", nom=nom) for i, nom in equipe.lister_equipes().items()}}
    responsable = st.selectbox(t("Afficher"), list(equipes), format_func=equipes.get, key="calendrier_equipe")
    calendrier(utilisateur, responsable)


def _mois_proposes() -> list[tuple[int, int]]:
    """Des 3 mois passés aux 12 mois à venir."""
    jour = conges.aujourd_hui()
    rangs = range(jour.year * 12 + jour.month - 1 - 3, jour.year * 12 + jour.month + 12)
    return [(r // 12, r % 12 + 1) for r in rangs]


def calendrier(utilisateur: dict, responsable_id: int | None) -> None:
    st.markdown("#### " + t("Calendrier des absences"))
    annee, mois = st.selectbox(t("Mois"), _mois_proposes(), index=3, key="calendrier_mois",
                               format_func=lambda m: f"{t(MOIS[m[1] - 1])} {m[0]}")
    # Une ligne de journal par calendrier ouvert, pas une par rafraîchissement.
    vue = (responsable_id, annee, mois)
    c = equipe.calendrier(utilisateur, responsable_id, annee, mois, st.session_state.get("calendrier_vu") != vue)
    st.session_state["calendrier_vu"] = vue

    for a in c["alertes"]:
        (st.error if a["niveau"] == "depasse" else st.warning)(
            "⚠️ " + (t("Équipe de {nom}", nom=a["equipe"]) + ". " if "equipe" in a else "") + decrire_alerte(a))
    if not c["alertes"]:
        st.success(t("Au moins la moitié de chaque équipe est présente chaque jour de ce mois." if responsable_id is None
                     else "Au moins la moitié de l'équipe est présente chaque jour de ce mois."))
    if not c["membres"]:
        st.info(t("Aucun salarié dans cette équipe pour ce mois."))
        return

    absents = set().union(*(b["absents"] | b["possibles"] for b in c["jours"]))
    st.write(t("**{n} personne(s) absente(s) ou en attente de réponse ce mois-ci**, sur {total} salarié(s)",
               n=len(absents), total=len(c["membres"])))
    st.markdown(_grille(annee, mois, c), unsafe_allow_html=True)
    st.caption(t("Trait rose : absence approuvée. Trait doré pointillé : demande en attente. ⚠️ : plus de la moitié d'une "
                 "équipe absente ou susceptible de l'être (sans compter son responsable). Un jour sans nom : personne n'est "
                 "absent."))


def _grille(annee: int, mois: int, c: dict) -> str:
    """Calendrier du lundi au vendredi : chaque jour ne cite que les absents.

    Les noms viennent de la base : ils sont échappés avant d'être placés dans le HTML.
    """
    noms = {m["id"]: escape(m["nom"]) for m in c["membres"]}
    bilans = {b["jour"]: b for b in c["jours"]}

    def case(jour: date) -> str:
        if jour.month != mois:
            return "<td></td>"
        b = bilans.get(jour)
        if b is None:
            return f'<td class="arg-ferie"><b>{jour.day}</b> {t("Férié")}</td>'
        personnes = "".join(f'<span class="{classe}" style="--j:{jour.day}">{nom}</span>'
                            for classe, groupe in (("arg-absent", b["absents"]), ("arg-possible", b["possibles"]))
                            for nom in sorted(noms[i] for i in groupe))
        alerte = f' class="arg-{b["niveau"]}"' if b["niveau"] else ""
        return f"<td{alerte}><b>{jour.day}</b>{' ⚠️' if b['niveau'] else ''}{personnes}</td>"

    semaines = [s[:5] for s in Calendar().monthdatescalendar(annee, mois) if any(j.month == mois for j in s[:5])]
    return ('<table class="arg-mois"><thead><tr>'
            + "".join(f"<th>{t(j)}</th>" for j in JOURS) + "</tr></thead><tbody>"
            + "".join("<tr>" + "".join(map(case, s)) + "</tr>" for s in semaines) + "</tbody></table>")


def annulations_a_traiter(utilisateur: dict, demandes: list[dict]) -> None:
    st.markdown("#### " + t("Annulations à traiter : {n}", n=len(demandes)))
    for a in demandes:
        with st.expander(f"{a['nom']} : {periode(a)}", expanded=True):
            st.write(t("Demandée le {demande_le} · {nb_jours} jour(s)",
                       demande_le=heure(a["demande_le"]), nb_jours=a["nb_jours"]))
            texte_libre(t("Raison : {motif}", motif=a["motif"]))
            commentaire = st.text_area(t("Commentaire (obligatoire pour un refus)"), max_chars=COMMENTAIRE_MAX,
                                       key=f"annulation_commentaire_{a['id']}")
            oui, non = st.columns(2)
            accord = oui.button(t("Accepter l'annulation"), key=f"annulation_accepter_{a['id']}", type="primary")
            refus = non.button(t("Refuser l'annulation"), key=f"annulation_refuser_{a['id']}")
            if accord or refus:
                decision = "accepte" if accord else "refuse"
                try:
                    annulations.decider(utilisateur, a["id"], decision, commentaire)
                except (AccesRefuse, ErreurMetier) as erreur:
                    st.error(str(erreur))
                else:
                    annoncer(t("Annulation {decision}. {nom} est prévenu(e).",
                               decision=t(annulations.DECISIONS[decision]), nom=a["nom"]),
                             tampon=t(annulations.DECISIONS[decision]).capitalize(), favorable=accord)
                    st.rerun()
