"""Page de discussion : affiche l'historique, la réponse et la demande de confirmation."""
import re
import time
from html import escape

import streamlit as st

from interface import theme
from interface.affichage import afficher_annonce, annoncer, en_arabe, lisible, periode
from metier import documents, historique, validation_conges as vc
from metier.conges import REMARQUE_JUSTIFICATIF, ErreurMetier
from langues import t

IDEES = [  # icône, question
    ("calendar_month", "Combien de jours de congé me reste-t-il ?"),
    ("celebration", "Je me marie : à combien de jours ai-je droit ?"),
    ("home_work", "Quelles sont les règles du télétravail ?"),
    ("receipt_long", "Quel était mon dernier salaire net ?"),
]


@st.cache_resource(show_spinner=False)      # message traduit : voir _ouvrir
def moteur_partage():
    """Chargé une fois pour tous. Une erreur n'est pas mise en cache : on réessaie à la visite suivante."""
    from ia.chargement import charger_moteur
    return charger_moteur()


def _ouvrir(utilisateur: dict, conversation_id: int | None) -> None:
    """Crée un agent pour cette conversation. Une confirmation en attente est abandonnée."""
    import config
    from ia.agent import Agent
    from ia.chargement import DocumentsIndisponibles

    moteur, avertissement = None, None
    try:
        with st.spinner(t("Chargement des documents...")):
            moteur = moteur_partage()
    except DocumentsIndisponibles as erreur:
        avertissement = t("Recherche dans les documents indisponible. {erreur}", erreur=erreur)
    agent = Agent(utilisateur["id"], config.creer_client(), config.MODELE, moteur)
    if conversation_id is not None:
        agent.reprendre(historique.lire(utilisateur["id"], conversation_id))
    st.session_state["chat"] = {"agent": agent, "conversation_id": conversation_id,
                                "question": None, "resultat": None, "avertissement": avertissement,
                                "piece": None, "panneau": None}


def _mettre_en_forme(resultat) -> str:
    texte = resultat.texte
    if resultat.sources:
        texte += "\n\n**Sources**\n" + "\n".join("- " + t(
            "[{numero}] {source}, section « {section} »", numero=s["numero"], source=s["source"],
            section=documents.titre_section(s["source"].removesuffix(".md"), s["section"])) for s in resultat.sources)
    if resultat.citations_inconnues:
        texte += "\n\n*" + t("Attention : cette réponse cite une source qui n'existe pas. Vérifiez-la.") + "*"
    return texte


_LIGNE_SOURCE = re.compile(r"^- \[(\d+)\] (\w+)\.md[,،] .*?[«“]\s*(.+?)\s*[»”]\s*$")


def sources_du_message(texte: str) -> list[dict]:
    """Sources d'une réponse enregistrée, relues dans sa liste « Sources » : elles restent dans l'historique."""
    _, trouve, liste = texte.rpartition("\n\n**Sources**\n")
    sources = []
    for ligne in liste.splitlines() if trouve else []:
        m = _LIGNE_SOURCE.match(ligne.strip())
        if m and documents.lire(m[2]):
            sources.append({"numero": int(m[1]), "source": f"{m[2]}.md",
                            "section": documents.section_francaise(m[2], m[3]) or m[3]})
    return sources


def _recevoir(utilisateur: dict, resultat) -> None:
    """Enregistre l'échange si la réponse est finale ; sinon, garde la confirmation à l'écran."""
    chat = st.session_state["chat"]
    chat["resultat"] = resultat
    chat["panneau"] = None                  # les numéros [n] du document ouvert ne valent que pour l'ancienne réponse
    if resultat.confirmation is None:
        texte = _mettre_en_forme(resultat)
        try:
            chat["conversation_id"] = historique.enregistrer(
                utilisateur["id"], chat["conversation_id"], chat["question"], texte)
        except historique.ConversationIntrouvable:   # supprimée entre-temps : on en crée une autre
            chat["conversation_id"] = historique.enregistrer(utilisateur["id"], None, chat["question"], texte)
        chat["question"] = None
    st.rerun()


