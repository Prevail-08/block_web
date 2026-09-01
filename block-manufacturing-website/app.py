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

from dotenv import load_dotenv
from flask import (
    Flask, abort, flash, g, redirect, render_template, request,
    send_from_directory, url_for,
)
from PIL import Image

import auth
import models
from db import db_cursor, init_db

load_dotenv()

BASE_DIR = Path(__file__).parent
UPLOAD_DIR = BASE_DIR / "static" / "uploads"
UPLOAD_DIR.mkdir(parents=True, exist_ok=True)

ALLOWED_IMAGE_EXT = {"jpg", "jpeg", "png", "webp", "gif"}
MAX_IMAGE_DIM = 1600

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
        products=models.list_products(active_only=True)[:3],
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
    return render_template("public/products.html", products=models.list_products(active_only=True))


@app.route("/products/<slug>")
def product_detail(slug):
    product = models.get_product_by_slug(slug)
    if not product or not product["is_active"]:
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
