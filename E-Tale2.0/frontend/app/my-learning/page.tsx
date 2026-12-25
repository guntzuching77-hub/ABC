"use client";
import { useEffect, useState } from "react";
import { get, put } from "../../lib/api";
import { useI18n } from "../../lib/i18n";
import { Badge, Skill, SKILLS } from "../../lib/kit";
import { Due } from "../../lib/learning";
import { useMe } from "../../lib/session";
import { Job, Reschedule, Study } from "../../lib/study";
import { Alert, Shell, useAction } from "../../lib/ui";

const GOALS = ["school", "exam", "speaking", "travel", "work", "fun"] as const;
type Goals = { goals: string[]; focus: string[]; confidence: Partial<Record<Skill, number>> };
type Item = { id: string; material_id: string; name: string; summary: string | null; skill: Skill; subcompetency: string; status: "open" | "done"; source: "task" | "recommendation" | "engine"; note: string | null;
  teacher: string | null; due_on: string; days_left: number; late: boolean; rescheduled: boolean; opened_at: string | null; completed_at: string | null; usable: boolean };
type Data = { items: Item[]; goals: Goals | null;
  skills: { skill: Skill; total: number; mastered: number; placed: boolean; placement: string | null; practice: string | null; check: string | null }[] };

/** LRN-02: tujuan belajar. Hanya memengaruhi tema; level tetap dari tes awal. */
function GoalsForm({ start, onSaved, onClose }: { start: Goals | null; onSaved: () => Promise<void>; onClose?: () => void }) {
  const { t, error } = useI18n();
  const { busy, code, run } = useAction();
  const [form, setForm] = useState<Goals>(start ?? { goals: [], focus: [], confidence: {} });
  const flip = (key: "goals" | "focus", v: string) => setForm({ ...form, [key]: form[key].includes(v) ? form[key].filter((x) => x !== v) : [...form[key], v] });
  return (
    <form className="card form wideform" onSubmit={(e) => { e.preventDefault(); run(async () => { await put("/my/goals", form); await onSaved(); }); }}>
      <h2>{t("goalsTitle")}</h2><p className="muted">{t("goalsNote")}</p>
      <Alert>{code && error(code)}</Alert>
      <fieldset className="checks"><legend>{t("goalsQ")}</legend>{GOALS.map((g) => <label key={g}><input type="checkbox" checked={form.goals.includes(g)} onChange={() => flip("goals", g)} />{t(`goal_${g}`)}</label>)}</fieldset>
      <fieldset className="checks"><legend>{t("focusQ")}</legend>{SKILLS.map((s) => <label key={s}><input type="checkbox" checked={form.focus.includes(s)} onChange={() => flip("focus", s)} />{t(`sk_${s}`)}</label>)}</fieldset>
      <fieldset className="checks"><legend>{t("confidenceQ")}</legend>{SKILLS.map((s) => (
        <label key={s}>{t(`sk_${s}`)}<select className="tiny" value={form.confidence[s] ?? ""} onChange={(e) => {
          const confidence = { ...form.confidence };
          if (e.target.value) confidence[s] = Number(e.target.value); else delete confidence[s];
          setForm({ ...form, confidence });
        }}><option value="">–</option>{[1, 2, 3, 4, 5].map((n) => <option key={n}>{n}</option>)}</select></label>))}</fieldset>
      <div className="actions"><button className="btn" disabled={busy}>{t("saveChanges")}</button>{onClose && <button type="button" className="linkish" onClick={onClose}>{t("close")}</button>}</div>
    </form>
  );
}

export default function MyLearning() {
  const { t, error } = useI18n();
  const { code, run } = useAction();
  const [me] = useMe();
  const [data, setData] = useState<Data | null>(null);
  const [job, setJob] = useState<Job | null>(null);
  const [goals, setGoals] = useState(false);
  const [move, setMove] = useState<Item | null>(null);
  const load = async () => setData(await get<Data>("/my/learning"));
  useEffect(() => { if (me) run(load); }, [me]); // eslint-disable-line
  if (job) return <Study job={job} onClose={() => { setJob(null); run(load); }} />;
  const card = (i: Item) => (
    <div className="card" key={i.id} data-testid="study-item">
      <div className="line"><Badge kind={i.source === "engine" ? "ready" : "pending"}>{t(`src_${i.source}`)}</Badge>{i.late && <Badge kind="overdue">{t("late")}</Badge>}</div>
      <h2>{i.name}</h2>
      <span className="muted">{t(`sk_${i.skill}`)} · {i.subcompetency}</span>
      {i.teacher && <span className="muted">{t("fromTeacher")} {i.teacher}</span>}
      {i.note && <p className="pre">{i.note}</p>}
      {i.status === "open" && <Due on={i.due_on} left={i.days_left} />}
      {i.usable ? <button type="button" className={`btn small-btn${i.status === "done" ? " outline" : ""}`} onClick={() => setJob({ material: i.material_id })}>{t("openMaterial")}</button> : <span className="muted">{t("notUsable")}</span>}
      {i.status === "open" && !i.rescheduled && <button type="button" className="linkish left" onClick={() => setMove(i)}>{t("reschedule")}</button>}
    </div>
  );
  const open = data?.items.filter((i) => i.status === "open") ?? [], done = data?.items.filter((i) => i.status === "done") ?? [];
  return (
    <Shell title={t("my-learning")} sub={t("myLearningSub")} back={{ href: "/", label: t("back") }}>
      <Alert>{code && error(code)}</Alert>
      {data && (goals || !data.goals) && <GoalsForm start={data.goals} onSaved={async () => { await load(); setGoals(false); }} onClose={data.goals ? () => setGoals(false) : undefined} />}
      {move && <Reschedule key={move.id} name={move.name} path={`/my/items/${move.id}/reschedule`} onDone={async () => { await load(); setMove(null); }} onClose={() => setMove(null)} />}
      {data && <>
        <h2 className="part">{t("todo")}</h2>
        {open.length === 0 && <p className="muted">{t("nothingToDo")}</p>}
        <div className="shop">{open.map(card)}</div>
        <h2 className="part">{t("bySkill")}</h2>
        <div className="shop">{data.skills.map((s) => (
          <div className="card" key={s.skill} data-testid={`skill-${s.skill}`}>
            <h2>{t(`sk_${s.skill}`)}</h2>
            <span className="muted">{s.mastered} / {s.total} {t("masteredOf")}</span>
            <progress className="bar" max={Math.max(s.total, 1)} value={s.mastered} aria-label={t("progress")} />
            {!s.placed || s.placement ? <button type="button" className="btn small-btn" disabled={!s.total} onClick={() => setJob({ mode: "placement", skill: s.skill })}>{t(s.placement ? "continueIt" : "startPlacement")}</button>
              : <button type="button" className="btn small-btn" onClick={() => setJob({ mode: "practice", skill: s.skill })}>{t(s.practice ? "continueIt" : "startPractice")}</button>}
          </div>
        ))}</div>
        {done.length > 0 && <details className="part"><summary>{t("finishedItems")} ({done.length})</summary><div className="shop">{done.map(card)}</div></details>}
        {data.goals && !goals && <button type="button" className="linkish left" onClick={() => setGoals(true)}>{t("editGoals")}</button>}
      </>}
    </Shell>
  );
}
