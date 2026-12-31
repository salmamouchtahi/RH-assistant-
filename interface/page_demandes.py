"""« Mes demandes » : congés, réclamations, frais et télétravail de l'utilisateur connecté."""
from interface.affichage import SECTIONS_DEMANDES, onglets
from interface.page_dossier import bloc_conges, bloc_demandes
from interface.page_reclamations import mes_reclamations


def page_demandes(utilisateur: dict) -> None:
    section = onglets(SECTIONS_DEMANDES, "section_demandes")
    if section == "Congés":
        bloc_conges(utilisateur, utilisateur["employe_id"])
    elif section == "Réclamations":
        mes_reclamations(utilisateur)
    else:
        bloc_demandes(utilisateur["employe_id"])
