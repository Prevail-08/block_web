"""Block manufacturing website application."""
from __future__ import annotations

import csv
import io
import os
import re
import smtplib
from datetime import datetime
from email.message import EmailMessage
from pathlib import Path
from uuid import uuid4

try:
    from dotenv import load_dotenv
    load_dotenv()
except Exception:
    def load_dotenv(*_args, **_kwargs):
        return False

from flask import (
    Flask, abort, flash, g, redirect, render_template, request,
    send_from_directory, url_for,
)
from PIL import Image

import auth
import models
from db import db_cursor, init_db

BASE_DIR = Path(__file__).parent
UPLOAD_DIR = BASE_DIR / "static" / "uploads"
IMAGE_DIR = BASE_DIR / "image"
if not os.getenv("VERCEL"):
    UPLOAD_DIR.mkdir(parents=True, exist_ok=True)
    IMAGE_DIR.mkdir(parents=True, exist_ok=True)

ALLOWED_IMAGE_EXT = {"jpg", "jpeg", "png", "webp", "gif"}
MAX_IMAGE_DIM = 1600
NON_PRODUCT_CATEGORIES = {"all kinds of quality building materials"}

app = Flask(__name__)
app.config["SECRET_KEY"] = os.environ.get("SECRET_KEY", "dev-secret-change-me")
app.config["MAX_CONTENT_LENGTH"] = 10 * 1024 * 1024


@app.context_processor
def inject_globals():
    return {
        "site": models.get_settings(),
        "content": models.get_all_content(),
        "now": datetime.utcnow(),
    }


@app.before_request
def load_current_user():
    g.user = auth.current_user()


def _slugify(value: str) -> str:
    value = value.lower().strip()
    value = re.sub(r"[^a-z0-9]+", "-", value)
    return value.strip("-") or uuid4().hex[:8]


def _allowed_image(filename: str) -> bool:
    return "." in filename and filename.rsplit(".", 1)[1].lower() in ALLOWED_IMAGE_EXT


def _save_image(file_storage, subdir: str) -> str:
    if not file_storage or not file_storage.filename:
        return ""
    if not _allowed_image(file_storage.filename):
        raise ValueError("Unsupported image type.")
    if os.getenv("VERCEL"):
        raise ValueError("Image uploads are disabled in the online demo.")
    folder = UPLOAD_DIR / subdir
    folder.mkdir(parents=True, exist_ok=True)
    ext = file_storage.filename.rsplit(".", 1)[1].lower()
    dest = folder / f"{uuid4().hex}.{ext}"
    file_storage.save(dest)
    try:
        with Image.open(dest) as img:
            img.thumbnail((MAX_IMAGE_DIM, MAX_IMAGE_DIM))
            if ext in {"jpg", "jpeg"}:
                img = img.convert("RGB")
                img.save(dest, "JPEG", quality=82, optimize=True)
            else:
                img.save(dest, optimize=True)
    except Exception:
        pass
    return f"uploads/{subdir}/{dest.name}"


def _send_email(to: str, subject: str, body: str) -> bool:
    host = os.environ.get("SMTP_HOST")
    if not host:
        app.logger.info("[email:dev] to=%s subject=%s\n%s", to, subject, body)
        return True
    try:
        msg = EmailMessage()
        msg["Subject"] = subject
        msg["From"] = os.environ.get("SMTP_FROM", "no-reply@example.com")
        msg["To"] = to
        msg.set_content(body)
        with smtplib.SMTP(host, int(os.environ.get("SMTP_PORT", "587")), timeout=15) as s:
            s.starttls()
            user = os.environ.get("SMTP_USER")
            pwd = os.environ.get("SMTP_PASSWORD")
            if user and pwd:
                s.login(user, pwd)
            s.send_message(msg)
        return True
    except Exception as exc:
        app.logger.warning("Email send failed: %s", exc)
        return False


def _customer_email_body(ref_code: str, name: str) -> str:
    settings = models.get_settings()
    company = settings.get("company_name", "Block Co.")
    template = models.get_content(
        "confirmation_template",
        "Hi {name},\n\nThanks for reaching out to {company}. We have received your inquiry ({ref}) and will get back to you within one business day.\n\nBest regards,\nThe {company} team",
    )
    return template.format(name=name or "there", company=company, ref=ref_code)


# ---------- Public routes ----------

@app.route("/")
def home():
    return render_template(
        "public/home.html",
        products=models.list_products(active_only=True),
        categories=models.list_categories(),
        testimonials=models.list_testimonials(published_only=True)[:3],
    )


@app.route("/about")
def about():
    return render_template("public/about.html")


@app.route("/services")
def services():
    return render_template("public/services.html")


