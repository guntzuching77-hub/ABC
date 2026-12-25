"use client";
import { useEffect, useRef, useState } from "react";
import { ApiError, get, post } from "../../lib/api";
import { AnswerInput, isAnswered, QuestionMedia, Response, Shown } from "../../lib/answers";
import { Key, useI18n } from "../../lib/i18n";
import { Badge, ScoreList, Scores, Skill, useDates } from "../../lib/kit";
import { RubricBox, RubricResult, useTitle } from "../../lib/learning";
import { MediaPlayer, SaverToggle, useSaver } from "../../lib/media";
import { Outbox } from "../../lib/outbox";
import { Recorder } from "../../lib/recorder";
import { useMe } from "../../lib/session";
import { Alert, Shell, useAction } from "../../lib/ui";

type Part = { skill: Skill; minutes: number; count: number };
type Mine = { id: string; name: string; note: string | null; opens_at: string | null; closes_at: string | null; sections: Part[]; open: boolean; left: number; limit: number; running: string | null;
  attempts: { id: string; number: number; submitted_at: string; scores: Scores | null }[] };
type Question = Shown & { position: number; response: Response; seq: number };
type View = { id: string; name: string; number: number; status: "in_progress" | "submitted"; sections: (Part & { done: boolean })[]; current: number | null; running: boolean;
  seconds_left: number | null; questions: Question[]; scores: Scores | null };
type Review = { name: string; number: number; scores: Scores | null; answers: (Shown & { position: number; skill: Skill; score: number | null; response: Response; rubric: RubricResult | null })[] };

