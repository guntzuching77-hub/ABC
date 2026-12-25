"use client";
import { useEffect, useState } from "react";
import { get, patch, post, remove } from "../../lib/api";
import { AnswerInput, isAnswered, QuestionMedia, Response, Shown } from "../../lib/answers";
import { Key, useI18n } from "../../lib/i18n";
import { Badge, difficulties, FormButtons, Listing, Pick, ScoreList, Scores, Skill, useDates, useSkills } from "../../lib/kit";
import { RubricBox, RubricResult, useTitle } from "../../lib/learning";
import { MediaPlayer } from "../../lib/media";
import { useMe } from "../../lib/session";
import { Column, IconButton, Stamps } from "../../lib/table";
import { Alert, Field, Shell, useAction } from "../../lib/ui";

type Section = { skill: Skill; minutes: number; count: number; min_difficulty: number; max_difficulty: number; subcompetency_id: string | null };
type Assessment = Stamps & { id: string; code: string; name: string; note: string | null; status: "draft" | "open" | "closed"; sections: Section[]; minutes: number; questions: number; skills: Skill[];
  classes: { id: string; name: string }[]; opens_at: string | null; closes_at: string | null; attempts: number; can_edit: boolean; can_edit_sections: boolean };
type Line = { id: string; attempt_id: string | null; code: string; student: string; class: string; number: number | null; status: "not_started" | "in_progress" | "submitted"; submitted_at: string | null; scores: Scores | null };
type Review = { id: string; name: string; student: string; number: number; status: string; submitted_at: string | null; scores: Scores | null;
  answers: (Shown & { position: number; skill: Skill; score: number | null; response: Response; code: string; reason: string; key: Record<string, unknown>; rubric: RubricResult | null })[] };
type Room = { id: string; name: string; teachers: { id: string }[] };

const local = (iso: string | null) => (iso ? new Date(new Date(iso).getTime() - new Date(iso).getTimezoneOffset() * 60_000).toISOString().slice(0, 16) : "");
const iso = (value: string) => (value ? new Date(value).toISOString() : null);

