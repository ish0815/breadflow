# wsgi.py -- production entry point. Run with: gunicorn wsgi:app (see DEPLOYMENT.md).

from app import app
from database.db import init_db

# runs schema.sql + migrations on every boot, same as app.py's __main__ block --
# safe to repeat (CREATE TABLE IF NOT EXISTS, migrations check column existence first)
init_db()
