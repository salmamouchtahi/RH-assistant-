"""Crée rh.db avec des données FICTIVES. Relancer ce script remet la base à zéro.

Le tirage aléatoire est fixé (graine 42) : tout le monde obtient la même base.
"""
import random
import unicodedata
from datetime import date, timedelta

from donnees.base_donnees import CHEMIN_BASE, DOSSIER, jours_ouvres, ouvrir
from donnees.migrations import migrer
from comptes.securite import hacher

MOT_DE_PASSE_DEMO = "demo-argane-2026"  # comptes de démonstration uniquement
JOURS_BASE, REPORT_MAX = 22, 5  # voir corpus/conges_annuels.md

DEPARTEMENTS = ["Direction", "Ressources humaines", "Recherche et développement", "Finance",
                "Promotion médicale", "Marketing", "Production"]
POSTES = [  # intitulé, département, catégorie
    ("Directrice générale", 1, "cadre"), ("Responsable RH", 2, "cadre"),
    ("Chargé RH", 2, "employe"), ("Responsable recherche et développement", 3, "cadre"),
    ("Chercheur en formulation", 3, "cadre"), ("Technicien de laboratoire", 3, "employe"),
    ("Responsable financier", 4, "cadre"), ("Comptable", 4, "employe"),
    ("Responsable promotion médicale", 5, "cadre"), ("Délégué médical", 5, "employe"),
    ("Responsable marketing", 6, "cadre"), ("Chargé de communication", 6, "employe"),
    ("Responsable de production", 7, "cadre"), ("Opérateur de production", 7, "employe"),
]
# id = position. nom, poste, manager, embauche, salaire de base, ville
EMPLOYES = [
    ("Nadia Berrada", 2, 5, "2018-03-01", 20000, "Casablanca"),
    ("Youssef Alami", 5, 6, "2021-09-15", 14000, "Casablanca"),
    ("Sara Tazi", 8, 7, "2023-01-09", 9500, "Casablanca"),
    ("Omar Idrissi", 10, 8, "2024-06-03", 8000, "Rabat"),
    ("Leila Bennani", 1, None, "2012-01-02", 45000, "Casablanca"),
    ("Karim Fassi", 4, 5, "2015-05-11", 26000, "Casablanca"),
    ("Hind Chraibi", 7, 5, "2016-10-03", 24000, "Casablanca"),
    ("Mehdi Lahlou", 9, 5, "2017-02-20", 22000, "Rabat"),
    ("Imane Sefrioui", 11, 5, "2019-04-15", 19000, "Casablanca"),
    ("Rachid Ouali", 13, 5, "2018-09-10", 18000, "Casablanca"),
    ("Samira Naciri", 3, 1, "2020-11-02", 9000, "Casablanca"),
    ("Anas Kabbaj", 3, 1, "2025-03-17", 7500, "Casablanca"),
    ("Ghita Mansouri", 5, 6, "2019-07-01", 16500, "Casablanca"),
    ("Hamza Zniber", 5, 6, "2022-02-14", 13000, "Rabat"),
    ("Salma Rifi", 5, 6, "2024-09-02", 11000, "Casablanca"),
    ("Tarik Benali", 6, 6, "2020-01-20", 8500, "Casablanca"),
    ("Zakaria Amrani", 6, 6, "2023-05-08", 7000, "Tanger"),
    ("Kenza Filali", 8, 7, "2014-03-10", 12000, "Casablanca"),
    ("Adil Mernissi", 8, 7, "2021-06-21", 9000, "Casablanca"),
    ("Meryem Slaoui", 10, 8, "2019-12-02", 9000, "Rabat"),
    ("Bilal Haddad", 10, 8, "2022-10-17", 8000, "Tanger"),
    ("Soukaina Jabri", 10, 8, "2025-01-06", 7000, "Casablanca"),
    ("Nabil Chafik", 12, 9, "2021-03-29", 8500, "Casablanca"),
    ("Dounia Kettani", 12, 9, "2023-11-13", 7500, "Casablanca"),
    ("Hicham Belkadi", 14, 10, "2019-08-26", 6500, "Casablanca"),
    ("Fatima Ezzahra Louali", 14, 10, "2020-06-15", 6500, "Casablanca"),
    ("Amine Guessous", 14, 10, "2022-04-04", 6000, "Tanger"),
    ("Rim Sbai", 14, 10, "2024-02-19", 5500, "Casablanca"),
    ("Ilyas Tahiri", 14, 10, "2026-07-01", 5000, "Casablanca"),
    ("Khalid Moussaoui", 10, 8, "2020-09-07", 8500, "Casablanca"),
]
RH = {1, 11, 12}
SANS_COMPTE = {4, 22}              # serviront à tester l'inscription
SORTIS = {30: "2026-06-30"}        # Khalid a quitté l'entreprise : compte désactivé
CDD = {29: "2027-06-30"}

