"""Pilote app.py sans navigateur, avec un faux LLM (nécessite Streamlit, pas de clé)."""
from streamlit.testing.v1 import AppTest

import config
from donnees.base_donnees import DOSSIER, ouvrir
from metier import documents
from tests.faux import Appel, FauxLLM
from donnees.initialiser_base import MOT_DE_PASSE_DEMO, initialiser

llm = FauxLLM()
config.creer_client = lambda *_: llm      # aucun appel réel, même si votre .env contient une clé


def menu(app: AppTest) -> list[str]:
    return [b.label for b in app.button if (b.key or "").startswith("nav_")]


def cliquer(app: AppTest, label: str) -> AppTest:
    return next(b for b in app.button if b.label == label).click().run()


def ouvrir_session(email: str, mot_de_passe: str) -> AppTest:
    app = AppTest.from_file(str(DOSSIER / "app.py"), default_timeout=120).run()
    app.text_input(key="c_email").input(email)
    app.text_input(key="c_mdp").input(mot_de_passe)
    return cliquer(app, "Se connecter")


def controle(nom: str, condition: bool) -> None:
    if not condition:
        raise SystemExit(f"ECHEC : {nom}")
    print("OK :", nom)


def nb_conges() -> int:
    with ouvrir() as c:
        return c.execute("SELECT COUNT(*) FROM conges WHERE employe_id = 2").fetchone()[0]


initialiser()

app = ouvrir_session("youssef.alami@argane.example", "faux")
controle("mauvais mot de passe : message d'erreur", len(app.error) == 1)

app = ouvrir_session("youssef.alami@argane.example", MOT_DE_PASSE_DEMO)
controle("Youssef arrive sur l'accueil", not app.exception and "Bonjour Youssef" in "".join(m.value for m in app.markdown))
controle("Youssef ne voit ni l'espace RH ni « Mon équipe »", menu(app) == [
    "Accueil", "Mon assistant RH", "Mes demandes", "Mes documents", "Profil", "Se déconnecter"])
app.session_state["page"] = "Espace RH"
app.run()
controle("page RH forcée : retour à l'accueil", "Bonjour Youssef" in "".join(m.value for m in app.markdown))
cliquer(app, "Mon assistant RH")
controle("la discussion s'ouvre", not app.exception and app.title[0].value == "Mon assistant RH")

llm.reponses = [[Appel("a", "consulter_solde", annee=2026)], "Il vous reste 7 jours."]
app.chat_input[0].set_value("Combien de jours me reste-t-il ?").run()
controle("question et réponse affichées", not app.exception and len(app.chat_message) == 2
         and app.chat_message[1].markdown[0].value == "Il vous reste 7 jours.")

avant = nb_conges()
llm.reponses = [[Appel("b", "soumettre_conge", type_code="CM", date_debut="2027-06-07",
                       date_fin="2027-06-11", motif="")], "Votre demande est enregistrée."]
app.chat_input[0].set_value("Pose mon congé de mariage du 7 au 11 juin 2027").run()
controle("confirmation demandée, rien n'est écrit", not app.exception and nb_conges() == avant)
app.button(key="oui").click().run()
controle("« Oui » : la demande est écrite", not app.exception and nb_conges() == avant + 1)
controle("les deux échanges sont dans l'historique", len(app.chat_message) == 4)

from ia.agent import Resultat
chat = app.session_state["chat"]
chat["resultat"] = Resultat(texte="Deux jours par semaine [1].", sources=[
    {"numero": 1, "source": "teletravail.md", "section": "Nombre de jours par semaine"}])
app.session_state["chat"] = chat
app.run()
app.button(key="source_teletravail").click().run()
textes = [m.value for m in app.markdown]
controle("source : le document s'ouvre à côté de la discussion", not app.exception
         and app.session_state["page"] == "Mon assistant RH" and app.session_state["chat"]["panneau"]["code"] == "teletravail")
controle("le passage cité est surligné, et lui seul",
         sum("Passage cité" in m for m in textes) == 1 and any("[1]" in m and "Passage cité" in m for m in textes)
         and any("Nombre de jours par semaine" in m for m in textes) and any("Lieu de télétravail" in m for m in textes))
app.button(key="source_teletravail").click().run()
controle("un second clic referme le document", app.session_state["chat"]["panneau"] is None)
app.button(key="source_teletravail").click().run()
def disposition(app) -> str:
    """État des trois colonnes : le CSS en déduit leurs largeurs (historique, seule ou document)."""
    return next(m.value.split("arg-etat-")[1].split('"')[0] for m in app.markdown
                if m.value.startswith('<span class="arg-etat '))


controle("document ouvert : l'historique se replie", disposition(app) == "document")
app.button(key="panneau_fermer").click().run()
controle("la croix referme le document, l'historique revient", not app.exception
         and app.session_state["chat"]["panneau"] is None and disposition(app) == "historique")

