# models/product.py -- Product: master catalogue record (Module B), owner-managed via
# /owner/products. Per-client price/pack size live on client_products, not here.

import sqlite3

from database.db import get_db_connection

CATEGORIES = ("Bread", "Pastry", "Savoury")  # matches products.category CHECK
MAX_PRODUCT_NAME_LENGTH = 100  # data dictionary: "Max 100 chars"


# Bad input, or a uniqueness clash on product_name.
class ProductValidationError(Exception):
    pass


# The bakery's master product list. Deactivated (never deleted) once discontinued --
# order_lines and invoice_lines reference product_id, so a hard delete would break
# every historical order and invoice that ever included this product.
class Product:

    def __init__(self, product_id, product_name, category, base_price, pack_size,
                 gst_applicable, is_active):
        self._product_id = product_id
        self._product_name = product_name
        self._category = category
        self._base_price = base_price
        self._pack_size = pack_size
        self._gst_applicable = bool(gst_applicable)
        self._is_active = bool(is_active)

    # ---- read-only accessors --------------------------------------------

    @property
    def product_id(self):
        return self._product_id

    @property
    def product_name(self):
        return self._product_name

    @property
    def category(self):
        return self._category

    @property
    def base_price(self):
        return self._base_price

    @property
    def pack_size(self):
        return self._pack_size

    @property
    def gst_applicable(self):
        return self._gst_applicable

    @property
    def is_active(self):
        return self._is_active

    # ---- loading -----------------------------------------------------

    # Every product, active and discontinued, for the owner's Products page.
    @classmethod
    def list_all(cls):
        connection = get_db_connection()
        try:
            rows = connection.execute(
                "SELECT * FROM products ORDER BY category, product_name"
            ).fetchall()
        finally:
            connection.close()
        return [cls._build_from_row(row) for row in rows]

    @classmethod
    def load_by_id(cls, product_id):
        connection = get_db_connection()
        try:
            row = connection.execute(
                "SELECT * FROM products WHERE product_id = ?", (product_id,)
            ).fetchone()
        finally:
            connection.close()
        return cls._build_from_row(row) if row else None

    @staticmethod
    def _build_from_row(row):
        return Product(row["product_id"], row["product_name"], row["category"],
                        row["base_price"], row["pack_size"], row["gst_applicable"],
                        row["is_active"])

    # ---- validation shared by create() and update() -----------------------

    @staticmethod
    def _validate_fields(product_name, category, base_price, pack_size):
        # -- existence / type -------------------------------------------
        product_name = (product_name or "").strip()
        if not product_name:
            raise ProductValidationError("Product name is required")
        if category not in CATEGORIES:
            raise ProductValidationError("Select a valid category")
        try:
            base_price = float(base_price)
        except (TypeError, ValueError):
            raise ProductValidationError("Enter a valid base price")
        try:
            pack_size = int(pack_size)
        except (TypeError, ValueError):
            raise ProductValidationError("Enter a valid pack size")

        # -- range / reasonableness --------------------------------------
        if len(product_name) > MAX_PRODUCT_NAME_LENGTH:
            raise ProductValidationError("Product name is too long")
        if base_price <= 0:
            raise ProductValidationError("Base price must be greater than zero")
        if pack_size <= 0:
            raise ProductValidationError("Pack size must be greater than zero")

        return product_name, category, base_price, pack_size

    # ---- creation / editing -----------------------------------------------

    @classmethod
    def create(cls, product_name, category, base_price, pack_size, gst_applicable):
        product_name, category, base_price, pack_size = cls._validate_fields(
            product_name, category, base_price, pack_size
        )

        connection = get_db_connection()
        try:
            try:
                cursor = connection.execute(
                    "INSERT INTO products (product_name, category, base_price, pack_size, gst_applicable) "
                    "VALUES (?, ?, ?, ?, ?)",
                    (product_name, category, base_price, pack_size, 1 if gst_applicable else 0),
                )
            except sqlite3.IntegrityError:
                raise ProductValidationError("A product with this name already exists")
            connection.commit()
            new_product_id = cursor.lastrowid
        finally:
            connection.close()

        return cls.load_by_id(new_product_id)

    # Edits the master record in place -- agreed_price on existing client_products
    # rows is a separate, already-locked-in snapshot, so this never touches a client's
    # negotiated price or an order_line's unit_price (locked in at order time).
    def update(self, product_name, category, base_price, pack_size, gst_applicable):
        product_name, category, base_price, pack_size = self._validate_fields(
            product_name, category, base_price, pack_size
        )

        connection = get_db_connection()
        try:
            try:
                connection.execute(
                    "UPDATE products SET product_name = ?, category = ?, base_price = ?, "
                    "pack_size = ?, gst_applicable = ? WHERE product_id = ?",
                    (product_name, category, base_price, pack_size,
                     1 if gst_applicable else 0, self._product_id),
                )
            except sqlite3.IntegrityError:
                raise ProductValidationError("A product with this name already exists")
            connection.commit()
        finally:
            connection.close()

        self._product_name = product_name
        self._category = category
        self._base_price = base_price
        self._pack_size = pack_size
        self._gst_applicable = bool(gst_applicable)

    # ---- lifecycle -- deactivate, never delete -----------------------------

    # Hides this product from new orders/catalogue assignment. Existing client_products
    # rows and all historical order_lines/invoice_lines are untouched.
    def deactivate(self):
        connection = get_db_connection()
        try:
            connection.execute(
                "UPDATE products SET is_active = 0 WHERE product_id = ?", (self._product_id,)
            )
            connection.commit()
        finally:
            connection.close()
        self._is_active = False

    def reactivate(self):
        connection = get_db_connection()
        try:
            connection.execute(
                "UPDATE products SET is_active = 1 WHERE product_id = ?", (self._product_id,)
            )
            connection.commit()
        finally:
            connection.close()
        self._is_active = True
