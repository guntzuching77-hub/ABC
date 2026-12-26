// Mengambil ulang gambar tutorial (frontend/public/tutorial) dari aplikasi berisi data contoh. Lihat README.md.
import { mkdirSync, readFileSync, writeFileSync } from "node:fs";
import { fileURLToPath } from "node:url";
import { chromium } from "playwright-core";

const { ALAMAT = "http://localhost:3000", KATA_SANDI, BROWSER, PROGRAM, HANYA = "", HTTPS_PROXY } = process.env;
if (!KATA_SANDI) { console.error("Isi KATA_SANDI dengan password akun contoh."); process.exit(2); }
const OUT = fileURLToPath(new URL("../frontend/public/tutorial/", import.meta.url));
mkdirSync(OUT, { recursive: true });
const EMAIL = (name) => `${name}@example.test`;
const WHO = { tamu: null, siswa: EMAIL("siswa.a"), siswaB: "081200000011", ortu: "081200000002", guru: EMAIL("guru"), admin: EMAIL("admin"), kepsek: EMAIL("kepsek"),
  yayasan: EMAIL("foundation"), pembuat: EMAIL("pembuat"), super: EMAIL("superadmin") };

/** Tombol, isian, dan tab menurut namanya: [Indonesia, Inggris]. */
const btn = (id, en = id) => (p, n) => p.locator("main").getByRole("button", { name: [id, en][n], exact: true }).first();
const icon = (id, en) => (p, n) => p.locator(`main .iconbtn[data-tip="${[id, en][n]}"]`).first();
const label = (id, en) => (p, n) => p.locator("main").getByLabel([id, en][n]).first();
const tab = (id, en) => (p, n) => p.getByRole("tab", { name: [id, en][n], exact: true });
const css = (selector) => (p) => p.locator(selector).first();
const link = (id, en = id) => (p, n) => p.locator("main").getByRole("link", { name: [id, en][n], exact: true }).first();
const add = btn("+ Tambah", "+ Add");
const click = (...targets) => async (p, n) => { for (const t of targets) { await t(p, n).click(); await p.waitForTimeout(300); } };
const pick = (target, option) => async (p, n) => { await target(p, n).selectOption(option); await p.waitForTimeout(500); };
const excel = link("Unduh Excel", "Download Excel"), pdf = link("Unduh PDF", "Download PDF");

async function firstChoice(p) {
  const card = p.getByTestId("adaptive-question");
  await card.waitFor();
  if (await card.locator("label.option").count()) await card.locator("label.option").first().click();
  else if (await card.locator(".prompt input").count()) await card.locator(".prompt input").first().fill("am");
}
const practice = async (p) => { await p.getByTestId("skill-reading").getByRole("button").click(); await firstChoice(p); };
const exam = async (p) => { await p.getByTestId("my-assessment").getByRole("button").first().click(); await p.locator(".exam").waitFor(); };

