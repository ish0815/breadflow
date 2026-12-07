# BreadFlow Deployment Guide

This is for the developer Bread Staple Bakery hires to put BreadFlow on a real server.
It assumes a Linux server (a small VPS is enough) with Python available.

## Stack

- Python 3, Flask (web framework)
- SQLite (single file database, no separate database server needed)
- Gunicorn (production WSGI server, runs the Flask app)
- ReportLab (generates invoice PDFs)
- Flask-Mail over SMTP (Gmail by default, any provider works via env vars,
  see "Setting up outbound email" below)
- A reverse proxy such as nginx or Caddy in front of Gunicorn, for HTTPS

## Python version

Built and tested with Python 3.14.3. Use that version or newer.

## Getting the code onto the server

```
git clone <the repo URL> breadflow
cd breadflow
python -m venv .venv
source .venv/bin/activate
pip install -r requirements.txt
```

## Environment variables

BreadFlow reads all secrets and mail settings from environment variables.
There are no hardcoded fallbacks for secrets, so the app will refuse to start
if `SECRET_KEY` is missing, and emails will fail to send if the mail
credentials are missing.

Copy `.env.example` to `.env` and fill in real values:

```
cp .env.example .env
```

| Variable | Purpose |
|---|---|
| `SECRET_KEY` | Signs session cookies. Generate one with `python -c "import secrets; print(secrets.token_hex(32))"` and never reuse the value from development. |
| `MAIL_USERNAME` | The bakery's business email address, the account BreadFlow sends from. |
| `MAIL_PASSWORD` | The password (or app password, see below) for that account. |
| `MAIL_DEFAULT_SENDER` | Usually the same as `MAIL_USERNAME`. |
| `MAIL_SERVER` | The outgoing mail server. Defaults to `smtp.gmail.com` if not set. |
| `MAIL_PORT` | The outgoing mail port. Defaults to `587` if not set. |
| `MAIL_USE_TLS` | Whether to use TLS. Defaults to on (`1`) if not set. |
| `APP_BASE_URL` | The app's own URL, used to build login links in emails and on-screen messages. Set this to the real production URL (with `https://`) once deployed. |
| `FLASK_DEBUG` | Leave unset or `0` in production. Debug mode is only for local development and must never be on for real users, since it can expose source code and secrets through error pages. |

`.env` must never be committed to git. It is already listed in `.gitignore`.

## Setting up outbound email

BreadFlow sends order, delivery, and invoice emails through whatever account
you configure above, it is not tied to any provider in code. `MAIL_SERVER`,
`MAIL_PORT`, and `MAIL_USE_TLS` default to Gmail's settings, but can be
overridden for any other provider.

### Example: using a Gmail account

Gmail will not accept the account's normal password for sending mail from an
app like BreadFlow. Instead:

1. Sign in to the bakery's business Gmail account at myaccount.google.com.
2. Turn on 2-Step Verification if it is not already on (Security section). Gmail
   will not offer app passwords until this is enabled.
3. Go to Security, then App passwords.
4. Create a new app password. Give it a name like "BreadFlow server" so it is
   easy to recognise later.
5. Google shows a 16 character password once. Copy it straight into `MAIL_PASSWORD`
   in `.env` (or the server's environment variables), with no spaces.
6. If this password is ever lost or the server is decommissioned, revoke it from
   the same App passwords page and generate a new one.
7. Leave `MAIL_SERVER`/`MAIL_PORT`/`MAIL_USE_TLS` unset, since Gmail is the default.

### Using a different provider

If the bakery's business email is on Outlook/Microsoft 365, a custom business
domain, or another provider, set `MAIL_SERVER` and `MAIL_PORT` to that
provider's own SMTP settings instead (Microsoft 365, for example, uses
`smtp.office365.com` on port `587`), and use that account's own credentials
for `MAIL_USERNAME`/`MAIL_PASSWORD`. Check with the provider whether it also
needs an app password rather than the normal account password, the same way
Gmail does above.

## Server timezone (important)

Most cloud servers default to UTC, not Melbourne time. BreadFlow has no
explicit timezone handling in code, its "today"/"this week" logic (dashboard
stats, which orders are due for delivery today) relies entirely on the
server's own operating system clock. If the server's OS timezone is wrong,
every one of those figures will be silently wrong by hours, and it will not
be obvious why.

Before going live, set the server's OS timezone to Melbourne, for example on
Ubuntu/Debian:

```
sudo timedatectl set-timezone Australia/Melbourne
```

Confirm it took effect with `timedatectl` (or `date`) before handing the
server over.

## Setting up the database

