"use client";
import { useEffect, useState } from "react";
import { useRouter } from "next/navigation";
import { ApiError, get, post } from "../../lib/api";
import { useI18n } from "../../lib/i18n";
import { Alert, Field, Logout, Shell, useAction } from "../../lib/ui";

export default function Password() {
  const { t, error } = useI18n();
  const router = useRouter();
  const { busy, code, run } = useAction();
  const [current, setCurrent] = useState("");
  const [next, setNext] = useState("");
  const [done, setDone] = useState(false);
  const [forced, setForced] = useState(false);
  useEffect(() => {
    get<{ must_change_password: boolean }>("/auth/me").then((m) => setForced(m.must_change_password))
      .catch(() => router.replace("/login"));
  }, []); // eslint-disable-line

  return (
    <Shell title={t("changeMine")} sub={forced ? t("mustChange") : undefined}
      back={forced ? undefined : { href: "/", label: t("back") }} right={forced ? undefined : <Logout />}>
      <form className="card" onSubmit={(e) => {
        e.preventDefault(); setDone(false);
        run(async () => {
          try { await post("/auth/password", { current_password: current, new_password: next }); }
          catch (err) {
            if (err instanceof ApiError && err.status === 401) return router.replace("/login");
            throw err;
          }
          setCurrent(""); setNext(""); setDone(true);
          if (forced) router.replace("/");
        });
      }}>
        <Field label={t("currentPassword")} type="password" autoComplete="current-password" value={current} onChange={(e) => setCurrent(e.target.value)} />
        <Field label={t("newPassword")} type="password" autoComplete="new-password" minLength={8} maxLength={128}
          placeholder={t("min8")} value={next} onChange={(e) => setNext(e.target.value)} />
        <Alert>{code && error(code)}</Alert>
        {done && <p className="ok" role="status">{t("changed")}</p>}
        <button className="btn" disabled={busy}>{t("save")}</button>
      </form>
    </Shell>
  );
}
