"""Vérifie les rappels de l'accueil et les documents PDF, sans clé ni Streamlit."""
import re
from datetime import date

from comptes.authentification import charger_utilisateur
from donnees import base_donnees as bd, initialiser_base
from metier import conges, documents, pdf, rappels

conges.aujourd_hui = lambda: date(2026, 12, 28)


def controle(nom: str, condition: bool) -> None:
    if not condition:
        raise SystemExit(f"ECHEC : {nom}")
    print("OK :", nom)


def genres(utilisateur_id: int) -> list[str]:
    return [r["genre"] for r in rappels.lister(charger_utilisateur(utilisateur_id))]


def conge(type_code: str, debut: str, fin: str, statut: str) -> None:
    with bd.ouvrir() as c:
        c.execute("""INSERT INTO conges (employe_id, type_code, date_debut, date_fin, nb_jours, statut, date_demande, date_decision)
                     VALUES (2, ?, ?, ?, 2, ?, '2026-12-01', '2026-12-02 10:00:00')""", (type_code, debut, fin, statut))


initialiser_base.initialiser()
print("--- Ordonnance du jour ---")
liste = {r["genre"]: r for r in rappels.lister(charger_utilisateur(2))}
controle("Youssef : 7 jours restants, 5 reportables, donc 2 à prendre", liste["solde"]["texte"].startswith("Prendre 2 jours"))
controle("prochain jour férié : le 1er janvier, dans 4 jours", "dans 4 jours" in liste["ferie"]["texte"]
         and "01/01/2027" in liste["ferie"]["detail"])
controle("aucun rappel RH pour un employé", not {"rh_conges", "rh_reclamations", "equipe"} & set(liste))
conge("CM", "2027-06-07", "2027-06-08", "en_attente")
conge("CA", "2026-12-29", "2026-12-30", "approuve")
liste = {r["genre"]: r for r in rappels.lister(charger_utilisateur(2))}
controle("justificatif à remettre signalé", "justificatif" in liste)
controle("départ en congé demain", liste["conge"]["texte"] == "Partir en congé demain")
controle("plus de jours perdus une fois les congés pris", "solde" not in liste)
controle("Nadia : 9 jours à perdre, 4 jours ouvrés restants, donc pas de conseil impossible", any(
    r["texte"].startswith("Voir le service RH pour 9 jours") for r in rappels.lister(charger_utilisateur(1))))
controle("Nadia voit les demandes à traiter en premier", genres(1)[0] == "rh_conges")

print("--- Documents PDF ---")
fichiers = [pdf.politique(d["titre"], d["texte"]) for d in documents.lister()]
controle("18 PDF valides", len(fichiers) == 18 and all(f.startswith(b"%PDF-") and f.rstrip().endswith(b"%%EOF") for f in fichiers))
fiche = pdf.fiche_paie(bd.lire_employe(2), bd.lire_paie(2, "2026-11"))
controle("fiche de paie en PDF", fiche.startswith(b"%PDF-"))
try:
    from pypdf import PdfReader      # facultatif : relit le texte des PDF
except ImportError:
    print("(pypdf absent : le contenu des PDF n'est pas relu)")
else:
    from io import BytesIO

    def texte(contenu: bytes) -> str:
        return re.sub(r"\s+", "", "".join(p.extract_text() for p in PdfReader(BytesIO(contenu)).pages))

    controle("chaque section de chaque document est dans son PDF", all(
        re.sub(r"\s+", "", section) in texte(f) for d, f in zip(documents.lister(), fichiers)
        for section in re.findall(r"^## (.+)$", d["texte"], re.M)))
    net = f"{bd.lire_paie(2, '2026-11')['salaire_net']:,.2f}".replace(",", "").replace(".", ",")
    controle("la fiche de paie porte le salaire net de la base", net in texte(fiche))

print("\nAccueil et PDF validés.")
