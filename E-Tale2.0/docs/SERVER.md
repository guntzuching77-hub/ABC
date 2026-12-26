# Memasang E-TALE di server

Berkas ini menyiapkan server; memasangnya tetap memerlukan server, domain, dan akun email milik yayasan atau perusahaan.

## Kebutuhan

- Server Linux dengan Docker dan plugin Compose. Perkiraan awal: 2 vCPU, RAM 4 GB, disk 80 GB. Ukur lagi saat pilot.
- Domain, misalnya `etale.contoh.id`. Buat DNS `A` untuk domain itu **dan** untuk `*.etale.contoh.id` (subdomain sekolah).
- Port 80 dan 443 terbuka. Port lain, termasuk database, tidak dibuka.
- Akun SMTP untuk email.

## Pemasangan pertama

    cp ops/env.production.example .env.production    # isi, lalu:
    chmod 600 .env.production
    ops/deploy.sh 1.0
    docker compose --env-file .env.production -f docker-compose.prod.yml exec api \
        python -m scripts.create_admin "Nama" email@domain   # butuh VERSION=1.0 di depan perintah docker

Segera masuk sebagai Super Admin, ganti password, dan daftarkan aplikasi authenticator. Jangan jalankan `scripts.seed` atau `scripts.demo` di server.

## Memperbarui dan kembali ke versi lama

- `ops/deploy.sh 1.1` membuat backup, membangun, memasang, dan memeriksa. Bila tidak sehat, versi lama dijalankan lagi.
- `ops/rollback.sh` kembali ke versi sebelumnya tanpa mengubah data.
- `ops/restore.sh uji FILE.dump` membuktikan backup bisa dipulihkan. Lakukan tiap bulan.
- `ops/restore.sh pulihkan FILE.dump` mengganti isi database. Database lama tetap disimpan dengan nama lain.

## Backup

Setiap 24 jam ke `BACKUP_DIR`, disimpan `BACKUP_KEEP_DAYS` hari, termasuk media. **Salin folder itu ke luar server**, misalnya dengan `rclone` ke
penyimpanan privat. Backup berisi data pribadi anak: enkripsi dan batasi aksesnya. Simpan `SECRET_KEY` terpisah; tanpa itu, MFA harus didaftarkan ulang.

## Pemantauan dan target 99,5%

    */5 * * * * /srv/etale/E-Tale2.0/ops/check.sh >> /var/log/etale-check.log 2>&1

Memeriksa API, web, pekerjaan latar belakang, umur backup, isi disk, dan sertifikat, lalu mengirim ke `ALERT_WEBHOOK` saat keadaannya berubah.
99,5% berarti paling lama sekitar 3,6 jam mati per bulan. Skrip ini berjalan di server yang sama, jadi pasang juga pemantau dari luar
untuk `https://DOMAIN/api/health`.

## Memindahkan data lama

    docker compose exec api python -m scripts.import_old /data/lama.xlsx --template
    docker compose exec api python -m scripts.import_old /data/lama.xlsx                       # periksa
    docker compose exec api python -m scripts.import_old /data/lama.xlsx --simpan /data/akun.xlsx

Isi file Excel dari ekspor sistem lama. Perintah kedua menampilkan jumlah di file dan jumlah yang masuk, per sekolah dan role. Data hanya disimpan bila
semua baris benar dan semua jumlahnya sama. Buat backup dulu, dan pasang langganan sesudah impor supaya kuota tidak menghalangi. Password lama tidak bisa dipindahkan.
Nilai dan riwayat belajar dari sistem lama belum didukung karena bentuk datanya belum diketahui.

## Layanan luar (boleh dikosongkan)

Setelah mengisi kunci di `.env.production` dan memasang ulang, periksa semuanya sekaligus. Kuncinya tidak ditampilkan:

    ops/services.sh                                          # memeriksa tanpa mengirim pesan
    ops/services.sh --email saya@contoh.id --wa 0812xxxxxxx  # ikut mengirim satu email dan satu WhatsApp percobaan

| Isian | Akibat bila kosong |
|---|---|
| `WRITING_PROVIDER=claude`, `ANTHROPIC_API_KEY` | Guru menilai semua essay |
| `SPEAKING_PROVIDER=azure`, `AZURE_SPEECH_*` | Guru menilai semua rekaman |
| `WHATSAPP_*` | Pemberitahuan hanya di aplikasi dan email |

Yang perlu disiapkan di masing-masing layanan:

- **Email**: alamat server, port, user, dan password SMTP. Port 587 dan 465 didukung, sertifikat servernya harus sah. Pasang SPF dan DKIM di DNS supaya
  tidak masuk spam.
- **WhatsApp**: akun Meta Business terverifikasi, satu nomor khusus, token permanen (System User), dan template `etale_notifikasi` kategori *Utility*
  dalam bahasa Indonesia (`id`) **dan** Inggris (`en`). Isi templatenya: `Pemberitahuan E-TALE: {{1}}. {{2}} Buka E-TALE untuk melihatnya.`
  dan `E-TALE notification: {{1}}. {{2}} Open E-TALE to see it.`
- **Nilai essay**: `ANTHROPIC_API_KEY` dari console.anthropic.com dengan batas belanja bulanan.
- **Nilai suara**: sumber daya Azure Speech, isi `AZURE_SPEECH_ENDPOINT` (`https://NAMA.cognitiveservices.azure.com`) dan kuncinya. Bagian kosakata,
  tata bahasa, dan isi dinilai Claude dari transkripnya, jadi `ANTHROPIC_API_KEY` juga wajib.

Essay dikirim ke Claude (`claude-opus-5-6`) dengan pengalihan otomatis ke model lain bila permintaan ditolak. Model ini mewajibkan penyimpanan data 30 hari
di Anthropic. Yang dikirim hanya soal, rubric, dan jawaban, dan hanya untuk siswa yang orang tuanya menyetujui teks izin versi 2.