// nama gambar: [akun, halaman, yang diberi kotak, langkah sebelum gambar diambil]. Urutannya penting untuk siswa.
const SHOTS = {
  "umum-masuk": ["tamu", "/login", [css("form")]],
  "umum-lupa": ["tamu", "/forgot", [css("main .card")]],
  "umum-lonceng": ["siswa", "/notifications", [css(".bell"), css(".notice")]],
  "umum-saluran": ["siswa", "/notifications", [css("main > .card:last-child")]],
  "umum-tanya": ["siswa", "/qna", [css("details.faq >> nth=4")], async (p) => p.locator("details.faq summary").nth(4).click()],
  "umum-kirim": ["siswa", "/qna", [tab("Pertanyaan saya", "My questions"), css("textarea"), btn("Kirim", "Send")], async (p, n) => {
    await tab("Pertanyaan saya", "My questions")(p, n).click(); await p.locator("textarea").fill(["Bagaimana cara mengulang latihan?", "How do I repeat a practice?"][n]); }],

  "siswa-tujuan": ["siswa", "/my-learning", [css("form fieldset"), btn("Simpan", "Save")], click(btn("Ubah tujuan belajar", "Edit learning goals"))],
  "siswa-tes-awal": ["siswa", "/my-learning", [css('[data-testid="skill-grammar"] button')]],
  "siswa-tugas": ["siswa", "/my-learning", [btn("Buka materi", "Open material"), btn("Ganti jadwal", "Reschedule")]],
  "siswa-materi": ["siswa", "/my-learning", [btn("Selesai dipelajari", "Mark as completed")], click(btn("Buka materi", "Open material"))],
  "siswa-latihan": ["siswa", "/my-learning", [css('[data-testid="skill-reading"] button')]],
  "siswa-soal": ["siswa", "/my-learning", [btn("Kirim jawaban", "Send answer"), btn("Beri petunjuk", "Give me a hint")], practice],
  "siswa-hasil-soal": ["siswa", "/my-learning", [css('[data-testid="adaptive-question"] [role=status]'), css("main .exam > .btn")], async (p, n) => {
    await practice(p); await btn("Kirim jawaban", "Send answer")(p, n).click(); await p.locator('[data-testid="adaptive-question"] [role=status]').waitFor(); }],
  "siswa-peta": ["siswa", "/learning-map", [css(".node")]],
  "siswa-pencapaian": ["siswa", "/learning-map", [tab("Perkembangan", "Progress"), tab("Pencapaian", "Achievements")], click(tab("Pencapaian", "Achievements"))],
  "siswa-assessment": ["siswaB", "/tests", [css('[data-testid="my-assessment"] button')]],
  "siswa-bagian": ["siswaB", "/tests", [btn("Mulai bagian ini", "Start this section")], exam],
  "siswa-ujian": ["siswaB", "/tests", [css(".clock"), css(".dots")], async (p, n) => {
    await exam(p); const start = btn("Mulai bagian ini", "Start this section")(p, n); if (await start.count()) await start.click(); await p.locator(".prompt").first().waitFor(); }],
  "siswa-pesan": ["siswa", "/messages", [css('[data-testid="message"]')]],

  "ortu-izin": ["ortu", "/children", [btn("Saya setuju", "I agree")]],
  "ortu-perkembangan": ["ortu", "/children", [css("main .org .actions button")], click(btn("Lihat perkembangan", "See progress"))],
  "ortu-tagihan": ["ortu", "/invoices", [icon("Buka", "Open")]],
  "ortu-rincian": ["ortu", "/invoices", [css("main .panel")], click(icon("Buka", "Open"))],

  "guru-pantauan": ["guru", "/teaching", [css("main .toolbar select"), icon("Lihat perkembangan", "See progress")]],
  "guru-siswa": ["guru", "/teaching", [btn("Rekomendasikan materi", "Recommend material")], click(icon("Lihat perkembangan", "See progress"))],
  "guru-tugas": ["guru", "/tasks", [add]],
  "guru-beri-materi": ["guru", "/tasks", [css("main form")], async (p, n) => {
    await add(p, n).click(); const room = p.locator("main form select").first(); await room.locator("option").nth(1).waitFor({ state: "attached" }); await room.selectOption({ index: 1 }); }],
  "guru-pesan": ["guru", "/messages", [css("main form")], async (p, n) => {
    await btn("Kirim pesan", "Send message")(p, n).click(); await p.locator("main form select option").nth(1).waitFor({ state: "attached" }); await p.locator("main form select").first().selectOption({ index: 1 });
    await p.locator("textarea").fill(["Besok kita latihan membaca. Siapkan materinya, ya.", "We will practise reading tomorrow. Please prepare the material."][n]); }],
  "guru-bank-soal": ["guru", "/questions", [add]],
  "guru-soal": ["guru", "/questions", [css("main form")], click(add)],
  "guru-assessment-baru": ["guru", "/assessments", [css("main form")], click(add)],
  "guru-assessment": ["guru", "/assessments", [icon("Buka untuk siswa", "Open for students"), icon("Hasil", "Results")]],
  "guru-hasil": ["guru", "/assessments", [icon("Lihat jawaban", "See answers")], async (p, n) => {
    await p.locator("main tr", { hasText: "Latihan Unit 1" }).locator(`.iconbtn[data-tip="${["Hasil", "Results"][n]}"]`).click(); await p.getByTestId("result").first().waitFor(); }],
  "guru-penilaian": ["guru", "/reviews", [css("main .data .iconbtn")]],
  "guru-menilai": ["guru", "/reviews", [css(".dimension")], async (p) => {
    await p.locator("main .data .iconbtn").first().click(); await p.locator(".dimension").first().waitFor(); await p.locator(".dimension").first().getByText("75", { exact: true }).click(); }],
  "guru-laporan": ["guru", "/reports", [css("main select"), excel, pdf]],
  "guru-reset": ["guru", "/", [css('main input[placeholder]'), css("main .row .linkish")]],
  "guru-kode": ["guru", "/", [css(".bigcode")], click(css("main .row .linkish"))],

  "admin-sekolah": ["admin", "/schools", [icon("Ubah", "Edit"), icon("Pengaturan", "Settings")]],
  "admin-pengaturan": ["admin", "/schools", [label("Guru boleh membuat materi", "Teachers may create materials"), css('main form input[type="number"]')], click(icon("Pengaturan", "Settings"))],
  "admin-user": ["admin", "/users", [add, btn("Import dari Excel", "Import from Excel")]],
  "admin-user-baru": ["admin", "/users", [css("main form")], click(add)],
  "admin-hubungkan": ["admin", "/users", [label("Nama anak", "Child's name"), btn("Hubungkan anak", "Link a child")], async (p, n) => {
    await p.locator("main tr", { hasText: "Orang Tua Contoh" }).locator(".iconbtn").first().click(); await label("Nama anak", "Child's name")(p, n).fill("Siswa Contoh B"); }],
  "admin-kelas": ["admin", "/classes", [add, btn("Kenaikan kelas", "Promote classes")]],
  "admin-anggota": ["admin", "/classes", [css("main > .card")], click(icon("Atur anggota", "Manage members"))],
  "admin-katalog": ["admin", "/catalog", [btn("Ajukan lisensi", "Request licence")]],
  "admin-langganan": ["admin", "/subscriptions", [icon("Pemakaian", "Usage")]],
  "admin-tagihan": ["admin", "/invoices", [css("main .data tbody tr")]],
  "admin-operasional": ["admin", "/reports", [tab("Belajar", "Learning"), tab("Operasional", "Operations")], click(tab("Operasional", "Operations"))],

  "kepsek-laporan": ["kepsek", "/reports", [css("main .toolbar select"), tab("Belajar", "Learning")]],
  "kepsek-operasional": ["kepsek", "/reports", [tab("Operasional", "Operations"), excel, pdf], click(tab("Operasional", "Operations"))],
  "kepsek-pantauan": ["kepsek", "/teaching", [icon("Lihat perkembangan", "See progress")]],
  "kepsek-lisensi": ["kepsek", "/catalog", [css("main .data tbody .actions")], click(tab("Lisensi", "Licences"))],
  "kepsek-soal": ["kepsek", "/questions", [css("main .data tbody .actions")], async (p) => {
    await p.locator("main .toolbar select", { has: p.locator('option[value="submitted"]') }).selectOption("submitted"); await p.waitForTimeout(800); }],

  "yayasan-beranda": ["yayasan", "/", [css("main .stats")]],
  "yayasan-laporan": ["yayasan", "/reports", [tab("Perbandingan sekolah", "School comparison"), css("main .data")]],
  "yayasan-belajar": ["yayasan", "/reports", [tab("Belajar", "Learning")], click(tab("Belajar", "Learning"))],
  "yayasan-langganan": ["yayasan", "/subscriptions", [css("main .data tbody tr"), css("main details")]],
  "yayasan-tagihan": ["yayasan", "/invoices", [icon("Buka", "Open")]],
  "yayasan-pindah": ["yayasan", "/transfers", [css("main form")], click(add)],

  "pembuat-profil": ["pembuat", "/creators", [css("main form")]],
  "pembuat-materi": ["pembuat", "/materials", [add]],
  "pembuat-tulis": ["pembuat", "/materials", [css("main form .block"), css("main form .addrow"), btn("Simpan draf", "Save draft")], async (p, n) => { await add(p, n).click(); await p.locator("main form .chip").nth(1).click(); }],
  "pembuat-ajukan": ["pembuat", "/materials", [icon("Ajukan", "Submit")]],
  "pembuat-penghasilan": ["pembuat", "/fees", [css("main .stats")]],

  "super-yayasan": ["super", "/foundations", [add]],
  "super-sekolah": ["super", "/schools", [add]],
  "super-user": ["super", "/users", [css("main form")], click(add)],
  "super-paket": ["super", "/plans", [css(".tabs"), add]],
  "super-langganan": ["super", "/subscriptions", [add]],
  "super-terbitkan": ["super", "/invoices", [css("main form .data"), btn("Terbitkan sekarang", "Issue now")], async (p, n) => {
    await btn("Terbitkan tagihan", "Issue invoices")(p, n).click(); await btn("Periksa dulu", "Check first")(p, n).click(); await p.locator("main form .data").waitFor(); }],
  "super-bayar": ["super", "/invoices", [btn("Catat pembayaran", "Record payment")], click(icon("Buka", "Open"))],
  "super-kompetensi": ["super", "/tags", [css(".tabs")]],
  "super-materi": ["super", "/materials", [icon("Jadikan materi standar", "Make standard")]],
  "super-soal": ["super", "/questions", [add]],
  "super-produk": ["super", "/catalog", [tab("Produk", "Products"), add], click(tab("Produk", "Products"))],
  "super-mesin": ["super", "/engine", [css(".tabs"), btn("Buat versi baru", "Create a new version")]],
  "super-pembuat": ["super", "/creators", [css("main .data tbody tr")]],
  "super-komisi": ["super", "/fees", [css(".tabs")]],
  "super-laporan": ["super", "/reports", [css("main select"), excel, pdf]],
  "super-log": ["super", "/logs", [css("main .data")]],
  "super-pertanyaan": ["super", "/qna?tab=questions", [icon("Jawab", "Answer")]],
  "super-umum": ["super", "/qna", [add, css("details.faq .actions")], async (p) => p.locator("details.faq summary").first().click()],
};
const SIZES = [["", { viewport: { width: 1200, height: 720 } }], [".hp", { viewport: { width: 390, height: 640 }, deviceScaleFactor: 2, isMobile: true, hasTouch: true }]];
const COMMON = { baseURL: ALAMAT, locale: "id-ID", timezoneId: "Asia/Jakarta" };

