"""Base de données SQLite de HomeDesk."""
from __future__ import annotations

import json
import sqlite3
from pathlib import Path

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS meta (
    key TEXT PRIMARY KEY,
    value TEXT
);

-- Un équipement = un sous-dossier du dossier des manuels (ou ajouté à la main)
CREATE TABLE IF NOT EXISTS equipment (
    id INTEGER PRIMARY KEY,
    folder TEXT UNIQUE,              -- nom du sous-dossier (NULL si ajouté à la main)
    name TEXT NOT NULL,
    category TEXT DEFAULT 'Autre',
    brand_model TEXT DEFAULT '',
    location TEXT DEFAULT '',
    install_date TEXT DEFAULT '',    -- AAAA-MM-JJ
    purchase_date TEXT DEFAULT '',
    warranty_end TEXT DEFAULT '',
    warranty_terms TEXT DEFAULT '',  -- ex. « 10 ans pièces, 1 an main-d'œuvre »
    supplier TEXT DEFAULT '',
    notes TEXT DEFAULT ''
);

-- Fichiers indexés (manuels, rapports, photos, notes)
CREATE TABLE IF NOT EXISTS documents (
    id INTEGER PRIMARY KEY,
    source TEXT NOT NULL,            -- 'manuals' | 'reports'
    rel_path TEXT NOT NULL,          -- chemin relatif au dossier source
    filename TEXT NOT NULL,
    folder TEXT DEFAULT '',          -- premier niveau de dossier
    kind TEXT NOT NULL,              -- pdf | image | text | link | other
    pages INTEGER DEFAULT 0,
    size INTEGER DEFAULT 0,
    mtime REAL DEFAULT 0,
    title TEXT DEFAULT '',
    equipment_id INTEGER REFERENCES equipment(id) ON DELETE SET NULL,
    indexed_chars INTEGER DEFAULT 0,
    analyzed_mtime REAL DEFAULT 0,   -- mtime du fichier lors de la dernière analyse IA
    UNIQUE(source, rel_path)
);

CREATE VIRTUAL TABLE IF NOT EXISTS chunks USING fts5(
    text,
    title,                           -- dossier et nom du fichier (cherchable, hors extrait)
    doc_id UNINDEXED,
    page UNINDEXED,
    tokenize = 'unicode61 remove_diacritics 2'
);

