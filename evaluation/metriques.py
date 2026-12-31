"""Métriques de recherche : Recall@k et MRR (séance 6, chapitre 4)."""
import json
from pathlib import Path

FICHIER_JEU = Path(__file__).parent / "jeu_de_test.json"


def charger_jeu() -> list[dict]:
    return json.loads(FICHIER_JEU.read_text(encoding="utf-8"))


def recall_at_k(classement: list[str], attendus: list[str], k: int = 3) -> float:
    """Bons extraits trouvés dans le top-k ÷ bons extraits attendus."""
    return len(set(classement[:k]) & set(attendus)) / len(attendus)


def rang_premier(classement: list[str], attendus: list[str]) -> int | None:
    """Rang du premier bon extrait, lu dans le classement complet. Les rangs commencent à 1."""
    return next((rang for rang, c in enumerate(classement, start=1) if c in attendus), None)


def evaluer(classer, jeu: list[dict], k: int = 3) -> dict:
    """classer(question) -> identifiants de TOUS les chunks, du meilleur au moins bon."""
    lignes = []
    for q in jeu:
        if not q["chunks_attendus"]:     # hors corpus : rien à retrouver, non compté
            continue
        classement = classer(q["question"])
        rang = rang_premier(classement, q["chunks_attendus"])
        lignes.append({"id": q["id"], "type": q["type"], "question": q["question"], "rang": rang,
                       "recall": recall_at_k(classement, q["chunks_attendus"], k)})
    return {"lignes": lignes,
            "recall": sum(l["recall"] for l in lignes) / len(lignes),
            "mrr": sum(1 / l["rang"] if l["rang"] else 0 for l in lignes) / len(lignes)}