const browser = await chromium.launch({ channel: BROWSER, executablePath: PROGRAM, proxy: HTTPS_PROXY ? { server: HTTPS_PROXY, bypass: "localhost,127.0.0.1" } : undefined });
const blank = await (await browser.newContext()).newPage();
/** PNG ke WebP lewat browser, supaya tidak perlu program tambahan. */
const webp = async (png) => Buffer.from(await blank.evaluate(async (data) => {
  const image = new Image(); image.src = `data:image/png;base64,${data}`; await image.decode();
  const canvas = Object.assign(document.createElement("canvas"), { width: image.width, height: image.height });
  canvas.getContext("2d").drawImage(image, 0, 0);
  return canvas.toDataURL("image/webp", 0.8).split(",")[1];
}, png.toString("base64")), "base64");

async function enter(who) {
  if (!who) return undefined;
  const context = await browser.newContext(COMMON), page = await context.newPage();
  await page.goto("/login");
  await page.waitForLoadState("networkidle");
  await page.getByLabel("Email atau nomor HP").fill(who);
  await page.getByLabel("Password", { exact: true }).fill(KATA_SANDI);
  await page.getByRole("button", { name: "Masuk", exact: true }).click();
  await page.waitForURL((u) => u.pathname === "/");
  return { state: await context.storageState(), request: context.request };
}
async function call({ request }, method, path, data) {
  const { csrf_token } = await (await request.get("/api/auth/csrf")).json();
  const answer = await request.fetch(`/api${path}`, { method, headers: { "X-CSRF-Token": csrf_token }, data });
  const body = await answer.json().catch(() => null);
  if (!answer.ok()) throw new Error(`${method} ${path}: ${answer.status()} ${JSON.stringify(body)}`);
  return body;
}

