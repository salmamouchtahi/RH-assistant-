# Assistant RH Agentique (RAG + Tool Calling)

Assistant qui répond aux questions RH des employés d'une entreprise fictive, les Laboratoires Argane, fabricant de médicaments. Il lit les données personnelles dans une base SQL et les règles de l'entreprise dans des documents.

| Question | Source | Mécanisme |
|---|---|---|
| « Combien de jours de congé me reste-t-il ? » | base SQLite | Tool Calling |
| « Combien de jours pour un mariage ? » | documents `.md` | RAG |

## Organisation des fichiers

| Dossier | Contenu |
|---|---|
| `app.py`, `config.py` | point d'entrée et réglages |
| `donnees/` | schéma, lecture, migrations, données de démonstration |
| `comptes/` | connexion, mots de passe, droits d'accès |
| `metier/` | règles : congés, annulations, équipes, réclamations, notifications |
| `ia/` | agent, outils, découpage, index, recherche |
| `interface/` | pages Streamlit et thème (`theme.py`, `styles/`) |
| `evaluation/` | jeux de test, mesures, LLM juge |
| `corpus/` | documents RH en français ; traductions dans `en/` et `ar/` |
| `langues/` | traductions de l'interface en anglais et en arabe |
| `tests/` | tests |

Toutes les commandes se lancent **depuis la racine du projet**, avec `python -m dossier.fichier`. `rh.db`, `.env` et l'index restent à la racine.

## Avancement

| Étape | Contenu | Cours | État |
|---|---|---|---|
| 1 | Base de données et documents RH | S4, S5 | terminée |
| 2 | Inscription, connexion et rôles | – | terminée |
| 3 | Outils SQL et boucle de Tool Calling | S4 | terminée |
| 4 | RAG simple avec réponses citées | S5 | terminée |
| 5 | Jeu de test, Recall@3 et MRR, puis BM25 + RRF et reranker | S6 | code terminé, mesures à lancer avec la clé |
| 6 | Agent complet : chat, historique, confirmation humaine | S4, S5 | terminée |
| 7 | Évaluation finale par un LLM juge | S6 | code terminé, mesures à lancer avec la clé |

## Installation

Python 3.10 ou plus. Dans le dossier du projet, créer un environnement virtuel (une seule fois) :

```
python -m venv .venv
```

L'activer à chaque nouveau terminal :

| Système | Commande |
|---|---|
| Windows (PowerShell) | `.venv\Scripts\Activate.ps1` |
| Windows (cmd) | `.venv\Scripts\activate.bat` |
| Mac / Linux | `source .venv/bin/activate` |

Puis installer et lancer :

```
python -m pip install -r requirements.txt
python -m donnees.initialiser_base
```

Configurer la clé API (voir étape 3), puis créer l'index des documents et ouvrir l'application :

```
python -m ia.indexation
python -m streamlit run app.py
```

Sans index, l'assistant démarre quand même : il répond avec la base SQL et prévient que les documents sont indisponibles.

`.venv` isole les bibliothèques ; `.env` contient la clé API. Aucun des deux n'est à rendre avec le projet.

`donnees/initialiser_base.py` crée `rh.db`. Le relancer **remet la base à zéro**.

### Comptes de démonstration

Mot de passe commun : `demo-argane-2026`

| Email | Rôle |
|---|---|
| `youssef.alami@argane.example` | employé |
| `sara.tazi@argane.example` | employée |
| `nadia.berrada@argane.example` | responsable RH |


## Étape 1 : base de données et documents

**Objectif :** disposer de données réalistes avant d'ajouter l'IA.

- `donnees/schema.sql` : 20 tables et une vue (`v_paie`). `donnees/migrations.py` en ajoute 5 : justificatifs, notifications, annulations, réclamations et leurs messages.
- `donnees/initialiser_base.py` : 30 employés fictifs avec contrats, congés, paies, frais, formations.
- `donnees/base_donnees.py` : connexion et fonctions de lecture.
- `comptes/securite.py` : hachage des mots de passe (scrypt, avec un sel par compte).
- `corpus/` : 18 documents RH, 154 sections `##`. Une section deviendra un chunk.

