"use client";
import { useState } from "react";
import { brandStyle } from "./brand";
import { useI18n } from "./i18n";
import { useLevels } from "./levels";
import { Field } from "./ui";

export const PROFILE = ["npsn", "level", "ownership", "accreditation", "permit_number", "permit_date", "address",
  "village", "district", "city", "province", "postal_code", "phone", "email", "website", "principal_name",
  "contact_name", "contact_phone", "color"] as const;
export const FOUNDATION_PROFILE = ["full_name", "phone", "email", "address"] as const;
export type Profile = Partial<Record<(typeof PROFILE)[number] | (typeof FOUNDATION_PROFILE)[number], string | null>>;
export type LogoChange = File | "remove" | null;
export const MAX_LOGO = 500 * 1024;

export const logoUrl = (school: { id: string; updated_at: string }) =>
  `/api/schools/${school.id}/logo?v=${encodeURIComponent(school.updated_at)}`;

export const foundationImage = (foundation: { id: string; updated_at: string }, image: "photo" | "logo") =>
  `/api/foundations/${foundation.id}/${image}?v=${encodeURIComponent(foundation.updated_at)}`;

const PHONE = "\\+?[0-9\\(\\) \\-]{6,20}";

/** Foto dari HP bisa beberapa MB: dikecilkan di browser. Data lokasi di dalam foto ikut terbuang. */
async function shrink(file: File): Promise<File> {
  try {
    const image = await createImageBitmap(file);
    const scale = Math.min(1, 600 / Math.max(image.width, image.height));
    const canvas = document.createElement("canvas");
    canvas.width = Math.max(1, Math.round(image.width * scale));
    canvas.height = Math.max(1, Math.round(image.height * scale));
    const draw = canvas.getContext("2d")!;
    draw.fillStyle = "#fff"; // latar foto transparan
    draw.fillRect(0, 0, canvas.width, canvas.height);
    draw.drawImage(image, 0, 0, canvas.width, canvas.height);
    const blob = await new Promise<Blob | null>((done) => canvas.toBlob(done, "image/jpeg", 0.85));
    return blob ? new File([blob], "foto.jpg", { type: blob.type }) : file;
  } catch {
    return file; // bukan gambar: server yang menolak dengan pesan yang jelas
  }
}

/** Pilih, ganti, atau hapus satu gambar. */
function ImagePicker({ current, value, onChange, label, clear, alt, photo }: {
  current?: string; value: LogoChange; onChange: (v: LogoChange) => void; label: string; clear: string; alt: string; photo?: boolean;
}) {
  const { t } = useI18n();
  const [tooBig, setTooBig] = useState(false);
  return (
    <>
      {current && value !== "remove" && !(value instanceof File) && (
        <div className="logorow">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img className={photo ? "logo big photo" : "logo big"} src={current} alt={alt} />
          <button type="button" className="linkish" onClick={() => onChange("remove")}>{clear}</button>
        </div>
      )}
      <label className="field">{label}
        <input type="file" accept="image/png,image/jpeg,image/webp" onChange={async (e) => {
          const input = e.target;
          const picked = input.files?.[0];
          const file = picked && photo ? await shrink(picked) : picked;
          const big = !!file && file.size > MAX_LOGO;
          setTooBig(big);
          if (big) input.value = "";
          onChange(file && !big ? file : null);
        }} />
      </label>
      <p className={tooBig ? "alert" : "muted"} role={tooBig ? "alert" : undefined}>{t(photo && !tooBig ? "photoHint" : "logoHint")}</p>
    </>
  );
}

/** Data pengurus dan kontak yayasan. Semuanya boleh dikosongkan. */
export function FoundationFields({ value, onChange, current, photo, onPhoto, currentLogo, logo, onLogo }: {
  value: Profile; onChange: (v: Profile) => void; current?: string; photo: LogoChange; onPhoto: (v: LogoChange) => void;
  currentLogo?: string; logo: LogoChange; onLogo: (v: LogoChange) => void;
}) {
  const { t } = useI18n();
  const input = (key: (typeof FOUNDATION_PROFILE)[number], props: React.InputHTMLAttributes<HTMLInputElement>) => (
    <Field label={t(`f_${key}`)} required={false} value={value[key] ?? ""} {...props}
      onChange={(e) => onChange({ ...value, [key]: e.target.value })} />
  );
  return (
    <>
      <h3>{t("f_logo")}</h3>
      <ImagePicker current={currentLogo} value={logo} onChange={onLogo} label={t("chooseLogo")} clear={t("removeLogo")} alt={t("f_logo")} />
      <h3>{t("f_person")}</h3>
      <div className="grid2">
        <div className="wide">{input("full_name", { maxLength: 120, autoComplete: "off" })}</div>
        {input("phone", { type: "tel", pattern: PHONE })}
        {input("email", { type: "email", maxLength: 254 })}
        <div className="wide">{input("address", { maxLength: 255 })}</div>
      </div>
      <ImagePicker photo current={current} value={photo} onChange={onPhoto} label={t("choosePhoto")} clear={t("removePhoto")} alt={t("f_photo")} />
    </>
  );
}