/** Data yang belum ada di contoh: hal-hal yang sedang menunggu keputusan. Aman diulang. */
async function prepare(on) {
  const [objective] = await call(on.guru, "GET", "/objectives");
  const waiting = async (who, path, make) => { const found = await call(on[who], "GET", path); if (!(found.items ?? found).length) await make(); };
  await waiting("kepsek", "/questions?status=submitted", async () => {
    const row = await call(on.guru, "POST", "/questions", { kind: "true_false", objective_id: objective.id, difficulty: 2, prompt: "\"Cats\" is the plural of \"cat\".", data: { correct: true } });
    await call(on.guru, "POST", `/questions/${row.id}/submit`);
  });
  await waiting("kepsek", "/licenses?status=pending", async () => {
    const material_ids = (await call(on.super, "GET", "/materials?owner=platform&size=100")).items.filter((m) => m.has_live && m.active === "active").slice(-1).map((m) => m.id);
    const product = await call(on.super, "POST", "/products", { code: "KOSAKATA", name: "Paket Kosakata", description: "Produk contoh", model: "monthly", price: 150000, per_user: false, is_promoted: false, material_ids });
    await call(on.admin, "POST", "/licenses", { product_id: product.id, class_ids: [], contract_until: null, note: "Untuk kelas 7" });
  });
  // Satu tagihan dibatalkan supaya "Periksa dulu" menemukan tagihan yang belum terbit.
  await waiting("super", "/invoices?status=void", async () => {
    const row = (await call(on.super, "GET", "/invoices?kind=student")).items.find((i) => i.status === "open" && i.code === "INV-000002");
    if (row) await call(on.super, "POST", `/invoices/${row.id}/void`, { reason: "Contoh pembatalan" });
  });
  if (!(await call(on.guru, "GET", "/assessments")).some((a) => a.status === "draft")) {
    const [room] = await call(on.guru, "GET", "/classes");
    await call(on.guru, "POST", "/assessments", { title: "Latihan Unit 2", note: "", class_ids: [room.id], opens_at: null, closes_at: null,
      sections: [{ skill: "reading", minutes: 10, count: 3, min_difficulty: 1, max_difficulty: 10, subcompetency_id: null }] });
  }
  await waiting("pembuat", "/materials?status=draft", () => call(on.pembuat, "POST", "/materials", { title: "At the Market", objective_id: objective.id, difficulty: 2, summary: "", price: 15000,
    content: [{ type: "text", text: "How much are these apples?" }] }));
  await waiting("super", "/qna/questions?status=waiting", () => call(on.siswa, "POST", "/qna/questions", { question: "Apakah latihan bisa diulang kalau nilainya kurang bagus?" }));
}

