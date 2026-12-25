"use client";
import { useState } from "react";
import { GUIDES } from "../../lib/guides";
import { Key, useI18n } from "../../lib/i18n";
import { Tabs } from "../../lib/kit";
import { useMe } from "../../lib/session";
import { Shell } from "../../lib/ui";

/** Panduan untuk role pengguna ini. Super Admin bisa membuka semua, untuk melatih sekolah. */
export default function Help() {
  const { t, lang } = useI18n();
  const [me] = useMe();
  const [chosen, setChosen] = useState("");
  const n = lang === "id" ? 0 : 1;
  const own = [...new Set(me?.roles.map((r) => r.role) ?? [])];
  const roles = own.includes("super_admin") ? ["super_admin", ...Object.keys(GUIDES).filter((r) => r !== "super_admin")] : own;
  const role = chosen || roles[0];
  return (
    <Shell title={t("help")} sub={t("helpSub")} back={{ href: "/", label: t("back") }}>
      {roles.length > 1 && <Tabs value={role} onChange={setChosen} items={roles.map((r) => [r, t(`role_${r}` as Key)] as const)} />}
      {role && GUIDES[role]?.map((g) => (
        <section className="card wide" key={g.title[0]}><h2>{g.title[n]}</h2><ol className="steplist">{g.steps.map((s) => <li key={s[0]}>{s[n]}</li>)}</ol></section>
      ))}
      <button type="button" className="btn small-btn noprint" onClick={() => window.print()}>{t("print")}</button>
    </Shell>
  );
}
