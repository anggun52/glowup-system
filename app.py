"""GlowUp Shop - aplikasi toko skincare sederhana (Flask + SQLite).

Semua secret dibaca dari environment variable, tidak ada yang di-hard-code.
"""
import logging
import os
import sqlite3
from functools import wraps

from flask import (Flask, abort, flash, g, redirect, render_template,
                   request, session, url_for)
from werkzeug.security import check_password_hash, generate_password_hash

DB_PATH = os.environ.get("DB_PATH", "glowup.db")
SECRET_KEY = os.environ.get("SECRET_KEY")
ADMIN_PASSWORD = os.environ.get("ADMIN_PASSWORD")
USER_PASSWORD = os.environ.get("USER_PASSWORD")

if not (SECRET_KEY and ADMIN_PASSWORD and USER_PASSWORD):
    raise RuntimeError(
        "SECRET_KEY, ADMIN_PASSWORD, dan USER_PASSWORD wajib diisi lewat "
        "environment variable (lihat .env.example)."
    )

app = Flask(__name__)
app.config.update(
    SECRET_KEY=SECRET_KEY,
    SESSION_COOKIE_HTTPONLY=True,
    SESSION_COOKIE_SAMESITE="Lax",
)

# Logging untuk monitoring (prinsip Zero Trust: semua kejadian dicatat)
logging.basicConfig(level=logging.INFO,
                    format="%(asctime)s %(levelname)s %(message)s")
log = logging.getLogger("glowup")


# ---------- Database ----------
def get_db():
    if "db" not in g:
        g.db = sqlite3.connect(DB_PATH)
        g.db.row_factory = sqlite3.Row
    return g.db


@app.teardown_appcontext
def close_db(_exc):
    db = g.pop("db", None)
    if db is not None:
        db.close()


def init_db():
    os.makedirs(os.path.dirname(os.path.abspath(DB_PATH)), exist_ok=True)
    db = sqlite3.connect(DB_PATH, timeout=30)
    db.executescript(
        """
        CREATE TABLE IF NOT EXISTS users (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            username TEXT UNIQUE NOT NULL,
            password_hash TEXT NOT NULL,
            role TEXT NOT NULL CHECK (role IN ('ADMIN','USER'))
        );
        CREATE TABLE IF NOT EXISTS products (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            name TEXT NOT NULL,
            category TEXT NOT NULL,
            price INTEGER NOT NULL CHECK (price >= 0),
            stock INTEGER NOT NULL CHECK (stock >= 0)
        );
        CREATE TABLE IF NOT EXISTS orders (
            id INTEGER PRIMARY KEY AUTOINCREMENT,
            user_id INTEGER NOT NULL REFERENCES users(id),
            product_id INTEGER NOT NULL REFERENCES products(id),
            qty INTEGER NOT NULL CHECK (qty > 0),
            total INTEGER NOT NULL,
            created_at TEXT NOT NULL DEFAULT CURRENT_TIMESTAMP
        );
        """
    )
    # Seed user: password berasal dari environment variable, disimpan sebagai hash
    for username, pwd, role in (("admin", ADMIN_PASSWORD, "ADMIN"),
                                ("sari", USER_PASSWORD, "USER")):
        db.execute(
            "INSERT OR IGNORE INTO users (username, password_hash, role) "
            "VALUES (?,?,?)",
            (username, generate_password_hash(pwd), role))
    if db.execute("SELECT COUNT(*) FROM products").fetchone()[0] == 0:
        db.executemany(
            "INSERT INTO products (name, category, price, stock) VALUES (?,?,?,?)",
            [("Gentle Foaming Cleanser", "Cleanser", 65000, 40),
             ("Niacinamide 10% Serum", "Serum", 98000, 25),
             ("Ceramide Moisturizer", "Moisturizer", 120000, 30),
             ("Daily Sunscreen SPF 50", "Sunscreen", 89000, 50)])
    db.commit()
    db.close()


# ---------- Authentication & Authorization ----------
def login_required(view):
    @wraps(view)
    def wrapped(*args, **kwargs):
        if "user_id" not in session:
            return redirect(url_for("login"))
        return view(*args, **kwargs)
    return wrapped


def role_required(role):
    """RBAC: hanya role tertentu yang boleh mengakses."""
    def decorator(view):
        @wraps(view)
        @login_required
        def wrapped(*args, **kwargs):
            if session.get("role") != role:
                log.warning("ACCESS DENIED user=%s role=%s path=%s",
                            session.get("username"), session.get("role"),
                            request.path)
                abort(403)
            return view(*args, **kwargs)
        return wrapped
    return decorator


@app.errorhandler(403)
def forbidden(_e):
    return render_template("403.html"), 403


@app.route("/login", methods=["GET", "POST"])
def login():
    if request.method == "POST":
        username = request.form.get("username", "").strip()
        password = request.form.get("password", "")
        user = get_db().execute("SELECT * FROM users WHERE username=?",
                                (username,)).fetchone()
        if user and check_password_hash(user["password_hash"], password):
            session.clear()
            session.update(user_id=user["id"], username=user["username"],
                           role=user["role"])
            log.info("LOGIN OK user=%s", username)
            return redirect(url_for("dashboard"))
        log.warning("LOGIN FAILED user=%s ip=%s", username, request.remote_addr)
        flash("Username atau password salah.", "error")
    return render_template("login.html")


