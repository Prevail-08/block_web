"""Seed sample data for the block manufacturing site."""
from __future__ import annotations

import sys
from getpass import getpass
from dotenv import load_dotenv
load_dotenv()

import auth
import models
from db import db_cursor, init_db


def run():
    init_db()
    if not models.get_user_by_email("admin@example.com"):
        models.create_user(
            name="Site Admin",
            email="admin@example.com",
            password_hash=auth.hash_password(getpass("Enter admin password: ")),
            role="admin",
        )
        print("Admin account created successfully")

    samples = [
        {"name": "Quality Block Standard 6 inch", "category": "quality blocks", "size_label": "6 inch",
         "dimensions": "390 x 190 x 190 mm", "short_description": "Reliable block for walls, foundations, and masonry work.",
         "description": "High-strength concrete block built for lasting structural performance.",
         "price_amount": 1.85, "price_unit": "per piece", "is_active": 1, "sort_order": 1},
        {"name": "Quality Block Solid 4 inch", "category": "quality blocks", "size_label": "4 inch",
         "dimensions": "390 x 190 x 100 mm", "short_description": "Dense block for columns, foundations, and load-bearing walls.",
         "description": "Strong solid block designed for structural stability and durability.",
         "price_amount": 1.45, "price_unit": "per piece", "is_active": 1, "sort_order": 2},
        {"name": "Crushed Chippings", "category": "chippings", "size_label": "3/4 inch",
         "dimensions": "20 mm", "short_description": "Sharp aggregate for drainage, concrete, and sub-base works.",
         "description": "Uniform, durable stone chippings for concrete mixes and bed compaction.",
         "price_amount": 24.00, "price_unit": "per ton", "is_active": 1, "sort_order": 3},
        {"name": "Sharp Sand", "category": "sand", "size_label": "Clean sand",
         "dimensions": "Natural sand", "short_description": "Smooth, clean sand for plaster, screed, and masonry jobs.",
         "description": "Well-graded construction sand suited for rendering and concrete preparation.",
         "price_amount": 22.00, "price_unit": "per ton", "is_active": 1, "sort_order": 4},
        {"name": "Bamboo Poles", "category": "bamboos", "size_label": "Standard",
         "dimensions": "Various lengths", "short_description": "Scaffold and support poles for temporary construction setups.",
         "description": "Strong bamboo poles suitable for formwork support and lightweight structural use.",
         "price_amount": 4.50, "price_unit": "per piece", "is_active": 1, "sort_order": 5},
        {"name": "Galvanized Zinc Sheets", "category": "zinc", "size_label": "Roofing",
         "dimensions": "Various gauges", "short_description": "Weather-resistant sheets for roofing and protective cladding.",
         "description": "Corrosion-resistant zinc sheets for reliable roof coverings and finish protection.",
         "price_amount": 18.00, "price_unit": "per sheet", "is_active": 1, "sort_order": 6},
        {"name": "Concrete Gravels", "category": "gravels", "size_label": "20 mm",
         "dimensions": "20 mm aggregate", "short_description": "Strong aggregate for concrete mixes and drainage systems.",
         "description": "Clean, angular gravels for reinforced concrete, slab work, and drainage layers.",
         "price_amount": 26.00, "price_unit": "per ton", "is_active": 1, "sort_order": 7},
        {"name": "Hardcore Fill", "category": "hardcore", "size_label": "Bulk",
         "dimensions": "Mixed stone fill", "short_description": "Stable hardcore base material for foundations and sub-base layers.",
         "description": "Cost-effective fill material for compaction beneath slabs, roads, and foundations.",
         "price_amount": 20.00, "price_unit": "per ton", "is_active": 1, "sort_order": 8},
        {"name": "Ordinary Portland Cement", "category": "cements", "size_label": "50 kg",
         "dimensions": "50 kg bag", "short_description": "High-bond cement for masonry, concrete, and plastering work.",
         "description": "Reliable cement for construction, finishing, and general structural applications.",
         "price_amount": 12.00, "price_unit": "per bag", "is_active": 1, "sort_order": 9},
        {"name": "Diesel Fuel", "category": "oil products", "size_label": "Bulk supply",
         "dimensions": "Available in bulk", "short_description": "Fuel supply for site operations, generators, and equipment.",
         "description": "Dependable oil products for site machinery, power generation, and heavy equipment.",
         "price_amount": 1.10, "price_unit": "per litre", "is_active": 1, "sort_order": 10},
        {"name": "All Kinds of Quality Building Materials", "category": "all kinds of quality building materials", "size_label": "Project supply",
         "dimensions": "Complete range", "short_description": "Complete project supply for masonry, civil works, roofing, and site finishing.",
         "description": "A full package of quality building materials and site essentials for residential and commercial projects.",
         "price_amount": None, "price_unit": "", "is_active": 1, "sort_order": 11},
    ]
    for s in samples:
        s["slug"] = s["name"].lower().replace(" ", "-")
        existing = models.get_product_by_slug(s["slug"])
        if existing:
            models.update_product(existing["id"], s)
        else:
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
