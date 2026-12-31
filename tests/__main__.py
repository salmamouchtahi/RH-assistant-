"""Lance tous les tests, chacun dans son propre processus. test_llm.py est à part : il exige une clé."""
import os
import subprocess
import sys
from pathlib import Path

DOSSIER = Path(__file__).parent
echecs = 0
for fichier in sorted(DOSSIER.glob("test_*.py")):
    if fichier.stem == "test_llm":
        continue
    r = subprocess.run([sys.executable, "-m", f"tests.{fichier.stem}"], cwd=DOSSIER.parent, capture_output=True,
                       text=True, encoding="utf-8", errors="replace", env={**os.environ, "PYTHONIOENCODING": "utf-8"})
    controles = sum(l.startswith("OK") for l in r.stdout.splitlines())
    print(f"{'OK   ' if r.returncode == 0 else 'ECHEC'} {fichier.stem:<26} {controles} contrôles", flush=True)
    if r.returncode:
        echecs += 1
        print("      " + ((r.stderr or r.stdout).strip().splitlines() or ["?"])[-1])
sys.exit(1 if echecs else 0)
