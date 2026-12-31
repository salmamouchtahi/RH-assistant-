"""Identité visuelle des Laboratoires Argane : couleurs, police, plaquette de congés, animations.

Uniquement de l'affichage : aucune règle ni lecture de la base ici. Le CSS est dans interface/styles/. Les couleurs viennent de
l'armoire à pharmacie : bleu de méthylène, rose éosine, aluminium des plaquettes, or de l'huile d'argan.
La page de connexion est la seule dont le décor bouge en continu. Ailleurs, une animation répond à une
action ou montre un changement (décision, envoi, recherche en cours). Toutes s'arrêtent si le système demande de réduire les mouvements.
"""
from html import escape
from pathlib import Path

import streamlit as st

from config import ENTREPRISE
from langues import de_droite_a_gauche, t, tn

_STYLES = Path(__file__).parent / "styles"      # un fichier par sujet, lus dans l'ordre de leur numéro


def _lire_styles(dossier: Path) -> str:
    lignes = "\n".join(f.read_text(encoding="utf-8") for f in sorted(dossier.glob("*.css"))).splitlines()
    return "<style>\n" + "\n".join(l for l in lignes if l.strip()) + "\n</style>"      # une ligne vide interromprait le bloc HTML


_CSS, _CSS_ARABE = _lire_styles(_STYLES), _lire_styles(_STYLES / "arabe")      # le second s'ajoute au premier

_GELULE = '<div class="arg-gelule {}"><i></i><i></i></div>'


def appliquer() -> None:
    """À appeler une fois par affichage, juste après st.set_page_config."""
    st.markdown(_CSS, unsafe_allow_html=True)
    if de_droite_a_gauche():
        st.markdown(_CSS_ARABE, unsafe_allow_html=True)


def _initiales(nom: str) -> str:
    """Prénom et dernier nom."""
    mots = nom.split()
    return mots[0][0] + (mots[-1][0] if len(mots) > 1 else "")


def avatar(nom: str) -> str:
    return f'<div class="arg-avatar" aria-hidden="true">{escape(_initiales(nom))}</div>'


def _logo_html(nom: str, sous_titre: str) -> str:
    return f'<div class="arg-logo">{_GELULE.format("")}<div><b>{nom}</b><br>{sous_titre}</div></div>'


def logo(nom: str, sous_titre: str) -> None:
    st.markdown(_logo_html(nom, sous_titre), unsafe_allow_html=True)


def fond_connexion() -> None:
    """Fond animé. Le contenu de la page laisse passer la souris, sauf la carte de connexion."""
    colonnes, etats = 20, {7: "attente", 23: "pris", 58: "pris", 71: "attente", 104: "pris", 133: "attente", 168: "pris", 197: "attente"}
    alveoles = "".join(f'<div class="arg-alveole arg-{etats.get(i, "libre")}" style="--n:{i % colonnes + i // colonnes}"><b></b></div>'
                       for i in range(colonnes * 13))
    st.markdown('<style>[data-testid="stMainBlockContainer"]{pointer-events:none}</style>'
                f'<div class="arg-fond" aria-hidden="true"><div class="arg-plaquette">{alveoles}</div></div>', unsafe_allow_html=True)


def panneau_connexion() -> None:
    """Partie gauche de la carte de connexion."""
    granules = "".join(f'<u style="--x:{x};--n:{n}"></u>' for n, x in enumerate((0, 22, -20, 9, -34, 33, -8, 16)))
    st.markdown('<div class="arg-panneau">' + _logo_html(ENTREPRISE, t("Assistant RH"))
                + f'<div class="arg-ouverture" aria-hidden="true"><i></i><i></i>{granules}</div>'
                f'<div class="arg-texte"><h2>{t("Vos congés, votre paie, vos droits : posez la question.")}</h2><ul>'
                f'<li>{t("Accédez à vos informations")}</li><li>{t("Interrogez les documents RH")}</li>'
                f'<li>{t("Effectuez vos démarches")}</li></ul></div></div>', unsafe_allow_html=True)


