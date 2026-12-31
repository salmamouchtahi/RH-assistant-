"""Vérifie l'annulation d'un congé approuvé, le calendrier d'équipe et les réclamations.

Sans clé ni Streamlit.
"""
import threading
from datetime import date, datetime

from metier import annulations, conges, equipe, notifications, reclamations as rec, validation_conges as vc
from donnees import base_donnees as bd, initialiser_base, migrations
from comptes.authentification import charger_utilisateur, connecter
from comptes.autorisations import AccesRefuse
from metier.conges import ErreurMetier

conges.aujourd_hui = lambda: date(2026, 12, 28)
annulations.maintenant = lambda: datetime(2026, 12, 28, 10, 0)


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


def executer(sql: str, *parametres) -> None:
    with bd.ouvrir() as c:
        c.execute(sql, parametres)


def compte(prenom_nom: str) -> dict:
    return charger_utilisateur(connecter(f"{prenom_nom}@argane.example", initialiser_base.MOT_DE_PASSE_DEMO))


def inserer(employe_id: int, debut: str, fin: str, statut: str = "approuve", type_code: str = "CA") -> int:
    """Congé placé directement dans la base, pour construire une situation précise."""
    nb = bd.jours_ouvres(date.fromisoformat(debut), date.fromisoformat(fin), bd.jours_feries())
    with bd.ouvrir() as c:
        return c.execute("""INSERT INTO conges (employe_id, type_code, date_debut, date_fin, nb_jours, statut,
                                                motif, date_demande) VALUES (?, ?, ?, ?, ?, ?, 'secret', '2026-12-01')""",
                         (employe_id, type_code, debut, fin, nb, statut)).lastrowid


def recues(utilisateur: dict, type_: str) -> list[dict]:
    return [n for n in notifications.lister_non_lues(utilisateur) if n["type"] == type_]


def statut(conge_id: int) -> str:
    return valeur("SELECT statut FROM conges WHERE id = ?", conge_id)


print("--- Migration depuis la version précédente ---")
migrations.VERSION, etape2 = 1, migrations._v2_equipe_reclamations
migrations._v2_equipe_reclamations = lambda c: None
initialiser_base.initialiser()
executer("INSERT INTO notifications (utilisateur_id, conge_id, type, message, lue) VALUES (1, 6, 'demande', 'ancienne', 1)")
avant = lire("SELECT * FROM conges ORDER BY id")
controle("base à la version 1", valeur("PRAGMA user_version") == 1)
migrations.VERSION, migrations._v2_equipe_reclamations = 2, etape2
migrations.migrer()
migrations.migrer()
controle("version 2, notifications et congés conservés", valeur("PRAGMA user_version") == 2
         and lire("SELECT id, utilisateur_id, conge_id, type, message, lue FROM notifications")
         == [(1, 1, 6, "demande", "ancienne", 1)] and lire("SELECT * FROM conges ORDER BY id") == avant)

youssef, sara, karim, hind, nadia, samira, anas, leila = map(compte, (
    "youssef.alami", "sara.tazi", "karim.fassi", "hind.chraibi", "nadia.berrada", "samira.naciri", "anas.kabbaj",
    "leila.bennani"))

print("--- Annuler un congé approuvé ---")
solde = bd.lire_solde(2, 2027)["jours_restants"]
n1 = inserer(2, "2027-04-05", "2027-04-09")
controle("congé approuvé : 5 jours déduits", bd.lire_solde(2, 2027)["jours_restants"] == solde - 5)
refuse("raison absente", ErreurMetier, annulations.demander, youssef, n1, "  ", contient="pourquoi")
refuse("congé d'un collègue", ErreurMetier, annulations.demander, sara, n1, "x", contient="introuvable")
refuse("congé encore en attente", ErreurMetier, annulations.demander, youssef, 6, "x", contient="pas approuvé")
a1 = annulations.demander(youssef, n1, "Projet reporté")
controle("le congé reste approuvé en attendant l'accord", statut(n1) == "approuve"
         and bd.lire_solde(2, 2027)["jours_restants"] == solde - 5)
