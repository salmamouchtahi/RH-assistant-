"""Vérifie l'étape 1 : base, isolation, corpus."""
import re
import sqlite3
from datetime import date

from donnees.base_donnees import (DOSSIER, lire_conges, lire_employe, lire_evaluations, lire_notes_frais,
                          lire_paie, lire_solde, lire_types_conges, ouvrir)
from donnees.initialiser_base import initialiser
from comptes.securite import hacher, verifier


def controle(nom: str, condition: bool) -> None:
    if not condition:
        raise SystemExit(f"ECHEC : {nom}")
    print("OK :", nom)


def refuse(nom: str, sql: str) -> None:
    """La base elle-même doit rejeter cette écriture."""
    try:
        with ouvrir() as c:
            c.execute(sql)
    except sqlite3.IntegrityError:
        print("OK :", nom)
    else:
        raise SystemExit(f"ECHEC : {nom}")


def compter(sql: str) -> int:
    with ouvrir() as c:
        return c.execute(sql).fetchone()[0]


initialiser()

print("--- Base ---")
controle("25 tables (20 d'origine + 5 ajoutées par migrations.py)",
         compter("SELECT COUNT(*) FROM sqlite_master WHERE type = 'table'") == 25)
controle("clés étrangères valides", compter("SELECT COUNT(*) FROM pragma_foreign_key_check") == 0)
controle("Youssef 2026 : 22 - 15 = 7 jours", lire_solde(2, 2026)["jours_restants"] == 7)
controle("Youssef 2027 : 24 + 5 reportés = 29 jours", lire_solde(2, 2027)["jours_restants"] == 29)
controle("congé refusé et maladie ne réduisent pas le solde de Sara",
         lire_solde(3, 2026)["jours_restants"] == 14)
controle("aucun solde négatif",
         all((lire_solde(i, 2026) or {"jours_restants": 0})["jours_restants"] >= 0 for i in range(1, 31)))
fiche = lire_paie(2, "2026-11")
somme = sum(l["montant"] if l["sens"] == "gain" else -l["montant"] for l in fiche["lignes"])
controle("salaire net = somme des lignes", abs(fiche["salaire_net"] - somme) < 0.01)

print("--- Sécurité ---")
ids = [{c["id"] for c in lire_conges(i)} for i in range(1, 31)]
controle("isolation : aucun congé visible par deux employés", sum(map(len, ids)) == len(set().union(*ids)))
controle("employé inconnu : aucune donnée",
         lire_employe(99) is None and lire_solde(99, 2026) is None and lire_evaluations(99) == [])
controle("injection SQL sans effet", lire_conges("2 OR 1=1") == [] and lire_notes_frais("2 OR 1=1") == [])
h = hacher("demo1234")
controle("mots de passe : bon accepté, mauvais refusé",
         verifier("demo1234", h) and not verifier("Demo1234", h))
refuse("rôle inconnu refusé",
       "INSERT INTO utilisateurs (employe_id, mot_de_passe_hash, role) VALUES (4, 'x', 'admin')")
refuse("congé pour un employé inexistant refusé",
       "INSERT INTO conges (employe_id, type_code, date_debut, date_fin, nb_jours, date_demande) "
       "VALUES (99, 'CA', '2027-05-03', '2027-05-04', 2, '2027-01-01')")

print("--- Corpus ---")
fichiers = sorted((DOSSIER / "corpus").glob("*.md"))
textes = {f.stem: f.read_text(encoding="utf-8") for f in fichiers}
controle("18 documents", len(textes) == 18)
controle("un seul titre # et au moins 7 sections ## par document",
         all(len(re.findall(r"^# ", t, re.M)) == 1 and len(re.findall(r"^## ", t, re.M)) >= 7
             for t in textes.values()))
cles = [f"{n}#{s}" for n, t in textes.items() for s in re.findall(r"^## (.+)$", t, re.M)]
controle(f"{len(cles)} sections, toutes avec un identifiant unique", len(cles) == len(set(cles)))

print("--- Cohérence entre la base et les documents ---")
maxima = {t["code"]: t["jours_max"] for t in lire_types_conges()}
exceptionnels = textes["conges_exceptionnels"]
for code, extrait in {"CM": "se marie bénéficie de {} jours", "CE": "mariage d'un enfant, le salarié dispose de {} jours",
                      "CN": "le père salarié bénéficie de {} jours", "CD": "de la mère donne droit à {} jours",
                      "CF": "un grand-parent, ce droit est de {} jours", "CH": "circoncision d'un enfant donne droit à {} jours",
                      "SS": "congé sans solde de {} jours"}.items():
    controle(f"{code} : {maxima[code]} jours dans la base et dans le document",
             extrait.format(maxima[code]) in exceptionnels)
controle(f"MT : {maxima['MT']} jours", f"{maxima['MT']} jours calendaires" in textes["maternite_parentalite"])
with ouvrir() as c:
    controle("aucun télétravail un mardi", all(
        date.fromisoformat(l["date"]).weekday() != 1 for l in c.execute("SELECT date FROM teletravail")))
    controle("salaires versés un jour de semaine", all(
        date.fromisoformat(l["date_paiement"]).weekday() < 5 for l in c.execute("SELECT date_paiement FROM paie")))

print("\nÉtape 1 validée.")
