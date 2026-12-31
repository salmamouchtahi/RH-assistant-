"""Page de discussion : affiche l'historique, la réponse et la demande de confirmation."""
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
                                "piece": None}


def _mettre_en_forme(resultat) -> str:
    texte = resultat.texte
    if resultat.sources:
        texte += "\n\n**Sources**\n" + "\n".join("- " + t(
            "[{numero}] {source}, section « {section} »", numero=s["numero"], source=s["source"],
            section=documents.titre_section(s["source"].removesuffix(".md"), s["section"])) for s in resultat.sources)
    if resultat.citations_inconnues:
        texte += "\n\n*" + t("Attention : cette réponse cite une source qui n'existe pas. Vérifiez-la.") + "*"
    return texte


def _recevoir(utilisateur: dict, resultat) -> None:
    """Enregistre l'échange si la réponse est finale ; sinon, garde la confirmation à l'écran."""
    chat = st.session_state["chat"]
    chat["resultat"] = resultat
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


# ---------- Conversations, à gauche de la discussion ----------

def _conversations(utilisateur: dict) -> None:
    actuelle = st.session_state["chat"]["conversation_id"]
    if st.button(t("Nouvelle conversation"), key="nouvelle", icon=":material/add_comment:"):
        _ouvrir(utilisateur, None)
        st.rerun()
    st.markdown(f"**{t('Historique')}**")
    anciennes = historique.lister(utilisateur["id"])
    if not anciennes:
        st.caption(t("Vos conversations apparaîtront ici. Elles sont gardées 90 jours."))
    for c in anciennes:
        if st.button(c["titre"], key=f"conversation_{c['id']}", type="primary" if c["id"] == actuelle else "secondary"):
            _ouvrir(utilisateur, c["id"])
            st.rerun()
    if actuelle is not None and st.button(t("Supprimer la conversation ouverte"), key="supprimer", icon=":material/delete:"):
        historique.supprimer(utilisateur["id"], actuelle)
        _ouvrir(utilisateur, None)
        st.rerun()


def _bulle(role: str, numero: int, texte: str):
    """La clé du conteneur porte le rôle (l'employé à droite, l'assistant à gauche) et le sens de lecture du texte."""
    sens = "rtl" if en_arabe(texte) else "ltr"
    icone = ":material/person:" if role == "user" else ":material/smart_toy:"
    return st.container(key=f"bulle_{role}_{numero}_{sens}").chat_message(role, avatar=icone)


def _ouvrir_document(code: str) -> None:
    st.session_state.update(page="Mes documents", section_documents="Documents et FAQ", document_ouvert=code)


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

    gauche, droite = st.columns([1, 3.1], gap="medium")
    with gauche, st.container(key="conversations"):
        _conversations(utilisateur)
    with droite, st.container(key="discussion"):
        _discussion(utilisateur, messages, rapide, ErreurLLM)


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
    fil = st.container(key="fil") if accueil else st.container(key="fil", height=480, border=False)
    with fil:
        for i, m in enumerate(messages):
            with _bulle(m["role"], i, m["contenu"]):
                st.markdown(lisible(m["contenu"]))
        if en_attente:
            with _bulle("user", len(messages), chat["question"]):
                st.markdown(lisible(chat["question"]))
            with _bulle("assistant", len(messages) + 1, t("Oui, envoyer la demande")):
                _confirmation(utilisateur, chat["resultat"].confirmation)
        elif chat["resultat"] is not None:
            for code in dict.fromkeys(s["source"].removesuffix(".md") for s in chat["resultat"].sources):
                st.button(t("Voir le document : {titre}", titre=documents.lire(code)["titre"]), key=f"source_{code}",
                          icon=":material/article:", on_click=_ouvrir_document, args=(code,))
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
        try:
            with st.spinner(t("Recherche en cours...")):
                resultat = chat["agent"].demander(texte)
        except erreur_llm as erreur:
            st.error(t("{erreur} Votre question n'a pas été enregistrée.", erreur=erreur))
            return
    chat["question"] = texte
    _recevoir(utilisateur, resultat)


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
    """Quatre petites boîtes de médicament : la bande de couleur porte l'icône."""
    theme.invite(t("Bonjour {prenom}, que voulez-vous savoir ?", prenom=utilisateur["nom"].split()[0]),
                 t("Posez votre question en bas de la page, ou ouvrez une de ces boîtes."))
    for debut in (0, 2):
        for i, colonne in enumerate(st.columns(2), debut):
            colonne.button(t(IDEES[i][1]), key=f"idee_{i}", icon=f":material/{IDEES[i][0]}:",
                           on_click=st.session_state.update, args=({"question_rapide": t(IDEES[i][1])},))
