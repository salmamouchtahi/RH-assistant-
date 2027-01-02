"""Vérifie les trois langues : traductions complètes, assistant, documents, PDF et interface (sans clé)."""
import ast
import re
from collections import Counter
from unittest import mock

import langues
from langues import courante, retraduire, t, tn
from langues.textes import TEXTES

langue = "fr"


def en_langue(code: str) -> None:
    global langue
    langue = code


def controle(nom: str, condition: bool, detail="") -> None:
    if not condition:
        raise SystemExit(f"ECHEC : {nom} {detail}")
    print("OK :", nom)


print("--- Fonctions ---")
controle("sans choix, l'application est en français", courante() == "fr" and t("Accueil") == "Accueil")
langues.definir_source(lambda: langue)
en_langue("de")
controle("langue inconnue : français", courante() == "fr")
en_langue("en")
controle("texte sans traduction : français, sans erreur", t("Texte jamais traduit") == "Texte jamais traduit")
UN, DES = "<b>{n} jour restant</b> sur {total}", "<b>{n} jours restants</b> sur {total}"
controle("anglais : 0 days, 1 day", "0 days" in tn(UN, DES, 0, total=22) and "1 day " in tn(UN, DES, 1, total=22))
en_langue("ar")
controle("arabe : 2, 7 et 14 s'accordent différemment",
         len({re.sub(r"\d+", "", tn(UN, DES, n, total=22)) for n in (2, 7, 14)}) == 3)
en_langue("fr")
controle("français : 0 jour", tn(UN, DES, 0, total=22) == "<b>0 jour restant</b> sur 22")

print("--- Traductions ---")

from donnees.base_donnees import DOSSIER, ouvrir  # noqa: E402
from donnees.initialiser_base import MOT_DE_PASSE_DEMO, initialiser  # noqa: E402
from metier import activites, documents, notifications, pdf, reclamations  # noqa: E402


def textes_du_code() -> set[str]:
    """Textes écrits directement dans un appel à t() ou tn()."""
    trouves = set()
    fichiers = [DOSSIER / "app.py", DOSSIER / "config.py"]
    for dossier in ("comptes", "ia", "interface", "metier"):
        fichiers += (DOSSIER / dossier).glob("*.py")
    for fichier in fichiers:
        for appel in ast.walk(ast.parse(fichier.read_text(encoding="utf-8"))):
            if isinstance(appel, ast.Call) and getattr(appel.func, "id", "") in ("t", "tn"):
                for a in appel.args[:2 if appel.func.id == "tn" else 1]:
                    choix = (a.body, a.orelse) if isinstance(a, ast.IfExp) else (a,)
                    trouves |= {c.value for c in choix if isinstance(c, ast.Constant) and isinstance(c.value, str)}
    return trouves


initialiser()
code = textes_du_code()
controle("chaque texte de l'interface est traduit", len(code) > 300 and code <= TEXTES.keys(), code - TEXTES.keys())
with ouvrir() as c:
    donnees = {l[0] for sql in ("SELECT nom FROM departements", "SELECT intitule FROM postes", "SELECT titre FROM formations",
                                "SELECT libelle FROM types_conges", "SELECT DISTINCT ville FROM employes") for l in c.execute(sql)}
controle("services, postes, formations, types de congé et villes aussi", donnees <= TEXTES.keys(), donnees - TEXTES.keys())
listes = {*notifications.MODELES, *reclamations.CATEGORIES.values(), *reclamations.STATUTS.values(), *activites.ACTIONS.values()}
controle("notifications, réclamations et activités aussi", listes <= TEXTES.keys(), listes - TEXTES.keys())


def reperes(texte: str) -> tuple:
    return Counter(re.findall(r"\{\w+\}", texte)), texte.count("**"), Counter(re.findall(r"</?\w+>", texte))


def formes(ligne: tuple) -> list[str]:
    return [ligne[0], *([ligne[1]] if isinstance(ligne[1], str) else ligne[1])]


faux = [fr for fr, ligne in TEXTES.items() for x in formes(ligne)
        if not x.strip() or reperes(x)[1:] != reperes(fr)[1:] or set(reperes(x)[0]) - {"{n}"} != set(reperes(fr)[0]) - {"{n}"}]
controle("mêmes {valeurs}, même gras que le français", not faux, faux)
arbre = ast.parse((DOSSIER / "langues" / "textes.py").read_text(encoding="utf-8"))
cles = Counter(k.value for d in ast.walk(arbre) if isinstance(d, ast.Dict) for k in d.keys if isinstance(k, ast.Constant))
controle("aucun texte traduit deux fois", max(cles.values()) == 1, [k for k, n in cles.items() if n > 1])

en_langue("en")
avis = retraduire("Demande approuvée : Congé annuel du 03/08/2026 au 12/08/2026", notifications.MODELES)
controle("une notification enregistrée en français se lit en anglais",
         "03/08/2026" in avis and "Annual leave" in avis and "approuvée" not in avis, avis)
controle("message inconnu : laissé tel quel", retraduire("Autre message", notifications.MODELES) == "Autre message")

