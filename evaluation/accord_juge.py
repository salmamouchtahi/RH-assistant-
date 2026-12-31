"""Compare le juge à un humain. Remplir d'abord verification_juge.csv avec oui ou non."""
import csv
from pathlib import Path

from evaluation.evaluer_generation import CRITERES, FICHIER_HUMAIN, FICHIER_RESULTATS


def lire_csv(chemin: Path) -> list[dict]:
    for encodage in ("utf-8-sig", "cp1252"):          # Excel peut changer l'encodage à l'enregistrement
        try:
            texte = chemin.read_text(encoding=encodage)
            break
        except UnicodeDecodeError:
            continue
    separateur = ";" if ";" in texte.splitlines()[0] else ","
    return list(csv.DictReader(texte.splitlines(keepends=True), delimiter=separateur))


def comparer(humain: list[dict], juge: list[dict]) -> tuple[dict, list[str], int]:
    """Renvoie {critère: [accords, total]}, les désaccords, et les réponses changées depuis (ignorées)."""
    normal = lambda t: " ".join(t.split())
    verdicts = {l["id"]: l for l in juge if l["version"] == "avec consignes"}
    totaux, desaccords, ignorees = {c: [0, 0] for c in CRITERES}, [], 0
    for h in humain:
        j = verdicts.get(h["id"])
        if j is None or normal(j["reponse"]) != normal(h["reponse"]):
            ignorees += 1
            continue
        for c in CRITERES:
            avis = h[f"humain_{c}"].strip().lower()
            if avis not in ("oui", "non"):
                continue
            totaux[c][1] += 1
            if avis == j[c]:
                totaux[c][0] += 1
            else:
                desaccords.append(f"{h['id']} {c} : humain {avis}, juge {j[c]} ({j['pourquoi_' + c]})")
    return totaux, desaccords, ignorees


def main() -> None:
    if not (FICHIER_HUMAIN.exists() and FICHIER_RESULTATS.exists()):
        raise SystemExit("Lancez d'abord : python -m evaluation.evaluer_generation")
    totaux, desaccords, ignorees = comparer(lire_csv(FICHIER_HUMAIN), lire_csv(FICHIER_RESULTATS))
    if ignorees:
        print(f"{ignorees} réponse(s) ignorée(s) : elles ont changé depuis. Supprimez {FICHIER_HUMAIN.name} "
              "et relancez evaluer_generation.py pour repartir de réponses à jour.")
    if not any(t for _, t in totaux.values()):
        raise SystemExit(f"Aucun avis humain trouvé. Remplissez {FICHIER_HUMAIN.name} avec oui ou non.")
    for c, (accords, total) in totaux.items():
        print(f"{c:<16}{accords}/{total}" + (f"  ({100 * accords / total:.0f} %)" if total else ""))
    print("\nDésaccords à relire :" if desaccords else "\nAucun désaccord.")
    for d in desaccords:
        print(" -", d)


if __name__ == "__main__":
    main()