CREATE TABLE IF NOT EXISTS actions (
    id INTEGER PRIMARY KEY,
    num INTEGER,
    priority INTEGER NOT NULL DEFAULT 4,   -- 1 à 4
    category TEXT DEFAULT '',
    title TEXT NOT NULL,
    details TEXT DEFAULT '',
    why TEXT DEFAULT '',
    who TEXT DEFAULT '',
    status TEXT DEFAULT 'todo',            -- todo | planned | quoting | in_progress | blocked | done
    due_date TEXT DEFAULT '',
    budget REAL,
    refs TEXT DEFAULT '[]',                 -- JSON [{doc, pages, label}]
    depends_on TEXT DEFAULT '[]',           -- JSON [num, ...]
    equipment_id INTEGER REFERENCES equipment(id) ON DELETE SET NULL,
    questions TEXT DEFAULT '',
    created_at TEXT DEFAULT (date('now')),
    done_at TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS action_log (
    id INTEGER PRIMARY KEY,
    action_id INTEGER NOT NULL REFERENCES actions(id) ON DELETE CASCADE,
    date TEXT DEFAULT (date('now')),
    text TEXT NOT NULL
);

CREATE TABLE IF NOT EXISTS contractors (
    id INTEGER PRIMARY KEY,
    name TEXT NOT NULL,
    trade TEXT DEFAULT '',
    phone TEXT DEFAULT '',
    email TEXT DEFAULT '',
    website TEXT DEFAULT '',
    rbq_license TEXT DEFAULT '',
    other_license TEXT DEFAULT '',        -- CMEQ, CMMTQ, etc.
    license_checked TEXT DEFAULT '',      -- date de vérification
    rating INTEGER,
    notes TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS quotes (
    id INTEGER PRIMARY KEY,
    action_id INTEGER NOT NULL REFERENCES actions(id) ON DELETE CASCADE,
    contractor_id INTEGER REFERENCES contractors(id) ON DELETE SET NULL,
    company TEXT DEFAULT '',
    amount REAL,
    received_date TEXT DEFAULT '',
    delay TEXT DEFAULT '',
    chosen INTEGER DEFAULT 0,
    notes TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS expenses (
    id INTEGER PRIMARY KEY,
    date TEXT NOT NULL,
    amount REAL NOT NULL,
    category TEXT DEFAULT '',
    description TEXT DEFAULT '',
    action_id INTEGER REFERENCES actions(id) ON DELETE SET NULL,
    contractor_id INTEGER REFERENCES contractors(id) ON DELETE SET NULL,
    equipment_id INTEGER REFERENCES equipment(id) ON DELETE SET NULL
);

-- Tâches d'entretien récurrentes
CREATE TABLE IF NOT EXISTS maintenance (
    id INTEGER PRIMARY KEY,
    title TEXT NOT NULL,
    details TEXT DEFAULT '',
    equipment_id INTEGER REFERENCES equipment(id) ON DELETE SET NULL,
    every_n INTEGER NOT NULL DEFAULT 12,
    unit TEXT NOT NULL DEFAULT 'month',   -- day | week | month | year
    next_due TEXT NOT NULL,
    last_done TEXT DEFAULT '',
    refs TEXT DEFAULT '[]',
    active INTEGER DEFAULT 1
);

-- Analyse IA : exécutions et propositions à valider
CREATE TABLE IF NOT EXISTS analysis_runs (
    id INTEGER PRIMARY KEY,
    started_at TEXT DEFAULT (datetime('now')),
    finished_at TEXT DEFAULT '',
    scope TEXT DEFAULT '',
    provider TEXT DEFAULT '',
    model TEXT DEFAULT '',
    status TEXT DEFAULT 'running',          -- running | done | error | cancelled
    done_steps INTEGER DEFAULT 0,
    total_steps INTEGER DEFAULT 0,
    current TEXT DEFAULT '',
    proposals INTEGER DEFAULT 0,
    error TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS proposals (
    id INTEGER PRIMARY KEY,
    run_id INTEGER REFERENCES analysis_runs(id) ON DELETE SET NULL,
    kind TEXT NOT NULL,                     -- action | maintenance | warranty
    status TEXT DEFAULT 'pending',          -- pending | accepted | rejected
    data TEXT NOT NULL,                     -- JSON
    doc_id INTEGER REFERENCES documents(id) ON DELETE SET NULL,
    pages TEXT DEFAULT '',
    quote TEXT DEFAULT '',
    verified INTEGER DEFAULT 0,
    duplicate_of TEXT DEFAULT '',
    created_at TEXT DEFAULT (datetime('now')),
    decided_at TEXT DEFAULT ''
);

CREATE TABLE IF NOT EXISTS maintenance_log (
    id INTEGER PRIMARY KEY,
    maintenance_id INTEGER NOT NULL REFERENCES maintenance(id) ON DELETE CASCADE,
    date TEXT NOT NULL,
    note TEXT DEFAULT ''
);
"""


def connect(path: Path | str) -> sqlite3.Connection:
    """Une connexion par fil d'exécution. WAL : les lectures ne bloquent pas l'écriture,
    et une écriture attend (busy_timeout) au lieu d'échouer si une autre est en cours."""
    con = sqlite3.connect(str(path), timeout=30, check_same_thread=False)
    con.row_factory = sqlite3.Row
    con.execute("PRAGMA foreign_keys = ON")
    con.execute("PRAGMA busy_timeout = 30000")
    if str(path) != ":memory:":
        con.execute("PRAGMA journal_mode = WAL")
    return con


MIGRATIONS = {  # colonnes ajoutées après la version 1.0
    "equipment": [("warranty_terms", "TEXT DEFAULT ''")],
    "documents": [("analyzed_mtime", "REAL DEFAULT 0")],
}


def init_db(con: sqlite3.Connection) -> None:
    cols = {r["name"] for r in con.execute("PRAGMA table_info(chunks)")} if con.execute(
        "SELECT 1 FROM sqlite_master WHERE name='chunks'").fetchone() else set()
    if cols and "title" not in cols:  # ancien index : le reconstruire
        con.execute("DROP TABLE chunks")
        if con.execute("SELECT 1 FROM sqlite_master WHERE name='documents'").fetchone():
            con.execute("UPDATE documents SET mtime=0")
    con.executescript(SCHEMA)
    for table, cols in MIGRATIONS.items():
        have = {r["name"] for r in con.execute(f"PRAGMA table_info({table})")}
        for name, decl in cols:
            if name not in have:
                con.execute(f"ALTER TABLE {table} ADD COLUMN {name} {decl}")
    con.commit()


def get_meta(con, key, default=None):
    row = con.execute("SELECT value FROM meta WHERE key=?", (key,)).fetchone()
    return json.loads(row["value"]) if row else default


def set_meta(con, key, value):
    con.execute(
        "INSERT INTO meta(key, value) VALUES(?, ?) ON CONFLICT(key) DO UPDATE SET value=excluded.value",
        (key, json.dumps(value)),
    )
    con.commit()


def rows(cur) -> list[dict]:
    return [dict(r) for r in cur.fetchall()]


def row(cur) -> dict | None:
    r = cur.fetchone()
    return dict(r) if r else None
