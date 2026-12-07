# routes/owner.py -- Module A: owner client management (FR-A2, FR-B2), plus the
# Products master catalogue and Team (owner/driver account) management pages.

import os

from flask import Blueprint, abort, flash, redirect, render_template, request, session, url_for

from database.db import get_db_connection
from email_utils import send_email
from models.client import Client, ClientValidationError, ZONES
from models.driver import Driver
from models.order import WEEKDAYS
from models.owner import Owner
from models.product import CATEGORIES, Product, ProductValidationError
from models.user import StaffAccountValidationError, User
from routes.auth import login_required

owner_bp = Blueprint("owner", __name__)

# Builds the login link shown in the welcome email and the Team "account
# created" flash -- defaults to local dev; set to the real URL in production.
APP_BASE_URL = os.environ.get("APP_BASE_URL", "http://localhost:5000")


# FR-A2: emails a newly created client their login credentials.
def _notify_client_welcome(client, temp_password):
    send_email(
        subject="Welcome to BreadFlow",
        recipients=[client.email],
        body=f"Hi {client.business_name}, your BreadFlow account has been created.\n\n"
             f"Log in at {APP_BASE_URL}/login\n"
             f"Login email: {client.email}\nTemporary password: {temp_password}\n\n"
             f"Please log in and keep these details safe.",
    )


# A new client's catalogue should only ever be built from products the owner still
# sells -- a discontinued product has no business being offered to a brand new client.
def _active_products():
    connection = get_db_connection()
    try:
        return connection.execute(
            "SELECT product_id, product_name, category, base_price, pack_size "
            "FROM products WHERE is_active = 1 ORDER BY category, product_name"
        ).fetchall()
    finally:
        connection.close()


# Same as _active_products(), but also includes any product already in this client's
# catalogue even if since discontinued -- otherwise re-saving their catalogue after a
# product is deactivated would silently drop it (the form never shows it, so it's never
# resubmitted, and update_product_catalogue() replaces the whole set from what's submitted).
def _products_for_catalogue_edit(client):
    connection = get_db_connection()
    try:
        return connection.execute(
            """
            SELECT product_id, product_name, category, base_price, pack_size
            FROM products
            WHERE is_active = 1
               OR product_id IN (SELECT product_id FROM client_products WHERE client_id = ?)
            ORDER BY category, product_name
            """,
            (client.client_id,),
        ).fetchall()
    finally:
        connection.close()


# Reads the checked product_<id> checkboxes plus their paired price_<id>/pack_<id>
# inputs into the list of dicts Client.create() expects. Unchecked rows are skipped.
def _parse_product_selections(form, products):
    selections = []
    for product in products:
        product_id = product["product_id"]
        if not form.get(f"product_{product_id}"):
            continue
        try:
            agreed_price = float(form.get(f"price_{product_id}", ""))
            pack_size = int(form.get(f"pack_{product_id}", ""))
        except ValueError:
            raise ClientValidationError("Enter a valid price and pack size for every selected product")
        selections.append({"product_id": product_id, "agreed_price": agreed_price, "pack_size": pack_size})
    return selections


# Module 12: edit form only exposes Agreed Price per row (not pack size) -- pack_size
# carries over from the client's current catalogue entry, or the product's base pack size.
def _parse_catalogue_edit(form, products, current_pack_sizes):
    selections = []
    for product in products:
        product_id = product["product_id"]
        if not form.get(f"product_{product_id}"):
            continue
        try:
            agreed_price = float(form.get(f"price_{product_id}", ""))
        except ValueError:
            raise ClientValidationError(f"{product['product_name']}: agreed price required")
        if agreed_price <= 0:
            raise ClientValidationError(f"{product['product_name']}: agreed price required")
        pack_size = current_pack_sizes.get(product_id, product["pack_size"])
        selections.append({"product_id": product_id, "agreed_price": agreed_price, "pack_size": pack_size})
    return selections


# Module A: owner sees every client, business name / zone / active status.
@owner_bp.route("/owner/clients")
@login_required("owner")
def client_list():
    return render_template("owner_clients.html", clients=Client.list_all())


# Module A: add a new client + their initial product catalogue in one step.
@owner_bp.route("/owner/clients/new", methods=["GET", "POST"])
@login_required("owner")
def add_client():
    products = _active_products()

    if request.method == "GET":
        return render_template(
            "owner_client_form.html", zones=ZONES, weekdays=WEEKDAYS,
            products=products, form_data={}, error=None,
        )

    temp_password = request.form.get("temp_password", "")
    try:
        product_selections = _parse_product_selections(request.form, products)
        client = Client.create(
            business_name=request.form.get("business_name", ""),
            abn=request.form.get("abn", ""),
            email=request.form.get("email", ""),
            temp_password=temp_password,
            delivery_zone=request.form.get("delivery_zone", ""),
            delivery_day1=request.form.get("delivery_day1", ""),
            delivery_day2=request.form.get("delivery_day2", ""),
            delivery_charge=request.form.get("delivery_charge", ""),
            internal_notes=request.form.get("internal_notes", ""),
            product_selections=product_selections,
        )
    except ClientValidationError as exc:
        return render_template(
            "owner_client_form.html", zones=ZONES, weekdays=WEEKDAYS,
            products=products, form_data=request.form, error=str(exc),
        ), 400

    try:
        _notify_client_welcome(client, temp_password)
    except Exception as exc:
        flash(f"{client.business_name} added, but the welcome email could not be sent -- "
              f"share the login details with them manually: {exc}", "error")
        return redirect(url_for("owner.client_list"))

    flash(f"{client.business_name} added.", "success")
    return redirect(url_for("owner.client_list"))


