"""Vérifie le changement d'entreprise et l'affichage du thème, sans clé."""

from donnees import base_donnees as bd, initialiser_base, migrations
from interface import theme
from config import ENTREPRISE



def controle(nom: str, condition: bool) -> None:
    if not condition:
        raise SystemExit(f"ECHEC : {nom}")
    print("OK :", nom)


def lire(sql: str) -> list[tuple]:
    with bd.ouvrir() as c:
        return [tuple(l) for l in c.execute(sql)]


print("--- Entreprise ---")
textes = {f.name: f.read_text(encoding="utf-8") for f in (bd.DOSSIER / "corpus").glob("*.md")}
controle("les 18 documents portent le nouveau nom", len(textes) == 18
         and all(ENTREPRISE in t.splitlines()[0] and "Argane Systèmes" not in t for t in textes.values()))

initialiser_base.initialiser()
nouveaux = {t: lire(f"SELECT * FROM {t} ORDER BY id") for t in ("departements", "postes", "formations")}
with bd.ouvrir() as c:            # base d'un utilisateur créée avant le changement
    c.execute("UPDATE departements SET nom = 'Informatique' WHERE id = 3")
    c.execute("UPDATE departements SET nom = 'Commercial' WHERE id = 5")
    c.execute("UPDATE departements SET nom = 'Support client' WHERE id = 7")
    for i, nom in {4: "Responsable informatique", 5: "Développeur", 6: "Technicien réseau", 9: "Responsable commercial",
                   10: "Commercial", 13: "Responsable support", 14: "Agent support"}.items():
        c.execute("UPDATE postes SET intitule = ? WHERE id = ?", (nom, i))
    c.execute("UPDATE formations SET titre = 'Python pour l''analyse de données' WHERE id = 1")
    c.execute("UPDATE formations SET titre = 'Relation client et gestion des conflits' WHERE id = 6")
    c.execute("PRAGMA user_version = 2")
employes, conges = lire("SELECT * FROM employes"), lire("SELECT * FROM conges")
migrations.migrer()
controle("base existante : mêmes libellés qu'une base neuve",
         nouveaux == {t: lire(f"SELECT * FROM {t} ORDER BY id") for t in nouveaux})
controle("employés et congés inchangés", employes == lire("SELECT * FROM employes") and conges == lire("SELECT * FROM conges"))

print("--- Plaquette de congés ---")
html = theme.plaquette_html(bd.lire_solde(2, 2027))
controle("Youssef 2027 : 29 comprimés, dont 3 en attente", html.count('class="arg-alveole') == 29
         and html.count("arg-attente") == 3 and "26 à prendre" in html)
html = theme.plaquette_html(bd.lire_solde(2, 2026))
controle("Youssef 2026 : 22 comprimés, dont 15 pris", html.count("arg-pris") == 15 and "7 à prendre" in html)
vide = dict(jours_acquis=0, jours_reportes=0, jours_pris=0, jours_en_attente=0)
controle("aucun droit : pas de plaquette vide", "arg-plaquette" not in theme.plaquette_html(vide))
controle("plus de jours pris que de droits : pas d'erreur",
         theme.plaquette_html({**vide, "jours_acquis": 2, "jours_pris": 5}).count('class="arg-alveole') == 2)
controle("mouvements réduits : animations coupées, état final visible", "\n\n" not in theme._CSS
         and "animation: none !important" in theme._CSS.split("prefers-reduced-motion")[1])

print("\nThème et entreprise validés.")
