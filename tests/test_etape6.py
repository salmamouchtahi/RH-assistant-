"""Vérifie l'agent complet (SQL + documents) et l'historique, sans clé."""
import json

from ia import agent as module_agent, rag
from ia.agent import MAX_QUESTIONS, Agent
from comptes.authentification import charger_utilisateur, connecter
from donnees.base_donnees import ouvrir
from ia.decoupage import decouper_corpus
from tests.faux import Appel, FauxClient, FauxLLM
from metier.historique import ConversationIntrouvable, enregistrer, lire, lister, supprimer
from donnees.initialiser_base import MOT_DE_PASSE_DEMO, initialiser
from ia.outils import declarations
from ia.rag import Index, embed
from ia.recherche import Moteur


def controle(nom: str, condition: bool) -> None:
    if not condition:
        raise SystemExit(f"ECHEC : {nom}")
    print("OK :", nom)


def refuse(nom: str, erreur: type, fonction, *arguments) -> None:
    try:
        fonction(*arguments)
    except erreur:
        print("OK :", nom)
    else:
        raise SystemExit(f"ECHEC : {nom}")


initialiser()
module_agent.MODE_RECHERCHE = "bm25"      # test identique quel que soit votre .env
youssef = connecter("youssef.alami@argane.example", MOT_DE_PASSE_DEMO)
sara = connecter("sara.tazi@argane.example", MOT_DE_PASSE_DEMO)
chunks = decouper_corpus(rag.CORPUS)
moteur = Moteur(Index("faux", chunks, embed(FauxClient(), "faux", [c.texte for c in chunks])), FauxClient())


def nouvel_agent(*reponses, documents=moteur):
    llm = FauxLLM(*reponses)
    return Agent(youssef, llm, "faux-modele", documents), llm


def chercher(identifiant: str, question: str) -> Appel:
    return Appel(identifiant, "rechercher_documents", question=question)


print("--- Le RAG comme outil ---")
u = charger_utilisateur(youssef)
controle("outil documents proposé seulement si l'index est chargé",
         "rechercher_documents" in json.dumps(declarations(u, True)) and
         "rechercher_documents" not in json.dumps(declarations(u)))

a, llm = nouvel_agent(
    [Appel("a", "consulter_solde", annee=2026), chercher("b", "jours de congé pour le mariage du salarié")],
    "Il vous reste 7 jours. Votre mariage donne droit à 5 jours en plus [1].")
r = a.demander("Combien de jours me reste-t-il, et combien pour mon mariage ?")
solde, documents = (json.loads(m["content"]) for m in a.messages if m["role"] == "tool")
controle("une question, deux sources : base et documents",
         solde["jours_restants"] == 7 and len(documents["extraits"]) == 3)
controle("la réponse cite conges_exceptionnels.md",
         r.sources == [{"numero": 1, "source": "conges_exceptionnels.md",
                        "section": "Mariage du salarié ou de son enfant"}])

llm.reponses = [[chercher("c", "jours de congé pour le mariage du salarié")], "Toujours 5 jours [1]."]
r = a.demander("Et si je me marie en été ?")
controle("un extrait garde son numéro dans la conversation", len(a.extraits) == 3 and r.sources[0]["numero"] == 1)

llm.reponses = [[chercher("d", "hôtel")], "900 DH [99]."]
controle("citation inventée signalée", a.demander("Prix de l'hôtel ?").citations_inconnues == [99])

panne = Moteur(moteur.index, FauxClient())
panne.rechercher = lambda *_: (_ for _ in ()).throw(module_agent.ErreurLLM("Quota atteint"))
a, _ = nouvel_agent([Appel("a", "consulter_solde", annee=2026), chercher("b", "x")], "7 jours.", documents=panne)
controle("documents en panne : la partie SQL répond quand même", a.demander("?").texte == "7 jours.")

print("--- Mémoire de la conversation ---")
a, llm = nouvel_agent(*["Réponse."] * 15)
for i in range(15):
    a.demander(f"Question {i}")
envoyes = llm.recus[-1]["messages"]
controle(f"le LLM reçoit les {MAX_QUESTIONS} dernières questions",
         envoyes[0]["role"] == "system" and envoyes[1]["content"] == "Question 5" and
         sum(m["role"] == "user" for m in envoyes) == MAX_QUESTIONS)

print("--- Historique ---")
c1 = enregistrer(youssef, None, "Combien de jours pour un mariage ?", "5 jours [1].")
controle("même conversation réutilisée", enregistrer(youssef, c1, "Et pour une naissance ?", "5 jours [2].") == c1)
controle("4 messages dans l'ordre", [m["role"] for m in lire(youssef, c1)] == ["user", "assistant"] * 2)
controle("Sara ne voit pas la conversation de Youssef", lister(sara) == [])
refuse("Sara ne peut pas la lire", ConversationIntrouvable, lire, sara, c1)
refuse("Sara ne peut pas y écrire", ConversationIntrouvable, enregistrer, sara, c1, "x", "y")
refuse("Sara ne peut pas la supprimer", ConversationIntrouvable, supprimer, sara, c1)

a, llm = nouvel_agent("Oui.")
a.reprendre(lire(youssef, c1))
a.demander("Merci")
controle("conversation reprise, sans les anciens numéros de source",
         llm.recus[0]["messages"][2]["content"] == "5 jours." and len(llm.recus[0]["messages"]) == 6)

c2 = enregistrer(youssef, None, "Ancienne", "Réponse")
with ouvrir() as c:
    c.execute("UPDATE conversations SET cree_le = datetime('now', '-91 days') WHERE id = ?", (c2,))
controle("conversation de plus de 90 jours supprimée", [x["id"] for x in lister(youssef)] == [c1])
supprimer(youssef, c1)
with ouvrir() as c:
    controle("suppression : les messages partent aussi", c.execute("SELECT COUNT(*) FROM messages").fetchone()[0] == 0)

initialiser()
print("\nÉtape 6 validée.")

print("--- Langue de la réponse ---")
agent, llm = nouvel_agent("Oui.", "Yes.")
agent.demander("Bonjour ?"), agent.demander("Hello?")
envoyes = [m["content"] for m in llm.recus[-1]["messages"] if m["role"] == "user"]
controle("rappel joint à la dernière question seulement",
         envoyes == ["Bonjour ?", "Hello?" + module_agent.RAPPEL_LANGUE])
controle("le rappel n'est pas gardé en mémoire", module_agent.RAPPEL_LANGUE not in str([m["content"] for m in agent.messages]))