app.button(key="basculer_historique").click().run()
controle("l'historique se masque", not app.exception and disposition(app) == "seule"
         and any(b.key == "nouvelle_barre" for b in app.button))
app.button(key="basculer_historique").click().run()
controle("et se réaffiche", disposition(app) == "historique")

from metier import historique  # noqa: E402
with ouvrir() as c:      # Youssef est l'employé n° 2
    youssef = c.execute("SELECT id FROM utilisateurs WHERE employe_id = 2").fetchone()[0]
cid = app.session_state["chat"]["conversation_id"]
app.button(key=f"renommer_bouton_{cid}").click().run()
app.text_input(key=f"titre_{cid}").input("   ").run()
controle("⋯ > Renommer : titre vide refusé", any(b.key == f"enregistrer_titre_{cid}" for b in app.button)
         and historique.lister(youssef)[0]["titre"] != "")
app.text_input(key=f"titre_{cid}").input("Mon mariage").run()      # Entrée enregistre
controle("⋯ > Renommer", not app.exception and historique.lister(youssef)[0]["titre"] == "Mon mariage"
         and any(b.label == "Mon mariage" for b in app.button))
app.button(key=f"epingler_{cid}").click().run()
controle("⋯ > Épingler", historique.lister(youssef)[0]["epinglee"] and "Épinglées" in "".join(m.value for m in app.markdown))
app.button(key=f"supprimer_{cid}").click().run()
controle("⋯ > Supprimer demande une confirmation", historique.lister(youssef) and
         any(b.key == f"confirmer_suppression_{cid}" for b in app.button))
app.button(key=f"confirmer_suppression_{cid}").click().run()
controle("suppression confirmée : nouvelle conversation", not app.exception and historique.lister(youssef) == []
         and app.session_state["chat"]["conversation_id"] is None)

ancienne = historique.enregistrer(youssef, None, "Télétravail ?", "Deux jours [1].\n\n**Sources**\n"
                                  "- [1] teletravail.md, section « Nombre de jours par semaine »")
historique.enregistrer(youssef, ancienne, "Et les congés ?", "Demandez-les à l'avance [2].\n\n**Sources**\n"
                       "- [2] conges_annuels.md, section « Délai pour déposer une demande »")
app.run()
app.button(key=f"conversation_{ancienne}").click().run()
controle("conversation rouverte : ses sources sont toujours là", not app.exception
         and any(b.key == "source_conges_annuels" for b in app.button) and any(b.key == "source_1_teletravail" for b in app.button))
app.button(key="source_1_teletravail").click().run()
panneau = app.session_state["chat"]["panneau"]
controle("la source d'une ancienne réponse ouvre son document, passage surligné", not app.exception
         and panneau["code"] == "teletravail" and panneau["cites"][0]["section"] == "Nombre de jours par semaine"
         and any("Passage cité" in m.value for m in app.markdown))
app.button(key="source_conges_annuels").click().run()
controle("la barre ouvre le document de la dernière réponse", app.session_state["chat"]["panneau"]["code"] == "conges_annuels")
app.button(key="panneau_fermer").click().run()
app.button(key="nouvelle").click().run()
historique.supprimer(youssef, ancienne)

for page in ("Mes demandes", "Mes documents", "Profil"):
    cliquer(app, page)
    controle(f"{page} s'affiche", not app.exception and app.title[0].value == page)
controle("le profil montre les dernières activités", "Demande de congé envoyée" in "".join(m.value for m in app.markdown))

cliquer(app, "Accueil")
app.button(key="rapide_1").click().run()
controle("raccourci « Voir ma fiche de paie »", not app.exception and "Salaire net" in [m.label for m in app.metric])
cliquer(app, "Accueil")
app.button(key="rapide_4").click().run()
controle("raccourci « Contacter le service RH »", app.session_state["section_demandes"] == "Réclamations")
app.button(key="nav_3").click().run()
app.button(key="section_documents_0").click().run()
app.button(key="doc_conges_annuels").click().run()
controle("un document s'ouvre", not app.exception and "Report des jours non pris" in "".join(m.value for m in app.markdown))
controle("chaque question de la FAQ a une réponse", all(len(documents.reponse(c, s)) > 50 for _, c, s in documents.FAQ))

app.button(key="ouvrir_profil").click().run()
controle("un clic sur son nom ouvre son profil", not app.exception and app.title[0].value == "Profil")

cliquer(app, "Accueil")
controle("une seule entrée de question sur l'accueil", len(app.text_input) == 1 and len(app.chat_input) == 0)
llm.reponses = ["Bonjour, je vous écoute."]
app.text_input(key="recherche").input("Bonjour")
cliquer(app, "Demander")
controle("la question de l'accueil arrive chez l'assistant", not app.exception and app.title[0].value == "Mon assistant RH"
         and "Bonjour, je vous écoute." in "".join(m.value for m in app.markdown))