def _attend_piece(demande: dict) -> bool:
    return REMARQUE_JUSTIFICATIF in demande["remarques"]


def _confirmation(utilisateur: dict, demande: dict) -> None:
    chat = st.session_state["chat"]
    st.warning(t("**À confirmer : {type}** du {date_debut} au {date_fin} ({nb_jours_ouvres} jour(s) ouvré(s))",
                 type=t(demande["type"]), date_debut=demande["date_debut"], date_fin=demande["date_fin"],
                 nb_jours_ouvres=demande["nb_jours_ouvres"]))
    if _attend_piece(demande):
        if chat["piece"]:
            st.text(t("📎 {nom} sera joint à cette demande.", nom=chat["piece"][0]))
        else:
            st.caption(t("Ajoutez le justificatif avec le trombone de la barre ci-dessous, ou remettez-le dans les 30 jours."))
    for remarque in demande["remarques"]:
        if remarque != REMARQUE_JUSTIFICATIF:
            st.write("⚠️ " + t(remarque))
    oui, non = st.columns(2)
    accord = oui.button(t("Oui, envoyer la demande"), key="oui", type="primary")
    refus = non.button(t("Non, annuler"), key="non")
    if not (accord or refus):
        return
    with st.spinner(t("Traitement...")):
        resultat = chat["agent"].confirmer(accord)
    if accord and chat["piece"] and _attend_piece(demande):
        numero = next((d["id"] for d in vc.historique(utilisateur) if d["statut"] == "en_attente" and
                       (d["type"], d["date_debut"], d["date_fin"]) ==
                       (demande["type"], demande["date_debut"], demande["date_fin"])), None)
        if numero is not None:                    # None : demande refusée par une règle, l'agent l'explique déjà
            _remettre(utilisateur, numero)
            if resultat.texte:
                resultat.texte += "\n\n" + t("Justificatif joint à la demande n° {numero}.", numero=numero)
    _recevoir(utilisateur, resultat)


# ---------- Justificatif : ajouté avec le trombone, gardé en session, jamais transmis au LLM ----------

def _lire_saisie(saisie) -> tuple[str, tuple[str, bytes] | None, bytes | None]:
    """Texte, fichier et enregistrement de la barre de question. Chacun peut manquer."""
    if saisie is None or isinstance(saisie, str):
        return (saisie or "").strip(), None, None
    fichiers, son = saisie.files or [], saisie.get("audio")
    return ((saisie.text or "").strip(), (fichiers[0].name, fichiers[0].getvalue()) if fichiers else None,
            son.getvalue() if son else None)


def _remettre(utilisateur: dict, numero: int) -> None:
    chat = st.session_state["chat"]
    vc.ajouter_justificatif(utilisateur, numero, *chat["piece"])
    chat["piece"] = None
    annoncer(t("Justificatif joint à la demande n° {numero}.", numero=numero))


def _piece_a_placer(utilisateur: dict) -> None:
    """Un justificatif remis ne se remplace pas : l'employé choisit donc lui-même la demande."""
    chat = st.session_state["chat"]
    attendus = [d for d in vc.historique(utilisateur) if not d["justificatif"] and vc.justificatif_attendu(d)]
    with st.container(key="piece"):
        st.text(f"📎 {chat['piece'][0]}")
        if not attendus:
            st.write(t("Aucune demande n'attend ce document. Demandez votre congé ci-dessous : je le joindrai à la confirmation."))
        for d in attendus:
            if st.button(t("Joindre à la demande n° {id} : {periode}",
                           id=d["id"], periode=periode(d)), key=f"joindre_{d['id']}", type="primary"):
                try:
                    _remettre(utilisateur, d["id"])
                except ErreurMetier as erreur:
                    st.error(str(erreur))
                    return
                echange = [{"role": "user", "contenu": t("J'ai joint le justificatif de la demande n° {id}.", id=d["id"])},
                           {"role": "assistant", "contenu": t(
                               "Bien reçu : le justificatif de la demande n° {id} est transmis au service RH.", id=d["id"])}]
                chat["conversation_id"] = historique.enregistrer(
                    utilisateur["id"], chat["conversation_id"], *(m["contenu"] for m in echange))
                chat["agent"].reprendre(echange)      # l'assistant sait que le document est remis, sans l'avoir lu
                chat["resultat"] = None
                st.rerun()
        if st.button(t("Retirer le document"), key="piece_retirer", icon=":material/close:"):
            chat["piece"] = None
            st.rerun()