TYPES_CONGES = [  # code, libellé, jours max, unité, rémunéré, justificatif
    ("CA", "Congé annuel", None, "ouvres", 1, 0),
    ("CM", "Mariage du salarié", 5, "ouvres", 1, 1),
    ("CE", "Mariage d'un enfant", 2, "ouvres", 1, 1),
    ("CN", "Naissance ou adoption", 5, "ouvres", 1, 1),
    ("CD", "Décès du conjoint, d'un enfant ou d'un parent", 4, "ouvres", 1, 1),
    ("CF", "Décès d'un frère, d'une sœur ou d'un grand-parent", 2, "ouvres", 1, 1),
    ("CH", "Circoncision d'un enfant", 2, "ouvres", 1, 1),
    ("MA", "Maladie", None, "calendaires", 1, 1),
    ("MT", "Maternité", 98, "calendaires", 1, 1),
    ("SS", "Congé sans solde", 30, "ouvres", 0, 0),
]
# Fêtes à date fixe. Les fêtes religieuses dépendent de l'observation lunaire :
# le service RH les ajoute dans jours_feries quand la date officielle est connue.
FERIES = [("01-01", "Nouvel An"), ("01-11", "Manifeste de l'Indépendance"),
          ("01-14", "Nouvel An amazigh"), ("05-01", "Fête du Travail"),
          ("07-30", "Fête du Trône"), ("08-14", "Oued Eddahab"),
          ("08-20", "Révolution du Roi et du Peuple"), ("08-21", "Fête de la Jeunesse"),
          ("10-31", "Fête de l'Unité"), ("11-06", "Marche Verte"),
          ("11-18", "Fête de l'Indépendance")]

# Employés de démonstration : congés écrits à la main, pour des tests vérifiables.
CONGES_DEMO = [  # employé, type, début, fin, statut, motif
    (1, "CA", "2026-07-06", "2026-07-17", "approuve", "Vacances d'été"),
    (2, "CA", "2026-04-06", "2026-04-10", "approuve", "Vacances"),
    (2, "CA", "2026-08-03", "2026-08-12", "approuve", "Vacances d'été"),
    (2, "CA", "2026-10-12", "2026-10-13", "approuve", "Démarches personnelles"),
    (2, "CM", "2026-06-15", "2026-06-19", "approuve", "Mariage"),
    (2, "CA", "2027-02-01", "2027-02-03", "en_attente", "Voyage"),
    (3, "CA", "2026-08-17", "2026-08-28", "approuve", "Vacances d'été"),
    (3, "MA", "2026-03-09", "2026-03-11", "approuve", "Certificat médical fourni"),
    (3, "CA", "2026-11-02", "2026-11-04", "refuse", "Refusé : clôture comptable"),
    (4, "CA", "2026-09-07", "2026-09-11", "approuve", "Vacances"),
]
FORMATIONS = [
    ("Bonnes pratiques de fabrication (BPF)", "en_ligne", "2026-03-16", 3, 12),
    ("Sécurité au travail et évacuation", "presentiel", "2026-05-18", 1, 20),
    ("Cybersécurité : les bons réflexes", "en_ligne", "2026-09-21", 1, 30),
    ("Excel avancé", "presentiel", "2026-10-19", 2, 10),
    ("Management d'équipe", "presentiel", "2027-02-15", 3, 8),
    ("Pharmacovigilance : signaler un effet indésirable", "presentiel", "2027-03-08", 2, 12),
    ("Anglais professionnel", "en_ligne", "2027-04-05", 5, 15),
]
COMMENTAIRES = {2: "Objectifs partiellement atteints, plan d'accompagnement proposé.",
                3: "Objectifs atteints, travail régulier.",
                4: "Objectifs dépassés, bonne autonomie.",
                5: "Résultats exceptionnels, candidat à une évolution."}


