"use client";
import { useRef, useState } from "react";
import { ApiError, get, patch, post, remove, upload } from "../../lib/api";
import { AnswerInput, Kind, KINDS, QuestionMedia, Response, Shown } from "../../lib/answers";
import { Key, useI18n } from "../../lib/i18n";
import { Area, Badge, difficulties, Filter, Page, Pick, ReasonForm, Search, TagFields, useDates, usePaged, useSkills } from "../../lib/kit";
import { ACCEPT, MediaInfo, untilReady } from "../../lib/media";
import { useMe } from "../../lib/session";
import { Column, DataTable, IconButton, Stamps } from "../../lib/table";
import { Alert, Field, Shell, useAction } from "../../lib/ui";

type Row = Stamps & { id: string; code: string; name: string; kind: Kind; difficulty: number; points: number; status: string; owner: "platform" | "school"; reject_reason: string | null;
  objective_id: string; objective: string; subcompetency: string; skill: string; can_edit: boolean; can_submit: boolean; can_review: boolean; can_toggle: boolean; can_delete: boolean };
type Data = { options?: string[]; correct?: number | boolean; blanks?: string[][]; pairs?: string[][]; words?: string[]; guide?: string | null; max_words?: number | null; max_seconds?: number };
type Question = Row & { prompt: string; data: Data; media_id: string | null; preview: Shown };

const START: Record<Kind, Data> = {
  multiple_choice: { options: ["", "", "", ""], correct: 0 }, true_false: { correct: true }, fill: { blanks: [[""]] }, match: { pairs: [["", ""], ["", ""], ["", ""]] },
  order: { words: [] }, essay: { guide: "", max_words: null }, recording: { guide: "", max_seconds: 60 },
};

/** Isian kunci jawaban sesuai jenis soal. */
function KeyFields({ kind, data, onChange }: { kind: Kind; data: Data; onChange: (d: Data) => void }) {
  const { t } = useI18n();
  const row = <T,>(list: T[], n: number, value: T) => list.map((x, i) => (i === n ? value : x));
  if (kind === "multiple_choice") return (
    <fieldset className="options"><legend>{t("optionsKey")}</legend>
      {data.options!.map((o, n) => (
        <div className="line" key={n}><input type="radio" name="correct" aria-label={`${t("correctOption")} ${n + 1}`} checked={data.correct === n} onChange={() => onChange({ ...data, correct: n })} />
          <div className="control" style={{ flex: 1 }}><input aria-label={`${t("option")} ${n + 1}`} required maxLength={500} value={o} onChange={(e) => onChange({ ...data, options: row(data.options!, n, e.target.value) })} /></div>
          {data.options!.length > 2 && <IconButton icon="trash" tip={t("del")} name={String(n + 1)} danger onClick={() => onChange({ options: data.options!.filter((_, i) => i !== n), correct: (data.correct as number) > n ? (data.correct as number) - 1 : data.correct === n ? 0 : data.correct })} />}</div>
      ))}
      {data.options!.length < 8 && <button type="button" className="chip" onClick={() => onChange({ ...data, options: [...data.options!, ""] })}>+ {t("option")}</button>}
    </fieldset>
  );
  if (kind === "true_false") return <Pick label={t("answerKey")} value={String(data.correct)} options={[["true", t("isTrue")], ["false", t("isFalse")]]} onChange={(v) => onChange({ correct: v === "true" })} />;
  if (kind === "fill") return <>
    <p className="muted">{t("fillHint")}</p>
    {data.blanks!.map((b, n) => <Field key={n} label={`${t("blank")} ${n + 1}: ${t("acceptedAnswers")}`} placeholder="am / I'm" value={b.join(" / ")}
      onChange={(e) => onChange({ blanks: row(data.blanks!, n, e.target.value.split("/").map((x) => x.replace(/^ | $/g, ""))) })} />)}
  </>;
  if (kind === "match") return (
    <fieldset className="options"><legend>{t("pairsKey")}</legend>
      {data.pairs!.map((p, n) => (
        <div className="line" key={n}>{[0, 1].map((s) => <div className="control" key={s} style={{ flex: 1 }}><input aria-label={`${t(s ? "rightSide" : "leftSide")} ${n + 1}`} required maxLength={500} value={p[s]}
          onChange={(e) => onChange({ pairs: row(data.pairs!, n, row(p, s, e.target.value)) })} /></div>)}
          {data.pairs!.length > 2 && <IconButton icon="trash" tip={t("del")} name={String(n + 1)} danger onClick={() => onChange({ pairs: data.pairs!.filter((_, i) => i !== n) })} />}</div>
      ))}
      {data.pairs!.length < 12 && <button type="button" className="chip" onClick={() => onChange({ pairs: [...data.pairs!, ["", ""]] })}>+ {t("pair")}</button>}
    </fieldset>
  );
  if (kind === "order") return <Field label={t("rightSentence")} placeholder="She / is / my teacher" value={data.words!.join(" / ")} onChange={(e) => onChange({ words: e.target.value.split("/").map((x) => x.replace(/^ | $/g, "")) })} />;
  return <>
    <Area label={t("gradingGuide")} maxLength={2000} value={data.guide ?? ""} onChange={(e) => onChange({ ...data, guide: e.target.value })} />
    {kind === "essay" ? <Field label={t("maxWords")} type="number" min={10} max={2000} required={false} value={data.max_words ?? ""} onChange={(e) => onChange({ ...data, max_words: e.target.value ? Number(e.target.value) : null })} />
      : <Field label={t("maxSeconds")} type="number" min={5} max={300} value={data.max_seconds || ""} onChange={(e) => onChange({ ...data, max_seconds: Number(e.target.value) })} />}
  </>;
}