# ---------- Conversations, à gauche de la discussion : ouvrir, renommer, épingler, supprimer ----------

def _fermer_menus() -> None:
    """Un menu « ⋯ » reste ouvert tant que sa clé ne change pas : chaque action en donne une nouvelle."""
    st.session_state["menus"] = st.session_state.get("menus", 0) + 1
    st.session_state.pop("suppression", None)


def _debut_renommage(conversation: dict) -> None:
    _fermer_menus()
    st.session_state.update(renommage=conversation["id"], **{f"titre_{conversation['id']}": conversation["titre"]})
    st.session_state.pop("erreur_titre", None)


def _enregistrer_titre(utilisateur: dict, conversation_id: int) -> None:
    try:
        historique.renommer(utilisateur["id"], conversation_id, st.session_state.get(f"titre_{conversation_id}", ""))
    except historique.TitreInvalide as erreur:
        st.session_state["erreur_titre"] = str(erreur)
        return
    st.session_state.pop("renommage", None)
    st.session_state.pop("erreur_titre", None)


def _annuler_renommage() -> None:
    st.session_state.pop("renommage", None)
    st.session_state.pop("erreur_titre", None)


def _epingler(utilisateur: dict, conversation: dict) -> None:
    historique.epingler(utilisateur["id"], conversation["id"], not conversation["epinglee"])
    _fermer_menus()


def _renommage(utilisateur: dict, conversation: dict) -> None:
    cid = conversation["id"]
    with st.container(key=f"renommer_{cid}"):
        st.text_input(t("Titre de la conversation"), key=f"titre_{cid}", max_chars=historique.LONGUEUR_TITRE,
                      label_visibility="collapsed", on_change=_enregistrer_titre, args=(utilisateur, cid))
        if "erreur_titre" in st.session_state:
            st.caption(st.session_state["erreur_titre"])
        with st.container(horizontal=True, gap="small"):
            st.button(t("Enregistrer"), key=f"enregistrer_titre_{cid}", type="primary",
                      on_click=_enregistrer_titre, args=(utilisateur, cid))
            st.button(t("Annuler"), key=f"annuler_titre_{cid}", on_click=_annuler_renommage)


def _ligne(utilisateur: dict, conversation: dict, actuelle: int | None) -> None:
    cid = conversation["id"]
    if st.session_state.get("renommage") == cid:
        _renommage(utilisateur, conversation)
        return
    with st.container(key=f"ligne_{cid}", horizontal=True, wrap=False, gap=None, vertical_alignment="center"):
        if st.button(conversation["titre"], key=f"conversation_{cid}", width="stretch",
                     type="primary" if cid == actuelle else "secondary"):
            _ouvrir(utilisateur, cid)
            st.rerun()
        with st.popover("", icon=":material/more_horiz:", type="tertiary",
                        key=f"menu_{cid}_{st.session_state.get('menus', 0)}"):
            st.button(t("Renommer"), key=f"renommer_bouton_{cid}", icon=":material/edit:",
                      on_click=_debut_renommage, args=(conversation,))
            st.button(t("Désépingler") if conversation["epinglee"] else t("Épingler"), key=f"epingler_{cid}",
                      icon=":material/keep_off:" if conversation["epinglee"] else ":material/keep:",
                      on_click=_epingler, args=(utilisateur, conversation))
            if st.session_state.get("suppression") != cid:
                st.button(t("Supprimer"), key=f"supprimer_{cid}", icon=":material/delete:",
                          on_click=st.session_state.update, args=({"suppression": cid},))
                return
            st.caption(t("Supprimer définitivement cette conversation ?"))
            if st.button(t("Oui, supprimer"), key=f"confirmer_suppression_{cid}", type="primary"):
                historique.supprimer(utilisateur["id"], cid)
                _fermer_menus()
                if cid == actuelle:
                    _ouvrir(utilisateur, None)
                st.rerun()


