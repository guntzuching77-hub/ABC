# Catatan CRUD

Aplikasi CRUD sederhana (Python 3, tanpa dependensi): `http.server` + SQLite + UI HTML.

## Menjalankan
```bash
python3 app.py
```
Buka http://localhost:8000

## API
| Method | Endpoint | Fungsi |
|---|---|---|
| GET | /api/notes | Daftar catatan |
| GET | /api/notes/{id} | Detail |
| POST | /api/notes | Buat (`title`, `content`) |
| PUT | /api/notes/{id} | Ubah |
| DELETE | /api/notes/{id} | Hapus |
