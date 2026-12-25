"use client";
import { useRouter } from "next/navigation";
import { useEffect, useState } from "react";
import { get, post, put } from "../../lib/api";
import { Key, useI18n } from "../../lib/i18n";
import { Badge, Pick, useDates } from "../../lib/kit";
import { useTitle } from "../../lib/learning";
import { Notice, noticesChanged } from "../../lib/notices";
import { useMe } from "../../lib/session";
import { Alert, Shell, useAction } from "../../lib/ui";

type Choice = { email: boolean; whatsapp: boolean; language: "id" | "en"; has_email: boolean; has_phone: boolean; whatsapp_ready: boolean; whatsapp_allowed: boolean };

/** NTF-03: saluran di luar aplikasi. WhatsApp hanya setelah penerimanya setuju. */
function Preferences() {
  const { t, error } = useI18n();
  const { busy, code, run } = useAction();
  const [row, setRow] = useState<Choice | null>(null);
  useEffect(() => { run(async () => setRow(await get<Choice>("/notifications/preferences"))); }, []); // eslint-disable-line
  if (!row) return <Alert>{code && error(code)}</Alert>;
  const save = (change: Partial<Choice>) => run(async () => setRow(await put<Choice>("/notifications/preferences", change)));
  const blocked = !row.whatsapp_ready ? "whatsappOff" : !row.has_phone ? "noPhone" : !row.whatsapp_allowed ? "whatsappConsent" : null;
  return (
    <div className="card"><h2>{t("channels")}</h2><Alert>{code && error(code)}</Alert>
      <label className="plain"><input type="checkbox" disabled={busy || !row.has_email} checked={row.email && row.has_email} onChange={(e) => save({ email: e.target.checked })} />{t("byEmail")}</label>
      {!row.has_email && <small className="muted">{t("noEmail")}</small>}
      <label className="plain"><input type="checkbox" disabled={busy || (!!blocked && !row.whatsapp)} checked={row.whatsapp} onChange={(e) => save({ whatsapp: e.target.checked })} />{t("byWhatsapp")}</label>
      <small className="muted">{t(blocked ?? "whatsappNote")}</small>
      <Pick label={t("messageLanguage")} value={row.language} disabled={busy} options={[["id", "Bahasa Indonesia"], ["en", "English"]]} onChange={(v) => save({ language: v as "id" })} />
    </div>
  );
}

export default function Notifications() {
  const { t, error } = useI18n();
  const { time, day } = useDates();
  const title = useTitle();
  const router = useRouter();
  const { busy, code, run } = useAction();
  const [me] = useMe();
  const [data, setData] = useState<{ unread: number; items: Notice[] } | null>(null);
  const load = async () => { setData(await get("/notifications")); noticesChanged(); };
  useEffect(() => { if (me) run(load); }, [me]); // eslint-disable-line
  const text = (n: Notice) => (t(`nt_${n.kind}` as Key) ?? n.kind).replace(/\{(\w+)\}/g, (_, k: string) => (k === "due" ? day(String(n.data.due)) : k === "title" ? title(String(n.data.title)) : String(n.data[k] ?? "")));
  return (
    <Shell title={t("notifications")} sub={t("notificationsSub")} back={{ href: "/", label: t("back") }}>
      <Alert>{code && error(code)}</Alert>
      <div className="card">
        {!!data?.unread && <button type="button" className="linkish left" disabled={busy} onClick={() => run(async () => { await post("/notifications/read"); await load(); })}>{t("readAll")}</button>}
        {data?.items.length === 0 && <p className="muted">{t("noNotifications")}</p>}
        {data?.items.map((n) => (
          <button type="button" className={`notice${n.read ? "" : " new"}`} key={n.id} data-testid="notice" onClick={() => run(async () => { if (!n.read) await post(`/notifications/${n.id}/read`); noticesChanged(); if (n.link) router.push(n.link); else await load(); })}>
            <span>{text(n)}</span>{!n.read && <Badge kind="ready">{t("unread")}</Badge>}<small className="muted">{time(n.at)}</small>
          </button>
        ))}
      </div>
      {me && <Preferences />}
    </Shell>
  );
}
