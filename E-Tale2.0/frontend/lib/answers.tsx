"use client";
import { useEffect, useState } from "react";
import { get } from "./api";
import { useI18n } from "./i18n";
import { MediaInfo, MediaKind, MediaPlayer } from "./media";

export type Kind = "multiple_choice" | "true_false" | "fill" | "match" | "order" | "essay" | "recording";
export const KINDS: Kind[] = ["multiple_choice", "true_false", "fill", "match", "order", "essay", "recording"];
export type Shown = { kind: Kind; prompt: string; points: number; media_id: string | null; options?: string[]; blanks?: number; left?: string[]; right?: string[];
  words?: string[]; max_words?: number | null; max_seconds?: number };
export type Response = { choice?: number; value?: boolean; values?: string[]; pairs?: (number | null)[]; order?: number[]; text?: string; media_id?: string } | null;

/** Gambar, audio, atau video yang menyertai soal. */
export function QuestionMedia({ id, saver }: { id: string; saver: boolean }) {
  const [kind, setKind] = useState<MediaKind | null>(null);
  useEffect(() => { setKind(null); get<MediaInfo>(`/media/${id}`).then((m) => setKind(m.kind)).catch(() => setKind("image")); }, [id]);
  return kind && <MediaPlayer id={id} kind={kind} saver={saver} />;
}

export function isAnswered(q: Shown, r: Response): boolean {
  if (!r) return false;
  if (r.values) return r.values.some((v) => v.trim());
  if (r.pairs) return r.pairs.some((v) => v !== null);
  if (r.order) return r.order.length > 0;
  if (r.text !== undefined) return !!r.text.trim();
  return true;
}

/** Isian jawaban untuk satu soal. Rekaman ditangani halaman pengerjaan. */
export function AnswerInput({ q, value, onChange, disabled, name }: { q: Shown; value: Response; onChange: (r: Response) => void; disabled?: boolean; name: string }) {
  const { t } = useI18n();
  if (q.kind === "fill") {
    const parts = q.prompt.split("___");
    const values = value?.values ?? Array(q.blanks).fill("");
    return (
      <p className="prompt">{parts.map((part, n) => (
        <span key={n}>{part}{n < parts.length - 1 && <input aria-label={`${t("blank")} ${n + 1}`} maxLength={500} disabled={disabled} value={values[n]} autoComplete="off" autoCapitalize="off" spellCheck={false}
          onChange={(e) => onChange({ values: values.map((v, i) => (i === n ? e.target.value : v)) })} />}</span>
      ))}</p>
    );
  }
  const prompt = <p className="prompt">{q.prompt}</p>;
  if (q.kind === "multiple_choice" || q.kind === "true_false") {
    const options = q.kind === "true_false" ? [t("isTrue"), t("isFalse")] : q.options!;
    const chosen = q.kind === "true_false" ? (value?.value === undefined ? -1 : value.value ? 0 : 1) : value?.choice ?? -1;
    return <>{prompt}<fieldset className="options" aria-label={q.prompt} disabled={disabled}>{options.map((o, n) => (
      <label className="option" key={n}><input type="radio" name={name} checked={chosen === n} onChange={() => onChange(q.kind === "true_false" ? { value: n === 0 } : { choice: n })} />{o}</label>
    ))}</fieldset></>;
  }
  if (q.kind === "match") {
    const pairs = value?.pairs ?? Array(q.left!.length).fill(null);
    return <>{prompt}<div className="pairs">{q.left!.map((l, n) => (
      <Pair key={n} left={l} right={q.right!} value={pairs[n]} disabled={disabled} onChange={(v) => onChange({ pairs: pairs.map((x, i) => (i === n ? v : x)) })} />
    ))}</div></>;
  }
  if (q.kind === "order") {
    const order = value?.order ?? [];
    return <>{prompt}
      <div className="wordsbox" aria-label={t("yourSentence")}>{order.length === 0 && <span className="muted">{t("tapWords")}</span>}
        {order.map((w, i) => <button type="button" className="chip" key={w} disabled={disabled} onClick={() => onChange({ order: order.filter((_, k) => k !== i) })}>{q.words![w]}</button>)}</div>
      <div className="addrow">{q.words!.map((w, i) => !order.includes(i) && <button type="button" className="chip" key={i} disabled={disabled} onClick={() => onChange({ order: [...order, i] })}>{w}</button>)}</div></>;
  }
  if (q.kind === "essay") {
    const text = value?.text ?? "";
    const words = text.trim() ? text.trim().split(/\s+/).length : 0;
    return <>{prompt}<textarea aria-label={t("yourAnswer")} rows={8} maxLength={20000} disabled={disabled} value={text} onChange={(e) => onChange({ text: e.target.value })} />
      <small className="muted">{words}{q.max_words ? ` / ${q.max_words}` : ""} {t("wordsUnit")}</small></>;
  }
  return prompt;
}

function Pair({ left, right, value, disabled, onChange }: { left: string; right: string[]; value: number | null; disabled?: boolean; onChange: (v: number | null) => void }) {
  const { t } = useI18n();
  return <><span>{left}</span><select aria-label={left} disabled={disabled} value={value ?? ""} onChange={(e) => onChange(e.target.value === "" ? null : Number(e.target.value))}>
    <option value="">{t("choose")}</option>{right.map((r, i) => <option key={i} value={i}>{r}</option>)}</select></>;
}
