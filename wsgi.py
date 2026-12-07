# wsgi.py -- production entry point. Run with: gunicorn wsgi:app (see DEPLOYMENT.md).
# Importing app already runs init_db() (schema + migrations) -- see app.py.

from app import app
