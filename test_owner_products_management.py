# test_owner_products_management.py -- Criterion 8 test evidence: the owner Products
# page (routes/owner.py product_list/add_product/edit_product/(de)activate_product,
# models/product.py Product) -- create, edit, and server-side validation, and that
# deactivating a product hides it from new client catalogue assignment without ever
# hard-deleting it (FR: Module B catalogue management).
# Permanent test script -- keep in the repo, do not delete.

from app import app
from database.db import get_db_connection

app.config["TESTING"] = True
client = app.test_client()

OWNER_ID = 1  # real owner account id from the committed DB (see users table)
NAME_MARKER = "ZZ Products Test"  # unique prefix, never collides with real product names


def seed_session(user_id, role):
    with client.session_transaction() as sess:
        sess.clear()
        sess["user_id"] = user_id
        sess["role"] = role


def _product_row(connection, product_name):
    return connection.execute(
        "SELECT * FROM products WHERE product_name = ?", (product_name,)
    ).fetchone()


try:
    seed_session(OWNER_ID, "owner")

    # a client (not owner/driver) must not reach the owner-only Products page
    connection = get_db_connection()
    try:
        client_user = connection.execute(
            "SELECT user_id FROM users WHERE role = 'client' LIMIT 1"
        ).fetchone()
    finally:
        connection.close()
    seed_session(client_user["user_id"], "client")
    response = client.get("/owner/products")
    assert response.status_code == 403, response.status_code
    print("PASS: client session gets 403 on /owner/products")

    seed_session(OWNER_ID, "owner")

    response = client.get("/owner/products")
    assert response.status_code == 200, response.status_code
    print("PASS: GET /owner/products renders (200)")

    # -- create -----------------------------------------------------------
    create_name = f"{NAME_MARKER} Baguette"
    response = client.post(
        "/owner/products/new",
        data={"product_name": create_name, "category": "Bread", "base_price": "4.50", "pack_size": "1"},
        follow_redirects=True,
    )
    assert response.status_code == 200, response.status_code
    assert b"added" in response.data
    print("PASS: creating a product succeeds and redirects with a success flash")

    connection = get_db_connection()
    try:
        row = _product_row(connection, create_name)
    finally:
        connection.close()
    assert row is not None, "product was not created"
    assert row["category"] == "Bread"
    assert row["base_price"] == 4.50
    assert row["pack_size"] == 1
    assert row["gst_applicable"] == 0
    assert row["is_active"] == 1
    print("PASS: created product is active by default, gst_applicable off by default")
    product_id = row["product_id"]

    # -- validation: name required ----------------------------------------
    response = client.post(
        "/owner/products/new",
        data={"product_name": "", "category": "Bread", "base_price": "1.00", "pack_size": "1"},
    )
    assert response.status_code == 400, response.status_code
    assert b"Product name is required" in response.data
    print("PASS: creating a product with no name is rejected")

    # -- validation: price must be a positive number -----------------------
    for bad_price in ("-1", "0", "not-a-number"):
        response = client.post(
            "/owner/products/new",
            data={"product_name": f"{NAME_MARKER} Bad Price", "category": "Bread",
                  "base_price": bad_price, "pack_size": "1"},
        )
        assert response.status_code == 400, (bad_price, response.status_code)
    print("PASS: creating a product with a non-positive or invalid price is rejected")

    connection = get_db_connection()
    try:
        rejected_row = _product_row(connection, f"{NAME_MARKER} Bad Price")
    finally:
        connection.close()
    assert rejected_row is None, "a rejected product must never be persisted"
    print("PASS: rejected product creation attempts are not persisted")

    # -- validation: duplicate name --------------------------------------
    response = client.post(
        "/owner/products/new",
        data={"product_name": create_name, "category": "Pastry", "base_price": "9.00", "pack_size": "1"},
    )
    assert response.status_code == 400, response.status_code
    assert b"already exists" in response.data
    print("PASS: creating a product with a name already in use is rejected")

    # -- edit ---------------------------------------------------------------
    response = client.get(f"/owner/products/{product_id}/edit")
    assert response.status_code == 200, response.status_code
    assert b"4.5" in response.data
    print("PASS: edit form pre-fills the product's current values")

    response = client.post(
        f"/owner/products/{product_id}/edit",
        data={"product_name": create_name, "category": "Pastry", "base_price": "6.00",
              "pack_size": "2", "gst_applicable": "on"},
        follow_redirects=True,
    )
    assert response.status_code == 200, response.status_code
    assert b"updated" in response.data
    print("PASS: editing a product succeeds and redirects with a success flash")

    connection = get_db_connection()
    try:
        row = connection.execute("SELECT * FROM products WHERE product_id = ?", (product_id,)).fetchone()
    finally:
        connection.close()
    assert row["category"] == "Pastry"
    assert row["base_price"] == 6.00
    assert row["pack_size"] == 2
    assert row["gst_applicable"] == 1
    print("PASS: edited product's category, price, pack size, and GST flag all updated")

    # -- deactivate: hidden from new catalogue assignment, never deleted -----
    response = client.get("/owner/clients/new")
    assert response.status_code == 200, response.status_code
    assert create_name.encode() in response.data
    print("PASS: an active product is offered when building a new client's catalogue")

    response = client.post(f"/owner/products/{product_id}/deactivate", follow_redirects=True)
    assert response.status_code == 200, response.status_code
    assert b"deactivated" in response.data
    print("PASS: deactivating a product succeeds and redirects with a success flash")

    connection = get_db_connection()
    try:
        row = connection.execute("SELECT is_active FROM products WHERE product_id = ?", (product_id,)).fetchone()
    finally:
        connection.close()
    assert row is not None, "deactivating must never hard-delete the product row"
    assert row["is_active"] == 0
    print("PASS: deactivated product row still exists in the database (never hard-deleted)")

    response = client.get("/owner/clients/new")
    assert create_name.encode() not in response.data
    print("PASS: a deactivated product is no longer offered for a new client's catalogue")

    response = client.get("/owner/products")
    assert create_name.encode() in response.data
    print("PASS: a deactivated product still appears on the Products page itself")

    # -- reactivate -----------------------------------------------------
    response = client.post(f"/owner/products/{product_id}/reactivate", follow_redirects=True)
    assert response.status_code == 200, response.status_code
    assert b"reactivated" in response.data
    print("PASS: reactivating a product succeeds and redirects with a success flash")

    connection = get_db_connection()
    try:
        row = connection.execute("SELECT is_active FROM products WHERE product_id = ?", (product_id,)).fetchone()
    finally:
        connection.close()
    assert row["is_active"] == 1
    print("PASS: reactivated product is active again")

    print("\nAll checks passed.")
finally:
    cleanup_connection = get_db_connection()
    try:
        cleanup_connection.execute(
            "DELETE FROM products WHERE product_name LIKE ?", (f"{NAME_MARKER}%",)
        )
        cleanup_connection.commit()
    finally:
        cleanup_connection.close()
    print(f"cleanup: removed test product(s) matching '{NAME_MARKER}*'")
