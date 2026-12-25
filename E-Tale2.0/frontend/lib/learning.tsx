"use client";
import { useEffect, useState } from "react";
import { get } from "./api";
import { Key, useI18n } from "./i18n";
import { Badge, ScoreList, Scores, Skill, useDates } from "./kit";
import { Alert, useAction } from "./ui";

export type Mode = "placement" | "practice" | "check";
export type Step = "placement" | "learn" | "assessment" | "practice" | "reinforcement" | "none" | "review" | "prerequisite" | "wait";
export type MapItem = { id: string; code: string; name: string; is_draft: boolean; status: string; level: number | null; completion: string;
  evidence: { score: number | null; items: number; at: string | null; attempt_id: string | null; late: boolean }; prerequisites: { id: string; name: string; met: boolean }[];
  objectives: string[]; action: Step; reason: string | null; material: { id: string; name: string } | null; due_on: string | null; days_left: number | null;
  rescheduled: boolean; mastered_at: string | null };
export type LearningMap = { student: { id: string; name: string }; skills: { skill: Skill; items: MapItem[] }[] };
export type Progress = { done: number; open: number; late: number; practices: number; badges: { code: string; earned_at: string | null; value: number; target: number }[];
  attempts: { id: string; name: string; mode: string; submitted_at: string; scores: Scores | null; late: boolean }[] };
export type RubricResult = { id: string; status: string; method: "auto" | "teacher"; provider: string | null; scored_by: string | null; version: number; is_draft: boolean; total: number | null;
  feedback: string | null; at: string; error: string | null;
  dimensions: { key: string; name: string; name_en: string; weight: number; score: number; note: string | null; descriptor: string }[] };

const COLOR: Record<string, string> = { locked: "closed", not_assessed: "not_started", in_progress: "in_progress", evidence_pending: "ready", mastered: "active", review_required: "overdue" };

/** Nama assessment buatan mesin dikirim sebagai "practice:reading" supaya bisa diterjemahkan. */
export function useTitle() {
  const { t } = useI18n();
  return (name: string) => {
    const made = /^(placement|practice|check):([a-z]+)$/.exec(name);
    return made ? `${t(`mode_${made[1]}` as Key)} ${t(`sk_${made[2]}` as Key)}` : name;
  };
}

export function Due({ on, left }: { on: string | null; left: number | null }) {
  const { t } = useI18n();
  const { day } = useDates();
  if (!on || left === null) return null;
  return <span className={left < 0 ? "duelate" : "muted"}>{t("dueOn")}: {day(on)} ({left < 0 ? t("late").toLowerCase() : left === 0 ? t("dueToday") : `${left} ${t("daysLeft")}`})</span>;
}

/** LRN-01: peta kemampuan. onAct hanya diisi untuk siswa sendiri. */
export function MapView({ data, busy, onAct, onReschedule }: { data: LearningMap; busy?: boolean; onAct?: (item: MapItem, skill: Skill) => void; onReschedule?: (item: MapItem) => void }) {
  const { t } = useI18n();
  const { day } = useDates();
  const can = (a: Step) => !["none", "prerequisite", "wait"].includes(a);
  return <>{data.skills.filter((g) => g.items.length).map((g) => (
    <section className="card" key={g.skill} aria-label={t(`sk_${g.skill}`)}>
      <div className="line"><h2>{t(`sk_${g.skill}`)}</h2><span className="muted">{g.items.filter((i) => i.status === "mastered").length} / {g.items.length} {t("masteredOf")}</span></div>
      <div className="mapgrid">{g.items.map((i) => (
        <article className={`node ${i.status}`} key={i.id} data-testid="map-item">
          <div className="line"><strong>{i.name}</strong><Badge kind={COLOR[i.status]}>{t(`st_${i.status}` as Key)}</Badge></div>
          <small className="muted">{i.level !== null && `${t("level")} ${i.level} · `}{t(`cp_${i.completion}` as Key)}{i.is_draft && ` · ${t("draftTag")}`}</small>
          {i.evidence.items > 0 && <small>{t("evidence")}: <b>{i.evidence.score ?? "–"}</b> ({i.evidence.items} {t("itemsUnit")}{i.evidence.at && `, ${day(i.evidence.at)}`}{i.evidence.late && `, ${t("late").toLowerCase()}`})</small>}
          {i.prerequisites.length > 0 && <small>{t("requires")}: {i.prerequisites.map((p) => `${p.met ? "✓" : "○"} ${p.name}`).join(", ")}</small>}
          <small>{t("nextStep")}: <b>{t(`act_${i.action}`)}</b>{i.material && `: ${i.material.name}`}</small>
          {i.reason && <small className="muted">{t(`r_${i.reason}` as Key)}</small>}
          <small><Due on={i.due_on} left={i.days_left} /></small>
          {onAct && can(i.action) && <div className="actions">
            <button type="button" className="btn small-btn" disabled={busy} onClick={() => onAct(i, g.skill)}>{t(`act_${i.action}`)}</button>
            {onReschedule && i.due_on && !i.rescheduled && <button type="button" className="linkish" onClick={() => onReschedule(i)}>{t("reschedule")}</button>}
          </div>}
          {i.objectives.length > 0 && <details><summary>{t("objective")}</summary><ul className="history">{i.objectives.map((o) => <li key={o}>{o}</li>)}</ul></details>}
        </article>
      ))}</div>
    </section>
  ))}</>;
}

