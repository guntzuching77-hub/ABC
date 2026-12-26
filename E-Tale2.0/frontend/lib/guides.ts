/**
 * REL-05: tutorial per role. Nama menu dan tombol harus sama dengan yang tampil di layar.
 * Langkah: [Indonesia, Inggris, gambar]. Gambar ada di public/tutorial dan dibuat ulang dengan uji/gambar.mjs.
 */
type Text = readonly [string, string];
export type Step = readonly [string, string, string?];
export type Guide = { title: Text; page?: string; steps: readonly Step[] };

const SIGN_IN: Guide = { title: ["Masuk dan password", "Signing in and passwords"], steps: [
  ["Masuk dengan email atau nomor HP. Password sementara wajib diganti saat pertama masuk.", "Sign in with your email or phone number. A temporary password must be changed the first time.", "umum-masuk"],
  ["Lupa password: tekan Lupa password? di halaman masuk, lalu pilih sesuai akunmu.", "Forgot your password: press Forgot password? on the sign-in page, then choose your account type.", "umum-lupa"],
  ["Di komputer bersama, selalu tekan Keluar setelah selesai.", "On a shared computer, always press Sign out when you finish."]] };
const NOTICES: Guide = { title: ["Pemberitahuan", "Notifications"], page: "/notifications", steps: [
  ["Tekan ikon lonceng di kanan atas. Angka merah adalah jumlah yang belum dibaca. Tekan satu pemberitahuan untuk membuka halamannya.", "Press the bell icon at the top right. The red number counts unread notifications. Press one to open its page.", "umum-lonceng"],
  ["Di bagian bawah halaman itu, pilih apakah pemberitahuan juga dikirim lewat email atau WhatsApp.", "At the bottom of that page, choose whether notifications are also sent by email or WhatsApp.", "umum-saluran"]] };
const ASKING: Guide = { title: ["Bertanya lewat Tanya Jawab", "Asking through Q&A"], page: "/qna", steps: [
  ["Buka Tanya Jawab (Q&A), lalu tekan pertanyaannya untuk membaca jawaban. Pakai kotak cari bila daftarnya panjang.", "Open Q&A and press a question to read its answer. Use the search box if the list is long.", "umum-tanya"],
  ["Tidak ketemu? Buka tab Pertanyaan saya, tulis pertanyaanmu, lalu tekan Kirim. Jawabannya tampil di tab yang sama.", "Not there? Open the My questions tab, write your question and press Send. The answer appears in the same tab.", "umum-kirim"]] };
const SHARED = [NOTICES, ASKING, SIGN_IN] as const;

