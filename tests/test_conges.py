"""Vérifie le circuit complet d'une demande de congé, sans clé ni Streamlit."""
import threading
from datetime import date

from donnees import base_donnees as bd, initialiser_base, migrations
from metier import conges, notifications, validation_conges as vc
from comptes.authentification import charger_utilisateur, connecter
from comptes.autorisations import AccesRefuse
from metier.conges import ErreurMetier

conges.aujourd_hui = lambda: date(2026, 12, 28)
PDF, PNG = b"%PDF-1.4 test", b"\x89PNG\r\n\x1a\n test"


def controle(nom: str, condition: bool) -> None:
    if not condition:
        raise SystemExit(f"ECHEC : {nom}")
    print("OK :", nom)


def refuse(nom: str, erreur: type, fonction, *arguments, contient: str = "") -> None:
    try:
        fonction(*arguments)
    except erreur as e:
        controle(f"{nom} -> {e}", contient.lower() in str(e).lower())
    else:
        raise SystemExit(f"ECHEC : {nom}")


def lire(sql: str, *parametres) -> list[tuple]:
    with bd.ouvrir() as c:
        return [tuple(l) for l in c.execute(sql, parametres)]


def valeur(sql: str, *parametres):
    return lire(sql, *parametres)[0][0]


def compte(prenom_nom: str) -> dict:
    return charger_utilisateur(connecter(f"{prenom_nom}@argane.example", initialiser_base.MOT_DE_PASSE_DEMO))


def deposer(utilisateur, type_code, debut, fin, motif="Voyage", piece=None, plus_tard=False) -> int:
    return vc.soumettre_dossier(utilisateur, vc.preparer_dossier(
        utilisateur, type_code, debut, fin, motif, piece, plus_tard))["numero"]


def statut(numero: int) -> str:
    return valeur("SELECT statut FROM conges WHERE id = ?", numero)


def restants(employe_id: int, annee: int = 2027) -> int:
    return bd.lire_solde(employe_id, annee)["jours_restants"]


print("--- Migration d'une base existante ---")
initialiser_base.migrer = lambda: None            # base telle qu'elle était avant le circuit des congés
initialiser_base.initialiser()
initialiser_base.migrer = migrations.migrer
TABLES = [l[0] for l in lire("SELECT name FROM sqlite_master WHERE type = 'table'")]
avant = {t: lire(f"SELECT * FROM {t} ORDER BY rowid") for t in TABLES}
controle("ancienne base : 20 tables, version 0", len(TABLES) == 20 and valeur("PRAGMA user_version") == 0)
migrations.migrer()
apres = {t: lire(f"SELECT * FROM {t} ORDER BY rowid") for t in TABLES}
controle("aucune ligne supprimée ni modifiée", all(
    [l[:len(a)] for l, a in zip(apres[t], avant[t])] == avant[t] and len(apres[t]) == len(avant[t]) for t in TABLES))
controle("colonnes et tables ajoutées", len(apres["conges"][0]) == len(avant["conges"][0]) + 2
         and valeur("SELECT COUNT(*) FROM sqlite_master WHERE type = 'table'") == 25)
schema = lire("SELECT sql FROM sqlite_master ORDER BY name")
migrations.migrer()
controle("relancer la migration ne change rien", lire("SELECT sql FROM sqlite_master ORDER BY name") == schema)

youssef, sara, nadia, samira, anas = map(compte, (
    "youssef.alami", "sara.tazi", "nadia.berrada", "samira.naciri", "anas.kabbaj"))

print("--- Saisie manquante ou incorrecte ---")
nb = valeur("SELECT COUNT(*) FROM conges")
bon = ("CA", "2027-04-05", "2027-04-09", "Voyage")
for nom, champs, message in [
    ("type absent", (None, *bon[1:]), "type de congé"),
    ("date de début absente", ("CA", "", *bon[2:]), "date de début"),
    ("date de fin absente", ("CA", "2027-04-05", "", "Voyage"), "date de fin"),
    ("motif vide", (*bon[:3], "   "), "motif"),
    ("motif trop long", (*bon[:3], "x" * 201), "200"),
    ("dates inversées", ("CA", "2027-04-09", "2027-04-05", "Voyage"), "avant"),
    ("chevauchement", ("CA", "2027-02-02", "2027-02-04", "Voyage"), "existe déjà"),
    ("solde insuffisant", ("CA", "2027-05-03", "2027-07-16", "Voyage"), "solde insuffisant"),
    ("maladie : service RH", ("MA", "2027-04-05", "2027-04-06", "Voyage"), "service rh"),
    ("justificatif absent", ("CM", "2027-06-07", "2027-06-11", "Mariage"), "justificatif est obligatoire"),
]:
    refuse(nom, ErreurMetier, vc.preparer_dossier, youssef, *champs, contient=message)
