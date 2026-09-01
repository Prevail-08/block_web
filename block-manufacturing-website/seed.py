"""Seed sample data for the block manufacturing site."""
from __future__ import annotations

import sys

import auth
import models
from db import db_cursor, init_db


def run():
    init_db()
    if not models.get_user_by_email("admin@example.com"):
        models.create_user(
            name="Site Admin",
            email="admin@example.com",
            password_hash=auth.hash_password("changeme"),
            role="admin",
        )
        print("Created admin user: admin@example.com / changeme")

    if not models.list_products():
        samples = [
            {"name": "Standard Hollow Block 6 inch", "category": "hollow", "size_label": "6 inch",
             "dimensions": "390 x 190 x 190 mm", "short_description": "Versatile hollow block for load-bearing walls.",
             "description": "Our most popular hollow block, precision-cast for consistent strength.",
             "price_amount": 1.85, "price_unit": "per piece", "is_active": 1, "sort_order": 1},
            {"name": "Solid Block 4 inch", "category": "solid", "size_label": "4 inch",
             "dimensions": "390 x 190 x 100 mm", "short_description": "Dense solid block for high-load applications.",
             "description": "Ideal for foundations, retaining walls, and structural columns.",
             "price_amount": 1.45, "price_unit": "per piece", "is_active": 1, "sort_order": 2},
            {"name": "Interlocking Paver", "category": "paving", "size_label": "60 mm",
             "dimensions": "200 x 100 x 60 mm", "short_description": "Durable paver for driveways and walkways.",
             "description": "High-strength concrete paver with interlocking profile.",
             "price_amount": 0.95, "price_unit": "per piece", "is_active": 1, "sort_order": 3},
        ]
        for s in samples:
            s["slug"] = s["name"].lower().replace(" ", "-")
            models.create_product(s)
        print(f"Seeded {len(samples)} products.")

    if not models.list_faqs():
        faqs = [
            ("What is the minimum order quantity?", "We accept orders as small as 100 pieces, with discounted pricing for orders over 5,000 pieces."),
            ("Do you offer delivery?", "Yes. We deliver across the region with flatbed trucks and can schedule recurring deliveries for large projects."),
            ("Can you produce custom block sizes?", "Absolutely. Our team can tool custom molds for specialty sizes or compressive-strength targets."),
            ("What is the lead time for a typical order?", "Standard blocks ship within 2-3 business days. Custom runs typically take 1-2 weeks."),
        ]
        with db_cursor(commit=True) as cur:
            for i, (q, a) in enumerate(faqs):
                cur.execute("INSERT INTO faqs (question, answer, sort_order) VALUES (?, ?, ?)", (q, a, i))
        print(f"Seeded {len(faqs)} FAQs.")

    if not models.list_testimonials(published_only=False):
        with db_cursor(commit=True) as cur:
            cur.execute("INSERT INTO testimonials (customer_name, company, rating, body, is_published, sort_order) VALUES (?,?,?,?,?,?)",
                        ("Maria Chen", "Chen Builders", 5, "Consistent quality and on-time delivery. Our go-to supplier for over five years.", 1, 1))
            cur.execute("INSERT INTO testimonials (customer_name, company, rating, body, is_published, sort_order) VALUES (?,?,?,?,?,?)",
                        ("David Okafor", "Northgate Construction", 5, "Their team helped us spec the right blocks for a challenging retaining wall. Excellent support.", 1, 2))
        print("Seeded testimonials.")

    print("Seed complete.")


if __name__ == "__main__":
    sys.exit(run())
