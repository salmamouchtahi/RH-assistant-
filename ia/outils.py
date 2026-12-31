"""Outils proposés au LLM : classe Pydantic (arguments), fonction Python, déclaration.

Sécurité : chaque fonction reçoit « utilisateur », fourni par la session et invisible
pour le LLM. Aucun outil n'a de paramètre employe_id.
"""
from typing import Literal

from openai import pydantic_function_tool
from pydantic import BaseModel, ConfigDict, Field

from donnees import base_donnees as bd
from comptes.autorisations import lister_employes, verifier_acces
from metier.conges import ErreurMetier
from langues import t


class Arguments(BaseModel):
    model_config = ConfigDict(strict=True, extra="forbid")


class ConsulterSolde(Arguments):
    annee: int = Field(description="Année concernée, ex. 2026")


class ConsulterConges(Arguments):
    annee: int = Field(description="Année concernée, ex. 2026")


class ConsulterFichePaie(Arguments):
    mois: str = Field(description="Mois au format AAAA-MM, ou « dernier » pour la fiche la plus récente")


class ConsulterProfil(Arguments):
    pass


class ConsulterDossier(Arguments):
    rubrique: Literal["teletravail", "notes_frais", "formations", "evaluations", "documents"] = Field(
        description="Partie du dossier à lire")


class SoumettreConge(Arguments):
    type_code: Literal["CA", "CM", "CE", "CN", "CD", "CF", "CH", "SS"] = Field(
        description="CA congé annuel, CM mariage du salarié, CE mariage d'un enfant, CN naissance ou adoption, "
                    "CD décès du conjoint, d'un enfant ou d'un parent, CF décès d'un frère, d'une sœur ou d'un "
                    "grand-parent, CH circoncision d'un enfant, SS sans solde")
    date_debut: str = Field(description="Premier jour d'absence, format AAAA-MM-JJ")
    date_fin: str = Field(description="Dernier jour d'absence inclus, format AAAA-MM-JJ")
    motif: str = Field(description="Motif donné par l'utilisateur, ou chaîne vide")


class RechercherDocuments(Arguments):
    question: str = Field(description="Question complète et autonome, toujours traduite en français car les documents "
                                      "sont en français, sans donnée personnelle, "
                                      "ex. « Combien de jours de congé pour un mariage ? »")


class ConsulterEmploye(Arguments):
    employe: str = Field(description="Nom ou matricule de l'employé recherché")
    rubrique: Literal["profil", "solde", "conges", "paie"] = Field(description="Information demandée")
    periode: str = Field(description="Année AAAA (solde, conges) ou mois AAAA-MM (paie) ; vide pour profil")


# ---------- Fonctions exécutées par Python ----------

def _solde(employe_id: int, annee: int) -> dict:
    return bd.lire_solde(employe_id, annee) or {"information": f"Aucun droit enregistré pour {annee}."}


def _conges(employe_id: int, annee: int) -> dict:
    return {"annee": annee, "conges": [c for c in bd.lire_conges(employe_id)
                                       if c["date_debut"].startswith(str(annee))]}


def _paie(employe_id: int, mois: str) -> dict:
    disponibles = bd.lire_mois_paie(employe_id)
    if mois == "dernier" and disponibles:
        mois = disponibles[0]
    fiche = bd.lire_paie(employe_id, mois)
    if fiche is None:
        return {"information": f"Aucune fiche de paie pour {mois}.", "mois_disponibles": disponibles}
    fiche.pop("employe_id")
    return fiche


def consulter_solde(utilisateur: dict, a: ConsulterSolde) -> dict:
    return _solde(utilisateur["employe_id"], a.annee)


def consulter_conges(utilisateur: dict, a: ConsulterConges) -> dict:
    return _conges(utilisateur["employe_id"], a.annee)


def consulter_fiche_paie(utilisateur: dict, a: ConsulterFichePaie) -> dict:
    return _paie(utilisateur["employe_id"], a.mois)


def consulter_profil(utilisateur: dict, a: ConsulterProfil) -> dict:
    return bd.lire_employe(utilisateur["employe_id"])