mariage = ("CM", "2027-06-07", "2027-06-11", "Mariage")
for nom, piece in [("faux PDF", ("acte.pdf", b"MZ programme")), ("format interdit", ("acte.exe", PDF)),
                   ("fichier vide", ("acte.pdf", b"")),
                   ("fichier trop lourd", ("acte.pdf", PDF + b"0" * vc.TAILLE_MAX))]:
    refuse(nom, ErreurMetier, vc.preparer_dossier, youssef, *mariage, piece, contient="justificatif")
controle("rien n'a été écrit", valeur("SELECT COUNT(*) FROM conges") == nb
         and valeur("SELECT COUNT(*) FROM notifications") == 0)

print("--- Dépôt et notification du service RH ---")
dossier = vc.preparer_dossier(youssef, *bon)
controle("récapitulatif sans écriture", dossier["nb_jours_ouvres"] == 5 and valeur("SELECT COUNT(*) FROM conges") == nb)
n1 = vc.soumettre_dossier(youssef, dossier)["numero"]
controle("demande enregistrée « en_attente », avec le motif",
         lire("SELECT statut, motif, employe_id FROM conges WHERE id = ?", n1) == [("en_attente", "Voyage", 2)])
controle("une notification non lue pour chacun des 3 comptes RH, aucune pour les autres",
         sorted(lire("SELECT utilisateur_id, lue FROM notifications")) == sorted((u["id"], 0) for u in (nadia, samira, anas)))
refuse("renvoi de la même demande (double clic)", ErreurMetier, vc.soumettre_dossier, youssef, dossier, contient="existe déjà")
with bd.ouvrir() as c:
    notifications.notifier_rh(c, n1, "demande", "doublon", youssef["id"])
controle("pas de notification en double", valeur("SELECT COUNT(*) FROM notifications") == 3)
controle("la notification mène à la demande", notifications.lister_non_lues(nadia)[0]["conge_id"] == n1)
controle("en attente : le solde n'est pas encore réduit", restants(2) == 29)

n2 = deposer(youssef, *mariage, piece=("C:\\docs\\acte.pdf", PDF))
piece = vc.lire_justificatif(nadia, n2)
controle("justificatif lu par le service RH", (piece["nom_fichier"], piece["contenu"]) == ("acte.pdf", PDF))

numeros, verrou = [], threading.Barrier(2)
dossier = vc.preparer_dossier(sara, "CA", "2027-09-06", "2027-09-07", "Deux onglets")


def en_parallele(fonction, *arguments):
    verrou.wait()
    try:
        numeros.append(fonction(*arguments) or "fait")
    except ErreurMetier:
        numeros.append(None)


def deux_fois(*taches) -> int:
    """Lance deux actions en même temps. Renvoie le nombre de réussites."""
    numeros.clear()
    fils = [threading.Thread(target=en_parallele, args=t) for t in taches]
    [f.start() for f in fils], [f.join() for f in fils]
    return sum(n is not None for n in numeros)


controle("deux envois simultanés : une seule demande", deux_fois(*[(vc.soumettre_dossier, sara, dossier)] * 2) == 1
         and valeur("SELECT COUNT(*) FROM conges WHERE motif = 'Deux onglets'") == 1)

print("--- Accès interdits ---")
faux_rh = {**youssef, "role": "rh"}               # rôle falsifié en mémoire : c'est la base qui compte
for nom, fonction, arguments in [
    ("un employé ne peut pas approuver", vc.decider, (youssef, n1, "approuve")),
    ("un employé ne peut pas refuser", vc.decider, (sara, n1, "refuse", "non")),
    ("rôle falsifié", vc.decider, (faux_rh, n1, "approuve")),
    ("un employé ne voit pas la liste RH", vc.lister_en_attente, (youssef,)),
    ("un employé n'ouvre pas une demande côté RH", vc.lire_demande, (sara, n1)),
    ("Sara ne lit pas le justificatif de Youssef", vc.lire_justificatif, (sara, n2)),
]:
    refuse(nom, AccesRefuse, fonction, *arguments)
