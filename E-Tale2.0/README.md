# E-TALE 2.0 – Sprint 1–18: Akun, Organisasi, Tagihan, Materi, Assessment, Mesin Adaptif, dan Laporan

Backend FastAPI + PostgreSQL, frontend Next.js. Petunjuk di bawah untuk **trial di laptop dengan data contoh**; untuk server, lihat [docs/SERVER.md](docs/SERVER.md).

## Menjalankan (perlu Docker Desktop)

    docker compose up --build
    # di terminal kedua:
    docker compose exec api python -m scripts.seed

Buka http://localhost:3000. Perintah seed menampilkan password dan daftar akun contoh.
Menjalankan seed lagi mengganti password akun contoh. Jika HP authenticator Super Admin hilang:
`docker compose exec api python -m scripts.seed --reset-mfa`.

## Lewati verifikasi 2 langkah (hanya di laptop)

Buat file `.env` di folder ini berisi `SKIP_MFA=true`, lalu `docker compose up --build`.
Untuk mengaktifkan lagi, hapus baris itu dan jalankan ulang. Diabaikan jika `APP_ENV` bukan `local`.

## Tes

    docker compose exec api pytest

Memakai database terpisah `etale_test`.

## Mencoba alur

| Alur | Cara |
|---|---|
| Login | email atau nomor HP + password dari seed |
| OTP siswa | login `guru@example.test` → Buat kode → di jendela privat: Lupa password → Siswa |
| Reset lewat email | Lupa password → isi email guru. Email tidak benar-benar dikirim; lihat `docker compose exec api cat /data/outbox.log` |
| Super Admin | login `superadmin@example.test`, pindai QR dengan Google/Microsoft Authenticator, simpan kode cadangan |
| Kode dari admin (belum ada layarnya) | login sebagai `admin@example.test`, buka Console browser, jalankan kode di bawah |

    const { csrf_token } = await (await fetch('/api/auth/csrf')).json();
    await (await fetch('/api/users/ID_USER/reset-code', { method: 'POST', headers: { 'x-csrf-token': csrf_token } })).json();

`ID_USER` ada di keluaran seed. Kodenya dipakai di http://localhost:3000/reset?as=admin.

## Sprint 2: role dan hak akses

Setelah memperbarui kode: `docker compose up --build` (database diperbarui otomatis), lalu jalankan seed lagi.

| Yang dicoba | Akun |
|---|---|
| Tambah yayasan dan sekolah, nonaktifkan | `superadmin@example.test` |
| Lihat dan ubah nama sekolah di yayasannya saja | `foundation@example.test` |
| Ubah nama sekolahnya saja | `admin@example.test` |
| Menu Ganti sekolah (daftar siswa ikut berubah) | `guru@example.test` |
| Hanya lihat sekolah | `kepsek@example.test` |

Matriks hak akses ada di `backend/app/rbac.py` (mengikuti PRD 5.9). Yang tidak tertulis berarti ditolak.

## Sprint 3: user, kelas, orang tua

Setelah memperbarui kode: `docker compose up --build` lalu `docker compose exec api python -m scripts.seed`.
Penugasan guru–siswa dari Sprint 2 dipindahkan otomatis ke kelas bernama "Kelas awal N".

| Yang dicoba | Cara (login `admin@example.test`) |
|---|---|
| Tambah user | Menu User → Tambah user. Password sementara tampil sekali dan wajib diganti saat pertama masuk |
| Import | Menu User → Import dari Excel. Kolom: nama, role (`student`, `teacher`, `parent`, `principal`, `school_admin`), email, hp. Baris yang benar tetap dibuat, baris salah dilaporkan |
| Kelas dan penugasan | Menu Kelas |
| Hubungkan orang tua dan anak | Menu User → Ubah pada akun orang tua → Hubungkan anak |
| Pindah sekolah siswa | Menu User → Ubah pada akun siswa (hanya Super Admin atau yayasan) |

## Sprint 4: log dan pengamanan

- Menu Log aktivitas. Log tidak bisa diubah atau dihapus (dijaga database).
- Super Admin melihat nama samaran, tanpa email dan HP.
- Persetujuan orang tua dicatat (status, waktu, dan versi teksnya). Tanpa persetujuan, soal rekaman dan penilaian otomatis tidak dipakai.
- Pemeriksaan dependency: `pip-audit -r backend/requirements.txt` dan `npm audit` di folder `frontend`.

