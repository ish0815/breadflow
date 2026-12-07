# test_password_management.py -- Criterion 8 test evidence: self-service password
# change for any role (routes/auth.py change_password, models/user.py
# User.change_password()) and owner-triggered password reset for a client or a
# team account (routes/owner.py reset_client_password/reset_team_account_password,
# models/user.py User.reset_password()). Covers both halves of "what if someone
# forgets their password" -- changing it yourself, and the owner resetting it for you.
# Permanent test script -- keep in the repo, do not delete.

import bcrypt

from app import app
from database.db import get_db_connection

app.config["TESTING"] = True
client = app.test_client()

OWNER_ID = 1  # real owner account id from the committed DB (see users table)
EMAIL_MARKER = "pwtest"  # unique prefix, never collides with real accounts


def seed_session(user_id, role):
    with client.session_transaction() as sess:
        sess.clear()
        sess["user_id"] = user_id
        sess["role"] = role


user_ids = []

try:
    # a throwaway driver with a known current password, to exercise change_password
    connection = get_db_connection()
    try:
        known_hash = bcrypt.hashpw(b"OldPass123", bcrypt.gensalt()).decode("utf-8")
        cursor = connection.execute(
            "INSERT INTO users (email, password_hash, role) VALUES (?, ?, 'driver')",
            (f"{EMAIL_MARKER}-driver@breadflow.local", known_hash),
        )
        driver_user_id = cursor.lastrowid
        connection.commit()
    finally:
        connection.close()
    user_ids.append(driver_user_id)

    # -- change_password: available to every role -------------------------
    seed_session(OWNER_ID, "owner")
    response = client.get("/account/password")
    assert response.status_code == 200, response.status_code
    print("PASS: owner can reach the change password page")

    seed_session(driver_user_id, "driver")
    response = client.get("/account/password")
    assert response.status_code == 200, response.status_code
    print("PASS: driver can reach the change password page")

    with client.session_transaction() as sess:
        sess.clear()
    response = client.get("/account/password", follow_redirects=False)
    assert response.status_code == 302, response.status_code
    assert "/login" in response.headers["Location"]
    print("PASS: no session redirects to login instead of the change password page")

    seed_session(driver_user_id, "driver")

    response = client.post("/account/password", data={
        "current_password": "WrongPassword", "new_password": "NewPass123", "confirm_password": "NewPass123",
    })
    assert response.status_code == 400, response.status_code
    assert b"incorrect" in response.data
    print("PASS: changing password with the wrong current password is rejected")

    response = client.post("/account/password", data={
        "current_password": "OldPass123", "new_password": "NewPass123", "confirm_password": "Different123",
    })
    assert response.status_code == 400, response.status_code
    assert b"do not match" in response.data
    print("PASS: a new password that doesn't match its confirmation is rejected")

    response = client.post("/account/password", data={
        "current_password": "OldPass123", "new_password": "short", "confirm_password": "short",
    })
    assert response.status_code == 400, response.status_code
    print("PASS: a new password shorter than the minimum length is rejected")

    connection = get_db_connection()
    try:
        unchanged_hash = connection.execute(
            "SELECT password_hash FROM users WHERE user_id = ?", (driver_user_id,)
        ).fetchone()["password_hash"]
    finally:
        connection.close()
    assert unchanged_hash == known_hash, "a rejected change must never touch the stored password"
    print("PASS: none of the rejected attempts changed the stored password")

    response = client.post("/account/password", data={
        "current_password": "OldPass123", "new_password": "NewPass123", "confirm_password": "NewPass123",
    }, follow_redirects=True)
    assert response.status_code == 200, response.status_code
    assert b"Password changed" in response.data
    print("PASS: changing password with the correct current password succeeds")

    connection = get_db_connection()
    try:
        new_hash = connection.execute(
            "SELECT password_hash FROM users WHERE user_id = ?", (driver_user_id,)
        ).fetchone()["password_hash"]
    finally:
        connection.close()
    assert bcrypt.checkpw(b"NewPass123", new_hash.encode("utf-8"))
    assert not bcrypt.checkpw(b"OldPass123", new_hash.encode("utf-8"))
    print("PASS: the new password verifies and the old one no longer does")

    # -- owner-triggered reset: client -------------------------------------
    connection = get_db_connection()
    try:
        cursor = connection.execute(
            "INSERT INTO users (email, password_hash, role) VALUES (?, 'x', 'client')",
            (f"{EMAIL_MARKER}-client@breadflow.local",),
        )
        reset_client_user_id = cursor.lastrowid
        client_cursor = connection.execute(
            """
            INSERT INTO clients (user_id, business_name, abn, delivery_zone,
                delivery_day1, delivery_day2, delivery_charge)
            VALUES (?, 'Password Reset Test Client', '91111111111', 'Western', 'Monday', 'Thursday', 10.0)
            """,
            (reset_client_user_id,),
        )
        reset_client_id = client_cursor.lastrowid
        connection.commit()
        old_client_hash = connection.execute(
            "SELECT password_hash FROM users WHERE user_id = ?", (reset_client_user_id,)
        ).fetchone()["password_hash"]
    finally:
        connection.close()
    user_ids.append(reset_client_user_id)

    seed_session(OWNER_ID, "owner")
    response = client.post(f"/owner/clients/{reset_client_id}/reset-password", follow_redirects=True)
    assert response.status_code == 200, response.status_code
    assert b"Temporary password:" in response.data
    print("PASS: owner resetting a client's password succeeds and shows the new one once")

    connection = get_db_connection()
    try:
        new_client_hash = connection.execute(
            "SELECT password_hash FROM users WHERE user_id = ?", (reset_client_user_id,)
        ).fetchone()["password_hash"]
    finally:
        connection.close()
    assert new_client_hash != old_client_hash, "reset must actually change the stored hash"
    print("PASS: the client's stored password hash actually changed")

    # -- owner-triggered reset: team account (driver) ------------------------
    response = client.post(f"/owner/team/{driver_user_id}/reset-password", follow_redirects=True)
    assert response.status_code == 200, response.status_code
    assert b"Temporary password:" in response.data
    print("PASS: owner resetting a driver's password via the Team page succeeds")

    connection = get_db_connection()
    try:
        reset_driver_hash = connection.execute(
            "SELECT password_hash FROM users WHERE user_id = ?", (driver_user_id,)
        ).fetchone()["password_hash"]
    finally:
        connection.close()
    assert reset_driver_hash != new_hash, "reset must actually change the stored hash"
    print("PASS: the driver's stored password hash actually changed")

    print("\nAll checks passed.")
finally:
    cleanup_connection = get_db_connection()
    try:
        for user_id in user_ids:
            cleanup_connection.execute("DELETE FROM users WHERE user_id = ?", (user_id,))
        cleanup_connection.commit()
    finally:
        cleanup_connection.close()
    print(f"cleanup: removed {len(user_ids)} test account(s)")
