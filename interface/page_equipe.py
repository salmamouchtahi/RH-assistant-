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

MOIS = ["janvier", "février", "mars", "avril", "mai", "juin", "juillet", "août", "septembre", "octobre",
        "novembre", "décembre"]
JOURS = ["Lundi", "Mardi", "Mercredi", "Jeudi", "Vendredi"]


def decrire_alerte(a: dict) -> str:
    debut, fin = a["debut"].strftime("%d/%m/%Y"), a["fin"].strftime("%d/%m/%Y")
    texte = f"{'Le ' + debut if debut == fin else f'Du {debut} au {fin}'} : {a['absents']} absent(s) sur {a['effectif']}"
    if a["possibles"]:
        texte += f", et {a['possibles']} de plus si les demandes en attente sont approuvées"
    return texte + (". Règle d'été : la moitié de l'équipe doit rester présente." if a["ete"] else ".")


def page_equipe(utilisateur: dict) -> None:
    """Page du responsable direct."""
    afficher_annonce()
    a_traiter = [a for a in annulations.lister_a_traiter(utilisateur) if not a["relais_rh"]]
    if a_traiter:
        annulations_a_traiter(utilisateur, a_traiter)
    calendrier(utilisateur, utilisateur["employe_id"])


def calendriers_rh(utilisateur: dict) -> None:
    equipes = {None: "Toute l'entreprise", **{i: f"Équipe de {nom}" for i, nom in equipe.lister_equipes().items()}}
    responsable = st.selectbox("Afficher", list(equipes), format_func=equipes.get, key="calendrier_equipe")
    calendrier(utilisateur, responsable)


def _mois_proposes() -> list[tuple[int, int]]:
    """Des 3 mois passés aux 12 mois à venir."""
    jour = conges.aujourd_hui()
    rangs = range(jour.year * 12 + jour.month - 1 - 3, jour.year * 12 + jour.month + 12)
    return [(r // 12, r % 12 + 1) for r in rangs]


def calendrier(utilisateur: dict, responsable_id: int | None) -> None:
    st.markdown("#### Calendrier des absences")
    annee, mois = st.selectbox("Mois", _mois_proposes(), index=3, key="calendrier_mois",
                               format_func=lambda m: f"{MOIS[m[1] - 1]} {m[0]}")
    # Une ligne de journal par calendrier ouvert, pas une par rafraîchissement.
    vue = (responsable_id, annee, mois)
    c = equipe.calendrier(utilisateur, responsable_id, annee, mois, st.session_state.get("calendrier_vu") != vue)
    st.session_state["calendrier_vu"] = vue

    for a in c["alertes"]:
        (st.error if a["niveau"] == "depasse" else st.warning)(
            "⚠️ " + (f"Équipe de {a['equipe']}. " if "equipe" in a else "") + decrire_alerte(a))
    if not c["alertes"]:
        st.success("Au moins la moitié de " + ("chaque équipe" if responsable_id is None else "l'équipe")
                   + " est présente chaque jour de ce mois.")
    if not c["membres"]:
        st.info("Aucun salarié dans cette équipe pour ce mois.")
        return

    absents = set().union(*(b["absents"] | b["possibles"] for b in c["jours"]))
    st.write(f"**{len(absents)} personne(s) absente(s) ou en attente de réponse ce mois-ci**, "
             f"sur {len(c['membres'])} salarié(s)")
    st.markdown(_grille(annee, mois, c), unsafe_allow_html=True)
    st.caption("Trait rose : absence approuvée. Trait doré pointillé : demande en attente. ⚠️ : plus de la moitié d'une équipe absente ou "
               "susceptible de l'être (sans compter son responsable). Un jour sans nom : personne n'est absent.")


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
            return f'<td class="arg-ferie"><b>{jour.day}</b> Férié</td>'
        personnes = "".join(f'<span class="{classe}" style="--j:{jour.day}">{nom}</span>'
                            for classe, groupe in (("arg-absent", b["absents"]), ("arg-possible", b["possibles"]))
                            for nom in sorted(noms[i] for i in groupe))
        alerte = f' class="arg-{b["niveau"]}"' if b["niveau"] else ""
        return f"<td{alerte}><b>{jour.day}</b>{' ⚠️' if b['niveau'] else ''}{personnes}</td>"

    semaines = [s[:5] for s in Calendar().monthdatescalendar(annee, mois) if any(j.month == mois for j in s[:5])]
    return ('<table class="arg-mois"><thead><tr>'
            + "".join(f"<th>{j}</th>" for j in JOURS) + "</tr></thead><tbody>"
            + "".join("<tr>" + "".join(map(case, s)) + "</tr>" for s in semaines) + "</tbody></table>")


def annulations_a_traiter(utilisateur: dict, demandes: list[dict]) -> None:
    st.markdown(f"#### Annulations à traiter : {len(demandes)}")
    for a in demandes:
        with st.expander(f"{a['nom']} : {periode(a)}", expanded=True):
            st.write(f"Demandée le {heure(a['demande_le'])} · {a['nb_jours']} jour(s)")
            texte_libre(f"Raison : {a['motif']}")
            commentaire = st.text_area("Commentaire (obligatoire pour un refus)", max_chars=COMMENTAIRE_MAX,
                                       key=f"annulation_commentaire_{a['id']}")
            oui, non = st.columns(2)
            accord = oui.button("Accepter l'annulation", key=f"annulation_accepter_{a['id']}", type="primary")
            refus = non.button("Refuser l'annulation", key=f"annulation_refuser_{a['id']}")
            if accord or refus:
                decision = "accepte" if accord else "refuse"
                try:
                    annulations.decider(utilisateur, a["id"], decision, commentaire)
                except (AccesRefuse, ErreurMetier) as erreur:
                    st.error(str(erreur))
                else:
                    annoncer(f"Annulation {annulations.DECISIONS[decision]}. {a['nom']} est prévenu(e).",
                             tampon=annulations.DECISIONS[decision].capitalize(), favorable=accord)
                    st.rerun()
