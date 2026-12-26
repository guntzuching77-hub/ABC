// REG-002: uji cepat setelah memasang versi baru. Lihat README.md; hanya untuk data contoh.
import { chromium } from "playwright-core";

const { ALAMAT = "http://localhost:3000", KATA_SANDI, BROWSER, PROGRAM } = process.env;
if (!KATA_SANDI) { console.error("Isi KATA_SANDI dengan password akun contoh."); process.exit(2); }
const ROLES = { super: "superadmin", yayasan: "foundation", admin: "admin", kepsek: "kepsek", guru: "guru", siswa: "siswa.c", pembuat: "pembuat", ortu: "081200000002" };
const browser = await chromium.launch({ channel: BROWSER, executablePath: PROGRAM, args: ["--use-fake-ui-for-media-stream", "--use-fake-device-for-media-stream"] });
console.log(`${BROWSER ?? "browser"} ${browser.version()} di ${process.platform}`);
const code = Date.now().toString(36).slice(-5).toUpperCase();
let failed = 0;

async function step(name, work) {
  const start = Date.now();
  try { console.log(`BAIK   ${name}: ${(await work()) ?? ""} (${((Date.now() - start) / 1000).toFixed(1)} dtk)`); }
  catch (error) { failed += 1; console.log(`GAGAL  ${name}: ${String(error.message).split("\n").slice(0, 3).join(" ")}`); }
}
const must = (ok, message) => { if (!ok) throw new Error(message); };
const button = (page, name) => page.getByRole("button", { name, exact: true });

async function enter(who) {
  const context = await browser.newContext({ baseURL: ALAMAT, locale: "id-ID", viewport: { width: 1280, height: 800 } });
  context.setDefaultTimeout(20_000);
  const page = await context.newPage();
  page.on("dialog", (d) => d.accept());
  await page.goto("/login");
  await page.getByLabel("Email atau nomor HP").fill(/^\d/.test(who) ? who : `${who}@example.test`);
  await page.getByLabel("Password", { exact: true }).fill(KATA_SANDI);
  await button(page, "Masuk").click();
  await page.waitForURL((u) => u.pathname === "/");
  return page;
}
async function call(page, method, path, data) {
  const { csrf_token } = await (await page.request.get("/api/auth/csrf")).json();
  const answer = await page.request.fetch(`/api${path}`, { method, headers: { "X-CSRF-Token": csrf_token }, data });
  must(answer.ok(), `${method} ${path}: ${answer.status()} ${(await answer.text()).slice(0, 200)}`);
  return answer.json().catch(() => null);
}

const pages = {};
for (const [role, who] of Object.entries(ROLES)) await step(`masuk dan menu ${role}`, async () => {
  const page = (pages[role] = await enter(who)), problems = [];
  page.on("pageerror", (e) => problems.push(e.message));
  page.on("response", (r) => { if (r.status() >= 500) problems.push(`${r.status()} ${r.url()}`); });
  await page.locator('nav a[href="/help"]').waitFor({ state: "attached" });
  const links = [...new Set(await page.locator("nav a").evaluateAll((all) => all.map((a) => a.getAttribute("href"))))];
  for (const width of [1280, 360]) {
    await page.setViewportSize({ width, height: 800 });
    for (const link of links) {
      await page.goto(link);
      await page.locator("main h1").first().waitFor();
      await page.waitForTimeout(400);
      const wide = await page.evaluate(() => document.documentElement.scrollWidth - innerWidth);
      if (wide > 0) problems.push(`${link} melebar ${wide}px pada ${width}`);
      if (/undefined|\[object|NaN/.test(await page.locator("main").innerText())) problems.push(`${link} menampilkan teks mentah`);
    }
  }
  await page.setViewportSize({ width: 1280, height: 800 });
  must(!problems.length, problems.join("; "));
  return `${links.length} menu, dua ukuran layar`;
});

const title = `Uji cepat ${code}`;
await step("guru membuka assessment", async () => {
  const [student] = (await call(pages.admin, "GET", "/users?role=student&q=Siswa%20Contoh%20C")).items;
  await call(pages.admin, "POST", `/users/${student.id}/consent`, { granted: true });
  const [room] = await call(pages.guru, "GET", "/classes");
  const part = (skill, count) => ({ skill, minutes: 10, count, min_difficulty: 1, max_difficulty: 10, subcompetency_id: null });
  const row = await call(pages.guru, "POST", "/assessments", { title, note: "", sections: [part("reading", 3), part("writing", 1), part("speaking", 1)], class_ids: [room.id], opens_at: null, closes_at: null });
  const id = row?.id ?? (await call(pages.guru, "GET", "/assessments")).find((a) => (a.title ?? a.name) === title).id;
  await call(pages.guru, "POST", `/assessments/${id}/status`, { status: "open" });
});
await step("siswa mengerjakan", async () => {
  const page = pages.siswa, kinds = [];
  await page.goto("/tests");
  await page.getByTestId("my-assessment").filter({ hasText: title }).getByRole("button", { name: "Mulai" }).click();
  for (let section = 0; section < 3; section += 1) {
    await button(page, "Mulai bagian ini").click();
    await page.locator(".prompt").first().waitFor();
    const count = await page.locator(".dots button").count();
    for (let n = 0; n < count; n += 1) {
      await page.locator(".prompt").first().waitFor();
      if (await page.locator("textarea").count()) { kinds.push("essay"); await page.locator("textarea").fill("I wake up at six and go to school with my friends."); }
      else if (await button(page, "Mulai rekam").count()) {
        kinds.push("rekaman");
        await button(page, "Mulai rekam").click(); await page.waitForTimeout(2500); await button(page, "Berhenti rekam").click();
        const played = await page.locator("audio").evaluate(async (a) => { a.muted = true; await a.play(); await new Promise((r) => setTimeout(r, 800)); return a.currentTime; });
        must(played > 0.2, "rekaman tidak bisa diputar");
      } else if (await page.locator("label.option").count()) { kinds.push("pilihan"); await page.locator("label.option").first().click(); }
      else if (await page.locator(".prompt input").count()) { kinds.push("isian"); await page.locator(".prompt input").first().fill("am"); }
      else if (await page.locator(".pairs select").count()) { kinds.push("cocok"); await page.locator(".pairs select").first().selectOption({ index: 1 }); }
      else { kinds.push("susun"); await page.locator(".addrow button").first().click(); }
      if (n < count - 1) await button(page, "Berikutnya").click();
    }
    await page.getByText("Semua jawaban tersimpan").waitFor();
    await button(page, "Selesai bagian ini").click();
    await page.waitForTimeout(800);
  }
  await page.goto("/tests");
  await page.getByTestId("my-assessment").filter({ hasText: title }).getByText("menunggu penilaian").first().waitFor();
  return kinds.join(", ");
});
await step("admin mengunduh laporan", async () => {
  const sizes = [];
  await pages.admin.goto("/reports");
  for (const name of ["Unduh Excel", "Unduh PDF"]) {
    const [file] = await Promise.all([pages.admin.waitForEvent("download"), pages.admin.getByRole("link", { name }).click()]);
    must(!(await file.failure()), "unduhan gagal");
    sizes.push(file.suggestedFilename());
  }
  return sizes.join(", ");
});
await browser.close();
console.log(failed ? `${failed} langkah gagal` : "Semua langkah baik");
process.exit(failed ? 1 : 0);
