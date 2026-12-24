"use client";
import { useEffect, useState } from "react";
import { get, patch, remove, upload } from "./api";
import { useI18n } from "./i18n";
import { Alert, Field, useAction } from "./ui";

const FIELDS = ["nisn", "gender", "birth_date", "toefl_type", "toefl_score", "toefl_date"] as const;
export type StudentProfile = Record<(typeof FIELDS)[number], string | number | null> & {
  id: string; code: string; name: string; email: string | null; phone: string | null; has_certificate: boolean;
  classes: { from: string; to: string | null; name: string; grade: number | null; level: string; school: string }[];
};
const MAX_CERTIFICATE = 2 * 1024 * 1024;

function History({ rows }: { rows: StudentProfile["classes"] }) {
  const { t, lang } = useI18n();
  const day = (v: string) => new Date(v).toLocaleDateString(lang, { dateStyle: "medium" });
  return (
    <div>
      <strong>{t("classHistory")}</strong>
      {rows.length === 0 && <p className="muted">{t("empty")}</p>}
      <ul className="history">
        {rows.map((c) => (
          <li key={c.from + c.name}><b>{c.name}</b> · {c.level}{c.grade ? ` ${c.grade}` : ""} · {c.school}
            <small className="muted">{day(c.from)} – {c.to ? day(c.to) : t("present")}</small></li>
        ))}
      </ul>
    </div>
  );
}

/** Profil untuk dibaca siswa sendiri atau orang tuanya. */
export function ProfileCard({ path, title }: { path: string; title?: string }) {
  const { t, error, lang } = useI18n();
  const { code, run } = useAction();
  const [p, setP] = useState<StudentProfile | null>(null);
  useEffect(() => { run(async () => setP(await get<StudentProfile>(path))); }, [path]); // eslint-disable-line
  if (!p) return <Alert>{code && error(code)}</Alert>;
  const date = (v: string | number | null) => (v ? new Date(`${v}T00:00:00`).toLocaleDateString(lang, { dateStyle: "long" }) : null);
  const facts: [string, React.ReactNode][] = [
    [t("h_code"), p.code], [t("email"), p.email], [t("phone"), p.phone], ["NISN", p.nisn],
    [t("gender"), p.gender && t(p.gender === "L" ? "male" : "female")], [t("birthDate"), date(p.birth_date)],
    ["TOEFL", p.toefl_type && [p.toefl_type, p.toefl_score, date(p.toefl_date)].filter((v) => v !== null).join(" · ")],
  ];
  return (
    <div className={title ? "card" : "panel"}>
      {title && <h2>{title}</h2>}
      <dl className="facts">{facts.filter(([, v]) => v).map(([k, v]) => <div key={k}><dt>{k}</dt><dd>{v}</dd></div>)}</dl>
      {p.has_certificate && <a href={`/api/users/${p.id}/certificate`} download>{t("downloadCertificate")}</a>}
      <History rows={p.classes} />
    </div>
  );
}

/** Isian profil siswa untuk pengelola sekolah. */
export function ProfileForm({ id, onSaved }: { id: string; onSaved: () => void }) {
  const { t, error } = useI18n();
  const { busy, code, run } = useAction();
  const [p, setP] = useState<StudentProfile | null>(null);
  const [file, setFile] = useState<File | null>(null);
  const [tooBig, setTooBig] = useState(false);
  useEffect(() => { run(async () => setP(await get<StudentProfile>(`/users/${id}/profile`))); }, [id]); // eslint-disable-line
  if (!p) return <Alert>{code && error(code)}</Alert>;
  const set = (key: (typeof FIELDS)[number], value: string) => setP({ ...p, [key]: value });
  return (
    <form className="profile" onSubmit={(e) => {
      e.preventDefault();
      run(async () => {
        await patch(`/users/${id}/profile`, Object.fromEntries(FIELDS.map((f) => [f, p[f] === "" ? null : p[f]])));
        if (file) await upload(`/users/${id}/certificate`, file);
        onSaved();
      });
    }}>
      <h3>{t("studentProfile")}</h3>
      <Alert>{code && error(code)}</Alert>
      <div className="grid2">
        <Field label="NISN" required={false} inputMode="numeric" pattern="[0-9]{10}" maxLength={10} title={t("hintNisn")}
          value={p.nisn ?? ""} onChange={(e) => set("nisn", e.target.value)} />
        <label className="field">{t("gender")}
          <select value={p.gender ?? ""} onChange={(e) => set("gender", e.target.value)}>
            <option value="">{t("choose")}</option><option value="L">{t("male")}</option><option value="P">{t("female")}</option>
          </select>
        </label>
        <Field label={t("birthDate")} type="date" required={false} value={p.birth_date ?? ""} onChange={(e) => set("birth_date", e.target.value)} />
      </div>
      <h3>{t("toefl")}</h3>
      <div className="grid2">
        <label className="field">{t("toeflType")}
          <select value={p.toefl_type ?? ""} onChange={(e) => set("toefl_type", e.target.value)}>
            <option value="">{t("choose")}</option>
            {["ITP", "iBT", "Junior", "Primary"].map((v) => <option key={v}>{v}</option>)}
          </select>
        </label>
        <Field label={t("score")} type="number" min={0} max={990} step={0.5} required={false} value={p.toefl_score ?? ""} onChange={(e) => set("toefl_score", e.target.value)} />
        <Field label={t("testDate")} type="date" required={false} value={p.toefl_date ?? ""} onChange={(e) => set("toefl_date", e.target.value)} />
        <label className="field">{t("certificate")}
          <input type="file" accept="application/pdf,image/png,image/jpeg,image/webp" onChange={(e) => {
            const chosen = e.target.files?.[0];
            const big = !!chosen && chosen.size > MAX_CERTIFICATE;
            setTooBig(big);
            if (big) e.target.value = "";
            setFile(chosen && !big ? chosen : null);
          }} />
        </label>
      </div>
      <p className={tooBig ? "alert" : "muted"} role={tooBig ? "alert" : undefined}>{t("certificateHint")}</p>
      {p.has_certificate && (
        <div className="actions">
          <a className="linkish" href={`/api/users/${id}/certificate`} download>{t("downloadCertificate")}</a>
          <button type="button" className="linkish danger" disabled={busy} onClick={() => {
            if (window.confirm(t("confirmDelete"))) run(async () => {
              await remove(`/users/${id}/certificate`);
              setP({ ...p, has_certificate: false });
            });
          }}>{t("removeCertificate")}</button>
        </div>
      )}
      <History rows={p.classes} />
      <button className="btn" disabled={busy}>{t("saveProfile")}</button>
    </form>
  );
}
