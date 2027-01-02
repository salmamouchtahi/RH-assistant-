"""Vérifie les questions dictées, avec un faux fournisseur (pas de clé, pas de micro)."""
import io
import wave
from types import SimpleNamespace as Objet

import numpy as np
import openai
from streamlit.testing.v1 import AppTest

import config
from donnees.base_donnees import DOSSIER
from donnees.initialiser_base import MOT_DE_PASSE_DEMO, initialiser
from ia import transcription
from ia.llm import ErreurLLM
from ia.transcription import ErreurAudio, transcrire
from interface import page_chat
from tests.faux import FauxLLM


def controle(nom: str, condition: bool) -> None:
    if not condition:
        raise SystemExit(f"ECHEC : {nom}")
    print("OK :", nom)


def refuse(nom: str, erreur: type, son: bytes) -> None:
    try:
        transcrire(son)
    except erreur:
        print("OK :", nom)
    else:
        raise SystemExit(f"ECHEC : {nom}")


def wav(secondes: float, amplitude: float = 0.3) -> bytes:
    points = amplitude * 32767 * np.sin(np.arange(int(16000 * secondes)) / 10)
    sortie = io.BytesIO()
    with wave.open(sortie, "wb") as w:
        w.setnchannels(1), w.setsampwidth(2), w.setframerate(16000)
        w.writeframes(points.astype("<i2").tobytes())
    return sortie.getvalue()


class FauxFournisseur(FauxLLM):
    """Discussion et transcription. ecoute : réponse (texte, langue) ou erreur."""
    def __init__(self):
        super().__init__()
        self.ecoute, self.sons = ("", ""), []
        self.audio = Objet(transcriptions=Objet(create=self.ecouter))

    def ecouter(self, **requete):
        self.sons.append(requete)
        if isinstance(self.ecoute, Exception):
            raise self.ecoute
        return Objet(text=self.ecoute[0], language=self.ecoute[1])


api = FauxFournisseur()
config.creer_client = lambda *_: api
config.FOURNISSEUR_AUDIO, config.MODELE_AUDIO = "openrouter", "faux-whisper"      # quel que soit votre .env
PAROLE = wav(2)

print("--- Contrôles avant l'envoi ---")
refuse("fichier qui n'est pas un son", ErreurAudio, b"pas un wav")
refuse("enregistrement vide", ErreurAudio, wav(0))
refuse("enregistrement trop court", ErreurAudio, wav(0.2))
refuse("silence", ErreurAudio, wav(2, 0))
refuse("enregistrement trop long", ErreurAudio, wav(transcription.DUREE_MAX + 1))
controle("rien n'a été envoyé au fournisseur", not api.sons)

print("--- Langues ---")
for langue in ("french", "fra", "English", "en", "ara", "arabic", "ary"):
    api.ecoute = (" Bonjour ", langue)
    controle(f"langue acceptée : {langue}", transcrire(PAROLE) == "Bonjour")
controle("le son part au modèle choisi", api.sons[-1]["model"] == "faux-whisper" and api.sons[-1]["file"][1] == PAROLE)
for langue in ("spanish", "de"):
    api.ecoute = ("texte", langue)
    refuse(f"langue refusée : {langue}", ErreurAudio, PAROLE)
api.ecoute = ("شحال بقا ليا [music] ديال الكونجي؟", "ara")
controle("darija gardée telle quelle, sans les bruits signalés", transcrire(PAROLE) == "شحال بقا ليا ديال الكونجي؟")
api.ecoute = ("[music]", "ara")
refuse("musique seule", ErreurAudio, PAROLE)
api.ecoute = ("  ", "french")
refuse("aucune parole reconnue", ErreurAudio, PAROLE)
api.ecoute = openai.OpenAIError("panne")
refuse("panne du fournisseur : message lisible", ErreurLLM, PAROLE)

print("--- Gemini ---")
config.FOURNISSEUR_AUDIO = "gemini"
api.reponses = ["How many days?"]
controle("transcription par le modèle de discussion", transcrire(PAROLE) == "How many days?")
controle("le son est joint au message", api.recus[-1]["messages"][0]["content"][1]["type"] == "input_audio")
for reponse in (transcription.AUTRE_LANGUE, transcription.SANS_PAROLE):
    api.reponses = [reponse]
    refuse(f"réponse {reponse}", ErreurAudio, PAROLE)
config.FOURNISSEUR_AUDIO = "openrouter"

print("--- Discussion ---")
# AppTest ne sait pas enregistrer un son : on remplace la lecture de la barre de question, une seule fois.
lire_saisie, dictees = page_chat._lire_saisie, []
page_chat._lire_saisie = lambda saisie: dictees.pop() if dictees else lire_saisie(saisie)

initialiser()
app = AppTest.from_file(str(DOSSIER / "app.py"), default_timeout=120).run()
app.text_input(key="c_email").input("youssef.alami@argane.example")
app.text_input(key="c_mdp").input(MOT_DE_PASSE_DEMO)
next(b for b in app.button if b.label == "Se connecter").click().run()
app.button(key="nav_1").click().run()
controle("la barre de question a un micro", not app.exception and app.chat_input[0].proto.accept_audio)

api.ecoute, api.reponses = ("Combien de jours me reste-t-il ?", "french"), ["Il vous reste 7 jours."]
dictees.append(("", None, PAROLE))
app.run()
controle("la question dictée reçoit une réponse", not app.exception and [m.markdown[0].value for m in app.chat_message]
         == ["Combien de jours me reste-t-il ?", "Il vous reste 7 jours."])

questions = len(api.recus)
api.ecoute = ("texto", "spanish")
dictees.append(("", None, PAROLE))
app.run()
controle("autre langue : message, l'assistant ne reçoit rien",
         not app.exception and "darija comprise" in app.error[0].value and len(api.recus) == questions)

api.ecoute, api.reponses = ("du 7 au 11 juin", "french"), ["D'accord."]
dictees.append(("Mon congé", None, PAROLE))
app.run()
controle("texte et son ensemble : une seule question", app.chat_message[2].markdown[0].value == "Mon congé du 7 au 11 juin")