def _conversations(utilisateur: dict, anciennes: list[dict]) -> None:
    actuelle = st.session_state["chat"]["conversation_id"]
    if st.button(t("Nouvelle conversation"), key="nouvelle", icon=":material/add_comment:"):
        _ouvrir(utilisateur, None)
        st.rerun()
    if not anciennes:
        st.caption(t("Vos conversations apparaîtront ici. Elles sont gardées 90 jours."))
    epinglees = [c for c in anciennes if c["epinglee"]]
    with st.container(key="liste_conversations", height=520, border=False, gap=None):     # défile, la carte garde sa taille
        for titre, groupe in ((t("Épinglées"), epinglees),
                              (t("Récentes") if epinglees else t("Historique"), [c for c in anciennes if not c["epinglee"]])):
            if groupe:
                st.markdown(f'<p class="arg-groupe">{titre}</p>', unsafe_allow_html=True)
            for c in groupe:
                _ligne(utilisateur, c, actuelle)


def _basculer_historique() -> None:
    """L'historique et le document source ne s'ouvrent jamais ensemble : la discussion garde sa place."""
    chat = st.session_state["chat"]
    if chat["panneau"]:
        chat["panneau"] = None
        st.session_state["historique_visible"] = True
    else:
        st.session_state["historique_visible"] = not st.session_state.get("historique_visible", True)


def _barre(utilisateur: dict, anciennes: list[dict], historique_visible: bool) -> None:
    """Au-dessus de la discussion : afficher ou masquer l'historique, et le titre de la conversation ouverte."""
    actuelle = st.session_state["chat"]["conversation_id"]
    with st.container(key="barre_chat", horizontal=True, vertical_alignment="center", gap="small"):
        st.button("", key="basculer_historique", type="tertiary", on_click=_basculer_historique,
                  icon=":material/left_panel_close:" if historique_visible else ":material/left_panel_open:",
                  help=t("Masquer l'historique") if historique_visible else t("Afficher l'historique"))
        if not historique_visible and st.button("", key="nouvelle_barre", type="tertiary", icon=":material/edit_square:",
                                                help=t("Nouvelle conversation")):
            _ouvrir(utilisateur, None)
            st.rerun()
        titre = next((c["titre"] for c in anciennes if c["id"] == actuelle), None)
        if titre:
            st.markdown(f'<p class="arg-titre-conversation">{escape(titre)}</p>', unsafe_allow_html=True)


def _bulle(role: str, numero: int, texte: str):
    """La clé du conteneur porte le rôle (l'employé à droite, l'assistant à gauche) et le sens de lecture du texte."""
    sens = "rtl" if en_arabe(texte) else "ltr"
    icone = ":material/person:" if role == "user" else ":material/smart_toy:"
    return st.container(key=f"bulle_{role}_{numero}_{sens}").chat_message(role, avatar=icone)


# ---------- Document source, dans un panneau à droite de la discussion ----------

def _basculer_document(code: str, sources: list[dict], origine: int | None = None) -> None:
    """Ouvre le document à côté de la réponse, ou le ferme s'il est déjà ouvert. origine : numéro du message cité."""
    chat = st.session_state["chat"]
    if chat["panneau"] and (chat["panneau"]["code"], chat["panneau"].get("origine")) == (code, origine):
        chat["panneau"] = None
        return
    chat["panneau"] = {"code": code, "defiler": True, "origine": origine,
                       "cites": [s for s in sources if s["source"].removesuffix(".md") == code]}


