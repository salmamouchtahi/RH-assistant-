"""Pilote le circuit des congés dans app.py, sans navigateur ni clé (nécessite Streamlit)."""
from datetime import date

from streamlit.testing.v1 import AppTest

from donnees import base_donnees as bd, initialiser_base
import config
from metier import conges
from tests.faux import FauxLLM

conges.aujourd_hui = lambda: date(2026, 12, 28)
config.creer_client = lambda *_: FauxLLM()


def controle(nom: str, condition: bool) -> None:
    if not condition:
        raise SystemExit(f"ECHEC : {nom}")
    print("OK :", nom)


def cliquer(app: AppTest, label: str) -> AppTest:
    return next(b for b in app.button if b.label == label).click().run()


def ouvrir_session(email: str, page: str) -> AppTest:
    app = AppTest.from_file(str(bd.DOSSIER / "app.py"), default_timeout=120).run()
    app.text_input(key="c_email").input(email)
    app.text_input(key="c_mdp").input(initialiser_base.MOT_DE_PASSE_DEMO)
    cliquer(app, "Se connecter")
    return next(b for b in app.button if b.label == page and b.key.startswith("nav_")).click().run()


def remplir(app: AppTest, n: int, code: str, debut: date, fin: date, motif: str) -> AppTest:
    app.selectbox(key=f"conge_type_{n}").set_value(code)
    app.date_input(key=f"conge_debut_{n}").set_value(debut)
    app.date_input(key=f"conge_fin_{n}").set_value(fin)
    app.text_area(key=f"conge_motif_{n}").input(motif)
    return app.run()


def derniere() -> dict:
    with bd.ouvrir() as c:
        return dict(c.execute("SELECT * FROM conges ORDER BY id DESC LIMIT 1").fetchone())


def notification(app: AppTest, texte: str):
    return next((b for b in app.button if (b.key or "").startswith("notification_") and texte in b.label), None)


def textes(elements) -> str:
    return "\n".join(e.value for e in elements)


initialiser_base.initialiser()
avant = derniere()["id"]

print("--- L'employé dépose une demande ---")
app = ouvrir_session("youssef.alami@argane.example", "Mes demandes")
app.button(key="conge_verifier").click().run()
controle("formulaire vide : informations manquantes", not app.exception and "manquantes" in textes(app.error))
remplir(app, 0, "CM", date(2027, 6, 7), date(2027, 6, 11), "Mariage")
app.button(key="conge_verifier").click().run()
controle("mariage sans justificatif : refusé", "justificatif est obligatoire" in textes(app.error))
remplir(app, 0, "CA", date(2027, 4, 5), date(2027, 4, 9), "Voyage")
app.button(key="conge_verifier").click().run()
controle("récapitulatif affiché, rien n'est écrit", not app.exception and "À confirmer" in textes(app.warning)
         and derniere()["id"] == avant)
app.button(key="conge_modifier").click().run()
controle("« Modifier » garde la saisie", app.text_area(key="conge_motif_0").value == "Voyage")
app.button(key="conge_verifier").click().run()
app.button(key="conge_confirmer").click().run()
d = derniere()
controle("demande enregistrée en attente", not app.exception and (d["statut"], d["motif"]) == ("en_attente", "Voyage")
         and "envoyée" in textes(app.success))
controle("formulaire vidé après l'envoi", app.text_area(key="conge_motif_1").value in ("", None))

print("--- Le service RH décide ---")
rh = ouvrir_session("nadia.berrada@argane.example", "Accueil")
controle("notification visible sur toutes les pages", notification(rh, "Youssef Alami") is not None)
notification(rh, "Youssef Alami").click().run()
controle("un clic ouvre la bonne demande", not rh.exception and rh.title[0].value == "Espace RH"
         and rh.subheader[0].value == f"Demande n° {d['id']} : Youssef Alami")
controle("la notification est lue", notification(rh, "Youssef Alami") is None)
rh.button(key="demande_refuser").click().run()
controle("refus sans commentaire bloqué", "motivé" in textes(rh.error) and derniere()["statut"] == "en_attente")
rh.text_area(key=f"commentaire_{d['id']}").input("Bon voyage")
rh.button(key="demande_approuver").click().run()
controle("demande approuvée", not rh.exception and derniere()["statut"] == "approuve")
controle("la décision est tamponnée", any("arg-tampon-oui" in m.value for m in rh.markdown))
controle("les boutons de décision ont disparu", "demande_approuver" not in [b.key for b in rh.button])

print("--- L'employé lit la décision ---")
app.run()
notification(app, "approuvée").click().run()
controle("décision et auteur affichés", not app.exception and "Nadia Berrada" in textes(app.success))
app.button(key="conge_filtre_2").click().run()
controle("historique filtré sans erreur", not app.exception)

remplir(app, 1, "CA", date(2027, 5, 3), date(2027, 5, 4), "Repos")
app.button(key="conge_verifier").click().run()
app.button(key="conge_confirmer").click().run()
app.selectbox(key="conge_a_annuler").set_value(derniere()["id"])
cliquer(app, "Annuler cette demande")
controle("demande annulée par l'employé", not app.exception and derniere()["statut"] == "annule")

print("\nInterface des congés validée.")
