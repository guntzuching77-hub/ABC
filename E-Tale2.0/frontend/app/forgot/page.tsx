"use client";
import Link from "next/link";
import { useState } from "react";
import { post } from "../../lib/api";
import { useI18n } from "../../lib/i18n";
import { Alert, Field, Shell, useAction } from "../../lib/ui";

export default function Forgot() {
  const { t, error } = useI18n();
  const { busy, code, run } = useAction();
  const [email, setEmail] = useState("");
  const [sent, setSent] = useState(false);

  return (
    <Shell title={t("forgotTitle")} sub={t("forgotSub")} back={{ href: "/login", label: t("toLogin") }}>
      <form className="card" onSubmit={(e) => {
        e.preventDefault(); setSent(false);
        run(async () => { await post("/auth/reset/request", { email }); setSent(true); });
      }}>
        <h2>{t("adults")}</h2>
        <Field label={t("email")} type="email" value={email} onChange={(e) => setEmail(e.target.value)} />
        <Alert>{code && error(code)}</Alert>
        {sent && <p className="ok" role="status">{t("linkSent")}</p>}
        <button className="btn" disabled={busy}>{t("sendLink")}</button>
        <p className="muted">{t("phoneOnly")} <Link href="/reset?as=admin">{t("haveCode")}</Link></p>
      </form>
      <div className="card">
        <h2>{t("student")}</h2>
        <p className="muted">{t("askTeacher")}</p>
        <Link className="btn outline" href="/reset">{t("haveCode")}</Link>
      </div>
    </Shell>
  );
}
