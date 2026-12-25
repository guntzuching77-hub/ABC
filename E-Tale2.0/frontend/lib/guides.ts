/** REL-05: panduan per role, [Indonesia, Inggris]. Nama menu dan tombol harus sama dengan yang tampil di layar. */
type Text = readonly [string, string];
export type Guide = { title: Text; steps: readonly Text[] };

const NOTICES: Guide = { title: ["Pemberitahuan", "Notifications"], steps: [
  ["Tekan ikon lonceng di kanan atas untuk melihat yang baru.", "Press the bell icon at the top right to see what is new."],
  ["Di bagian bawah halaman itu, pilih apakah pemberitahuan juga dikirim lewat email atau WhatsApp.", "At the bottom of that page, choose whether notifications are also sent by email or WhatsApp."]] };
const SIGN_IN: Guide = { title: ["Masuk dan password", "Signing in and passwords"], steps: [
  ["Masuk dengan email atau nomor HP. Password sementara wajib diganti saat pertama masuk.", "Sign in with your email or phone number. A temporary password must be changed the first time."],
  ["Lupa password: tekan Lupa password di halaman masuk dan ikuti langkahnya.", "Forgot your password: press Forgot password on the sign-in page and follow the steps."],
  ["Di komputer bersama, selalu tekan Keluar setelah selesai.", "On a shared computer, always press Sign out when you finish."]] };
const REPORTS: Text = ["Buka Laporan, pilih bulan atau tahun. Tekan Unduh Excel atau Unduh PDF untuk menyimpannya.", "Open Reports and choose a month or year. Press Download Excel or Download PDF to save it."];

