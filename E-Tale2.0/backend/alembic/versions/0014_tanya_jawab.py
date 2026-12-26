"""Menu Tanya Jawab: pertanyaan umum per role dan pertanyaan pengguna."""
import uuid

from alembic import op
import sqlalchemy as sa
from sqlalchemy.dialects import postgresql

revision = '0014'
down_revision = '0013'

ST, PA, TE, AD, PR, FA, PM, SA = 'student', 'parent', 'teacher', 'school_admin', 'principal', 'foundation', 'material_creator', 'super_admin'

# Isi awal. Setelah terpasang, Super Admin mengubahnya lewat menu Tanya Jawab, bukan di sini.
# (role, tanya, tanya Inggris, jawab, jawab Inggris); role kosong = semua.
FAQS = [
    ([], "Saya lupa password. Apa yang harus dilakukan?", "I forgot my password. What should I do?",
     "Tekan Lupa password? di halaman masuk. Siswa meminta kode 6 angka ke guru. Yang lain memasukkan email untuk menerima link, atau meminta kode ke admin bila hanya punya nomor HP. Link dan kode berlaku 1 jam dan hanya sekali pakai.",
     "Press Forgot password? on the sign-in page. Students ask their teacher for a 6-digit code. Everyone else enters an email address to receive a link, or asks an admin for a code if they only have a phone number. Links and codes last 1 hour and work once."),
    ([], "Bagaimana mengganti bahasa aplikasi?", "How do I change the app's language?",
     "Tekan tombol ID · EN di kanan atas. Pilihan bahasa disimpan di perangkat itu.",
     "Press the ID · EN button at the top right. Your choice is saved on that device."),
    ([], "Bagaimana mengatur pemberitahuan lewat email atau WhatsApp?", "How do I set up email or WhatsApp notifications?",
     "Tekan ikon lonceng di kanan atas, lalu pilih salurannya di bagian bawah halaman. WhatsApp hanya bisa dipilih bila nomor HP sudah terisi dan layanannya aktif.",
     "Press the bell icon at the top right, then choose the channels at the bottom of the page. WhatsApp can be chosen only if your phone number is filled in and the service is active."),
    ([], "Pertanyaan saya tidak ada di sini. Bagaimana cara bertanya?", "My question is not listed here. How do I ask it?",
     "Buka tab Pertanyaan saya, tulis pertanyaannya, lalu tekan Kirim. Kamu mendapat pemberitahuan setelah dijawab. Jangan menulis password atau data pribadi.",
     "Open the My questions tab, write your question and press Send. You will be notified when it is answered. Do not write passwords or personal data."),

    ([ST], "Apa itu tes awal dan apakah nilainya masuk rapor?", "What is the placement test, and does it count as a grade?",
     "Tes awal mencari level bahasa Inggrismu supaya materi dan latihannya pas. Kerjakan sendiri. Tes ini bukan assessment kelas dari guru.",
     "The placement test finds your English level so that materials and practice fit you. Do it by yourself. It is not a class assessment from your teacher."),
    ([ST], "Internet saya putus saat mengerjakan. Apakah jawabannya hilang?", "My internet dropped during a test. Are my answers lost?",
     "Di assessment dari guru, jawaban disimpan otomatis dan tetap ada di perangkat saat internet putus. Jangan tutup halamannya; jawaban dikirim begitu internet kembali. Waktu tetap berjalan. Tes awal dan latihan bisa dilanjutkan dalam 24 jam.",
     "In an assessment from your teacher, answers are saved automatically and stay on your device while you are offline. Keep the page open; they are sent once the internet is back. The timer keeps running. Placement tests and practice can be continued within 24 hours."),
    ([ST], "Kenapa saya tidak bisa mengerjakan soal rekaman suara?", "Why can't I do voice recording questions?",
     "Soal rekaman memerlukan persetujuan orang tua dan izin mikrofon di browser. Minta orang tuamu menyetujuinya di menu Anak saya, lalu izinkan mikrofon saat browser bertanya.",
     "Recording questions need your parent's consent and microphone access in the browser. Ask your parent to agree in My children, then allow the microphone when the browser asks."),
    ([ST], "Apakah tenggat materi bisa diganti?", "Can I change a material's deadline?",
     "Bisa, satu kali. Buka Belajar, lalu tekan Ganti jadwal di materinya. Materi yang lewat tenggat tetap bisa dikerjakan, tetapi dicatat terlambat.",
     "Yes, once. Open Learning and press Reschedule on the material. Overdue material can still be done, but it is recorded as late."),

    ([PA], "Kenapa saya diminta memberi persetujuan?", "Why am I asked for consent?",
     "Persetujuan diperlukan untuk menyimpan essay dan rekaman suara anak serta memakai penilaian otomatis. Tanpa persetujuan, anak tetap bisa belajar, tetapi tidak bisa mengerjakan soal rekaman. Persetujuan bisa dicabut kapan saja di menu Anak saya.",
     "Consent is needed to keep your child's essays and voice recordings and to use automatic scoring. Without it your child can still learn, but cannot do recording questions. You can withdraw it at any time in My children."),
    ([PA], "Bagaimana membayar tagihan?", "How do I pay an invoice?",
     "Buka Tagihan, lalu tekan ikon mata pada tagihannya. Transfer ke rekening yang tertera dan tulis kode tagihannya di berita transfer. Statusnya menjadi Lunas setelah Super Admin mencatat pembayaranmu.",
     "Open Invoices and press the eye icon on the invoice. Transfer to the account shown and write the invoice code in the transfer note. The status becomes Paid after the Super Admin records your payment."),
    ([PA], "Anak saya tidak muncul di menu Anak saya. Kenapa?", "My child is missing from My children. Why?",
     "Akunmu belum dihubungkan ke akun anak. Minta Admin Sekolah menghubungkannya.",
     "Your account is not linked to your child's account yet. Ask the School Admin to link them."),

    ([TE], "Bagaimana membantu siswa yang lupa password?", "How do I help a student who forgot their password?",
     "Buka Beranda, cari nama siswanya, lalu tekan Buat kode. Bacakan kodenya langsung ke siswa. Kode berlaku 1 jam, sekali pakai, dan hanya tampil sekali.",
     "Open Home, find the student and press Create code. Read the code out to the student. It lasts 1 hour, works once and is shown only once."),
    ([TE], "Kenapa saya tidak bisa menambah materi sendiri?", "Why can't I add my own materials?",
     "Sekolah belum mengizinkan guru membuat materi. Admin Sekolah bisa mengubahnya di Sekolah, lewat ikon Pengaturan. Kamu tetap bisa memberi materi dari Perpustakaan.",
     "Your school does not allow teacher materials yet. The School Admin can change this in Schools, using the Settings icon. You can still assign materials from the Library."),
    ([TE], "Siapa yang menentukan nilai essay dan rekaman?", "Who decides essay and recording scores?",
     "Guru. Usulan nilai otomatis, bila ada, hanya membantu. Nilai yang kamu simpan di Penilaian adalah nilai yang berlaku.",
     "The teacher. An automatic proposal, if there is one, is only a help. The score you save in Scoring is the one that counts."),

    ([AD], "Password sementara user hilang sebelum dicatat. Bagaimana?", "I lost a user's temporary password. What now?",
     "Password sementara hanya tampil sekali. Buka User, tekan ikon Ubah pada user itu, lalu tekan Password sementara baru. Password lamanya tidak berlaku lagi.",
     "Temporary passwords are shown only once. Open Users, press the Edit icon for that user, then press New temporary password. The old password stops working."),
    ([AD], "Bagaimana memasukkan banyak user sekaligus?", "How do I add many users at once?",
     "Buka User, tekan Import dari Excel. Kolomnya: nama, role, email, dan hp. Baris yang benar tetap dibuat, dan baris yang salah dilaporkan.",
     "Open Users and press Import from Excel. The columns are nama, role, email and hp. Correct rows are created and wrong rows are reported."),
    ([AD], "Kenapa tombol Hapus tidak ada pada sebagian data?", "Why do some rows have no Delete button?",
     "Data yang sudah dipakai tidak bisa dihapus supaya riwayatnya tetap ada. Tekan ikon Nonaktifkan.",
     "Data that is already in use cannot be deleted, so its history is kept. Press the Deactivate icon instead."),

    ([PR], "Apa saja yang perlu saya setujui?", "What do I need to approve?",
     "Lisensi yang diajukan Admin Sekolah, di Katalog bagian Lisensi, serta materi dan soal buatan guru yang diajukan, di Materi dan Bank soal.",
     "Licences requested by the School Admin, in the Licences tab of the Catalog, and materials and questions submitted by teachers, in Materials and Question bank."),
    ([FA], "Bagaimana membandingkan sekolah-sekolah saya?", "How do I compare my schools?",
     "Buka Laporan, tab Perbandingan sekolah. Pilih bulan atau tahunnya, lalu unduh sebagai Excel atau PDF bila perlu.",
     "Open Reports, School comparison tab. Choose the month or year, and download it as Excel or PDF if you need to."),
    ([FA], "Bagaimana memindahkan sekolah ke yayasan lain?", "How do I move a school to another foundation?",
     "Buka Pindah yayasan, tekan Tambah, lalu pilih sekolah dan kode yayasan tujuan. Sekolah berpindah setelah yayasan asal dan tujuan sama-sama setuju.",
     "Open Foundation transfers, press Add, then choose the school and the new foundation's code. The school moves once both foundations agree."),
    ([AD, PR, FA], "Apa yang terjadi bila tagihan terlambat dibayar?", "What happens if an invoice is paid late?",
     "Terlambat 7 hari: tidak bisa menambah atau menghapus data. 8 sampai 13 hari: hanya menu tagihan yang terbuka. 14 hari: akses berhenti. Data tidak dihapus, dan akses kembali begitu tagihan lunas.",
     "7 days late: data cannot be added or deleted. 8 to 13 days: only the invoice menus stay open. 14 days: access stops. No data is deleted, and access returns once the invoice is paid."),

    ([PM], "Kenapa materi saya belum bisa diajukan?", "Why can't I submit my material yet?",
     "Profil Pembuat Materi harus disetujui Super Admin dulu. Lengkapi nama, jenis, dan rekening di menu Pembuat Materi, lalu tunggu statusnya menjadi Disetujui.",
     "The Super Admin must approve your creator profile first. Complete your name, type and bank details in Material creators, then wait until the status is Approved."),
    ([PM], "Kapan penghasilan saya bisa dicairkan?", "When can my earnings be paid out?",
     "Setelah siswa yang memakai materimu membayar tagihannya. Lihat jumlahnya di Biaya & komisi, pada kotak Siap dicairkan.",
     "After the students who use your material have paid their invoices. See the amount in Fees & commission."),

    ([SA], "Bagaimana mengelola isi menu Tanya Jawab?", "How do I manage the Q&A menu?",
     "Tekan Tambah untuk menulis pertanyaan umum dan pilih role yang boleh melihatnya. Pertanyaan pengguna ada di tab Pertanyaan masuk. Setelah menjawab, tekan Jadikan pertanyaan umum bila jawabannya berguna untuk orang lain.",
     "Press Add to write a common question and choose which roles can see it. Users' questions are in the Incoming questions tab. After answering, press Make it a common question if the answer would help others."),
    ([SA], "Kenapa nama pengguna tampil sebagai User-xxxx?", "Why are users shown as User-xxxx?",
     "Super Admin tidak melihat nama, email, dan nomor HP pengguna sekolah, untuk melindungi data pribadi. Role dan sekolahnya tetap terlihat.",
     "Super Admins do not see school users' names, emails or phone numbers, to protect personal data. Their role and school are still shown."),
]


