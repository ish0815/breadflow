# routes/auth.py -- Module A: login, logout, the FR-A3 RBAC decorator, and
# self-service password change (any logged-in role).

from functools import wraps

from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for

from database.db import get_db_connection
from models.user import (
    AccountDeactivatedError,
    InvalidCredentialsError,
    User,
    ValidationError,
)

auth_bp = Blueprint("auth", __name__)

# role tab display order, matches the mock-up
ROLE_TABS = ("owner", "client", "driver")
VALID_ROLES = set(ROLE_TABS)

# redirect target per role -- keyed off the DB's role, never submitted form data
DASHBOARD_ENDPOINT = {
    "owner": "owner_dashboard",
    "client": "client_dashboard",
    "driver": "driver.dashboard",   # blueprint endpoint (routes/driver.py)
}


# FR-A1: GET renders the form, POST validates via User.authenticate().
# Redirect uses account.role from the DB, never the submitted tab.
@auth_bp.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "GET":
        if session.get("user_id"):
            return redirect(url_for(DASHBOARD_ENDPOINT[session["role"]]))
        return render_template("login.html", roles=ROLE_TABS, active_tab="owner",
                                email="", error=None)

    submitted_tab = request.form.get("role", "")
    email = request.form.get("email", "")
    password = request.form.get("password", "")

    if submitted_tab not in VALID_ROLES:
        return render_template(
            "login.html", roles=ROLE_TABS, active_tab="owner", email=email,
            error="Please select a role.",
        ), 400

    try:
        account = User.authenticate(email, password)
    except (ValidationError, InvalidCredentialsError, AccountDeactivatedError) as exc:
        return render_template(
            "login.html", roles=ROLE_TABS, active_tab=submitted_tab, email=email,
            error=str(exc),
        ), 400

    # NF-06: fresh session every login, no fixation
    session.clear()
    session.update(account.get_session())
    session.permanent = True  # activates PERMANENT_SESSION_LIFETIME (app.py)

    return redirect(url_for(DASHBOARD_ENDPOINT[account.role]))


# Ends the session immediately, regardless of the 8-hour expiry.
@auth_bp.route("/logout", methods=["POST"])
def logout():
    session.clear()
    return redirect(url_for("auth.login"))


# FR-A3: no session -> redirect to login; wrong role -> 403.
def login_required(role):
    def decorator(view_func):
        @wraps(view_func)
        def wrapped(*args, **kwargs):
            if session.get("user_id") is None:
                return redirect(url_for("auth.login"))
            if session.get("role") != role:
                abort(403)
            return view_func(*args, **kwargs)
        return wrapped
    return decorator


# Any logged-in role -- for shared account self-service pages like change_password
# below, where the action is the same regardless of whether you're the owner,
# a client, or a driver.
def login_required_any_role(view_func):
    @wraps(view_func)
    def wrapped(*args, **kwargs):
        if session.get("user_id") is None:
            return redirect(url_for("auth.login"))
        return view_func(*args, **kwargs)
    return wrapped


# Loads the logged-in session's own account as the right Owner/Client/Driver
# subclass, reusing User._build_from_row()'s role dispatch (same as authenticate()).
def _load_current_account():
    connection = get_db_connection()
    try:
        row = connection.execute(
            "SELECT * FROM users WHERE user_id = ?", (session["user_id"],)
        ).fetchone()
        if row is None:
            return None
        return User._build_from_row(row, connection)
    finally:
        connection.close()


# Self-service password change, open to any role. Requires the current password,
# unlike the owner-triggered reset buttons on the Clients/Team pages.
@auth_bp.route("/account/password", methods=["GET", "POST"])
@login_required_any_role
def change_password():
    dashboard_endpoint = DASHBOARD_ENDPOINT[session["role"]]

    if request.method == "GET":
        return render_template("change_password.html", error=None, dashboard_endpoint=dashboard_endpoint)

    new_password = request.form.get("new_password", "")
    confirm_password = request.form.get("confirm_password", "")
    if new_password != confirm_password:
        return render_template(
            "change_password.html", error="New passwords do not match", dashboard_endpoint=dashboard_endpoint
        ), 400

    account = _load_current_account()
    try:
        account.change_password(request.form.get("current_password", ""), new_password)
    except (ValidationError, InvalidCredentialsError) as exc:
        return render_template(
            "change_password.html", error=str(exc), dashboard_endpoint=dashboard_endpoint
        ), 400

    flash("Password changed.", "success")
    return redirect(url_for(dashboard_endpoint))