@app.route("/logout")
def logout():
    log.info("LOGOUT user=%s", session.get("username"))
    session.clear()
    return redirect(url_for("login"))


# ---------- Fitur aplikasi ----------
@app.route("/")
@login_required
def dashboard():
    db = get_db()
    stats = {
        "products": db.execute("SELECT COUNT(*) FROM products").fetchone()[0],
        "low_stock": db.execute(
            "SELECT COUNT(*) FROM products WHERE stock < 10").fetchone()[0],
    }
    if session["role"] == "ADMIN":
        stats["orders"] = db.execute("SELECT COUNT(*) FROM orders").fetchone()[0]
    else:
        stats["orders"] = db.execute(
            "SELECT COUNT(*) FROM orders WHERE user_id=?",
            (session["user_id"],)).fetchone()[0]
    return render_template("dashboard.html", stats=stats)


@app.route("/products")
@login_required
def products():
    rows = get_db().execute("SELECT * FROM products ORDER BY id").fetchall()
    return render_template("products.html", products=rows)


def _read_product_form():
    name = request.form.get("name", "").strip()
    category = request.form.get("category", "").strip()
    try:
        price = int(request.form.get("price", ""))
        stock = int(request.form.get("stock", ""))
    except ValueError:
        return None
    if not name or not category or price < 0 or stock < 0:
        return None
    return name, category, price, stock


@app.route("/products/add", methods=["GET", "POST"])
@role_required("ADMIN")
def product_add():
    if request.method == "POST":
        data = _read_product_form()
        if data is None:
            flash("Data produk tidak valid.", "error")
        else:
            db = get_db()
            db.execute("INSERT INTO products (name, category, price, stock) "
                       "VALUES (?,?,?,?)", data)
            db.commit()
            log.info("PRODUCT ADD by=%s name=%s", session["username"], data[0])
            flash("Produk berhasil ditambahkan.", "ok")
            return redirect(url_for("products"))
    return render_template("product_form.html", product=None)


@app.route("/products/<int:pid>/edit", methods=["GET", "POST"])
@role_required("ADMIN")
def product_edit(pid):
    db = get_db()
    product = db.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
    if product is None:
        abort(404)
    if request.method == "POST":
        data = _read_product_form()
        if data is None:
            flash("Data produk tidak valid.", "error")
        else:
            db.execute("UPDATE products SET name=?, category=?, price=?, stock=? "
                       "WHERE id=?", (*data, pid))
            db.commit()
            log.info("PRODUCT EDIT by=%s id=%s", session["username"], pid)
            flash("Produk berhasil diubah.", "ok")
            return redirect(url_for("products"))
    return render_template("product_form.html", product=product)


@app.route("/products/<int:pid>/delete", methods=["POST"])
@role_required("ADMIN")
def product_delete(pid):
    db = get_db()
    db.execute("DELETE FROM orders WHERE product_id=?", (pid,))
    db.execute("DELETE FROM products WHERE id=?", (pid,))
    db.commit()
    log.info("PRODUCT DELETE by=%s id=%s", session["username"], pid)
    flash("Produk dihapus.", "ok")
    return redirect(url_for("products"))


@app.route("/products/<int:pid>/order", methods=["POST"])
@role_required("USER")
def order_create(pid):
    db = get_db()
    product = db.execute("SELECT * FROM products WHERE id=?", (pid,)).fetchone()
    if product is None:
        abort(404)
    try:
        qty = int(request.form.get("qty", "1"))
    except ValueError:
        qty = 0
    if qty < 1 or qty > product["stock"]:
        flash("Jumlah pesanan tidak valid atau stok tidak cukup.", "error")
        return redirect(url_for("products"))
    db.execute("UPDATE products SET stock = stock - ? WHERE id=?", (qty, pid))
    db.execute("INSERT INTO orders (user_id, product_id, qty, total) "
               "VALUES (?,?,?,?)",
               (session["user_id"], pid, qty, qty * product["price"]))
    db.commit()
    log.info("ORDER by=%s product=%s qty=%s", session["username"], pid, qty)
    flash("Pesanan berhasil dibuat.", "ok")
    return redirect(url_for("orders"))


@app.route("/orders")
@login_required
def orders():
    base = ("SELECT o.id, u.username, p.name AS product, o.qty, o.total, "
            "o.created_at FROM orders o "
            "JOIN users u ON u.id=o.user_id "
            "JOIN products p ON p.id=o.product_id ")
    if session["role"] == "ADMIN":
        rows = get_db().execute(base + "ORDER BY o.id DESC").fetchall()
    else:  # least privilege: USER hanya melihat pesanan miliknya
        rows = get_db().execute(base + "WHERE o.user_id=? ORDER BY o.id DESC",
                                (session["user_id"],)).fetchall()
    return render_template("orders.html", orders=rows)


@app.route("/admin")
@role_required("ADMIN")
def admin():
    users = get_db().execute(
        "SELECT id, username, role FROM users ORDER BY id").fetchall()
    return render_template("admin.html", users=users)


init_db()

if __name__ == "__main__":
    app.run(host="127.0.0.1", port=5000)