def _fermer_document() -> None:
    st.session_state["chat"]["panneau"] = None


def _passages(code: str, cites: list[dict]) -> tuple[str, list[tuple[str, str, list[int]]]]:
    """En-tête du document, puis chaque section « ## » : titre, contenu et numéros [n] qui la citent."""
    entete, *sections = documents.lire(code)["texte"].split("\n## ")
    numeros: dict[str, list[int]] = {}
    for s in cites:                          # la section citée est nommée en français ; le document suit la langue
        numeros.setdefault(documents.titre_section(code, s["section"]), []).append(s["numero"])
    resultat = []
    for bloc in sections:
        titre, _, contenu = bloc.partition("\n")
        resultat.append((titre.strip(), contenu.strip(), sorted(set(numeros.get(titre.strip(), [])))))
    return entete, resultat


def _panneau(panneau: dict) -> None:
    code = panneau["code"]
    document = documents.lire(code)
    if document is None:
        _fermer_document()
        st.session_state.pop("dernier_panneau", None)
        return
    entete, sections = _passages(code, panneau["cites"])
    with st.container(key="panneau_source"):
        st.markdown(f'<span class="arg-doc" data-code="{code}" data-origine="{panneau.get("origine", "")}"></span>',
                    unsafe_allow_html=True)
        titre, fermer = st.columns([8, 1], vertical_alignment="center")
        titre.markdown(f"**{document['titre']}**")
        fermer.button("", key="panneau_fermer", icon=":material/close:", help=t("Fermer le document"),
                      on_click=_fermer_document)
        if any(n for *_, n in sections):
            st.caption(t("Les passages surlignés sont ceux que l'assistant a utilisés pour répondre."))
        with st.container(key="panneau_texte", height=560, border=False):
            st.markdown(entete.replace("# ", "### ", 1))
            premier = None
            for i, (titre_section, contenu, numeros) in enumerate(sections):
                if not numeros:
                    st.markdown(f"#### {titre_section}\n\n{contenu}")
                    continue
                premier = i if premier is None else premier
                with st.container(key=f"passage_cite_{i}"):
                    st.markdown(f'<span class="arg-cite">{t("Passage cité")} '
                                f'{" ".join(f"[{n}]" for n in numeros)}</span>', unsafe_allow_html=True)
                    st.markdown(f"#### {titre_section}\n\n{contenu}")
    if premier is not None and panneau.pop("defiler", False):
        _defiler_vers(f"st-key-passage_cite_{premier}")