@app.route("/contact", methods=["GET", "POST"])
def contact():
    if request.method == "POST":
        name = (request.form.get("name") or "").strip()
        email = (request.form.get("email") or "").strip()
        message = (request.form.get("message") or "").strip()
        if not name or not email or not message:
            flash("Please fill in all fields.", "danger")
        else:
            data = {
                "name": name, "email": email,
                "phone": request.form.get("phone", ""),
                "company": request.form.get("company", ""),
                "description": message, "block_type": "general", "source": "contact",
                "ip_address": request.remote_addr or "",
                "user_agent": request.headers.get("User-Agent", ""),
            }
            inquiry_id = models.create_inquiry(data)
            ref = models.get_inquiry(inquiry_id)["ref_code"]
            _send_email(email, "We received your inquiry", _customer_email_body(ref, name))
            flash(f"Thanks! Your message has been sent. Reference: {ref}", "success")
            return redirect(url_for("thank_you", ref=ref))
    return render_template("public/contact.html")


@app.route("/products")
def products():
    products = [
        product for product in models.list_products(active_only=True)
        if product["category"].strip().lower() not in NON_PRODUCT_CATEGORIES
    ]
    return render_template("public/products.html", products=products)


@app.route("/products/<slug>")
def product_detail(slug):
    product = models.get_product_by_slug(slug)
    if (
        not product
        or not product["is_active"]
        or product["category"].strip().lower() in NON_PRODUCT_CATEGORIES
    ):
        abort(404)
    return render_template("public/product_detail.html", product=product)


@app.route("/portfolio")
def portfolio():
    return render_template("public/portfolio.html", projects=models.list_projects(published_only=True))


@app.route("/portfolio/<slug>")
def portfolio_detail(slug):
    project = models.get_project_by_slug(slug)
    if not project or not project["is_published"]:
        abort(404)
    images = models.get_project_images(project["id"])
    return render_template("public/portfolio_detail.html", project=project, images=images)


@app.route("/faq")
def faq():
    return render_template("public/faq.html", faqs=models.list_faqs(published_only=True))


@app.route("/quote", methods=["GET", "POST"])
def quote():
    if request.method == "POST":
        required = ["name", "email", "phone", "delivery_address"]
        missing = [f for f in required if not (request.form.get(f) or "").strip()]
        if missing:
            flash(f"Please complete required fields: {', '.join(missing)}.", "danger")
            return render_template("public/quote.html", form=request.form)
        try:
            quantity = int(request.form.get("quantity") or 0)
        except ValueError:
            quantity = 0
        attachment = ""
        if "attachment" in request.files:
            try:
                attachment = _save_image(request.files["attachment"], "inquiries")
            except ValueError:
                attachment = ""
        data = {
            "name": request.form["name"].strip(), "email": request.form["email"].strip(),
            "phone": request.form["phone"].strip(),
            "company": (request.form.get("company") or "").strip(),
            "block_type": (request.form.get("block_type") or "").strip(),
            "dimensions": (request.form.get("dimensions") or "").strip(),
            "quantity": quantity or None,
            "delivery_city": (request.form.get("delivery_city") or "").strip(),
            "delivery_address": request.form["delivery_address"].strip(),
            "timeline": (request.form.get("timeline") or "").strip(),
            "budget_range": (request.form.get("budget_range") or "").strip(),
            "description": (request.form.get("description") or "").strip(),
            "attachment_path": attachment, "source": "quote",
            "ip_address": request.remote_addr or "",
            "user_agent": request.headers.get("User-Agent", ""),
        }
        inquiry_id = models.create_inquiry(data)
        ref = models.get_inquiry(inquiry_id)["ref_code"]
        _send_email(data["email"], "We received your inquiry", _customer_email_body(ref, data["name"]))
        return redirect(url_for("thank_you", ref=ref))
    return render_template("public/quote.html", form={})


@app.route("/thank-you")
def thank_you():
    return render_template("public/thank_you.html", ref=request.args.get("ref", ""))


# ---------- Admin auth ----------

@app.route("/admin/login", methods=["GET", "POST"])
def admin_login():
    if request.method == "POST":
        email = (request.form.get("email") or "").strip().lower()
        password = request.form.get("password") or ""
        user = models.get_user_by_email(email)
        if user and user["is_active"] and auth.verify_password(password, user["password_hash"]):
            auth.login_user(user)
            flash("Welcome back!", "success")
            return redirect(request.args.get("next") or url_for("admin_dashboard"))
        flash("Invalid email or password.", "danger")
    return render_template("admin/login.html")


@app.route("/admin/logout")
def admin_logout():
    auth.logout_user()
    flash("You have been logged out.", "info")
    return redirect(url_for("admin_login"))


# ---------- Admin dashboard ----------

