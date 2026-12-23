"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { post } from "../../lib/api";
import { useI18n } from "../../lib/i18n";
import { Alert, Field, Shell, useAction } from "../../lib/ui";

export default function Login() {
  const { t, error } = useI18n();
  const router = useRouter();
  const { busy, code, run } = useAction();
  const [identifier, setIdentifier] = useState("");
  const [password, setPassword] = useState("");

  return (
    <Shell title={t("welcome")} sub={t("loginSub")}>
      <form className="card" onSubmit={(e) => {
        e.preventDefault();
        run(async () => {
          const res = await post<{ mfa_required: boolean }>("/auth/login", { identifier, password });
          router.replace(res.mfa_required ? "/mfa" : "/");
        });
      }}>
        <Field label={t("identifier")} placeholder={t("identifierHint")} autoComplete="username"
          value={identifier} onChange={(e) => setIdentifier(e.target.value)} />
        <Field label={t("password")} type="password" autoComplete="current-password"
          value={password} onChange={(e) => setPassword(e.target.value)} />
        <div style={{ textAlign: "right" }}><Link href="/forgot">{t("forgotLink")}</Link></div>
        <Alert>{code && <>{error(code)}{code === "bad_credentials" && <><br />{t("e_lockHint")}</>}</>}</Alert>
        <button className="btn" disabled={busy}>{t("signIn")}</button>
      </form>
      <p className="muted center">{t("studentHelp")}</p>
    </Shell>
  );
}
