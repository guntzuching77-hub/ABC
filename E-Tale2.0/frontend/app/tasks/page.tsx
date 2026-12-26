"use client";
import { useEffect, useState } from "react";
import { get, post } from "../../lib/api";
import { useI18n } from "../../lib/i18n";
import { Badge, Listing, useDates } from "../../lib/kit";
import { useMe } from "../../lib/session";
import { TaskForm } from "../../lib/students";
import { Column, IconButton } from "../../lib/table";
import { Alert, Shell, useAction } from "../../lib/ui";

type Row = { id: string; code: string; name: string; kind: "task" | "recommendation"; class: string | null; teacher: string; note: string | null; due_on: string; status: "active" | "cancelled";
  students: number; done: number; late: number; created_at: string; can_cancel: boolean };
type Detail = Row & { items: { id: string; student: string; status: "open" | "done" | "cancelled"; opened_at: string | null; completed_at: string | null; due_on: string; rescheduled: boolean; late: boolean }[] };

export default function Tasks() {
  const { t, error } = useI18n();
  const { day, time } = useDates();
  const { busy, code, run } = useAction();
  const [me] = useMe();
  const [rows, setRows] = useState<Row[] | null>(null);
  const [open, setOpen] = useState<Detail | null>(null);
  const [adding, setAdding] = useState(false);
  const teacher = me?.roles.some((r) => r.role === "teacher");
  const load = async () => setRows(await get<Row[]>("/tasks"));
  useEffect(() => { if (me) run(load); }, [me]); // eslint-disable-line
  const columns: Column<Row>[] = [
    { label: t("h_code"), sort: "code", render: (r) => <span className="mono">{r.code}</span> },
    { label: t("title"), sort: "name", render: (r) => <span className="stamp"><strong>{r.name}</strong><Badge kind={r.kind === "task" ? "pending" : "ready"}>{t(`k_${r.kind}`)}</Badge></span> },
    { label: t("givenTo"), render: (r) => r.class ?? `${r.students} ${t("students").toLowerCase()}` },
    ...(teacher ? [] : [{ label: t("teachers"), sort: "teacher", render: (r: Row) => r.teacher }]),
    { label: t("dueOn"), sort: "due_on", render: (r) => day(r.due_on) },
    { label: t("completedBy"), sort: "done", render: (r) => `${r.done} / ${r.students}` },
    { label: t("late"), sort: "late", render: (r) => r.late },
    { label: t("h_status"), sort: "status", render: (r) => <Badge kind={r.status}>{t(`ts_${r.status}`)}</Badge> },
    { label: t("h_actions"), render: (r) => <div className="actions">
      <IconButton icon="view" tip={t("seeProgress")} name={r.name} disabled={busy} onClick={() => run(async () => { setOpen(await get<Detail>(`/tasks/${r.id}`)); window.scrollTo({ top: 0 }); })} />
      {r.can_cancel && <IconButton icon="cross" danger tip={t("cancelTask")} name={r.name} disabled={busy} onClick={() => { if (window.confirm(t("askCancelTask"))) run(async () => { await post(`/tasks/${r.id}/cancel`); setOpen(null); await load(); }); }} />}
    </div> },
  ];
  return (
    <Shell title={t("tasks")} sub={t("tasksSub")} back={{ href: "/", label: t("back") }}>
      <Alert>{code && error(code)}</Alert>
      {adding && <TaskForm onSaved={() => { setAdding(false); run(load); }} onClose={() => setAdding(false)} />}
      {open && <div className="card wide"><h2>{open.name}</h2>
        <p className="muted">{t("givenTo")} {open.class ?? `${open.students} ${t("students").toLowerCase()}`} · {t("dueOn")}: {day(open.due_on)}</p>
        {open.note && <p className="pre">{open.note}</p>}
        <div className="scroll" tabIndex={0} role="region" aria-label={t("tableArea")}><table className="data"><thead><tr>{[t("student"), t("h_status"), t("openedAt"), t("completedAt"), t("dueOn")].map((h) => <th key={h}>{h}</th>)}</tr></thead><tbody>
          {open.items.map((i) => <tr key={i.id}><td data-label={t("student")}>{i.student}</td>
            <td data-label={t("h_status")}><Badge kind={i.status === "done" ? "active" : i.status === "open" ? "pending" : "cancelled"}>{t(`si_${i.status}`)}</Badge>{i.late && <> <Badge kind="overdue">{t("late")}</Badge></>}</td>
            <td data-label={t("openedAt")}>{time(i.opened_at)}</td><td data-label={t("completedAt")}>{time(i.completed_at)}</td>
            <td data-label={t("dueOn")}><span className="stamp">{day(i.due_on)}{i.rescheduled && <small>{t("rescheduled")}</small>}</span></td></tr>)}
        </tbody></table></div>
        <div className="actions"><button type="button" className="linkish" onClick={() => setOpen(null)}>{t("close")}</button></div></div>}
      <Listing rows={rows} columns={columns} testid="task" statuses={[["active", t("ts_active")], ["cancelled", t("ts_cancelled")]]} onAdd={teacher ? () => setAdding(true) : undefined} />
    </Shell>
  );
}