### Backup dan restore

Layanan `backup` membuat dump tiap hari di folder `backups/` dan menyimpan 14 hari.
Backup berisi data pribadi: jangan dibagikan, dan salin juga ke luar laptop/server ini.

    docker compose exec backup ls /backups
    docker compose exec backup sh -c 'createdb -h db -U etale restore_test && pg_restore -h db -U etale -d restore_test /backups/NAMA_FILE.dump'

## Daftar dan hapus

Yayasan, Sekolah, User, dan Kelas tampil sebagai daftar; form muncul saat menambah atau mengubah.
Tombol Hapus hanya ada untuk data yang belum dipakai. Yang sudah dipakai dinonaktifkan.
Akun dianggap dipakai bila sudah pernah masuk, ada di kelas, terhubung orang tua/anak, atau pernah mengisi data.
Ini berbeda dari rancangan awal (PRD: akun tidak pernah dihapus).

## Sprint 5: organisasi dan akademik

Setelah memperbarui kode: `docker compose up --build`. Database diperbarui otomatis: kelas lama mendapat jenjang
(dari jenjang sekolah atau grade-nya), dan siswa yang hanya punya nomor HP mendapat email fiktif.

| Yang dicoba | Cara |
|---|---|
| Master jenjang | `superadmin@example.test` → Jenjang. Jenjang boleh tanpa grade (playgroup, S1) |
| Kenaikan kelas massal | `admin@example.test` → Kelas → Kenaikan kelas. Pilih tujuan tiap kelas, hilangkan centang yang tinggal kelas |
| Import/export kelas | Kelas → Export Excel, ubah, lalu Import Excel. Kolom `kode` diisi hanya untuk mengubah kelas yang ada. Import hanya menambah anggota, tidak mengeluarkan |
| Pengaturan sekolah | Sekolah → ikon roda gigi. Cara jual dan hitungan guru hanya bisa diubah Super Admin |
| Warna dan subdomain | Sekolah → Ubah → Tampilan sekolah. Subdomain hanya bisa diubah Super Admin |
| Pindah yayasan | `foundation@example.test` → Pindah yayasan → kode `LAIN`; setujui sebagai `yayasan.lain@example.test` |
| Profil siswa dan TOEFL | User → Ubah pada akun siswa. Siswa melihatnya di beranda, orang tua lewat Anak saya |
| Dashboard | Beranda Super Admin dan yayasan |
| Data yayasan | Yayasan → Tambah atau Ubah: logo yayasan, serta nama lengkap, no HP, email, alamat, dan foto pengurusnya (semua boleh kosong) |
| Sekolah milik yayasan | Yayasan → ikon toga (Lihat sekolah) |
| Menu samping | Tarik tepi kanannya, atau tekan tombol panah. Klik dua kali di tepi untuk ukuran biasa |

- Alamat sekolah di laptop: subdomain `contoh` dibuka lewat http://contoh.localhost:3000. Di server, isi
  `NEXT_PUBLIC_BASE_DOMAIN` (misalnya `etale.id`) saat build web, dan siapkan DNS serta sertifikat wildcard.
- Pindah yayasan: pihak asal adalah yayasan sekarang, atau Admin Sekolah berakses penuh bila sekolah berdiri sendiri.
  Super Admin boleh mengajukan dan membatalkan, tetapi tidak bisa menyetujui.
- Sekolah yang belum punya yayasan, atau yayasannya nonaktif: Super Admin memilih yayasannya langsung di Sekolah → Ubah.
- Pengaturan sekolah mulai berpengaruh di Sprint 6 sampai 10 (materi guru, ulangan assessment, dan biaya belajar).
- Super Admin tidak bisa membuka profil siswa. Log mencatat isian yang berubah, bukan nilainya.

## Sprint 6–10: tagihan, materi, dan assessment

Setelah memperbarui kode: `docker compose up --build`. Database diperbarui otomatis. Untuk mengisi contoh
(harga, tagihan bulan lalu, materi, soal, assessment) memakai akun contoh, **tanpa mengganti password**:

    docker compose exec api python -m scripts.demo