def email(nom: str) -> str:
    propre = unicodedata.normalize("NFKD", nom.lower()).encode("ascii", "ignore").decode()
    prenom, *reste = propre.split()
    return f"{prenom}.{reste[-1]}@argane.example"


def annees_completes(debut: str, au: date) -> int:
    d = date.fromisoformat(debut)
    return max(0, au.year - d.year - ((au.month, au.day) < (d.month, d.day)))


def date_virement(mois: str, feries: set[str]) -> str:
    """Le 28, ou le dernier jour ouvré précédent."""
    jour = date.fromisoformat(mois + "-28")
    while jour.weekday() >= 5 or jour.isoformat() in feries:
        jour -= timedelta(days=1)
    return jour.isoformat()


def droits_annuels(embauche: str, annee: int) -> int:
    """22 jours + 2 par tranche de 5 ans, plafond 30. Prorata l'année d'arrivée."""
    d = date.fromisoformat(embauche)
    if d.year == annee:
        mois = 13 - d.month if d.day == 1 else 12 - d.month
        return round(JOURS_BASE * mois / 12)
    return min(30, JOURS_BASE + 2 * (annees_completes(embauche, date(annee, 1, 1)) // 5))


def lignes_de_paie(base: int, embauche: str, mois: str) -> list[tuple]:
    """Calcul simplifié (règles 2026) : ni charges de famille, ni mutuelle."""
    fin = date.fromisoformat(mois + "-28")
    anciennete = annees_completes(embauche, fin)
    taux = next(t for seuil, t in ((25, .25), (20, .20), (12, .15), (5, .10), (2, .05), (0, 0))
                if anciennete >= seuil)
    prime = round(base * taux, 2)
    brut = base + prime
    cnss = round(min(brut, 6000) * 0.0448, 2)
    amo = round(brut * 0.0226, 2)
    annuel = brut * 12
    frais_pro = min(35000, annuel * (0.35 if annuel <= 78000 else 0.25))
    imposable = annuel - 12 * (cnss + amo) - frais_pro
    tranches = ((180000, .37, 27400), (100000, .34, 22000), (80000, .30, 18000),
                (60000, .20, 10000), (40000, .10, 4000), (0, 0, 0))
    t, deduction = next((t, d) for seuil, t, d in tranches if imposable > seuil)
    lignes = [("Salaire de base", "gain", base), ("Prime d'ancienneté", "gain", prime),
              ("CNSS", "retenue", cnss), ("AMO", "retenue", amo),
              ("Impôt sur le revenu", "retenue", round((imposable * t - deduction) / 12, 2))]
    return [l for l in lignes if l[2] > 0]


def initialiser() -> None:
    alea = random.Random(42)
    CHEMIN_BASE.unlink(missing_ok=True)
    feries = {f"{a}-{jour}" for a in (2026, 2027) for jour, _ in FERIES}
    n = len(EMPLOYES)

    with ouvrir() as c:
        c.executescript((DOSSIER / "donnees" / "schema.sql").read_text(encoding="utf-8"))
        c.executemany("INSERT INTO departements (nom) VALUES (?)", [(d,) for d in DEPARTEMENTS])
        c.executemany("INSERT INTO postes (intitule, departement_id, categorie) VALUES (?, ?, ?)", POSTES)
        # Les managers sont ajoutés après, car certains ont un id plus grand que leur équipe.
        c.executemany(
            "INSERT INTO employes VALUES (?, ?, ?, ?, ?, ?, ?, NULL, ?, ?)",
            [(i, f"ARG-{i:04d}", nom, email(nom), f"05 00 00 00 {i:02d}", ville, poste, emb, SORTIS.get(i))
             for i, (nom, poste, _, emb, _, ville) in enumerate(EMPLOYES, 1)])
        c.executemany("UPDATE employes SET manager_id = ? WHERE id = ?",
                      [(e[2], i) for i, e in enumerate(EMPLOYES, 1)])
        c.executemany(
            "INSERT INTO contrats (employe_id, type, date_debut, date_fin, salaire_base) VALUES (?, ?, ?, ?, ?)",
            [(i, "CDD" if i in CDD else "CDI", e[3], CDD.get(i) or SORTIS.get(i), e[4])
             for i, e in enumerate(EMPLOYES, 1)])
        c.executemany(
            "INSERT INTO utilisateurs (employe_id, mot_de_passe_hash, role, actif) VALUES (?, ?, ?, ?)",
            [(i, hacher(MOT_DE_PASSE_DEMO), "rh" if i in RH else "employe", int(i not in SORTIS))
             for i in range(1, n + 1) if i not in SANS_COMPTE])

        c.executemany("INSERT INTO types_conges VALUES (?, ?, ?, ?, ?, ?)", TYPES_CONGES)
        c.executemany("INSERT INTO jours_feries VALUES (?, ?)",
                      [(f"{a}-{jour}", nom) for a in (2026, 2027) for jour, nom in FERIES])

        # --- Congés : démonstration, puis génération pour les autres employés ---
        conges = [(e, t, date.fromisoformat(d), date.fromisoformat(f), s, m)
                  for e, t, d, f, s, m in CONGES_DEMO]
        for i in range(5, n):
            embauche = date.fromisoformat(EMPLOYES[i - 1][3])
            for mois in alea.sample([2, 4, 6, 7, 8, 9, 10], 2):
                lundi = date(2026, mois, 1)
                lundi += timedelta(days=(7 - lundi.weekday()) % 7 + 7 * alea.randint(0, 1))
                if lundi < embauche + timedelta(days=60):
                    continue
                conges.append((i, "CA", lundi, lundi + timedelta(days=alea.choice([2, 4, 4])),
                               "approuve", "Vacances"))
            if alea.random() < 0.35:
                conges.append((i, "CA", date(2027, 3, 1), date(2027, 3, alea.choice([2, 3, 5])),
                               "en_attente", "Congé à valider"))
        c.executemany(
            """INSERT INTO conges (employe_id, type_code, date_debut, date_fin, nb_jours,
                                   statut, motif, valide_par, date_demande)
               VALUES (?, ?, ?, ?, ?, ?, ?, ?, ?)""",
            [(e, t, d.isoformat(), f.isoformat(),
              (f - d).days + 1 if t in ("MA", "MT") else jours_ouvres(d, f, feries), s, m,
              EMPLOYES[e - 1][2] if s != "en_attente" else None,
              (d if t == "MA" else min(d - timedelta(days=30), date(2026, 12, 14))).isoformat())
             for e, t, d, f, s, m in conges])

        # --- Droits 2026, puis droits 2027 avec report des jours restants ---
        for i, e in enumerate(EMPLOYES, 1):
            acquis = droits_annuels(e[3], 2026)
            if i in SORTIS:
                acquis = round(acquis * 6 / 12)
            c.execute("INSERT INTO droits_conges VALUES (?, 2026, ?, 0)", (i, acquis))
            if i in SORTIS:
                continue
            pris = c.execute(
                "SELECT COALESCE(SUM(nb_jours), 0) FROM conges WHERE employe_id = ? AND type_code = 'CA' "
                "AND statut = 'approuve' AND date_debut LIKE '2026%'", (i,)).fetchone()[0]
            c.execute("INSERT INTO droits_conges VALUES (?, 2027, ?, ?)",
                      (i, droits_annuels(e[3], 2027), min(REPORT_MAX, acquis - pris)))

        # --- Paie : janvier à novembre 2026 ---
        for i, e in enumerate(EMPLOYES, 1):
            for m in range(1, 12):
                mois = f"2026-{m:02d}"
                if mois < e[3][:7] or (i in SORTIS and mois > SORTIS[i][:7]):
                    continue
                paie_id = c.execute("INSERT INTO paie (employe_id, mois, date_paiement) VALUES (?, ?, ?)",
                                    (i, mois, date_virement(mois, feries))).lastrowid
                c.executemany("INSERT INTO lignes_paie (paie_id, libelle, sens, montant) VALUES (?, ?, ?, ?)",
                              [(paie_id, *l) for l in lignes_de_paie(e[4], e[3], mois)])

        # --- Télétravail, frais, formations, évaluations, documents ---
        # Aucun mardi : voir corpus/teletravail.md
        teletravail = [(2, "2027-01-04", "approuve"), (2, "2027-01-07", "en_attente")]
        teletravail += [(i, f"2027-01-{alea.choice([4, 6, 7, 13, 15, 18]):02d}", alea.choice(["approuve", "en_attente"]))
                        for i in (6, 9, 13, 14, 15, 16, 23, 24)]
        c.executemany("INSERT INTO teletravail (employe_id, date, statut) VALUES (?, ?, ?)", teletravail)

        frais = [(2, "2026-11-24", "transport", "Train Casablanca - Rabat, visite d'un hôpital", 160, "rembourse"),
                 (2, "2026-11-24", "repas", "Déjeuner en mission", 110, "rembourse"),
                 (3, "2026-12-10", "autre", "Fournitures de clôture", 240, "en_attente")]
        for i in (4, 8, 20, 21, 22):
            jour = f"2026-12-{alea.randint(1, 18):02d}"
            frais += [(i, jour, "transport", "Visite de pharmacies", alea.randint(80, 400), "approuve"),
                      (i, jour, "hebergement", "Nuit d'hôtel en mission", alea.randint(500, 850), "en_attente")]
        c.executemany("INSERT INTO notes_frais (employe_id, date, categorie, description, montant, statut) "
                      "VALUES (?, ?, ?, ?, ?, ?)", frais)

        c.executemany("INSERT INTO formations (titre, modalite, date_debut, duree_jours, places) "
                      "VALUES (?, ?, ?, ?, ?)", FORMATIONS)
        inscriptions = {(2, 1): "termine", (2, 3): "termine", (2, 5): "en_attente", (3, 4): "termine"}
        for i in range(5, n):
            for f in alea.sample(range(1, 8), 2):
                debut = FORMATIONS[f - 1][2]
                if debut >= EMPLOYES[i - 1][3]:
                    inscriptions[(i, f)] = "termine" if debut < "2027" else "inscrit"
        c.executemany("INSERT INTO inscriptions_formations VALUES (?, ?, ?)",
                      [(e, f, s) for (e, f), s in inscriptions.items()])

        for i, e in enumerate(EMPLOYES, 1):
            for annee in (2024, 2025):
                if e[2] and e[3] < f"{annee}-07-01":
                    note = 4 if i == 2 else alea.choice([2, 3, 3, 4, 4, 5])
                    c.execute("INSERT INTO evaluations (employe_id, annee, note, commentaire, evaluateur_id) "
                              "VALUES (?, ?, ?, ?, ?)", (i, annee, note, COMMENTAIRES[note], e[2]))

        c.executemany("INSERT INTO demandes_documents (employe_id, type, date_demande, statut) VALUES (?, ?, ?, ?)",
                      [(2, "attestation_travail", "2026-12-21", "en_attente"),
                       (3, "attestation_salaire", "2026-10-05", "remise"),
                       (13, "domiciliation_salaire", "2026-12-15", "prete"),
                       (20, "attestation_travail", "2026-12-22", "en_attente")])
    migrer()


if __name__ == "__main__":
    initialiser()
    with ouvrir() as c:
        tables = [l["name"] for l in c.execute("SELECT name FROM sqlite_master WHERE type = 'table' ORDER BY name")]
        print(f"Base créée : {len(tables)} tables")
        for t in tables:
            print(f"  {t:<26}{c.execute(f'SELECT COUNT(*) FROM {t}').fetchone()[0]:>6} lignes")
