"use client";
import { useRouter } from "next/navigation";
import { useEffect, useRef, useState } from "react";
import { get, post, ApiError } from "../../lib/api";
import { useI18n } from "../../lib/i18n";
import { Alert, CodeField, Field, Shell, useAction } from "../../lib/ui";

type Setup = { secret: string; qr: string; recovery_codes: string[] };

export default function Mfa() {
  const { t, error } = useI18n();
  const router = useRouter();
  const { busy, code: problem, run } = useAction();
  const [setup, setSetup] = useState<Setup | null>(null);
  const [ready, setReady] = useState(false);
  const [recovery, setRecovery] = useState(false);
  const [code, setCode] = useState("");
  const started = useRef(false);

  useEffect(() => {
    if (started.current) return; // cegah setup dipanggil dua kali
    started.current = true;
    (async () => {
      try {
        const { configured } = await get<{ configured: boolean }>("/auth/mfa/status");
        if (!configured) setSetup(await post<Setup>("/auth/mfa/setup"));
        setReady(true);
      } catch (e) {
        if (e instanceof ApiError && e.status === 401) router.replace("/login");
        else setReady(true);
      }
    })();
  }, [router]);

  return (
    <Shell title={t("mfaTitle")} sub={setup ? t("mfaSetupSub") : t("mfaSub")} back={{ href: "/login", label: t("cancel") }}>
      {!ready ? <p className="muted">{t("loading")}</p> : (
        <form className="card" onSubmit={(e) => {
          e.preventDefault();
          run(async () => { await post("/auth/mfa/verify", { code }); router.replace("/"); });
        }}>
          {setup && <>
            <img src={setup.qr} alt="QR code" width={190} height={190} style={{ alignSelf: "center" }} />
            <p className="muted center">{t("cantScan")}<br /><span className="mono">{setup.secret}</span></p>
            <p className="muted">{t("recoveryNote")}</p>
            <ul className="codes mono">{setup.recovery_codes.map((c) => <li key={c}>{c}</li>)}</ul>
          </>}
          {recovery
            ? <Field label={t("recoveryCode")} value={code} maxLength={20} autoCapitalize="none" onChange={(e) => setCode(e.target.value)} />
            : <CodeField label={t("appCode")} value={code} onChange={setCode} />}
          <Alert>{problem && error(problem)}</Alert>
          <button className="btn" disabled={busy}>{t("verify")}</button>
          {!setup && <button type="button" className="linkish" onClick={() => { setRecovery(!recovery); setCode(""); }}>
            {recovery ? t("useApp") : t("useRecovery")}
          </button>}
        </form>
      )}
    </Shell>
  );
}