function Editor({ start, me, onDone, onClose }: { start: Assessment | null; me: string; onDone: () => Promise<void>; onClose: () => void }) {
  const { t, error } = useI18n();
  const { busy, code, run } = useAction();
  const skills = useSkills();
  const [rooms, setRooms] = useState<Room[]>([]);
  const [subs, setSubs] = useState<{ id: string; name: string; skill: string; status: string }[]>([]);
  const [pool, setPool] = useState<number[]>([]);
  const [form, setForm] = useState({ title: start?.name ?? "", note: start?.note ?? "", opens: local(start?.opens_at ?? null), closes: local(start?.closes_at ?? null), class_ids: start?.classes.map((c) => c.id) ?? [] });
  const [sections, setSections] = useState<Section[]>(start?.sections ?? [{ skill: "reading", minutes: 15, count: 10, min_difficulty: 1, max_difficulty: 10, subcompetency_id: null }]);
  const locked = !!start && !start.can_edit_sections;
  const body = () => ({ title: form.title || "---", note: form.note, sections, class_ids: form.class_ids, opens_at: iso(form.opens), closes_at: iso(form.closes) });
  useEffect(() => {
    get<Room[]>("/classes").then((all) => setRooms(all.filter((c) => c.teachers.some((x) => x.id === me)))).catch(() => {});
    get<typeof subs>("/subcompetencies").then(setSubs).catch(() => {});
  }, []); // eslint-disable-line
  useEffect(() => {
    const timer = setTimeout(() => { post<number[]>("/assessments/pool", { ...body(), class_ids: ["00000000-0000-0000-0000-000000000000"], opens_at: null, closes_at: null }).then(setPool).catch(() => setPool([])); }, 400);
    return () => clearTimeout(timer);
  }, [sections]); // eslint-disable-line
  const set = (n: number, v: Partial<Section>) => setSections(sections.map((s, i) => (i === n ? { ...s, ...v } : s)));
  return (
    <form className="card form wideform" onSubmit={(e) => {
      e.preventDefault();
      run(async () => { if (start) await patch(`/assessments/${start.id}`, body()); else await post("/assessments", body()); await onDone(); });
    }}>
      <h2>{start ? `${t("edit")}: ${start.code}` : t("newAssessment")}</h2>
      <Alert>{code && error(code)}</Alert>
      <Field label={t("title")} minLength={3} maxLength={160} value={form.title} onChange={(e) => setForm({ ...form, title: e.target.value })} />
      <Field label={t("noteStudents")} required={false} maxLength={500} value={form.note} onChange={(e) => setForm({ ...form, note: e.target.value })} />
      <fieldset><legend>{t("classes")}</legend>{rooms.length === 0 && <span className="muted">{t("noClassTaught")}</span>}{rooms.map((c) => (
        <label className="plain" key={c.id}><input type="checkbox" checked={form.class_ids.includes(c.id)} onChange={(e) => setForm({ ...form, class_ids: e.target.checked ? [...form.class_ids, c.id] : form.class_ids.filter((x) => x !== c.id) })} />{c.name}</label>
      ))}</fieldset>
      <div className="grid2">
        <Field label={t("opensAt")} type="datetime-local" required={false} value={form.opens} onChange={(e) => setForm({ ...form, opens: e.target.value })} />
        <Field label={t("closesAt")} type="datetime-local" required={false} value={form.closes} onChange={(e) => setForm({ ...form, closes: e.target.value })} />
      </div>
      <h3>{t("sections")}</h3>
      {locked && <p className="muted">{t("sectionsLocked")}</p>}
      {sections.map((s, n) => (
        <fieldset className="block" key={n} disabled={locked}>
          <legend>{t("section")} {n + 1}</legend>
          <div className="grid2" style={{ width: "100%" }}>
            <Pick label={t("skill")} value={s.skill} options={skills} onChange={(v) => set(n, { skill: v as Skill, subcompetency_id: null })} />
            <Pick label={t("subcompetencyOpt")} empty={t("all")} value={s.subcompetency_id ?? ""} options={subs.filter((x) => x.skill === s.skill && x.status === "active").map((x) => [x.id, x.name] as const)} onChange={(v) => set(n, { subcompetency_id: v || null })} />
            <Field label={t("minutes")} type="number" min={1} max={180} value={s.minutes || ""} onChange={(e) => set(n, { minutes: Number(e.target.value) })} />
            <Field label={t("questionCount")} type="number" min={1} max={100} value={s.count || ""} onChange={(e) => set(n, { count: Number(e.target.value) })} />
            <Pick label={t("fromDifficulty")} value={String(s.min_difficulty)} options={difficulties} onChange={(v) => set(n, { min_difficulty: Number(v), max_difficulty: Math.max(Number(v), s.max_difficulty) })} />
            <Pick label={t("toDifficulty")} value={String(s.max_difficulty)} options={difficulties} onChange={(v) => set(n, { max_difficulty: Number(v), min_difficulty: Math.min(Number(v), s.min_difficulty) })} />
          </div>
          <div className="line" style={{ width: "100%" }}><span className={pool[n] !== undefined && pool[n] < s.count ? "alert" : "muted"}>{t("available")}: {pool[n] ?? "…"} {t("questionsUnit")}</span>
            {sections.length > 1 && !locked && <IconButton icon="trash" tip={t("del")} name={String(n + 1)} danger onClick={() => setSections(sections.filter((_, i) => i !== n))} />}</div>
        </fieldset>
      ))}
      {!locked && sections.length < 12 && <button type="button" className="chip" onClick={() => setSections([...sections, { ...sections[sections.length - 1], subcompetency_id: null }])}>+ {t("section")}</button>}
      <FormButtons busy={busy || form.class_ids.length === 0} onClose={onClose} />
    </form>
  );
}

