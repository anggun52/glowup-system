"""Pengujian keamanan otomatis. Jalankan: python tests/test_security.py"""
import os, sys, tempfile, pathlib, re
os.environ.update(SECRET_KEY="test-secret", ADMIN_PASSWORD="AdminPass#1",
                  USER_PASSWORD="UserPass#1",
                  DB_PATH=os.path.join(tempfile.mkdtemp(), "t.db"))
sys.path.insert(0, str(pathlib.Path(__file__).resolve().parents[1]))
from app import app

def login(c, u, p):
    return c.post("/login", data={"username": u, "password": p}, follow_redirects=True)

def run():
    r = []
    c = app.test_client(); resp = login(c, "sari", "UserPass#1")
    r.append(("Test 1 - Login benar", b"Halo, sari" in resp.data))
    c = app.test_client(); resp = login(c, "sari", "salah")
    r.append(("Test 2 - Password salah ditolak", b"salah" in resp.data and b"Halo" not in resp.data))
    c = app.test_client(); login(c, "sari", "UserPass#1")
    r.append(("Test 3a - USER ke /admin = 403", c.get("/admin").status_code == 403))
    r.append(("Test 3b - USER tambah produk = 403", c.post("/products/add", data={"name":"x","category":"Serum","price":1,"stock":1}).status_code == 403))
    r.append(("Test 3c - USER hapus produk = 403", c.post("/products/1/delete").status_code == 403))
    c2 = app.test_client()
    r.append(("Test 3d - Tanpa login diarahkan ke /login", c2.get("/products").headers["Location"].endswith("/login")))
    src = pathlib.Path(__file__).resolve().parents[1].joinpath("app.py").read_text()
    r.append(("Test 4 - Tidak ada password hard-code di source", not re.search(r'password\s*=\s*["\']', src, re.I) and "AdminPass" not in src))
    ca = app.test_client(); login(ca, "admin", "AdminPass#1")
    r.append(("Test A1 - ADMIN akses /admin = 200", ca.get("/admin").status_code == 200))
    ca.post("/products/add", data={"name":"Toner Test","category":"Toner","price":50000,"stock":5})
    r.append(("Test A2 - ADMIN tambah produk", b"Toner Test" in ca.get("/products").data))
    c.post("/products/2/order", data={"qty": 2})
    r.append(("Test U1 - USER buat pesanan", b"Niacinamide" in c.get("/orders").data))
    r.append(("Test U2 - USER tidak bisa pesan melebihi stok", b"tidak valid" in c.post("/products/1/order", data={"qty": 9999}, follow_redirects=True).data))
    ok = True
    for name, passed in r:
        print(("PASS" if passed else "FAIL"), name); ok &= passed
    return ok

if __name__ == "__main__":
    sys.exit(0 if run() else 1)