@app.route("/admin")
@auth.login_required
def admin_dashboard():
    return render_template(
        "admin/dashboard.html",
        total=models.total_inquiries(),
        this_month=models.inquiries_this_month(),
        by_status=models.inquiry_counts_by_status(),
        monthly=models.inquiry_counts_by_month(),
        conversion=models.conversion_rate(),
        recent=models.list_inquiries(limit=8),
    )


@app.route("/admin/inquiries")
@auth.login_required
def admin_inquiries():
    status = request.args.get("status") or None
    search = request.args.get("q") or None
    date_from = request.args.get("from") or None
    date_to = request.args.get("to") or None
    items = models.list_inquiries(
        status=status, search=search, date_from=date_from, date_to=date_to
    )
    return render_template(
        "admin/inquiries.html",
        items=items,
        statuses=models.INQUIRY_STATUSES,
        filters={"status": status or "", "q": search or "", "from": date_from or "", "to": date_to or ""},
    )


@app.route("/admin/inquiries/<int:inquiry_id>", methods=["GET", "POST"])
@auth.login_required
def admin_inquiry_detail(inquiry_id: int):
    inquiry = models.get_inquiry(inquiry_id)
    if not inquiry:
        abort(404)
    if request.method == "POST":
        action = request.form.get("action")
        if action == "note":
            note = (request.form.get("note") or "").strip()
            if note:
                models.add_inquiry_note(inquiry_id, g.user["id"] if g.user else None, note)
                flash("Note added.", "success")
        elif action == "status":
            new_status = request.form.get("status")
            models.update_inquiry_status(
                inquiry_id, g.user["id"] if g.user else None, new_status
            )
            flash("Status updated.", "success")
        return redirect(url_for("admin_inquiry_detail", inquiry_id=inquiry_id))
    return render_template(
        "admin/inquiry_detail.html",
        inquiry=inquiry,
        notes=models.get_inquiry_notes(inquiry_id),
        events=models.get_inquiry_events(inquiry_id),
        statuses=models.INQUIRY_STATUSES,
    )


@app.route("/admin/inquiries/export.csv")
@auth.login_required
def admin_inquiries_export():
    items = models.list_inquiries(limit=10000)
    buf = io.StringIO()
    writer = csv.writer(buf)
    writer.writerow(
        [
            "ref", "created_at", "name", "email", "phone", "company",
            "block_type", "dimensions", "quantity", "delivery_city",
            "delivery_address", "timeline", "budget_range", "status", "description",
        ]
    )
    for it in items:
        writer.writerow(
            [
                it["ref_code"], it["created_at"], it["name"], it["email"],
                it["phone"], it["company"], it["block_type"], it["dimensions"],
                it["quantity"], it["delivery_city"], it["delivery_address"],
                it["timeline"], it["budget_range"], it["status"], it["description"],
            ]
        )
    return app.response_class(
        buf.getvalue(),
        mimetype="text/csv",
        headers={"Content-Disposition": "attachment; filename=inquiries.csv"},
    )


@app.route("/admin/customers")
@auth.login_required
def admin_customers():
    return render_template("admin/customers.html", customers=models.list_customers())


@app.route("/admin/customers/<int:customer_id>")
@auth.login_required
def admin_customer_detail(customer_id: int):
    customer = models.get_customer(customer_id)
    if not customer:
        abort(404)
    return render_template(
        "admin/customers.html",
        customer=customer,
        inquiries=models.get_customer_inquiries(customer_id),
        customers=models.list_customers(),
    )


@app.route("/admin/products")
@auth.login_required
def admin_products():
    return render_template("admin/products.html", products=models.list_products())


@app.route("/admin/products/new", methods=["GET", "POST"])
@auth.login_required
def admin_product_new():
    if request.method == "POST":
        data = _build_product_payload(request.form, request.files)
        new_id = models.create_product(data)
        flash("Product created.", "success")
        return redirect(url_for("admin_product_edit", product_id=new_id))
    return render_template("admin/product_form.html", product=None)


@app.route("/admin/products/<int:product_id>/edit", methods=["GET", "POST"])
@auth.login_required
def admin_product_edit(product_id: int):
    product = models.get_product(product_id)
    if not product:
        abort(404)
    if request.method == "POST":
        if request.form.get("_delete") == "1":
            models.delete_product(product_id)
            flash("Product deleted.", "info")
            return redirect(url_for("admin_products"))
        data = _build_product_payload(request.form, request.files, existing=product)
        models.update_product(product_id, data)
        flash("Product updated.", "success")
        return redirect(url_for("admin_product_edit", product_id=product_id))
    return render_template("admin/product_form.html", product=product)