function Exam({ start, onClose }: { start: View; onClose: () => void }) {
  const { t, error } = useI18n();
  const { busy, code, run } = useAction();
  const [view, setView] = useState(start);
  const [answers, setAnswers] = useState<Record<number, Response>>({});
  const [blobs, setBlobs] = useState<Record<number, Blob>>({});
  const [at, setAt] = useState(0);
  const [status, setStatus] = useState<"saved" | "saving" | "offline">("saved");
  const [refused, setRefused] = useState("");
  const [left, setLeft] = useState<number | null>(null);
  const [recording, setRecording] = useState(false);
  const [saver, setSaver] = useSaver();
  const box = useRef<Outbox | null>(null);
  const ending = useRef(false);

  const show = async (next: View) => {
    const waiting = (await box.current?.load()) ?? new Map();
    const own: Record<number, Response> = {}, sound: Record<number, Blob> = {};
    for (const q of next.questions) {
      const kept = waiting.get(q.position);
      own[q.position] = kept && kept.seq > q.seq && !kept.blob ? kept.response ?? null : q.response;
      if (kept?.blob) sound[q.position] = kept.blob;
    }
    setAnswers(own); setBlobs(sound); setAt(0); setView(next);
    ending.current = false;
  };
  useEffect(() => {
    const made = new Outbox(start.id, setStatus, (why) => { if (why !== "section_closed") setRefused(why); });
    box.current = made;
    show(start);
    return () => made.stop();
  }, []); // eslint-disable-line

  // Jam di layar hanya penunjuk; yang menentukan adalah jam server.
  useEffect(() => {
    if (!view.running || view.seconds_left === null) { setLeft(null); return; }
    const end = performance.now() + view.seconds_left * 1000;
    const tick = () => setLeft(Math.max(0, Math.ceil((end - performance.now()) / 1000)));
    tick();
    const timer = setInterval(tick, 500);
    return () => clearInterval(timer);
  }, [view]);

  const finish = () => run(async () => {
    ending.current = true;
    await box.current!.flush();
    try { await show(await post<View>(`/attempts/${view.id}/sections/${view.current}/finish`)); }
    catch (e) { ending.current = false; throw e; }
  });
  useEffect(() => {
    if (left !== 0 || !view.running || ending.current) return;
    // Beri waktu rekaman yang sedang berjalan untuk berhenti, lalu tutup bagian ini.
    ending.current = true;
    const close = async () => {
      await new Promise((done) => setTimeout(done, recording ? 1500 : 300));
      for (let wait = 2000; ; wait = Math.min(wait * 2, 30_000)) {
        try { await box.current!.flush(); await show(await post<View>(`/attempts/${view.id}/sections/${view.current}/finish`)); return; }
        catch (e) { if (e instanceof ApiError && e.status !== 0 && e.status < 500) { await show(await get<View>(`/attempts/${view.id}`)).catch(() => {}); return; } await new Promise((done) => setTimeout(done, wait)); }
      }
    };
    setRecording(false);
    close();
  }, [left]); // eslint-disable-line
  useEffect(() => {
    if (!view.running) return;
    const warn = (e: BeforeUnloadEvent) => { if (status !== "saved") e.preventDefault(); };
    window.addEventListener("beforeunload", warn);
    return () => window.removeEventListener("beforeunload", warn);
  }, [view.running, status]);

  const q = view.questions[at];
  const done = (x: Question) => !!blobs[x.position] || isAnswered(x, answers[x.position]);
  const answer = (r: Response) => { setAnswers({ ...answers, [q.position]: r }); box.current!.add(q.position, { response: r }); };

  if (view.status === "submitted") return (
    <div className="exam"><div className="card">
      <h2>{t("allDone")}</h2><p><ScoreList scores={view.scores} /></p>
      <p className="muted">{t("pendingHint")}</p>
      {status !== "saved" && <p className="alert" role="status">{t("stillSending")}</p>}
      <button type="button" className="btn" onClick={onClose}>{t("done")}</button>
    </div></div>
  );
  const part = view.sections[view.current!];
  if (!view.running) return (
    <div className="exam"><div className="card">
      <Alert>{code && error(code)}</Alert>
      <h2>{t("section")} {view.current! + 1} / {view.sections.length}: {t(`sk_${part.skill}`)}</h2>
      <p>{part.count} {t("questionsUnit")}, {part.minutes} {t("minutesUnit")}</p>
      <p className="muted">{t("sectionHint")}</p>
      <button type="button" className="btn" disabled={busy} onClick={() => run(async () => show(await post<View>(`/attempts/${view.id}/sections/${view.current}/start`)))}>{t("startSection")}</button>
      <button type="button" className="linkish" onClick={onClose}>{t("later")}</button>
    </div></div>
  );
  const empty = view.questions.filter((x) => !done(x)).length;
  return (
    <div className="exam">
      <div className="exambar">
        <span>{t(`sk_${part.skill}`)} ({view.current! + 1}/{view.sections.length})</span>
        <span className={left !== null && left <= 60 ? "clock soon" : "clock"} role="timer">{left === null ? "–" : `${Math.floor(left / 60)}:${String(left % 60).padStart(2, "0")}`}</span>
        <small className={status === "offline" ? "recording-now" : "muted"} role="status">{t(`save_${status}`)}</small>
      </div>
      <Alert>{(code || refused) && error(code || refused)}</Alert>
      <div className="dots" role="group" aria-label={t("questions")}>{view.questions.map((x, n) => (
        <button key={x.position} type="button" disabled={recording} className={done(x) ? "filled" : ""} aria-current={n === at} aria-label={`${t("question")} ${n + 1}${done(x) ? `, ${t("answered")}` : ""}`} onClick={() => setAt(n)}>{n + 1}</button>
      ))}</div>
      {q && <div className="card" key={q.position}>
        <small className="muted">{t("question")} {at + 1} / {view.questions.length} · {t(`qk_${q.kind}`)}</small>
        {q.media_id && <><SaverToggle value={saver} onChange={setSaver} /><QuestionMedia id={q.media_id} saver={saver} /></>}
        <AnswerInput q={q} value={answers[q.position] ?? null} onChange={answer} name={`q${q.position}`} disabled={left === 0} />
        {q.kind === "recording" && <Recorder key={`${view.current}-${left === 0}`} max={q.max_seconds!} saved={answers[q.position]?.media_id ?? null} local={blobs[q.position] ?? null} onBusy={setRecording}
          onRecorded={(blob) => { setRefused(""); setBlobs((old) => ({ ...old, [q.position]: blob })); box.current!.add(q.position, { blob }, 0); }} />}
      </div>}
      <div className="steps">
        <button type="button" className="btn outline" disabled={at === 0 || recording} onClick={() => setAt(at - 1)}>{t("prev")}</button>
        {at < view.questions.length - 1 ? <button type="button" className="btn" disabled={recording} onClick={() => setAt(at + 1)}>{t("next")}</button>
          : <button type="button" className="btn" disabled={busy || recording} onClick={() => { if (window.confirm(empty ? `${empty} ${t("askFinishEmpty")}` : t("askFinish"))) finish(); }}>{t("finishSection")}</button>}
      </div>
    </div>
  );
}

