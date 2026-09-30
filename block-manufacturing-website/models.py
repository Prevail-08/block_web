"""Query helpers for the block manufacturing site."""
from __future__ import annotations

import secrets
from datetime import datetime
from typing import Optional

from db import db_cursor


def get_settings() -> dict:
    with db_cursor() as cur:
        cur.execute("SELECT * FROM site_settings WHERE id = 1")
        row = cur.fetchone()
        return dict(row) if row else {}


def get_content(key: str, default: str = "") -> str:
    with db_cursor() as cur:
        cur.execute("SELECT value FROM site_content WHERE key = ?", (key,))
        row = cur.fetchone()
        return row["value"] if row and row["value"] is not None else default


def set_content(key: str, value: str, user_id: Optional[int] = None) -> None:
    with db_cursor(commit=True) as cur:
        cur.execute(
            """INSERT INTO site_content (key, value, updated_at, updated_by)
               VALUES (?, ?, datetime('now'), ?)
               ON CONFLICT(key) DO UPDATE SET
                   value = excluded.value,
                   updated_at = datetime('now'),
                   updated_by = excluded.updated_by""",
            (key, value, user_id),
        )


def get_all_content() -> dict:
    with db_cursor() as cur:
        cur.execute("SELECT key, value FROM site_content")
        return {r["key"]: r["value"] for r in cur.fetchall()}


def get_user_by_email(email: str) -> Optional[dict]:
    with db_cursor() as cur:
        cur.execute("SELECT * FROM users WHERE email = ?", (email,))
        row = cur.fetchone()
        return dict(row) if row else None


def get_user_by_id(user_id: int) -> Optional[dict]:
    with db_cursor() as cur:
        cur.execute("SELECT * FROM users WHERE id = ?", (user_id,))
        row = cur.fetchone()
        return dict(row) if row else None


def list_users() -> list:
    with db_cursor() as cur:
        cur.execute("SELECT * FROM users ORDER BY created_at DESC")
        return [dict(r) for r in cur.fetchall()]


def create_user(name: str, email: str, password_hash: str, role: str = "editor") -> int:
    with db_cursor(commit=True) as cur:
        cur.execute(
            "INSERT INTO users (name, email, password_hash, role) VALUES (?, ?, ?, ?)",
            (name, email, password_hash, role),
        )
        return cur.lastrowid


def update_user(user_id: int, fields: dict) -> None:
    if not fields:
        return
    cols = ", ".join(f"{k} = ?" for k in fields)
    vals = list(fields.values()) + [user_id]
    with db_cursor(commit=True) as cur:
        cur.execute(f"UPDATE users SET {cols}, updated_at = datetime('now') WHERE id = ?", vals)


def touch_last_login(user_id: int) -> None:
    with db_cursor(commit=True) as cur:
        cur.execute("UPDATE users SET last_login_at = datetime('now') WHERE id = ?", (user_id,))


def list_products(active_only: bool = False) -> list:
    sql = "SELECT * FROM products"
    if active_only:
        sql += " WHERE is_active = 1"
    sql += " ORDER BY sort_order ASC, name ASC"
    with db_cursor() as cur:
        cur.execute(sql)
        return [dict(r) for r in cur.fetchall()]


def get_product(product_id: int) -> Optional[dict]:
    with db_cursor() as cur:
        cur.execute("SELECT * FROM products WHERE id = ?", (product_id,))
        row = cur.fetchone()
        return dict(row) if row else None


def get_product_by_slug(slug: str) -> Optional[dict]:
    with db_cursor() as cur:
        cur.execute("SELECT * FROM products WHERE slug = ?", (slug,))
        row = cur.fetchone()
        return dict(row) if row else None