def upgrade():
    faqs = op.create_table('faqs',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('roles', postgresql.JSONB(astext_type=sa.Text()), server_default=sa.text("'[]'"), nullable=False),
        sa.Column('question_id', sa.String(length=300), nullable=False),
        sa.Column('question_en', sa.String(length=300), nullable=True),
        sa.Column('answer_id', sa.Text(), nullable=False),
        sa.Column('answer_en', sa.Text(), nullable=True),
        sa.Column('position', sa.Integer(), server_default=sa.text('100'), nullable=False),
        sa.Column('published', sa.Boolean(), server_default=sa.text('true'), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('created_by', sa.Uuid(), nullable=True),
        sa.Column('updated_at', sa.DateTime(timezone=True), server_default=sa.text('now()'), nullable=False),
        sa.Column('updated_by', sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(['created_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['updated_by'], ['users.id'], ondelete='SET NULL'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_table('help_questions',
        sa.Column('id', sa.Uuid(), nullable=False),
        sa.Column('user_id', sa.Uuid(), nullable=False),
        sa.Column('school_id', sa.Uuid(), nullable=True),
        sa.Column('role', sa.String(length=20), nullable=False),
        sa.Column('question', sa.Text(), nullable=False),
        sa.Column('created_at', sa.DateTime(timezone=True), nullable=False),
        sa.Column('answer', sa.Text(), nullable=True),
        sa.Column('answered_at', sa.DateTime(timezone=True), nullable=True),
        sa.Column('answered_by', sa.Uuid(), nullable=True),
        sa.ForeignKeyConstraint(['answered_by'], ['users.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['school_id'], ['schools.id'], ondelete='SET NULL'),
        sa.ForeignKeyConstraint(['user_id'], ['users.id'], ondelete='CASCADE'),
        sa.PrimaryKeyConstraint('id')
    )
    op.create_index('ix_help_waiting', 'help_questions', ['created_at'], unique=False, postgresql_where=sa.text('answered_at IS NULL'))
    op.create_index(op.f('ix_help_questions_user_id'), 'help_questions', ['user_id'], unique=False)
    op.bulk_insert(faqs, [{'id': uuid.uuid4(), 'roles': roles, 'question_id': ask, 'question_en': ask_en, 'answer_id': reply,
                           'answer_en': reply_en, 'position': n * 10} for n, (roles, ask, ask_en, reply, reply_en) in enumerate(FAQS, 1)])


def downgrade():
    op.drop_table('help_questions')
    op.drop_table('faqs')