function Editor({ start, justSaved, onSaved, onClose }: { start: Question | null; justSaved?: boolean; onSaved: (q: Question) => void; onClose: () => void }) {
  const { t, error } = useI18n();
  const { busy, code, run } = useAction();
  const [form, setForm] = useState({ kind: start?.kind ?? "multiple_choice" as Kind, objective_id: start?.objective_id ?? "", difficulty: start?.difficulty ?? 1, points: start?.points ?? 1,
    prompt: start?.prompt ?? "", data: start?.data ?? START.multiple_choice, media_id: start?.media_id ?? null });
  const [mediaKind, setMediaKind] = useState<"image" | "audio" | "video">("audio");
  const [note, setNote] = useState("");
  const [saved, setSaved] = useState(!!justSaved);
  const file = useRef<HTMLInputElement>(null);
  const set = (v: Partial<typeof form>) => { setForm({ ...form, ...v }); setSaved(false); };
  const fill = (prompt: string) => {
    const count = Math.max(prompt.split("___").length - 1, 1);
    const old = form.data.blanks ?? [];
    return Array.from({ length: count }, (_, n) => old[n] ?? [""]);
  };
  const store = async (value: typeof form) => {
    const tidy = value.kind === "fill" ? { blanks: value.data.blanks!.map((b) => b.filter((x) => x.trim())) } : value.kind === "order" ? { words: value.data.words!.filter((x) => x.trim()) } : value.data;
    const body = { ...value, data: tidy };
    const row = start ? await patch<Question>(`/questions/${start.id}`, body) : await post<Question>("/questions", body);
    onSaved(row); setSaved(true);
  };
  const attach = (chosen: File) => run(async () => {
    setNote(t("uploading"));
    try {
      const media = await untilReady(await upload<MediaInfo>("/media", chosen, { kind: mediaKind, question_id: start!.id }));
      if (media.status === "failed") throw new ApiError(422, "bad_media");
      const next = { ...form, media_id: media.id };
      setForm(next); await store(next);
    } finally { setNote(""); }
  });
  return (
    <form className="card form wideform" onSubmit={(e) => { e.preventDefault(); run(() => store(form)); }}>
      <h2>{start ? `${t("edit")}: ${start.code}` : t("newQuestion")}</h2>
      <Alert>{code && error(code)}</Alert>
      {start?.status === "published" && <p className="muted">{t("editQuestionNote")}</p>}
      <Pick label={t("questionKind")} value={form.kind} options={KINDS.map((k) => [k, t(`qk_${k}`)] as const)} onChange={(kind) => set({ kind: kind as Kind, data: START[kind as Kind] })} />
      <TagFields objective={form.objective_id} difficulty={form.difficulty} onChange={(v) => set(v)} />
      <Area label={t("prompt")} required maxLength={5000} value={form.prompt} onChange={(e) => set({ prompt: e.target.value, ...(form.kind === "fill" ? { data: { blanks: fill(e.target.value) } } : {}) })} />
      <KeyFields kind={form.kind} data={form.data} onChange={(data) => set({ data })} />
      <Field label={t("points")} type="number" min={1} max={100} value={form.points || ""} onChange={(e) => set({ points: Number(e.target.value) })} />
      <h3>{t("mediaOpt")}</h3>
      {form.media_id && <><QuestionMedia id={form.media_id} saver={false} /><button type="button" className="chip" onClick={() => set({ media_id: null })}>{t("removeMedia")}</button></>}
      {start ? <div className="addrow">
        <Filter label={t("mediaKind")} value={mediaKind} onChange={(v) => setMediaKind((v || "audio") as "audio")} all={t("mediaKind")} options={[["audio", t("bl_audio")], ["image", t("bl_image")], ["video", t("bl_video")]]} />
        <button type="button" className="chip" disabled={busy} onClick={() => file.current!.click()}>+ {t("upload")}</button>
        <input ref={file} type="file" hidden accept={ACCEPT[mediaKind]} onChange={(e) => { const f = e.target.files?.[0]; e.target.value = ""; if (f) attach(f); }} />
      </div> : <p className="muted">{t("saveFirst")}</p>}
      {note && <p className="muted" role="status">{note}</p>}
      {saved && <p className="ok" role="status">{t("savedNow")}</p>}
      <div className="actions"><button className="btn" disabled={busy}>{t("saveDraft")}</button><button type="button" className="linkish" onClick={onClose}>{t("close")}</button></div>
    </form>
  );
}