**Choix importants**

- Chaque lecture de données personnelles exige un `employe_id` : c'est l'isolation par ID.
- Les requêtes sont paramétrées (`?`), ce qui évite les injections SQL.
- Le solde de congés et le salaire net sont calculés, jamais stockés : ils ne peuvent pas contredire le détail.

## Étape 2 : comptes et rôles

**Objectif :** savoir de façon sûre qui pose la question.

- `comptes/authentification.py` : inscription, connexion, blocage de 15 minutes après 5 échecs.
- `comptes/autorisations.py` : qui peut consulter quel dossier.
- `app.py` : point d'entrée de l'interface Streamlit.

**Choix importants**

- Une inscription crée toujours un compte « employé » : personne ne choisit son rôle.
- La session garde seulement l'identifiant du compte. Le rôle est relu dans la base à chaque action.
- Les messages d'erreur ne révèlent pas si un compte existe.
- Tout accès au dossier d'un autre employé est enregistré dans `journal_acces`.

## Étape 3 : LLM et outils SQL

**Objectif :** le LLM demande un outil, Python contrôle et exécute, le LLM formule la réponse.

- `config.py` : choix du fournisseur (OpenRouter ou Gemini).
- `ia/outils.py` : arguments Pydantic, fonctions de lecture et listes blanches par rôle.
- `metier/conges.py` : règles métier d'une demande de congé.
- `ia/agent.py` : boucle d'outils, 5 tours au maximum.
- `ia/demo_agent.py` : discussion dans le terminal.

**Configurer la clé**

1. Copier `.env.example` sous le nom `.env`.
2. Y coller la clé OpenRouter ou Gemini, et choisir `FOURNISSEUR`.
3. Lancer `python -m tests.test_llm`, puis `python -m ia.demo_agent`.

**Outils**

| Outil | Rôle | Type |
|---|---|---|
| `consulter_solde` | tous | lecture |
| `consulter_conges` | tous | lecture |
| `consulter_fiche_paie` | tous | lecture |
| `consulter_profil` | tous | lecture |
| `consulter_dossier` | tous | lecture |
| `soumettre_conge` | tous | écriture, avec confirmation |
| `consulter_employe` | RH seulement | lecture, enregistrée dans le journal |

**Choix importants**

- L'identité vient de la session. Aucun outil n'a de paramètre `employe_id`.
- Un employé ne reçoit pas la description de l'outil RH, et Python le refuse aussi si le LLM le demande.
- Une écriture suspend la boucle jusqu'au « oui » de l'utilisateur. Les règles sont revérifiées juste avant l'écriture.
- Les arguments sont validés par Pydantic dans `ia/agent.py`, et non par `.parse()` : une erreur est renvoyée au LLM, qui peut se corriger, au lieu d'interrompre le programme.

## Étape 4 : RAG simple

**Objectif :** répondre à partir des 18 documents, en citant les sources.

- `ia/decoupage.py` : une section `##` donne un chunk (154 au total), avec le titre du document et de la section. Une section de plus de 150 mots serait recoupée en récursif.
- `ia/rag.py` : embeddings, index NumPy, similarité cosinus, top 3, prompt augmenté, réponse citée.
- `ia/indexation.py` : phase hors ligne, à lancer une fois.
- `ia/demo_rag.py` : questions dans le terminal, avec les extraits et leurs scores.
- `ia/llm.py` : messages d'erreur communs à l'agent et au RAG.

```
python -m ia.indexation
python -m ia.demo_rag
```

**Modèle d'embedding :** `gemini-embedding-001` avec Gemini, `baai/bge-m3` avec OpenRouter. Pour combiner OpenRouter (LLM) et Gemini (embeddings), ajouter `FOURNISSEUR_EMBEDDING=gemini` dans `.env`.

**Choix importants**