export const GUIDES: Record<string, readonly Guide[]> = {
  student: [
    { title: ["Mulai belajar", "Start learning"], page: "/my-learning", steps: [
      ["Buka Belajar dan isi tujuan belajarmu, lalu tekan Simpan. Tujuan hanya memengaruhi tema, bukan level.", "Open Learning, fill in your learning goals and press Save. Goals affect themes only, not your level.", "siswa-tujuan"],
      ["Pilih satu skill, lalu tekan Mulai tes awal. Tes ini menentukan levelmu, jadi kerjakan sendiri.", "Choose a skill and press Start placement test. It sets your level, so do it by yourself.", "siswa-tes-awal"],
      ["Kalau harus berhenti, tekan Tutup. Kamu bisa melanjutkan dalam 24 jam.", "If you have to stop, press Close. You can continue within 24 hours."]] },
    { title: ["Mengerjakan materi", "Doing materials"], page: "/my-learning", steps: [
      ["Materi dari guru dan materi untukmu ada di Yang harus dikerjakan. Tekan Buka materi.", "Materials from your teacher and materials for you are under To do. Press Open material.", "siswa-tugas"],
      ["Pelajari sampai akhir, lalu tekan Selesai dipelajari.", "Study it to the end, then press Mark as completed.", "siswa-materi"],
      ["Perlu waktu lagi? Tekan Ganti jadwal. Ini hanya bisa satu kali. Setelah lewat tenggat, materi masih bisa dikerjakan tetapi dicatat terlambat.", "Need more time? Press Reschedule. This works only once. After the deadline you can still do it, but it is recorded as late."]] },
    { title: ["Latihan", "Practice"], page: "/my-learning", steps: [
      ["Setelah tes awal selesai, tombolnya berubah menjadi Latihan.", "Once the placement test is done, the button changes to Practice.", "siswa-latihan"],
      ["Jawab, lalu tekan Kirim jawaban. Kalau bingung, tekan Beri petunjuk.", "Answer, then press Send answer. If you are unsure, press Give me a hint.", "siswa-soal"],
      ["Jawaban yang benar langsung tampil. Tekan Soal berikutnya untuk lanjut.", "The correct answer is shown right away. Press Next question to go on.", "siswa-hasil-soal"]] },
    { title: ["Peta belajar", "Learning map"], page: "/learning-map", steps: [
      ["Peta belajar menunjukkan bagian yang sudah dikuasai dan langkah berikutnya. Tekan tombolnya untuk langsung mengerjakan.", "The learning map shows what you have mastered and your next step. Press the button to start right away.", "siswa-peta"],
      ["Tab Perkembangan berisi hasil tes. Tab Pencapaian berisi tanda yang sudah kamu dapat.", "The Progress tab has your results. The Achievements tab has the badges you have earned.", "siswa-pencapaian"]] },
    { title: ["Assessment dari guru", "Assessments from your teacher"], page: "/tests", steps: [
      ["Buka Assessment saya, lalu tekan Mulai.", "Open My assessments and press Start.", "siswa-assessment"],
      ["Tiap bagian punya waktu sendiri. Tekan Mulai bagian ini kalau sudah siap.", "Each section has its own time limit. Press Start this section when you are ready.", "siswa-bagian"],
      ["Sisa waktu ada di atas. Jawaban tersimpan otomatis. Kalau internet putus, jangan tutup halamannya.", "The time left is at the top. Answers are saved automatically. If the internet drops, do not close the page.", "siswa-ujian"],
      ["Soal rekaman memerlukan izin mikrofon dan persetujuan orang tua.", "Recording questions need microphone access and your parent's consent."]] },
    { title: ["Pesan dari guru", "Messages from your teacher"], page: "/messages", steps: [
      ["Buka Pesan untuk membaca pesan guru.", "Open Messages to read your teacher's messages.", "siswa-pesan"]] },
    ...SHARED],
  parent: [
    { title: ["Memberi persetujuan", "Giving consent"], page: "/children", steps: [
      ["Buka Anak saya, baca teks izinnya, lalu tekan Saya setuju. Tanpa persetujuan, anak tidak bisa mengerjakan soal rekaman suara.", "Open My children, read the consent text and press I agree. Without consent, your child cannot do voice recording questions.", "ortu-izin"],
      ["Persetujuan bisa dicabut kapan saja di halaman yang sama.", "You can withdraw consent at any time on the same page."]] },
    { title: ["Melihat perkembangan anak", "Following your child's progress"], page: "/children", steps: [
      ["Di Anak saya, tekan Lihat perkembangan untuk materi, hasil, dan peta belajar.", "In My children, press See progress for materials, results and the learning map.", "ortu-perkembangan"],
      ["Isi soal dan jawabannya tidak ditampilkan. Tanyakan ke guru bila perlu.", "Questions and answers are not shown. Ask the teacher if you need them."]] },
    { title: ["Tagihan", "Invoices"], page: "/invoices", steps: [
      ["Buka Tagihan untuk melihat jumlah dan jatuh tempo. Tekan ikon mata untuk rinciannya.", "Open Invoices to see the amount and due date. Press the eye icon for details.", "ortu-tagihan"],
      ["Transfer ke rekening yang tertera dan tulis kode tagihannya di berita transfer. Status menjadi Lunas setelah pembayarannya dicatat.", "Transfer to the account shown and write the invoice code in the transfer note. The status becomes Paid once the payment is recorded.", "ortu-rincian"]] },
    ...SHARED],
  teacher: [
    { title: ["Memantau siswa", "Monitoring students"], page: "/teaching", steps: [
      ["Buka Pantauan siswa dan pilih kelas. Tekan ikon grafik untuk melihat perkembangan satu siswa.", "Open Student monitoring and choose a class. Press the chart icon to see one student's progress.", "guru-pantauan"],
      ["Di halaman siswa, tekan Rekomendasikan materi untuk menyarankan materi tambahan. Alasannya wajib diisi.", "On the student's page, press Recommend material to suggest extra material. A reason is required.", "guru-siswa"],
      ["Level dan status ditentukan mesin. Riwayat keputusan mesin di bagian bawah menjelaskan alasannya.", "The engine sets levels and statuses. The engine decision history at the bottom explains why."]] },
    { title: ["Memberi materi", "Assigning materials"], page: "/tasks", steps: [
      ["Buka Tugas materi, lalu tekan Tambah. Kolom Selesai menunjukkan berapa siswa yang sudah mengerjakan.", "Open Assigned materials and press Add. The Completed column shows how many students are done.", "guru-tugas"],
      ["Pilih kelas atau siswa, materi, dan tenggatnya, lalu tekan Kirim. Materi yang bisa dipilih adalah yang ada di Perpustakaan sekolah.", "Choose the class or students, the material and the deadline, then press Send. You can choose materials from your school's Library.", "guru-beri-materi"]] },
    { title: ["Mengirim pesan", "Sending messages"], page: "/messages", steps: [
      ["Buka Pesan, tekan Kirim pesan, lalu tulis ke satu kelas atau beberapa siswa. Jumlah yang sudah membaca tampil di daftar.", "Open Messages, press Send message, then write to a class or selected students. The list shows how many have read it.", "guru-pesan"]] },
    { title: ["Membuat soal", "Creating questions"], page: "/questions", steps: [
      ["Buka Bank soal, lalu tekan Tambah.", "Open the Question bank and press Add.", "guru-bank-soal"],
      ["Pilih jenis, skill, dan tujuan belajar, tulis soal dan jawabannya, lalu simpan.", "Choose the type, skill and learning objective, write the question and its answer, then save.", "guru-soal"],
      ["Ajukan soalnya. Soal bisa dipakai setelah disetujui Kepala Sekolah.", "Submit the question. It can be used once the Principal approves it."]] },
    { title: ["Membuat assessment", "Creating an assessment"], page: "/assessments", steps: [
      ["Buka Assessment, tekan Tambah, lalu isi judul, kelas, dan bagiannya. Soal dipilih otomatis dari bank soal.", "Open Assessments, press Add, then fill in the title, classes and sections. Questions are picked from the bank automatically.", "guru-assessment-baru"],
      ["Tekan ikon Buka untuk siswa supaya bisa dikerjakan. Ikon grafik menampilkan hasilnya.", "Press the Open for students icon so students can take it. The chart icon shows the results.", "guru-assessment"],
      ["Di hasil, tekan ikon mata untuk melihat jawaban satu siswa.", "In the results, press the eye icon to see one student's answers.", "guru-hasil"]] },
    { title: ["Menilai essay dan rekaman", "Scoring essays and recordings"], page: "/reviews", steps: [
      ["Buka Penilaian, lalu tekan ikon pensil pada jawaban yang menunggu.", "Open Scoring and press the pencil icon on a waiting answer.", "guru-penilaian"],
      ["Beri nilai tiap dimensi menurut rubric, tulis masukan, lalu tekan Simpan nilai.", "Score each rubric dimension, write feedback, then press Save score.", "guru-menilai"],
      ["Bila ada usulan nilai otomatis, nilai dulu sendiri. Nilai yang berlaku adalah nilai yang kamu simpan.", "If there is an automatic proposal, score the answer yourself first. The score you save is the one that counts."]] },
    { title: ["Laporan", "Reports"], page: "/reports", steps: [
      ["Buka Laporan, pilih bulan atau tahun. Tekan Unduh Excel atau Unduh PDF untuk menyimpannya.", "Open Reports and choose a month or year. Press Download Excel or Download PDF to save it.", "guru-laporan"]] },
    { title: ["Siswa lupa password", "A student forgot their password"], page: "/", steps: [
      ["Di Beranda, cari nama siswanya, lalu tekan Buat kode.", "On Home, find the student and press Create code.", "guru-reset"],
      ["Bacakan kodenya langsung ke siswa. Kode berlaku 1 jam dan tidak ditampilkan lagi.", "Read the code out to the student. It lasts 1 hour and is not shown again.", "guru-kode"]] },
    ...SHARED],
  school_admin: [
    { title: ["Menyiapkan sekolah", "Setting up the school"], page: "/schools", steps: [
      ["Buka Sekolah. Ikon pensil untuk data dan tampilan sekolah, ikon roda gigi untuk pengaturannya.", "Open Schools. The pencil icon is for the school's details and appearance, the gear icon for its settings.", "admin-sekolah"],
      ["Di Pengaturan, tentukan apakah guru boleh membuat materi dan berapa kali assessment boleh diulang.", "In Settings, choose whether teachers may create materials and how often an assessment may be repeated.", "admin-pengaturan"]] },
    { title: ["Menambah user", "Adding users"], page: "/users", steps: [
      ["Buka User. Tekan Tambah untuk satu orang, atau Import dari Excel untuk banyak orang sekaligus.", "Open Users. Press Add for one person, or Import from Excel for many at once.", "admin-user"],
      ["Isi nama, role, dan email atau nomor HP, lalu simpan. Password sementara hanya tampil sekali, jadi catat dulu.", "Fill in the name, role and email or phone number, then save. The temporary password is shown only once, so note it down.", "admin-user-baru"],
      ["Hubungkan orang tua ke anaknya: tekan ikon pensil pada akun orang tua, cari Nama anak, lalu tekan Hubungkan anak.", "Link parents to children: press the pencil icon on the parent's account, search the Child's name, then press Link a child.", "admin-hubungkan"]] },
    { title: ["Membuat kelas", "Creating classes"], page: "/classes", steps: [
      ["Buka Kelas, lalu tekan Tambah. Kenaikan kelas dipakai di akhir tahun ajaran.", "Open Classes and press Add. The promotion button is for the end of the school year.", "admin-kelas"],
      ["Tekan ikon Atur anggota untuk memasukkan guru dan siswa.", "Press the Manage members icon to add teachers and students.", "admin-anggota"]] },
    { title: ["Materi untuk sekolah", "Materials for the school"], page: "/catalog", steps: [
      ["Buka Katalog, lalu tekan Ajukan lisensi pada produk yang dipilih.", "Open the Catalog and press Request licence on the product you want.", "admin-katalog"],
      ["Kepala Sekolah menyetujuinya di tab Lisensi. Setelah itu materinya tampil di Perpustakaan.", "The Principal approves it in the Licences tab. The materials then appear in the Library."]] },
    { title: ["Langganan dan laporan", "Subscription and reports"], page: "/subscriptions", steps: [
      ["Langganan menampilkan jumlah user yang dihitung. Tekan ikon mata untuk rinciannya.", "Subscriptions shows how many users are counted. Press the eye icon for details.", "admin-langganan"],
      ["Tagihan menampilkan yang harus dibayar dan jatuh temponya.", "Invoices shows what must be paid and when.", "admin-tagihan"],
      ["Buka Laporan. Tab Belajar berisi nilai kelas, tab Operasional berisi user aktif dan pembayaran siswa.", "Open Reports. The Learning tab has class scores, the Operations tab covers active users and student payments.", "admin-operasional"]] },
    ...SHARED],
  principal: [
    { title: ["Memantau sekolah", "Monitoring the school"], page: "/reports", steps: [
      ["Buka Laporan, pilih bulan atau tahun. Tab Belajar berisi kelas, siswa, aktivitas guru, dan pemakaian materi.", "Open Reports and choose a month or year. The Learning tab covers classes, students, teacher activity and material usage.", "kepsek-laporan"],
      ["Tab Operasional berisi user aktif dan keuangan. Tekan Unduh Excel atau Unduh PDF untuk menyimpannya.", "The Operations tab covers active users and finance. Press Download Excel or Download PDF to save it.", "kepsek-operasional"],
      ["Pantauan siswa menampilkan semua kelas. Tekan ikon grafik untuk melihat satu siswa.", "Student monitoring shows every class. Press the chart icon to see one student.", "kepsek-pantauan"]] },
    { title: ["Menyetujui lisensi materi", "Approving material licences"], page: "/catalog", steps: [
      ["Buka Katalog, lalu tab Lisensi. Periksa harga dan kontraknya, lalu tekan ikon centang untuk menyetujui atau silang untuk menolak.", "Open the Catalog, then the Licences tab. Check the price and contract, then press the tick icon to approve or the cross to reject.", "kepsek-lisensi"]] },
    { title: ["Memeriksa soal guru", "Reviewing teachers' questions"], page: "/questions", steps: [
      ["Buka Bank soal dan saring status Menunggu diperiksa. Tekan ikon mata untuk membaca, lalu setujui atau tolak dengan alasan.", "Open the Question bank and filter by Awaiting review. Press the eye icon to read it, then approve it or reject it with a reason.", "kepsek-soal"],
      ["Materi buatan guru diperiksa dengan cara yang sama di menu Materi.", "Teachers' materials are reviewed the same way in Materials."]] },
    ...SHARED],
  foundation: [
    { title: ["Melihat semua sekolah", "Seeing all schools"], page: "/", steps: [
      ["Beranda menampilkan jumlah sekolah, user, dan kelas di yayasanmu.", "Home shows the number of schools, users and classes in your foundation.", "yayasan-beranda"],
      ["Buka Laporan, tab Perbandingan sekolah, untuk membandingkan nilai, user aktif, dan keuangan.", "Open Reports, School comparison tab, to compare scores, active users and finance.", "yayasan-laporan"],
      ["Di tab Belajar, pilih satu sekolah untuk melihat kelas dan siswanya.", "In the Learning tab, choose one school to see its classes and students.", "yayasan-belajar"]] },
    { title: ["Langganan dan tagihan", "Subscription and invoices"], page: "/subscriptions", steps: [
      ["Langganan menampilkan pemakaian akun dan tunggakan. Aturan keterlambatan bayar ada di bagian bawah.", "Subscriptions shows account usage and arrears. The late payment rules are at the bottom.", "yayasan-langganan"],
      ["Buka Tagihan, lalu tekan ikon mata untuk rincian dan rekening tujuannya.", "Open Invoices and press the eye icon for details and the account to pay.", "yayasan-tagihan"]] },
    { title: ["Berbagi materi dan pindah yayasan", "Sharing materials and moving schools"], page: "/transfers", steps: [
      ["Berbagi materi antarsekolah dimulai Admin Sekolah dari menu Materi. Statusnya terlihat di Berbagi materi.", "A School Admin starts sharing materials between schools from Materials. Follow the status in Shared materials."],
      ["Untuk memindahkan sekolah, buka Pindah yayasan, tekan Tambah, lalu pilih sekolah dan tulis kode yayasan tujuan. Kedua yayasan harus setuju.", "To move a school, open Foundation transfers, press Add, then choose the school and enter the new foundation's code. Both foundations must agree.", "yayasan-pindah"]] },
    ...SHARED],
  material_creator: [
    { title: ["Melengkapi profil", "Completing your profile"], page: "/creators", steps: [
      ["Buka Pembuat Materi, isi nama, jenis, dan rekening, lalu tekan Simpan. Materi bisa diajukan setelah statusnya Disetujui.", "Open Material creators, fill in your name, type and bank details, then press Save. You can submit materials once the status is Approved.", "pembuat-profil"]] },
    { title: ["Menerbitkan materi", "Publishing materials"], page: "/materials", steps: [
      ["Buka Materi, lalu tekan Tambah.", "Open Materials and press Add.", "pembuat-materi"],
      ["Isi judul, tag, dan harga, lalu susun isinya: teks, gambar, audio, atau video. Tekan Simpan draf.", "Fill in the title, tags and price, then build the content: text, images, audio or video. Press Save draft.", "pembuat-tulis"],
      ["Tekan ikon Ajukan. Bila ditolak, alasannya tampil di materi itu.", "Press the Submit icon. If it is rejected, the reason is shown on the material.", "pembuat-ajukan"],
      ["Mengubah materi yang sudah terbit membuat versi baru yang perlu disetujui lagi.", "Editing a published material creates a new version that needs approval again."]] },
    { title: ["Penghasilan", "Earnings"], page: "/fees", steps: [
      ["Buka Biaya & komisi. Penghasilan dihitung dari siswa yang memakai materimu, dan bisa dicairkan setelah siswa membayar.", "Open Fees & commission. Earnings come from students who use your materials, and can be paid out once students have paid.", "pembuat-penghasilan"]] },
    ...SHARED],
  super_admin: [
    { title: ["Menyiapkan yayasan dan sekolah", "Setting up foundations and schools"], page: "/foundations", steps: [
      ["Buka Yayasan, tekan Tambah, lalu isi datanya. Sekolah yang berdiri sendiri tidak memerlukan yayasan.", "Open Foundations, press Add and fill in the details. An independent school needs no foundation.", "super-yayasan"],
      ["Buka Sekolah, tekan Tambah, lalu pilih yayasannya.", "Open Schools, press Add, then choose its foundation.", "super-sekolah"],
      ["Buka User dan tambahkan Admin Sekolah. Admin itulah yang mengisi guru, siswa, dan orang tua.", "Open Users and add a School Admin. That admin then adds teachers, students and parents.", "super-user"]] },
    { title: ["Paket, langganan, dan tagihan", "Plans, subscriptions and invoices"], page: "/plans", steps: [
      ["Buat paket, tarif, dan promo di Paket & tarif. Isi juga rekening penerima di tab Rekening.", "Create plans, prices and promotions in Plans & prices. Also fill in the receiving account in the Bank account tab.", "super-paket"],
      ["Buka Langganan, tekan Tambah, lalu pilih yayasan atau sekolah dan paketnya.", "Open Subscriptions, press Add, then choose the foundation or school and its plan.", "super-langganan"],
      ["Tiap awal bulan, buka Tagihan, tekan Terbitkan tagihan, lalu Periksa dulu. Kalau sudah benar, tekan Terbitkan sekarang.", "At the start of each month, open Invoices, press Issue invoices, then Check first. If it is right, press Issue now.", "super-terbitkan"],
      ["Setelah uang masuk, buka tagihannya dan tekan Catat pembayaran.", "When the money arrives, open the invoice and press Record payment.", "super-bayar"]] },
    { title: ["Materi, soal, dan kompetensi", "Materials, questions and competencies"], page: "/tags", steps: [
      ["Kompetensi berisi subkompetensi dan tujuan belajar. Semua materi dan soal menempel ke sana.", "Competencies holds subcompetencies and objectives. Every material and question is attached to one.", "super-kompetensi"],
      ["Materi yang diajukan diperiksa di Materi. Ikon toga menjadikannya materi standar untuk semua sekolah.", "Submitted materials are reviewed in Materials. The cap icon makes one standard for all schools.", "super-materi"],
      ["Buat soal di Bank soal. Tes awal hanya bisa dimulai bila soal terbit untuk skill itu minimal 15 dan tersebar di semua level.", "Create questions in the Question bank. A placement test can start only when that skill has at least 15 published questions spread over all levels.", "super-soal"],
      ["Produk untuk sekolah dibuat di Katalog, tab Produk.", "Products for schools are created in the Catalog, Products tab.", "super-produk"]] },
    { title: ["Mesin adaptif dan rubric", "Adaptive engine and rubrics"], page: "/engine", steps: [
      ["Mesin adaptif berisi parameter dan rubric. Tekan Buat versi baru untuk mengubahnya; alasannya wajib diisi.", "Adaptive engine holds the parameters and rubrics. Press Create a new version to change them; a reason is required.", "super-mesin"],
      ["Setelah ahli bahasa Inggris menyetujui satu versi, tekan Catat pengesahan ahli.", "After an English expert approves a version, press Record expert approval."],
      ["Uji kesepakatan membandingkan nilai otomatis dengan nilai guru. Jangan lepas pengesahan guru sebelum hasilnya memenuhi batas.", "The agreement test compares automatic and teacher scores. Keep teacher confirmation on until the result is within the limit."]] },
    { title: ["Pembuat Materi, komisi, dan pencairan", "Creators, commission and payouts"], page: "/creators", steps: [
      ["Periksa profil Pembuat Materi yang baru di Pembuat Materi, lalu setujui atau tolak.", "Review new creator profiles in Material creators, then approve or reject them.", "super-pembuat"],
      ["Buka Biaya & komisi untuk persentase komisi, pendapatan, dan pencairan. Transfer dilakukan sendiri, lalu ditandai di tab Pencairan.", "Open Fees & commission for rates, earnings and payouts. Make the transfer yourself, then mark it in the Payouts tab.", "super-komisi"]] },
    { title: ["Laporan dan log", "Reports and logs"], page: "/reports", steps: [
      ["Buka Laporan, pilih bulan atau tahun. Tekan Unduh Excel atau Unduh PDF untuk menyimpannya.", "Open Reports and choose a month or year. Press Download Excel or Download PDF to save it.", "super-laporan"],
      ["Log aktivitas mencatat siapa melakukan apa. Super Admin melihat nama samaran, bukan nama asli pengguna.", "The activity log records who did what. Super Admins see masked names, not users' real names.", "super-log"]] },
    { title: ["Mengelola Tanya Jawab", "Managing Q&A"], page: "/qna", steps: [
      ["Pertanyaan pengguna ada di tab Pertanyaan masuk. Tekan ikon kirim untuk menjawab; penanya mendapat pemberitahuan.", "Users' questions are in the Incoming questions tab. Press the send icon to answer; the user is notified.", "super-pertanyaan"],
      ["Di tab Pertanyaan umum, tekan Tambah dan pilih role yang boleh melihatnya. Tekan satu pertanyaan untuk mengubah, menyembunyikan, atau menghapusnya.", "In the Common questions tab, press Add and choose which roles can see it. Press a question to edit, hide or delete it.", "super-umum"]] },
    NOTICES, SIGN_IN],
};
