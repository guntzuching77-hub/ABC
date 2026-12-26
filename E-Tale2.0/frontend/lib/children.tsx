"use client";
import { useEffect, useState } from "react";
import { get, post } from "./api";
import { useI18n } from "./i18n";
import { ProfileCard } from "./profile";
import { StudentProgress } from "./learning";
import { ChildScores } from "./scores";
import { Alert, useAction } from "./ui";

type Child = { id: string; name: string; consent: { granted: boolean; at: string; current: boolean } | null };

export function Children() {
  const { t, error, lang } = useI18n();
  const { busy, code, run } = useAction();
  const [rows, setRows] = useState<Child[]>([]);
  const [open, setOpen] = useState("");
  const [seen, setSeen] = useState("");
  const load = async () => setRows(await get<Child[]>("/children"));
  useEffect(() => { run(load); }, []); // eslint-disable-line
  return (
    <div className="card">
      <h2>{t("myChildren")}</h2>
      <Alert>{code && error(code)}</Alert>
      {rows.length === 0 && <p className="muted">{t("noChildren")}</p>}
      {rows.map((c) => (
        <div className="org" key={c.id}>
          <strong>{c.name}</strong>
          <span className="muted">{t("consentText")}</span>
          <span className="muted">{t("consent")}: <b>{c.consent ? t(c.consent.granted ? "granted" : "refused") : t("noConsent")}</b>
            {c.consent && ` (${new Date(c.consent.at).toLocaleString(lang)})`}</span>
          {c.consent?.granted && !c.consent.current && <p className="hint">{t("oldConsent")} <button className="linkish" disabled={busy} onClick={() => run(async () => { await post(`/users/${c.id}/consent`, { granted: true }); await load(); })}>{t("agreeNew")}</button></p>}
          <div className="actions">
            <button className="linkish" aria-expanded={seen === c.id} onClick={() => setSeen(seen === c.id ? "" : c.id)}>{t(seen === c.id ? "close" : "seeProgress")}</button>
            <button className="linkish" disabled={busy} onClick={() => run(async () => {
              await post(`/users/${c.id}/consent`, { granted: !c.consent?.granted });
              await load();
            })}>{c.consent?.granted ? t("withdraw") : t("agree")}</button>
            <button className="linkish" aria-expanded={open === c.id} onClick={() => setOpen(open === c.id ? "" : c.id)}>{t(open === c.id ? "close" : "studentProfile")}</button>
          </div>
          {seen === c.id ? <StudentProgress id={c.id} /> : <ChildScores id={c.id} />}
          {open === c.id && <ProfileCard path={`/users/${c.id}/profile`} />}
        </div>
      ))}
    </div>
  );
}
