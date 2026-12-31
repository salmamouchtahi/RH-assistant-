"""Question dictée : l'enregistrement devient un texte, traité ensuite comme une question écrite.

Le son est envoyé au fournisseur puis oublié : ni la base ni l'historique ne le gardent.
Aucun code Streamlit ici.
"""
import base64
import io
import re
import wave

import numpy as np

import config
from ia.llm import ErreurLLM, erreurs_traduites
from langues import t

# Code court, code long ou nom anglais, selon le modèle. La darija est annoncée comme de l'arabe, ou « ary ».
LANGUES_ACCEPTEES = {"fr", "fra", "fre", "french", "en", "eng", "english", "ar", "ara", "ary", "arabic"}
DUREE_MIN, DUREE_MAX = 0.5, 120      # secondes ; le fournisseur abandonne après une minute de traitement
AMPLITUDE_MIN = 0.01                 # sur 1 : en dessous, le micro n'a rien capté

AUTRE_LANGUE, SANS_PAROLE = "AUTRE_LANGUE", "SANS_PAROLE"
CONSIGNE = ("Transcris mot à mot cet enregistrement, dans la langue parlée, sans traduire, sans répondre à la question "
            "et sans commentaire. Écris la darija marocaine comme elle est parlée, en lettres arabes, sans la corriger en arabe "
            f"standard. Si la langue n'est ni le français, ni l'anglais, ni l'arabe, écris seulement {AUTRE_LANGUE}. "
            f"Si personne ne parle, écris seulement {SANS_PAROLE}.")


class ErreurAudio(Exception):
    """Enregistrement inutilisable. Le message peut être montré à l'utilisateur."""


def controler(son: bytes) -> None:
    """Avant tout envoi : sur un silence, un modèle peut inventer une phrase au lieu de ne rien renvoyer."""
    try:
        with wave.open(io.BytesIO(son)) as w:
            duree, largeur = w.getnframes() / w.getframerate(), w.getsampwidth()
            donnees = w.readframes(w.getnframes())
    except (wave.Error, EOFError, ZeroDivisionError):
        raise ErreurAudio(t("Enregistrement illisible. Recommencez.")) from None
    if duree > DUREE_MAX:
        raise ErreurAudio(t("Enregistrement trop long : {n} minutes au maximum.", n=DUREE_MAX // 60))
    muet = False
    if largeur == 2:                 # 16 bits : le format du micro de Streamlit
        points = np.frombuffer(donnees[:len(donnees) // 2 * 2], dtype="<i2")
        muet = not points.size or np.abs(points.astype(np.int32)).max() / 32768 < AMPLITUDE_MIN
    if duree < DUREE_MIN or muet:
        raise _rien_entendu()


def _rien_entendu() -> ErreurAudio:
    return ErreurAudio(t("Je n'ai rien entendu. Vérifiez votre micro et recommencez."))


def _par_transcription(client, son: bytes) -> tuple[str, str]:
    r = client.audio.transcriptions.create(model=config.MODELE_AUDIO, file=("question.wav", son, "audio/wav"),
                                           response_format="verbose_json", temperature=0)
    texte = re.sub(r"\[[^\]]*\]", " ", r.text or "")      # bruits signalés par le modèle : « [music] »
    return re.sub(r"\s+", " ", texte), (getattr(r, "language", None) or "").lower()


def _par_chat(client, son: bytes) -> tuple[str, str]:
    """Gemini n'a pas de point d'accès de transcription au format OpenAI : le modèle de discussion écoute le son."""
    r = client.chat.completions.create(model=config.MODELE_AUDIO, temperature=0, messages=[{"role": "user", "content": [
        {"type": "text", "text": CONSIGNE},
        {"type": "input_audio", "input_audio": {"data": base64.b64encode(son).decode(), "format": "wav"}}]}])
    if not r.choices:
        raise ErreurLLM(t("Le modèle a renvoyé une réponse vide."))
    texte = (r.choices[0].message.content or "").strip()
    if texte.startswith(AUTRE_LANGUE):
        return texte, "autre"
    return ("" if texte.startswith(SANS_PAROLE) else texte), ""


def transcrire(son: bytes) -> str:
    """Texte d'un enregistrement WAV en français, en anglais ou en arabe (darija comprise). La langue est reconnue, pas choisie."""
    controler(son)
    client = config.creer_client(config.FOURNISSEUR_AUDIO)
    methode = _par_chat if config.FOURNISSEUR_AUDIO == "gemini" else _par_transcription
    with erreurs_traduites():
        texte, langue = methode(client, son)
    if not texte.strip():
        raise _rien_entendu()
    if langue and langue not in LANGUES_ACCEPTEES:
        raise ErreurAudio(t("À l'oral, je comprends le français, l'anglais et l'arabe, darija comprise. Recommencez, ou écrivez votre question."))
    return texte.strip()