function Preview({ row, onClose }: { row: Question; onClose: () => void }) {
  const { t } = useI18n();
  const [answer, setAnswer] = useState<Response>(null);
  const d = row.data;
  const key = row.kind === "multiple_choice" ? d.options![d.correct as number] : row.kind === "true_false" ? t(d.correct ? "isTrue" : "isFalse") : row.kind === "fill" ? d.blanks!.map((b) => b.join(" / ")).join(" | ")
    : row.kind === "match" ? d.pairs!.map((p) => p.join(" = ")).join(" | ") : row.kind === "order" ? d.words!.join(" ") : d.guide || "–";
  return (
    <div className="card wide">
      <div className="line"><h2>{row.code}</h2><Badge kind={row.status}>{t(`qs_${row.status}` as Key)}</Badge></div>
      <p className="muted">{t(`qk_${row.kind}`)} · {t(`sk_${row.skill}` as Key)} · {row.subcompetency} · {row.objective} · {t("difficulty")} {row.difficulty} · {t("points")} {row.points}</p>
      {row.media_id && <QuestionMedia id={row.media_id} saver={false} />}
      <AnswerInput q={row.preview} value={answer} onChange={setAnswer} name="preview" />
      <p className="panel">{t(["essay", "recording"].includes(row.kind) ? "gradingGuide" : "answerKey")}: <b>{key}</b></p>
      <div className="actions"><button type="button" className="linkish" onClick={onClose}>{t("close")}</button></div>
    </div>
  );
}

