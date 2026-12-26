"use client";
import { useEffect, useState } from "react";
import { get, post } from "../../lib/api";
import { useI18n } from "../../lib/i18n";
import { Badge, useDates } from "../../lib/kit";
import { useMe } from "../../lib/session";
import { MessageForm } from "../../lib/students";
import { Nothing } from "../../lib/table";
import { Alert, Shell, useAction } from "../../lib/ui";

type Row = { id: string; body: string; at: string; from?: string; read_at?: string | null; to?: string | null; students?: number; read?: number };

/** LRN-06: siswa membaca pesan guru; guru melihat pesan yang dikirimnya. */
export default function Messages() {
  const { t, error } = useI18n();
  const { time } = useDates();
  const { code, run } = useAction();
  const [me] = useMe();
  const [rows, setRows] = useState<Row[] | null>(null);
  const [writing, setWriting] = useState(false);
  const [sent, setSent] = useState(0);
  const teacher = me?.roles.some((r) => r.role === "teacher");
  const load = async () => {
    const found = await get<Row[]>("/messages");
    setRows(found);
    if (!teacher) await Promise.all(found.filter((r) => !r.read_at).map((r) => post(`/messages/${r.id}/read`)));
  };
  useEffect(() => { if (me) run(load); }, [me]); // eslint-disable-line
  return (
    <Shell title={t("messages")} sub={t("messagesSub")} back={{ href: "/", label: t("back") }}>
      <Alert>{code && error(code)}</Alert>
      {sent > 0 && <p className="ok" role="status">{t("sentOk").replace("{n}", String(sent))}</p>}
      {teacher && (writing ? <MessageForm onSent={(n) => { setSent(n); setWriting(false); run(load); }} onClose={() => setWriting(false)} />
        : <button type="button" className="btn small-btn" onClick={() => { setSent(0); setWriting(true); }}>{t("sendMessage")}</button>)}
      <div className="card">
        {rows?.length === 0 && <Nothing list="message" />}
        {rows?.map((r) => (
          <article className="org" key={r.id} data-testid="message">
            <div className="line"><strong>{r.from ?? `${t("sentTo")} ${r.to ?? `${r.students} ${t("students").toLowerCase()}`}`}</strong>
              {teacher ? <small className="muted">{r.read} / {r.students} {t("readBy")}</small> : !r.read_at && <Badge kind="ready">{t("unread")}</Badge>}</div>
            <p className="pre">{r.body}</p><small className="muted">{time(r.at)}</small>
          </article>
        ))}
      </div>
    </Shell>
  );
}