| Yang dicoba | Cara |
|---|---|
| Paket, tarif, promo, rekening | `superadmin@example.test` → Paket & tarif |
| Terbitkan tagihan | Tagihan → Terbitkan tagihan → pilih bulan → Periksa dulu. Aman diulang |
| Pembayaran transfer | Tagihan → buka → Catat pembayaran → Uang sudah masuk |
| Biaya belajar, komisi, pencairan | Biaya & komisi |
| Tagihan orang tua | login orang tua → Tagihan |
| Pembuat Materi | `pembuat@example.test` → isi profil; Super Admin menyetujui profil, lalu materinya |
| Lisensi | `admin@example.test` → Katalog → Ajukan; `kepsek@example.test` menyetujui di tab Lisensi |
| Berbagi materi | Admin Sekolah → Materi → Bagikan; kedua pihak menyetujui di Berbagi materi |
| Bank soal dan assessment | `guru@example.test` → Bank soal, Assessment |
| Mengerjakan | `siswa.a@example.test` → Assessment saya |

### Aturan yang dipakai

- Bulanan ditagih setelah bulannya selesai, prorata per hari aktif (hari penonaktifan ikut dihitung). Tahunan dibayar di depan;
  perubahan akun diperhitungkan di tagihan tahun berikutnya.
- Satu tagihan memakai satu promo, yaitu potongan terbesar. Uang dihitung dalam rupiah bulat; sisa pembulatan komisi masuk ke sistem.
- Akun siswa dan orang tua dibayar **orang tua** (lewat biaya belajar) atau **sekolah**, dipilih di tiap langganan.
- Terlambat 7 hari: tidak bisa menambah atau menghapus, mengubah masih bisa. 8–13 hari: hanya menu tagihan yang terbuka.
  14 hari: tidak bisa masuk. Data tidak dihapus, dan akses kembali begitu tagihan lunas.
- Komisi bisa dicairkan setelah siswa membayar. Super Admin mentransfer sendiri lalu menandainya.
- Materi berbayar dari Pembuat hanya untuk sekolah yang siswanya ditagih lewat orang tua. Harga penuh bila aktif minimal satu hari.
- Lisensi produk platform ditagih ke sekolah tiap bulan dan aksesnya berhenti bila terlambat. Kontrak hanya bisa dihentikan lebih awal oleh Super Admin.
- Materi atau soal terbit yang diubah: materi menjadi versi baru, soal kembali menjadi draf.
- Waktu tiap bagian assessment dihitung server. Jawaban disimpan otomatis dan tetap ada di perangkat saat internet putus;
  rekaman masih diterima sampai 10 menit setelah waktu habis.
- Soal rekaman suara hanya untuk siswa yang sudah mendapat persetujuan orang tua.
- Essay dan rekaman menunggu nilai guru di menu Penilaian.
- Daftar kompetensi awal masih draf sampai disahkan ahli bahasa Inggris.

### Media

Gambar, audio, dan video dikompres dengan ffmpeg dalam dua kualitas, disimpan di `/data/media`, dan disalin ke `backups/media` tiap hari.
Di server, isi `S3_BUCKET`, `S3_REGION`, `S3_ENDPOINT` (kosong untuk AWS), `AWS_ACCESS_KEY_ID`, dan `AWS_SECRET_ACCESS_KEY`; bucket harus privat.
File selalu lewat API yang memeriksa hak akses. Batas unggah 200 MB juga harus diizinkan reverse proxy.

## Sprint 11–17: belajar, rubric, mesin adaptif, notifikasi, dan laporan

Setelah memperbarui kode: `docker compose up --build`. Contoh tambahan (setelah `scripts.demo`, tanpa mengganti password):

    docker compose exec api python -m scripts.demo_learning

