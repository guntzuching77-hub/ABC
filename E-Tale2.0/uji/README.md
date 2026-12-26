# Uji cepat lewat browser

Masuk sebagai delapan role, membuka semua menu, mengerjakan satu assessment (pilihan, essay, dan rekaman suara), dan mengunduh laporan.
Skrip ini **membuat assessment dan jawaban baru**, jadi pakai hanya pada data contoh (`scripts.seed` dan `scripts.demo`) dengan `SKIP_MFA=true`.

    npm install
    ALAMAT=http://localhost:3000 KATA_SANDI=... BROWSER=msedge node cepat.mjs    # atau BROWSER=chrome

Memakai Chrome atau Edge yang sudah terpasang di komputer. Hasil tiap langkah tampil sebagai BAIK atau GAGAL.
