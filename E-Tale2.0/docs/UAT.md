# Lembar UAT (REL-03)

Diisi oleh perwakilan sekolah di server uji, bukan oleh pembuat aplikasi. Keempat belas kriteria ini juga dijalankan otomatis oleh `backend/tests/test_uat.py`;
tes otomatis tidak menggantikan persetujuan pengguna.

| No | Kriteria (PRD 9.3) | Role | Cara mencoba | Lolos? | Catatan |
|---|---|---|---|---|---|
| 1 | Yayasan dibuat | Super Admin | Yayasan, Tambah | | |
| 2 | Sekolah SD, SMP, SMA, SMK dibuat | Super Admin | Sekolah, Tambah, pilih jenjang dan yayasan | | |
| 3 | Tiap sekolah punya admin | Super Admin | User, Tambah, role Admin Sekolah | | |
| 4 | Guru dan siswa dibuat | Admin Sekolah | User, lalu Kelas | | |
| 5 | User dihitung untuk langganan | Super Admin | Langganan, kolom pemakaian | | |
| 6 | Materi Grammar dibuat | Super Admin | Materi, ajukan, setujui dan terbitkan | | |
| 7 | Sekolah membeli materi | Admin Sekolah, Kepala Sekolah | Katalog, ajukan; Lisensi, setujui | | |
| 8 | Guru memberi materi | Guru | Tugas materi, Tambah | | |
| 9 | Siswa mengerjakan assessment | Siswa | Belajar, Mulai tes awal | | |
| 10 | Learning map diperbarui | Siswa | Peta belajar | | |
| 11 | Guru melihat perkembangan | Guru | Pantauan siswa, ikon grafik | | |
| 12 | Kepala sekolah melihat laporan | Kepala Sekolah | Laporan | | |
| 13 | Yayasan melihat semua sekolah | Yayasan | Laporan, Perbandingan sekolah | | |
| 14 | Super Admin melihat penggunaan dan pendapatan | Super Admin | Laporan | | |

Coba juga: HP dengan internet lambat, dua bahasa, dan satu orang dengan dua role.

Nama dan tanda tangan penguji: ____________________  Tanggal: ____________

## Pengesahan kalibrasi (REL-04)

| Yang disahkan | Versi | Nama ahli | Tanggal | Hasil uji kesepakatan |
|---|---|---|---|---|
| Parameter mesin adaptif | | | | tidak berlaku |
| Rubric Writing | | | | |
| Rubric Speaking | | | | |
| Kompetensi dan prasyarat | | | | tidak berlaku |

Setelah ditandatangani, catat di menu Mesin adaptif, Catat pengesahan ahli.
