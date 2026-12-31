"""Vérifie la clé et le Tool Calling : un seul appel, aucune donnée RH envoyée."""
from config import FOURNISSEUR, MODELE, ErreurConfiguration, creer_client


def main() -> None:
    try:
        client = creer_client()
    except ErreurConfiguration as erreur:
        raise SystemExit(f"ECHEC : {erreur}")

    import openai
    from pydantic import BaseModel, ConfigDict, Field

    class ConsulterSolde(BaseModel):
        model_config = ConfigDict(extra="forbid")
        annee: int = Field(description="Année demandée, ex. 2026")

    outil = openai.pydantic_function_tool(
        ConsulterSolde, name="consulter_solde",
        description="Donne le solde de congés de l'utilisateur connecté.")

    print(f"Fournisseur : {FOURNISSEUR} | Modèle demandé : {MODELE}")
    try:
        reponse = client.chat.completions.parse(
            model=MODELE, tools=[outil], tool_choice="auto",
            messages=[{"role": "system", "content": "Tu es un assistant RH. Utilise les outils ; n'invente rien."},
                      {"role": "user", "content": "Combien de jours de congé me reste-t-il en 2026 ?"}])
    except openai.AuthenticationError:
        raise SystemExit("ECHEC : clé refusée. Vérifiez-la dans .env.")
    except openai.RateLimitError:
        raise SystemExit("ECHEC : quota atteint ou modèle saturé. Attendez, ou changez de fournisseur.")
    except openai.NotFoundError:
        raise SystemExit("ECHEC : modèle introuvable. Vérifiez MODELE dans .env.")
    except openai.APIConnectionError:
        raise SystemExit("ECHEC : pas de connexion au fournisseur.")
    except openai.APIStatusError as erreur:
        raise SystemExit(f"ECHEC : le fournisseur a répondu {erreur.status_code} : {erreur.message}")

    print("Modèle utilisé :", reponse.model)
    appels = (reponse.choices[0].message.tool_calls or []) if reponse.choices else []
    if not appels:
        raise SystemExit("ECHEC : la clé fonctionne, mais le modèle n'a pas demandé l'outil. Essayez-en un autre.")
    print("Outil demandé :", appels[0].function.name, appels[0].function.arguments)
    print("\nLLM prêt pour l'étape 3.")


if __name__ == "__main__":
    main()