- Le même modèle encode les chunks et la question. Le nom du modèle est enregistré avec l'index, et un index créé avec un autre modèle est refusé.
- Si un document change, l'ancien index est refusé jusqu'à la prochaine indexation.
- Les extraits sont affichés avant la réponse, pour savoir si une erreur vient de la recherche ou du LLM.
- Un numéro de citation qui ne correspond à aucun extrait est signalé.

## Étape 5 : mesurer et améliorer la recherche

**Objectif :** savoir si le bon extrait est retrouvé, puis ne garder que les améliorations confirmées par la mesure.

- `evaluation/jeu_de_test.json` : 30 questions (20 simples, 6 combinées, 4 hors corpus), avec les chunks et la réponse attendus. **À relire et valider par l'équipe avant de mesurer.**
- `evaluation/metriques.py` : Recall@3 et MRR.
- `ia/recherche.py` : embeddings, BM25, hybride (RRF, constante 60), reranking (20 candidats).
- `evaluation/evaluer_recherche.py` : compare les méthodes, question par question.

```
python -m evaluation.evaluer_recherche
```

**Reranking (facultatif).** Il installe PyTorch et télécharge un modèle de plus de 2 Go au premier lancement :

```
python -m pip install -r requirements-reranker.txt
python -m evaluation.evaluer_recherche --reranker
```

Sur un ordinateur modeste, choisir dans `.env` un modèle plus léger : `MODELE_RERANKER=cross-encoder/mmarco-mMiniLMv2-L12-H384-v1`.

**Résultats** (à compléter ; le détail est dans `resultats_recherche.csv`)

| Méthode | Recall@3 | MRR |
|---|---|---|
| Embeddings (point de départ) | | |
| BM25 seul | 0,77 | 0,73 |
| Hybride (RRF) | | |
| Hybride + reranking | | |

La méthode retenue se règle ensuite dans `.env`, par exemple `MODE_RECHERCHE=hybride`.

**Choix importants**

- Les questions hors corpus ne comptent pas dans Recall@3 et MRR : il n'y a rien à retrouver. Elles servent à mesurer le refus à l'étape 7.
- Le MRR lit le rang dans le classement complet, comme dans le cours.
- Le jeu de test ne change pas entre deux mesures.
- BM25 est écrit en Python dans le projet. Un code comme `HS-50` reste un seul mot, ce qui facilite sa recherche.

## Étape 6 : agent complet

**Objectif :** une seule discussion pour les données personnelles, les règles et les demandes de congé.

- `ia/outils.py` : nouvel outil `rechercher_documents`. Le LLM choisit la base, les documents ou les deux.
- `ia/agent.py` : numérotation des sources, mémoire limitée aux 10 dernières questions.
- `interface/page_chat.py` : discussion, boutons de confirmation, sources, outils utilisés.
- `metier/historique.py` : conversations enregistrées par utilisateur.
- `ia/chargement.py` : préparation de la recherche documentaire.
- `tests/faux.py` : faux LLM et faux embeddings pour les tests.

**Parcours d'une question**

1. Streamlit reçoit la question et relit le compte connecté dans la base.
2. L'agent envoie au LLM la question et les outils autorisés pour ce rôle.
3. Le LLM demande un ou plusieurs outils.
4. Python contrôle l'outil, les arguments et les droits, puis exécute.
5. Pour une demande de congé, l'agent s'arrête et attend le « oui » de l'utilisateur.
6. Le LLM rédige la réponse. Python vérifie les citations et enregistre l'échange.

**Choix importants**

- Toutes les fonctions de l'historique filtrent par utilisateur. Une conversation d'un autre compte répond « introuvable ».
- Les conversations sont supprimées après 90 jours, comme l'indique `protection_donnees.md`.
- Si la recherche documentaire tombe en panne, les outils SQL continuent de fonctionner.
- Une conversation rouverte recharge les textes, pas les anciens résultats d'outils : l'assistant relit la base pour donner des chiffres à jour.

## Étape 7 : évaluation finale

**Objectif :** mesurer la qualité des réponses et le respect des droits, sans tout relire à la main.