print("--- Justificatif dans la discussion ---")
def depot(numero: int) -> tuple:
    with ouvrir() as c:
        ligne = c.execute("SELECT nom_fichier FROM justificatifs_conges WHERE conge_id = ?", (numero,)).fetchone()
    return tuple(ligne) if ligne else ()


def dernier_conge() -> int:
    with ouvrir() as c:
        return c.execute("SELECT MAX(id) FROM conges").fetchone()[0]


app.button(key="nouvelle").click().run()
controle("nouvelle conversation : quatre exemples", sum((b.key or "").startswith("idee_") for b in app.button) == 4)
llm.reponses = ["Voici les règles."]
app.button(key="idee_2").click().run()
controle("un exemple pose la question", not app.exception and "Voici les règles." in "".join(m.value for m in app.markdown))
controle("les outils utilisés ne sont pas affichés", len(app.code) == 0 and len(app.expander) == 0)
if hasattr(app.chat_input[0], "upload"):      # AppTest gère le trombone dans les versions récentes de Streamlit
    def joindre(nom: str, contenu: bytes, texte: str | None = None) -> None:
        app.chat_input[0].upload(nom, contenu, "application/pdf")
        if texte:
            app.chat_input[0].set_value(texte)
        app.run()

    ancien, avant, questions = dernier_conge(), nb_conges(), len(llm.recus)
    joindre("photo.pdf", b"pas un pdf", "Voici mon document")
    controle("mauvais document : refusé, la question n'est pas envoyée",
             "PDF" in "".join(e.value for e in app.error) and len(llm.recus) == questions)
    joindre("acte.pdf", b"%PDF-1.4 acte")
    controle("document seul : l'employé choisit la demande, rien n'est encore joint", not app.exception and depot(ancien) == ())
    app.button(key=f"joindre_{ancien}").click().run()
    controle("document remis pour une demande déjà envoyée", not app.exception and depot(ancien) == ("acte.pdf",))
    joindre("perdu.pdf", b"%PDF-1.4 x")
    app.button(key="piece_retirer").click().run()
    controle("un document ajouté par erreur se retire", not app.exception and "piece_retirer" not in [b.key for b in app.button])

    conge = dict(type_code="CE", motif="")
    llm.reponses = [[Appel("c", "soumettre_conge", date_debut="2027-09-06", date_fin="2027-09-07", **conge)], "C'est enregistré."]
    joindre("mariage.pdf", b"%PDF-1.4 mariage", "Ma fille se marie les 6 et 7 septembre 2027")
    controle("question et document ensemble : confirmation demandée", nb_conges() == avant)
    app.button(key="oui").click().run()
    controle("demande et document envoyés ensemble", not app.exception and nb_conges() == avant + 1
             and depot(dernier_conge()) == ("mariage.pdf",))

    llm.reponses = [[Appel("d", "soumettre_conge", date_debut="2027-10-04", date_fin="2027-10-05", **conge)], "C'est enregistré."]
    app.chat_input[0].set_value("Mon fils se marie les 4 et 5 octobre 2027").run()
    joindre("fils.pdf", b"%PDF-1.4 fils")
    app.button(key="oui").click().run()
    controle("document ajouté pendant la confirmation", not app.exception and depot(dernier_conge()) == ("fils.pdf",))
    controle("le document n'est jamais transmis au LLM", not any(x in str(llm.recus) for x in ("mariage.pdf", "fils.pdf", "%PDF")))

print("--- Service RH ---")
app = ouvrir_session("nadia.berrada@argane.example", MOT_DE_PASSE_DEMO)
cliquer(app, "Espace RH")
controle("Nadia ouvre l'espace RH", not app.exception and app.title[0].value == "Espace RH")
controle("quatre rectangles à la place des boutons radio", len(app.radio) == 0
         and sum((b.key or "").startswith("section_rh_") for b in app.button) == 4)
app.text_input(key="chercher_employe").input("comptable").run()
controle("recherche dans l'annuaire", [b.label for b in app.button if (b.key or "").startswith("employe_")]
         == ["Adil Mernissi", "Kenza Filali", "Sara Tazi"])
cliquer(app, "Sara Tazi")
controle("un clic sur le nom ouvre le profil de Sara", not app.exception and app.subheader[0].value == "Sara Tazi"
         and "sara.tazi@argane.example" in "".join(m.value for m in app.markdown))
with ouvrir() as c:
    controle("cette consultation est dans le journal", c.execute(
        "SELECT COUNT(*) FROM journal_acces WHERE action = 'consultation_dossier' AND employe_cible = 3").fetchone()[0] == 1)
cliquer(app, "Retour à la liste")
controle("retour à l'annuaire", not app.exception and len(app.subheader) == 0)
cliquer(app, "Se déconnecter")
controle("déconnexion", not app.exception and [t.key for t in app.text_input] == ["c_email", "c_mdp"]
         and "Créer mon compte" not in [b.label for b in app.button])

initialiser()
print("\nInterface validée.")