def _build_product_payload(form, files, existing=None) -> dict:
    name = (form.get("name") or "").strip()
    slug = (form.get("slug") or "").strip() or _slugify(name)
    try:
        price = float(form.get("price_amount") or 0) or None
    except ValueError:
        price = None
    try:
        sort_order = int(form.get("sort_order") or 0)
    except ValueError:
        sort_order = 0
    payload = {
        "name": name,
        "slug": slug,
        "category": (form.get("category") or "general").strip(),
        "size_label": (form.get("size_label") or "").strip(),
        "dimensions": (form.get("dimensions") or "").strip(),
        "short_description": (form.get("short_description") or "").strip(),
        "description": (form.get("description") or "").strip(),
        "price_amount": price,
        "price_unit": (form.get("price_unit") or "").strip(),
        "is_active": 1 if form.get("is_active") == "on" else 0,
        "sort_order": sort_order,
    }
    if files and files.get("image"):
        try:
            payload["image_path"] = _save_image(files["image"], "products")
        except ValueError as exc:
            flash(str(exc), "danger")
    return payload


@app.route("/admin/analytics")
@auth.login_required
def admin_analytics():
    return render_template(
        "admin/analytics.html",
        monthly=models.inquiry_counts_by_month(),
        by_status=models.inquiry_counts_by_status(),
        top_products=models.top_products_requested(),
        total=models.total_inquiries(),
        conversion=models.conversion_rate(),
    )


@app.route("/admin/content", methods=["GET", "POST"])
@auth.login_required
def admin_content():
    if request.method == "POST":
        for key, value in request.form.items():
            if key.startswith("_"):
                continue
            models.set_content(key, value, g.user["id"] if g.user else None)
        flash("Content updated.", "success")
        return redirect(url_for("admin_content"))
    return render_template("admin/content.html", content=models.get_all_content())


@app.route("/admin/users", methods=["GET", "POST"])
@auth.admin_required
def admin_users():
    if request.method == "POST":
        action = request.form.get("action")
        if action == "create":
            name = (request.form.get("name") or "").strip()
            email = (request.form.get("email") or "").strip().lower()
            password = request.form.get("password") or ""
            role = request.form.get("role") or "editor"
            if not name or not email or not password:
                flash("Name, email, and password are required.", "danger")
            elif models.get_user_by_email(email):
                flash("A user with that email already exists.", "danger")
            else:
                models.create_user(name, email, auth.hash_password(password), role=role)
                flash("User created.", "success")
        elif action == "toggle":
            user = models.get_user_by_id(int(request.form.get("user_id")))
            if user:
                models.update_user(user["id"], {"is_active": 0 if user["is_active"] else 1})
                flash("User updated.", "success")
        return redirect(url_for("admin_users"))
    return render_template("admin/users.html", users=models.list_users())


@app.route("/admin/settings", methods=["GET", "POST"])
@auth.admin_required
def admin_settings():
    if request.method == "POST":
        with db_cursor(commit=True) as cur:
            cur.execute(
                """UPDATE site_settings SET
                    company_name = ?, address = ?, phone = ?, email = ?, hours = ?,
                    social_facebook = ?, social_instagram = ?, social_linkedin = ?,
                    notification_emails = ?, inquiry_intro = ?,
                    confirmation_subject = ?, confirmation_template = ?,
                    updated_at = datetime('now')
                   WHERE id = 1""",
                (
                    request.form.get("company_name", ""),
                    request.form.get("address", ""),
                    request.form.get("phone", ""),
                    request.form.get("email", ""),
                    request.form.get("hours", ""),
                    request.form.get("social_facebook", ""),
                    request.form.get("social_instagram", ""),
                    request.form.get("social_linkedin", ""),
                    request.form.get("notification_emails", ""),
                    request.form.get("inquiry_intro", ""),
                    request.form.get("confirmation_subject", ""),
                    request.form.get("confirmation_template", ""),
                ),
            )
        flash("Settings saved.", "success")
        return redirect(url_for("admin_settings"))
    return render_template("admin/settings.html", settings=models.get_settings())


# ---------- Static helpers ----------

@app.route("/uploads/<path:filename>")
def uploads(filename):
    return send_from_directory(UPLOAD_DIR, filename)

@app.route("/images/<path:filename>")
def images(filename):
    return send_from_directory(IMAGE_DIR, filename)


# ---------- Errors ----------

@app.errorhandler(404)
def not_found(_e):
    if request.path.startswith("/admin"):
        return render_template("admin/login.html", not_found=True), 404
    return render_template("public/404.html"), 404


def create_app():
    init_db()
    return app


if __name__ == "__main__":
    create_app()
    app.run(host="0.0.0.0", port=int(os.environ.get("PORT", "5000")), debug=True)
