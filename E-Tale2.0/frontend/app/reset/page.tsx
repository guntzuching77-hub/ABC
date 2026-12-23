"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { post } from "../../lib/api";
import { useI18n } from "../../lib/i18n";
import { Alert, CodeField, Field, Shell, useAction } from "../../lib/ui";

export default function Reset() {
  const { t, error } = useI18n();
  const { busy, code: problem, run } = useAction();
  const [mode, setMode] = useState<{ token: string; admin: boolean }>({ token: "", admin: false });
  const [identifier, setIdentifier] = useState("");
  const [code, setCode] = useState("");
  const [password, setPassword] = useState("");
  const [done, setDone] = useState(false);

  useEffect(() => {
    const read = () => setMode({
      token: new URLSearchParams(location.hash.slice(1)).get("token") ?? "",
      admin: new URLSearchParams(location.search).get("as") === "admin",
    });
    read();
    addEventListener("hashchange", read);
    return () => removeEventListener("hashchange", read);
  }, []);

  return (
    <Shell title={t("newTitle")} sub={mode.token ? t("linkSub") : t("codeSub")} back={{ href: "/forgot", label: t("back") }}>
      {done ? (
        <div className="card"><p className="ok" role="status">{t("saved")}</p><Link className="btn" href="/login">{t("signIn")}</Link></div>
      ) : (
        <form className="card" onSubmit={(e) => {
          e.preventDefault();
          run(async () => {
            if (mode.token) await post("/auth/reset/confirm", { token: mode.token, new_password: password });
            else await post(mode.admin ? "/auth/reset/confirm" : "/auth/reset/otp", { identifier, code, new_password: password });
            setDone(true);
          });
        }}>
          {!mode.token && <>
            <Field label={t("identifier")} autoComplete="username" value={identifier} onChange={(e) => setIdentifier(e.target.value)} />
            <CodeField label={t("code6")} value={code} onChange={setCode} />
          </>}
          <Field label={t("newPassword")} type="password" autoComplete="new-password" minLength={8} maxLength={128}
            placeholder={t("min8")} value={password} onChange={(e) => setPassword(e.target.value)} />
          <Alert>{problem && error(problem)}</Alert>
          <button className="btn" disabled={busy}>{t("save")}</button>
        </form>
      )}
    </Shell>
  );
}