controle("seul le responsable direct est prévenu", len(recues(karim, "annulation_responsable")) == 1
         and not recues(hind, "annulation_responsable") and not recues(nadia, "annulation_rh"))
refuse("deuxième demande pour le même congé", ErreurMetier, annulations.demander, youssef, n1, "x", contient="déjà en attente")
controle("elle apparaît chez Karim seulement", [a["id"] for a in annulations.lister_a_traiter(karim)] == [a1]
         and not annulations.lister_a_traiter(hind) and not annulations.lister_a_traiter(nadia))
for nom, u in (("Youssef lui-même", youssef), ("un autre responsable", hind), ("le service RH, car Karim est joignable", nadia)):
    refuse(f"accord donné par {nom}", AccesRefuse, annulations.decider, u, a1, "accepte")
controle("les refus sont dans le journal", valeur(
    "SELECT COUNT(*) FROM journal_acces WHERE action = 'annulation_conge' AND autorise = 0") == 3)
refuse("refus sans commentaire", ErreurMetier, annulations.decider, karim, a1, "refuse", contient="motivé")
annulations.decider(karim, a1, "refuse", "Livraison prévue cette semaine")
h = next(d for d in vc.historique(youssef) if d["id"] == n1)
controle("refus : congé maintenu, réponse visible par Youssef",
         (h["statut"], h["annulation"], h["annulation_commentaire"], h["annulation_par"])
         == ("approuve", "refuse", "Livraison prévue cette semaine", "Karim Fassi"))
a2 = annulations.demander(youssef, n1, "Livraison décalée")

reussites, barriere = [], threading.Barrier(2)


def accepter():
    barriere.wait()
    try:
        annulations.decider(karim, a2, "accepte")
        reussites.append(1)
    except ErreurMetier:
        pass


fils = [threading.Thread(target=accepter) for _ in range(2)]
[f.start() for f in fils], [f.join() for f in fils]
controle("double clic : une seule acceptation, jours recrédités une fois",
         len(reussites) == 1 and statut(n1) == "annule" and bd.lire_solde(2, 2027)["jours_restants"] == solde)
controle("Youssef et le service RH sont prévenus", len(recues(youssef, "annulation_decision")) == 2
         and len(recues(nadia, "annulation_info")) == 1)
controle("plus rien à traiter chez Karim", not recues(karim, "annulation_responsable") and not annulations.lister_a_traiter(karim))
controle("le détail RH garde l'historique", (vc.lire_demande(nadia, n1)["annulation"],
                                            vc.lire_demande(nadia, n1)["annulation_par"]) == ("accepte", "Karim Fassi"))

print("--- Règle des 48 heures ---")
n2 = inserer(2, "2026-12-30", "2026-12-31")
refuse("départ dans 38 heures", ErreurMetier, annulations.demander, youssef, n2, "x", contient="48 heures")
annulations.maintenant = lambda: datetime(2026, 12, 28, 0, 0)
a3 = annulations.demander(youssef, n2, "Imprévu")
print("OK : exactement 48 heures avant : accepté")
annulations.maintenant = lambda: datetime(2026, 12, 29, 18, 0)
annulations.decider(karim, a3, "accepte")
controle("demande faite à temps : réponse possible jusqu'au départ", statut(n2) == "annule")
annulations.maintenant = lambda: datetime(2026, 12, 28, 10, 0)
n3 = inserer(2, "2027-01-04", "2027-01-05")
a4 = annulations.demander(youssef, n3, "Imprévu")
annulations.maintenant = lambda: datetime(2027, 1, 4, 8, 0)
refuse("congé déjà commencé", ErreurMetier, annulations.decider, karim, a4, "accepte", contient="commencé")
annulations.maintenant = lambda: datetime(2026, 12, 28, 10, 0)
n4 = inserer(2, "2027-06-14", "2027-06-16", type_code="MA")
refuse("arrêt maladie : service RH", ErreurMetier, annulations.demander, youssef, n4, "x", contient="service rh")

