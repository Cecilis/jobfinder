"""Capa de base de datos SQLite para JobFinder.

Todas las tablas se crean automáticamente al iniciar la aplicación.
Se usa sqlite3 de la biblioteca estándar para mantener cero dependencias extra.
"""
from __future__ import annotations

import json
import sqlite3
from contextlib import contextmanager
from pathlib import Path
from typing import Any, Iterator

BASE_DIR = Path(__file__).resolve().parent.parent
DATA_DIR = BASE_DIR / "data"
DB_PATH = DATA_DIR / "jobfinder.db"

SCHEMA = """
PRAGMA foreign_keys = ON;

CREATE TABLE IF NOT EXISTS profile (
    id             INTEGER PRIMARY KEY CHECK (id = 1),
    nombre         TEXT NOT NULL DEFAULT '',
    email          TEXT NOT NULL DEFAULT '',
    telefono       TEXT NOT NULL DEFAULT '',
    ubicacion      TEXT NOT NULL DEFAULT '',
    linkedin       TEXT NOT NULL DEFAULT '',
    github         TEXT NOT NULL DEFAULT '',
    web            TEXT NOT NULL DEFAULT '',
    titulo         TEXT NOT NULL DEFAULT '',
    resumen        TEXT NOT NULL DEFAULT '',
    updated_at     TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS experiencia (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    cargo          TEXT NOT NULL DEFAULT '',
    empresa        TEXT NOT NULL DEFAULT '',
    ubicacion      TEXT NOT NULL DEFAULT '',
    modalidad      TEXT NOT NULL DEFAULT '',
    fecha_inicio   TEXT NOT NULL DEFAULT '',
    fecha_fin      TEXT NOT NULL DEFAULT '',
    actual         INTEGER NOT NULL DEFAULT 0,
    descripcion    TEXT NOT NULL DEFAULT '',
    logros         TEXT NOT NULL DEFAULT '[]',
    skills         TEXT NOT NULL DEFAULT '[]',
    orden          INTEGER NOT NULL DEFAULT 0,
    created_at     TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at     TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS educacion (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    titulo         TEXT NOT NULL DEFAULT '',
    institucion    TEXT NOT NULL DEFAULT '',
    fecha_inicio   TEXT NOT NULL DEFAULT '',
    fecha_fin      TEXT NOT NULL DEFAULT '',
    descripcion    TEXT NOT NULL DEFAULT '',
    orden          INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS idioma (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre         TEXT NOT NULL DEFAULT '',
    nivel          TEXT NOT NULL DEFAULT '',
    descripcion    TEXT NOT NULL DEFAULT '',
    orden          INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS certificacion (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre         TEXT NOT NULL DEFAULT '',
    emisor         TEXT NOT NULL DEFAULT '',
    fecha          TEXT NOT NULL DEFAULT '',
    url            TEXT NOT NULL DEFAULT '',
    orden          INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS skill (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre         TEXT NOT NULL DEFAULT '',
    categoria      TEXT NOT NULL DEFAULT '',
    nivel          TEXT NOT NULL DEFAULT '',
    orden          INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS oferta (
    id                 INTEGER PRIMARY KEY AUTOINCREMENT,
    titulo             TEXT NOT NULL DEFAULT '',
    empresa            TEXT NOT NULL DEFAULT '',
    url                TEXT NOT NULL DEFAULT '',
    fecha_publicacion  TEXT NOT NULL DEFAULT '',
    fecha_captura      TEXT NOT NULL DEFAULT (datetime('now')),
    detalle            TEXT NOT NULL DEFAULT '',
    requisitos         TEXT NOT NULL DEFAULT '[]',
    idiomas            TEXT NOT NULL DEFAULT '[]',
    salario_publicado  TEXT NOT NULL DEFAULT '',
    salario_candidato  TEXT NOT NULL DEFAULT '',
    modalidad          TEXT NOT NULL DEFAULT '',
    lugar_pais         TEXT NOT NULL DEFAULT '',
    paises_admitidos   TEXT NOT NULL DEFAULT '[]',
    estado             TEXT NOT NULL DEFAULT 'Nueva',
    compatibilidad     INTEGER,
    analisis           TEXT NOT NULL DEFAULT '{}',
    cv_path            TEXT NOT NULL DEFAULT '',
    cv_idioma          TEXT NOT NULL DEFAULT '',
    notas              TEXT NOT NULL DEFAULT '',
    created_at         TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at         TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS importacion (
    id             TEXT PRIMARY KEY,
    data           TEXT NOT NULL DEFAULT '{}',
    created_at     TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Cada oferta conserva su propia versión del CV (historial).
CREATE TABLE IF NOT EXISTS cv_version (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    oferta_id      INTEGER NOT NULL,
    idioma         TEXT NOT NULL DEFAULT 'es',
    metodo         TEXT NOT NULL DEFAULT '',
    compatibilidad INTEGER,
    marca          TEXT NOT NULL DEFAULT '',
    datos          TEXT NOT NULL DEFAULT '{}',
    created_at     TEXT NOT NULL DEFAULT (datetime('now'))
);

-- CV de prueba (preview) guardado por oferta: recomendaciones + datos del CV.
CREATE TABLE IF NOT EXISTS oferta_preview (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    oferta_id       INTEGER NOT NULL,
    idioma          TEXT NOT NULL DEFAULT 'es',
    metodo          TEXT NOT NULL DEFAULT '',
    compatibilidad  INTEGER,
    datos           TEXT NOT NULL DEFAULT '{}',
    recomendaciones TEXT NOT NULL DEFAULT '{}',
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Preguntas de descubrimiento y respuestas del candidato.
CREATE TABLE IF NOT EXISTS entrevista (
    id              INTEGER PRIMARY KEY AUTOINCREMENT,
    oferta_id       INTEGER,
    experiencia_id  INTEGER,
    proyecto_id     INTEGER,
    pregunta        TEXT NOT NULL DEFAULT '',
    respuesta       TEXT NOT NULL DEFAULT '',
    created_at      TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Proyectos personales: no son experiencias laborales, pero pueden destacar en el CV.
CREATE TABLE IF NOT EXISTS proyecto (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    nombre         TEXT NOT NULL DEFAULT '',
    descripcion    TEXT NOT NULL DEFAULT '',
    logros         TEXT NOT NULL DEFAULT '[]',
    skills         TEXT NOT NULL DEFAULT '[]',
    url            TEXT NOT NULL DEFAULT '',
    fecha_inicio   TEXT NOT NULL DEFAULT '',
    fecha_fin      TEXT NOT NULL DEFAULT '',
    destacado      INTEGER NOT NULL DEFAULT 0,
    orden          INTEGER NOT NULL DEFAULT 0,
    created_at     TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at     TEXT NOT NULL DEFAULT (datetime('now'))
);

-- Marcadores literales extraídos de las respuestas.
CREATE TABLE IF NOT EXISTS marcador (
    id             INTEGER PRIMARY KEY AUTOINCREMENT,
    entrevista_id  INTEGER,
    oferta_id      INTEGER,
    texto          TEXT NOT NULL DEFAULT '',
    tipo           TEXT NOT NULL DEFAULT 'logro',
    cargo_id       INTEGER,
    proyecto_id    INTEGER,
    evidencia      TEXT NOT NULL DEFAULT '',
    aceptado       INTEGER NOT NULL DEFAULT 1,
    created_at     TEXT NOT NULL DEFAULT (datetime('now'))
);
"""

