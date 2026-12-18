# GlowUp Shop – Secure Containerized Application

Aplikasi toko skincare sederhana (Flask + SQLite) yang dijalankan di Docker, lengkap dengan
authentication, RBAC (ADMIN / USER), secret management, dan container hardening.

## Struktur
```
glowup/
├── app.py
├── requirements.txt
├── Dockerfile
├── .dockerignore
├── .env.example
├── docker-compose.yml
├── templates/
├── static/
└── tests/test_security.py
```

## Cara menjalankan (Docker)
```bash
cp .env.example .env          # lalu ubah isi password & SECRET_KEY
docker build -t glowup-shop .
docker run -d --name glowup -p 5000:5000 --env-file .env -v glowup-data:/app/data glowup-shop
```
Buka http://localhost:5000

Akun demo (password ada di file `.env` milik kamu):

| Username | Role  | Hak akses                                   |
|----------|-------|---------------------------------------------|
| admin    | ADMIN | Tambah/ubah/hapus produk, lihat semua pesanan, panel admin |
| sari     | USER  | Lihat produk, buat pesanan, lihat pesanan sendiri |

## Cara menjalankan tanpa Docker (opsional)
```bash
pip install -r requirements.txt
export SECRET_KEY=... ADMIN_PASSWORD=... USER_PASSWORD=...   # Windows PowerShell: $env:SECRET_KEY="..."
python app.py
```

## Menjalankan pengujian otomatis
```bash
python tests/test_security.py
```

## Perintah bukti untuk screenshot
```bash
docker images
docker ps
docker exec glowup whoami          # harus: appuser (bukan root)
docker exec glowup id
docker exec glowup env | findstr PASSWORD   # (Linux/Mac: grep PASSWORD) – secret hanya ada di runtime
grep -n "password" app.py          # tidak ada credential hard-code
docker history glowup-shop         # tidak ada secret di layer image
```