/** LRN-04: perkembangan, riwayat hasil, dan badges. */
export function ProgressView({ data }: { data: Progress }) {
  const { t } = useI18n();
  const { time, day } = useDates();
  const title = useTitle();
  const earned = data.badges.filter((b) => b.earned_at);
  return <>
    <dl className="stats">{([["doneMaterials", data.done], ["openMaterials", data.open], ["lateMaterials", data.late], ["practicesDone", data.practices]] as const).map(([k, n]) => (
      <div className="stat" key={k}><dt>{t(k)}</dt><dd>{n}</dd></div>))}</dl>
    {earned.length > 0 && <div className="card"><h2>{t("badges")}</h2><BadgeList rows={earned} /></div>}
    <div className="card"><h2>{t("resultsHistory")}</h2>
      {data.attempts.length === 0 && <p className="muted">{t("empty")}</p>}
      <ul className="history">{data.attempts.map((a) => <li key={a.id}><b>{title(a.name)}</b>: <ScoreList scores={a.scores} />{a.late && <> <Badge kind="overdue">{t("late")}</Badge></>}
        <small className="muted" title={day(a.submitted_at)}>{time(a.submitted_at)}</small></li>)}</ul>
    </div>
  </>;
}

export function BadgeList({ rows }: { rows: Progress["badges"] }) {
  const { t } = useI18n();
  const { day } = useDates();
  return <ul className="medals">{rows.map((b) => (
    <li key={b.code} className={b.earned_at ? "earned" : ""}>
      <svg width="28" height="28" viewBox="0 0 24 24" aria-hidden="true"><path d="M12 3l2.700 5.600 6.300.900-4.500 4.300 1 6.200-5.500-2.900L6.500 20l1-6.200L3 9.500l6.300-.900z" fill="currentColor" /></svg>
      <span>{t(`b_${b.code}` as Key)}<small className="muted">{b.earned_at ? day(b.earned_at) : `${b.value} / ${b.target}`}</small></span>
    </li>))}</ul>;
}

/** Nilai rubric per dimensi dengan arti nilainya (AC-14). */
export function RubricBox({ row }: { row: RubricResult }) {
  const { t, lang } = useI18n();
  const { time } = useDates();
  return (
    <div className="panel full">
      <div className="line full"><strong>{t("totalScore")}: {row.total ?? "–"}</strong><small className="muted">{t("scoredBy")} {row.scored_by ?? t(`m_${row.method}`)}, {time(row.at)}</small></div>
      {row.dimensions.length > 0 && <ul className="history">{row.dimensions.map((d) => <li key={d.key}><b>{lang === "id" ? d.name : d.name_en}: {d.score}</b> ({d.weight}%), {d.descriptor}{d.note && <small>{d.note}</small>}</li>)}</ul>}
      {row.feedback && <p className="pre">{row.feedback}</p>}
      <small className="muted">{t("rubric")} v{row.version}{row.is_draft && ` (${t("draftRubric")})`}</small>
    </div>
  );
}

/** Peta dan perkembangan satu siswa, untuk guru, pengelola sekolah, dan orang tua. */
export function StudentProgress({ id }: { id: string }) {
  const { error } = useI18n();
  const { code, run } = useAction();
  const [data, setData] = useState<{ map: LearningMap; progress: Progress } | null>(null);
  useEffect(() => { setData(null); run(async () => {
    const [map, progress] = await Promise.all([get<LearningMap>(`/users/${id}/learning-map`), get<Progress>(`/users/${id}/progress`)]);
    setData({ map, progress });
  }); }, [id]); // eslint-disable-line
  return <><Alert>{code && error(code)}</Alert>{data && <><ProgressView data={data.progress} /><MapView data={data.map} /></>}</>;
}