print("--- Sans responsable joignable ---")
n5 = inserer(5, "2027-04-05", "2027-04-06")
a5 = annulations.demander(leila, n5, "Réunion")
controle("la directrice n'a pas de responsable : le service RH répond", len(recues(nadia, "annulation_rh")) == 1
         and annulations.lister_a_traiter(nadia)[0]["relais_rh"])
annulations.decider(samira, a5, "accepte")
controle("annulation acceptée par le service RH", statut(n5) == "annule")
n6 = inserer(3, "2027-04-05", "2027-04-06")
executer("UPDATE utilisateurs SET actif = 0 WHERE id = ?", hind["id"])
a6 = annulations.demander(sara, n6, "Imprévu")
controle("responsable au compte inactif : même relais", a6 in [a["id"] for a in annulations.lister_a_traiter(nadia)])
executer("UPDATE utilisateurs SET actif = 1 WHERE id = ?", hind["id"])

print("--- Calendrier d'équipe ---")
controle("seuls les vrais responsables", equipe.est_responsable(karim) and not equipe.est_responsable(youssef)
         and len(equipe.lister_equipes()) == 7)
refuse("Youssef ne voit pas le calendrier de son équipe", AccesRefuse, equipe.calendrier, youssef, 6, 2027, 7)
refuse("Hind ne voit pas celui de Karim", AccesRefuse, equipe.calendrier, hind, 6, 2027, 7)
refuse("rôle falsifié", AccesRefuse, equipe.calendrier, {**youssef, "role": "rh"}, 6, 2027, 7)
# Équipe de Karim : 6 personnes (2, 13, 14, 15, 16, 17). Du lundi 5 au vendredi 9 juillet 2027.
for e in (13, 14, 15):
    inserer(e, "2027-07-05", "2027-07-09")
c = equipe.calendrier(karim, 6, 2027, 7)
controle("3 absents sur 6 : la moitié est présente, pas d'alerte", len(c["membres"]) == 6 and c["alertes"] == [])
n7 = inserer(16, "2027-07-08", "2027-07-13", "en_attente")
a = equipe.calendrier(karim, 6, 2027, 7)["alertes"]
controle("4e personne en attente : risque les 8 et 9 juillet seulement",
         [(x["niveau"], x["debut"], x["fin"], x["absents"], x["possibles"]) for x in a]
         == [("risque", date(2027, 7, 8), date(2027, 7, 9), 3, 1)] and a[0]["ete"])
d = vc.lire_demande(nadia, n7)["sous_effectif"]
controle("le service RH est averti avant d'approuver", [(x["debut"], x["fin"], x["absents"], x["effectif"]) for x in d]
         == [(date(2027, 7, 8), date(2027, 7, 9), 4, 6)])
vc.decider(nadia, n7, "approuve")
controle("l'alerte n'empêche pas de décider ; le calendrier passe en dépassement",
         equipe.calendrier(nadia, 6, 2027, 7)["alertes"][0]["niveau"] == "depasse")
inserer(13, "2027-07-08", "2027-07-08", "en_attente")
controle("une personne n'est comptée qu'une fois par jour",
         equipe.calendrier(karim, 6, 2027, 7)["alertes"][0]["absents"] == 4)
for e in (13, 14, 15, 16):
    inserer(e, "2027-09-03", "2027-09-06")
a = equipe.calendrier(karim, 6, 2027, 9)["alertes"]
controle("alerte hors été aussi ; le week-end ne coupe pas la période",
         [(x["debut"], x["fin"], x["ete"]) for x in a] == [(date(2027, 9, 3), date(2027, 9, 6), False)])
controle("ni type ni motif dans le calendrier", "secret" not in str(equipe.calendrier(karim, 6, 2027, 7))
         and "type" not in str(equipe.calendrier(karim, 6, 2027, 7)))
controle("congés refusés ou annulés ignorés", not equipe.calendrier(karim, 6, 2027, 4)["alertes"]
         and not any(b["absents"] for b in equipe.calendrier(karim, 6, 2027, 4)["jours"]))
