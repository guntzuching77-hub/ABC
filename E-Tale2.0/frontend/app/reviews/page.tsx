"use client";
import { useEffect, useState } from "react";
import { get, post } from "../../lib/api";
import { AnswerInput, QuestionMedia, Response, Shown } from "../../lib/answers";
import { Key, useI18n } from "../../lib/i18n";
import { Area, Badge, Tabs, useDates } from "../../lib/kit";
import { RubricBox, RubricResult, useTitle } from "../../lib/learning";
import { MediaPlayer } from "../../lib/media";
import { useMe } from "../../lib/session";
import { Column, DataTable, IconButton, useList } from "../../lib/table";
import { Alert, Shell, useAction } from "../../lib/ui";

const STEPS = [0, 25, 50, 75, 100];
type Row = { id: string; attempt_id: string; position: number; student: string; name: string; skill: string; kind: string; submitted_at: string; auto: string | null };
type Detail = Shown & { attempt_id: string; position: number; student: string; name: string; response: Response; guide: string | null; proposal_waiting: boolean; history: RubricResult[];
  rubric: { version: number; is_draft: boolean; dimensions: { key: string; name: string; name_en: string; weight: number }[]; descriptors: Record<string, string> } };

/** LRN-05, RUB-02: guru memberi nilai per dimensi; nilai akhir dihitung dari bobotnya. */
function Scoring({ row, onSaved, onClose }: { row: Row; onSaved: () => void; onClose: () => void }) {
  const { t, error, lang } = useI18n();
  const { busy, code, run } = useAction();
  const title = useTitle();
  const path = `/reviews/${row.attempt_id}/${row.position}`;
  const [data, setData] = useState<Detail | null>(null);
  const [marks, setMarks] = useState<Record<string, { score: number; note: string }>>({});
  const [feedback, setFeedback] = useState("");
  useEffect(() => { run(async () => setData(await get<Detail>(path))); }, [path]); // eslint-disable-line
  if (!data) return <Alert>{code && error(code)}</Alert>;
  const dims = data.rubric.dimensions;
  const full = dims.every((d) => marks[d.key]);
  const total = full ? Math.round(dims.reduce((n, d) => n + marks[d.key].score * d.weight, 0)) / 100 : null;
  const proposal = data.history.find((h) => h.status === "proposed" && h.method === "auto");
  return (
    <div className="card wide">
      <h2>{data.student}: {title(data.name)}</h2>
      <Alert>{code && error(code)}</Alert>
      {data.media_id && <QuestionMedia id={data.media_id} saver={false} />}
      <h3>{t("studentAnswer")}</h3>
      <AnswerInput q={data} value={data.response} onChange={() => {}} disabled name="review" />
      {data.response?.media_id && <MediaPlayer id={data.response.media_id} kind="recording" saver={false} />}
      {data.guide && <p className="muted">{t("gradingGuide")}: {data.guide}</p>}
      {data.proposal_waiting && <p className="hint">{t("proposalNote")} <button type="button" className="linkish" disabled={busy} onClick={() => run(async () => setData(await get<Detail>(`${path}?proposal=true`)))}>{t("seeProposal")}</button></p>}
      {data.history.length > 0 && <details open={!!proposal}><summary>{t("history")}</summary>{data.history.map((h) => <div key={h.id} className="history-row"><Badge kind={h.status === "final" ? "active" : h.status === "failed" ? "overdue" : "ready"}>{t(`rs_${h.status}` as Key)}</Badge>{h.total !== null && <RubricBox row={h} />}</div>)}
        {proposal && <button type="button" className="linkish left" onClick={() => { setMarks(Object.fromEntries(proposal.dimensions.map((d) => [d.key, { score: d.score, note: d.note ?? "" }]))); setFeedback(proposal.feedback ?? ""); }}>{t("useProposal")}</button>}</details>}
      <form className="scoring" onSubmit={(e) => { e.preventDefault(); run(async () => {
        await post(path, { dimensions: Object.fromEntries(Object.entries(marks).map(([k, v]) => [k, { score: v.score, note: v.note.trim() || null }])), feedback: feedback.trim() || null });
        onSaved();
      }); }}>
        <h3>{t("rubric")} v{data.rubric.version}{data.rubric.is_draft && <small className="muted"> ({t("draftRubric")})</small>}</h3>
        <details><summary>{t("meaning")}</summary><ul className="history">{STEPS.map((s) => <li key={s}><b>{s}</b>: {data.rubric.descriptors[s]}</li>)}</ul></details>
        {dims.map((d) => (
          <fieldset key={d.key} className="dimension"><legend>{lang === "id" ? d.name : d.name_en} ({d.weight}%)</legend>
            <div className="scale">{STEPS.map((s) => <label key={s} title={data.rubric.descriptors[s]}><input type="radio" name={d.key} required checked={marks[d.key]?.score === s} onChange={() => setMarks({ ...marks, [d.key]: { score: s, note: marks[d.key]?.note ?? "" } })} />{s}</label>)}</div>
            <input type="text" className="noteline" aria-label={`${t("noteEach")}: ${d.name}`} placeholder={t("noteOpt")} maxLength={500} disabled={!marks[d.key]} value={marks[d.key]?.note ?? ""} onChange={(e) => setMarks({ ...marks, [d.key]: { ...marks[d.key], note: e.target.value } })} />
          </fieldset>
        ))}
        <Area label={t("feedback")} maxLength={2000} value={feedback} onChange={(e) => setFeedback(e.target.value)} />
        <p className="price">{t("totalScore")}: {total ?? "–"}</p>
        <div className="actions"><button className="btn small-btn" disabled={busy || !full}>{t("saveScore")}</button><button type="button" className="linkish" onClick={onClose}>{t("close")}</button></div>
      </form>
    </div>
  );
}

