"""Tests. Lancer tous les tests depuis la racine du projet : python -m tests

Ce fichier est exécuté avant chaque test : la base utilisée est temporaire, rh.db n'est jamais touché.
"""
import tempfile
from pathlib import Path

from donnees import base_donnees

base_donnees.CHEMIN_BASE = Path(tempfile.mkdtemp()) / "test.db"