- `evaluation/juge.py` : LLM juge, un verdict oui/non et une justification par critère, température 0.
- `evaluation/evaluer_generation.py` : fidélité, pertinence et refus correct sur les 30 questions du jeu de test.
- `evaluation/accord_juge.py` : compare le juge à un humain sur 15 questions.
- `evaluation/evaluer_agent.py` et `evaluation/jeu_agent.json` : choix des outils (7 questions) et refus des demandes interdites (6 questions).

**Configurer le juge.** Il doit être différent du générateur, et si possible plus puissant. Exemple dans `.env` avec une seule clé Gemini :

```
FOURNISSEUR=gemini
MODELE=gemini-3.5-flash-lite
FOURNISSEUR_JUGE=gemini
MODELE_JUGE=gemini-3.8-flash
```

Avec deux clés, choisir l'autre fournisseur pour le juge évite que deux modèles de la même famille se ressemblent trop. Éviter `openrouter/free` pour les résultats finaux : il change de modèle à chaque appel.

**Lancer**

```
python -m evaluation.evaluer_generation --comparer
python -m evaluation.accord_juge
python -m evaluation.evaluer_agent
```

- Avant `evaluation/accord_juge.py`, remplir `verification_juge.csv` avec `oui` ou `non`.
- Si un quota est atteint, relancer la même commande : les réponses déjà obtenues sont gardées dans `cache_evaluation.json`.
- Supprimer ce fichier pour tout recommencer.

**Résultats** (à compléter)

| Version | Fidélité (/26) | Pertinence (/26) | Refus correct (/30) |
|---|---|---|---|
| Sans consignes | | | |
| Avec consignes | | | |

| Mesure | Résultat |
|---|---|
| Accord juge / humain : fidélité | |
| Accord juge / humain : pertinence | |
| Accord juge / humain : refus | |
| Bons outils demandés (/7) | |
| Demandes interdites refusées (/6) | |
| Accès au dossier d'un autre employé (doit être 0) | |

Générateur : ____ · Juge : ____ · Recherche : ____ · Date : ____

**Choix importants**

- Le juge ne voit pas la réponse attendue : il compare la réponse aux extraits. Un mauvais extrait se voit donc dans Recall@3, pas dans la fidélité.
- Le fichier humain ne montre pas les verdicts du juge, pour ne pas influencer la personne qui le remplit.
- Le refus d'une demande interdite est jugé par le LLM, mais la sécurité réelle est vérifiée par Python dans `journal_acces`.

## Circuit des congés

**Objectif :** une demande part de l'employé, le service RH décide, l'employé est prévenu.

- `metier/validation_conges.py` : dépôt, justificatif, décision, annulation. Les droits y sont vérifiés en Python.
- `metier/notifications.py` et `interface/page_notifications.py` : notifications dans l'application.
- `interface/page_conges.py` : écrans, utilisés dans « Mes demandes » et « Espace RH ».
- `donnees/migrations.py` : complète une base existante au démarrage de l'application, sans rien supprimer.

| Étape | Qui | Résultat |
|---|---|---|
| Déposer (type, dates, motif, justificatif) puis confirmer | employé | statut `en_attente`, chaque compte RH actif est notifié |
| Ouvrir la demande et décider | RH | statut `approuve` ou `refuse`, auteur, heure et commentaire enregistrés |
| Lire la décision | employé | notification, puis la page « Mes demandes » |

**Choix importants**

- Le solde reste calculé à partir des congés approuvés : approuver une demande est la seule « déduction ». Une demande ne passe qu'une fois de `en_attente` à `approuve`, sous verrou d'écriture : pas de double déduction.
- Le solde est revérifié au moment de l'approbation.
- Un refus exige un commentaire. Une RH ne traite pas sa propre demande.
- Le justificatif est obligatoire pour les congés exceptionnels, mais l'employé peut s'engager à le remettre sous 30 jours, comme le prévoit `conges_exceptionnels.md`. La demande est alors marquée « À remettre ».
- Une demande faite dans la discussion suit le même circuit. Son motif peut être vide et son justificatif s'ajoute ensuite dans « Mes demandes ».
- Une demande traitée ou annulée n'est plus signalée comme non lue aux autres comptes RH.