_SCRIPT_CLICS = """<script>
/* Clics instantanés sur la disposition de la discussion. Le clic part au serveur comme avant ; le navigateur
   n'attend pas sa réponse pour faire glisser les colonnes : il prévoit la même disposition que page_chat.py
   (« etat ») et la réponse du serveur la confirme. Rien d'autre ne change. */
if (!window.argClics) {
  window.argClics = true;
  const etat = () => document.querySelector(".st-key-disposition .arg-etat");
  const mettre = (e, nom) => { e.className = e.className.replace(/arg-etat-\\w+/, "arg-etat-" + nom); };
  const sansDocument = e => e.dataset.historique === "1" ? "historique" : "seule";
  document.addEventListener("click", ev => {
    const e = etat(), bouton = ev.target.closest("button");
    if (!e || !bouton || bouton.disabled) return;
    const cle = [...(bouton.closest("[class*='st-key-']")?.classList || [])].find(c => c.startsWith("st-key-")) || "";
    const actuel = (e.className.match(/arg-etat-(\\w+)/) || [])[1];
    const source = cle.match(/^st-key-source_(?:(\\d+)_)?(.+)$/);
    if (source) {
      if (bouton.getAttribute("kind") === "primary") { mettre(e, sansDocument(e)); return; }   // déjà ouvert : se ferme
      const doc = document.querySelector(".st-key-disposition .arg-doc");
      const disposition = document.querySelector(".st-key-disposition");
      if (!doc || doc.dataset.code !== source[2]) {              // autre document : caché jusqu'à son arrivée
        disposition.classList.add("arg-chargement");
        const fin = Date.now() + 4000;
        (function attendre() {
          const d = document.querySelector(".st-key-disposition .arg-doc");
          if ((d && d.dataset.code === source[2]) || Date.now() > fin) disposition.classList.remove("arg-chargement");
          else requestAnimationFrame(attendre);
        })();
      }
      mettre(e, "document");
    } else if (cle === "st-key-panneau_fermer") {
      mettre(e, sansDocument(e));
    } else if (cle === "st-key-basculer_historique") {
      if (actuel === "document") { e.dataset.historique = "1"; mettre(e, "historique"); }
      else { e.dataset.historique = actuel === "historique" ? "0" : "1"; mettre(e, actuel === "historique" ? "seule" : "historique"); }
    }
  }, true);
}
</script>"""


def _clics_instantanes() -> None:
    st.html(_SCRIPT_CLICS, unsafe_allow_javascript=True)


def _defiler_vers(classe: str) -> None:
    """Amène le premier passage cité en haut du panneau, sans faire défiler la page. Attend la fin du glissement
    du panneau : avant, la position du passage bouge encore."""
    st.html(f"""<script>
    setTimeout(function essayer(n) {{
      const cible = document.querySelector(".{classe}");
      if (!cible) {{ if (n < 40) setTimeout(() => essayer(n + 1), 50); return; }}
      let cadre = cible.parentElement;
      while (cadre && !(cadre.scrollHeight > cadre.clientHeight && /auto|scroll/.test(getComputedStyle(cadre).overflowY)))
        cadre = cadre.parentElement;
      if (cadre) cadre.scrollTo({{top: cadre.scrollTop + cible.getBoundingClientRect().top - cadre.getBoundingClientRect().top - 8,
                                  behavior: "smooth"}});
    }}, 480, 0);
    </script>""", unsafe_allow_javascript=True)


def page_chat(utilisateur: dict) -> None:
    rapide = st.session_state.pop("question_rapide", None)      # question posée depuis l'accueil ou une suggestion
    try:
        if "chat" not in st.session_state:
            _ouvrir(utilisateur, None)
        chat = st.session_state["chat"]
        messages = historique.lire(utilisateur["id"], chat["conversation_id"]) if chat["conversation_id"] else []
    except historique.ConversationIntrouvable:      # supprimée ou expirée entre-temps
        _ouvrir(utilisateur, None)
        st.rerun()
    except ImportError as erreur:
        st.error(t("Bibliothèque manquante ({name}). Lancez : python -m pip install -r requirements.txt", name=erreur.name))
        return
    except Exception as erreur:
        if type(erreur).__name__ != "ErreurConfiguration":
            raise
        st.error(str(erreur))
        return

    from ia.llm import ErreurLLM

    anciennes = historique.lister(utilisateur["id"])
    panneau = st.session_state["chat"]["panneau"]
    if panneau:
        st.session_state["dernier_panneau"] = panneau
    historique_visible = st.session_state.setdefault("historique_visible", True) and not panneau
    etat = "document" if panneau else "historique" if historique_visible else "seule"
    # Les trois colonnes restent toujours à l'écran, avec leur contenu : seule leur largeur change, et le CSS
    # l'anime (interface/styles/4_pages.css, « Disposition »). Rien n'apparaît ni ne disparaît d'un coup.
    # Numéro de passage : le repère change à chaque fois, le serveur corrige donc toujours ce que le navigateur a prévu.
    passage = st.session_state["passage_chat"] = st.session_state.get("passage_chat", 0) + 1
    with st.container(key="disposition"):
        st.markdown(f'<span class="arg-etat arg-etat-{etat}" data-historique="{int(st.session_state["historique_visible"])}" '
                    f'data-passage="{passage}"></span>', unsafe_allow_html=True)
        _clics_instantanes()
        gauche, droite, document = st.columns(3, gap=None)
        with gauche, st.container(key="conversations"):
            _conversations(utilisateur, anciennes)
        with droite, st.container(key="discussion_colonne"):
            _barre(utilisateur, anciennes, historique_visible)
            with st.container(key="discussion"):
                _discussion(utilisateur, messages, rapide, ErreurLLM)
        affiche = st.session_state["chat"]["panneau"] or st.session_state.get("dernier_panneau")
        if affiche:                              # fermé, le dernier document reste dessous le temps de glisser
            with document:
                _panneau(affiche)