# Tablas donde se guardan listas como JSON.
JSON_FIELDS: dict[str, tuple[str, ...]] = {
    "experiencia": ("logros", "skills"),
    "proyecto": ("logros", "skills"),
    "oferta": ("requisitos", "idiomas", "paises_admitidos", "analisis"),
    "oferta_preview": ("datos", "recomendaciones"),
}


def connect() -> sqlite3.Connection:
    DATA_DIR.mkdir(parents=True, exist_ok=True)
    conn = sqlite3.connect(DB_PATH, check_same_thread=False, timeout=30)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON")
    return conn


@contextmanager
def db() -> Iterator[sqlite3.Connection]:
    conn = connect()
    try:
        yield conn
        conn.commit()
    except Exception:
        conn.rollback()
        raise
    finally:
        conn.close()


def init_db() -> None:
    with db() as conn:
        conn.executescript(SCHEMA)
        # Migraciones ligeras para bases creadas antes de estas columnas.
        for tabla, columnas in {
            "entrevista": ["experiencia_id", "proyecto_id"],
            "marcador": ["oferta_id", "proyecto_id"],
        }.items():
            existing = [r[1] for r in conn.execute(f"PRAGMA table_info({tabla})").fetchall()]
            for col in columnas:
                if col not in existing:
                    conn.execute(f"ALTER TABLE {tabla} ADD COLUMN {col} INTEGER")
        conn.execute(
            "INSERT OR IGNORE INTO profile (id) VALUES (1)"
        )