function ReviewView({ id, onClose }: { id: string; onClose: () => void }) {
  const { t, error } = useI18n();
  const { time } = useDates();
  const { code, run } = useAction();
  const title = useTitle();
  const [row, setRow] = useState<Review | null>(null);
  useEffect(() => { run(async () => setRow(await get<Review>(`/attempts/${id}/review`))); }, [id]); // eslint-disable-line
  const key = (a: Review["answers"][number]) => {
    const k = a.key as { options?: string[]; correct?: number | boolean; blanks?: string[][]; pairs?: string[][]; words?: string[]; guide?: string };
    return k.options ? k.options[k.correct as number] : k.blanks ? k.blanks.map((b) => b.join(" / ")).join(" | ") : k.pairs ? k.pairs.map((p) => p.join(" = ")).join(" | ") : k.words ? k.words.join(" ") : typeof k.correct === "boolean" ? t(k.correct ? "isTrue" : "isFalse") : k.guide || "–";
  };
  return (
    <div className="card wide">
      <Alert>{code && error(code)}</Alert>
      {row && <>
        <h2>{row.student}: {title(row.name)}</h2>
        <p className="muted">{t("attempt")} {row.number} · {time(row.submitted_at)}</p>
        <p><ScoreList scores={row.scores} /></p>
        {row.answers.map((a) => (
          <div className="block" key={a.position}>
            <div className="line"><span>{a.position + 1}. {t(`sk_${a.skill}`)} · {a.code}</span><Badge kind={a.score === null ? "pending" : a.score === 1 ? "active" : a.score === 0 ? "inactive" : "ready"}>{a.score === null ? t("notGraded") : `${Math.round(a.score * 100)}%`}</Badge></div>
            {a.media_id && <QuestionMedia id={a.media_id} saver />}
            <AnswerInput q={a} value={a.response} onChange={() => {}} disabled name={`r${a.position}`} />
            {a.kind === "recording" && a.response?.media_id && <MediaPlayer id={a.response.media_id} kind="recording" saver={false} />}
            {a.rubric && <RubricBox row={a.rubric} />}
            {!isAnswered(a, a.response) && <small className="muted">{t("notAnswered")}</small>}
            <p className="muted">{t(["essay", "recording"].includes(a.kind) ? "gradingGuide" : "answerKey")}: <b>{key(a)}</b><br /><small>{t("whyChosen")}: {a.reason}</small></p>
          </div>
        ))}
      </>}
      <div className="actions"><button type="button" className="linkish" onClick={onClose}>{t("close")}</button></div>
    </div>
  );
}

function Results({ row, onClose }: { row: Assessment; onClose: () => void }) {
  const { t, error } = useI18n();
  const { time } = useDates();
  const { code, run } = useAction();
  const [lines, setLines] = useState<Line[] | null>(null);
  const [open, setOpen] = useState("");
  useEffect(() => { run(async () => setLines((await get<{ items: Line[] }>(`/assessments/${row.id}/results`)).items)); }, [row.id]); // eslint-disable-line
  type Shown = Line & { name: string };
  const columns: Column<Shown>[] = [
    { label: t("h_code"), sort: "code", render: (r) => <span className="mono">{r.code}</span> },
    { label: t("role_student"), sort: "name", render: (r) => <span className="stamp"><strong>{r.name}</strong><small>{r.class}</small></span> },
    { label: t("attempt"), sort: "number", render: (r) => r.number ?? "–" },
    { label: t("h_status"), sort: "status", render: (r) => <span className="stamp"><Badge kind={r.status === "submitted" ? "active" : r.status}>{t(`at_${r.status}`)}</Badge>{r.submitted_at && <small>{time(r.submitted_at)}</small>}</span> },
    { label: t("scores"), render: (r) => <ScoreList scores={r.scores} /> },
    { label: t("h_actions"), render: (r) => <div className="actions">{r.attempt_id && <IconButton icon="view" tip={t("seeAnswers")} name={r.name} onClick={() => setOpen(r.attempt_id!)} />}</div> },
  ];
  if (open) return <ReviewView id={open} onClose={() => setOpen("")} />;
  return <>
    <Alert>{code && error(code)}</Alert>
    <div className="line"><h2>{t("results")}: {row.name}</h2><span className="actions"><a className="linkish" href={`/api/assessments/${row.id}/results/export`}>{t("exportExcel")}</a><button type="button" className="linkish" onClick={onClose}>{t("close")}</button></span></div>
    <Listing testid="result" columns={columns} rows={lines && lines.map((l) => ({ ...l, name: l.student }))} statuses={(["not_started", "in_progress", "submitted"] as const).map((s) => [s, t(`at_${s}`)] as const)} />
  </>;
}