export default function Questions() {
  const { t, error } = useI18n();
  const { time } = useDates();
  const { busy, code, run } = useAction();
  const skills = useSkills();
  const [me] = useMe();
  const isSuper = !!me?.roles.some((r) => r.role === "super_admin");
  const list = usePaged<Row, Page<Row> & { can_create: boolean }>("/questions", { key: "updated", desc: true }, {}, !!me);
  const [open, setOpen] = useState<{ row: Question | null; mode: "view" | "edit" | "reject"; fresh?: boolean } | null>(null);
  const show = (id: string, mode: "view" | "edit" | "reject") => run(async () => setOpen({ row: await get<Question>(`/questions/${id}`), mode }));
  const act = (f: () => Promise<unknown>) => run(async () => { try { await f(); } finally { await list.load(); } });
  const columns: Column<Row>[] = [
    { label: t("h_code"), sort: "code", render: (r) => <span className="mono">{r.code}</span> },
    { label: t("prompt"), render: (r) => <span className="stamp"><strong>{r.name}</strong><small>{t(`qk_${r.kind}`)}</small></span> },
    { label: t("skill"), render: (r) => <span className="stamp">{t(`sk_${r.skill}` as Key)}<small>{r.subcompetency}</small></span> },
    { label: t("difficulty"), sort: "difficulty", render: (r) => r.difficulty },
    ...(isSuper ? [] : [{ label: t("owner"), render: (r: Row) => (r.owner === "platform" ? "E-TALE" : t("school")) }]),
    { label: t("h_status"), render: (r) => <span className="stamp"><Badge kind={r.status}>{t(`qs_${r.status}` as Key)}</Badge>{r.reject_reason && <small>{r.reject_reason}</small>}</span> },
    { label: t("h_updated"), sort: "updated", render: (r) => <span className="stamp">{r.updated_by ?? t("system")}<small>{time(r.updated_at)}</small></span> },
    { label: t("h_actions"), render: (r) => <div className="actions">
      <IconButton icon="view" tip={t("open")} name={r.code} onClick={() => show(r.id, "view")} />
      {r.can_edit && <IconButton icon="edit" tip={t("edit")} name={r.code} onClick={() => show(r.id, "edit")} />}
      {r.can_submit && <IconButton icon="send" tip={t(isSuper ? "publish" : "submit")} name={r.code} disabled={busy} onClick={() => act(() => post(`/questions/${r.id}/submit`))} />}
      {r.can_review && <IconButton icon="on" tip={t("approve")} name={r.code} disabled={busy} onClick={() => act(() => post(`/questions/${r.id}/approve`))} />}
      {r.can_review && <IconButton icon="cross" tip={t("reject")} name={r.code} danger onClick={() => show(r.id, "reject")} />}
      {r.can_toggle && <IconButton icon={r.status === "published" ? "off" : "on"} tip={t(r.status === "published" ? "deactivate" : "activate")} name={r.code} disabled={busy} onClick={() => act(() => post(`/questions/${r.id}/status`, { status: r.status === "published" ? "inactive" : "active" }))} />}
      {r.can_delete && <IconButton icon="trash" tip={t("del")} name={r.code} danger disabled={busy} onClick={() => { if (window.confirm(`${r.code}: ${t("confirmDelete")}`)) act(() => remove(`/questions/${r.id}`)); }} />}
    </div> },
  ];
  const row = open?.row;
  return (
    <Shell title={t("questions")} sub={t("questionsSub")} back={{ href: "/", label: t("back") }}>
      <Alert>{(code || list.code) && error(code || list.code)}</Alert>
      {open?.mode === "edit" ? <Editor key={row?.id ?? "new"} start={row ?? null} justSaved={open.fresh} onSaved={(q) => { setOpen({ row: q, mode: "edit", fresh: !row }); list.load().catch(() => {}); }} onClose={() => setOpen(null)} />
        : open?.mode === "reject" && row ? <ReasonForm title={`${t("reject")}: ${row.code}`} onClose={() => setOpen(null)} onSend={async (reason) => { await post(`/questions/${row.id}/reject`, { reason }); setOpen(null); await list.load(); }} />
        : row ? <Preview row={row} onClose={() => setOpen(null)} />
        : (
          <div className="card">
            <div className="toolbar">
              <Search value={list.filters.q ?? ""} onChange={(v) => list.set("q", v)} />
              <Filter label={t("skill")} value={list.filters.skill ?? ""} onChange={(v) => list.set("skill", v)} options={skills} all={t("allSkills")} />
              <Filter label={t("questionKind")} value={list.filters.kind ?? ""} onChange={(v) => list.set("kind", v)} options={KINDS.map((k) => [k, t(`qk_${k}`)] as const)} all={t("allKinds")} />
              <Filter label={t("difficulty")} value={list.filters.difficulty ?? ""} onChange={(v) => list.set("difficulty", v)} options={difficulties} all={t("allDifficulties")} />
              <Filter label={t("h_status")} value={list.filters.status ?? ""} onChange={(v) => list.set("status", v)} options={(["draft", "submitted", "published", "rejected", "inactive"] as const).map((s) => [s, t(`qs_${s}`)] as const)} all={t("allStatus")} />
              {!isSuper && <Filter label={t("owner")} value={list.filters.owner ?? ""} onChange={(v) => list.set("owner", v)} options={[["platform", "E-TALE"], ["school", t("school")]]} all={t("allOwners")} />}
              {list.data?.can_create && <button type="button" className="btn small-btn" onClick={() => setOpen({ row: null, mode: "edit" })}>{t("addNew")}</button>}
            </div>
            <DataTable columns={columns} testid="question" {...list.table} />
          </div>
        )}
    </Shell>
  );
}