controle("nouvel arrivé absent de l'effectif avant son embauche (Ilyas, juillet 2026)",
         [m["nom"] for m in equipe.calendrier(nadia, 10, 2026, 6)["membres"]].count("Ilyas Tahiri") == 0
         and [m["nom"] for m in equipe.calendrier(nadia, 10, 2026, 7)["membres"]].count("Ilyas Tahiri") == 1)
nb = valeur("SELECT COUNT(*) FROM journal_acces WHERE action = 'calendrier_equipe' AND autorise = 1")
equipe.calendrier(karim, 6, 2027, 7)
equipe.calendrier(karim, 6, 2027, 7, journaliser=False)
controle("consultation enregistrée dans le journal", valeur(
    "SELECT COUNT(*) FROM journal_acces WHERE action = 'calendrier_equipe' AND autorise = 1") == nb + 1)

c = equipe.calendrier(nadia, None, 2027, 7)
controle("toute l'entreprise : les 29 salariés en poste, direction comprise", len(c["membres"]) == 29
         and "Leila Bennani" in [m["nom"] for m in c["membres"]])
for e in (1, 5, 9, 25):                       # quatre équipes différentes, dont la directrice
    inserer(e, "2027-10-11", "2027-10-12")
jours = equipe.calendrier(nadia, None, 2027, 10)["jours"]
controle("un même jour réunit les absents de toutes les équipes",
         next(b["absents"] for b in jours if b["jour"] == date(2027, 10, 11)) == {1, 5, 9, 25})
for annee, mois in [(2026, m) for m in range(1, 13)] + [(2027, m) for m in range(1, 13)]:
    for b in equipe.calendrier(nadia, None, annee, mois, journaliser=False)["jours"]:
        j = b["jour"].isoformat()
        attendu = {l[0] for l in lire("""SELECT DISTINCT c.employe_id FROM conges c JOIN employes e ON e.id = c.employe_id
            WHERE c.statut IN ('approuve', 'en_attente') AND ? BETWEEN c.date_debut AND c.date_fin
              AND e.date_embauche <= ? AND COALESCE(e.date_sortie, '9999') >= ?""", j, j, j)}
        if b["absents"] | b["possibles"] != attendu:
            raise SystemExit(f"ECHEC : absents du {j}")
print("OK : 24 mois comparés jour par jour avec la base, aucun absent oublié")
controle("les alertes nomment l'équipe concernée",
         {a["equipe"] for a in equipe.calendrier(nadia, None, 2027, 7)["alertes"]} == {"Karim Fassi"})
refuse("un responsable ne voit pas toute l'entreprise", AccesRefuse, equipe.calendrier, karim, None, 2027, 7)

print("--- Réclamations : envoi ---")
for nom, champs, message in [("catégorie absente", (None, "Objet", "Texte"), "catégorie"),
                             ("catégorie inconnue", ("x", "Objet", "Texte"), "catégorie"),
                             ("objet vide", ("paie", " ", "Texte"), "objet"),
                             ("message vide", ("paie", "Objet", ""), "message"),
                             ("message trop long", ("paie", "Objet", "x" * 2001), "2000"),
                             ("personne écartée hors RH", ("paie", "Objet", "Texte", 3), "service rh")]:
    refuse(nom, ErreurMetier, rec.envoyer, youssef, *champs, contient=message)
controle("rien n'a été écrit", valeur("SELECT COUNT(*) FROM reclamations") == 0)
r1 = rec.envoyer(youssef, "paie", "Prime manquante", "Ma prime de novembre n'apparaît pas.")
controle("réclamation ouverte, 3 comptes RH prévenus", rec.mes_reclamations(youssef)[0]["statut"] == "ouverte"
         and all(len(recues(u, "reclamation_rh")) == 1 for u in (nadia, samira, anas)) and not recues(karim, "reclamation_rh"))
refuse("double envoi", ErreurMetier, rec.envoyer, youssef, "paie", "Prime manquante",
       "Ma prime de novembre n'apparaît pas.", contient="déjà été envoyée")

