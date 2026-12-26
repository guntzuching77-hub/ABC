"use client";
import Link from "next/link";
import { useEffect, useState } from "react";
import { get } from "../../lib/api";
import { Key, useI18n } from "../../lib/i18n";
import { Filter, SKILLS, Skill, useDates } from "../../lib/kit";
import { StudentProgress } from "../../lib/learning";
import { useMe } from "../../lib/session";
import { MessageForm, Room, TaskForm } from "../../lib/students";
import { Column, DataTable, IconButton, useList } from "../../lib/table";
import { Alert, Shell, useAction } from "../../lib/ui";

type Row = { id: string; code: string; name: string; open: number; done: number; late: number; mastered: number; last_seen: string | null; scores: Record<Skill, number | null> };
type Data = { classes: (Room & { grade: number; teachers: string[] })[]; students: Row[]; to_review: number; late: number; inactive: number };
type Decision = { id: string; at: string; subcompetency: string; rule: string; reason: string; version: number };

/** AC-06: setiap keputusan mesin bisa ditelusuri alasannya. */
function Decisions({ id }: { id: string }) {
  const { t } = useI18n();
  const { time } = useDates();
  const [rows, setRows] = useState<Decision[]>([]);
  useEffect(() => { get<Decision[]>(`/users/${id}/decisions`).then(setRows).catch(() => {}); }, [id]);
  if (!rows.length) return null;
  return <details className="card"><summary>{t("decisions")} ({rows.length})</summary><ul className="history">{rows.map((r) => (
    <li key={r.id}><b>{r.subcompetency}</b>: {t(`r_${r.reason}` as Key) ?? r.reason}<small className="muted">{time(r.at)}, {t("rule")} {r.rule}, {t("paramVersion")} {r.version}</small></li>))}</ul></details>;
}

export default function Teaching() {
  const { t, error } = useI18n();
  const { time } = useDates();
  const { code, run } = useAction();
  const [me] = useMe();
  const [room, setRoom] = useState("");
  const [data, setData] = useState<Data | null>(null);
  const [pupil, setPupil] = useState<Row | null>(null);
  const [form, setForm] = useState<"" | "task" | "message">("");
  const [ok, setOk] = useState(false);
  const list = useList<Row>(data?.students ?? [], "");
  const teacher = me?.roles.some((r) => r.role === "teacher");
  useEffect(() => { if (me) run(async () => setData(await get<Data>(`/teaching${room ? `?class_id=${room}` : ""}`))); }, [me, room]); // eslint-disable-line
  const choose = (row: Row | null) => { setPupil(row); setForm(""); setOk(false); window.scrollTo({ top: 0 }); };
  if (pupil) return (
    <Shell title={pupil.name} sub={pupil.code} back={{ href: "/teaching", label: t("back"), onClick: () => choose(null) }}>
      {ok && <p className="ok" role="status">{t("sentOk").replace("{n}", "1")}</p>}
      <div className="actions">
        {teacher && <><button type="button" className="btn small-btn" onClick={() => { setOk(false); setForm("task"); }}>{t("recommend")}</button>
          <button type="button" className="linkish" onClick={() => { setOk(false); setForm("message"); }}>{t("sendMessage")}</button></>}
        <a className="linkish" href={`/api/reports/student/${pupil.id}/export?format=pdf`}>{t("pdf")}</a>
        <a className="linkish" href={`/api/reports/student/${pupil.id}/export?format=xlsx`}>{t("excel")}</a>
        <button type="button" className="linkish" onClick={() => choose(null)}>{t("close")}</button>
      </div>
      {form === "task" && <TaskForm pupil={pupil} onSaved={() => { setForm(""); setOk(true); }} onClose={() => setForm("")} />}
      {form === "message" && <MessageForm pupil={pupil} onSent={() => { setForm(""); setOk(true); }} onClose={() => setForm("")} />}
      <p className="muted">{t("engineDecides")}</p>
      <StudentProgress id={pupil.id} />
      <Decisions id={pupil.id} />
    </Shell>
  );
  const columns: Column<Row>[] = [
    { label: t("h_code"), sort: "code", render: (r) => <span className="mono">{r.code}</span> },
    { label: t("name"), sort: "name", render: (r) => <span className="stamp"><strong>{r.name}</strong></span> },
    ...SKILLS.map((s): Column<Row> => ({ label: t(`sk_${s}`), render: (r) => r.scores[s] ?? "–" })),
    { label: t("masteredCount"), sort: "mastered", render: (r) => r.mastered },
    { label: t("doneMaterials"), sort: "done", render: (r) => r.done },
    { label: t("late"), sort: "late", render: (r) => r.late },
    { label: t("lastSeen"), sort: "last_seen", render: (r) => (r.last_seen ? time(r.last_seen) : t("neverSeen")) },
    { label: t("h_actions"), render: (r) => <div className="actions"><IconButton icon="chart" tip={t("seeProgress")} name={r.name} onClick={() => choose(r)} /></div> },
  ];
  return (
    <Shell title={t("teaching")} sub={t("teachingSub")} back={{ href: "/", label: t("back") }}>
      <Alert>{code && error(code)}</Alert>
      {data && <>
        <dl className="stats">
          <div className="stat"><dt>{t("students")}</dt><dd>{data.students.length}</dd></div>
          <div className="stat"><dt>{t("waitingReview")}</dt><dd>{data.to_review}</dd>{teacher && data.to_review > 0 && <dd className="note"><Link href="/reviews">{t("reviews")}</Link></dd>}</div>
          <div className="stat"><dt>{t("lateMaterials")}</dt><dd>{data.late}</dd></div>
          <div className="stat"><dt>{t("inactiveStudents")}</dt><dd>{data.inactive}</dd></div>
        </dl>
        <div className="card">
          <div className="toolbar">
            <input type="search" aria-label={t("findCode")} placeholder={t("findCode")} value={list.q} onChange={(e) => list.setQ(e.target.value)} />
            <Filter label={t("classes")} value={room} onChange={setRoom} all={t("allClasses")} options={data.classes.map((c) => [c.id, `${c.name} (${c.students})`] as const)} />
          </div>
          <DataTable columns={columns} rows={list.view} sort={list.sort} onSort={list.setSort} page={list.page} size={list.size} total={list.total} onPage={list.setPage} onSize={list.setSize} testid="pupil" />
        </div>
      </>}
    </Shell>
  );
}
