"""Authentication helpers and decorators."""
from __future__ import annotations

from functools import wraps

from flask import flash, g, redirect, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

import models


def hash_password(password: str) -> str:
    return generate_password_hash(password)


def verify_password(password: str, password_hash: str) -> bool:
    return check_password_hash(password_hash, password)


def login_user(user: dict) -> None:
    session.clear()
    session["user_id"] = user["id"]
    session["user_role"] = user["role"]
    session["user_name"] = user["name"]
    models.touch_last_login(user["id"])


def logout_user() -> None:
    session.clear()


def current_user():
    if "user_id" not in session:
        return None
    cached = getattr(g, "_current_user", None)
    if cached is not None:
        return cached
    user = models.get_user_by_id(session["user_id"])
    g._current_user = user
    return user


def login_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        if not current_user():
            flash("Please log in to continue.", "warning")
            return redirect(url_for("admin_login", next=request.path))
        return view(*args, **kwargs)
    return wrapper


def admin_required(view):
    @wraps(view)
    def wrapper(*args, **kwargs):
        user = current_user()
        if not user:
            flash("Please log in to continue.", "warning")
            return redirect(url_for("admin_login", next=request.path))
        if user["role"] != "admin":
            flash("You do not have permission to view that page.", "danger")
            return redirect(url_for("admin_dashboard"))
        return view(*args, **kwargs)
    return wrapper