export const GUIDES: Record<string, readonly Guide[]> = {
  student: [
    { title: ["Mulai belajar", "Start learning"], steps: [
      ["Buka Belajar dan isi tujuan belajarmu.", "Open Learning and fill in your learning goals."],
      ["Pilih satu skill, lalu tekan Mulai tes awal. Tes ini menentukan levelmu, jadi kerjakan sendiri.", "Choose a skill and press Start placement test. It sets your level, so do it by yourself."],
      ["Kalau harus berhenti, tekan Tutup. Kamu bisa melanjutkan dalam 24 jam.", "If you have to stop, press Close. You can continue within 24 hours."]] },
    { title: ["Mengerjakan materi dan latihan", "Doing materials and practice"], steps: [
      ["Materi dari guru dan materi untukmu ada di Yang harus dikerjakan.", "Materials from your teacher and materials for you are under To do."],
      ["Tekan Buka materi, pelajari, lalu tekan Selesai dipelajari.", "Press Open material, study it, then press Mark as completed."],
      ["Di latihan, jawaban yang benar langsung tampil. Petunjuk boleh dipakai.", "In practice, the correct answer is shown right away. You may use hints."],
      ["Jadwal hanya bisa diganti satu kali. Setelah lewat tenggat, materi masih bisa dikerjakan tetapi dicatat terlambat.", "You can reschedule only once. After the deadline you can still do it, but it is recorded as late."]] },
    { title: ["Peta belajar", "Learning map"], steps: [
      ["Peta belajar menunjukkan bagian yang sudah dikuasai dan langkah berikutnya.", "The learning map shows what you have mastered and your next step."],
      ["Tab Perkembangan berisi hasil tes. Tab Pencapaian berisi tanda yang sudah kamu dapat.", "The Progress tab has your results. The Achievements tab has the badges you have earned."]] },
    { title: ["Assessment dari guru", "Assessments from your teacher"], steps: [
      ["Buka Assessment saya, lalu tekan mulai. Tiap bagian punya waktu sendiri.", "Open My assessments and press start. Each section has its own time limit."],
      ["Jawaban tersimpan otomatis. Kalau internet putus, jangan tutup halamannya.", "Answers are saved automatically. If the internet drops, do not close the page."],
      ["Soal rekaman memerlukan izin mikrofon dan persetujuan orang tua.", "Recording questions need microphone access and your parent's consent."]] },
    NOTICES, SIGN_IN],
  parent: [
    { title: ["Memberi persetujuan", "Giving consent"], steps: [
      ["Buka Anak saya, baca teks izinnya, lalu tekan Saya setuju. Tanpa persetujuan, anak tidak bisa mengerjakan soal rekaman suara.", "Open My children, read the consent text and press I agree. Without consent, your child cannot do voice recording questions."],
      ["Persetujuan bisa dicabut kapan saja di halaman yang sama.", "You can withdraw consent at any time on the same page."]] },
    { title: ["Melihat perkembangan anak", "Following your child's progress"], steps: [
      ["Di Anak saya, tekan Lihat perkembangan untuk materi, hasil, dan peta belajar.", "In My children, press See progress for materials, results and the learning map."],
      ["Isi soal dan jawabannya tidak ditampilkan. Tanyakan ke guru bila perlu.", "Questions and answers are not shown. Ask the teacher if you need them."]] },
    { title: ["Tagihan", "Invoices"], steps: [
      ["Buka Tagihan untuk melihat jumlah dan jatuh tempo. Bayar lewat transfer, lalu unggah buktinya.", "Open Invoices to see the amount and due date. Pay by transfer, then upload the proof."]] },
    NOTICES, SIGN_IN],
  teacher: [
    { title: ["Memantau siswa", "Monitoring students"], steps: [
      ["Buka Pantauan siswa dan pilih kelas. Tekan ikon grafik untuk melihat perkembangan satu siswa.", "Open Student monitoring and choose a class. Press the chart icon to see one student's progress."],
      ["Level dan status ditentukan mesin. Riwayat keputusan mesin menjelaskan alasannya.", "The engine sets levels and statuses. The engine decision history explains why."],
      ["Tekan Rekomendasikan materi untuk menyarankan materi tambahan. Alasannya wajib diisi.", "Press Recommend material to suggest extra material. A reason is required."]] },
    { title: ["Memberi materi dan pesan", "Assigning materials and messages"], steps: [
      ["Buka Tugas materi, tekan Tambah, pilih kelas atau siswa, materi, dan tenggatnya.", "Open Assigned materials, press Add, and choose the class or students, the material and the deadline."],
      ["Materi yang bisa dipilih adalah yang ada di Perpustakaan sekolah.", "You can choose materials from your school's Library."],
      ["Buka Pesan untuk menulis ke satu kelas atau beberapa siswa.", "Open Messages to write to a class or to selected students."]] },
    { title: ["Assessment dan bank soal", "Assessments and question bank"], steps: [
      ["Buat soal di Bank soal, lalu terbitkan.", "Create questions in the Question bank, then publish them."],
      ["Di Assessment, pilih kelas dan bagiannya. Soal dipilih otomatis dari bank soal. Buka assessment supaya siswa bisa mengerjakan.", "In Assessments, choose the classes and sections. Questions are picked from the bank automatically. Open the assessment so students can take it."]] },
    { title: ["Menilai essay dan rekaman", "Scoring essays and recordings"], steps: [
      ["Buka Penilaian. Beri nilai tiap dimensi menurut rubric, tulis masukan, lalu tekan Simpan nilai.", "Open Scoring. Score each rubric dimension, write feedback, then press Save score."],
      ["Bila ada usulan nilai otomatis, nilai dulu sendiri. Nilai yang berlaku adalah nilai yang kamu simpan.", "If there is an automatic proposal, score the answer yourself first. The score you save is the one that counts."]] },
    { title: ["Laporan dan bantuan masuk", "Reports and sign-in help"], steps: [REPORTS,
      ["Siswa lupa password: di Beranda, cari namanya, tekan Buat kode, lalu bacakan kodenya.", "A student forgot their password: on Home, find the name, press Create code and read the code out."]] },
    NOTICES, SIGN_IN],
  school_admin: [
    { title: ["Menyiapkan sekolah", "Setting up the school"], steps: [
      ["Buka Sekolah untuk melengkapi data dan tampilan sekolah.", "Open Schools to complete the school's details and appearance."],
      ["Buka User untuk menambah guru, siswa, dan orang tua, satu per satu atau dari Excel. Password sementara hanya tampil sekali.", "Open Users to add teachers, students and parents, one by one or from Excel. Temporary passwords are shown only once."],
      ["Buka Kelas untuk membuat kelas dan memasukkan guru dan siswa. Hubungkan orang tua ke anak lewat User.", "Open Classes to create classes and add teachers and students. Link parents to children in Users."]] },
    { title: ["Materi untuk sekolah", "Materials for the school"], steps: [
      ["Buka Katalog dan ajukan lisensi. Kepala sekolah menyetujuinya di Lisensi.", "Open the Catalog and request a licence. The principal approves it under Licences."]] },
    { title: ["Langganan dan laporan", "Subscription and reports"], steps: [
      ["Langganan menampilkan jumlah user yang dihitung. Tagihan menampilkan yang harus dibayar.", "Subscriptions shows how many users are counted. Invoices shows what must be paid."], REPORTS,
      ["Tab Operasional di Laporan berisi user aktif dan pembayaran siswa.", "The Operations tab in Reports covers active users and student payments."]] },
    NOTICES, SIGN_IN],
  principal: [
    { title: ["Memantau sekolah", "Monitoring the school"], steps: [REPORTS,
      ["Laporan belajar berisi kelas, siswa, aktivitas guru, dan pemakaian materi. Tab Operasional berisi user aktif dan keuangan.", "The learning report covers classes, students, teacher activity and material usage. The Operations tab covers active users and finance."],
      ["Pantauan siswa dan Tugas materi menampilkan semua kelas.", "Student monitoring and Assigned materials show every class."]] },
    { title: ["Menyetujui lisensi materi", "Approving material licences"], steps: [
      ["Buka Katalog, lalu Lisensi. Periksa harga dan kontraknya sebelum menyetujui.", "Open the Catalog, then Licences. Check the price and contract before approving."]] },
    NOTICES, SIGN_IN],
  foundation: [
    { title: ["Melihat semua sekolah", "Seeing all schools"], steps: [
      ["Beranda menampilkan jumlah sekolah dan user. Buka Laporan untuk membandingkan nilai, user aktif, dan keuangan sekolah.", "Home shows the number of schools and users. Open Reports to compare schools' scores, active users and finance."],
      ["Di tab Belajar, pilih satu sekolah untuk melihat kelas dan siswanya.", "In the Learning tab, choose one school to see its classes and students."]] },
    { title: ["Langganan, materi, dan pindah yayasan", "Subscription, materials and transfers"], steps: [
      ["Langganan dan Tagihan menampilkan pemakaian dan yang harus dibayar.", "Subscriptions and Invoices show usage and what must be paid."],
      ["Berbagi materi antarsekolah berlaku setelah kedua pihak setuju.", "Sharing materials between schools starts after both sides agree."],
      ["Pindah yayasan memerlukan persetujuan yayasan asal dan tujuan.", "Moving a school needs the agreement of both the old and new foundations."]] },
    NOTICES, SIGN_IN],
  material_creator: [
    { title: ["Menerbitkan materi", "Publishing materials"], steps: [
      ["Buka Pembuat Materi, lengkapi profil dan rekening, lalu tunggu disetujui.", "Open Material creators, complete your profile and bank details, then wait for approval."],
      ["Buka Materi, tulis materinya, isi harga, lalu ajukan. Alasan penolakan tampil di materi itu.", "Open Materials, write the material, set the price and submit it. If it is rejected, the reason is shown on the material."],
      ["Mengubah materi yang sudah terbit membuat versi baru yang perlu disetujui lagi.", "Editing a published material creates a new version that needs approval again."]] },
    { title: ["Penghasilan", "Earnings"], steps: [
      ["Penghasilan dihitung dari siswa yang memakai materimu dan dicairkan ke rekening di profil.", "Earnings come from students who use your materials and are paid to the account in your profile."]] },
    NOTICES, SIGN_IN],
  super_admin: [
    { title: ["Menyiapkan yayasan dan sekolah", "Setting up foundations and schools"], steps: [
      ["Buat yayasan, lalu sekolahnya, lalu Admin Sekolah lewat User.", "Create the foundation, then its schools, then a School Admin in Users."],
      ["Buat paket dan tarif di Paket & tarif, lalu pasang langganannya di Langganan.", "Create plans and rates in Plans & prices, then add the subscription in Subscriptions."],
      ["Tiap awal bulan, buka Tagihan, tekan Terbitkan tagihan, dan periksa dulu hasilnya.", "At the start of each month, open Invoices, press Issue invoices and check the preview first."]] },
    { title: ["Materi, soal, dan kompetensi", "Materials, questions and competencies"], steps: [
      ["Kompetensi berisi subkompetensi dan tujuan belajar. Semua materi dan soal menempel ke sana.", "Competencies holds subcompetencies and objectives. Every material and question is attached to one."],
      ["Tes awal hanya bisa dimulai bila soal terbit untuk skill itu cukup, minimal 15 dan tersebar di semua level.", "A placement test can start only when that skill has enough published questions, at least 15 spread over all levels."],
      ["Materi yang diajukan diperiksa di Materi. Produk untuk sekolah dibuat di Katalog.", "Submitted materials are reviewed in Materials. Products for schools are created in the Catalog."]] },
    { title: ["Mesin adaptif dan rubric", "Adaptive engine and rubrics"], steps: [
      ["Mesin adaptif berisi parameter dan rubric. Setiap perubahan menjadi versi baru dan wajib beralasan.", "Adaptive engine holds the parameters and rubrics. Every change becomes a new version and needs a reason."],
      ["Setelah ahli bahasa Inggris menyetujui satu versi, tekan Catat pengesahan ahli.", "After an English expert approves a version, press Record expert approval."],
      ["Uji kesepakatan membandingkan nilai otomatis dengan nilai guru. Jangan lepas pengesahan guru sebelum hasilnya memenuhi batas.", "The agreement test compares automatic and teacher scores. Keep teacher confirmation on until the result is within the limit."]] },
    { title: ["Laporan dan log", "Reports and logs"], steps: [REPORTS,
      ["Data siswa per nama tidak terlihat oleh Super Admin. Log aktivitas menampilkan nama samaran.", "Super Admins cannot see students by name. The activity log shows masked names."]] },
    NOTICES, SIGN_IN],
};
