"""« Mes documents » : politiques RH, questions fréquentes et fiches de paie."""
import streamlit as st

from interface.affichage import SECTIONS_DOCUMENTS, onglets
from interface.page_dossier import bloc_paie
from metier import documents
from langues import t


def _lire(code: str | None) -> None:
    st.session_state["document_ouvert"] = code


def page_documents(utilisateur: dict) -> None:
    section = onglets(SECTIONS_DOCUMENTS, "section_documents")
    if section == "Fiches de paie":
        bloc_paie(utilisateur["employe_id"])
        return
    ouvert = documents.lire(st.session_state.get("document_ouvert") or "")
    if ouvert:
        _lecture(ouvert)
    else:
        _listes()


def _lecture(document: dict) -> None:
    """Le document remplace la liste : on lit sans rien d'autre à l'écran."""
    st.button(t("Retour aux documents"), key="document_fermer", icon=":material/arrow_back:", on_click=_lire, args=(None,))
    with st.container(key="lecture"):
        st.markdown(document["texte"].replace("\n## ", "\n#### ").replace("# ", "### ", 1))


def _listes() -> None:
    try:
        from metier import pdf
    except ImportError:
        pdf = None
        st.warning(t("Téléchargement en PDF indisponible. Lancez : python -m pip install -r requirements.txt"))
    gauche, droite = st.columns([1.15, 1], gap="medium")
    with gauche, st.container(key="documents"):
        st.subheader(t("Documents RH"))
        with st.container(height=560, border=False, gap="xsmall"):
            for d in documents.lister():
                titre, fichier = st.columns([7, 1], vertical_alignment="center")
                titre.button(d["titre"], key=f"doc_{d['code']}", icon=":material/article:", on_click=_lire, args=(d["code"],))
                if pdf is None:
                    continue
                contenu = pdf.politique(d["titre"], d["texte"])
                fichier.download_button("", contenu, file_name=f"{d['code']}.pdf", mime="application/pdf",
                                        key=f"telecharger_{d['code']}", icon=":material/download:",
                                        help=t("Télécharger en PDF : {titre} ({ko} Ko)",
                                               titre=d["titre"], ko=max(1, round(len(contenu) / 1024))))
    with droite, st.container(key="faq"):
        st.subheader(t("Questions fréquentes"))
        for question, code, titre_section in documents.FAQ:
            with st.expander(t(question)):
                st.write(documents.reponse(code, titre_section))
                st.caption(t("Source : {titre}", titre=documents.lire(code)["titre"]))