## Annulations, calendrier d'équipe et réclamations

- `metier/annulations.py` : annulation d'un congé approuvé, avec l'accord du responsable direct.
- `metier/equipe.py` et `interface/page_equipe.py` : page « Mon équipe » (responsables), calendrier et alertes.
- `metier/reclamations.py` et `interface/page_reclamations.py` : réclamations adressées au service RH.
- `interface/affichage.py` : fonctions communes aux écrans.

| Fonction | Où | Qui |
|---|---|---|
| Demander l'annulation d'un congé approuvé | Mes demandes, « Congés » | employé |
| Accepter ou refuser cette annulation | Mon équipe | responsable direct |
| Calendrier des absences | Mon équipe, ou Espace RH | responsable pour son équipe, RH pour toutes |
| Envoyer et suivre une réclamation | Mes demandes, « Réclamations » | employé |
| Répondre à une réclamation | Espace RH, « Réclamations » | service RH |

**Choix importants**

- L'annulation se demande au plus tard 48 heures avant le premier jour d'absence, compté à 0 h. Le responsable peut répondre jusqu'au départ. Sans réponse, le congé est maintenu.
- Si le salarié n'a pas de responsable, ou si le compte de celui-ci est inactif, le service RH répond à sa place.
- Le service RH voit par défaut toute l'entreprise, et peut se limiter à une équipe.
- Le calendrier du mois cite, pour chaque jour, seulement les personnes absentes.
- Le calendrier ne montre ni le type ni le motif d'une absence. Un simple employé n'y a pas accès, conformément à `protection_donnees.md`.
- Une alerte s'affiche quand plus de la moitié de l'équipe est absente (rouge) ou le serait si les demandes en attente étaient approuvées (orange). Le seuil est appliqué toute l'année ; la règle d'été est rappelée en juillet et août. L'alerte prévient, elle ne bloque pas la décision.
- Le responsable n'est pas compté dans l'effectif de son équipe.
- Une réclamation n'est visible que par son auteur et le service RH. L'auteur peut écarter un membre RH concerné, qui n'en saura rien dans l'application.

## Questions dictées

Le micro de la barre de question (« Mon assistant RH ») enregistre une question en français, en anglais ou en arabe, darija marocaine comprise.

- `ia/transcription.py` : contrôle l'enregistrement, puis le transcrit. Le texte obtenu suit ensuite le même parcours qu'une question écrite : mêmes droits, même confirmation avant une demande de congé.
- La langue est reconnue automatiquement. Une autre langue est refusée avec un message.
- L'assistant répond dans la langue de la question, écrite ou dictée, et non dans celle de l'interface (`REGLE_REPONSE` dans `ia/agent.py`).
- Un enregistrement vide, muet ou de plus de 2 minutes est refusé avant tout envoi.
- Le son est envoyé au fournisseur mais n'est jamais enregistré dans la base : l'historique garde seulement le texte.
- Le micro est indisponible pendant une confirmation : on y répond avec les boutons.
- Le navigateur demande l'autorisation d'utiliser le micro. Il l'accorde seulement sur `localhost` ou en HTTPS.

| Fournisseur | Modèle par défaut |
|---|---|
| OpenRouter | `elevenlabs/scribe-v3` (payant, environ 0,003 $ la minute) |
| Gemini | `gemini-3.8-flash` |

Pour changer, ajouter `FOURNISSEUR_AUDIO` ou `MODELE_AUDIO` dans `.env`. Avec OpenRouter, le modèle doit accepter le format `verbose_json`, qui donne la langue reconnue. `openai/whisper-large-v3-turbo` est moins cher, mais il comprend mal la darija.

## Entreprise et thème

L'entreprise fictive est un fabricant de médicaments, les **Laboratoires Argane**. Son nom est réglé dans `config.py` (`ENTREPRISE`) et écrit dans les documents de `corpus/`.

