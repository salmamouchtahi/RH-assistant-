"""Pilote les écrans d'annulation, de calendrier et de réclamation (nécessite Streamlit, pas de clé)."""
from datetime import date, datetime

from streamlit.testing.v1 import AppTest

from metier import annulations, conges
from donnees import base_donnees as bd, initialiser_base
import config
from tests.faux import FauxLLM

conges.aujourd_hui = lambda: date(2026, 12, 28)
annulations.maintenant = lambda: datetime(2026, 12, 28, 10, 0)
config.creer_client = lambda *_: FauxLLM()


def controle(nom: str, condition: bool) -> None:
    if not condition:
        raise SystemExit(f"ECHEC : {nom}")
    print("OK :", nom)


def cliquer(app: AppTest, label: str) -> AppTest:
    """Bouton dont le texte contient « label »."""
    return next(b for b in app.button if label in b.label).click().run()


def ouvrir_session(prenom_nom: str, page: str) -> AppTest:
    app = AppTest.from_file(str(bd.DOSSIER / "app.py"), default_timeout=120).run()
    app.text_input(key="c_email").input(f"{prenom_nom}@argane.example")
    app.text_input(key="c_mdp").input(initialiser_base.MOT_DE_PASSE_DEMO)
    cliquer(app, "Se connecter")
    return next(b for b in app.button if b.label == page and b.key.startswith("nav_")).click().run()


def textes(elements) -> str:
    return "\n".join(e.value for e in elements)


def statut(conge_id: int) -> str:
    with bd.ouvrir() as c:
        return c.execute("SELECT statut FROM conges WHERE id = ?", (conge_id,)).fetchone()[0]


initialiser_base.initialiser()
with bd.ouvrir() as c:
    ids = [c.execute("""INSERT INTO conges (employe_id, type_code, date_debut, date_fin, nb_jours, statut, date_demande)
                        VALUES (?, 'CA', '2027-01-18', '2027-01-20', 3, 'approuve', '2026-12-01')""", (e,)).lastrowid
           for e in (2, 13, 14, 15)]

print("--- Annulation ---")
app = ouvrir_session("youssef.alami", "Mes demandes")
controle("Youssef n'a pas de page d'équipe", "Mon équipe" not in [b.label for b in app.button])
cliquer(app, "Demander l'annulation")
controle("raison obligatoire", not app.exception and "pourquoi" in textes(app.error))
app.selectbox(key="conge_approuve_a_annuler").set_value(ids[0])
app.text_area(key="annulation_motif_0").input("Projet reporté")
cliquer(app, "Demander l'annulation")
controle("demande envoyée, congé maintenu", not app.exception and "maintenu" in textes(app.success)
         and statut(ids[0]) == "approuve")

karim = ouvrir_session("karim.fassi", "Accueil")
cliquer(karim, "Annulation demandée par Youssef")
controle("la notification ouvre « Mon équipe »", not karim.exception and karim.title[0].value == "Mon équipe")

print("--- Calendrier ---")
karim.selectbox(key="calendrier_mois").set_value((2027, 1)).run()
grille = next(m.value for m in karim.markdown if m.value.startswith("<table"))
jour_18 = grille.split("<b>18</b>")[1].split("</td>")[0]
controle("chaque jour cite les absents", all(n in jour_18 for n in ("Youssef Alami", "Ghita Mansouri", "Salma Rifi")))
controle("un salarié présent n'est pas cité", "Zakaria Amrani" not in jour_18)
controle("un jour sans absence est vide, un jour férié est indiqué", "<b>25</b></td>" in grille
         and "<b>11</b> Férié" in grille)
controle("alerte : 4 absents sur 6", not karim.exception and "4 absent(s) sur 6" in textes(karim.error))
cliquer(karim, "Accepter l'annulation")
controle("annulation acceptée, l'alerte disparaît", not karim.exception and statut(ids[0]) == "annule"
         and "absent(s)" not in textes(karim.error))
app.run()
cliquer(app, "Annulation acceptée")
controle("Youssef lit la réponse", not app.exception and "Annulation acceptée" in textes(app.markdown)
         and "Karim Fassi" in textes(app.markdown))

print("--- Réclamation ---")
app.button(key="section_demandes_1").click().run()
cliquer(app, "Envoyer au service RH")
controle("champs obligatoires", not app.exception and "catégorie" in textes(app.error))
app.selectbox(key="rec_categorie_0").set_value("paie")
app.text_input(key="rec_objet_0").input("Prime manquante")
app.text_area(key="rec_message_0").input("Ma prime de novembre n'apparaît pas.")
cliquer(app, "Envoyer au service RH")
controle("réclamation envoyée et affichée", not app.exception and "n° 1 envoyée" in textes(app.success))

rh = ouvrir_session("nadia.berrada", "Espace RH")
cliquer(rh, "Réclamation n° 1")
controle("Nadia l'ouvre depuis la notification", not rh.exception
         and rh.subheader[0].value == "Réclamation n° 1 : Youssef Alami")
rh.text_area(key="reponse_1_1").input("Régularisé sur la paie suivante.")
rh.selectbox(key="reponse_statut_1_1").set_value("resolue")
cliquer(rh, "Envoyer la réponse")
controle("réponse envoyée", not rh.exception and "prévenu" in textes(rh.success))
rh.button(key="section_rh_2").click().run()
rh.selectbox(key="calendrier_mois").set_value((2027, 3)).run()
grille = next(m.value for m in rh.markdown if m.value.startswith("<table"))
with bd.ouvrir() as c:
    noms = [l[0] for l in c.execute("""SELECT DISTINCT e.nom FROM conges c JOIN employes e ON e.id = c.employe_id
        WHERE c.statut IN ('approuve', 'en_attente') AND c.date_debut LIKE '2027-03%'""")]
controle(f"par défaut, toute l'entreprise : {len(noms)} absents en mars 2027", len(noms) > 2 and all(n in grille for n in noms))
rh.selectbox(key="calendrier_equipe").set_value(6).run()
controle("le service RH ouvre le calendrier d'une équipe", not rh.exception and any(m.value.startswith("<table") for m in rh.markdown))

app.run()
cliquer(app, "Réponse à votre réclamation")
controle("Youssef lit la réponse et le statut", not app.exception and "Résolue" in textes(app.markdown)
         and "Nadia Berrada" in textes(app.markdown))

print("\nInterface équipe et réclamations validée.")
