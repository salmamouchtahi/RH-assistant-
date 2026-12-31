-- Base RH d'origine : 20 tables + 1 vue. Dates au format AAAA-MM-JJ, montants en DH.
-- Les évolutions (notifications, justificatifs, décision RH) sont ajoutées par migrations.py.

-- ===== 1. Organisation =====
CREATE TABLE departements (
    id   INTEGER PRIMARY KEY,
    nom  TEXT NOT NULL UNIQUE
);
CREATE TABLE postes (
    id              INTEGER PRIMARY KEY,
    intitule        TEXT NOT NULL UNIQUE,
    departement_id  INTEGER NOT NULL REFERENCES departements(id),
    categorie       TEXT NOT NULL CHECK (categorie IN ('cadre', 'employe'))
);
CREATE TABLE employes (
    id             INTEGER PRIMARY KEY,
    matricule      TEXT NOT NULL UNIQUE,
    nom            TEXT NOT NULL,
    email          TEXT NOT NULL UNIQUE,
    telephone      TEXT,
    ville          TEXT NOT NULL,
    poste_id       INTEGER NOT NULL REFERENCES postes(id),
    manager_id     INTEGER REFERENCES employes(id),
    date_embauche  TEXT NOT NULL,
    date_sortie    TEXT
);
CREATE TABLE contrats (
    id             INTEGER PRIMARY KEY,
    employe_id     INTEGER NOT NULL REFERENCES employes(id),
    type           TEXT NOT NULL CHECK (type IN ('CDI', 'CDD', 'STAGE')),
    date_debut     TEXT NOT NULL,
    date_fin       TEXT,
    salaire_base   INTEGER NOT NULL CHECK (salaire_base > 0),
    CHECK (type = 'CDI' OR date_fin IS NOT NULL)
);

