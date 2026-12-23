"use client";
import { useState } from "react";
import { useI18n } from "./i18n";
import { Field } from "./ui";

export const PROFILE = ["npsn", "level", "ownership", "accreditation", "permit_number", "permit_date", "address",
  "village", "district", "city", "province", "postal_code", "phone", "email", "website", "principal_name",
  "contact_name", "contact_phone"] as const;
export type Profile = Partial<Record<(typeof PROFILE)[number], string | null>>;
export type LogoChange = File | "remove" | null;
export const MAX_LOGO = 500 * 1024;

export const logoUrl = (school: { id: string; updated_at: string }) =>
  `/api/schools/${school.id}/logo?v=${encodeURIComponent(school.updated_at)}`;

const PHONE = "\\+?[0-9\\(\\) \\-]{6,20}";

/** Isian profil sekolah. Semuanya boleh dikosongkan. */
export function SchoolFields({ value, onChange, current, logo, onLogo }: {
  value: Profile; onChange: (v: Profile) => void; current?: string; logo: LogoChange; onLogo: (v: LogoChange) => void;
}) {
  const { t } = useI18n();
  const [tooBig, setTooBig] = useState(false);
  const input = (key: keyof Profile, props: React.InputHTMLAttributes<HTMLInputElement> = {}) => (
    <Field label={t(`p_${key}`)} required={false} value={value[key] ?? ""} {...props}
      onChange={(e) => onChange({ ...value, [key]: e.target.value })} />
  );
  const choice = (key: keyof Profile, options: [string, string][]) => (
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
        {choice("level", [...same(["TK", "SD", "SMP", "SMA", "SMK"]), ["Terpadu", t("integrated")], ["Lainnya", t("other")]])}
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
      {current && logo !== "remove" && !(logo instanceof File) && (
        <div className="logorow">
          {/* eslint-disable-next-line @next/next/no-img-element */}
          <img className="logo big" src={current} alt={t("secLogo")} />
          <button type="button" className="linkish" onClick={() => onLogo("remove")}>{t("removeLogo")}</button>
        </div>
      )}
      <label className="field">{t("chooseLogo")}
        <input type="file" accept="image/png,image/jpeg,image/webp" onChange={(e) => {
          const file = e.target.files?.[0];
          const big = !!file && file.size > MAX_LOGO;
          setTooBig(big);
          if (big) e.target.value = "";
          onLogo(file && !big ? file : null);
        }} />
      </label>
      <p className={tooBig ? "alert" : "muted"} role={tooBig ? "alert" : undefined}>{t("logoHint")}</p>
    </>
  );
}