def row_to_dict(table: str, row: sqlite3.Row) -> dict[str, Any]:
    data = dict(row)
    for field in JSON_FIELDS.get(table, ()):
        raw = data.get(field)
        if raw in (None, ""):
            data[field] = {} if field == "analisis" else []
        else:
            try:
                data[field] = json.loads(raw)
            except (ValueError, TypeError):
                data[field] = {} if field == "analisis" else []
    return data


def get_all(table: str, order: str = "orden, id") -> list[dict[str, Any]]:
    with db() as conn:
        if order == "orden, id":
            cols = [r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]
            if "orden" not in cols:
                order = "id DESC"
        rows = conn.execute(f"SELECT * FROM {table} ORDER BY {order}").fetchall()
    return [row_to_dict(table, r) for r in rows]


def get_one(table: str, item_id: int) -> dict[str, Any] | None:
    with db() as conn:
        row = conn.execute(f"SELECT * FROM {table} WHERE id = ?", (item_id,)).fetchone()
    return row_to_dict(table, row) if row else None


def get_profile() -> dict[str, Any]:
    with db() as conn:
        row = conn.execute("SELECT * FROM profile WHERE id = 1").fetchone()
    return dict(row) if row else {}


def update_profile(values: dict[str, Any]) -> dict[str, Any]:
    allowed = {
        "nombre", "email", "telefono", "ubicacion", "linkedin", "github",
        "web", "titulo", "resumen",
    }
    sets = [f"{k} = ?" for k in values if k in allowed]
    if sets:
        params = [values[k] for k in values if k in allowed]
        with db() as conn:
            conn.execute(
                f"UPDATE profile SET {', '.join(sets)}, updated_at = datetime('now') WHERE id = 1",
                params,
            )
    return get_profile()


def insert(table: str, values: dict[str, Any]) -> int:
    data = _encode_json(table, values)
    cols = list(data.keys())
    placeholders = ", ".join("?" for _ in cols)
    with db() as conn:
        cur = conn.execute(
            f"INSERT INTO {table} ({', '.join(cols)}) VALUES ({placeholders})",
            [data[c] for c in cols],
        )
        return int(cur.lastrowid)


def update(table: str, item_id: int, values: dict[str, Any]) -> None:
    data = _encode_json(table, values)
    if not data:
        return
    sets = [f"{k} = ?" for k in data]
    params = list(data.values()) + [item_id]
    with db() as conn:
        cols = [r[1] for r in conn.execute(f"PRAGMA table_info({table})").fetchall()]
        if "updated_at" in cols:
            sets.append("updated_at = datetime('now')")
        conn.execute(
            f"UPDATE {table} SET {', '.join(sets)} WHERE id = ?",
            params,
        )


def delete(table: str, item_id: int) -> None:
    with db() as conn:
        conn.execute(f"DELETE FROM {table} WHERE id = ?", (item_id,))


def _encode_json(table: str, values: dict[str, Any]) -> dict[str, Any]:
    out = dict(values)
    for field in JSON_FIELDS.get(table, ()):
        if field in out and not isinstance(out[field], str):
            out[field] = json.dumps(out[field], ensure_ascii=False)
    if "actual" in out:
        out["actual"] = 1 if out["actual"] else 0
    return out