-- ===== 2. Comptes et sécurité =====
CREATE TABLE utilisateurs (
    id                 INTEGER PRIMARY KEY,
    employe_id         INTEGER NOT NULL UNIQUE REFERENCES employes(id),
    mot_de_passe_hash  TEXT NOT NULL,
    role               TEXT NOT NULL CHECK (role IN ('employe', 'rh')),
    actif              INTEGER NOT NULL DEFAULT 1 CHECK (actif IN (0, 1))
);
CREATE TABLE journal_acces (              -- qui a demandé quoi, et avec quel résultat
    id              INTEGER PRIMARY KEY,
    utilisateur_id  INTEGER REFERENCES utilisateurs(id),
    action          TEXT NOT NULL,
    employe_cible   INTEGER REFERENCES employes(id),
    autorise        INTEGER NOT NULL CHECK (autorise IN (0, 1)),
    date_heure      TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- ===== 3. Congés et temps de travail =====
CREATE TABLE types_conges (
    code                 TEXT PRIMARY KEY,
    libelle              TEXT NOT NULL,
    jours_max            INTEGER,          -- NULL : durée fixée par un certificat
    unite                TEXT NOT NULL CHECK (unite IN ('ouvres', 'calendaires')),
    remunere             INTEGER NOT NULL CHECK (remunere IN (0, 1)),
    justificatif_requis  INTEGER NOT NULL CHECK (justificatif_requis IN (0, 1))
);
CREATE TABLE droits_conges (               -- droits au congé annuel, par année
    employe_id       INTEGER NOT NULL REFERENCES employes(id),
    annee            INTEGER NOT NULL,
    jours_acquis     INTEGER NOT NULL CHECK (jours_acquis >= 0),
    jours_reportes   INTEGER NOT NULL DEFAULT 0 CHECK (jours_reportes BETWEEN 0 AND 5),
    PRIMARY KEY (employe_id, annee)
);
CREATE TABLE conges (
    id             INTEGER PRIMARY KEY,
    employe_id     INTEGER NOT NULL REFERENCES employes(id),
    type_code      TEXT NOT NULL REFERENCES types_conges(code),
    date_debut     TEXT NOT NULL,
    date_fin       TEXT NOT NULL,
    nb_jours       INTEGER NOT NULL CHECK (nb_jours > 0),
    statut         TEXT NOT NULL DEFAULT 'en_attente'
                   CHECK (statut IN ('en_attente', 'approuve', 'refuse', 'annule')),
    motif          TEXT,
    valide_par     INTEGER REFERENCES employes(id),
    date_demande   TEXT NOT NULL,
    CHECK (date_fin >= date_debut),
    CHECK (substr(date_debut, 1, 4) = substr(date_fin, 1, 4))   -- une demande = une seule année
);
CREATE TABLE jours_feries (
    date     TEXT PRIMARY KEY,
    libelle  TEXT NOT NULL
);
CREATE TABLE teletravail (
    id          INTEGER PRIMARY KEY,
    employe_id  INTEGER NOT NULL REFERENCES employes(id),
    date        TEXT NOT NULL,
    statut      TEXT NOT NULL CHECK (statut IN ('en_attente', 'approuve', 'refuse')),
    UNIQUE (employe_id, date)
);

-- ===== 4. Paie et frais =====
CREATE TABLE paie (
    id             INTEGER PRIMARY KEY,
    employe_id     INTEGER NOT NULL REFERENCES employes(id),
    mois           TEXT NOT NULL,          -- AAAA-MM
    date_paiement  TEXT NOT NULL,
    UNIQUE (employe_id, mois)
);
CREATE TABLE lignes_paie (
    id        INTEGER PRIMARY KEY,
    paie_id   INTEGER NOT NULL REFERENCES paie(id),
    libelle   TEXT NOT NULL,
    sens      TEXT NOT NULL CHECK (sens IN ('gain', 'retenue')),
    montant   REAL NOT NULL CHECK (montant >= 0)
);
CREATE TABLE notes_frais (
    id           INTEGER PRIMARY KEY,
    employe_id   INTEGER NOT NULL REFERENCES employes(id),
    date         TEXT NOT NULL,
    categorie    TEXT NOT NULL CHECK (categorie IN ('repas', 'hebergement', 'transport', 'autre')),
    description  TEXT NOT NULL,
    montant      REAL NOT NULL CHECK (montant > 0),
    statut       TEXT NOT NULL CHECK (statut IN ('en_attente', 'approuve', 'refuse', 'rembourse'))
);

-- ===== 5. Développement et administration =====
CREATE TABLE formations (
    id           INTEGER PRIMARY KEY,
    titre        TEXT NOT NULL UNIQUE,
    modalite     TEXT NOT NULL CHECK (modalite IN ('presentiel', 'en_ligne')),
    date_debut   TEXT NOT NULL,
    duree_jours  INTEGER NOT NULL,
    places       INTEGER NOT NULL
);
CREATE TABLE inscriptions_formations (
    employe_id    INTEGER NOT NULL REFERENCES employes(id),
    formation_id  INTEGER NOT NULL REFERENCES formations(id),
    statut        TEXT NOT NULL CHECK (statut IN ('en_attente', 'inscrit', 'termine', 'refuse')),
    PRIMARY KEY (employe_id, formation_id)
);
CREATE TABLE evaluations (
    id             INTEGER PRIMARY KEY,
    employe_id     INTEGER NOT NULL REFERENCES employes(id),
    annee          INTEGER NOT NULL,
    note           INTEGER NOT NULL CHECK (note BETWEEN 1 AND 5),
    commentaire    TEXT NOT NULL,
    evaluateur_id  INTEGER REFERENCES employes(id),
    UNIQUE (employe_id, annee)
);
CREATE TABLE demandes_documents (
    id            INTEGER PRIMARY KEY,
    employe_id    INTEGER NOT NULL REFERENCES employes(id),
    type          TEXT NOT NULL CHECK (type IN
                  ('attestation_travail', 'attestation_salaire', 'domiciliation_salaire')),
    date_demande  TEXT NOT NULL,
    statut        TEXT NOT NULL CHECK (statut IN ('en_attente', 'prete', 'remise'))
);

-- ===== 6. Historique du chat =====
CREATE TABLE conversations (
    id              INTEGER PRIMARY KEY,
    utilisateur_id  INTEGER NOT NULL REFERENCES utilisateurs(id),
    titre           TEXT NOT NULL,
    cree_le         TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);
CREATE TABLE messages (
    id               INTEGER PRIMARY KEY,
    conversation_id  INTEGER NOT NULL REFERENCES conversations(id) ON DELETE CASCADE,
    role             TEXT NOT NULL CHECK (role IN ('user', 'assistant')),
    contenu          TEXT NOT NULL,
    cree_le          TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
);

-- Brut et net sont calculés à partir des lignes : ils ne peuvent pas les contredire.
CREATE VIEW v_paie AS
SELECT p.id, p.employe_id, p.mois, p.date_paiement,
       ROUND(SUM(CASE WHEN l.sens = 'gain' THEN l.montant ELSE 0 END), 2)              AS salaire_brut,
       ROUND(SUM(CASE WHEN l.sens = 'retenue' THEN l.montant ELSE 0 END), 2)           AS retenues,
       ROUND(SUM(CASE WHEN l.sens = 'gain' THEN l.montant ELSE -l.montant END), 2)     AS salaire_net
FROM paie p JOIN lignes_paie l ON l.paie_id = p.id
GROUP BY p.id;

CREATE INDEX idx_conges_employe ON conges(employe_id);
CREATE INDEX idx_lignes_paie ON lignes_paie(paie_id);
CREATE INDEX idx_messages_conversation ON messages(conversation_id);
