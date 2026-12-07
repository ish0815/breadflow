# scripts/init_production_db.py -- one-time production setup. Builds a fresh, empty
# BreadFlow database from database/schema.sql and creates the first owner account.
# Creates no test/demo data, and refuses to run if a database already exists at
# database.db.DATABASE_PATH (so it can never be used to wipe real data). See
# DEPLOYMENT.md for when to run this.

import getpass
import sys
from pathlib import Path

import bcrypt

sys.path.insert(0, str(Path(__file__).resolve().parent.parent))

from database.db import DATABASE_PATH, get_db_connection, init_db  # noqa: E402
from models.user import (  # noqa: E402
    EMAIL_PATTERN,
    MAX_EMAIL_LENGTH,
    MAX_PASSWORD_BYTES,
    MIN_PASSWORD_LENGTH,
)


def _prompt_name():
    while True:
        name = input("First owner's name: ").strip()
        if name:
            return name
        print("Name cannot be empty.")


def _prompt_email():
    while True:
        email = input("First owner's login email: ").strip()
        if not email or len(email) > MAX_EMAIL_LENGTH or not EMAIL_PATTERN.match(email):
            print("Enter a valid email address.")
            continue
        return email


def _prompt_password():
    while True:
        password = getpass.getpass("First owner's password (hidden): ")
        if len(password) < MIN_PASSWORD_LENGTH:
            print(f"Password must be at least {MIN_PASSWORD_LENGTH} characters.")
            continue
        if len(password.encode("utf-8")) > MAX_PASSWORD_BYTES:
            print("Password is too long.")
            continue
        if password != getpass.getpass("Confirm password (hidden): "):
            print("Passwords did not match.")
            continue
        return password


def main():
    if DATABASE_PATH.exists():
        print(f"A database already exists at {DATABASE_PATH} -- refusing to overwrite it.")
        print("Move or delete it yourself first if you really want to start fresh.")
        sys.exit(1)

    print("This creates a fresh BreadFlow database with no test or demo data,")
    print("plus the first owner login.\n")
    name = _prompt_name()
    email = _prompt_email()
    password = _prompt_password()

    # same schema.sql + migrations the app runs on every boot (database/db.py) --
    # a fresh DB has nothing for the migrations to do, they're just a no-op here
    init_db()

    password_hash = bcrypt.hashpw(password.encode("utf-8"), bcrypt.gensalt()).decode("utf-8")
    connection = get_db_connection()
    try:
        connection.execute(
            "INSERT INTO users (email, password_hash, role) VALUES (?, ?, 'owner')",
            (email, password_hash),
        )
        connection.commit()
    finally:
        connection.close()

    print(f"\nDatabase created at {DATABASE_PATH}.")
    # the users table has no name column (see database/schema.sql) -- name is only
    # used here to confirm the right person's account was just created
    print(f"Owner account created for {name}. Log in with:")
    print(f"  Email:    {email}")
    print("  Password: (as entered above)")


if __name__ == "__main__":
    main()
