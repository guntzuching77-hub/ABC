"use client";
import { useEffect, useState } from "react";
import { AnswerInput, isAnswered, QuestionMedia, Response, Shown } from "./answers";
import { get, post, upload } from "./api";
import { Key, useI18n } from "./i18n";
import { ScoreList, Scores, Skill, today } from "./kit";
import { Mode } from "./learning";
import { Material, MaterialView } from "./material";
import { SaverToggle, useSaver } from "./media";
import { Recorder } from "./recorder";
import { Alert, Field, Shell, useAction } from "./ui";

type Session = { id: string; mode: Mode; skill: Skill; subcompetency: string | null; status: "in_progress" | "submitted"; question: (Shown & { position: number; response: Response; seq: number }) | null;
  number: number; at_most: number; reason: string | null; scores: Scores | null; late: boolean; feedback: { score: number | null; key: string } | null };
type Hint = { wrong?: number; starts?: string[]; pair?: [string, string]; first?: string };
export type Job = { material: string } | { mode: Mode; skill: Skill; sub?: string };

/** Mengerjakan yang dipilih siswa: membaca materi, atau tes awal, latihan, dan assessment adaptif. */
export function Study({ job, onClose }: { job: Job; onClose: () => void }) {
  return "material" in job ? <Reading id={job.material} onClose={onClose} /> : <Adaptive job={job} onClose={onClose} />;
}

function Reading({ id, onClose }: { id: string; onClose: () => void }) {
  const { t, error } = useI18n();
  const { busy, code, run } = useAction();
  const [row, setRow] = useState<(Material & { study: { open: boolean } | null }) | null>(null);
  useEffect(() => { run(async () => setRow(await get(`/materials/${id}`))); }, [id]); // eslint-disable-line
  return (
    <Shell title={row?.shown.title ?? t("openMaterial")}>
      <Alert>{code && error(code)}</Alert>
      {row && <MaterialView row={row}>
        {row.study && !row.study.open && <p className="ok">{t("alreadyDone")}</p>}
        <div className="actions">
          {row.study?.open && <button type="button" className="btn small-btn" disabled={busy} onClick={() => run(async () => { await post(`/materials/${id}/complete`); onClose(); })}>{t("markDone")}</button>}
          <button type="button" className="linkish" onClick={onClose}>{t("close")}</button>
        </div>
      </MaterialView>}
      {!row && code && <button type="button" className="btn small-btn" onClick={onClose}>{t("close")}</button>}
    </Shell>
  );
}