| Yang dicoba | Cara |
|---|---|
| Tujuan belajar, tes awal, latihan | `siswa.a@example.test` → Belajar |
| Peta belajar dan pencapaian | siswa → Peta belajar |
| Pantau siswa, rekomendasi, alasan keputusan mesin | `guru@example.test` → Pantauan siswa → ikon grafik |
| Beri materi, kirim pesan | guru → Tugas materi, Pesan |
| Nilai essay dan rekaman dengan rubric | guru → Penilaian |
| Laporan, Excel, PDF | Laporan (isi mengikuti role) |
| Parameter, rubric, prasyarat, uji kesepakatan | `superadmin@example.test` → Mesin adaptif |
| Perkembangan anak dan izin | login orang tua → Anak saya |
| Pemberitahuan | ikon lonceng |
| Tutorial tiap role dengan gambar, ID dan EN (Super Admin membuka semua role) | Tutorial |
| Pertanyaan umum per role, kirim pertanyaan, dan jawaban Super Admin | Tanya Jawab (Q&A) |

- Angka mesin adaptif versi 1 berasal dari PRD 7.10. Yang tidak ada di PRD ditandai * dan perlu ditentukan ahli. Setiap perubahan menjadi versi baru;
  assessment yang sedang berjalan memakai versi lamanya.
- Nilai otomatis hanya usulan sampai guru mengesahkan, tidak dipakai di bawah kelas 7, dan hanya untuk siswa yang orang tuanya menyetujui teks izin terbaru.
- Layanan `jobs` mengirim pengingat, email, dan WhatsApp, menilai otomatis, serta mengarsipkan log dan siswa keluar yang lebih tua dari 5 tahun.
- Di laptop, email dan WhatsApp tidak terkirim; isinya ada di `docker compose exec api cat /data/outbox.log`.
- Untuk mencoba layanan asli dari laptop, isi kuncinya di file `.env` (nama isian sama dengan `ops/env.production.example`), jalankan ulang
  `docker compose up -d`, lalu `docker compose exec api python -m scripts.check_services`. Jangan pernah menyimpan `.env` di GitHub.

## Tanpa Docker

Perlu juga `ffmpeg` untuk unggah media.
Perlu Python 3.13, Node 22, PostgreSQL 16 (database `etale`, user `etale`, password `etale`, boleh CREATE DATABASE untuk tes).

    cd backend && python -m venv .venv && .venv/bin/pip install -r requirements.txt
    APP_ENV=local COOKIE_SECURE=false .venv/bin/alembic upgrade head
    APP_ENV=local COOKIE_SECURE=false .venv/bin/python -m scripts.seed
    APP_ENV=local COOKIE_SECURE=false .venv/bin/uvicorn app.main:app --port 8000
    # terminal lain
    cd frontend && npm ci && npm run dev

(Windows PowerShell: set `$env:APP_ENV="local"`, `$env:COOKIE_SECURE="false"`, dan pakai `.venv\Scripts\`.)

## Tambahan di luar dokumen rancangan

- Kolom: `reset_codes.kind`, `login_sessions.token_hash`, `mfa_secrets.confirmed_at` dan `last_used_step` (kode tidak bisa dipakai ulang).
- API: `GET /auth/csrf`, `GET /auth/mfa/status`, `GET /students`.
- Halaman ganti password (`/password`).

## Yang masih perlu orang

- Server, domain, dan akun email produksi. Berkas dan langkahnya ada di [docs/SERVER.md](docs/SERVER.md).
- UAT oleh sekolah dan pengesahan kalibrasi oleh ahli bahasa Inggris: [docs/UAT.md](docs/UAT.md).
- Uji penetrasi oleh pihak independen. CSP masih mengizinkan skrip inline (kebutuhan Next.js).
- Pendaftaran authenticator pertama Super Admin hanya dilindungi password: daftarkan segera setelah akun dibuat.

## Data sekolah

Menu Sekolah > Ubah: identitas (NPSN, jenjang, izin operasional), alamat, kontak, website, dan logo
(PNG/JPG/WEBP, maksimal 500 KB). Hanya nama dan kode yang wajib. Logo disimpan di database, jadi ikut backup.

## Mode pengembangan (bind mount)

`docker compose up --build` otomatis membaca `docker-compose.override.yml`: folder `frontend` disambungkan
ke container `web`, sehingga perubahan kode web tampil tanpa build ulang.

- Perubahan `backend` tetap perlu `docker compose up --build`.
- Setelah `package.json` berubah: `docker compose up --build -V`.
- Mode produksi: `docker compose -f docker-compose.yml up --build`.
