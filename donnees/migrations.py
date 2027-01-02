"""Met à jour une base rh.db existante, sans supprimer ni réécrire aucune donnée.

schema.sql décrit la base d'origine (version 0). Chaque évolution est ajoutée ici, et le numéro
de version est gardé dans la base elle-même (PRAGMA user_version).
"""
from donnees.base_donnees import ouvrir

VERSION = 4


def _v1_circuit_conges(c) -> None:
    """Décision du service RH, justificatifs et notifications. « valide_par » et « motif » existaient déjà."""
    colonnes = {l["name"] for l in c.execute("PRAGMA table_info(conges)")}
    for nom in ("commentaire_rh", "date_decision"):
        if nom not in colonnes:
            c.execute(f"ALTER TABLE conges ADD COLUMN {nom} TEXT")
    c.execute("""CREATE TABLE IF NOT EXISTS justificatifs_conges (
        conge_id     INTEGER PRIMARY KEY REFERENCES conges(id),     -- un justificatif par demande
        nom_fichier  TEXT NOT NULL,
        type_mime    TEXT NOT NULL,
        contenu      BLOB NOT NULL,
        depose_le    TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS notifications (
        id              INTEGER PRIMARY KEY,
        utilisateur_id  INTEGER NOT NULL REFERENCES utilisateurs(id),
        conge_id        INTEGER NOT NULL REFERENCES conges(id),
        type            TEXT NOT NULL CHECK (type IN ('demande', 'justificatif', 'decision')),
        message         TEXT NOT NULL,
        lue             INTEGER NOT NULL DEFAULT 0 CHECK (lue IN (0, 1)),
        cree_le         TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        UNIQUE (utilisateur_id, conge_id, type)                     -- jamais deux fois la même
    )""")


def _v2_equipe_reclamations(c) -> None:
    """Annulation d'un congé approuvé, réclamations, et notifications qui couvrent les deux."""
    c.execute("""CREATE TABLE IF NOT EXISTS annulations_conges (
        id           INTEGER PRIMARY KEY,
        conge_id     INTEGER NOT NULL REFERENCES conges(id),
        motif        TEXT NOT NULL,
        statut       TEXT NOT NULL DEFAULT 'en_attente' CHECK (statut IN ('en_attente', 'accepte', 'refuse')),
        demande_le   TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        decide_par   INTEGER REFERENCES employes(id),
        decide_le    TEXT,
        commentaire  TEXT
    )""")
    # Une seule demande d'annulation ouverte par congé.
    c.execute("""CREATE UNIQUE INDEX IF NOT EXISTS idx_annulation_ouverte ON annulations_conges(conge_id)
                 WHERE statut = 'en_attente'""")
    c.execute("""CREATE TABLE IF NOT EXISTS reclamations (
        id           INTEGER PRIMARY KEY,
        employe_id   INTEGER NOT NULL REFERENCES employes(id),
        categorie    TEXT NOT NULL CHECK (categorie IN
                     ('paie', 'conges', 'evaluation', 'conditions', 'relations', 'autre')),
        objet        TEXT NOT NULL,
        statut       TEXT NOT NULL DEFAULT 'ouverte' CHECK (statut IN ('ouverte', 'en_cours', 'resolue', 'rejetee')),
        exclu_id     INTEGER REFERENCES employes(id),     -- membre RH mis en cause : il n'y a pas accès
        cree_le      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    )""")
    c.execute("""CREATE TABLE IF NOT EXISTS messages_reclamations (
        id              INTEGER PRIMARY KEY,
        reclamation_id  INTEGER NOT NULL REFERENCES reclamations(id),
        auteur_id       INTEGER NOT NULL REFERENCES employes(id),
        contenu         TEXT NOT NULL,
        cree_le         TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
    )""")
    # SQLite ne modifie pas un CHECK : la table est recréée, et toutes ses lignes sont recopiées.
    c.execute("""CREATE TABLE notifications_v2 (
        id              INTEGER PRIMARY KEY,
        utilisateur_id  INTEGER NOT NULL REFERENCES utilisateurs(id),
        type            TEXT NOT NULL CHECK (type IN
                        ('demande', 'justificatif', 'decision', 'annulation_responsable', 'annulation_rh',
                         'annulation_info', 'annulation_decision', 'reclamation_rh', 'reclamation_reponse')),
        conge_id        INTEGER REFERENCES conges(id),
        reclamation_id  INTEGER REFERENCES reclamations(id),
        evenement       INTEGER NOT NULL,                  -- demande, annulation ou message à l'origine
        message         TEXT NOT NULL,
        lue             INTEGER NOT NULL DEFAULT 0 CHECK (lue IN (0, 1)),
        cree_le         TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP,
        CHECK ((conge_id IS NULL) <> (reclamation_id IS NULL)),
        UNIQUE (utilisateur_id, type, evenement)            -- jamais deux fois la même
    )""")
    c.execute("""INSERT INTO notifications_v2 (id, utilisateur_id, type, conge_id, evenement, message, lue, cree_le)
                 SELECT id, utilisateur_id, type, conge_id, conge_id, message, lue, cree_le FROM notifications""")
    c.execute("DROP TABLE notifications")
    c.execute("ALTER TABLE notifications_v2 RENAME TO notifications")


def _v3_laboratoire(c) -> None:
    """L'entreprise fictive devient un fabricant de médicaments : seuls des libellés changent.

    Les identifiants restent : personne ne change de compte, d'équipe, de salaire ni de congés.
    """
    noms = {
        ("departements", "nom"): {
            "Informatique": "Recherche et développement", "Commercial": "Promotion médicale",
            "Support client": "Production"},
        ("postes", "intitule"): {
            "Responsable informatique": "Responsable recherche et développement",
            "Développeur": "Chercheur en formulation", "Technicien réseau": "Technicien de laboratoire",
            "Responsable commercial": "Responsable promotion médicale", "Commercial": "Délégué médical",
            "Responsable support": "Responsable de production", "Agent support": "Opérateur de production"},
        ("formations", "titre"): {
            "Python pour l'analyse de données": "Bonnes pratiques de fabrication (BPF)",
            "Relation client et gestion des conflits": "Pharmacovigilance : signaler un effet indésirable"},
    }
    for (table, colonne), remplacements in noms.items():
        for ancien, nouveau in remplacements.items():
            c.execute(f"UPDATE OR IGNORE {table} SET {colonne} = ? WHERE {colonne} = ?", (nouveau, ancien))


def _v4_conversations_epinglees(c) -> None:
    """Une conversation peut être épinglée en haut de l'historique."""
    if "epinglee" not in {l["name"] for l in c.execute("PRAGMA table_info(conversations)")}:
        c.execute("ALTER TABLE conversations ADD COLUMN epinglee INTEGER NOT NULL DEFAULT 0 CHECK (epinglee IN (0, 1))")


def _version(c) -> int:
    return c.execute("PRAGMA user_version").fetchone()[0]


def migrer() -> None:
    """Sans effet si la base est à jour. En cas d'erreur, tout est annulé."""
    with ouvrir() as c:
        if _version(c) >= VERSION:
            return
        c.execute("BEGIN IMMEDIATE")          # une seule migration à la fois...
        version = _version(c)                 # ...et on revérifie une fois le verrou obtenu
        for numero, etape in enumerate((_v1_circuit_conges, _v2_equipe_reclamations, _v3_laboratoire,
                                    _v4_conversations_epinglees), 1):
            if version < numero <= VERSION:
                etape(c)
        c.execute(f"PRAGMA user_version = {VERSION}")
