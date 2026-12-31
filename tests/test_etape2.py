"""Vérifie la logique de l'étape 2, sans Streamlit."""
from comptes.authentification import (ECHECS_MAX, ErreurAuthentification, charger_utilisateur,
                              connecter, inscrire)
from comptes.autorisations import AccesRefuse, lister_employes, verifier_acces
from donnees.base_donnees import ouvrir
from donnees.initialiser_base import MOT_DE_PASSE_DEMO as MDP
from donnees.initialiser_base import initialiser


def controle(nom: str, condition: bool) -> None:
    if not condition:
        raise SystemExit(f"ECHEC : {nom}")
    print("OK :", nom)


def refuse(nom: str, erreur: type, fonction, *arguments) -> str:
    try:
        fonction(*arguments)
    except erreur as e:
        print("OK :", nom)
        return str(e)
    raise SystemExit(f"ECHEC : {nom}")


def executer(sql: str):
    with ouvrir() as c:
        ligne = c.execute(sql).fetchone()
        return ligne[0] if ligne else None


initialiser()
E, NOUVEAU = ErreurAuthentification, "mon-mot-de-passe-1"
omar = ("Omar Idrissi", "omar.idrissi@argane.example", "ARG-0004")

print("--- Inscription ---")
refuse("mots de passe différents", E, inscrire, *omar, NOUVEAU, "autre-mot-de-passe")
refuse("mot de passe trop court", E, inscrire, *omar, "court", "court")
m1 = refuse("personne inconnue de l'entreprise", E, inscrire, "Pirate", "pirate@mail.example", "ARG-0004", NOUVEAU, NOUVEAU)
m2 = refuse("compte déjà existant", E, inscrire, "Youssef Alami", "youssef.alami@argane.example", "ARG-0002", NOUVEAU, NOUVEAU)
controle("même message : impossible de deviner qui a un compte", m1 == m2)
refuse("ancien salarié", E, inscrire, "Khalid Moussaoui", "khalid.moussaoui@argane.example", "ARG-0030", NOUVEAU, NOUVEAU)
inscrire("  omar IDRISSI ", "Omar.Idrissi@argane.example", "arg-0004", NOUVEAU, NOUVEAU)
compte = charger_utilisateur(connecter(omar[1], NOUVEAU))
controle("Omar inscrit, avec le rôle « employe »", (compte["employe_id"], compte["role"]) == (4, "employe"))
controle("mot de passe absent de la base",
         NOUVEAU not in executer("SELECT mot_de_passe_hash FROM utilisateurs WHERE employe_id = 4"))

print("--- Connexion ---")
youssef = charger_utilisateur(connecter("youssef.alami@argane.example", MDP))
nadia = charger_utilisateur(connecter("nadia.berrada@argane.example", MDP))
controle("rôles lus dans la base", (youssef["role"], nadia["role"]) == ("employe", "rh"))
m1 = refuse("mauvais mot de passe", E, connecter, "sara.tazi@argane.example", "faux")
m2 = refuse("email inconnu", E, connecter, "inconnu@argane.example", "faux")
controle("même message dans les deux cas", m1 == m2)
refuse("compte désactivé", E, connecter, "khalid.moussaoui@argane.example", MDP)
refuse("injection SQL", E, connecter, "' OR 1=1 --", "x")
for _ in range(ECHECS_MAX - 1):
    try:
        connecter("sara.tazi@argane.example", "faux")
    except E:
        pass
m = refuse(f"blocage après {ECHECS_MAX} échecs, même avec le bon mot de passe", E,
           connecter, "sara.tazi@argane.example", MDP)
controle("message de blocage", "Trop de tentatives" in m)
executer("UPDATE journal_acces SET date_heure = datetime('now', '-16 minutes')")
controle("déblocage après 15 minutes", connecter("sara.tazi@argane.example", MDP) > 0)

print("--- Rôles ---")
verifier_acces(youssef, 2, "test")
print("OK : Youssef consulte son propre dossier")
refuse("Youssef ne consulte pas le dossier de Sara", AccesRefuse, verifier_acces, youssef, 3, "test")
refuse("Youssef ne voit pas la liste des employés", AccesRefuse, lister_employes, youssef)
verifier_acces(nadia, 3, "test")
controle("Nadia (RH) consulte le dossier de Sara et la liste", len(lister_employes(nadia)) == 30)
controle("les 2 accès au dossier de Sara sont dans le journal",
         executer("SELECT COUNT(*) FROM journal_acces WHERE action = 'test' AND employe_cible = 3") == 2)
executer(f"UPDATE utilisateurs SET actif = 0 WHERE id = {youssef['id']}")
controle("compte désactivé : session coupée", charger_utilisateur(youssef["id"]) is None)

initialiser()
print("\nÉtape 2 validée.")