def consulter_dossier(utilisateur: dict, a: ConsulterDossier) -> dict:
    lire = {"teletravail": bd.lire_teletravail, "notes_frais": bd.lire_notes_frais,
            "formations": bd.lire_inscriptions, "evaluations": bd.lire_evaluations,
            "documents": bd.lire_demandes_documents}[a.rubrique]
    return {a.rubrique: lire(utilisateur["employe_id"])}


def consulter_employe(utilisateur: dict, a: ConsulterEmploye) -> dict:
    """Service RH uniquement. Le droit est vérifié et l'accès enregistré avant toute lecture."""
    cherche = a.employe.strip().lower()
    trouves = [e for e in lister_employes(utilisateur)
               if cherche and (cherche == e["matricule"].lower() or cherche in e["nom"].lower())]
    if len(trouves) != 1:
        return {"information": "Aucun employé trouvé." if not trouves else "Plusieurs employés correspondent.",
                "candidats": [f"{e['nom']} ({e['matricule']})" for e in trouves[:5]]}
    cible = trouves[0]
    verifier_acces(utilisateur, cible["id"], f"consultation_{a.rubrique}")
    if a.rubrique == "profil":
        return bd.lire_employe(cible["id"])
    if a.rubrique == "paie":
        return {"employe": cible["nom"], **_paie(cible["id"], a.periode or "dernier")}
    if not (a.periode.isdigit() and len(a.periode) == 4):
        raise ErreurMetier(t("Précisez l'année au format AAAA."))
    lire = _solde if a.rubrique == "solde" else _conges
    return {"employe": cible["nom"], **lire(cible["id"], int(a.periode))}


# ---------- Listes blanches et déclarations ----------
# nom : (classe des arguments, fonction, description lue par le LLM)
OUTILS_EMPLOYE = {
    "consulter_solde": (ConsulterSolde, consulter_solde,
                        "Donne le solde de congé annuel de l'utilisateur connecté (acquis, pris, restants)."),
    "consulter_conges": (ConsulterConges, consulter_conges,
                         "Liste les congés de l'utilisateur connecté avec dates et statut. Ne crée aucune demande."),
    "consulter_fiche_paie": (ConsulterFichePaie, consulter_fiche_paie,
                             "Donne la fiche de paie de l'utilisateur connecté : brut, retenues, net et détail."),
    "consulter_profil": (ConsulterProfil, consulter_profil,
                         "Donne le profil de l'utilisateur connecté : poste, département, manager, embauche."),
    "consulter_dossier": (ConsulterDossier, consulter_dossier,
                          "Lit une autre partie du dossier de l'utilisateur connecté : télétravail, notes de frais, "
                          "formations, évaluations ou documents demandés."),
    # Pas de fonction ici, car l'agent s'arrête pour demander une confirmation.
    "soumettre_conge": (SoumettreConge, None,
                        "Prépare une demande de congé pour l'utilisateur connecté. L'application lui demandera de "
                        "confirmer. À utiliser seulement si le type et les deux dates sont connus."),
}
OUTILS_RH = {
    **OUTILS_EMPLOYE,
    "consulter_employe": (ConsulterEmploye, consulter_employe,
                          "Réservé au service RH : consulte le profil, le solde, les congés ou la paie d'un AUTRE "
                          "employé. Chaque consultation est enregistrée."),
}


# Le RAG est un outil comme les autres : c'est le LLM qui choisit la base, les documents ou les deux.
OUTIL_DOCUMENTS = {
    "rechercher_documents": (RechercherDocuments, None,
                             "Cherche dans les documents internes les règles de l'entreprise : congés, paie, primes, "
                             "télétravail, frais, formation, sécurité, départ... Ne contient aucune donnée personnelle."),
}


def outils_autorises(utilisateur: dict, avec_documents: bool = False) -> dict:
    """Un employé ne reçoit même pas la description de l'outil réservé au service RH."""
    outils = OUTILS_RH if utilisateur["role"] == "rh" else OUTILS_EMPLOYE
    return {**outils, **OUTIL_DOCUMENTS} if avec_documents else outils


def declarations(utilisateur: dict, avec_documents: bool = False) -> list:
    return [pydantic_function_tool(classe, name=nom, description=description)
            for nom, (classe, _, description) in outils_autorises(utilisateur, avec_documents).items()]