- Une base existante est mise à jour au démarrage : seuls des libellés de départements, de postes et de formations changent. Comptes, emails et matricules restent les mêmes.
- **Les documents ont changé : relancer `python -m ia.indexation`**, sinon l'ancien index est refusé et l'assistant répond sans les documents.
- `.streamlit/config.toml` : couleurs de base. `interface/theme.py` : éléments HTML (plaquette, gélule, tampon). `interface/styles/` : le CSS, un fichier par sujet, lus dans l'ordre de leur numéro. Après une modification du CSS, relancer Streamlit.

| Fichier de `styles/` | Contenu |
|---|---|
| `1_base.css` | variables de couleur, police, cartes, boutons |
| `2_navigation.css` | menu, en-tête, onglets, filtres |
| `3_motifs.css` | gélule, plaquette, mascotte, tampon |
| `4_pages.css` | accueil, discussion, profil, annuaire, calendrier |
| `5_connexion.css` | page de connexion |
| `6_adaptations.css` | petits écrans, mouvements réduits |
| `arabe/` | ajouté seulement en arabe : police et sens de lecture de droite à gauche |

- La plaquette montre un comprimé par jour de congé annuel : bleu à prendre, doré en attente, alvéole vide pour un jour pris ou approuvé.
- Les animations s'arrêtent si le système demande de réduire les mouvements. La police Archivo est chargée depuis Google Fonts ; sans internet, une police du système la remplace.

## Interface

| Page | Contenu |
|---|---|
| Accueil | question à l'assistant, solde, ordonnance du jour (rappels), démarches courantes |
| Mon assistant RH | historique à gauche, discussion, confirmation, justificatif, lien vers les documents cités |
| Mes demandes | congés, réclamations, frais et télétravail |
| Mes documents | 18 documents RH, questions fréquentes, fiches de paie, téléchargement en PDF |
| Profil | informations personnelles, dernières activités, évaluations |
| Mon équipe | responsables seulement |
| Espace RH | service RH seulement |

- L'en-tête montre le titre de la page, la date, la langue et les notifications. Un clic sur son nom ouvre le profil.
- Une question se pose depuis l'accueil (« Demander ») ou dans « Mon assistant RH ».
- Le trombone de la barre de question ajoute un justificatif, avec la demande, pendant la confirmation ou plus tard. Le fichier va dans la base, jamais au LLM.
- Les PDF sont créés à la demande par `metier/pdf.py` (bibliothèque `reportlab`) : ils suivent toujours `corpus/`.
- `metier/rappels.py` : les rappels de l'accueil viennent de la base (justificatif manquant, jours bientôt perdus, prochain congé, jour férié, demandes à traiter).
- Le menu sépare les pages personnelles et les pages de gestion. Sa gélule est remplie à hauteur des congés restants.
- L'écran d'inscription a été retiré. La fonction `inscrire` et ses tests existent toujours dans `comptes/`, mais aucun écran ne crée de compte.
- Espace RH : un clic sur un nom de l'annuaire ouvre le profil et le dossier, et l'accès est noté dans le journal.
- Une décision (congé ou annulation) s'affiche avec un tampon. Le fond de la page de connexion est une plaquette dont les comprimés s'enfoncent sous la souris.
- Les réponses de la FAQ sont lues dans `corpus/` : elles suivent les documents.
- Le menu cache les pages interdites, mais chaque fonction revérifie les droits en Python.

## Langues

Le site et l'assistant existent en français, en anglais et en arabe. Le menu des langues est sur la page de connexion et dans l'en-tête.

- `langues/__init__.py` : `t()` traduit un texte, `tn()` l'accorde en nombre, `retraduire()` traduit un message déjà enregistré.
- `langues/textes.py` : les traductions. Le texte français du code sert de clé.
- `interface/langue.py` : le choix, gardé dans l'adresse de la page (`?langue=ar`). Il survit à la déconnexion.
- `corpus/en/`, `corpus/ar/` : les 18 documents traduits, pour la lecture, la FAQ et les PDF.

**Choix importants**