# Module 12: revisit an existing client's product catalogue -- toggle products on/off
# and edit their agreed price. Per-client only; never touches products.base_price.
@owner_bp.route("/owner/clients/<int:client_id>/products", methods=["GET", "POST"])
@login_required("owner")
def edit_client_products(client_id):
    client = Client.load_by_client_id(client_id)
    products = _products_for_catalogue_edit(client)

    if request.method == "GET":
        # same form_data shape owner_client_form.html expects, built from this client's
        # current catalogue instead of a resubmitted form
        current_prices = {row["product_id"]: row["agreed_price"] for row in client.get_approved_products()}
        form_data = {}
        for product in products:
            if product["product_id"] in current_prices:
                form_data[f"product_{product['product_id']}"] = "on"
                form_data[f"price_{product['product_id']}"] = current_prices[product["product_id"]]
        return render_template(
            "owner_client_products.html", client=client, products=products,
            form_data=form_data, error=None,
        )

    current_pack_sizes = {row["product_id"]: row["pack_size"] for row in client.get_approved_products()}
    try:
        selections = _parse_catalogue_edit(request.form, products, current_pack_sizes)
        client.update_product_catalogue(selections)
    except ClientValidationError as exc:
        return render_template(
            "owner_client_products.html", client=client, products=products,
            form_data=request.form, error=str(exc),
        ), 400

    flash("Catalogue updated successfully.", "success")
    return redirect(url_for("owner.client_list"))


# Module A: blocks login without deleting the account (User.authenticate() already
# checks is_active -- this just flips it).
@owner_bp.route("/owner/clients/<int:client_id>/deactivate", methods=["POST"])
@login_required("owner")
def deactivate_client(client_id):
    client = Client.load_by_client_id(client_id)
    client.deactivate()
    flash(f"{client.business_name} deactivated.", "success")
    return redirect(url_for("owner.client_list"))


@owner_bp.route("/owner/clients/<int:client_id>/reactivate", methods=["POST"])
@login_required("owner")
def reactivate_client(client_id):
    client = Client.load_by_client_id(client_id)
    client.reactivate()
    flash(f"{client.business_name} reactivated.", "success")
    return redirect(url_for("owner.client_list"))


# For when a client forgets their password -- generates a fresh one and shows it
# once (User.reset_password(), inherited). The client never sees their old one.
@owner_bp.route("/owner/clients/<int:client_id>/reset-password", methods=["POST"])
@login_required("owner")
def reset_client_password(client_id):
    client = Client.load_by_client_id(client_id)
    new_password = client.reset_password()
    flash(f"Password reset for {client.business_name}. Temporary password: {new_password}", "success")
    return redirect(url_for("owner.client_list"))


# ---- Products: master catalogue management -----------------------------

# Owner sees every product, including discontinued ones (status pill shows which).
@owner_bp.route("/owner/products")
@login_required("owner")
def product_list():
    return render_template("owner_products.html", products=Product.list_all())


@owner_bp.route("/owner/products/new", methods=["GET", "POST"])
@login_required("owner")
def add_product():
    if request.method == "GET":
        return render_template(
            "owner_product_form.html", categories=CATEGORIES, form_data={}, error=None,
            form_action=url_for("owner.add_product"), heading="Add Product",
        )

    try:
        Product.create(
            product_name=request.form.get("product_name", ""),
            category=request.form.get("category", ""),
            base_price=request.form.get("base_price", ""),
            pack_size=request.form.get("pack_size", ""),
            gst_applicable=bool(request.form.get("gst_applicable")),
        )
    except ProductValidationError as exc:
        return render_template(
            "owner_product_form.html", categories=CATEGORIES, form_data=request.form, error=str(exc),
            form_action=url_for("owner.add_product"), heading="Add Product",
        ), 400

    flash("Product added.", "success")
    return redirect(url_for("owner.product_list"))


@owner_bp.route("/owner/products/<int:product_id>/edit", methods=["GET", "POST"])
@login_required("owner")
def edit_product(product_id):
    product = Product.load_by_id(product_id)
    if product is None:
        abort(404)

    if request.method == "GET":
        form_data = {
            "product_name": product.product_name, "category": product.category,
            "base_price": product.base_price, "pack_size": product.pack_size,
            "gst_applicable": "on" if product.gst_applicable else "",
        }
        return render_template(
            "owner_product_form.html", categories=CATEGORIES, form_data=form_data, error=None,
            form_action=url_for("owner.edit_product", product_id=product_id), heading="Edit Product",
        )

    try:
        product.update(
            product_name=request.form.get("product_name", ""),
            category=request.form.get("category", ""),
            base_price=request.form.get("base_price", ""),
            pack_size=request.form.get("pack_size", ""),
            gst_applicable=bool(request.form.get("gst_applicable")),
        )
    except ProductValidationError as exc:
        return render_template(
            "owner_product_form.html", categories=CATEGORIES, form_data=request.form, error=str(exc),
            form_action=url_for("owner.edit_product", product_id=product_id), heading="Edit Product",
        ), 400

    flash(f"{product.product_name} updated.", "success")
    return redirect(url_for("owner.product_list"))


