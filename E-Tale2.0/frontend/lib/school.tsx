"use client";
import { useState } from "react";
import { brandStyle } from "./brand";
import { useI18n } from "./i18n";
import { useLevels } from "./levels";
import { Field } from "./ui";

export const PROFILE = ["npsn", "level", "ownership", "accreditation", "permit_number", "permit_date", "address",
  "village", "district", "city", "province", "postal_code", "phone", "email", "website", "principal_name",
  "contact_name", "contact_phone", "color"] as const;
export type Profile = Partial<Record<(typeof PROFILE)[number], string | null>>;
export type LogoChange = File | "remove" | null;
export const MAX_LOGO = 500 * 1024;

export const logoUrl = (school: { id: string; updated_at: string }) =>
  `/api/schools/${school.id}/logo?v=${encodeURIComponent(school.updated_at)}`;

const PHONE = "\\+?[0-9\\(\\) \\-]{6,20}";

/** Isian profil sekolah. Semuanya boleh dikosongkan. */
export function SchoolFields({ value, onChange, current, logo, onLogo, subdomain, onSubdomain }: {
  value: Profile; onChange: (v: Profile) => void; current?: string; logo: LogoChange; onLogo: (v: LogoChange) => void;
  subdomain?: string; onSubdomain?: (v: string) => void;
}) {
  const { t } = useI18n();
  const levels = useLevels();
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
