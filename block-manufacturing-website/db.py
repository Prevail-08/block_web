"""Local SQLite and Turso database connection."""

import os
import sqlite3
from contextlib import contextmanager

DB_PATH = os.path.join(
    os.path.dirname(__file__), "data", "app.db"
)


class TursoCursor:
    def __init__(self, cursor):
        self.cursor = cursor

    def execute(self, sql, parameters=()):
        self.cursor.execute(sql, parameters)
        return self

    def executescript(self, script):
        statement = ""
        for char in script:
            statement += char
            if char == ";" and sqlite3.complete_statement(statement):
                self.cursor.execute(statement)
                statement = ""
        if statement.strip():
            self.cursor.execute(statement)

    def fetchone(self):
        row = self.cursor.fetchone()
        if row is None:
            return None
        columns = [c[0] for c in self.cursor.description]
        return dict(zip(columns, row))

    def fetchall(self):
        columns = [c[0] for c in self.cursor.description]
        return [
            dict(zip(columns, row))
            for row in self.cursor.fetchall()
        ]

    @property
    def lastrowid(self):
        return self.cursor.lastrowid


def get_connection():
    url = os.getenv("TURSO_DATABASE_URL")
    token = os.getenv("TURSO_AUTH_TOKEN")

    if url and token:
        import libsql
        return libsql.connect(
            database=url,
            auth_token=token
        )

    if os.getenv("VERCEL"):
        raise RuntimeError("Turso credentials are missing")

    os.makedirs(os.path.dirname(DB_PATH), exist_ok=True)
    conn = sqlite3.connect(DB_PATH)
    conn.row_factory = sqlite3.Row
    conn.execute("PRAGMA foreign_keys = ON;")
    return conn


@contextmanager
def db_cursor(commit=False):
    conn = get_connection()

    try:
        cur = conn.cursor()

        if os.getenv("TURSO_DATABASE_URL"):
            cur = TursoCursor(cur)

        yield cur

        if commit:
            conn.commit()

    except Exception:
        conn.rollback()
        raise

    finally:
        conn.close()