The repository has a committed `instance/breadflow.db` that holds development and
demo data. That file must never be used in production.

1. Delete it on the server (do not just rename it, the setup script below refuses
   to run if any file already exists at that path):
   ```
   rm instance/breadflow.db
   ```
2. Run the production setup script instead. It builds a fresh, empty database from
   `database/schema.sql` and creates the first owner login (Bhargav or Ketki). It
   never creates test or demo data, and it refuses to run again if a database
   already exists, so it cannot accidentally wipe real orders later.
   ```
   python scripts/init_production_db.py
   ```
   It will ask for the first owner's name, email, and password, and hide the
   password while typing.
3. After that, log in as that owner. The setup script only creates one owner
   login, so if both Bhargav and Ketki need their own account, add the second
   one from the Team page in the app (Team, then add an Owner account), the
   same place a driver account is added. Products and clients are also set up
   from the app itself, under Products and Clients.

## Running the app with Gunicorn

Do not use `python app.py` in production, that runs Flask's own development
server, which is not designed to handle real traffic safely. Instead run:

```
gunicorn --workers 1 --bind 127.0.0.1:8000 wsgi:app
```

Always use `--workers 1`. SQLite plus init_db() running on import is not safe
across multiple processes, and one worker is more than enough for Bread
Staple's traffic.

`wsgi.py` is the entry point. Loading it applies any database schema updates
automatically, the same way starting the app any other way does. Put this
command behind a process manager (systemd, or a supervisor tool) so it
restarts automatically if it crashes or the server reboots.

## HTTPS is required

Gunicorn on its own only serves plain HTTP. Put a reverse proxy such as nginx or
Caddy in front of it that terminates HTTPS, and only expose the proxy to the
internet (bind Gunicorn to `127.0.0.1` as shown above, not `0.0.0.0`). BreadFlow
handles login passwords and session cookies, so it must never be served over
plain HTTP on the public internet.

## Folders that need persistent storage

The whole `instance/` folder must live on persistent disk and must survive
restarts, redeploys, and (if using containers) container rebuilds:

- `instance/breadflow.db`, the live database: clients, orders, invoices, everything.
- `instance/uploads/`, proof-of-delivery photos drivers upload.
- `instance/invoices/`, generated invoice PDFs.

These folders are created automatically by the app if missing, but their contents
are not disposable. If BreadFlow is ever moved to a new server or a container
platform, this whole folder must be copied across, not left behind.

## Daily backups of breadflow.db

Since everything lives in one SQLite file, backing it up is simple. Set up a
daily cron job on the server, for example:

```
# crontab -e
0 3 * * * sqlite3 /path/to/breadflow/instance/breadflow.db ".backup '/path/to/backups/breadflow-$(date +%F).db'"
```

Using SQLite's own `.backup` command (rather than just copying the file) avoids
grabbing a half-written file while the app is running. Keep at least a few weeks
of these backups, and store them somewhere other than the same server, for
example copied off to another machine or cloud storage, so a server failure does
not take out the backups too.

## Business settings

Some behaviour in BreadFlow is driven by constants in the code rather than a
settings screen. Changing any of these later means a code change, not just a
config change, so it is worth checking they are right before go-live.

### Confirmed with the client (interview/SRS)

These were already established with Bread Staple and should not need
rechecking, listed here only for traceability:

- 10% production buffer added to every production list (FR-C2), in
  `models/production.py`.
- 4 delivery zones, with each client assigned exactly 2 fixed delivery days a
  week, in `models/client.py` and `database/schema.sql`.
- The business name and location shown on invoices and across the app, in
  `business_profile.py`.
- GST applies to delivery charges only, never to bakery products, in
  `models/invoice.py` (verified in code: the delivery charge is always added
  to the taxable total, and products default to GST-free unless a product is
  explicitly flagged otherwise).
- A single active driver, every approved order is auto-assigned to it, in
  `models/driver.py` and `routes/orders.py`.

### Still to confirm with Bread Staple

These are guesses or placeholders that need an actual answer before go-live:

- The delivery zone **names** themselves, currently "Western", "Northern",
  "Eastern", "Southern" (the fact that there are 4 zones is confirmed, the
  names are not), in `models/client.py`.
- The invoice numbering format, currently `INV-0001`, in `models/invoice.py`.
- The financial year start month, currently July (1 July to 30 June), in
  `models/analytics.py`.
- How many weeks ahead a client can book a delivery date, currently 8 weeks,
  in `routes/orders.py`.
- Which email account and provider to actually send from, see "Setting up
  outbound email" above.
- The server's timezone, see "Server timezone" above.