const on = {};
for (const [who, name] of Object.entries(WHO)) on[who] = await enter(name);
await prepare(on);
let failed = 0;
async function take(name) {
  const [who, path, marks, before] = SHOTS[name];
  for (const [size, options] of SIZES) for (const n of [0, 1]) {
    const context = await browser.newContext({ ...COMMON, ...options, storageState: on[who]?.state }), page = await context.newPage();
    context.setDefaultTimeout(12_000);
    try {
      await page.addInitScript((lang) => localStorage.setItem("lang", lang), ["id", "en"][n]);
      await page.goto(path);
      await page.locator("main h1").waitFor();
      await page.waitForLoadState("networkidle");
      if (before) { await before(page, n); await page.waitForLoadState("networkidle"); }
      const found = marks.map((m) => m(page, n));
      await found[0].waitFor();
      await page.evaluate(() => document.activeElement?.blur());
      const boxes = await Promise.all(found.map((f) => f.elementHandle({ timeout: 4000 })));
      await page.evaluate((all) => {
        for (const e of all) { // Tabel lebar digeser sampai tombolnya terlihat.
          const area = e.closest(".scroll"), over = area ? e.getBoundingClientRect().right - area.getBoundingClientRect().right : 0;
          if (over > 0 && e.offsetWidth < area.clientWidth) area.scrollLeft += over + 12;
        }
        const tops = all.map((e) => e.getBoundingClientRect()), top = Math.min(...tops.map((r) => r.top)), end = Math.max(...tops.map((r) => r.bottom));
        const foot = innerWidth < 960 ? 90 : 20;
        if (end > innerHeight - foot) scrollBy({ top: Math.min(top - 90, end - (innerHeight - foot)), behavior: "instant" });
        else if (top < 90) scrollBy({ top: top - 90, behavior: "instant" });
        for (const e of all) {
          const full = e.getBoundingClientRect(), area = e.closest(".scroll")?.getBoundingClientRect(), box = document.createElement("div");
          const left = Math.max(full.left, area?.left ?? 0), r = { left, top: full.top, height: full.height, width: Math.min(full.right, area?.right ?? innerWidth) - left };
          box.style.cssText = `position:absolute;z-index:4;pointer-events:none;border:3px solid #f97316;border-radius:12px;box-shadow:0 0 0 4px rgb(249 115 22/.2);left:${Math.max(3, r.left - 6 + scrollX)}px;top:${r.top - 6 + scrollY}px;width:${Math.min(r.width + 12, innerWidth - 6 - Math.max(0, r.left - 6))}px;height:${r.height + 12}px`;
          document.body.append(box);
        }
      }, boxes);
      await page.waitForTimeout(350);
      writeFileSync(`${OUT}${name}.${["id", "en"][n]}${size}.webp`, await webp(await page.screenshot()));
    } catch (error) { failed += 1; console.log(`GAGAL ${name} ${["id", "en"][n]}${size}: ${String(error.message).split("\n").slice(0, 2).join(" ")}`); }
    await context.close();
  }
}
// Tiap akun dikerjakan berurutan, antar akun bersamaan.
const wanted = Object.keys(SHOTS).filter((s) => new RegExp(HANYA).test(s));
await Promise.all(Object.keys(WHO).map(async (who) => { for (const s of wanted.filter((x) => SHOTS[x][0] === who)) await take(s); }));

const used = [...readFileSync(new URL("../frontend/lib/guides.ts", import.meta.url), "utf8").matchAll(/, "([a-z]+-[a-z-]+)"\]/g)].map((m) => m[1]);
for (const s of used.filter((x) => !(x in SHOTS))) { failed += 1; console.log(`GAGAL ${s}: dipakai di guides.ts tetapi tidak ada di sini`); }
for (const s of Object.keys(SHOTS).filter((x) => !used.includes(x))) { failed += 1; console.log(`GAGAL ${s}: tidak dipakai di guides.ts`); }
console.log(`${wanted.length} gambar x 4 versi, ${failed} masalah.`);
await browser.close();
process.exitCode = failed ? 1 : 0;