# Never a hard delete -- order_lines/invoice_lines reference product_id, and this
# just hides the product from new orders/catalogue assignment (Product.deactivate()).
@owner_bp.route("/owner/products/<int:product_id>/deactivate", methods=["POST"])
@login_required("owner")
def deactivate_product(product_id):
    product = Product.load_by_id(product_id)
    if product is None:
        abort(404)
    product.deactivate()
    flash(f"{product.product_name} deactivated.", "success")
    return redirect(url_for("owner.product_list"))


@owner_bp.route("/owner/products/<int:product_id>/reactivate", methods=["POST"])
@login_required("owner")
def reactivate_product(product_id):
    product = Product.load_by_id(product_id)
    if product is None:
        abort(404)
    product.reactivate()
    flash(f"{product.product_name} reactivated.", "success")
    return redirect(url_for("owner.product_list"))


# ---- Team: owner and driver account management -------------------------
# Clients are managed above; this covers the other two roles, which otherwise have
# no self-service way to be created once scripts/init_production_db.py has already
# run once (it refuses to run again against an existing database).

# Plain inline query, same convention as _active_products() -- there's no dedicated
# "staff account" model, just owner/driver rows on the shared users table.
def _list_team_accounts():
    connection = get_db_connection()
    try:
        return connection.execute(
            "SELECT user_id, email, role, is_active FROM users "
            "WHERE role IN ('owner', 'driver') ORDER BY role, email"
        ).fetchall()
    finally:
        connection.close()


# Builds the right subclass so .deactivate()/.reactivate() (inherited from User) work,
# without pulling in User._build_from_row()'s client-specific joined-query branch.
def _load_team_account(user_id):
    connection = get_db_connection()
    try:
        row = connection.execute(
            "SELECT * FROM users WHERE user_id = ? AND role IN ('owner', 'driver')", (user_id,)
        ).fetchone()
    finally:
        connection.close()
    if row is None:
        return None
    if row["role"] == "owner":
        return Owner(row["user_id"], row["email"], row["password_hash"], row["is_active"], row["login_at"])
    return Driver(row["user_id"], row["email"], row["password_hash"], row["is_active"], row["login_at"])


@owner_bp.route("/owner/team")
@login_required("owner")
def team_list():
    return render_template("owner_team.html", accounts=_list_team_accounts())


@owner_bp.route("/owner/team/new", methods=["GET", "POST"])
@login_required("owner")
def add_team_account():
    if request.method == "GET":
        return render_template("owner_team_form.html", form_data={}, error=None)

    email = request.form.get("email", "")
    temp_password = request.form.get("temp_password", "")
    try:
        User.create_staff(email=email, password=temp_password, role=request.form.get("role", ""))
    except StaffAccountValidationError as exc:
        return render_template(
            "owner_team_form.html", form_data=request.form, error=str(exc)
        ), 400

    flash(
        f"Account created for {email}. Temporary password: {temp_password}. "
        f"Log in at {APP_BASE_URL}/login",
        "success",
    )
    return redirect(url_for("owner.team_list"))


@owner_bp.route("/owner/team/<int:user_id>/deactivate", methods=["POST"])
@login_required("owner")
def deactivate_team_account(user_id):
    account = _load_team_account(user_id)
    if account is None:
        abort(404)
    if account.user_id == session["user_id"]:
        flash("You cannot deactivate your own account.", "error")
        return redirect(url_for("owner.team_list"))
    if account.role == "owner" and len(Owner.list_active_emails()) <= 1:
        flash("Cannot deactivate the only active owner account.", "error")
        return redirect(url_for("owner.team_list"))
    account.deactivate()
    flash(f"{account.email} deactivated.", "success")
    return redirect(url_for("owner.team_list"))


@owner_bp.route("/owner/team/<int:user_id>/reactivate", methods=["POST"])
@login_required("owner")
def reactivate_team_account(user_id):
    account = _load_team_account(user_id)
    if account is None:
        abort(404)
    account.reactivate()
    flash(f"{account.email} reactivated.", "success")
    return redirect(url_for("owner.team_list"))


# For when an owner or driver forgets their password -- same reset-and-show-once
# flow as reset_client_password() above.
@owner_bp.route("/owner/team/<int:user_id>/reset-password", methods=["POST"])
@login_required("owner")
def reset_team_account_password(user_id):
    account = _load_team_account(user_id)
    if account is None:
        abort(404)
    new_password = account.reset_password()
    flash(f"Password reset for {account.email}. Temporary password: {new_password}", "success")
    return redirect(url_for("owner.team_list"))
