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

Respons sukses: GET list -> array objek `{id,title,content,created_at,updated_at}`; POST -> 201 objek; PUT -> 200 objek; DELETE -> `{"deleted": true}`.
Kesalahan selalu JSON `{"error": "..."}`: 400 (validasi/JSON rusak; `title` wajib, maks 200 karakter, `content` maks 10000), 404 (id/route tak ada), 405 (method tak didukung), 413 (body > 64 KB), 500 (kesalahan internal).

Konfigurasi lewat env: `PORT` (default 8000), `NOTES_DB` (default `notes.db`).

## Test
```bash
python3 -m unittest discover tests
```
