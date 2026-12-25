"use client";
import Link from "next/link";
import { usePathname, useRouter } from "next/navigation";
import { useEffect, useId, useState } from "react";
import { ApiError, get, post } from "./api";
import { useI18n } from "./i18n";
import { Icon, Nav } from "./menu";
import { Bell } from "./notices";
import { SidebarEdge, useSidebar } from "./sidebar";
import type { Me } from "./session";
import { brandStyle, useBrand } from "./brand";

/** Halaman masuk memakai gambar sambutan; sisanya memakai menu aplikasi. */
const DOOR_PAGES = ["/login", "/mfa", "/forgot", "/reset", "/password"];

const Bubble = () => (
  <svg width="34" height="34" viewBox="0 0 34 34" aria-hidden="true">
    <path d="M17 3C9 3 3 8.400 3 15c0 3.700 1.900 7 5 9.200V31l6.400-4.300c.8.100 1.700.300 2.600.300 8 0 14-5.400 14-12S25 3 17 3Z" fill="currentColor" />
    <circle cx="11" cy="15" r="2" fill="#fff" /><circle cx="17" cy="15" r="2" fill="#fff" /><circle cx="23" cy="15" r="2" fill="#fff" />
  </svg>
);

const Logo = () => <span className="brand"><Bubble /><span>E-TALE</span></span>;

export function Shell({ title, sub, back, right, children }: {
  title: string; sub?: string; back?: { href: string; label: string; onClick?: () => void };
  right?: React.ReactNode; children: React.ReactNode;
}) {
  const { lang, toggle } = useI18n();
  const app = !DOOR_PAGES.includes(usePathname());
  const { brand, logo } = useBrand(app);
  const { width, small } = useSidebar();
  const [dragging, setDragging] = useState(false);
  const mark = brand ? (
    <span className="brand school">
      {/* eslint-disable-next-line @next/next/no-img-element */}
      {logo && <img className="logo" src={logo} alt="" />}
      <span>{brand.name}<small>E-TALE</small></span>
    </span>
  ) : <Logo />;
  return (
    <div className={app ? "page app" : "page"} style={brandStyle(brand?.color)}>
      {app ? <>
        <aside className={`side${small ? " small" : ""}${dragging ? " dragging" : ""}`}
          style={{ "--side": `${width}px` } as React.CSSProperties}>
          {small && brand && !logo ? <span className="brand"><Bubble /></span> : mark}<Nav small={small} footer={<Logout side />} />
        </aside>
        <SidebarEdge onDrag={setDragging} />
      </> : <aside className="hero">
        {mark}
        <div className="bubbles" aria-hidden="true"><span>Hello!</span><span>Halo!</span><span>Let&apos;s learn</span></div>
        <div>
          <h2>{lang === "id" ? "Belajar bahasa Inggris sesuai kemampuan tiap siswa" : "English learning that fits each student"}</h2>
          <p>{lang === "id" ? "Untuk siswa, guru, orang tua, dan sekolah." : "For students, teachers, parents and schools."}</p>
        </div>
      </aside>}
      <main>
        <header>
          {back ? <Link href={back.href} onClick={back.onClick}>← {back.label}</Link> : mark}
          <span className="right">
            {app && <Bell />}
            {app && <Logout />}
            {right}
            <button type="button" className="lang" onClick={toggle} aria-label="Bahasa / Language">
              {lang === "id" ? <><b>ID</b> · EN</> : <>ID · <b>EN</b></>}
            </button>
          </span>
        </header>
        {app && <BillingBanner />}
        <div className="intro"><h1>{title}</h1>{sub && <p>{sub}</p>}</div>
        {children}
      </main>
    </div>
  );
}

/** SUB-05: peringatan langganan yang lewat jatuh tempo. Selama belum ada pembatasan, hanya tampil untuk yang mengurus tagihan. */
function BillingBanner() {
  const { t } = useI18n();
  const [billing, setBilling] = useState<Me["billing"] | null>(null);
  useEffect(() => { get<Me>("/auth/me").then((me) => {
    if (me.billing?.level !== "warning" || me.permissions.subscription?.includes("R")) setBilling(me.billing);
  }).catch(() => {}); }, []);
  if (!billing || billing.level === "ok") return null;
  return <p className="alert" role="status">{t(`late_${billing.level}`)} {!!billing.days_late && `(H+${billing.days_late})`}</p>;
}

/** Keluar: ada di setiap halaman aplikasi, di menu samping (layar lebar) dan di kepala halaman. */
export function Logout({ side }: { side?: boolean }) {
  const { t } = useI18n();
  const router = useRouter();
  const { busy, run } = useAction();
  const out = () => run(async () => {
    try { await post("/auth/logout"); }
    catch (e) { if (!(e instanceof ApiError && e.status === 401)) throw e; }
    router.replace("/login");
  });
  return side ? (
    <button type="button" className="logout" disabled={busy} onClick={out}><Icon name="logout" /><span>{t("logout")}</span></button>
  ) : (
    <button type="button" className="linkish" disabled={busy} onClick={out}>{t("logout")}</button>
  );
}

export function Field({ label, ...props }: { label: string } & React.InputHTMLAttributes<HTMLInputElement>) {
  const id = useId();
  const { t } = useI18n();
  const [shown, setShown] = useState(false);
  const secret = props.type === "password";
  return (
    <div className="field">
      <label htmlFor={id}>{label}</label>
      <div className="control">
        <input id={id} required {...props} type={secret && shown ? "text" : props.type} />
        {secret && <button type="button" onClick={() => setShown(!shown)}>{shown ? t("hide") : t("show")}</button>}
      </div>
    </div>
  );
}

export const CodeField = ({ label, value, onChange }: { label: string; value: string; onChange: (v: string) => void }) => (
  <Field label={label} className="code" inputMode="numeric" autoComplete="one-time-code" pattern="\d{6}" maxLength={6}
    value={value} onChange={(e) => onChange(e.target.value.replace(/\D/g, "").slice(0, 6))} />
);

export const Alert = ({ children }: { children: React.ReactNode }) =>
  children ? <p className="alert" role="alert">{children}</p> : null;

/** Menjalankan aksi form sekali saja, dengan status sibuk dan kode galat dari API. */
export function useAction() {
  const [busy, setBusy] = useState(false);
  const [code, setCode] = useState("");
  async function run(action: () => Promise<void>) {
    setBusy(true); setCode("");
    try { await action(); }
    catch (e) { setCode(e instanceof ApiError ? e.code : "server"); }
    finally { setBusy(false); }
  }
  return { busy, code, run };
}