def _discussion(utilisateur: dict, messages: list[dict], rapide: str | None, erreur_llm: type) -> None:
    chat = st.session_state["chat"]
    afficher_annonce()
    if chat["avertissement"]:
        st.warning(chat["avertissement"])

    en_attente = chat["resultat"] is not None and chat["resultat"].confirmation is not None
    accueil = not messages and not en_attente and not rapide
    if accueil:
        _exemples(utilisateur)
    # Le fil défile dans son cadre : la barre de question reste toujours visible.
    fil = st.container(key="fil") if accueil else st.container(key="fil", height=480, border=False, autoscroll=True)
    with fil:
        derniere = max((i for i, m in enumerate(messages) if m["role"] == "assistant"), default=None)
        for i, m in enumerate(messages):
            with _bulle(m["role"], i, m["contenu"]):
                st.markdown(lisible(m["contenu"]))
            if m["role"] == "assistant" and i != derniere:        # la dernière a sa barre au-dessus de la question
                _pastilles(sources_du_message(m["contenu"]), i)
        if en_attente:
            with _bulle("user", len(messages), chat["question"]):
                st.markdown(lisible(chat["question"]))
            with _bulle("assistant", len(messages) + 1, t("Oui, envoyer la demande")):
                _confirmation(utilisateur, chat["resultat"].confirmation)
    if not en_attente:
        if chat["resultat"] is not None and chat["resultat"].sources:
            _sources(chat, chat["resultat"].sources)
        elif chat["resultat"] is None and derniere is not None:           # conversation rouverte depuis l'historique
            _sources(chat, sources_du_message(messages[derniere]["contenu"]))
    if chat["piece"] and not en_attente:
        _piece_a_placer(utilisateur)

    # Pendant une confirmation, la barre ne sert qu'à ajouter le justificatif attendu.
    piece_attendue = en_attente and _attend_piece(chat["resultat"].confirmation) and not chat["piece"]
    texte, piece, son = _lire_saisie(st.chat_input(
        t("Ajoutez votre justificatif avec le trombone") if piece_attendue else t("Écrivez votre question, ou dictez-la : français, anglais, darija"),
        key="saisie", accept_file=True, file_type=list(vc.FORMATS), accept_audio=not en_attente,
        disabled=en_attente and not piece_attendue))
    texte = texte or rapide
    if piece:
        try:
            vc.controler_justificatif(*piece)         # un mauvais fichier n'envoie rien, pas même la question
        except ErreurMetier as erreur:
            st.error(str(erreur))
            return
        chat["piece"] = piece
        if en_attente or not (texte or son):
            st.rerun()
    if son and not en_attente:
        dictee = _transcrire(son)
        if dictee is None:
            return
        texte = f"{texte or ''} {dictee}".strip()
    if not texte:
        return
    if en_attente:
        st.info(t("Répondez d'abord à la confirmation ci-dessus, puis posez votre question."))
        return
    with fil:
        with _bulle("user", len(messages), texte):
            st.markdown(lisible(texte))
        with _bulle("assistant", len(messages) + 1, texte):      # la réponse s'écrit ici, au fur et à mesure
            zone = st.empty()
        zone.markdown(f'<span class="arg-ecrit"><i></i><i></i><i></i></span> {t("Recherche en cours...")}',
                      unsafe_allow_html=True)
        try:
            resultat = chat["agent"].demander(texte, en_direct=_ecriture_en_direct(zone))
        except erreur_llm as erreur:
            zone.error(t("{erreur} Votre question n'a pas été enregistrée.", erreur=erreur))
            return
    chat["question"] = texte
    _recevoir(utilisateur, resultat)