SCHEMA = """
CREATE TABLE IF NOT EXISTS users (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    email TEXT NOT NULL UNIQUE,
    password_hash TEXT NOT NULL,
    role TEXT NOT NULL DEFAULT 'editor' CHECK (role IN ('admin','editor')),
    is_active INTEGER NOT NULL DEFAULT 1,
    last_login_at TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS site_settings (
    id INTEGER PRIMARY KEY CHECK (id = 1),
    company_name TEXT NOT NULL DEFAULT 'Block Co.',
    address TEXT DEFAULT '',
    phone TEXT DEFAULT '',
    email TEXT DEFAULT '',
    hours TEXT DEFAULT '',
    social_facebook TEXT DEFAULT '',
    social_instagram TEXT DEFAULT '',
    social_linkedin TEXT DEFAULT '',
    notification_emails TEXT DEFAULT '',
    inquiry_intro TEXT DEFAULT '',
    confirmation_subject TEXT DEFAULT 'We received your inquiry',
    confirmation_template TEXT DEFAULT '',
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS categories (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    slug TEXT NOT NULL UNIQUE,
    description TEXT DEFAULT '',
    display_order INTEGER NOT NULL DEFAULT 0,
    is_active INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS products (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    name TEXT NOT NULL,
    slug TEXT NOT NULL UNIQUE,
    category TEXT NOT NULL DEFAULT 'general',
    size_label TEXT DEFAULT '',
    dimensions TEXT DEFAULT '',
    short_description TEXT DEFAULT '',
    description TEXT DEFAULT '',
    specs_json TEXT DEFAULT '{}',
    price_amount REAL,
    price_unit TEXT DEFAULT '',
    image_path TEXT DEFAULT '',
    is_active INTEGER NOT NULL DEFAULT 1,
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS projects (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    title TEXT NOT NULL,
    slug TEXT NOT NULL UNIQUE,
    client_name TEXT DEFAULT '',
    location TEXT DEFAULT '',
    completed_on TEXT,
    summary TEXT DEFAULT '',
    body TEXT DEFAULT '',
    cover_image TEXT DEFAULT '',
    is_published INTEGER NOT NULL DEFAULT 0,
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS project_images (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    project_id INTEGER NOT NULL REFERENCES projects(id) ON DELETE CASCADE,
    image_path TEXT NOT NULL,
    caption TEXT DEFAULT '',
    sort_order INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS customers (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    email TEXT NOT NULL UNIQUE,
    name TEXT DEFAULT '',
    phone TEXT DEFAULT '',
    company TEXT DEFAULT '',
    city TEXT DEFAULT '',
    first_inquiry_at TEXT,
    last_inquiry_at TEXT,
    total_inquiries INTEGER NOT NULL DEFAULT 0
);

CREATE TABLE IF NOT EXISTS inquiries (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    ref_code TEXT UNIQUE NOT NULL,
    name TEXT NOT NULL,
    email TEXT NOT NULL,
    phone TEXT DEFAULT '',
    company TEXT DEFAULT '',
    block_type TEXT DEFAULT '',
    dimensions TEXT DEFAULT '',
    quantity INTEGER,
    delivery_city TEXT DEFAULT '',
    delivery_address TEXT DEFAULT '',
    timeline TEXT DEFAULT '',
    budget_range TEXT DEFAULT '',
    description TEXT DEFAULT '',
    attachment_path TEXT DEFAULT '',
    status TEXT NOT NULL DEFAULT 'new' CHECK (status IN ('new','contacted','quoted','completed','archived')),
    source TEXT DEFAULT '',
    ip_address TEXT,
    user_agent TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE INDEX IF NOT EXISTS idx_inquiries_status ON inquiries(status);
CREATE INDEX IF NOT EXISTS idx_inquiries_created ON inquiries(created_at);
CREATE INDEX IF NOT EXISTS idx_inquiries_email ON inquiries(email);

CREATE TABLE IF NOT EXISTS inquiry_notes (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    inquiry_id INTEGER NOT NULL REFERENCES inquiries(id) ON DELETE CASCADE,
    user_id INTEGER REFERENCES users(id),
    note TEXT NOT NULL,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS inquiry_events (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    inquiry_id INTEGER NOT NULL REFERENCES inquiries(id) ON DELETE CASCADE,
    user_id INTEGER REFERENCES users(id),
    event_type TEXT NOT NULL,
    details TEXT,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS testimonials (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    customer_name TEXT NOT NULL,
    company TEXT DEFAULT '',
    rating INTEGER CHECK (rating BETWEEN 1 AND 5),
    body TEXT NOT NULL,
    is_published INTEGER NOT NULL DEFAULT 0,
    sort_order INTEGER NOT NULL DEFAULT 0,
    created_at TEXT NOT NULL DEFAULT (datetime('now'))
);

CREATE TABLE IF NOT EXISTS faqs (
    id INTEGER PRIMARY KEY AUTOINCREMENT,
    question TEXT NOT NULL,
    answer TEXT NOT NULL,
    sort_order INTEGER NOT NULL DEFAULT 0,
    is_published INTEGER NOT NULL DEFAULT 1
);

CREATE TABLE IF NOT EXISTS site_content (
    key TEXT PRIMARY KEY,
    value TEXT,
    updated_at TEXT NOT NULL DEFAULT (datetime('now')),
    updated_by INTEGER REFERENCES users(id)
);
"""


def init_db():

    with db_cursor(commit=True) as cur:
        cur.executescript(SCHEMA)
        cur.execute("SELECT id FROM site_settings WHERE id = 1")
        if not cur.fetchone():
            cur.execute(
                "INSERT INTO site_settings (id, company_name) VALUES (1, 'Block Co.')"
            )
        defaults = {
            "home_hero_title": "Building Strong Foundations",
            "home_hero_subtitle": "Quality concrete blocks for every project, from residential to industrial.",
            "home_hero_cta_label": "Request a Quote",
            "home_hero_cta_url": "/quote",
            "home_value_prop": "We manufacture durable, precision-engineered concrete blocks trusted by builders across the region.",
            "home_about_excerpt": "Three generations of block manufacturing expertise, serving residential, commercial, and industrial projects.",
            "about_body": "Founded with a commitment to quality and reliability, our family-owned block manufacturing business has grown into a trusted partner for builders, contractors, and developers. We combine traditional craftsmanship with modern production techniques to deliver consistent, high-strength blocks for every project size.",
            "services_intro": "From standard blocks to custom mixes, we provide end-to-end support for your build.",
            "contact_intro": "Reach out to discuss your project, request samples, or schedule a site visit.",
            "footer_blurb": "Quality concrete blocks, delivered on time, every time.",
        }
        for k, v in defaults.items():
            cur.execute(
                "INSERT OR IGNORE INTO site_content (key, value) VALUES (?, ?)",
                (k, v),
            )