/** ADP-01, LRN-03: satu soal setiap kali; soal berikutnya dipilih server setelah jawaban dinilai. */
function Adaptive({ job, onClose }: { job: { mode: Mode; skill: Skill; sub?: string }; onClose: () => void }) {
  const { t, error } = useI18n();
  const { busy, code, run } = useAction();
  const [view, setView] = useState<Session | null>(null);
  const [next, setNext] = useState<Session | null>(null); // hasil latihan ditampilkan dulu, baru pindah soal
  const [answer, setAnswer] = useState<Response>(null);
  const [blob, setBlob] = useState<Blob | null>(null);
  const [recording, setRecording] = useState(false);
  const [hint, setHint] = useState<Hint | null>(null);
  const [saver, setSaver] = useSaver();
  const show = (s: Session) => { setView(s); setNext(null); setAnswer(s.question?.response ?? null); setBlob(null); setHint(null); };
  useEffect(() => { run(async () => show(await post<Session>("/adaptive", { mode: job.mode, skill: job.skill, subcompetency_id: job.sub ?? null }))); }, []); // eslint-disable-line
  const title = `${t(`mode_${job.mode}`)}: ${view?.subcompetency ?? t(`sk_${job.skill}`)}`;
  const q = view?.question;
  const send = (skip: boolean) => run(async () => {
    let seq = q!.seq;
    if (q!.kind === "recording" && blob && !skip) await upload(`/attempts/${view!.id}/answers/${q!.position}/recording`, blob, { seq: String(++seq) });
    const done = await post<Session>(`/adaptive/${view!.id}/answer`, { position: q!.position, response: skip || q!.kind === "recording" ? null : answer });
    if (done.feedback) setNext(done); else show(done);
    window.scrollTo({ top: 0 });
  });
  const stop = () => { if (window.confirm(t("askStop"))) run(async () => show(await post<Session>(`/adaptive/${view!.id}/finish`))); };
  if (!view) return <Shell title={title}><Alert>{code && error(code)}</Alert>{code && <button type="button" className="btn small-btn" onClick={onClose}>{t("close")}</button>}</Shell>;
  if (view.status === "submitted" || !q) return (
    <Shell title={title}><div className="exam"><div className="card">
      <h2>{t("allDone")}</h2>
      <p><ScoreList scores={view.scores} /></p>
      {view.reason && <p className="muted">{t(`r_${view.reason}` as Key)}</p>}
      {view.late && <p className="muted">{t("lateNote")}</p>}
      <button type="button" className="btn" onClick={onClose}>{t("done")}</button>
    </div></div></Shell>
  );
  const ready = q.kind === "recording" ? !!blob : isAnswered(q, answer);
  const result = next?.feedback;
  const key = result && (q.kind === "true_false" ? t(result.key === "benar" ? "isTrue" : "isFalse") : result.key);
  return (
    <Shell title={title}>
      <div className="exam">
        <div className="exambar"><span>{t("questionNo")} {view.number}</span><small className="muted">{t("atMost")} {view.at_most}</small></div>
        <progress className="bar" max={view.at_most} value={view.number - 1} aria-label={t("progress")} />
        <Alert>{code && error(code)}</Alert>
        <div className="card" key={q.position} data-testid="adaptive-question">
          <small className="muted">{t(`qk_${q.kind}`)}</small>
          {q.media_id && <><SaverToggle value={saver} onChange={setSaver} /><QuestionMedia id={q.media_id} saver={saver} /></>}
          <AnswerInput q={q} value={answer} onChange={setAnswer} name={`a${q.position}`} disabled={!!result || busy} />
          {q.kind === "recording" && <><Recorder max={q.max_seconds!} saved={null} local={blob} onBusy={setRecording} onRecorded={setBlob} />{!blob && <p className="muted">{t("sendRecordingFirst")}</p>}</>}
          {hint && <p className="hint" role="status">{hint.wrong !== undefined ? `${t("hintWrong")}: ${q.options![hint.wrong]}` : hint.starts ? `${t("hintStarts")}: ${hint.starts.join(", ")}`
            : hint.pair ? `${t("hintPair")}: ${hint.pair.join(" = ")}` : `${t("hintFirst")}: ${hint.first}`}</p>}
          {result && <p className={result.score === 1 ? "ok" : "hint"} role="status"><b>{t(result.score === 1 ? "answerRight" : result.score ? "answerPartly" : "answerWrong")}</b>{result.score !== 1 && <> {t("correctAnswer")}: {key}</>}</p>}
        </div>
        {result ? <button type="button" className="btn" autoFocus onClick={() => show(next!)}>{t(next!.question ? "nextQuestion" : "done")}</button> : <>
          <button type="button" className="btn" disabled={busy || recording || !ready} onClick={() => send(false)}>{t("sendAnswer")}</button>
          <div className="actions">
            {job.mode === "practice" && !hint && ["multiple_choice", "fill", "match", "order"].includes(q.kind) &&
              <button type="button" className="linkish" disabled={busy} onClick={() => run(async () => setHint(await post<Hint>(`/adaptive/${view.id}/hint`)))}>{t("hintBtn")}</button>}
            <button type="button" className="linkish" disabled={busy || recording} onClick={() => send(true)}>{t("skipIt")}</button>
            <button type="button" className="linkish" disabled={busy || recording} onClick={stop}>{t("stopHere")}</button>
            <button type="button" className="linkish" disabled={recording} onClick={onClose}>{t("close")}</button>
          </div>
          <p className="muted small">{t("pauseNote")}</p>
        </>}
      </div>
    </Shell>
  );
}

/** Ganti jadwal, hanya satu kali (PRD 7.10). */
export function Reschedule({ name, path, onDone, onClose }: { name: string; path: string; onDone: () => Promise<void>; onClose: () => void }) {
  const { t, error } = useI18n();
  const { busy, code, run } = useAction();
  const [date, setDate] = useState("");
  return (
    <form className="card form" onSubmit={(e) => { e.preventDefault(); run(async () => { await post(path, { due_on: date }); await onDone(); }); }}>
      <h2>{t("reschedule")}: {name}</h2>
      <p className="muted">{t("rescheduleNote")}</p>
      <Alert>{code && error(code)}</Alert>
      <Field label={t("newDate")} type="date" min={today()} value={date} onChange={(e) => setDate(e.target.value)} />
      <div className="actions"><button className="btn" disabled={busy}>{t("saveChanges")}</button><button type="button" className="linkish" onClick={onClose}>{t("close")}</button></div>
    </form>
  );
}