print("--- Documents et PDF ---")
CODES = re.compile(r"\b[A-Z]+(?:-[A-Z]+)*-\d+\b|\S+@argane\.example")
for l in ("en", "ar"):
    ecarts = []
    for fichier in (DOSSIER / "corpus").glob("*.md"):
        fr = fichier.read_text(encoding="utf-8").split("\n## ")
        autre = (fichier.parent / l / fichier.name).read_text(encoding="utf-8").split("\n## ")
        if len(fr) != len(autre) or any(Counter(CODES.findall(a)) != Counter(CODES.findall(b)) for a, b in zip(fr, autre)):
            ecarts.append(fichier.name)
    controle(f"{l} : 18 documents, mêmes sections, mêmes formulaires et adresses", not ecarts, ecarts)


francais = [d["code"] for d in documents.lister()]
for l in ("en", "ar"):
    en_langue(l)
    controle(f"{l} : documents et FAQ dans la langue", {d["code"] for d in documents.lister()} == set(francais)
             and all(documents.reponse(code_, section) for _, code_, section in documents.FAQ))
    doc = documents.lire("conges_annuels")
    controle(f"{l} : PDF d'un document", pdf.politique(doc["titre"], doc["texte"]).startswith(b"%PDF"))

print("--- Assistant ---")
from ia import agent  # noqa: E402

moi = {"employe_id": 2, "nom": "Youssef Alami", "role": "employe"}
consignes = {}
for l in ("fr", "en", "ar"):
    en_langue(l)
    consignes[l] = agent.consignes(moi, True)
controle("mêmes règles dans les trois langues : une seule est ajoutée",
         all(consignes[l].startswith(consignes["fr"]) and len(consignes[l]) > len(consignes["fr"]) for l in ("en", "ar")))
controle("la réponse suit la langue de la question, pas celle de l'interface",
         all(agent.REGLE_REPONSE in c for c in consignes.values()))

print("--- Chiffres dans la discussion ---")
from interface.affichage import en_arabe, lisible  # noqa: E402

visible = lambda texte: re.sub("[\u2066\u2069]", "", lisible(texte))      # sans les marques de sens
controle("arabe : les milliers ne sont plus séparés par un espace",
         [visible(f"الصافي: **{x} DH**") for x in ("12 581.89", "12\u202f581,89", "15 400", "1 234 567")]
         == [f"الصافي: **{x} DH**" for x in ("12,581.89", "12,581.89", "15,400", "1,234,567")])
controle("arabe : une date reste dans l'ordre", "\u20662026-12\u2069" in lisible("شهر دجنبر (2026-12)"))
controle("arabe : les autres nombres ne changent pas", all(visible(x) == x for x in (
    "27 نونبر 2026", "بقا ليك 7 أيام [1]", "الهاتف 0522 100 200", "12,581.89 درهم")))
controle("français et anglais : même écriture, sans coupure de ligne",
         lisible("Net : 12 581,89 DH, 3 jours") == "Net : 12\u00a0581,89 DH, 3 jours" and lisible("12,581.89 DH") == "12,581.89 DH")
controle("sens de lecture d'une bulle", en_arabe("الصافي: 12 DH") and not en_arabe("Bonjour") and not en_arabe("7"))

print("--- Interface ---")
from streamlit.testing.v1 import AppTest  # noqa: E402

import config  # noqa: E402
from interface.langue import _langue_de_la_page, get_script_run_ctx  # noqa: E402
from tests.faux import FauxLLM  # noqa: E402

llm = FauxLLM()
config.creer_client = lambda *_: llm
# Dans la page, la langue de son adresse ; dans ce fichier, celle de en_langue().
langues.definir_source(lambda: _langue_de_la_page() if get_script_run_ctx(suppress_warning=True) else langue)


def ouvrir_session(l: str, email: str) -> AppTest:
    app = AppTest.from_file(str(DOSSIER / "app.py"), default_timeout=120)
    app.query_params["langue"] = l
    app.run()
    app.text_input(key="c_email").input(email)
    app.text_input(key="c_mdp").input(MOT_DE_PASSE_DEMO)
    return next(b for b in app.button if b.label == t("Se connecter")).click().run()


for l in ("en", "ar"):
    en_langue(l)
    app = ouvrir_session(l, "nadia.berrada@argane.example")
    vues = []
    for i, page in enumerate(("Accueil", "Mon assistant RH", "Mes demandes", "Mes documents", "Profil", "Mon équipe", "Espace RH")):
        app.button(key=f"nav_{i}").click().run()
        if app.exception or app.title[0].value != t(page):
            vues.append((page, app.exception))
    controle(f"{l} : les sept pages s'ouvrent dans la langue", not vues, vues)
    app.button(key="nav_1").click().run()
    llm.reponses = ["OK"]
    app.chat_input[0].set_value("?").run()
    controle(f"{l} : l'assistant reçoit la consigne de langue",
             not app.exception and agent.REGLE_LANGUE[l] in llm.recus[-1]["messages"][0]["content"])
    app.button(key="nav_sortie").click().run()
    controle(f"{l} : la langue reste après la déconnexion", t("Se connecter") in [b.label for b in app.button])

app.selectbox(key="choix_langue").set_value("fr").run()
controle("le menu ramène au français", "Se connecter" in [b.label for b in app.button])
