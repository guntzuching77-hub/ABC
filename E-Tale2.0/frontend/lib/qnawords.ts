/** Kata untuk menu Tutorial dan Tanya Jawab: [Indonesia, Inggris]. Digabung ke kamus di i18n.tsx. */
export const qnaWords = {
  help: ["Tutorial", "Tutorial"], helpSub: ["Langkah demi langkah memakai E-TALE sesuai peranmu, lengkap dengan gambar.", "Step by step through E-TALE for your role, with pictures."],
  helpAll: ["Sebagai Super Admin, kamu bisa membuka tutorial semua role.", "As a Super Admin you can open the tutorials for every role."],
  helpContents: ["Isi tutorial", "In this tutorial"], openPage: ["Buka halamannya", "Open the page"], picture: ["Contoh layar", "Example screen"], bigger: ["Buka gambar ukuran penuh", "Open the full-size picture"],
  sampleNote: ["Gambar memakai data contoh. Kotak oranye menunjukkan yang perlu ditekan atau dilihat.", "Pictures use sample data. Orange boxes show what to press or look at."],
  stillStuck: ["Masih bingung? Cari jawabannya atau kirim pertanyaan di", "Still stuck? Find an answer or send a question in"],

  qna: ["Tanya Jawab (Q&A)", "Q&A"], qnaSub: ["Jawaban untuk pertanyaan yang sering muncul, dan tempat mengirim pertanyaan.", "Answers to common questions, and a place to ask your own."],
  faqTab: ["Pertanyaan umum", "Common questions"], myQuestions: ["Pertanyaan saya", "My questions"], incoming: ["Pertanyaan masuk", "Incoming questions"],
  findQuestion: ["Cari pertanyaan", "Search questions"], noFaq: ["Tidak ada yang cocok. Kirim pertanyaanmu di tab Pertanyaan saya.", "Nothing matches. Send your question in the My questions tab."], noFaqAdmin: ["Tidak ada yang cocok.", "Nothing matches."],
  newFaq: ["Tambah pertanyaan umum", "Add a common question"], editFaq: ["Ubah pertanyaan umum", "Edit common question"], faqRoles: ["Tampil untuk role (kosongkan untuk semua)", "Shown to roles (leave empty for all)"],
  questionIndo: ["Pertanyaan (Indonesia)", "Question (Indonesian)"], answerIndo: ["Jawaban (Indonesia)", "Answer (Indonesian)"],
  questionEng: ["Pertanyaan (Inggris, boleh kosong)", "Question (English, optional)"], answerEng: ["Jawaban (Inggris, boleh kosong)", "Answer (English, optional)"],
  faqPosition: ["Urutan (angka kecil di atas)", "Order (smaller numbers first)"], faqShown: ["Tampilkan ke pengguna", "Show to users"], faqHidden: ["Disembunyikan", "Hidden"],
  askTitle: ["Kirim pertanyaan", "Send a question"], askNote: ["Hanya kamu dan Super Admin yang bisa membacanya. Jangan tulis password atau data pribadi.", "Only you and the Super Admin can read it. Do not write passwords or personal data."],
  yourQuestion: ["Pertanyaanmu", "Your question"], askSent: ["Pertanyaan terkirim. Kamu mendapat pemberitahuan setelah dijawab.", "Question sent. You will be notified when it is answered."],
  askedText: ["Pertanyaan", "Question"], answerWord: ["Jawaban", "Answer"], waitingAnswer: ["Menunggu jawaban", "Waiting for an answer"], hasAnswer: ["Sudah dijawab", "Answered"], fromWhom: ["Dari", "From"],
  answerIt: ["Jawab", "Answer"], editAnswer: ["Ubah jawaban", "Edit answer"], promoteFaq: ["Jadikan pertanyaan umum", "Make it a common question"],
  promoteNote: ["Hapus nama atau data pribadi sebelum menyimpan, karena pengguna lain akan membacanya.", "Remove names and personal data before saving, because other users will read it."],
  none_help: ["Pertanyaan yang kamu kirim dan jawabannya tampil di sini.", "Questions you send and their answers appear here."], none_asked: ["Pertanyaan dari pengguna masuk ke sini.", "Questions from users arrive here."],
  nt_asked: ["Ada pertanyaan pengguna yang menunggu jawaban.", "A user's question is waiting for an answer."], nt_answered: ["Pertanyaanmu sudah dijawab.", "Your question was answered."],
  e_too_many_questions: ["Masih ada 10 pertanyaanmu yang belum dijawab. Tunggu dulu, ya.", "10 of your questions are still unanswered. Please wait first."], e_already_answered: ["Pertanyaan ini sudah dijawab.", "This question has already been answered."],
} as const;