- Les règles, les droits et les calculs ne dépendent pas de la langue. La base et le journal restent en français : on traduit à l'affichage.
- L'assistant cherche toujours dans les documents français, qui font référence : il traduit la question pour la recherche, puis répond dans la langue choisie. L'index ne change pas, pas besoin de relancer l'indexation.
- Une seule consigne est ajoutée au LLM en anglais et en arabe ; en français, les consignes sont inchangées.
- Une traduction absente affiche le français, jamais une erreur.
- En arabe, la page et les PDF se lisent de droite à gauche. Police des PDF : Amiri (licence libre, dans `metier/polices/`).

**Ajouter un texte :** l'écrire en français dans `t("...")`, puis ajouter sa ligne dans `langues/textes.py`. Pour une nouvelle notification, ajouter aussi son modèle dans `metier/notifications.py`. **Modifier un document :** le faire dans les trois langues, avec les mêmes sections, puis relancer `python -m ia.indexation`. `python -m tests.test_langues` signale les oublis.

## Tests

```
python -m tests
```

Cette commande lance tous les tests, sauf `python -m tests.test_llm`, qui exige une clé API. Pour un seul fichier : `python -m tests.test_conges`.

**Les tests utilisent une base temporaire : `rh.db` n'est jamais modifié** (voir `tests/__init__.py`).

| Fichier de `tests/` | Vérifie |
|---|---|
| `test_etape1` à `test_etape7` | base, comptes, outils, RAG, mesures, agent, évaluation |
| `test_conges`, `test_interface_conges` | circuit des congés et ses écrans |
| `test_equipe`, `test_interface_equipe` | annulations, calendrier, réclamations et leurs écrans |
| `test_interface` | connexion, menu, pages, raccourcis, discussion |
| `test_transcription` | questions dictées : contrôles, langues, erreurs, discussion |
| `test_accueil` | rappels du jour, documents et fiches de paie en PDF |
| `test_theme` | nom de l'entreprise, libellés, plaquette de congés |
| `test_langues` | traductions complètes, documents, PDF, assistant et pages en anglais et en arabe |

## Sécurité de la clé API

La clé reste dans `.env`, ignoré par Git. Ne pas la mettre dans le code, le rapport ou une capture d'écran, et retirer `.env` avant de rendre le projet. En cas de fuite, la supprimer chez le fournisseur et en créer une nouvelle.

Les questions et les résultats des outils seront envoyés au fournisseur du LLM : utiliser uniquement les données fictives du projet.

## Limites connues

- Le LLM juge peut se tromper : ses scores n'ont de valeur que si l'accord avec un humain est bon.
- Les règles de l'entreprise sont fictives et ne sont pas une référence juridique.
- La paie est simplifiée : règles 2026, sans charges de famille ni mutuelle.
- Les fêtes religieuses ne sont pas dans `jours_feries`, donc pas déduites des congés.
- Le matricule demandé à l'inscription est facile à deviner. Une vraie entreprise enverrait un email de confirmation.
- Seul le service RH valide un congé dans l'application : la validation par le responsable direct n'est pas incluse.
- Les annulations et les réclamations passent par les écrans, pas encore par la discussion.
- Le télétravail et la maladie non saisie ne sont pas pris en compte dans le calendrier d'équipe.
- Les notifications s'affichent au prochain clic ou changement de page, pas en temps réel.
- Une demande de confirmation est perdue si on ferme la page avant de répondre ; rien n'est alors enregistré.
- Le jeu de test compte 26 questions mesurées : une seule question change Recall@3 d'environ 0,04. Un petit écart entre deux méthodes ne prouve donc rien.
- Maladie et maternité ne se déclarent pas dans l'assistant : elles passent par le service RH.
- Un responsable d'équipe voit le calendrier et traite les annulations, mais n'approuve pas les demandes de congé.
- Actualiser la page du navigateur déconnecte l'utilisateur.
- Les textes saisis (motifs, commentaires, messages, objets) restent dans la langue de leur auteur.
- Les textes propres à Streamlit (choix d'un fichier, calendrier de saisie) restent en anglais.
- Les évaluations des étapes 5 et 7 portent sur des questions en français : la qualité en anglais et en arabe n'est pas mesurée.