def create_product(data: dict) -> int:
    with db_cursor(commit=True) as cur:
        cur.execute(
            """INSERT INTO products
               (name, slug, category, size_label, dimensions, short_description,
                description, specs_json, price_amount, price_unit, image_path,
                is_active, sort_order)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                data["name"], data["slug"], data.get("category", "general"),
                data.get("size_label", ""), data.get("dimensions", ""),
                data.get("short_description", ""), data.get("description", ""),
                data.get("specs_json", "{}"), data.get("price_amount"),
                data.get("price_unit", ""), data.get("image_path", ""),
                data.get("is_active", 1), data.get("sort_order", 0),
            ),
        )
        return cur.lastrowid


def update_product(product_id: int, data: dict) -> None:
    if not data:
        return
    cols = ", ".join(f"{k} = ?" for k in data)
    vals = list(data.values()) + [product_id]
    with db_cursor(commit=True) as cur:
        cur.execute(f"UPDATE products SET {cols}, updated_at = datetime('now') WHERE id = ?", vals)


def delete_product(product_id: int) -> None:
    with db_cursor(commit=True) as cur:
        cur.execute("DELETE FROM products WHERE id = ?", (product_id,))


def list_projects(published_only: bool = False) -> list:
    sql = "SELECT * FROM projects"
    if published_only:
        sql += " WHERE is_published = 1"
    sql += " ORDER BY sort_order ASC, completed_on DESC, id DESC"
    with db_cursor() as cur:
        cur.execute(sql)
        return [dict(r) for r in cur.fetchall()]


def get_project(project_id: int) -> Optional[dict]:
    with db_cursor() as cur:
        cur.execute("SELECT * FROM projects WHERE id = ?", (project_id,))
        row = cur.fetchone()
        return dict(row) if row else None


def get_project_by_slug(slug: str) -> Optional[dict]:
    with db_cursor() as cur:
        cur.execute("SELECT * FROM projects WHERE slug = ?", (slug,))
        row = cur.fetchone()
        return dict(row) if row else None


def get_project_images(project_id: int) -> list:
    with db_cursor() as cur:
        cur.execute(
            "SELECT * FROM project_images WHERE project_id = ? ORDER BY sort_order ASC, id ASC",
            (project_id,),
        )
        return [dict(r) for r in cur.fetchall()]


INQUIRY_STATUSES = ("new", "contacted", "quoted", "completed", "archived")


def _generate_ref_code() -> str:
    today = datetime.utcnow().strftime("%Y%m%d")
    suffix = secrets.token_hex(2).upper()
    return f"INQ-{today}-{suffix}"


def create_inquiry(data: dict) -> int:
    with db_cursor(commit=True) as cur:
        ref = data.get("ref_code") or _generate_ref_code()
        cur.execute(
            """INSERT INTO inquiries
               (ref_code, name, email, phone, company, block_type, dimensions,
                quantity, delivery_city, delivery_address, timeline, budget_range,
                description, attachment_path, source, ip_address, user_agent)
               VALUES (?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?,?)""",
            (
                ref, data["name"], data["email"], data.get("phone", ""),
                data.get("company", ""), data.get("block_type", ""),
                data.get("dimensions", ""), data.get("quantity"),
                data.get("delivery_city", ""), data.get("delivery_address", ""),
                data.get("timeline", ""), data.get("budget_range", ""),
                data.get("description", ""), data.get("attachment_path", ""),
                data.get("source", ""), data.get("ip_address", ""),
                data.get("user_agent", ""),
            ),
        )
        inquiry_id = cur.lastrowid
        _upsert_customer(
            cur, email=data["email"], name=data.get("name", ""),
            phone=data.get("phone", ""), company=data.get("company", ""),
            city=data.get("delivery_city", ""),
        )
        cur.execute(
            "INSERT INTO inquiry_events (inquiry_id, event_type, details) VALUES (?, ?, 'created', 'Inquiry submitted via website.')",
            (inquiry_id,),
        )
        return inquiry_id


def _upsert_customer(cur, *, email, name, phone, company, city) -> None:
    cur.execute("SELECT * FROM customers WHERE email = ?", (email,))
    row = cur.fetchone()
    if row:
        cur.execute(
            """UPDATE customers SET
                   name = COALESCE(NULLIF(?, ''), name),
                   phone = COALESCE(NULLIF(?, ''), phone),
                   company = COALESCE(NULLIF(?, ''), company),
                   city = COALESCE(NULLIF(?, ''), city),
                   last_inquiry_at = datetime('now'),
                   total_inquiries = total_inquiries + 1
               WHERE id = ?""",
            (name, phone, company, city, row["id"]),
        )
    else:
        cur.execute(
            """INSERT INTO customers
               (email, name, phone, company, city, first_inquiry_at, last_inquiry_at, total_inquiries)
               VALUES (?, ?, ?, ?, ?, datetime('now'), datetime('now'), 1)""",
            (email, name, phone, company, city),
        )


def list_inquiries(*, status=None, search=None, date_from=None, date_to=None, limit: int = 200) -> list:
    where, params = [], []
    if status and status in INQUIRY_STATUSES:
        where.append("status = ?"); params.append(status)
    if search:
        like = f"%{search.lower()}%"
        where.append("(lower(name) LIKE ? OR lower(email) LIKE ? OR lower(ref_code) LIKE ? OR lower(company) LIKE ? OR lower(delivery_city) LIKE ?)")
        params.extend([like] * 5)
    if date_from:
        where.append("date(created_at) >= date(?)"); params.append(date_from)
    if date_to:
        where.append("date(created_at) <= date(?)"); params.append(date_to)
    sql = "SELECT * FROM inquiries"
    if where:
        sql += " WHERE " + " AND ".join(where)
    sql += " ORDER BY created_at DESC LIMIT ?"
    params.append(limit)
    with db_cursor() as cur:
        cur.execute(sql, params)
        return [dict(r) for r in cur.fetchall()]


def get_inquiry(inquiry_id: int) -> Optional[dict]:
    with db_cursor() as cur:
        cur.execute("SELECT * FROM inquiries WHERE id = ?", (inquiry_id,))
        row = cur.fetchone()
        return dict(row) if row else None


def get_inquiry_notes(inquiry_id: int) -> list:
    with db_cursor() as cur:
        cur.execute(
            """SELECT n.*, u.name AS user_name FROM inquiry_notes n
               LEFT JOIN users u ON u.id = n.user_id
               WHERE n.inquiry_id = ? ORDER BY n.created_at DESC""",
            (inquiry_id,),
        )
        return [dict(r) for r in cur.fetchall()]


def get_inquiry_events(inquiry_id: int) -> list:
    with db_cursor() as cur:
        cur.execute(
            """SELECT e.*, u.name AS user_name FROM inquiry_events e
               LEFT JOIN users u ON u.id = e.user_id
               WHERE e.inquiry_id = ? ORDER BY e.created_at DESC""",
            (inquiry_id,),
        )
        return [dict(r) for r in cur.fetchall()]


def add_inquiry_note(inquiry_id: int, user_id: Optional[int], note: str) -> None:
    with db_cursor(commit=True) as cur:
        cur.execute("INSERT INTO inquiry_notes (inquiry_id, user_id, note) VALUES (?, ?, ?)", (inquiry_id, user_id, note))
        cur.execute("INSERT INTO inquiry_events (inquiry_id, user_id, event_type, details) VALUES (?, ?, 'note', 'Note added.')", (inquiry_id, user_id))


def update_inquiry_status(inquiry_id: int, user_id: Optional[int], new_status: str) -> None:
    if new_status not in INQUIRY_STATUSES:
        raise ValueError("Invalid status")
    with db_cursor(commit=True) as cur:
        cur.execute("SELECT status FROM inquiries WHERE id = ?", (inquiry_id,))
        row = cur.fetchone()
        if not row or row["status"] == new_status:
            return
        old = row["status"]
        cur.execute("UPDATE inquiries SET status = ?, updated_at = datetime('now') WHERE id = ?", (new_status, inquiry_id))
        cur.execute("INSERT INTO inquiry_events (inquiry_id, user_id, event_type, details) VALUES (?, ?, 'status_change', ?)", (inquiry_id, user_id, f"{old} -> {new_status}"))


def list_customers() -> list:
    with db_cursor() as cur:
        cur.execute("SELECT * FROM customers ORDER BY last_inquiry_at DESC")
        return [dict(r) for r in cur.fetchall()]


def get_customer(customer_id: int) -> Optional[dict]:
    with db_cursor() as cur:
        cur.execute("SELECT * FROM customers WHERE id = ?", (customer_id,))
        row = cur.fetchone()
        return dict(row) if row else None


def get_customer_inquiries(customer_id: int) -> list:
    with db_cursor() as cur:
        cur.execute("SELECT * FROM customers WHERE id = ?", (customer_id,))
        cust = cur.fetchone()
        if not cust:
            return []
        cur.execute("SELECT * FROM inquiries WHERE email = ? ORDER BY created_at DESC", (cust["email"],))
        return [dict(r) for r in cur.fetchall()]


def list_testimonials(published_only: bool = False) -> list:
    sql = "SELECT * FROM testimonials"
    if published_only:
        sql += " WHERE is_published = 1"
    sql += " ORDER BY sort_order ASC, created_at DESC"
    with db_cursor() as cur:
        cur.execute(sql)
        return [dict(r) for r in cur.fetchall()]


def list_faqs(published_only: bool = True) -> list:
    sql = "SELECT * FROM faqs"
    if published_only:
        sql += " WHERE is_published = 1"
    sql += " ORDER BY sort_order ASC, id ASC"
    with db_cursor() as cur:
        cur.execute(sql)
        return [dict(r) for r in cur.fetchall()]


def inquiry_counts_by_status() -> dict:
    with db_cursor() as cur:
        cur.execute("SELECT status, COUNT(*) AS c FROM inquiries GROUP BY status")
        return {r["status"]: r["c"] for r in cur.fetchall()}


def inquiry_counts_by_month(months: int = 12) -> list:
    with db_cursor() as cur:
        cur.execute(
            """SELECT strftime('%Y-%m', created_at) AS month, COUNT(*) AS c
               FROM inquiries WHERE date(created_at) >= date('now', ?)
               GROUP BY month ORDER BY month ASC""",
            (f"-{months} months",),
        )
        return [dict(r) for r in cur.fetchall()]


def top_products_requested(limit: int = 5) -> list:
    with db_cursor() as cur:
        cur.execute(
            """SELECT block_type, COUNT(*) AS c FROM inquiries
               WHERE block_type IS NOT NULL AND block_type != ''
               GROUP BY block_type ORDER BY c DESC LIMIT ?""",
            (limit,),
        )
        return [dict(r) for r in cur.fetchall()]


def total_inquiries() -> int:
    with db_cursor() as cur:
        cur.execute("SELECT COUNT(*) AS c FROM inquiries")
        return cur.fetchone()["c"]


def inquiries_this_month() -> int:
    with db_cursor() as cur:
        cur.execute("SELECT COUNT(*) AS c FROM inquiries WHERE strftime('%Y-%m', created_at) = strftime('%Y-%m', 'now')")
        return cur.fetchone()["c"]


def conversion_rate() -> float:
    counts = inquiry_counts_by_status()
    total = sum(counts.values())
    if total == 0:
        return 0.0
    return round((counts.get("completed", 0) / total) * 100, 1)


def list_categories() -> list:
    """Return the display order of product categories for the homepage."""
    return [
        "Quality Blocks",
        "Chippings",
        "Sand",
        "Bamboos",
        "Zinc",
        "Gravels",
        "Hardcore",
        "Cements",
        "Oil Products",
        "All Kinds of Quality Building Materials",
    ]


def get_products_by_category(category: str) -> list:
    """Return active products matching a category slug."""
    with db_cursor() as cur:
        cur.execute(
            "SELECT * FROM products WHERE category = ? AND is_active = 1 ORDER BY sort_order ASC, name ASC",
            (category,),
        )
        return [dict(r) for r in cur.fetchall()]
