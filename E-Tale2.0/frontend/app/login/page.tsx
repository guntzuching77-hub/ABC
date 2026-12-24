"use client";
import Link from "next/link";
import { useRouter } from "next/navigation";
import { useState } from "react";
import { get, post } from "../../lib/api";
import { Brand, subdomain } from "../../lib/brand";
import { useI18n } from "../../lib/i18n";
import type { Me } from "../../lib/session";
import { Alert, Field, Shell, useAction } from "../../lib/ui";

/** Masuk lewat alamat sekolah: langsung buka sekolah itu bila memang menjadi haknya. */
async function openSchool() {
  const school = await get<Brand>(`/branding/${subdomain()}`);
  const me = await get<Me>("/auth/me");
  if (me.active_school_id !== school.school_id && me.schools.some((s) => s.id === school.school_id))
    await post("/auth/switch-school", { school_id: school.school_id });
}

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
          if (!res.mfa_required && subdomain()) await openSchool().catch(() => {});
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