controle("la demande n'a pas bougé et les refus sont dans le journal", statut(n1) == "en_attente" and valeur(
    "SELECT COUNT(*) FROM journal_acces WHERE action = 'decision_conge' AND autorise = 0") == 3)
refuse("Sara n'annule pas la demande de Youssef", ErreurMetier, vc.annuler, sara, n1, contient="introuvable")
refuse("Sara n'y ajoute pas de document", ErreurMetier, vc.ajouter_justificatif, sara, n2, "a.pdf", PDF, contient="introuvable")
controle("chacun ne voit que ses demandes", not {d["id"] for d in vc.historique(sara)} & {d["id"] for d in vc.historique(youssef)})
id_notification = notifications.lister_non_lues(nadia)[0]["id"]
notifications.marquer_lue(sara, id_notification)
controle("Sara ne modifie pas une notification de Nadia",
         id_notification in [n["id"] for n in notifications.lister_non_lues(nadia)])

print("--- Approbation ---")
d = vc.lire_demande(nadia, n1)
controle("Nadia voit l'employé, les dates, le motif et le solde",
         (d["employe"]["nom"], d["date_debut"], d["motif"], d["solde"]["jours_restants"])
         == ("Youssef Alami", "2027-04-05", "Voyage", 29))
vc.ouvrir_demande(nadia, n1)
controle("consultation enregistrée dans le journal", valeur(
    "SELECT COUNT(*) FROM journal_acces WHERE action = 'consultation_demande_conge' AND employe_cible = 2") == 1)
vc.decider(nadia, n1, "approuve", "Bon voyage")
controle("statut, auteur, heure et commentaire enregistrés",
         lire("SELECT statut, valide_par, commentaire_rh, date_decision IS NOT NULL FROM conges WHERE id = ?", n1)
         == [("approuve", 1, "Bon voyage", 1)])
controle("solde : 29 - 5 = 24 jours", restants(2) == 24)
recues = notifications.lister_non_lues(youssef)
controle("Youssef est prévenu une fois", [(n["conge_id"], n["type"]) for n in recues] == [(n1, "decision")]
         and "approuvée" in recues[0]["message"])
controle("la demande traitée n'est plus signalée au service RH",
         n1 not in [n["conge_id"] for n in notifications.lister_non_lues(samira)])
refuse("deuxième approbation", ErreurMetier, vc.decider, samira, n1, "approuve", contient="déjà été traitée")
refuse("refus après approbation", ErreurMetier, vc.decider, samira, n1, "refuse", "non", contient="déjà été traitée")
controle("solde toujours à 24, décision et notification inchangées", restants(2) == 24
         and valeur("SELECT valide_par FROM conges WHERE id = ?", n1) == 1
         and len(notifications.lister_non_lues(youssef)) == 1)
vc.decider(nadia, n2, "approuve")
controle("un congé exceptionnel ne réduit pas le solde annuel", restants(2) == 24)

n3 = deposer(youssef, "CA", "2027-05-03", "2027-05-04")
controle("deux décisions simultanées : une seule réussit et le solde baisse une fois",
         deux_fois((vc.decider, nadia, n3, "approuve"), (vc.decider, samira, n3, "approuve")) == 1 and restants(2) == 22)

print("--- Refus ---")
n4 = deposer(sara, "CA", "2027-04-05", "2027-04-07")
solde_sara = restants(3)
refuse("refus sans commentaire", ErreurMetier, vc.decider, nadia, n4, "refuse", " ", contient="motivé")
refuse("décision inconnue", ErreurMetier, vc.decider, nadia, n4, "annule", contient="inconnue")
vc.decider(nadia, n4, "refuse", "Clôture comptable")
h = next(x for x in vc.historique(sara) if x["id"] == n4)
controle("Sara voit le refus, le commentaire et l'auteur",
         (h["statut"], h["commentaire_rh"], h["decide_par"]) == ("refuse", "Clôture comptable", "Nadia Berrada"))