function MyReview({ id, onClose }: { id: string; onClose: () => void }) {
  const { t, error } = useI18n();
  const { code, run } = useAction();
  const title = useTitle();
  const [row, setRow] = useState<Review | null>(null);
  useEffect(() => { run(async () => setRow(await get<Review>(`/attempts/${id}/review`))); }, [id]); // eslint-disable-line
  return (
    <div className="card wide">
      <Alert>{code && error(code)}</Alert>
      {row && <><h2>{title(row.name)}</h2><p><ScoreList scores={row.scores} /></p>
        {row.answers.map((a) => (
          <div className="block" key={a.position}>
            <div className="line"><span>{a.position + 1}. {t(`sk_${a.skill}`)}</span><Badge kind={a.score === null ? "pending" : a.score === 1 ? "active" : a.score === 0 ? "inactive" : "ready"}>{a.score === null ? t("notGraded") : a.score === 1 ? t("right") : a.score === 0 ? t("wrong") : t("partly")}</Badge></div>
            {a.media_id && <QuestionMedia id={a.media_id} saver />}
            <AnswerInput q={a} value={a.response} onChange={() => {}} disabled name={`r${a.position}`} />
            {a.kind === "recording" && a.response?.media_id && <MediaPlayer id={a.response.media_id} kind="recording" saver />}
            {a.rubric && <RubricBox row={a.rubric} />}
          </div>
        ))}</>}
      <div className="actions"><button type="button" className="linkish" onClick={onClose}>{t("close")}</button></div>
    </div>
  );
}

export default function Tests() {
  const { t, error } = useI18n();
  const { time } = useDates();
  const { busy, code, run } = useAction();
  const [me] = useMe();
  const [rows, setRows] = useState<Mine[] | null>(null);
  const [exam, setExam] = useState<View | null>(null);
  const [review, setReview] = useState("");
  const load = async () => setRows(await get<Mine[]>("/my/assessments"));
  useEffect(() => { if (me) run(load); }, [me]); // eslint-disable-line
  if (exam) return <Shell title={exam.name}><Exam start={exam} onClose={() => { setExam(null); run(load); }} /></Shell>;
  return (
    <Shell title={t("tests")} sub={t("testsSub")} back={{ href: "/", label: t("back") }}>
      <Alert>{code && error(code)}</Alert>
      {review ? <MyReview id={review} onClose={() => setReview("")} /> : <>
        {rows?.length === 0 && <div className="card"><p className="muted">{t("noTests")}</p></div>}
        <div className="shop">{rows?.map((r) => (
          <div className="card" key={r.id} data-testid="my-assessment">
            <h2>{r.name}</h2>
            {r.note && <p className="muted">{r.note}</p>}
            <ul className="history">{r.sections.map((s, n) => <li key={n}>{t(`sk_${s.skill}` as Key)}: {s.count} {t("questionsUnit")}, {s.minutes} {t("minutesUnit")}</li>)}</ul>
            {r.opens_at && !r.open && r.left > 0 && <span className="muted">{t("opensAt")}: {time(r.opens_at)}</span>}
            {r.closes_at && <span className="muted">{t("closesAt")}: {time(r.closes_at)}</span>}
            {r.attempts.map((a) => <div key={a.id}><small className="muted">{t("attempt")} {a.number}, {time(a.submitted_at)}</small><br /><ScoreList scores={a.scores} /> <button type="button" className="linkish" onClick={() => setReview(a.id)}>{t("seeAnswers")}</button></div>)}
            {(r.running || (r.open && r.left > 0)) ? <button type="button" className="btn small-btn" disabled={busy} onClick={() => run(async () => setExam(await post<View>(`/assessments/${r.id}/attempts`)))}>{t(r.running ? "continueTest" : "startTest")}</button>
              : <span className="muted">{t(r.left === 0 ? "noAttemptsLeft" : "notOpen")}</span>}
          </div>
        ))}</div>
      </>}
    </Shell>
  );
}