export default function Assessments() {
  const { t, error } = useI18n();
  const { time } = useDates();
  const { busy, code, run } = useAction();
  const [me] = useMe();
  const [rows, setRows] = useState<Assessment[] | null>(null);
  const [form, setForm] = useState<{ row: Assessment | null } | null>(null);
  const [seen, setSeen] = useState<Assessment | null>(null);
  const teacher = !!me?.roles.some((r) => r.role === "teacher");
  const load = async () => setRows(await get<Assessment[]>("/assessments"));
  useEffect(() => { if (me) run(load); }, [me]); // eslint-disable-line
  const act = (f: () => Promise<unknown>) => run(async () => { try { await f(); } finally { await load(); } });
  const columns: Column<Assessment>[] = [
    { label: t("h_code"), sort: "code", render: (r) => <span className="mono">{r.code}</span> },
    { label: t("title"), sort: "name", render: (r) => <span className="stamp"><strong>{r.name}</strong><small>{r.classes.map((c) => c.name).join(", ")}</small></span> },
    { label: t("sections"), render: (r) => <span className="stamp">{r.skills.map((s) => t(`sk_${s}` as Key)).join(", ")}<small>{r.questions} {t("questionsUnit")} · {r.minutes} {t("minutesUnit")}</small></span> },
    { label: t("schedule"), sort: "opens_at", render: (r) => <span className="stamp">{r.opens_at ? time(r.opens_at) : t("anytime")}<small>{r.closes_at ? `${t("until")} ${time(r.closes_at)}` : t("noClosing")}</small></span> },
    { label: t("h_status"), sort: "status", render: (r) => <Badge kind={r.status === "open" ? "active" : r.status}>{t(`as_${r.status}`)}</Badge> },
    { label: t("attemptsDone"), sort: "attempts", render: (r) => r.attempts },
    { label: t("h_updated"), sort: "updated", render: (r) => <span className="stamp">{r.updated_by}<small>{time(r.updated_at)}</small></span> },
    { label: t("h_actions"), render: (r) => <div className="actions">
      {r.status !== "draft" && <IconButton icon="chart" tip={t("results")} name={r.name} onClick={() => setSeen(r)} />}
      {r.can_edit && <IconButton icon="edit" tip={t("edit")} name={r.name} onClick={() => setForm({ row: r })} />}
      {r.can_edit && r.status !== "open" && <IconButton icon="on" tip={t("openIt")} name={r.name} disabled={busy} onClick={() => { if (window.confirm(`${r.name}\n${t("askOpen")}`)) act(() => post(`/assessments/${r.id}/status`, { status: "open" })); }} />}
      {r.can_edit && r.status === "open" && <IconButton icon="off" tip={t("closeIt")} name={r.name} disabled={busy} onClick={() => { if (window.confirm(`${r.name}\n${t("askClose")}`)) act(() => post(`/assessments/${r.id}/status`, { status: "closed" })); }} />}
      {r.can_edit_sections && <IconButton icon="trash" tip={t("del")} name={r.name} danger disabled={busy} onClick={() => { if (window.confirm(`${r.name}: ${t("confirmDelete")}`)) act(() => remove(`/assessments/${r.id}`)); }} />}
    </div> },
  ];
  return (
    <Shell title={t("assessments")} sub={t("assessmentsSub")} back={{ href: "/", label: t("back") }}>
      <Alert>{code && error(code)}</Alert>
      {form && me ? <Editor start={form.row} me={me.id} onClose={() => setForm(null)} onDone={async () => { setForm(null); await load(); }} />
        : seen ? <Results row={seen} onClose={() => { setSeen(null); run(load); }} />
        : <Listing rows={rows} columns={columns} testid="assessment" statuses={(["draft", "open", "closed"] as const).map((s) => [s, t(`as_${s}`)] as const)} onAdd={teacher ? () => setForm({ row: null }) : undefined} />}
    </Shell>
  );
}