def _sources(chat: dict, sources: list[dict]) -> None:
    """Documents cités par la dernière réponse, hors du fil qui défile : toujours visibles au-dessus de la barre."""
    if not sources:
        return
    ouvert = chat["panneau"] and chat["panneau"].get("origine") is None and chat["panneau"]["code"]
    with st.container(key="sources_reponse", horizontal=True, vertical_alignment="center", gap="small"):
        st.markdown(f'<span class="arg-sources">{t("Sources de la réponse")}</span>', unsafe_allow_html=True)
        for code in dict.fromkeys(s["source"].removesuffix(".md") for s in sources):
            st.button(documents.lire(code)["titre"], key=f"source_{code}", icon=":material/article:",
                      type="primary" if code == ouvert else "secondary", help=t("Voir le document : {titre}",
                                                                              titre=documents.lire(code)["titre"]),
                      on_click=_basculer_document, args=(code, sources))


def _pastilles(sources: list[dict], numero: int) -> None:
    """Sous une réponse plus ancienne : ses documents, pour les rouvrir à tout moment."""
    if not sources:
        return
    panneau = st.session_state["chat"]["panneau"] or {}
    with st.container(key=f"sources_message_{numero}", horizontal=True, gap="small"):
        for code in dict.fromkeys(s["source"].removesuffix(".md") for s in sources):
            titre = documents.lire(code)["titre"]
            st.button(titre, key=f"source_{numero}_{code}", icon=":material/article:",
                      type="primary" if (panneau.get("code"), panneau.get("origine")) == (code, numero) else "secondary",
                      help=t("Voir le document : {titre}", titre=titre), on_click=_basculer_document,
                      args=(code, sources, numero))


def _ecriture_en_direct(zone):
    """Affiche le texte que le LLM est en train d'écrire. Au plus vingt fois par seconde : le navigateur suit."""
    dernier = [0.0]

    def ecrire(partiel: str) -> None:
        maintenant = time.monotonic()
        if maintenant - dernier[0] >= .05:
            dernier[0] = maintenant
            zone.markdown(lisible(partiel) + " ▍")
    return ecrire


def _transcrire(son: bytes) -> str | None:
    """Texte de la question dictée. En cas d'échec, affiche la raison et renvoie None : l'assistant ne reçoit rien."""
    from config import ErreurConfiguration
    from ia.llm import ErreurLLM
    from ia.transcription import ErreurAudio, transcrire
    try:
        with st.spinner(t("Transcription en cours...")):
            return transcrire(son)
    except (ErreurAudio, ErreurLLM, ErreurConfiguration) as erreur:
        st.error(str(erreur))
        return None


def _exemples(utilisateur: dict) -> None:
    """Quatre suggestions : la question en haut, son icône en bas."""
    theme.invite(t("Bonjour {prenom}, que voulez-vous savoir ?", prenom=utilisateur["nom"].split()[0]),
                 t("Posez votre question ci-dessous, ou choisissez une suggestion."))
    for debut in (0, 2):
        for i, colonne in enumerate(st.columns(2), debut):
            colonne.button(t(IDEES[i][1]), key=f"idee_{i}", icon=f":material/{IDEES[i][0]}:",
                           on_click=st.session_state.update, args=({"question_rapide": t(IDEES[i][1])},))