controle("un refus ne consomme pas de solde", restants(3) == solde_sara)
controle("Sara est prévenue", [n["conge_id"] for n in notifications.lister_non_lues(sara)] == [n4])
deposer(sara, "CA", "2027-04-05", "2027-04-07")
print("OK : après un refus, la même période peut être redemandée")

print("--- Cas particuliers ---")
n5 = deposer(nadia, "CA", "2027-04-05", "2027-04-06")
controle("une RH n'est pas notifiée de sa propre demande", n5 not in [n["conge_id"] for n in notifications.lister_non_lues(nadia)]
         and n5 in [n["conge_id"] for n in notifications.lister_non_lues(samira)])
refuse("une RH ne traite pas sa propre demande", AccesRefuse, vc.decider, nadia, n5, "approuve", contient="autre membre")
vc.decider(samira, n5, "approuve")
controle("une collègue RH peut la traiter", statut(n5) == "approuve")

n6 = deposer(sara, "CA", "2027-08-02", "2027-08-03")
with bd.ouvrir() as c:      # les droits sont corrigés à la baisse entre la demande et la décision
    droits = c.execute("SELECT jours_acquis FROM droits_conges WHERE employe_id = 3 AND annee = 2027").fetchone()[0]
    c.execute("UPDATE droits_conges SET jours_acquis = 0, jours_reportes = 0 WHERE employe_id = 3 AND annee = 2027")
refuse("solde devenu insuffisant avant l'approbation", ErreurMetier, vc.decider, nadia, n6, "approuve", contient="solde insuffisant")
controle("échec : aucune trace partielle", statut(n6) == "en_attente"
         and n6 not in [n["conge_id"] for n in notifications.lister_non_lues(sara)])
with bd.ouvrir() as c:
    c.execute("UPDATE droits_conges SET jours_acquis = ?, jours_reportes = 5 WHERE employe_id = 3 AND annee = 2027", (droits,))
vc.annuler(sara, n6)
controle("demande annulée, visible dans l'historique et non signalée au service RH",
         next(x for x in vc.historique(sara) if x["id"] == n6)["statut"] == "annule"
         and n6 not in [n["conge_id"] for n in notifications.lister_non_lues(nadia)])
refuse("une demande annulée ne peut plus être approuvée", ErreurMetier, vc.decider, nadia, n6, "approuve", contient="traitée")
refuse("une demande approuvée ne s'annule pas seule", ErreurMetier, vc.annuler, youssef, n1, contient="en attente")

n7 = deposer(sara, "CE", "2027-10-04", "2027-10-05", "Mariage de ma fille", plus_tard=True)
controle("justificatif promis : la remarque reste", vc.lire_justificatif(sara, n7) is None)
vc.ajouter_justificatif(sara, n7, "acte.png", PNG)
controle("justificatif ajouté plus tard, service RH prévenu", vc.lire_justificatif(sara, n7)["type_mime"] == "image/png"
         and (n7, "justificatif") in [(n["conge_id"], n["type"]) for n in notifications.lister_non_lues(nadia)])
refuse("un justificatif remis n'est pas remplacé", ErreurMetier, vc.ajouter_justificatif, sara, n7, "b.pdf", PDF, contient="déjà")

ancien = valeur("SELECT id FROM conges WHERE employe_id = 2 AND type_code = 'CM' AND date_debut = '2026-06-15'")
refuse("un congé approuvé avant ce circuit ne réclame rien", ErreurMetier, vc.ajouter_justificatif, youssef, ancien,
       "acte.pdf", PDF, contient="n'attend pas")

avec = conges.enregistrer_demande(youssef, dict(type_code="CA", date_debut="2027-11-01", date_fin="2027-11-02"), "")
controle("une demande faite dans la discussion prévient aussi le service RH",
         avec["numero"] in [n["conge_id"] for n in notifications.lister_non_lues(nadia)])
with bd.ouvrir() as c:
    c.execute("UPDATE utilisateurs SET role = 'employe' WHERE id = ?", (anas["id"],))
controle("rôle RH retiré : notifications et décisions coupées",
         all(n["type"] == "decision" for n in notifications.lister_non_lues(anas)))
refuse("ancien RH", AccesRefuse, vc.decider, anas, avec["numero"], "approuve")
controle("clés étrangères valides", lire("PRAGMA foreign_key_check") == [])

print("\nCircuit des congés validé.")