print("--- Réclamations : confidentialité ---")
refuse("Sara ne la lit pas", ErreurMetier, rec.lire_la_mienne, sara, r1, contient="introuvable")
refuse("Sara n'y écrit pas", ErreurMetier, rec.completer, sara, r1, "x", contient="introuvable")
refuse("son responsable n'y a pas accès", AccesRefuse, rec.lire_pour_rh, karim, r1)
refuse("un employé ne voit pas la liste", AccesRefuse, rec.lister, youssef)
refuse("un employé ne répond pas, même avec un rôle falsifié", AccesRefuse, rec.repondre, {**youssef, "role": "rh"}, r1, "x", "resolue")
r2 = rec.envoyer(sara, "relations", "Remarques déplacées", "Lors de l'entretien.", nadia["employe_id"])
controle("Nadia, mise en cause, n'est pas prévenue et ne voit rien",
         r2 not in [n["reclamation_id"] for n in recues(nadia, "reclamation_rh")] and r2 not in [r["id"] for r in rec.lister(nadia)])
refuse("Nadia ne peut pas l'ouvrir", ErreurMetier, rec.lire_pour_rh, nadia, r2, contient="introuvable")
refuse("Nadia ne peut pas y répondre", ErreurMetier, rec.repondre, nadia, r2, "x", "rejetee", contient="introuvable")
controle("ses collègues RH la reçoivent", r2 in [r["id"] for r in rec.lister(samira)])
r3 = rec.envoyer(samira, "conditions", "Bureau", "Trop de bruit.")
refuse("une RH ne traite pas sa propre réclamation", ErreurMetier, rec.repondre, samira, r3, "x", "resolue", contient="introuvable")

print("--- Réclamations : réponse ---")
rec.ouvrir_pour_rh(nadia, r1)
controle("consultation enregistrée dans le journal", valeur(
    "SELECT COUNT(*) FROM journal_acces WHERE action = 'consultation_reclamation' AND employe_cible = 2") == 1)
refuse("réponse vide", ErreurMetier, rec.repondre, nadia, r1, " ", "resolue", contient="réponse")
refuse("statut inconnu", ErreurMetier, rec.repondre, nadia, r1, "Texte", "ouverte", contient="statut")
rec.repondre(nadia, r1, "Nous vérifions avec la paie.", "en_cours")
controle("Youssef est prévenu, la réclamation n'est plus signalée au service RH",
         len(recues(youssef, "reclamation_reponse")) == 1 and r1 not in [n["reclamation_id"] for n in recues(samira, "reclamation_rh")])
rec.completer(youssef, r1, "Merci. Le mois concerné est novembre 2026.")
controle("sa précision relance le service RH", r1 in [n["reclamation_id"] for n in recues(nadia, "reclamation_rh")])
rec.repondre(nadia, r1, "Régularisé sur la paie suivante.", "resolue")
r = rec.lire_la_mienne(youssef, r1)
controle("échange complet, dans l'ordre", [m["auteur"] for m in r["messages"]]
         == ["Youssef Alami", "Nadia Berrada", "Youssef Alami", "Nadia Berrada"] and r["statut"] == "resolue")
controle("deux réponses, deux notifications", len(recues(youssef, "reclamation_reponse")) == 2)
refuse("réclamation close : plus de message", ErreurMetier, rec.completer, youssef, r1, "x", contient="close")
refuse("réclamation close : plus de réponse", ErreurMetier, rec.repondre, nadia, r1, "x", "resolue", contient="close")
controle("classée dans « Closes »", r1 in [x["id"] for x in rec.lister(nadia, closes=True)] and r1 not in [x["id"] for x in rec.lister(nadia)])
executer("UPDATE utilisateurs SET role = 'employe' WHERE id IN (?, ?)", samira["id"], anas["id"])
refuse("seule RH mise en cause : orienté vers la cellule d'écoute", ErreurMetier, rec.envoyer, youssef, "relations",
       "Objet", "Texte", nadia["employe_id"], contient="ecoute@argane.example")
controle("rôle RH retiré : réclamations masquées", not recues(samira, "reclamation_rh"))
controle("clés étrangères valides", lire("PRAGMA foreign_key_check") == [])

print("\nAnnulations, calendrier et réclamations validés.")
