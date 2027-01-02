"""Faux LLM et faux embeddings, pour tester sans clé ni appel API. Utilisé uniquement par les tests."""
import json
import re
import zlib
from types import SimpleNamespace as Objet


class Appel:
    """Imite un appel d'outil renvoyé par l'API."""
    def __init__(self, identifiant: str, nom: str, **arguments):
        self.id = identifiant
        self.function = Objet(name=nom, arguments=json.dumps(arguments))

    def model_dump(self, exclude_none=True):
        return {"id": self.id, "type": "function", "extra_content": {"signature": "abc"},
                "function": {"name": self.function.name, "arguments": self.function.arguments}}


class FauxLLM:
    """Rejoue des réponses écrites à l'avance : un texte, une liste d'appels ou une erreur."""
    def __init__(self, *reponses):
        self.reponses, self.recus = list(reponses), []
        self.chat = Objet(completions=self)

    def create(self, **requete):
        self.recus.append({**requete, "messages": list(requete["messages"])})
        r = self.reponses.pop(0)
        if isinstance(r, Exception):
            raise r
        texte, appels = (r, None) if isinstance(r, str) else (None, r)
        return Objet(choices=[Objet(message=Objet(content=texte, tool_calls=appels))])


class FauxClient:
    """Faux embeddings : un vecteur compte les mots du texte."""
    def __init__(self, texte: str = ""):
        self.texte, self.lots, self.messages = texte, [], None
        self.embeddings = Objet(create=self._embeddings)
        self.chat = Objet(completions=Objet(create=self._chat))

    def _embeddings(self, model, input, encoding_format):
        self.lots.append(len(input))
        return Objet(data=[Objet(embedding=self._vecteur(t)) for t in input])

    @staticmethod
    def _vecteur(texte: str) -> list[float]:
        v = [0.01] * 2048
        for mot in re.findall(r"\w{4,}", texte.lower()):
            v[zlib.crc32(mot.encode()) % 2048] += 1
        return v

    def _chat(self, model, messages):
        self.messages = messages
        return Objet(choices=[Objet(message=Objet(content=self.texte))])


class FauxFlux(FauxLLM):
    """Comme FauxLLM, mais en flux quand on le demande : le texte arrive par morceaux de trois caractères, et chaque
    appel d'outil en trois morceaux (identifiant et nom, puis ses arguments coupés en deux), avec une signature."""
    def create(self, **requete):
        message = super().create(**requete).choices[0].message
        if not requete.get("stream"):
            return Objet(choices=[Objet(message=message)])
        return iter(self._morceaux(message))

    @staticmethod
    def _morceau(content=None, tool_calls=None):
        return Objet(choices=[Objet(delta=Objet(content=content, tool_calls=tool_calls))])

    def _morceaux(self, message):
        texte = message.content or ""
        for debut in range(0, len(texte), 3):
            yield self._morceau(content=texte[debut:debut + 3])
        for i, a in enumerate(message.tool_calls or []):
            moitie = len(a.function.arguments) // 2
            for d in ({"id": a.id, "type": "function", "extra_content": {"signature": "abc"},
                       "function": {"name": a.function.name, "arguments": ""}},
                      {"function": {"arguments": a.function.arguments[:moitie]}},
                      {"function": {"arguments": a.function.arguments[moitie:]}}):
                yield self._morceau(tool_calls=[_DeltaAppel(i, d)])


class _DeltaAppel:
    """Morceau d'appel d'outil, tel que le SDK OpenAI le donne dans un flux."""
    def __init__(self, index: int, brut: dict):
        self.index, self._brut = index, brut
        self.id = brut.get("id")
        f = brut.get("function")
        self.function = Objet(name=f.get("name"), arguments=f.get("arguments")) if f else None

    def model_dump(self, exclude_none=True):
        return {"index": self.index, **self._brut}