export default function Reviews() {
  const { t, error } = useI18n();
  const { time } = useDates();
  const { code, run } = useAction();
  const title = useTitle();
  const [me] = useMe();
  const [tab, setTab] = useState<"waiting" | "done">("waiting");
  const [rows, setRows] = useState<(Row & { code: string })[]>([]);
  const [open, setOpen] = useState<Row | null>(null);
  const list = useList(rows, "");
  const load = async () => setRows((await get<Row[]>(`/reviews?done=${tab === "done"}`)).map((r) => ({ ...r, code: r.student })));
  useEffect(() => { if (me) run(load); }, [me, tab]); // eslint-disable-line
  const columns: Column<Row>[] = [
    { label: t("student"), sort: "code", render: (r) => <strong>{r.student}</strong> },
    { label: t("title"), sort: "name", render: (r) => <span className="stamp">{title(r.name)}<small>{t(`sk_${r.skill}` as Key)} · {t(`qk_${r.kind}` as Key)}</small></span> },
    { label: t("h_time"), sort: "submitted_at", render: (r) => time(r.submitted_at) },
    { label: t("h_status"), render: (r) => (r.auto ? <Badge kind={r.auto === "final" ? "active" : r.auto === "failed" ? "overdue" : "ready"}>{t(`rs_${r.auto}` as Key)}</Badge> : <Badge kind="pending">{t("waitingTab")}</Badge>) },
    { label: t("h_actions"), render: (r) => <div className="actions"><IconButton icon="edit" tip={t("reviews")} name={r.student} onClick={() => { setOpen(r); window.scrollTo({ top: 0 }); }} /></div> },
  ];
  return (
    <Shell title={t("reviews")} sub={t("reviewsSub")} back={{ href: "/", label: t("back") }}>
      <Alert>{code && error(code)}</Alert>
      {open ? <Scoring key={open.id} row={open} onClose={() => setOpen(null)} onSaved={() => { setOpen(null); run(load); }} /> : <>
        <Tabs value={tab} onChange={setTab} items={[["waiting", t("waitingTab")], ["done", t("doneTab")]]} />
        <div className="card"><DataTable columns={columns} rows={list.view} sort={list.sort} onSort={list.setSort} page={list.page} size={list.size} total={list.total} onPage={list.setPage} onSize={list.setSize} testid="review" /></div>
      </>}
    </Shell>
  );
}
