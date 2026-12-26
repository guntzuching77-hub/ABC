# Uji cepat lewat browser

Masuk sebagai delapan role, membuka semua menu, mengerjakan satu assessment (pilihan, essay, dan rekaman suara), dan mengunduh laporan.
Skrip ini **membuat assessment dan jawaban baru**, jadi pakai hanya pada data contoh (`scripts.seed` dan `scripts.demo`) dengan `SKIP_MFA=true`.

    npm install
    ALAMAT=http://localhost:3000 KATA_SANDI=... BROWSER=msedge node cepat.mjs    # atau BROWSER=chrome

Memakai Chrome atau Edge yang sudah terpasang di komputer. Hasil tiap langkah tampil sebagai BAIK atau GAGAL.

## Gambar tutorial

Gambar di menu Tutorial (`frontend/public/tutorial`) adalah tampilan asli dengan data contoh. Setelah tampilan berubah, ambil ulang di instalasi uji yang berisi
`scripts.seed`, `scripts.demo`, dan `scripts.demo_learning`, jangan di instalasi utama, karena skrip ini juga menambah beberapa data contoh:

    KATA_SANDI=... BROWSER=chrome node gambar.mjs                   # semua gambar
    KATA_SANDI=... BROWSER=chrome HANYA=guru- node gambar.mjs       # hanya yang namanya cocok

Teks tutorial ada di `frontend/lib/guides.ts`. Langkah baru yang bergambar perlu satu baris di `SHOTS` pada `gambar.mjs`.