def jauge(solde: dict | None, annee: int) -> None:
    """Menu : une gélule remplie à hauteur des congés restants."""
    if not solde:
        return
    total = solde["jours_acquis"] + solde["jours_reportes"]
    restants = max(0, solde["jours_restants"])
    part = round(100 * min(1, restants / total)) if total else 0
    st.markdown(f'<div class="arg-jauge">{t("Congés {annee}", annee=annee)}<div class="arg-tube" aria-hidden="true"><i style="--part:{part}"></i></div>'
                + tn("<b>{n} jour restant</b> sur {total}", "<b>{n} jours restants</b> sur {total}", restants, total=total) + "</div>", unsafe_allow_html=True)


def code_barres(texte: str) -> str:
    """Barres décoratives du badge, tirées du matricule."""
    largeurs = [1 + (ord(c) * (k + 3)) % 4 for c in texte for k in range(4)]
    return '<div class="arg-barres" aria-hidden="true">' + "".join(f'<i style="--l:{l}"></i>' for l in largeurs) + "</div>"


def invite(titre: str, texte: str) -> None:
    """La mascotte et son message."""
    st.markdown(f'<div class="arg-invite"><div class="arg-mascotte" aria-hidden="true"><i></i><i></i></div>'
                f"<div><h3>{escape(titre)}</h3>{escape(texte)}</div></div>", unsafe_allow_html=True)


def date_et_initiales(date: str, nom: str) -> None:
    """Date de l'en-tête, et pastille du bouton de profil : un bouton Streamlit n'accepte pas de HTML."""
    lettres = "".join(x for x in _initiales(nom) if x.isalpha())
    st.markdown(f'<style>.st-key-ouvrir_profil button{{--initiales:"{lettres}"}}</style>'
                f'<div class="arg-date">{date}</div>', unsafe_allow_html=True)


def tampon(texte: str, favorable: bool) -> None:
    st.markdown(f'<div class="arg-tampon arg-tampon-{"oui" if favorable else "non"}">{escape(texte)}</div>', unsafe_allow_html=True)


def envoye() -> None:
    """La gélule se referme : l'action demandée est enregistrée."""
    st.markdown(_GELULE.format("arg-envoye"), unsafe_allow_html=True)


def _alveoles(etats: list[str]) -> str:
    return '<div class="arg-plaquette" aria-hidden="true">' + "".join(
        f'<div class="arg-alveole arg-{e}" style="--n:{i}"><b></b></div>' for i, e in enumerate(etats)) + "</div>"


def _plaquette_et_legende(solde: dict) -> tuple[str, str]:
    """Un comprimé par jour de droits : jours pris (alvéole vide), en attente, puis disponibles."""
    total = solde["jours_acquis"] + solde["jours_reportes"]
    pris = min(solde["jours_pris"], total)
    attente = min(solde["jours_en_attente"], total - pris)
    libres = total - pris - attente
    etats = ["pris"] * pris + ["attente"] * attente + ["libre"] * libres
    plaquette_ = _alveoles(etats) if total else ""
    texte_legende = "".join(f'<span style="--c:{couleur}">{n} {t(texte)}</span>' for n, texte, couleur in (
        (libres, "à prendre", "var(--methylene)"), (attente, "en attente de réponse", "var(--argan)"),
        (pris, "pris ou approuvés", "#C3CBD8")))
    return plaquette_, f'<div class="arg-legende">{texte_legende}</div>'


def plaquette_html(solde: dict) -> str:
    return "".join(_plaquette_et_legende(solde))


def solde_conges(solde: dict) -> None:
    """Plaquette, nombre de jours restants et légende : les trois se lisent ensemble."""
    plaquette_, legende = _plaquette_et_legende(solde)
    n = solde["jours_restants"]
    st.markdown(f'<div class="arg-solde">{plaquette_}<div><strong>{n}</strong>'
                + tn("jour restant sur {total}", "jours restants sur {total}", n, total=solde["jours_acquis"] + solde["jours_reportes"])
                + f"{legende}</div></div>", unsafe_allow_html=True)
