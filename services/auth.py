"""Authentication, Plant Workspace isolation, CSRF protection, and lightweight rate limiting.

- Local offline dev (`AUTH_REQUIRED=false`): single-user mode works with zero login friction,
  while still allowing users to sign up / sign in via `/login` or `/register` to test
  multi-user isolation locally.
- Cloud production (`APP_ENV=production` / `RENDER=true` / `AUTH_REQUIRED=true`):
  enforces authenticated sessions on all pages, APIs, reports, and `/uploads/*` media,
  strictly scoping every query and media object by `workspace_id`.
"""

from __future__ import annotations

import secrets
import time
from collections import defaultdict, deque
from functools import wraps
from typing import Any

from flask import g, jsonify, redirect, request, session, url_for
from werkzeug.security import check_password_hash, generate_password_hash

from config import Config
from database.db import get_db, insert_returning_id
from database.seed import seed_workspace_defaults

# Lightweight in-memory sliding-window rate limiter (per IP + bucket)
_RATE_BUCKETS: dict[str, deque[float]] = defaultdict(deque)


def check_rate_limit(bucket: str, max_requests: int = 20, window_sec: int = 300) -> bool:
    """Return True if request is within rate limit; False if throttled."""
    ip = (request.headers.get("X-Forwarded-For") or request.remote_addr or "local").split(",")[0].strip()
    key = f"{bucket}:{ip}"
    now = time.monotonic()
    q = _RATE_BUCKETS[key]
    while q and (now - q[0]) > window_sec:
        q.popleft()
    if len(q) >= max_requests:
        return False
    q.append(now)
    return True


def ensure_csrf_token() -> str:
    """Return or initialize the per-session CSRF token."""
    token = session.get("csrf_token")
    if not token:
        token = secrets.token_urlsafe(32)
        session["csrf_token"] = token
    return token


def verify_csrf_if_authenticated() -> tuple[bool, str]:
    """Enforce CSRF token on state-changing requests whenever a user session is active."""
    if request.method in ("GET", "HEAD", "OPTIONS"):
        return True, ""
    if not session.get("user_id"):
        return True, ""
    # Allow login/logout/register forms that carry their own form token
    expected = session.get("csrf_token") or ""
    provided = (
        request.headers.get("X-CSRF-Token")
        or request.form.get("csrf_token")
        or (request.get_json(silent=True) or {}).get("csrf_token")
        or ""
    )
    if not expected or not secrets.compare_digest(str(provided), str(expected)):
        return False, "Invalid or missing CSRF token. Please refresh and try again."
    return True, ""


def generate_invite_code() -> str:
    """Create a human-readable Plant Workspace invite code (e.g. FG-4K9M2X)."""
    alphabet = "ABCDEFGHJKLMNPQRSTUVWXYZ23456789"
    suffix = "".join(secrets.choice(alphabet) for _ in range(6))
    return f"FG-{suffix}"


def load_current_user() -> dict[str, Any] | None:
    """Populate `g.current_user` from the signed session cookie."""
    if hasattr(g, "current_user"):
        return g.current_user

    user_id = session.get("user_id")
    if not user_id:
        g.current_user = None
        return None

    db = get_db()
    row = db.execute(
        """
        SELECT u.id, u.email, u.full_name, u.role, u.workspace_id,
               w.name AS workspace_name, w.invite_code AS workspace_invite_code
        FROM users u
        LEFT JOIN workspaces w ON w.id = u.workspace_id
        WHERE u.id = ?
        """,
        (user_id,),
    ).fetchone()
    if not row:
        session.clear()
        g.current_user = None
        return None

    g.current_user = dict(row)
    return g.current_user


def current_workspace_id() -> int | None:
    """Return active workspace_id for the logged-in user, or None in local single-user mode."""
    user = load_current_user()
    if user and user.get("workspace_id") is not None:
        return int(user["workspace_id"])
    return None


def current_user_id() -> int | None:
    user = load_current_user()
    if user and user.get("id") is not None:
        return int(user["id"])
    return None


