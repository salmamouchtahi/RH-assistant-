"""Hachage des mots de passe (bibliothèque standard uniquement)."""
import hashlib
import hmac
import os


def _calculer(mot_de_passe: str, sel: bytes) -> bytes:
    return hashlib.scrypt(mot_de_passe.encode("utf-8"), salt=sel, n=2**14, r=8, p=1)


def hacher(mot_de_passe: str) -> str:
    """Renvoie « sel$hash ». Le mot de passe en clair n'est jamais enregistré."""
    sel = os.urandom(16)  # un sel différent par utilisateur
    return f"{sel.hex()}${_calculer(mot_de_passe, sel).hex()}"


def verifier(mot_de_passe: str, enregistre: str) -> bool:
    """Recalcule le hash avec le même sel, puis compare."""
    sel, attendu = enregistre.split("$")
    calcule = _calculer(mot_de_passe, bytes.fromhex(sel))
    return hmac.compare_digest(calcule, bytes.fromhex(attendu))
