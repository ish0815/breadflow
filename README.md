# BreadFlow

A B2B order management web app built for Bread Staple Bakery, replacing manual
WhatsApp ordering and QuickBooks invoicing with one system for orders,
production, invoices, and deliveries.

## Three portals

- **Owner**: dashboard, orders, production lists, invoices, analytics,
  clients, products, and team (owner/driver) accounts.
- **Client**: place orders, view order history, view invoices.
- **Driver**: daily delivery docket, mark orders delivered with proof of
  delivery.

## Tech stack

- Python (Flask)
- SQLite
- HTML/CSS, vanilla JS only where needed
- ReportLab for PDF generation (production lists, invoices)
- Flask-Mail for email notifications
- bcrypt for password hashing

## Getting started

For setting the app up on a server, see [DEPLOYMENT.md](DEPLOYMENT.md).

For day to day use as the bakery owner, see [OWNER_GUIDE.md](OWNER_GUIDE.md).