/** Isian profil sekolah. Semuanya boleh dikosongkan. */
export function SchoolFields({ value, onChange, current, logo, onLogo, subdomain, onSubdomain }: {
  value: Profile; onChange: (v: Profile) => void; current?: string; logo: LogoChange; onLogo: (v: LogoChange) => void;
  subdomain?: string; onSubdomain?: (v: string) => void;
}) {
  const { t } = useI18n();
  const levels = useLevels();
  const input = (key: (typeof PROFILE)[number], props: React.InputHTMLAttributes<HTMLInputElement> = {}) => (
    <Field label={t(`p_${key}`)} required={false} value={value[key] ?? ""} {...props}
      onChange={(e) => onChange({ ...value, [key]: e.target.value })} />
  );
  const choice = (key: (typeof PROFILE)[number], options: [string, string][]) => (
    <label className="field">{t(`p_${key}`)}
      <select value={value[key] ?? ""} onChange={(e) => onChange({ ...value, [key]: e.target.value })}>
        <option value="">{t("choose")}</option>
        {options.map(([v, label]) => <option key={v} value={v}>{label}</option>)}
      </select>
    </label>
  );
  const same = (list: string[]) => list.map((v) => [v, v] as [string, string]);

  return (
    <>
      <h3>{t("secIdentity")}</h3>
      <div className="grid2">
        {input("npsn", { inputMode: "numeric", pattern: "[0-9]{8}", maxLength: 8, title: t("hintNpsn") })}
        {choice("level", [...levels.filter((l) => l.status === "active" || l.code === value.level).map((l) => [l.code, `${l.code} – ${l.name}`] as [string, string]), ["Terpadu", t("integrated")], ["Lainnya", t("other")]])}
        {choice("ownership", [["negeri", t("public")], ["swasta", t("private")]])}
        {choice("accreditation", [...same(["A", "B", "C"]), ["Belum", t("notYet")]])}
        {input("permit_number", { maxLength: 100 })}
        {input("permit_date", { type: "date" })}
      </div>
      <h3>{t("secAddress")}</h3>
      <div className="grid2">
        <div className="wide">{input("address", { maxLength: 255 })}</div>
        {input("village", { maxLength: 80 })}
        {input("district", { maxLength: 80 })}
        {input("city", { maxLength: 80 })}
        {input("province", { maxLength: 80 })}
        {input("postal_code", { inputMode: "numeric", pattern: "[0-9]{5}", maxLength: 5 })}
      </div>
      <h3>{t("secContact")}</h3>
      <div className="grid2">
        {input("phone", { type: "tel", pattern: PHONE })}
        {input("email", { type: "email", maxLength: 254 })}
        <div className="wide">{input("website", { maxLength: 200, placeholder: "www.sekolah.sch.id" })}</div>
        {input("principal_name", { maxLength: 120 })}
        {input("contact_name", { maxLength: 120 })}
        {input("contact_phone", { type: "tel", pattern: PHONE })}
      </div>
      <h3>{t("secLogo")}</h3>
      <ImagePicker current={current} value={logo} onChange={onLogo} label={t("chooseLogo")} clear={t("removeLogo")} alt={t("secLogo")} />
      <h3>{t("secIdentityLook")}</h3>
      <div className="grid2">
        <div className="field">{t("p_color")}
          <label className="plain"><input type="checkbox" checked={!!value.color} onChange={(e) => onChange({ ...value, color: e.target.checked ? "#224a78" : "" })} /> {t("useColor")}</label>
          {value.color && (
            <div className="colorrow">
              <input type="color" aria-label={t("p_color")} value={value.color} onChange={(e) => onChange({ ...value, color: e.target.value })} />
              <span className="swatch" style={brandStyle(value.color)}>{t("colorPreview")}</span>
            </div>
          )}
        </div>
        {subdomain !== undefined && (
          <div>
            <Field label={t("subdomain")} required={false} disabled={!onSubdomain} minLength={3} maxLength={40} pattern="[a-z0-9][a-z0-9\\-]*[a-z0-9]"
              value={subdomain} onChange={(e) => onSubdomain?.(e.target.value.toLowerCase())} />
            <p className="muted small">{t("subdomainHint")}</p>
          </div>
        )}
      </div>
    </>
  );
}