def register_user(
    email: str,
    password: str,
    full_name: str,
    workspace_name: str = "",
    invite_code: str = "",
) -> dict[str, Any]:
    """Create a new user account and either create or join an isolated Plant Workspace."""
    clean_email = (email or "").strip().lower()
    clean_name = (full_name or "").strip() or "Field Technician"
    clean_invite = (invite_code or "").strip().upper()
    clean_ws_name = (workspace_name or "").strip()

    if not clean_email or "@" not in clean_email:
        raise ValueError("Please enter a valid email address.")
    if len(password or "") < 8:
        raise ValueError("Password must be at least 8 characters long.")

    db = get_db()
    existing = db.execute("SELECT id FROM users WHERE LOWER(email) = ?", (clean_email,)).fetchone()
    if existing:
        raise ValueError("An account with this email already exists.")

    if clean_invite:
        ws_row = db.execute(
            "SELECT id, name, invite_code FROM workspaces WHERE UPPER(invite_code) = ?",
            (clean_invite,),
        ).fetchone()
        if not ws_row:
            raise ValueError("Workspace invite code not found.")
        workspace_id = int(ws_row["id"])
        role = "technician"
    else:
        ws_title = clean_ws_name or f"{clean_name}'s Plant Workspace"
        code = generate_invite_code()
        workspace_id = insert_returning_id(
            db,
            "INSERT INTO workspaces (name, invite_code) VALUES (?, ?)",
            (ws_title, code),
        )
        # Seed starter industrial playbooks & equipment into the brand-new workspace
        seed_workspace_defaults(db, workspace_id=workspace_id)
        role = "admin"

    pw_hash = generate_password_hash(password, method="scrypt")
    user_id = insert_returning_id(
        db,
        """
        INSERT INTO users (email, password_hash, full_name, role, workspace_id)
        VALUES (?, ?, ?, ?, ?)
        """,
        (clean_email, pw_hash, clean_name, role, workspace_id),
    )
    db.commit()

    row = db.execute(
        """
        SELECT u.id, u.email, u.full_name, u.role, u.workspace_id,
               w.name AS workspace_name, w.invite_code AS workspace_invite_code
        FROM users u
        LEFT JOIN workspaces w ON w.id = u.workspace_id
        WHERE u.id = ?
        """,
        (user_id,),
    ).fetchone()
    return dict(row)


def authenticate_user(email: str, password: str) -> dict[str, Any] | None:
    """Verify credentials and return user dict on success, or None."""
    clean_email = (email or "").strip().lower()
    if not clean_email or not password:
        return None

    db = get_db()
    row = db.execute(
        """
        SELECT u.id, u.email, u.password_hash, u.full_name, u.role, u.workspace_id,
               w.name AS workspace_name, w.invite_code AS workspace_invite_code
        FROM users u
        LEFT JOIN workspaces w ON w.id = u.workspace_id
        WHERE LOWER(u.email) = ?
        """,
        (clean_email,),
    ).fetchone()
    if not row:
        return None
    if not check_password_hash(row["password_hash"], password):
        return None

    user = dict(row)
    user.pop("password_hash", None)
    return user


def establish_session(user: dict[str, Any]) -> None:
    """Persist signed session cookie for field technicians (14-day lifetime)."""
    session.clear()
    session.permanent = True
    session["user_id"] = int(user["id"])
    session["workspace_id"] = int(user["workspace_id"]) if user.get("workspace_id") is not None else None
    session["csrf_token"] = secrets.token_urlsafe(32)
    g.current_user = user


def auth_required_guard():
    """App-level before_request guard enforcing auth when Config.AUTH_REQUIRED is True."""
    load_current_user()
    path = request.path or ""

    # Public static, PWA, health, and auth endpoints
    public_prefixes = ("/static/", "/login", "/register", "/logout")
    public_exact = {"/sw.js", "/favicon.ico", "/api/health", "/api/auth/me", "/api/languages"}

    if path in public_exact or path.startswith(public_prefixes):
        return None

    # Enforce CSRF on mutating requests whenever signed in
    csrf_ok, csrf_err = verify_csrf_if_authenticated()
    if not csrf_ok:
        return jsonify({"error": csrf_err, "status": "csrf_invalid"}), 403

    if not Config.AUTH_REQUIRED:
        return None

    if g.current_user is None:
        if path.startswith("/api/") or path.startswith("/uploads/"):
            return (
                jsonify(
                    {
                        "error": "Authentication required. Please sign in to access your plant workspace.",
                        "status": "auth_required",
                    }
                ),
                401,
            )
        return redirect(url_for("auth.login_page", next=request.full_path.rstrip("?")))

    return None


def workspace_filter_sql(alias: str = "") -> tuple[str, tuple[Any, ...]]:
    """Build SQL WHERE fragment scoping queries to the active workspace (or legacy NULL local mode)."""
    prefix = f"{alias}." if alias else ""
    ws_id = current_workspace_id()
    if ws_id is not None:
        return f"{prefix}workspace_id = ?", (ws_id,)
    return f"{prefix}workspace_id IS NULL", ()
