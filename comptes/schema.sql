-- Comptes de Finanza. Aucune donnée financière n'a de colonne ici, et le serveur refuse tout champ inconnu.
CREATE TABLE IF NOT EXISTS comptes (
  id        TEXT PRIMARY KEY,
  pseudo    TEXT NOT NULL,
  pseudo_k  TEXT NOT NULL UNIQUE,            -- en minuscules : « Léa » et « léa » sont le même compte
  email     TEXT,                            -- facultatif
  sel       TEXT NOT NULL,
  hash      TEXT NOT NULL,                   -- le mot de passe n'arrive jamais ici, même chiffré : seulement une clé dérivée, hachée
  role      TEXT NOT NULL DEFAULT 'membre',  -- membre | admin
  statut    TEXT NOT NULL DEFAULT 'actif',   -- actif | suspendu
  langue    TEXT, pays TEXT, version TEXT, systeme TEXT,
  cree_le   TEXT NOT NULL,                   -- AAAA-MM-JJ : le jour suffit
  vu_le     TEXT NOT NULL,
  reinit    TEXT, reinit_fin INTEGER         -- code de remplacement du mot de passe (haché), valable 24 h
);
CREATE INDEX IF NOT EXISTS comptes_vu ON comptes (vu_le);
CREATE UNIQUE INDEX IF NOT EXISTS un_seul_admin ON comptes (role) WHERE role = 'admin';

CREATE TABLE IF NOT EXISTS sessions (
  jeton  TEXT PRIMARY KEY,                   -- haché
  compte TEXT NOT NULL,
  genre  TEXT NOT NULL,                      -- app | admin
  fin    INTEGER NOT NULL
);
CREATE INDEX IF NOT EXISTS sessions_compte ON sessions (compte);

CREATE TABLE IF NOT EXISTS essais (          -- limite les tentatives ; l'adresse IP n'est gardée que brouillée, et effacée chaque nuit
  k   TEXT PRIMARY KEY,
  n   INTEGER NOT NULL,
  fin INTEGER NOT NULL
);
