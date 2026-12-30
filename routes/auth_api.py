"""Authentication views (/login, /register, /logout) and /api/auth/me endpoint."""

from __future__ import annotations

from flask import Blueprint, jsonify, redirect, render_template, request, session, url_for

from config import Config
from services.auth import (
    authenticate_user,
    check_rate_limit,
    ensure_csrf_token,
    establish_session,
    load_current_user,
    register_user,
    verify_csrf_if_authenticated,
)

auth_bp = Blueprint("auth", __name__)


@auth_bp.get("/login")
def login_page():
    if load_current_user():
        return redirect(url_for("pages.dashboard"))
    return render_template(
        "auth.html",
        mode="login",
        next_url=request.args.get("next", "/"),
        csrf_token=ensure_csrf_token(),
        error="",
    )


@auth_bp.post("/login")
def login_submit():
    if not check_rate_limit("auth_login", max_requests=20, window_sec=300):
        return (
            render_template(
                "auth.html",
                mode="login",
                next_url=request.form.get("next", "/"),
                csrf_token=ensure_csrf_token(),
                error="Too many sign-in attempts. Please wait a few minutes.",
            ),
            429,
        )

    email = request.form.get("email", "")
    password = request.form.get("password", "")
    next_url = request.form.get("next") or "/"
    if not next_url.startswith("/") or next_url.startswith("//"):
        next_url = "/"

    user = authenticate_user(email, password)
    if not user:
        return (
            render_template(
                "auth.html",
                mode="login",
                next_url=next_url,
                csrf_token=ensure_csrf_token(),
                error="Invalid email or password.",
            ),
            401,
        )

    establish_session(user)
    return redirect(next_url)


@auth_bp.get("/register")
def register_page():
    if load_current_user():
        return redirect(url_for("pages.dashboard"))
    return render_template(
        "auth.html",
        mode="register",
        next_url="/",
        csrf_token=ensure_csrf_token(),
        error="",
    )


@auth_bp.post("/register")
def register_submit():
    if not check_rate_limit("auth_register", max_requests=15, window_sec=300):
        return (
            render_template(
                "auth.html",
                mode="register",
                next_url="/",
                csrf_token=ensure_csrf_token(),
                error="Too many registration attempts. Please wait a few minutes.",
            ),
            429,
        )

    try:
        user = register_user(
            email=request.form.get("email", ""),
            password=request.form.get("password", ""),
            full_name=request.form.get("full_name", ""),
            workspace_name=request.form.get("workspace_name", ""),
            invite_code=request.form.get("invite_code", ""),
        )
    except ValueError as exc:
        return (
            render_template(
                "auth.html",
                mode="register",
                next_url="/",
                csrf_token=ensure_csrf_token(),
                error=str(exc),
            ),
            400,
        )

    establish_session(user)
    return redirect(url_for("pages.dashboard"))


@auth_bp.post("/logout")
def logout_submit():
    csrf_ok, csrf_err = verify_csrf_if_authenticated()
    if not csrf_ok:
        return jsonify({"error": csrf_err, "status": "csrf_invalid"}), 403
    session.clear()
    if Config.AUTH_REQUIRED:
        return redirect(url_for("auth.login_page"))
    return redirect(url_for("pages.dashboard"))


@auth_bp.get("/api/auth/me")
def auth_me():
    user = load_current_user()
    return jsonify(
        {
            "authenticated": user is not None,
            "auth_required": Config.AUTH_REQUIRED,
            "csrf_token": ensure_csrf_token(),
            "user": user,
        }
    )
